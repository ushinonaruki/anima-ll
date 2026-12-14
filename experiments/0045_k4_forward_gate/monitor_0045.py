"""実験 0045 ③ の外部の計測と監督（道具の外の一つの版。容量の試験・smoke・本番・解析で同じものを使う）。

関門の monitor v3（approvals/gate.json の procedure に全文と SHA-256 を固定したもの）を、承認の記録の道と段の名前だけを引数に
した一つの版にした。各段の承認の記録は、このファイルの SHA-256（道具のファイルの一つ）で参照する。

study3.py の段を、新しいセッションで一度だけ起動し、起動から終了までの経過と資源を測って --record の場所に書く。
上限（固定の設計の resource_limits：段ごとの時間、各プロセス 2 GiB、全プロセスの和 4 GiB、記録 1 GB）を越えたときは、
このセッションのプロセスだけを止める。v3 から足したもの（Gemini さんの外部監査、ChatGPT さんの 2026-12-13 の返答）：
- 実効の cgroup：/proc/self/mountinfo と /proc/self/cgroup から、v1 の memory 階層と v2（cgroup2）の両方を探し、自分の cgroup
  と祖先のすべての上限を読む。実効の上限（最小）と、祖先ごとの余裕（上限 − 使用）の最小を記録する。memory の階層が見えない、
  自分の階で読めない、余裕が全プロセスの和の上限より小さい、のどれかなら起動しない（fail-closed）
- 容量の取得の失敗を 0 と扱わない：出力の場所の大きさの stat に失敗したら止める（disk_unreadable）。/proc の status が
  存在するプロセスで読めなければ止める（proc_unreadable）。起動の前のメモリ・ディスクの空きが読めなければ起動しない
- 残るプロセス：止めるのは、このセッション（起動した子のセッション番号）で、子より後に生まれたプロセスだけ。シグナルを送った
  数（stopped）と、送った後にも残った数（remaining）を分けて記録する。正常な終了の後に残っていたものも同じ形で数える
読むのは /proc の stat・status・comm・cgroup、/proc/meminfo、/proc/self/mountinfo、cgroup のメモリの上限・使用・OOM の数、
ディスクの空き、出力の場所のファイルの大きさ（lstat）と「individual_」で始まる名前の数、承認の記録とこのファイルの SHA-256
（バイトの SHA-256 だけ）、study3.py の stdout と stderr（決めた区分に機械的に分けるだけで、中身を記録・表示しない）。
seed を選ばず、道具の引数と出力に手を加えない。
"""

import argparse
import datetime
import errno
import hashlib
import json
import os
import platform
import resource
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

POLL_SECONDS = 0.05
DISK_EVERY_POLLS = 10
EXP = "experiments/0045_k4_forward_gate"
TOOL = f"{EXP}/study3.py"
FIXED = f"{EXP}/fixed_before_gate.json"
STEPS = ("capacity", "smoke", "main", "analysis")
WALL_KEY = {"capacity": "capacity_test", "smoke": "smoke", "main": "main_measurement", "analysis": "analysis"}
DISK_MARGIN = 500_000_000                  # 始める前に、記録の上限に加えて空いていなければならない分
BOUNDARIES = (1, 2)                        # 封印の個体の記録の数：1 個体目・2 個体目が書かれた標本（測定の段だけ）
STATUSES = ("completed", "invalid", "failed", "unconfirmed")
V1_UNLIMITED = 1 << 62                     # v1 の上限はこれ以上なら上限なし（9223372036854771712 など）


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha256_bytes(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def limits_of(fixed: dict, step: str) -> dict:
    r = fixed["resource_limits"]
    return {"deadline_seconds": float(r["wall_time_minutes"][WALL_KEY[step]] * 60),
            "per_process_bytes": int(r["memory_per_process_gib"] * 1024 ** 3),
            "total_bytes": int(r["memory_total_all_processes_gib"] * 1024 ** 3),
            "disk_bytes": int(r["disk_raw_and_outputs_gb"] * 1000 ** 3)}


# ---- 実効の cgroup -------------------------------------------------------------------------------------------------

def parse_mountinfo(text: str) -> list[dict]:
    """/proc/self/mountinfo の行から、cgroup（v1）と cgroup2 の取り付けを返す（root は階層の中の取り付けの根）。"""
    found = []
    for line in text.splitlines():
        left, sep, right = line.partition(" - ")
        if not sep:
            continue
        a, b = left.split(), right.split()
        if len(a) < 5 or len(b) < 3 or b[0] not in ("cgroup", "cgroup2"):
            continue
        found.append({"fstype": b[0], "root": a[3], "mount": a[4].replace("\\040", " "),
                      "options": set(b[2].split(","))})
    return found


def parse_cgroup(text: str) -> dict[str, str]:
    """/proc/self/cgroup：'memory'（v1 の memory 階層の道）と ''（v2 の道）。"""
    out = {}
    for line in text.splitlines():
        parts = line.split(":", 2)
        if len(parts) != 3:
            continue
        _hid, controllers, path = parts
        if controllers == "":
            out[""] = path
        elif "memory" in controllers.split(","):
            out["memory"] = path
    return out


def _chain(mount: str, root: str, path: str) -> list[Path] | None:
    """取り付けの場所と根から、自分の cgroup の場所と祖先（取り付けの根まで）を、自分から順に返す。根の外なら None。"""
    root = root.rstrip("/") or "/"
    if root != "/" and not (path == root or path.startswith(root + "/")):
        return None
    rel = path[len(root):] if root != "/" else path
    parts = [p for p in rel.split("/") if p]
    return [Path(mount, *parts[:i]) for i in range(len(parts), -1, -1)]


def _read_number(path: Path) -> int | str | None:
    try:
        raw = path.read_text().strip()
    except OSError:
        return None
    if raw == "max":
        return "max"
    try:
        return int(raw)
    except ValueError:
        return None


def effective_cgroup(proc: Path = Path("/proc/self")) -> dict:
    """自分の cgroup と祖先のメモリの上限・使用・余裕。見えない・読めない階は fail-closed の材料として記録する。"""
    try:
        mounts = parse_mountinfo((proc / "mountinfo").read_text())
        paths = parse_cgroup((proc / "cgroup").read_text())
    except OSError:
        return {"readable": False, "reason": "mountinfo_or_cgroup_unreadable", "levels": []}
    levels = []
    for m in mounts:
        if m["fstype"] == "cgroup" and "memory" in m["options"] and "memory" in paths:
            chain, files = _chain(m["mount"], m["root"], paths["memory"]), ("memory.limit_in_bytes",
                                                                             "memory.usage_in_bytes")
            version = "v1"
        elif m["fstype"] == "cgroup2" and "" in paths:
            chain, files = _chain(m["mount"], m["root"], paths[""]), ("memory.max", "memory.current")
            version = "v2"
        else:
            continue
        for depth, d in enumerate(chain or []):
            limit, usage = _read_number(d / files[0]), _read_number(d / files[1])
            has = (d / files[0]).exists()
            if version == "v2" and not has and depth == len(chain) - 1:
                continue                                    # v2 の根には memory.max がない（上限なし）
            levels.append({"version": version, "path": str(d), "own": depth == 0, "present": has,
                           "limit": limit, "usage": usage})
    if not levels:
        return {"readable": False, "reason": "no_memory_controller_visible", "levels": []}
    own_unreadable = [lv for lv in levels if lv["own"] and (not lv["present"] or lv["limit"] is None
                                                             or lv["usage"] is None)]
    any_unreadable = [lv for lv in levels if lv["present"] and (lv["limit"] is None or lv["usage"] is None)]
    numeric = [lv for lv in levels if isinstance(lv["limit"], int) and lv["limit"] < V1_UNLIMITED]
    limit = min((lv["limit"] for lv in numeric), default=None)
    headroom = min((lv["limit"] - lv["usage"] for lv in numeric if isinstance(lv["usage"], int)), default=None)
    reason = "own_level_unreadable" if own_unreadable else ("level_unreadable" if any_unreadable else None)
    return {"readable": reason is None, "reason": reason, "levels": levels, "effective_limit": limit,
            "min_headroom": headroom}


def oom_kills(info: dict) -> int | None:
    """自分の階の OOM による停止の数（v1 は memory.oom_control の oom_kill、v2 は memory.events の oom_kill）。"""
    own = next((lv for lv in info.get("levels", []) if lv["own"]), None)
    if own is None:
        return None
    name = "memory.oom_control" if own["version"] == "v1" else "memory.events"
    try:
        for line in Path(own["path"], name).read_text().splitlines():
            key, _, value = line.partition(" ")
            if key == "oom_kill":
                return int(value)
    except (OSError, ValueError):
        return None
    return None


# ---- プロセス --------------------------------------------------------------------------------------------------

def _stat_fields(pid: str) -> list[str]:
    stat = Path(f"/proc/{pid}/stat").read_text()
    return stat[stat.rindex(")") + 2:].split()


def start_time(pid: int) -> int | None:
    try:
        return int(_stat_fields(str(pid))[19])
    except (OSError, ValueError, IndexError):
        return None


def session_processes(sid: int, born_after: int | None = None) -> tuple[list[dict], int]:
    """同じセッションで（born_after があれば、その時刻以後に生まれた）生きているプロセスと、読めなかった数。
    すでに消えたプロセス（ENOENT・ESRCH）は数えない。"""
    found, unreadable = [], 0
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            fields = _stat_fields(entry)
            if int(fields[3]) != sid or fields[0] == "Z":
                continue
            if born_after is not None and int(fields[19]) < born_after:
                continue
            rss = hwm = None
            for line in Path(f"/proc/{entry}/status").read_text().splitlines():
                if line.startswith("VmRSS:"):
                    rss = int(line.split()[1]) * 1024
                elif line.startswith("VmHWM:"):
                    hwm = int(line.split()[1]) * 1024
            comm = Path(f"/proc/{entry}/comm").read_text().strip()
        except (FileNotFoundError, ProcessLookupError):
            continue
        except OSError as exc:
            if exc.errno in (errno.ENOENT, errno.ESRCH):
                continue
            unreadable += 1
            continue
        except (ValueError, IndexError):
            unreadable += 1
            continue
        found.append({"pid": int(entry), "comm": comm, "rss": rss or 0, "hwm": hwm or 0})
    return found, unreadable


def stop_session(sid: int, born_after: int | None) -> dict:
    """このセッションの（子より後に生まれた）プロセスだけを SIGKILL で止める。送った数と、送った後に残った数を分ける。"""
    signalled: set[int] = set()
    for _ in range(50):
        procs, _bad = session_processes(sid, born_after)
        if not procs:
            break
        for p in procs:
            try:
                os.kill(p["pid"], signal.SIGKILL)
                signalled.add(p["pid"])
            except ProcessLookupError:
                pass
        time.sleep(0.02)
    remaining, unreadable = session_processes(sid, born_after)
    return {"found_or_stopped": len(signalled), "remaining": len(remaining), "unreadable": unreadable}


def self_rss() -> int:
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) * 1024
    raise OSError("VmRSS を読めない")


# ---- 場所と出力 ------------------------------------------------------------------------------------------------

def tree_bytes(path: Path) -> int | None:
    """ファイルの大きさの和。場所がない・stat や一覧に失敗したものがあれば None（0 と扱わない）。"""
    if not path.is_dir():
        return None
    total, errors = 0, []
    for root, _dirs, files in os.walk(path, onerror=errors.append):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError as exc:
                errors.append(exc)
    return None if errors else total


def individual_count(sealed: Path) -> int | None:
    try:
        return sum(1 for name in os.listdir(sealed) if name.startswith("individual_"))
    except OSError:
        return None


def meminfo() -> dict:
    info = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, _, rest = line.partition(":")
        if key in ("MemTotal", "MemAvailable"):
            info[key] = int(rest.split()[0]) * 1024
    return info


def stream_category(path: Path, kind: str) -> str:
    """stdout・stderr を決めた区分に機械的に分ける（中身は記録しない）。"""
    try:
        data = path.read_bytes()
    except OSError:
        return "unreadable"
    if not data:
        return "empty"
    lines = data.decode("utf-8", "replace").splitlines()
    if kind == "stderr":
        return "tool_refusal_line" if len(lines) == 1 and lines[0].startswith("走らせない") else "other"
    if len(lines) != 1:
        return "not_one_line"
    try:
        value = json.loads(lines[0])
    except ValueError:
        return "not_json"
    if isinstance(value, dict) and value.get("status") in STATUSES:
        return f"json_status_{value['status']}"
    return "json_unexpected"


def write_record(record: Path, result: dict) -> None:
    with open(record / "external.json", "x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")


def preflight(limits: dict, out: Path, record: Path, cgroup: dict) -> str | None:
    """起動の前の確かめ（fail-closed）。止める理由（なければ None）。"""
    if not cgroup["readable"]:
        return f"cgroup_{cgroup['reason']}"
    if cgroup["effective_limit"] is not None and (cgroup["min_headroom"] is None
                                                  or cgroup["min_headroom"] < limits["total_bytes"]):
        return "cgroup_headroom_below_total_limit"
    try:
        mem = meminfo()
        free = shutil.disk_usage(out.parent if out.parent.exists() else record).free
    except (OSError, ValueError, IndexError):
        return "memory_or_disk_unreadable"
    if "MemAvailable" not in mem or mem["MemAvailable"] < limits["total_bytes"]:
        return "memory_below_total_limit"
    if free < limits["disk_bytes"] + DISK_MARGIN:
        return "disk_free_below_limit_plus_margin"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="0045 ③ の外部の計測と監督（一つの版）")
    parser.add_argument("--repo", type=Path, required=True, help="正本の main の専用の clone")
    parser.add_argument("--step", choices=STEPS, required=True)
    parser.add_argument("--approval", required=True, help="承認の記録の道（リポジトリの中。SHA-256 だけを記録する）")
    parser.add_argument("--out", type=Path, required=True, help="study3.py の --out（作業木の外の、空の場所）")
    parser.add_argument("--input", type=Path, help="解析の段だけ：study3.py の --input")
    parser.add_argument("--record", type=Path, required=True, help="この計測の記録の場所（まだない場所）")
    parser.add_argument("--no-execute", action="store_true", help="直前の確かめ：study3.py を --execute なしで起動する")
    args = parser.parse_args()
    if args.approval != f"{EXP}/approvals/study3_{args.step}.json":
        print("承認の記録の道が段と合わない", file=sys.stderr)
        return 2
    repo, out, record = args.repo.resolve(), args.out.resolve(), args.record.resolve()
    record.mkdir(parents=True, exist_ok=False)
    os.chmod(record, 0o700)
    limits = limits_of(json.loads((repo / FIXED).read_text(encoding="utf-8")), args.step)
    command = [sys.executable, "-I", str(repo / TOOL), "--step", args.step, "--out", str(out)]
    if args.input is not None:
        command += ["--input", str(args.input.resolve())]
    if not args.no_execute:
        command.insert(5, "--execute")
    cgroup = effective_cgroup()
    result = {
        "monitor": "monitor_0045 (study3 common v1)", "monitor_sha256": sha256_bytes(Path(__file__).resolve()),
        "step": args.step, "approval_sha256": sha256_bytes(repo / args.approval),
        "fixed_sha256": sha256_bytes(repo / FIXED),
        "repo_head": subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True,
                                    check=False).stdout.strip(),
        "command": command, "python": platform.python_version(), "kernel": platform.release(),
        "cpu_count": os.cpu_count(), "limits": limits, "cgroup": cgroup, "oom_kills_before": oom_kills(cgroup),
    }
    try:
        mem = meminfo()
        result |= {"mem_total_bytes": mem.get("MemTotal"), "mem_available_bytes_at_start": mem.get("MemAvailable"),
                   "disk_free_bytes_at_start": shutil.disk_usage(out.parent if out.parent.exists() else record).free}
    except (OSError, ValueError, IndexError):
        pass
    refused = preflight(limits, out, record, cgroup)
    if refused:
        write_record(record, {**result, "started": False, "refused": refused})
        return 2
    started_at, t0 = now(), time.monotonic()
    peak_sum = peak_hwm = peak_count = samples = 0
    worker_first_rss, seen_names, stopped_reason = None, set(), None
    stop = {"found_or_stopped": 0, "remaining": 0, "unreadable": 0}
    boundaries, child_cgroup_same = {}, None
    with open(record / "tool_stdout.txt", "xb") as stdout, open(record / "tool_stderr.txt", "xb") as stderr:
        proc = subprocess.Popen(command, cwd=repo, stdout=stdout, stderr=stderr, start_new_session=True)
        sid, born = proc.pid, start_time(proc.pid)
        while True:
            pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
            if pid == proc.pid:
                break
            procs, unreadable = session_processes(sid, born)
            samples += 1
            if child_cgroup_same is None:
                try:
                    child_cgroup_same = Path(f"/proc/{sid}/cgroup").read_text() == Path("/proc/self/cgroup").read_text()
                except OSError:
                    child_cgroup_same = None
            try:
                own = self_rss()
            except OSError:
                own, unreadable = 0, unreadable + 1
            total = sum(p["rss"] for p in procs)
            peak_sum, peak_count = max(peak_sum, total), max(peak_count, len(procs))
            peak_hwm = max([peak_hwm] + [p["hwm"] for p in procs])
            seen_names |= {p["comm"] for p in procs}
            workers = [p for p in procs if p["pid"] != sid and p["comm"].startswith("python")]
            if workers and worker_first_rss is None:
                worker_first_rss = max(p["rss"] for p in workers)
            count = individual_count(out / "sealed")
            for b in BOUNDARIES:
                if count is not None and count >= b and b not in boundaries:
                    boundaries[b] = {"sample": samples, "exact": count == b, "worker": bool(workers),
                                     "worker_rss_bytes": max((p["rss"] for p in workers), default=None),
                                     "session_rss_sum_bytes": total}
            elapsed = time.monotonic() - t0
            disk = tree_bytes(out) if samples % DISK_EVERY_POLLS == 0 else 0
            if elapsed > limits["deadline_seconds"]:
                stopped_reason = "deadline"
            elif unreadable:
                stopped_reason = "proc_unreadable"
            elif peak_hwm > limits["per_process_bytes"] or own > limits["per_process_bytes"]:
                stopped_reason = "per_process_rss"
            elif total + own > limits["total_bytes"]:
                stopped_reason = "total_rss"
            elif disk is None and out.exists():
                stopped_reason = "disk_unreadable"
            elif disk is not None and disk > limits["disk_bytes"]:
                stopped_reason = "disk"
            if stopped_reason:
                stop = stop_session(sid, born)
                _pid, status, usage = os.wait4(proc.pid, 0)
                break
            time.sleep(POLL_SECONDS)
    wall = time.monotonic() - t0
    ended_at = now()
    leftover = stop_session(sid, born)
    pair_problem = None
    if args.step != "analysis":
        if set(boundaries) != set(BOUNDARIES):
            pair_problem = "not_observed"
        elif boundaries[1]["sample"] == boundaries[2]["sample"]:
            pair_problem = "same_sample"
        elif not (boundaries[1]["exact"] and boundaries[2]["exact"]):
            pair_problem = "skipped_count"
        elif not (boundaries[1]["worker"] and boundaries[2]["worker"]):
            pair_problem = "no_worker"
    after = effective_cgroup()
    result.update({
        "started": True, "started_at": started_at, "ended_at": ended_at,
        "exit_code": os.waitstatus_to_exitcode(status), "stopped_by_monitor": stopped_reason,
        "stopped_processes": stop["found_or_stopped"], "remaining_after_stop": stop["remaining"],
        "leftover_after_exit": leftover["found_or_stopped"], "remaining_after_leftover_stop": leftover["remaining"],
        "unreadable_at_stop": stop["unreadable"] + leftover["unreadable"],
        "child_cgroup_same_as_monitor": child_cgroup_same,
        "oom_kills_after": oom_kills(after), "cgroup_after_readable": after["readable"],
        "wall_seconds_to_exit": wall,
        "ru_maxrss_bytes_tree": usage.ru_maxrss * 1024,
        "cpu_user_seconds": usage.ru_utime, "cpu_system_seconds": usage.ru_stime,
        "poll_seconds": POLL_SECONDS, "samples": samples,
        "max_session_rss_sum_bytes": peak_sum, "max_process_hwm_bytes": peak_hwm, "max_session_processes": peak_count,
        "process_names": sorted(seen_names),
        "worker_first_rss_bytes": worker_first_rss,
        "boundary_pair_valid": pair_problem is None and args.step != "analysis", "boundary_pair_problem": pair_problem,
        "rss_at_individuals": ({str(b): {"worker_rss_bytes": boundaries[b]["worker_rss_bytes"],
                                         "session_rss_sum_bytes": boundaries[b]["session_rss_sum_bytes"]}
                                for b in BOUNDARIES} if args.step != "analysis" and pair_problem is None else None),
        "tool_stdout_category": stream_category(record / "tool_stdout.txt", "stdout"),
        "tool_stderr_category": stream_category(record / "tool_stderr.txt", "stderr"),
        "out_dir_bytes": tree_bytes(out), "sealed_dir_bytes": tree_bytes(out / "sealed"),
        "record_dir_bytes_before_this_file": tree_bytes(record),
        "monitor_self_maxrss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
    })
    write_record(record, result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
