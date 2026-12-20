"""実験 0045 ③ の外部の計測と監督、外部の受理の機械的な照合（道具の外の一つの版。容量の試験・smoke・本番・解析で同じものを使う）。

関門の monitor v3（approvals/gate.json の procedure に全文と SHA-256 を固定したもの）を、承認の記録の道と段の名前だけを引数に
した一つの版にした。各段の承認の記録は、このファイルの SHA-256（道具のファイルの一つ、monitor_sha256）で参照する。

【計測（既定）】study3.py の段を、新しいセッションで一度だけ起動し、起動から終了までの経過と資源を測って --record の場所の
external.json に書く。上限（固定の設計の resource_limits：段ごとの時間、各プロセス 2 GiB、全プロセスの和 4 GiB、記録 1 GB）を
越えたときは、このセッションのプロセスだけを止める。
- 実効の cgroup：/proc/self/mountinfo と /proc/self/cgroup から、v1 の memory 階層と、memory を制御する v2（根の
  cgroup.controllers に memory がある cgroup2）を探し、自分の cgroup と祖先のすべての階の上限と使用を読む。取り付けの根が "/"
  でない（祖先が見えない）ときは hidden_ancestors として記録して起動しない。途中の階のファイルがないときは「分からない」として
  起動しない。ないのを許すのは、本当の v2 の根（取り付けの根が "/" の階層の根）の memory.max だけ
- 容量の取得の失敗を 0 と扱わない：/proc の status で VmRSS・VmHWM の両方がないときだけ、そのプロセスを pidfd で押さえ、
  stat の形・セッション番号・生まれた時刻を状態より先に確かめながら、回数と一覧に共通の期限を限って読み直す
  （EXIT_RECHECK_*。期限は読み直しの前と成功を採る直前に照らす）。消えた（stat がない・同じプロセスのゾンビ・終わりかけ）と
  確かめたときだけ数えず、両方の値が戻ればその値を使う。片方だけ読めた・期限や回数の中で解けない・同一性の不一致・権限や
  読み取りや形の誤りは、その時点で読めない（proc_unreadable）として止める。状態（R など）やコマンドの名前では無視しない。
  monitor 自身の RSS を読めない・形が違うときは monitor_self_unreadable として止める。ディスクの大きさは、--out・--record（この計測の記録）・
  解析の --input の和で見る（固定の範囲）。どれかの stat・一覧に失敗したら止める（disk_unreadable）。まだない --out は 0 バイト
- 止めるのは、このセッション（起動した子のセッション番号）で、子より後に生まれたプロセスだけ。子の生まれた時刻が読めない
  （born が None）ときは止めない（identity_unknown を記録して受理しない）。止める直前に pidfd でプロセスを押さえ、セッション
  番号と生まれた時刻を読み直し、その pidfd が生きていることを確かめてから、その pidfd にだけ SIGKILL を送る
- 終わりに monitor_verdict（clean と問題の区分の列）を書く。終わりの値が null、子の cgroup が monitor と違う、OOM の停止の数が
  増えた・分からない、プロセスが残った、上限を越えた、monitor が止めた、のどれかなら clean でなく、終了の値は 0 でない（3）
読むのは /proc の stat・status（名前は status の Name 欄）・cgroup、/proc/meminfo、/proc/self/mountinfo、cgroup のメモリの上限・使用・OOM の数、
ディスクの空き、決めた場所のファイルの大きさ（lstat）と「individual_」で始まる名前の数、承認の記録とこのファイルの SHA-256
（バイトの SHA-256 だけ）、study3.py の stdout と stderr（決めた区分に機械的に分けるだけで、中身を記録・表示しない）。
seed を選ばず、道具の引数と出力に手を加えない。

【capacity2 の起動側（precheck・launch）】容量の試験に限る一回限りの変更（#233 の受理版 v0.3 §7・§9.5）。capacity2 の本実行は
次の順で行う（サブコマンドは precheck・launch・accept だけ。dry run は計測の口に --no-execute を付けたもの）：
1. commands 2：`monitor_0045.py precheck --repo … --step capacity2 --approval … --out <本実行の --out> --w-remaining <W>
   --record <commands 2 の記録>`。道具の照合（study3.prepare の for_launch）と P4（この時点）が通れば precheck.json を書く
2. commands 3（dry run）：`monitor_0045.py --repo … --step capacity2 --approval … --out <別の場所> --record <dry run の記録>
   --no-execute`。直後に、その external.json の SHA-256 を手順で保存する
3. commands 3b と札：`monitor_0045.py launch … --record <本実行の記録> --precheck-record … --dry-run-record …
   --dry-run-monitor-exit <dry run の monitor の終了の値> --dry-run-sha256 <保存した値> --w-remaining <W>`。道具の照合を
   もう一度行い、P4（この時点）、commands 2 の記録（同じ HEAD・承認の記録・monitor・固定の設計・--out、dry run より前）、
   dry run の記録（一度読んだバイトで判定と SHA-256。保存した値と同じ）、正本、走らせる場所、資源を確かめる。どれかが欠ければ
   push も monitor の起動もしない（2）。そのうえで正本に一度きりの起動の札（study3.LAUNCH_REF。作成だけを許す形）を作り、今回
   作ったと確かめられたときだけ、同じプロセスの中で計測の口（run）を一度呼び、一度だけ使える札（launch.json のバイトを含む）を
   渡す。run は監督の前に札を使い、study3.launch_marker_problems で全欄と札のバイトを照らしてから、札の元の値（記録しない）を
   子の study3.py にだけ環境で渡す。study3.py と受理の C3 も同じ関数で照らす
計測の口を直接に起動した capacity2 の本実行は拒む。札を取った後は、どの終わり方でも再挑戦しない（6・7・8・9）。8 は、
本実行用の monitor は起動したが、子の study3.py を起動する前に拒否したもの。dry run は札を読み書きしない。旧段 capacity は、
計測・precheck・launch・accept のどの口でも扱わない。

【外部の受理（accept）】走らせた後に、決めた規則（RULES・ACCEPT_CHECKS）だけで分類（OUTCOME_CLASSES）と C1〜C8・上限・監督の
真偽を機械的に決め、外部の受理の記録（study3.EXTERNAL_KEYS の欄だけ）と、main に置く記録（records_for_main）を --dest に書く。
monitor の stdout・stderr は空かどうかだけを見る（中身を読まない）。封印は道具と同じ方法（gate.Sealed.digest）で計算し直し、
一致の真偽だけを出す。資源の生の値は main に置かない（上限の真偽だけ）。結果を見て分類を変えない。
"""

import argparse
import datetime
import errno
import hashlib
import importlib.util
import json
import math
import os
import platform
import re
import resource
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

POLL_SECONDS = 0.05
DISK_EVERY_POLLS = 10
EXP = "experiments/0045_k4_forward_gate"
TOOL = f"{EXP}/study3.py"
FIXED = f"{EXP}/fixed_before_gate.json"
MONITOR_REL = f"{EXP}/monitor_0045.py"
STEPS = ("capacity", "capacity2", "smoke", "main", "analysis")
WALL_KEY = {"capacity": "capacity_test", "capacity2": "capacity_test", "smoke": "smoke", "main": "main_measurement",
            "analysis": "analysis"}
LAUNCH_STEPS = ("capacity2",)              # 本実行は launch（起動側）を通してだけ起動する段（変更文書 §7）
RETIRED_STEPS = ("capacity",)              # 旧段：monitor の口（計測・launch・accept）でも永久に扱わない（変更文書 §5）
LAUNCH_INTENT_NAME = "anima-0045-capacity2-launch-intent.json"   # この clone で札の取得を試みた印（git の管理の場所）
DISK_MARGIN = 500_000_000                  # 始める前に、記録の上限に加えて空いていなければならない分
BOUNDARIES = (1, 2)                        # 封印の個体の記録の数：1 個体目・2 個体目が書かれた標本（測定の段だけ）
STATUSES = ("completed", "invalid", "failed", "unconfirmed")
V1_UNLIMITED = 1 << 62                     # v1 の上限はこれ以上なら上限なし（9223372036854771712 など）
EXIT_CLEAN, EXIT_REFUSED, EXIT_NOT_CLEAN, EXIT_MONITOR_ERROR = 0, 2, 3, 4
# launch の終了の値（変更文書 §7）。2 ＝ 札の前の拒否（一回性を消費しない。push も monitor の起動もしない）。ほかは再挑戦しない：
# 6 ＝ 札を取れなかった（既にある・変化なし・拒まれた・取り合いに負けた）。この呼び出しは起動しない。勝った側の受理に影響しない
# 7 ＝ 札の取得の成否か、今回作ったことを確かめられない。起動したものとして扱い、再挑戦せず案Ⅰで終える（正本に札が見えなくても）
# 8 ＝ 札を今回取り、本実行用の monitor（計測の口）を起動した後に、monitor が子の study3.py を起動する前に拒否した。消費済み
#      （monitor は起動済み、study3.py は起動していない。monitor が external.json に記録する）
# 9 ＝ この clone で札の取得を既に試みた印がある（同じ clone の再試行を拒む。push をしない）
EXIT_LAUNCH_NOT_TAKEN, EXIT_LAUNCH_UNKNOWN, EXIT_LAUNCH_CONSUMED, EXIT_LAUNCH_ATTEMPTED = 6, 7, 8, 9
STOP_WAIT_SECONDS = 10.0                   # 止めた後に直接の子の終わりを待つ上限（越えたら未確定として記録し、待ち続けない）
# VmRSS・VmHWM が欠けたプロセスの読み直しの限り：一つのプロセスに 200 回・1 ms ごと、一回の一覧に合わせて 0.5 秒まで。
# 終わりかけのプロセス（mm を放した後、ゾンビになる前）の欠測を、消えたと確かめて解くため。解けなければ読めないとして止める
EXIT_RECHECK_TRIES = 200
EXIT_RECHECK_WAIT_SECONDS = 0.001
EXIT_RECHECK_BUDGET_SECONDS = 0.5
# 固定の 1 GB の範囲のうち、計り終えた後に書くものの予約（実測で照らす）：monitor の external.json と、受理の出力
RECORD_RESERVE_BYTES = 1_000_000
ACCEPT_RESERVE_BYTES = 1_000_000
ATTEMPTS = f"{EXP}/attempts"

# 終わりに null であってはいけない値（monitor_verdict）
FINAL_KEYS = ("exit_code", "wall_seconds_to_exit", "ru_maxrss_bytes_tree", "max_process_hwm_bytes",
              "max_session_rss_sum_bytes", "monitor_self_maxrss_bytes", "out_dir_bytes", "sealed_dir_bytes",
              "record_dir_bytes", "disk_total_bytes", "oom_kills_before", "oom_kills_after")
LIMIT_KEYS = ("per_process", "total", "wall", "disk", "monitor")

# ---- 外部の受理の規則（結果の前に決めたもの。実装と契約テストが同じ表を使う） ----------------------------------------
OUTCOME_CLASSES = ("not_started", "refused_before_claim", "accepted_completed", "not_accepted", "invalid", "failed",
                   "unconfirmed", "monitor_abnormal")
SUPERVISION_KEYS = ("monitor_exit_clean", "monitor_stdout_empty", "monitor_stderr_empty", "external_record_present",
                    "remnants_external_readable", "remnants_external_zero", "monitor_verdict_clean")
# 受理の時の残りのプロセスの確かめ：読めた残り 0 かつ読めなかった 0 → 成立（readable 真・zero 真）、読めなかったものがある・
# 対象のセッションが分からない → 確認不能（readable 偽）、残りがある → 不成立（zero 偽）。どれも成立でなければ受理しない
CANONICAL_STATES = ("present", "absent", "unknown")   # 正本の札：ある・ない・取得できない（取得できないのを「ない」にしない）
ACCEPT_CHECKS = {
    "C1": "監督：supervision の真偽がすべて真（受理の時の残りのプロセスが、読めなかったもの 0 で残り 0）、started が真、道具の"
          "終了の値 0、stopped_by_monitor が null、直接の子の終わりを確かめた（child_stopped）、終了後に残ったプロセスが 0"
          "（leftover_after_exit と remaining_after_leftover_stop）",
    "C2": "出力の区分：道具の stdout が json_status_completed、stderr が empty",
    "C3": "同一性：external.json の repo_head が手元の札の head、approval_sha256 がその head の承認の記録の SHA-256 で札の "
          "approval_sha256 と同じ、monitor_sha256 が承認の記録の monitor_sha256 と同じ、command が決めた起動の命令",
    "C4": "公開の報告：道具の stdout がちょうど一行の JSON で、--out/public_report.json と完了の記録の public と同じ。段の公開の"
          "形（study3._public_ok）",
    "C5": "手元の記録と正本の札：手元の札と完了の記録のちょうど二つ。欄の組・段・状態・事前登録。final_check の欄と measured_at が "
          "after_push。正本の札の先端が shared_attempt_commit、木が [attempt.completed.json, claim.json]、blob が手元の記録"
          "（shared_attempt_commit・final_check を除く）と札（shared_claim_commit を除く）と同じ、親が shared_claim_commit で"
          "木が [claim.json]、その親が repo_head。札の承認の欄（GO・測定の commit・環境・照合のファイル・道具）が承認の記録と同じ",
    "C6": "封印：道具と同じ方法で計算し直した SHA-256 が完了の記録の sealed_sha256 と同じ。sealed_dir_bytes が "
          "final_check.sealed_bytes と同じ",
    "C7": "数の形と整合：final_check の 4 量と external.json の上限の照合に使う数が、真偽値でない有限の数で 0 より大きい。"
          "peak_rss_bytes ≤ peak_rss_bytes_total。wall_seconds_to_exit ≥ final_check.wall_seconds − 0.0005",
    "C8": "limits_within の全部が真",
}
LIMIT_RULES = {
    "per_process": "max(ru_maxrss_bytes_tree, max_process_hwm_bytes, monitor_self_maxrss_bytes, final_check.peak_rss_bytes)"
                   " ≤ 各プロセスの上限",
    "total": "max(final_check.peak_rss_bytes_total, max_session_rss_sum_bytes) ＋ monitor_self_maxrss_bytes ≤ 全プロセスの和の上限",
    "wall": "wall_seconds_to_exit ≤ 段の時間の上限",
    "disk": "monitor の終わり：disk_total_bytes（--out・--record・手元の attempts・解析の --input の和）＋ RECORD_RESERVE_BYTES"
            "（後に書く external.json の予約）≤ 記録の上限、sealed_dir_bytes ≤ 記録の上限（どちらも null でない）。受理の時："
            "同じ範囲を計り直した和（external.json を含む）＋ monitor の stdout・stderr の大きさ ＋ ACCEPT_RESERVE_BYTES"
            "（受理の出力の予約。書く前に実際の大きさが予約の中と確かめる）≤ 記録の上限",
    "monitor": "stopped_by_monitor が null で、monitor_verdict が clean",
}
RECORDS_FOR_MAIN = {   # 分類 → main に置く記録（ないものは補わない）
    "accepted_completed": ("claim", "attempt_without_final_check", "external"),
    "invalid": ("claim", "attempt_without_final_check", "external"),
    "failed": ("claim", "attempt_as_written", "external"),
    "not_accepted": ("claim", "external"),
    "unconfirmed": ("claim", "external"),
    "monitor_abnormal": ("claim", "external"),
    "not_started": (),
    "refused_before_claim": (),
}
REPORTABLE_EXTERNAL = ("started", "refused", "exit_code", "stopped_by_monitor", "stopped_processes",
                       "remaining_after_stop", "leftover_after_exit", "remaining_after_leftover_stop",
                       "max_session_processes", "mem_total_bytes", "mem_available_bytes_at_start",
                       "disk_free_bytes_at_start", "cpu_count", "limits", "cgroup_effective_limit", "monitor_verdict",
                       "launch")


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


def _v2_controls_memory(mount: str) -> bool | None:
    try:
        return "memory" in Path(mount, "cgroup.controllers").read_text().split()
    except OSError:
        return None


def effective_cgroup(proc: Path = Path("/proc/self")) -> dict:
    """自分の cgroup と祖先のメモリの上限・使用・余裕。見えない・読めない階は fail-closed の材料として記録する。"""
    try:
        mounts = parse_mountinfo((proc / "mountinfo").read_text())
        paths = parse_cgroup((proc / "cgroup").read_text())
    except OSError:
        return {"readable": False, "reason": "mountinfo_or_cgroup_unreadable", "levels": [], "hierarchies": []}
    levels, hierarchies, reasons = [], [], []
    for m in mounts:
        if m["fstype"] == "cgroup" and "memory" in m["options"] and "memory" in paths:
            version, own_path, files = "v1", paths["memory"], ("memory.limit_in_bytes", "memory.usage_in_bytes")
        elif m["fstype"] == "cgroup2" and "" in paths:
            controls = _v2_controls_memory(m["mount"])
            if controls is None:
                hierarchies.append({"version": "v2", "mount": m["mount"], "root": m["root"], "memory": None})
                reasons.append("v2_controllers_unreadable")
                continue
            if not controls:                                  # この v2 の階層は memory を制御しない（v1 との混在）
                hierarchies.append({"version": "v2", "mount": m["mount"], "root": m["root"], "memory": False})
                continue
            version, own_path, files = "v2", paths[""], ("memory.max", "memory.current")
        else:
            continue
        hidden = (m["root"].rstrip("/") or "/") != "/"
        chain = _chain(m["mount"], m["root"], own_path)
        hierarchies.append({"version": version, "mount": m["mount"], "root": m["root"], "memory": True,
                            "hidden_ancestors": hidden})
        if hidden:
            reasons.append("hidden_ancestors")                 # 取り付けの根より上の祖先の上限が見えない
        if chain is None:
            reasons.append("path_outside_mount_root")
            continue
        for depth, d in enumerate(chain):
            is_root = depth == len(chain) - 1 and not hidden
            present = (d / files[0]).exists()
            if version == "v2" and is_root and not present:
                continue                                    # 本当の v2 の根には memory.max がない（上限なし）
            limit, usage = _read_number(d / files[0]), _read_number(d / files[1])
            levels.append({"version": version, "path": str(d), "own": depth == 0, "present": present,
                           "limit": limit, "usage": usage})
    if not levels and not reasons:
        return {"readable": False, "reason": "no_memory_controller_visible", "levels": [], "hierarchies": hierarchies}
    own_bad = [lv for lv in levels if lv["own"] and (not lv["present"] or lv["limit"] is None or lv["usage"] is None)]
    any_bad = [lv for lv in levels if not lv["present"] or lv["limit"] is None or lv["usage"] is None]
    if own_bad:
        reasons.insert(0, "own_level_unreadable")
    elif any_bad:
        reasons.insert(0, "level_unreadable")                  # 途中の階のファイルがない・読めない：分からない
    if not any(lv["own"] for lv in levels) and "own_level_unreadable" not in reasons:
        reasons.append("own_level_unreadable")
    numeric = [lv for lv in levels if isinstance(lv["limit"], int) and lv["limit"] < V1_UNLIMITED]
    limit = min((lv["limit"] for lv in numeric), default=None)
    headroom = min((lv["limit"] - lv["usage"] for lv in numeric if isinstance(lv["usage"], int)), default=None)
    return {"readable": not reasons, "reason": reasons[0] if reasons else None, "reasons": reasons, "levels": levels,
            "hierarchies": hierarchies, "effective_limit": limit, "min_headroom": headroom}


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


def _read_status(pid: str) -> tuple[int | None, int | None, str]:
    """/proc/<pid>/status の一回の読みから、VmRSS・VmHWM（バイト。ない欄は None）とプロセスの名前（Name 欄）。
    名前を別のファイル（comm）から読まないので、値を得た後に名前の読みが失敗して、得た値（上限の超過を含む）を失う
    ことがない。Name 欄がない・値の形が違うときは ValueError（読めない）。"""
    rss = hwm = name = None
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            rss = int(line.split()[1]) * 1024
        elif line.startswith("VmHWM:"):
            hwm = int(line.split()[1]) * 1024
        elif line.startswith("Name:"):
            name = line.split(":", 1)[1].strip()
    if not name:
        raise ValueError("status に Name 欄がない")
    return rss, hwm, name


def _recheck_once(pid: str, fd: int, sid: int, born: int) -> tuple:
    """押さえたプロセスを一度読み直す。stat の形・sid・生まれた時刻を先に確かめ、その後で状態を見る。
    ("values", rss, hwm, comm)：同じプロセスの両方の値。("missing",)：まだ両方欠けて生きている。("gone",)：消えた
    （stat がない、同じプロセスがゾンビ・終わりかけ、status がなく pidfd も ESRCH）。("unreadable",)：権限・読み取り・
    形の誤り、同一性の不一致、片方だけの欠測、値はあるが押さえたプロセスのものと確かめられない。"""
    try:
        fields = _stat_fields(pid)
    except (FileNotFoundError, ProcessLookupError):
        return ("gone",)
    except OSError as exc:
        return ("gone",) if exc.errno in (errno.ENOENT, errno.ESRCH) else ("unreadable",)
    except (ValueError, IndexError):
        return ("unreadable",)                                   # stat の形の誤り（閉じ括弧がないなど）
    try:
        state, this_sid, this_born = fields[0], int(fields[3]), int(fields[19])
    except (ValueError, IndexError):
        return ("unreadable",)
    if this_sid != sid or this_born != born:
        return ("unreadable",)                                   # 同じプロセスと確かめられない（状態を見る前に）
    if state in ("Z", "X", "x"):
        return ("gone",)
    try:
        rss, hwm, comm = _read_status(pid)
    except (FileNotFoundError, ProcessLookupError):
        try:
            signal.pidfd_send_signal(fd, 0)
        except ProcessLookupError:
            return ("gone",)
        except OSError:
            return ("unreadable",)
        return ("unreadable",)                                   # status がないのにプロセスは生きている
    except OSError as exc:
        if exc.errno not in (errno.ENOENT, errno.ESRCH):
            return ("unreadable",)
        try:
            signal.pidfd_send_signal(fd, 0)
        except ProcessLookupError:
            return ("gone",)
        except OSError:
            return ("unreadable",)
        return ("unreadable",)
    except (ValueError, IndexError):
        return ("unreadable",)
    try:
        signal.pidfd_send_signal(fd, 0)                          # 読んだものが、押さえたプロセスのものであること
    except ProcessLookupError:
        return ("gone",) if rss is None and hwm is None else ("unreadable",)
    except OSError:
        return ("unreadable",)
    if rss is not None and hwm is not None:
        return ("values", rss, hwm, comm)
    if rss is None and hwm is None:
        return ("missing",)
    return ("unreadable",)                                       # 片方だけ読めた：既知の値を捨てずに止める


def _settle_missing(pid: str, sid: int, born: int, deadline: float) -> tuple:
    """VmRSS・VmHWM の両方が欠けたプロセスだけを、pidfd で押さえ、回数（EXIT_RECHECK_TRIES）と、一覧に共通の期限
    （deadline）を限って読み直す。期限は、pidfd を取る前、各回の読み直しの前、消えた・値を採る直前に照らし、残りの時間を
    越えて待たず、最後の回の後は待たない。期限を過ぎたもの・回数の中で解けないもの・_recheck_once が読めないとした
    ものは ("unreadable",)。"""
    if time.monotonic() >= deadline:
        return ("unreadable",)
    if not (hasattr(os, "pidfd_open") and hasattr(signal, "pidfd_send_signal")):
        return ("unreadable",)
    try:
        fd = os.pidfd_open(int(pid))
    except ProcessLookupError:
        return ("gone",) if time.monotonic() < deadline else ("unreadable",)
    except OSError:
        return ("unreadable",)
    try:
        for attempt in range(EXIT_RECHECK_TRIES):
            if time.monotonic() >= deadline:
                return ("unreadable",)                           # pidfd を取る間・待つ間に期限が来た：読み直さない
            outcome = _recheck_once(pid, fd, sid, born)
            if outcome[0] == "unreadable":
                return outcome
            if time.monotonic() >= deadline:
                return ("unreadable",)                           # 期限の後の成功は採らない
            if outcome[0] in ("values", "gone"):
                return outcome
            if attempt + 1 < EXIT_RECHECK_TRIES:                 # 最後の回の後は待たない
                time.sleep(min(EXIT_RECHECK_WAIT_SECONDS, max(0.0, deadline - time.monotonic())))
        return ("unreadable",)
    finally:
        os.close(fd)


def session_processes(sid: int, born_after: int | None = None, settled: dict | None = None) -> tuple[list[dict], int]:
    """同じセッションで（born_after があれば、その時刻以後に生まれた）生きているプロセスと、読めなかった数。
    すでに消えたプロセス（ENOENT・ESRCH・ゾンビ）は数えない。VmRSS・VmHWM の両方がないものだけを _settle_missing で、
    同一性を確かめ、一覧に共通の期限の中で読み直し、消えたと確かめたものだけ数えない。片方だけ読めたもの・解けないもの・
    権限や読み取りや形の誤り・同一性の不一致は、読めないと数える（0 と扱わない）。
    settled があれば、読み直しで解けた数を {"gone": n, "values": m} に足す（技術の記録のため）。"""
    found, unreadable = [], 0
    deadline = time.monotonic() + EXIT_RECHECK_BUDGET_SECONDS
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            fields = _stat_fields(entry)
            if int(fields[3]) != sid or fields[0] in ("Z", "X", "x"):
                continue
            born = int(fields[19])
            if born_after is not None and born < born_after:
                continue
            rss, hwm, comm = _read_status(entry)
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
        if (rss is None) != (hwm is None):
            unreadable += 1                                  # 片方だけ読めた：既知の値（上限の超過を含む）を捨てずに止める
            continue
        if rss is None:
            state = _settle_missing(entry, sid, born, deadline)
            if settled is not None and state[0] in ("gone", "values"):
                settled[state[0]] = settled.get(state[0], 0) + 1
            if state[0] == "gone":
                continue
            if state[0] != "values":
                unreadable += 1                              # 生きているのに読めない・解けない：0 と扱わない
                continue
            rss, hwm, comm = state[1], state[2], state[3]
        found.append({"pid": int(entry), "comm": comm, "rss": rss, "hwm": hwm, "born": born})
    return found, unreadable


def kill_verified(pid: int, sid: int, born: int) -> bool:
    """pidfd で押さえてから、セッション番号と生まれた時刻を読み直し、その pidfd が生きていることを確かめて SIGKILL を送る。
    どれかが合わない・確かめられないときは送らない（ほかのプロセスに送らない）。"""
    if not (hasattr(os, "pidfd_open") and hasattr(signal, "pidfd_send_signal")):
        return False
    try:
        fd = os.pidfd_open(pid)
    except OSError:
        return False
    try:
        fields = _stat_fields(str(pid))
        if int(fields[3]) != sid or int(fields[19]) < born:
            return False
        signal.pidfd_send_signal(fd, 0)                     # 読んだ stat が、押さえたプロセスのものであること
        signal.pidfd_send_signal(fd, signal.SIGKILL)
        return True
    except (OSError, ValueError, IndexError):
        return False
    finally:
        os.close(fd)


def stop_session(sid: int, born_after: int | None) -> dict:
    """このセッションの（子より後に生まれた）プロセスだけを止める。送った数と、送った後に残った数を分ける。
    born_after が None なら止めない（identity_unknown）。"""
    if born_after is None:
        procs, unreadable = session_processes(sid, None)
        return {"found_or_stopped": 0, "remaining": len(procs), "unreadable": unreadable, "identity_unknown": True}
    signalled: set[int] = set()
    for _ in range(50):
        procs, _bad = session_processes(sid, born_after)
        if not procs:
            break
        for p in procs:
            if kill_verified(p["pid"], sid, born_after):
                signalled.add(p["pid"])
        time.sleep(0.02)
    remaining, unreadable = session_processes(sid, born_after)
    return {"found_or_stopped": len(signalled), "remaining": len(remaining), "unreadable": unreadable,
            "identity_unknown": False}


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


def scope_bytes(path: Path, required: bool = False) -> int | None:
    """決めた範囲の一つの場所の大きさ。まだない場所は、なくてよいとき（required が偽：起動の前に作られていない --out など）
    だけ 0。あるはずの場所がない・実のディレクトリでない・読めないなら None（0 と扱わない）。"""
    if not os.path.lexists(path):
        return None if required else 0
    if path.is_symlink() or not path.is_dir():
        return None
    return tree_bytes(path)


def disk_total(paths: list[Path], required: set[Path] | frozenset[Path] = frozenset()) -> int | None:
    """固定の範囲（--out・--record・手元の attempts・解析の --input）の大きさの和。どれかが読めない・あるはずの場所が
    消えたなら None。"""
    total = 0
    for p in paths:
        b = scope_bytes(p, p in required)
        if b is None:
            return None
        total += b
    return total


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


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def monitor_limits_within(r: dict, limits: dict, final_check: dict | None = None) -> dict:
    """上限の各項目の真偽（LIMIT_RULES）。欠ける・数でないなら偽。final_check があれば、その量も式に入れる。"""
    fc = final_check or {}
    per = [r.get("ru_maxrss_bytes_tree"), r.get("max_process_hwm_bytes"), r.get("monitor_self_maxrss_bytes")]
    tot = [r.get("max_session_rss_sum_bytes")]
    if final_check is not None:
        per.append(fc.get("peak_rss_bytes"))
        tot.append(fc.get("peak_rss_bytes_total"))
    own = r.get("monitor_self_maxrss_bytes")
    verdict = r.get("monitor_verdict")
    return {
        "per_process": all(_num(x) for x in per) and max(per) <= limits["per_process_bytes"],
        "total": all(_num(x) for x in tot) and _num(own) and max(tot) + own <= limits["total_bytes"],
        "wall": _num(r.get("wall_seconds_to_exit")) and r["wall_seconds_to_exit"] <= limits["deadline_seconds"],
        "disk": _num(r.get("disk_total_bytes")) and _num(r.get("sealed_dir_bytes"))
                and r["disk_total_bytes"] + RECORD_RESERVE_BYTES <= limits["disk_bytes"]
                and r["sealed_dir_bytes"] <= limits["disk_bytes"],
        "monitor": r.get("stopped_by_monitor") is None and (verdict is None or verdict.get("clean") is True),
    }


def monitor_verdict(r: dict, limits: dict) -> dict:
    """monitor 自身の判定。clean でなければ終了の値を 0 にしない。問題は決めた区分の名前だけ（値を入れない）。"""
    problems = []
    if not r.get("started"):
        return {"clean": False, "problems": ["not_started"]}
    problems += [f"final_null_{k}" for k in FINAL_KEYS if not _num(r.get(k))]
    if r.get("child_cgroup_same_as_monitor") is not True:
        problems.append("child_cgroup_not_same_or_unknown")
    before, after = r.get("oom_kills_before"), r.get("oom_kills_after")
    if _num(before) and _num(after) and after != before:
        problems.append("oom_kills_increased")
    if r.get("cgroup_after_readable") is not True:
        problems.append("cgroup_after_unreadable")
    if r.get("stopped_by_monitor") is not None:
        problems.append("stopped_by_monitor")
    for key in ("remaining_after_stop", "remaining_after_leftover_stop", "unreadable_at_stop", "leftover_after_exit"):
        if r.get(key) != 0:
            problems.append(f"processes_{key}")
    if r.get("identity_unknown") is not False:
        problems.append("identity_unknown")
    if r.get("child_stopped") is not True:
        problems.append("child_not_stopped")             # 直接の子の終わりを有限の時間の中で確かめられなかった
    within = monitor_limits_within({**r, "monitor_verdict": None}, limits)
    problems += [f"limit_{k}" for k in ("per_process", "total", "wall", "disk") if within[k] is not True]
    return {"clean": not problems, "problems": problems}


def tool_command(repo: Path, step: str, out: Path, inp: Path | None, execute: bool) -> list[str]:
    command = [sys.executable, "-I", str(repo / TOOL), "--step", step]
    if execute:
        command.append("--execute")
    command += ["--out", str(out)]
    if inp is not None:
        command += ["--input", str(inp)]
    return command


class Ticket:
    """launch が今回作った正本の起動の札（ref・commit・launch.json のバイト）と、その札の token の元の値。プロセスの中だけで
    渡す（token は記録しない）。
    一度だけ使える（consume が真を返すのは最初の一度だけ。run は監督の前に使い、二度目の run は起動しない）。"""

    __slots__ = ("_used", "commit", "marker", "ref", "token")

    def __init__(self, ref: str, commit: str, token: str, marker: bytes = b"") -> None:
        self.ref, self.commit, self.token, self.marker, self._used = ref, commit, token, marker, False

    def consume(self) -> bool:
        first, self._used = not self._used, True
        return first


def run(argv: list[str] | None = None, *, ticket: Ticket | None = None, tool=None, git=None) -> int:
    """計測と監督。capacity2 の本実行（--no-execute なし）は、launch が今回作った札（ticket）があるときだけ走る。ticket は
    コマンドの口からは渡せない（直接の起動を拒む）。tool・git は契約テストのためだけ。"""
    parser = argparse.ArgumentParser(description="0045 ③ の外部の計測と監督（一つの版）")
    parser.add_argument("--repo", type=Path, required=True, help="正本の main の専用の clone")
    parser.add_argument("--step", choices=STEPS, required=True)
    parser.add_argument("--approval", required=True, help="承認の記録の道（リポジトリの中。SHA-256 だけを記録する）")
    parser.add_argument("--out", type=Path, required=True, help="study3.py の --out（作業木の外の、空の場所）")
    parser.add_argument("--input", type=Path, help="解析の段だけ：study3.py の --input")
    parser.add_argument("--record", type=Path, required=True, help="この計測の記録の場所（まだない場所）")
    parser.add_argument("--no-execute", action="store_true", help="直前の確かめ：study3.py を --execute なしで起動する")
    args = parser.parse_args(argv)
    if args.step in RETIRED_STEPS:
        print("旧段 capacity は永久に走らない（変更文書 §5。代わりは capacity2）", file=sys.stderr)
        return EXIT_REFUSED
    if args.approval != f"{EXP}/approvals/study3_{args.step}.json":
        print("承認の記録の道が段と合わない", file=sys.stderr)
        return EXIT_REFUSED
    if (args.input is not None) != (args.step == "analysis"):
        print("--input は解析の段にだけ、必ず付ける", file=sys.stderr)
        return EXIT_REFUSED
    real_launch = args.step in LAUNCH_STEPS and not args.no_execute
    if real_launch and ticket is None:
        print("capacity2 の本実行は、起動側（monitor_0045.py launch）を通してだけ起動する", file=sys.stderr)
        return EXIT_REFUSED
    if ticket is not None and not real_launch:
        print("起動の札は capacity2 の本実行にだけ使う（dry run は札を読み書きしない）", file=sys.stderr)
        return EXIT_REFUSED
    repo, out, record = args.repo.resolve(), args.out.resolve(), args.record.resolve()
    inp = None if args.input is None else args.input.resolve()
    record.mkdir(parents=True, exist_ok=False)
    os.chmod(record, 0o700)
    limits = limits_of(json.loads((repo / FIXED).read_text(encoding="utf-8")), args.step)
    command = tool_command(repo, args.step, out, inp, not args.no_execute)
    scopes = [out, record, repo / ATTEMPTS] + ([inp] if inp is not None else [])
    cgroup = effective_cgroup()
    result = {
        "monitor": "monitor_0045 (study3 common v2)", "monitor_sha256": sha256_bytes(Path(__file__).resolve()),
        "step": args.step, "approval_sha256": sha256_bytes(repo / args.approval),
        "fixed_sha256": sha256_bytes(repo / FIXED),
        "repo_head": subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True,
                                    check=False).stdout.strip(),
        "command": command, "disk_scope": [str(p) for p in scopes], "python": platform.python_version(),
        "kernel": platform.release(), "cpu_count": os.cpu_count(), "limits": limits, "cgroup": cgroup,
        "cgroup_effective_limit": cgroup.get("effective_limit"), "oom_kills_before": oom_kills(cgroup),
        "launch": None,
    }
    env = None
    if real_launch:                       # 監督の前に、札を一度だけ使い、正本のただ一枚の札と全欄を照らす（変更文書 §7）
        S3 = tool or _load_tool(repo)
        git = git or S3.Git(repo)
        fresh = ticket.consume()
        token_ok = isinstance(ticket.token, str) and re.fullmatch(r"[0-9a-f]{64}", ticket.token) is not None
        token_sha = S3.token_sha256(ticket.token) if token_ok else None
        marker_sha = hashlib.sha256(ticket.marker).hexdigest() if isinstance(ticket.marker, bytes) and ticket.marker \
            else None
        try:
            approval = json.loads((repo / args.approval).read_text(encoding="utf-8"))
            problems = S3.launch_marker_problems(
                git, commit=ticket.commit, head=result["repo_head"], approval_sha256=result["approval_sha256"],
                monitor_sha256=result["monitor_sha256"], digest=S3.PREREG_SHA256, token_sha256=token_sha,
                marker_sha256=marker_sha) if token_ok and marker_sha else ["token か札のバイトの形"]
            if approval.get("monitor_sha256") != result["monitor_sha256"]:
                problems.append("承認の記録の monitor と、この monitor が違う")
        except Exception:                 # noqa: BLE001 — 確かめられない：起動しない
            problems = ["起動の札を確かめられない"]
        verified = fresh and ticket.ref == S3.LAUNCH_REF and not problems
        result["launch"] = {"ref": ticket.ref, "commit": ticket.commit, "verified": verified, "token_sha256": token_sha,
                            "marker_sha256": marker_sha}
        if not verified:
            write_record(record, {**result, "started": False, "refused": "launch_ticket_unverified",
                                  "monitor_verdict": {"clean": False, "problems": ["not_started"]}})
            return EXIT_REFUSED
        env = {**os.environ, S3.LAUNCH_TOKEN_ENV: ticket.token}           # 子の study3.py にだけ（記録しない）
    try:
        mem = meminfo()
        result |= {"mem_total_bytes": mem.get("MemTotal"), "mem_available_bytes_at_start": mem.get("MemAvailable"),
                   "disk_free_bytes_at_start": shutil.disk_usage(out.parent if out.parent.exists() else record).free}
    except (OSError, ValueError, IndexError):
        pass
    refused = preflight(limits, out, record, cgroup)
    if refused:
        write_record(record, {**result, "started": False, "refused": refused,
                              "monitor_verdict": {"clean": False, "problems": ["not_started"]}})
        return EXIT_REFUSED
    try:
        return _supervise(result, command, repo, out, record, scopes, limits, args.step, env=env)
    except BaseException as exc:          # noqa: BLE001 — monitor 自体の異常：対象のセッションだけを止め、区分を残す
        sid, born = (result.get("session") or {}).get("sid"), (result.get("session") or {}).get("born")
        stop = stop_session(sid, born) if sid is not None else None
        try:
            write_record(record, {**result, "started": sid is not None, "monitor_error": type(exc).__name__,
                                  "stop_after_monitor_error": stop,
                                  "monitor_verdict": {"clean": False, "problems": ["monitor_error"]}})
        except BaseException:             # noqa: BLE001
            pass
        return EXIT_MONITOR_ERROR


def _same_cgroup(pid: int) -> bool | None:
    """子の cgroup が monitor と同じか（読めなければ None）。"""
    try:
        return Path(f"/proc/{pid}/cgroup").read_text() == Path("/proc/self/cgroup").read_text()
    except OSError:
        return None


def _open_child(pid: int) -> int | None:
    """起動した直接の子の pidfd（まだ wait していない自分の子なので、pid の使い回しはない）。開けなければ None。"""
    try:
        return os.pidfd_open(pid) if hasattr(os, "pidfd_open") else None
    except OSError:
        return None


def _kill_child(fd: int | None) -> bool:
    """直接の子だけに、その pidfd で SIGKILL を送る（同一性は pidfd が保つ）。送れたか、もう終わっていれば真。"""
    if fd is None or not hasattr(signal, "pidfd_send_signal"):
        return False
    try:
        signal.pidfd_send_signal(fd, signal.SIGKILL)
        return True
    except ProcessLookupError:
        return True
    except OSError:
        return False


def _reap(pid: int, seconds: float):
    """直接の子の終わりを、有限の時間だけ待つ。終わったら (status, usage)、待ちきれなければ None（待ち続けない）。"""
    deadline = time.monotonic() + seconds
    while True:
        got, status, usage = os.wait4(pid, os.WNOHANG)
        if got == pid:
            return status, usage
        if time.monotonic() >= deadline:
            return None
        time.sleep(0.02)


def _supervise(result: dict, command: list[str], repo: Path, out: Path, record: Path, scopes: list[Path],
               limits: dict, step: str, env: dict | None = None) -> int:
    started_at, t0 = now(), time.monotonic()
    peak_sum = peak_hwm = peak_count = samples = 0
    worker_first_rss, seen_names, stopped_reason = None, set(), None
    settled = {"gone": 0, "values": 0}                       # 欠測を読み直しで解いた数（技術の記録）
    own_unreadable = False
    stop = {"found_or_stopped": 0, "remaining": 0, "unreadable": 0, "identity_unknown": False}
    boundaries = {}
    optional = {out, out / "sealed"}                         # 起動の前にはないもの。一度あれば、その後はあるはず
    required = {p for p in scopes if p not in optional}
    status = usage = None
    child_stopped = True
    with open(record / "tool_stdout.txt", "xb") as stdout, open(record / "tool_stderr.txt", "xb") as stderr:
        proc = subprocess.Popen(command, cwd=repo, stdout=stdout, stderr=stderr, start_new_session=True, env=env)
        child_fd = _open_child(proc.pid)
        sid, born = proc.pid, start_time(proc.pid)
        result["session"] = {"sid": sid, "born": born}
        child_cgroup_same = _same_cgroup(sid)              # すぐ終わる子でも、起動の直後に一度読む
        try:
            while True:
                pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
                if pid == proc.pid:
                    break
                procs, unreadable = session_processes(sid, born, settled)
                samples += 1
                if child_cgroup_same is None:
                    child_cgroup_same = _same_cgroup(sid)
                try:
                    own = self_rss()
                except (OSError, ValueError, IndexError):
                    own, own_unreadable = 0, True                    # 読めない・形が違う：0 と扱わず、下で止める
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
                required |= {p for p in optional if os.path.lexists(p)}
                disk = disk_total(scopes, required) if samples % DISK_EVERY_POLLS == 0 else 0
                if born is None or child_fd is None:
                    stopped_reason = "identity_unknown"
                elif elapsed > limits["deadline_seconds"]:
                    stopped_reason = "deadline"
                elif unreadable:
                    stopped_reason = "proc_unreadable"
                elif own_unreadable:
                    stopped_reason = "monitor_self_unreadable"
                elif peak_hwm > limits["per_process_bytes"] or own > limits["per_process_bytes"]:
                    stopped_reason = "per_process_rss"
                elif total + own > limits["total_bytes"]:
                    stopped_reason = "total_rss"
                elif disk is None:
                    stopped_reason = "disk_unreadable"
                elif disk + RECORD_RESERVE_BYTES > limits["disk_bytes"]:
                    stopped_reason = "disk"
                if stopped_reason:
                    killed = _kill_child(child_fd)                   # 直接の子：pidfd で同一性を保ったまま
                    stop = stop_session(sid, born)                   # 群れ：同一性を確かめられたものだけ
                    reaped = _reap(proc.pid, STOP_WAIT_SECONDS)      # 無期限に待たない
                    if reaped is None:
                        child_stopped, status, usage = False, None, None
                    else:
                        status, usage = reaped
                    stop["child_signalled"] = killed
                    break
                time.sleep(POLL_SECONDS)
        finally:
            if child_fd is not None:
                os.close(child_fd)
    wall = time.monotonic() - t0
    ended_at = now()
    leftover = stop_session(sid, born)
    pair_problem = None
    if step != "analysis":
        if set(boundaries) != set(BOUNDARIES):
            pair_problem = "not_observed"
        elif boundaries[1]["sample"] == boundaries[2]["sample"]:
            pair_problem = "same_sample"
        elif not (boundaries[1]["exact"] and boundaries[2]["exact"]):
            pair_problem = "skipped_count"
        elif not (boundaries[1]["worker"] and boundaries[2]["worker"]):
            pair_problem = "no_worker"
    after = effective_cgroup()
    required |= {p for p in optional if os.path.lexists(p)}
    result.update({
        "started": True, "started_at": started_at, "ended_at": ended_at,
        "exit_code": None if status is None else os.waitstatus_to_exitcode(status),
        "stopped_by_monitor": stopped_reason, "child_stopped": child_stopped,
        "child_signalled": stop.get("child_signalled"),
        "stopped_processes": stop["found_or_stopped"], "remaining_after_stop": stop["remaining"],
        "leftover_after_exit": leftover["found_or_stopped"], "remaining_after_leftover_stop": leftover["remaining"],
        "unreadable_at_stop": stop["unreadable"] + leftover["unreadable"],
        "identity_unknown": bool(stop["identity_unknown"] or leftover["identity_unknown"] or born is None),
        "child_cgroup_same_as_monitor": child_cgroup_same,
        "oom_kills_after": oom_kills(after), "cgroup_after_readable": after["readable"],
        "wall_seconds_to_exit": wall,
        "ru_maxrss_bytes_tree": None if usage is None else usage.ru_maxrss * 1024,
        "cpu_user_seconds": None if usage is None else usage.ru_utime,
        "cpu_system_seconds": None if usage is None else usage.ru_stime,
        "poll_seconds": POLL_SECONDS, "samples": samples,
        "max_session_rss_sum_bytes": peak_sum, "max_process_hwm_bytes": peak_hwm, "max_session_processes": peak_count,
        "proc_missing_settled": dict(settled),
        "process_names": sorted(seen_names),
        "worker_first_rss_bytes": worker_first_rss,
        "boundary_pair_valid": pair_problem is None and step != "analysis", "boundary_pair_problem": pair_problem,
        "rss_at_individuals": ({str(b): {"worker_rss_bytes": boundaries[b]["worker_rss_bytes"],
                                         "session_rss_sum_bytes": boundaries[b]["session_rss_sum_bytes"]}
                                for b in BOUNDARIES} if step != "analysis" and pair_problem is None else None),
        "tool_stdout_category": stream_category(record / "tool_stdout.txt", "stdout"),
        "tool_stderr_category": stream_category(record / "tool_stderr.txt", "stderr"),
        "out_dir_bytes": scope_bytes(out, out in required),
        "sealed_dir_bytes": scope_bytes(out / "sealed", out / "sealed" in required),
        "record_dir_bytes": scope_bytes(record, True), "disk_total_bytes": disk_total(scopes, required),
        "record_reserve_bytes": RECORD_RESERVE_BYTES,
        "monitor_self_maxrss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
    })
    result["monitor_verdict"] = monitor_verdict(result, limits)
    data = (json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")
    if len(data) > RECORD_RESERVE_BYTES:                       # 予約を越える記録は書けない：clean にしない
        result["monitor_verdict"] = {"clean": False, "problems": result["monitor_verdict"]["problems"]
                                     + ["record_over_reserve"]}
    write_record(record, result)
    return EXIT_CLEAN if result["monitor_verdict"]["clean"] else EXIT_NOT_CLEAN


# ---- capacity2 の起動側（launch。変更文書 §7） -----------------------------------------------------------------------

DRY_RUN_ZERO_KEYS = ("stopped_processes", "leftover_after_exit", "remaining_after_stop",
                     "remaining_after_leftover_stop", "unreadable_at_stop")
PRECHECK_KEYS = {"experiment", "step", "prereg_sha256", "amendment_sha256", "repo_head", "approval_sha256",
                 "monitor_sha256", "fixed_sha256", "git_config", "out", "p4", "at", "ok"}


def _read_record(path: Path, limit: int = 1_000_000) -> bytes | None:
    """記録の file を一度だけ読む（symlink でない通常のファイル。大きすぎない）。読めなければ None。"""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size > limit:
            return None
        return f.read(limit + 1)


def dry_run_problems(dry: Path, *, repo: Path, step: str, head: str, approval_sha256: str, monitor_sha256: str,
                     fixed_sha256: str | None, monitor_exit: int | None, launch_out: Path,
                     expected_sha256: str | None) -> tuple[list[str], str | None, dict | None]:
    """本実行の前の dry run（commands 3：計測の口に --no-execute。サブコマンドはない）の記録の照合。(問題, SHA-256, 中身)。

    external.json を一度だけ読み、判定とその SHA-256 を同じバイトから作る。SHA-256 は、dry run の直後に手順で保存した値
    （expected_sha256。launch の --dry-run-sha256）とちょうど同じでなければならない。決めた欄だけを見る：同じ段・同じ clone の
    道具を --execute なしで（`--out` は本実行と別の場所）、同じ HEAD・承認の記録・monitor・固定の設計で起動し、道具の終了の値 0・
    stdout の区分 not_json（dry run の 1 行の知らせ）・stderr が空、監督の判定が clean（problems が空。道具が 0 でも監督が 3 に
    なる場合を通さない）、止めた・残った・読めないプロセスが 0、子の終わりを確かめた、同一性の不明なし、起動の時刻がある、
    起動の札に触れていない。monitor の終了の値（monitor_exit）は手順で受けた値を照らす（0 だけ）。
    """
    raw = None
    if not (dry.is_symlink() or not dry.is_dir()):
        raw = _read_record(dry / "external.json")
    if raw is None:
        return ["dry run の記録の場所か external.json が、実のディレクトリと通常のファイルでない・読めない"], None, None
    sha = hashlib.sha256(raw).hexdigest()
    try:
        ext = json.loads(raw)
    except ValueError:
        return ["dry run の external.json の形"], sha, None
    if not isinstance(ext, dict):
        return ["dry run の external.json の形"], sha, None
    problems = []
    if not (isinstance(expected_sha256, str) and sha == expected_sha256):
        problems.append("dry run の記録の SHA-256 が、直後に保存した値と違う")
    command = ext.get("command")
    try:
        dry_out = Path(command[command.index("--out") + 1])
        want = tool_command(repo, step, dry_out, None, False)
        if ext.get("step") != step or command[1:] != want[1:] or not Path(command[0]).name.startswith("python") \
                or dry_out == launch_out:
            problems.append("dry run の段・対象・引数（--execute なし・本実行と別の --out）")
    except (TypeError, ValueError, IndexError, AttributeError):
        problems.append("dry run の段・対象・引数（--execute なし・本実行と別の --out）")
    if ext.get("started") is not True or ext.get("refused") is not None or ext.get("exit_code") != 0 \
            or ext.get("tool_stdout_category") != "not_json" or ext.get("tool_stderr_category") != "empty":
        problems.append("dry run の道具が起動して終了の値 0・決めた出力の区分で終わっていない")
    verdict = ext.get("monitor_verdict")
    if not (isinstance(verdict, dict) and verdict.get("clean") is True and verdict.get("problems") == []) \
            or ext.get("stopped_by_monitor") is not None or any(ext.get(k) != 0 for k in DRY_RUN_ZERO_KEYS) \
            or ext.get("child_stopped") is not True or ext.get("identity_unknown") is not False or monitor_exit != 0:
        problems.append("dry run の監督の判定が clean でない（監督の終了の値 0・残り 0 でない）")
    if ext.get("repo_head") != head or ext.get("approval_sha256") != approval_sha256 \
            or ext.get("monitor_sha256") != monitor_sha256 or ext.get("fixed_sha256") != fixed_sha256:
        problems.append("dry run の HEAD・承認の記録・monitor・固定の設計が今と違う")
    if ext.get("launch") is not None:
        problems.append("dry run が起動の札に触れている")
    if not _aware_iso(ext.get("started_at")):
        problems.append("dry run の起動の時刻がない")
    return problems, sha, ext


def _aware_iso(value) -> datetime.datetime | None:
    try:
        t = datetime.datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None
    return t if t is not None and t.tzinfo is not None else None


def precheck_problems(path: Path, *, S3, step: str, head: str, approval_sha256: str, monitor_sha256: str,
                      fixed_sha256: str | None, out: Path,
                      expected_sha256: str | None) -> tuple[list[str], str | None, dict | None]:
    """commands 2 の記録（`monitor_0045.py precheck` が書いた precheck.json）の照合。(問題, SHA-256, 中身)。一度だけ読み、
    判定と SHA-256 を同じバイトから作る。SHA-256 は、commands 2 の直後に手順で保存した値（expected_sha256。launch の
    --precheck-sha256）とちょうど同じでなければならない（欠けた・違う比較値は通さない。基準を満たしたままの書き換えも通さない）。
    欄がちょうど PRECHECK_KEYS、ok が真、同じ段・事前登録・変更文書・HEAD・承認の記録・monitor・固定の設計・--out、git の実効の
    値、P4（commands 2 の時点。S3.p4_problems。計った場所が `--out` の親とちょうど同じ）、時差つきの時刻。"""
    raw = None if path.is_symlink() or not path.is_dir() else _read_record(path / "precheck.json")
    if raw is None:
        return ["commands 2 の記録がない・読めない"], None, None
    sha = hashlib.sha256(raw).hexdigest()
    problems = [] if isinstance(expected_sha256, str) and sha == expected_sha256 else \
        ["commands 2 の記録の SHA-256 が、作成の直後に保存した値と違う"]
    try:
        rec = json.loads(raw)
    except ValueError:
        return problems + ["commands 2 の記録の形"], sha, None
    if not isinstance(rec, dict) or set(rec) != PRECHECK_KEYS or rec["ok"] is not True:
        return problems + ["commands 2 の記録の欄か成否"], sha, None
    want = {"experiment": S3.EXPERIMENT, "step": step, "prereg_sha256": S3.PREREG_SHA256,
            "amendment_sha256": S3.AMENDMENT_SHA256, "repo_head": head, "approval_sha256": approval_sha256,
            "monitor_sha256": monitor_sha256, "fixed_sha256": fixed_sha256, "git_config": S3.GIT_SAFE_VALUES,
            "out": str(out)}
    if not all(rec[k] == v for k, v in want.items()):
        problems.append("commands 2 の記録の段・HEAD・承認の記録・monitor・固定の設計・--out が今と違う")
    if isinstance(rec["p4"], dict) and rec["p4"].get("measured_on") != str(out.parent):
        problems.append("commands 2 の P4 を計った場所が、--out の親と違う")
    problems += [f"commands 2 の {x}" for x in S3.p4_problems(rec["p4"])]
    if _aware_iso(rec["at"]) is None:
        problems.append("commands 2 の時刻の形")
    return problems, sha, rec


def measure_p4(out: Path, w_remaining: int, free_bytes=None) -> dict:
    """P4 の一時点の値（--out の親の装置の実空きと、W の残額、その差）。"""
    free = free_bytes(out.parent) if free_bytes is not None else shutil.disk_usage(out.parent).free
    return {"free_bytes": free, "w_remaining_bytes": w_remaining, "budget_bytes": free - w_remaining,
            "measured_on": str(out.parent)}


def _mount_points() -> set[str] | None:
    """/proc/self/mountinfo の取り付けの場所（読めなければ None）。"""
    try:
        with open("/proc/self/mountinfo", encoding="utf-8") as f:
            return {re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), line.split()[4]) for line in f}
    except (OSError, IndexError):
        return None


def run_dir_problems(name: str, path: Path) -> list[str]:
    """commands 3b の走らせる場所（--out と --record の親）：実の道（別名なし）・ディレクトリ・自分の所有・0700・取り付けの
    場所（bind mount を含む）でない。"""
    try:
        st = os.lstat(path)
    except OSError:
        return [f"{name} を確かめられない"]
    problems = []
    if os.path.realpath(path) != str(path) or not stat.S_ISDIR(st.st_mode):
        problems.append(f"{name} が実のディレクトリでない（別名を含む）")
    if st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o700:
        problems.append(f"{name} が自分の所有の 0700 でない")
    mounts = _mount_points()
    if mounts is None or str(path) in mounts:
        problems.append(f"{name} が取り付けの場所か、取り付けを確かめられない")
    return problems


def launch_path_problems(repo: Path, out: Path, record: Path, dry: Path, prec: Path) -> list[str]:
    """札の前の、--out・--record・--dry-run-record・--precheck-record の照合。resolve の前の綴りで、別名（symlink）を含まない
    こと、--record がまだないこと、--out がないか空の実のディレクトリであること、dry run と commands 2 の記録が symlink でない
    こと、五つの場所（clone・--out・--record・dry run・commands 2）が等しくなく、どちら向きにも包含しないこと。"""
    problems = []
    places = {"--out": out, "--record": record, "--dry-run-record": dry, "--precheck-record": prec}
    for name, p in places.items():
        if not p.is_absolute() or os.path.realpath(p.parent) != str(p.parent) or not p.parent.is_dir():
            problems.append(f"{name} の親が、別名を含まない実のディレクトリの絶対の道でない")
    if os.path.lexists(record):
        problems.append("--record が既にある")
    if os.path.lexists(out) and (out.is_symlink() or not out.is_dir() or any(out.iterdir())):
        problems.append("--out が空の場所でない")
    if dry.is_symlink() or prec.is_symlink():
        problems.append("--dry-run-record か --precheck-record が symlink")
    named = {"clone": repo, **places}
    for (a, pa), (b, pb) in ((x, y) for x in named.items() for y in named.items() if x[0] < y[0]):
        if pa == pb or pa in pb.parents or pb in pa.parents:
            problems.append(f"{a} と {b} が重なる")
    return problems


def _overlaps(a: Path, b: Path) -> bool:
    """二つの場所が等しいか、どちら向きにでも包含する。綴りのままと、別名を解いた実の道の両方で比べる（まだない場所は、
    ある祖先までを解く）。"""
    for x, y in ((a, b), (Path(os.path.realpath(a)), Path(os.path.realpath(b)))):
        if x == y or x in y.parents or y in x.parents:
            return True
    return False


def git_roots(git, repo: Path) -> dict[str, Path] | None:
    """守る根：作業木、作業木固有の git の管理の場所（`rev-parse --absolute-git-dir`）、共通の git の管理の場所
    （`rev-parse --path-format=absolute --git-common-dir`）。リンクされた作業木では、後の二つは作業木の外（主の `.git/worktrees/<id>`
    と主の `.git`）にある。git は保守を止める指定つきの道具の Git。終了の値が 0 でない・出力が一行の絶対の道でない・実の
    ディレクトリでないなら None（確かめられない）。"""
    roots = {"作業木": repo}
    for name, args in (("作業木固有の git の管理の場所", ("rev-parse", "--absolute-git-dir")),
                       ("共通の git の管理の場所", ("rev-parse", "--path-format=absolute", "--git-common-dir"))):
        try:
            res = git.run(*args)
            text = res.stdout.decode("utf-8") if res.returncode == 0 and isinstance(res.stdout, bytes) else ""
        except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
            return None
        line = text.removesuffix("\n")
        if not line or "\n" in line or not os.path.isabs(line) or not os.path.isdir(line) or os.path.islink(line):
            return None
        roots[name] = Path(line)
    return roots


def git_root_problems(git, repo: Path, places: dict[str, Path]) -> list[str]:
    """記録の場所・出力の場所のそれぞれが、守る根（git_roots）のそれぞれと等しくなく、どちら向きにも包含しないこと（_overlaps）。
    根どうしは比べない（通常の clone では作業木が git の管理の場所を含む）。根を確かめられなければ、それを問題として返す。"""
    roots = git_roots(git, repo)
    if roots is None:
        return ["作業木の git の管理の場所（作業木固有・共通）を確かめられない"]
    return [f"{name} が{root_name}と等しいか、どちら向きにでも包含する"
            for name, place in places.items() for root_name, root in roots.items() if _overlaps(place, root)]


def _intent_path(git) -> Path:
    return Path(git.out("rev-parse", "--absolute-git-dir")) / LAUNCH_INTENT_NAME


def _tool_precheck(argv, *, description: str, extra_args, tool, git, context, fixed, free_bytes):
    """precheck と launch の共通の前半：引数、段・道、道具の git の保守の停止（最初の fetch の前）、commands 2 に当たる道具の
    照合（study3.prepare の for_launch）、承認の記録と monitor の照合、P4 の一時点。拒否は ValueError（理由）で返す。"""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--repo", type=Path, required=True, help="正本の main の専用の clone")
    parser.add_argument("--step", choices=STEPS, required=True)
    parser.add_argument("--approval", required=True, help="承認の記録の道（リポジトリの中）")
    parser.add_argument("--out", type=Path, required=True, help="本実行の study3.py の --out（作業木の外の、空の場所）")
    parser.add_argument("--w-remaining", type=int, required=True, help="この時点の W の残額（バイト。手順で決めた値）")
    for name, kw in extra_args:
        parser.add_argument(name, **kw)
    args = parser.parse_args(argv)
    if args.step not in LAUNCH_STEPS:
        raise ValueError("precheck・launch は capacity2 の本実行だけ")
    if args.approval != f"{EXP}/approvals/study3_{args.step}.json":
        raise ValueError("承認の記録の道が段と合わない")
    if args.w_remaining < 0:
        raise ValueError("W の残額が負")
    repo, out = Path(os.path.abspath(args.repo)), Path(os.path.abspath(args.out))
    if os.path.realpath(repo) != str(repo):
        raise ValueError("--repo が別名を含む")
    S3 = tool or _load_tool(repo)
    git = git or S3.Git(repo)
    git_config = S3.git_config_of(git)
    if git_config is None:
        raise ValueError("道具の git で自動の gc・保守・fsmonitor が止まっていると確かめられない")
    fixed = fixed if fixed is not None else json.loads((repo / FIXED).read_text(encoding="utf-8"))
    ctx = context or S3.Context(git=git, root=repo, attempts_dir=repo / ATTEMPTS)
    prep = S3.prepare(args.step, fixed, S3.PREREG_SHA256, out, ctx, for_launch=True)
    monitor_sha = sha256_bytes(Path(__file__).resolve())
    if prep.approval.get("monitor_sha256") != monitor_sha or prep.approval_sha256 != sha256_bytes(repo / args.approval):
        raise ValueError("承認の記録の monitor か承認の記録のバイトが、この monitor・この clone と違う")
    p4 = measure_p4(out, args.w_remaining, free_bytes)
    found = S3.p4_problems(p4)
    if found:
        raise ValueError(f"P4：{found[0]}")
    return SimpleNamespace(args=args, repo=repo, out=out, S3=S3, git=git, git_config=git_config, fixed=fixed, ctx=ctx,
                           prep=prep, monitor_sha=monitor_sha, fixed_sha=sha256_bytes(repo / FIXED), p4=p4)


def precheck(argv: list[str] | None = None, *, tool=None, git=None, context=None, free_bytes=None,
             fixed: dict | None = None) -> int:
    """commands 2（dry run の前）：`monitor_0045.py precheck --repo … --step capacity2 --approval … --out <本実行の --out>
    --w-remaining <W の残額> --record <ない場所>`。道具の照合（study3.prepare の for_launch）と P4（commands 2 の時点）を行い、
    通ったときだけ --record/precheck.json（PRECHECK_KEYS）を「ないときだけ」書く。--record は、作る前に、本実行の --out と、
    守る根（作業木・作業木固有の git の管理の場所・共通の git の管理の場所。git_roots）のどれとも等しくなく、どちら向きにも包含
    しないことを確かめる。--out も守る根と重ならないこと。根を確かめられなければ通らない。札・正本・seed に触れない。終了の値 0 ＝ 書いた、
    2 ＝ 通らない（何も書かない）。書いた precheck.json の SHA-256 は、手順で直後に保存し、launch の --precheck-sha256 に渡す。
    標準出力には何も出さない。キーワードの引数は契約テストのためだけ。"""
    try:
        c = _tool_precheck(argv, description="0045 ③ capacity2 の commands 2（dry run の前の照合）",
                           extra_args=[("--record", {"type": Path, "required": True, "help": "記録の場所（まだない）"})],
                           tool=tool, git=git, context=context, fixed=fixed, free_bytes=free_bytes)
        record = Path(os.path.abspath(c.args.record))
        if os.path.lexists(record) or os.path.realpath(record.parent) != str(record.parent):
            raise ValueError("--record が既にあるか、親が別名を含む")
        if _overlaps(record, c.out):
            raise ValueError("--record が本実行の --out と等しいか、どちら向きにでも包含する")
        problems = git_root_problems(c.git, c.repo, {"--record": record, "本実行の --out": c.out})
        if problems:
            raise ValueError(problems[0])
        rec = {"experiment": c.S3.EXPERIMENT, "step": c.args.step, "prereg_sha256": c.S3.PREREG_SHA256,
               "amendment_sha256": c.S3.AMENDMENT_SHA256, "repo_head": c.prep.head,
               "approval_sha256": c.prep.approval_sha256, "monitor_sha256": c.monitor_sha, "fixed_sha256": c.fixed_sha,
               "git_config": c.git_config, "out": str(c.out), "p4": c.p4, "at": now(), "ok": True}
        assert set(rec) == PRECHECK_KEYS
        record.mkdir(mode=0o700)
        c.S3.G.write_exclusive(record / "precheck.json", rec, mode=0o600)
    except BaseException as exc:          # noqa: BLE001 — 通らない：何も書かない（書きかけは残しても照合で通らない）
        refusal = isinstance(exc, ValueError) or type(exc).__name__ in ("AttemptRefused", "DeclarationMismatch")
        print(f"commands 2 が通らない：{exc}" if refusal else f"commands 2 が通らない（予期しない例外 {type(exc).__name__}）",
              file=sys.stderr)
        return EXIT_REFUSED
    return EXIT_CLEAN


def launch(argv: list[str] | None = None, *, tool=None, git=None, cgroup: dict | None = None, run_monitor=None,
           check=None, context=None, free_bytes=None, fixed: dict | None = None) -> int:
    """capacity2 の本実行の起動側。順序（変更文書 §7 の (a)・(c)、§9.5 の P4）：

    手順：commands 2（`precheck`。dry run の前）→ 直後にその precheck.json の SHA-256 を保存 → dry run（計測の口に
    --no-execute。commands 3）→ 直後にその external.json の SHA-256 を保存 → `launch`（commands 3b と札）。
    0. この作業木の試みの印：--repo を安全に確かめられる（絶対の道で別名を含まない）なら、ほかのどの確かめよりも先に見る。印が
       あれば 9（push も monitor の起動もしない）。先の呼び出しの monitor が作った --record や --out の中身が残っていて、引数が
       同じでも、2 より 9 を優先する。印は作業木固有の git の管理の場所に置くので、9 が機械的に止めるのは同じ作業木からの
       再呼び出しだけ。別の作業木・clone・計算機からも再挑戦しないことは運用で守る（正本に札が見えれば 6）
    1. 札を取る前の確かめ（どれかに当たれば、札を取らずに 2。2 は「この呼び出しは札の取得に進まなかった」ことだけを表し、先の
       呼び出しの消費・成否不明を覆さない。push も monitor の起動もしない）：段・承認の記録の道、--out・--record・
       --dry-run-record・--precheck-record の綴りと重なり、道具の git の自動の保守の停止（最初の fetch の前）、commands 3b に
       当たる道具の照合の再実行（study3.prepare の for_launch）と承認の記録・monitor、その四つの場所と守る根（作業木・作業木
       固有と共通の git の管理の場所。作業木の外にあってもよい。git_roots）の重なり（根を確かめられなければ 2）、P4（3b の
       時点）、commands 2 の記録（一度だけ読み、そのバイトの SHA-256 が --precheck-sha256 と同じ。同じ HEAD・承認の記録・
       monitor・固定の設計・--out、P4 とその計った場所が --out の親、dry run より前の時刻）、dry run の記録（一度だけ読み、そのバイトの SHA-256 が --dry-run-sha256 と同じ）、
       正本と HEAD の再照合、正本に起動の札がない、走らせる場所、起動の前の資源
    2. この作業木の作業木固有の git の管理の場所に試みの印を、ないときだけ作る（あれば 9）
    3. 正本に一度きりの起動の札（LAUNCH_REF）を作成だけ（push --force-with-lease=<ref>:）で作る。既にある・変化なし・
       拒まれた・取り合いに負けたは 6、成否不明・正本の先端が今回の commit と確かめられないは 7。どちらも起動しない
    4. 今回作ったと確かめたときだけ、同じプロセスで本実行用の monitor（計測の口）を一度起動し、一度だけ使える札（launch.json の
       バイトを含む）を渡す。monitor が子の study3.py を起動する前に拒否したら 8（消費済み。monitor は起動済み）
    札を取った後は、どの終わり方でも再挑戦しない（起動したか分からないときは、起動したものとして扱う）。標準出力には何も出さない。
    tool・git・cgroup・run_monitor・check（起動の前の資源）・context（道具の照合の部品）・free_bytes（P4 の実空き）・fixed（手で
    作った固定の設計。テストで実物の固定の設計から組を算出しないため）は契約テストのためだけ（コマンドの口からは差し替えられない）。
    """
    def refuse(reason: str) -> int:
        print(f"起動しない（この呼び出しは札の取得に進んでいない）：{reason}", file=sys.stderr)
        return EXIT_REFUSED

    def attempted() -> int:
        print("起動しない：この clone で起動の札の取得を既に試みた（同じ clone の再試行を拒む）", file=sys.stderr)
        return EXIT_LAUNCH_ATTEMPTED

    extra = [("--record", {"type": Path, "required": True, "help": "この計測の記録の場所（まだない場所）"}),
             ("--precheck-record", {"type": Path, "required": True, "help": "commands 2（precheck）の記録の場所"}),
             ("--precheck-sha256", {"required": True, "help": "commands 2 の直後に保存した precheck.json の SHA-256"}),
             ("--dry-run-record", {"type": Path, "required": True, "help": "dry run の monitor の記録の場所"}),
             ("--dry-run-monitor-exit", {"type": int, "required": True, "help": "dry run の monitor の終了の値"}),
             ("--dry-run-sha256", {"required": True, "help": "dry run の直後に保存した external.json の SHA-256"})]
    try:
        pre = argparse.ArgumentParser(add_help=False)
        for name in ("--repo", "--out", "--record", "--precheck-record", "--dry-run-record"):
            pre.add_argument(name, type=Path)
        early, _ = pre.parse_known_args(argv)
        if early.repo is not None:          # 試みの印は、ほかのどの確かめよりも先に（安全に確かめられる clone だけ）
            repo = Path(os.path.abspath(early.repo))
            if git is None and tool is None and os.path.realpath(repo) == str(repo):
                S3pre = _load_tool(repo)
                git = S3pre.Git(repo)
                tool = S3pre
            if git is not None and os.path.lexists(_intent_path(git)):
                return attempted()
        if None in (early.repo, early.out, early.record, early.precheck_record, early.dry_run_record):
            raise ValueError("--repo・--out・--record・--precheck-record・--dry-run-record が要る")
        repo, out, record, prec, dry = (Path(os.path.abspath(p)) for p in (early.repo, early.out, early.record,
                                                                          early.precheck_record, early.dry_run_record))
        problems = launch_path_problems(repo, out, record, dry, prec)       # 道の綴りと重なり
        if problems:
            raise ValueError(problems[0])
        c = _tool_precheck(argv, description="0045 ③ capacity2 の本実行の起動側（commands 3b と起動の札）", extra_args=extra,
                           tool=tool, git=git, context=context, fixed=fixed, free_bytes=free_bytes)   # commands 3b・P4
        S3, git, head, approval_sha = c.S3, c.git, c.prep.head, c.prep.approval_sha256
        problems = git_root_problems(git, repo, {"--out": out, "--record": record, "--dry-run-record": dry,
                                                 "--precheck-record": prec})        # 作業木の外の git の管理の場所を含む
        if problems:
            raise ValueError(problems[0])
        problems, prec_sha, prec_rec = precheck_problems(prec, S3=S3, step=c.args.step, head=head,
                                                         approval_sha256=approval_sha, monitor_sha256=c.monitor_sha,
                                                         fixed_sha256=c.fixed_sha, out=out,
                                                         expected_sha256=c.args.precheck_sha256)   # commands 2 の記録
        if problems:
            raise ValueError(problems[0])
        problems, dry_sha, dry_ext = dry_run_problems(dry, repo=repo, step=c.args.step, head=head,
                                                      approval_sha256=approval_sha, monitor_sha256=c.monitor_sha,
                                                      fixed_sha256=c.fixed_sha,
                                                      monitor_exit=c.args.dry_run_monitor_exit, launch_out=out,
                                                      expected_sha256=c.args.dry_run_sha256)          # commands 3
        if problems:
            raise ValueError(problems[0])
        if not (_aware_iso(prec_rec["at"]) <= _aware_iso(dry_ext["started_at"])):
            raise ValueError("commands 2 の記録が dry run より後")
        c.ctx.canonical(git)                                                   # 札の直前の再照合
        if git.check_checkout() != head:
            raise ValueError("照合のあいだに正本の main か HEAD が動いた")
        if S3.LAUNCH_REF in git.remote_refs(S3.CLAIM_REF_PREFIX):
            print("起動しない：正本に起動の札が既にある（この呼び出しは札を取らない。勝った側の受理に影響しない）",
                  file=sys.stderr)
            return EXIT_LAUNCH_NOT_TAKEN
        problems = run_dir_problems("--out の親", out.parent) + run_dir_problems("--record の親", record.parent)
        if problems:
            raise ValueError(problems[0])
        limits = limits_of(c.fixed, c.args.step)
        refused = (check or preflight)(limits, out, record.parent, cgroup if cgroup is not None else effective_cgroup())
        if refused:
            raise ValueError(f"起動の前の資源の確かめ：{refused}")
        token = secrets.token_hex(32)
        payload = {"experiment": S3.EXPERIMENT, "step": c.args.step, "prereg_sha256": S3.PREREG_SHA256,
                   "amendment_sha256": S3.AMENDMENT_SHA256, "approval_sha256": approval_sha,
                   "monitor_sha256": c.monitor_sha, "repo_head": head, "token_sha256": S3.token_sha256(token),
                   "created_at": now(), "precheck_sha256": prec_sha, "dry_run_external_sha256": dry_sha,
                   "p4": {"commands2": prec_rec["p4"], "commands3b": c.p4}, "git_config": c.git_config}
        found = S3.marker_field_problems(payload)
        if found:
            raise ValueError(found[0])
        marker = S3.G._json_bytes(payload)
        commit = git.commit_files({"launch.json": marker}, head, f"launch 0045 study3 {c.args.step} {S3.AMENDMENT_SHA256}")
        fd = os.open(_intent_path(git), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)     # 試みの印（ないときだけ）
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"ref": S3.LAUNCH_REF, "candidate_commit": commit, "repo_head": head, "at": now()}, f)
    except FileExistsError:
        return attempted()
    except SystemExit:                    # 引数の誤り（argparse）：札を取らない
        return refuse("引数")
    except BaseException as exc:          # noqa: BLE001 — 札を取る前の拒否・予期しない例外：札を取らずに止まる
        refusal = isinstance(exc, ValueError) or type(exc).__name__ in ("AttemptRefused", "DeclarationMismatch")
        return refuse(f"{exc}" if refusal else f"予期しない例外 {type(exc).__name__}")
    # ---- ここから札を取る。これより後は、どの終わり方でも再挑戦しない ----
    try:
        state = git.push_create(commit, S3.LAUNCH_REF)
    except BaseException:                 # noqa: BLE001 — 打ち切り・通信の途絶・中断：成否不明
        state = "unknown"
    if state == "rejected":
        print("起動しない：起動の札を作れなかった（既にある・変化なし・拒まれた・取り合いに負けた）。勝った側の受理に影響"
              "しない。再挑戦しない", file=sys.stderr)
        return EXIT_LAUNCH_NOT_TAKEN
    if state != "created":
        print("起動しない：起動の札の作成の成否が分からない。起動したものとして扱い、再挑戦せず案Ⅰで終える", file=sys.stderr)
        return EXIT_LAUNCH_UNKNOWN
    try:
        tip = S3.G._remote_tip(git, S3.LAUNCH_REF)
    except BaseException:                 # noqa: BLE001
        tip = None
    if tip != commit:
        print("起動しない：起動の札を今回作ったと確かめられない。起動したものとして扱い、再挑戦せず案Ⅰで終える", file=sys.stderr)
        return EXIT_LAUNCH_UNKNOWN
    run_argv = ["--repo", str(repo), "--step", c.args.step, "--approval", c.args.approval, "--out", str(out),
                "--record", str(record)]
    code = (run_monitor or run)(run_argv, ticket=Ticket(S3.LAUNCH_REF, commit, token, marker), tool=S3, git=git)
    if code == EXIT_REFUSED:
        print("本実行用の monitor は起動したが、子の study3.py を起動する前に拒否した。札は消費済み（記録を残す。再挑戦しない）",
              file=sys.stderr)
        return EXIT_LAUNCH_CONSUMED
    return code


# ---- 外部の受理（accept） -----------------------------------------------------------------------------------------

def _load_tool(repo: Path):
    spec = importlib.util.spec_from_file_location("study3_for_0045_accept", repo / TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _empty(path: Path | None) -> bool | None:
    try:
        return None if path is None else os.stat(path).st_size == 0
    except OSError:
        return None


def _json_file(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def acceptance(*, repo: Path, step: str, record: Path, out: Path, inp: Path | None, monitor_exit: int | None,
               monitor_stdout: Path | None, monitor_stderr: Path | None, tool=None, git=None,
               remnants=None, attempts_dir: Path | None = None) -> tuple[dict, dict[str, bytes]]:
    """外部の受理の記録（study3.EXTERNAL_KEYS）と、main に置く記録（名前 → バイト）を決めた規則だけで作る。

    tool・git・remnants・attempts_dir は契約テストのためだけ（コマンドの口からは差し替えられない）。
    """
    S3 = tool or _load_tool(repo)
    git = git or S3.Git(repo)
    digest = S3.PREREG_SHA256
    G = S3.G
    attempts = attempts_dir or repo / S3.ATTEMPTS_REL
    ext_path = record / "external.json"
    ext = _json_file(ext_path)
    ext_ok = isinstance(ext, dict) and isinstance(ext.get("started"), bool)
    session = (ext or {}).get("session") if ext_ok else None
    if remnants is None:
        def remnants(sid, born):
            if born is None:
                return None                                    # 対象のセッションの同一性が分からない：確認不能
            procs, unreadable = session_processes(sid, born)
            return len(procs), unreadable
    left = remnants(session["sid"], session["born"]) if isinstance(session, dict) and session.get("sid") else None
    readable = isinstance(left, tuple) and len(left) == 2 and left[1] == 0
    supervision = {
        "monitor_exit_clean": monitor_exit == EXIT_CLEAN,
        "monitor_stdout_empty": _empty(monitor_stdout) is True,
        "monitor_stderr_empty": _empty(monitor_stderr) is True,
        "external_record_present": ext_ok,
        "remnants_external_readable": readable,                # 読めなかったもの 0（確認できた）
        "remnants_external_zero": readable and left[0] == 0,   # 読めたうえで残り 0（確認成立）
        "monitor_verdict_clean": ext_ok and (ext.get("monitor_verdict") or {}).get("clean") is True,
    }
    # 手元の記録・正本の札
    local_names = sorted(p.name for p in attempts.iterdir() if S3.step_record_pattern(step).match(p.name)) \
        if attempts.is_dir() else []
    local_raw = {n: (attempts / n).read_bytes() for n in local_names}
    try:
        S3.fetch_claims(git)
        tip = git.remote_refs(S3.CLAIM_REF_PREFIX).get(S3.claim_ref(step, digest))
        tree = git.out("ls-tree", "--name-only", tip).split() if tip else None
        canonical = "present" if tip else "absent"
    except BaseException:                 # noqa: BLE001 — 取得できない：「ない」にしない
        tip, tree, canonical = None, None, "unknown"
    claim_n = S3.claim_name(step, digest)
    claim_raw = local_raw.get(claim_n)
    tool_exit = ext.get("exit_code") if ext_ok else None
    category = (ext or {}).get("tool_stdout_category", "") if ext_ok else ""
    tool_status = category[len("json_status_"):] if category.startswith("json_status_") else None
    status_exit = {"completed": 0, "invalid": 3, "failed": 4, "unconfirmed": 5}
    attempt_n = S3.attempt_name(step, digest, tool_status) if tool_status else None
    attempt = _json_file(attempts / attempt_n) if attempt_n and attempt_n in local_raw else None
    seal = attempt.get("sealed_sha256") if isinstance(attempt, dict) else None
    sealed_matches = None
    if isinstance(seal, str):
        try:
            sealed_matches = G.Sealed(out / "sealed", 0).digest() == seal
        except BaseException:             # noqa: BLE001
            sealed_matches = False
    checks = limits_within = failure = None
    base_ok = ext_ok and ext.get("stopped_by_monitor") is None and supervision["remnants_external_zero"] \
        and supervision["monitor_stdout_empty"] and supervision["monitor_stderr_empty"] and ext.get("child_stopped") is True
    if not ext_ok or monitor_exit not in (EXIT_CLEAN, EXIT_REFUSED, EXIT_NOT_CLEAN):
        cls = "monitor_abnormal"
    elif not ext["started"]:
        cls = "not_started"
    elif canonical == "unknown":
        cls = "unconfirmed"                                    # 正本の札を確かめられない：札の前の拒否にも完了にもしない
    elif tool_exit == 2 and canonical == "absent" and not local_names and base_ok:
        cls = "refused_before_claim"
    elif tool_status == "completed" and tool_exit == 0:
        accept_disk = _accept_disk(repo, record, out, inp, monitor_stdout, monitor_stderr, S3, step)
        checks, limits_within = _completed_checks(S3, git, repo, step, digest, ext, record, out, inp, attempt,
                                                  claim_raw, local_names, tip, tree, supervision, sealed_matches,
                                                  accept_disk)
        cls = "accepted_completed" if all(v is True for v in checks.values()) else "not_accepted"
    elif tool_status in ("invalid", "failed") and tool_exit == status_exit[tool_status] and base_ok \
            and tree == [f"attempt.{tool_status}.json", "claim.json"] and isinstance(attempt, dict) \
            and isinstance(attempt.get("shared_attempt_commit"), str) and tip == attempt["shared_attempt_commit"]:
        cls = tool_status
        if tool_status == "failed":
            failure = (attempt.get("public") or {}).get("category")
    else:
        cls = "unconfirmed"
    names_main = []
    for part in RECORDS_FOR_MAIN[cls]:
        if part == "claim" and claim_raw is not None:
            names_main.append(claim_n)
        elif part.startswith("attempt") and attempt_n in local_raw:
            names_main.append(attempt_n)
    reportable = {k: ext.get(k) for k in REPORTABLE_EXTERNAL} if ext_ok else None
    if reportable is not None and reportable["launch"] is not None:            # 札は決めた欄だけを写す
        launch = reportable["launch"]
        reportable["launch"] = {k: launch.get(k) for k in sorted(S3.LAUNCH_RECORD_KEYS)} if isinstance(launch, dict) \
            else "invalid_form"                                                     # 辞書でないものは写さない
    acc = {"prereg_sha256": digest, "amendment_sha256": S3.AMENDMENT_SHA256, "step": step, "outcome_class": cls,
           "accepted": cls == "accepted_completed",
           "tool_exit_code": tool_exit, "tool_status": tool_status, "failure_category": failure, "checks": checks,
           "limits_within": limits_within, "supervision": supervision, "external": reportable,
           "external_json_sha256": sha256_bytes(ext_path) if ext_ok else None, "local_records": local_names,
           "local_record_sha256": {n: hashlib.sha256(b).hexdigest() for n, b in local_raw.items()},
           "canonical_state": canonical, "canonical_claim_tip": tip, "canonical_tip_tree": tree,
           "sealed_sha256_recomputed_matches": sealed_matches}
    assert set(acc) == S3.EXTERNAL_KEYS
    files = _main_files(acc, names_main, claim_n, local_raw, cls, S3, step, digest)
    size = len(G._json_bytes(acc)) + sum(len(b) for b in files.values())
    if size > ACCEPT_RESERVE_BYTES and limits_within is not None:    # 受理の出力が予約を越える：上限の外として受理しない
        limits_within = {**limits_within, "disk": False}
        checks = {**checks, "C8": False}
        acc |= {"limits_within": limits_within, "checks": checks, "outcome_class": "not_accepted", "accepted": False}
        files = _main_files(acc, [n for n in names_main if n == claim_n], claim_n, local_raw, "not_accepted", S3,
                            step, digest)
    return acc, files


def _main_files(acc: dict, names_main: list[str], claim_n: str, local_raw: dict, cls: str, S3, step: str,
                digest: str) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for n in names_main:
        if n == claim_n or RECORDS_FOR_MAIN[cls][1] == "attempt_as_written":
            files[n] = local_raw[n]
        else:
            files[n] = S3.G._json_bytes({k: v for k, v in json.loads(local_raw[n]).items() if k != "final_check"})
    if RECORDS_FOR_MAIN[cls]:
        files[S3.external_name(step, digest)] = S3.G._json_bytes(acc)
    return files


def _accept_disk(repo: Path, record: Path, out: Path, inp: Path | None, monitor_stdout: Path | None,
                 monitor_stderr: Path | None, S3, step: str) -> bool:
    """受理の時に、固定の範囲を計り直す（external.json と道具の出力を含む）。monitor の stdout・stderr の大きさと、受理の
    出力の予約を足して、記録の上限の中か。あるはずの場所がない・読めないなら偽。"""
    limit = limits_of(json.loads((repo / FIXED).read_text(encoding="utf-8")), step)["disk_bytes"]
    scopes = [out, record, repo / ATTEMPTS] + ([inp] if inp is not None else [])
    total = disk_total(scopes, set(scopes))
    try:
        logs = sum(os.stat(p).st_size for p in (monitor_stdout, monitor_stderr) if p is not None)
    except OSError:
        return False
    return total is not None and total + logs + ACCEPT_RESERVE_BYTES <= limit


def _launch_ok(S3, git, ext: dict, head: str, approval: dict, digest: str) -> bool:
    """起動の札（変更文書 §7）：external.json の launch が決めた欄だけで verified、ref が LAUNCH_REF で、道具・monitor と同じ
    照合（S3.launch_marker_problems：全桁の commit と先端・木・親・欄・実験・段・事前登録・変更文書・承認の記録・承認の
    monitor・HEAD・token の SHA-256・launch.json のバイトの SHA-256・ほかの欄の形）が通るか。確かめられなければ偽。"""
    try:
        launch = ext.get("launch")
        return isinstance(launch, dict) and set(launch) == S3.LAUNCH_RECORD_KEYS and launch["verified"] is True \
            and launch["ref"] == S3.LAUNCH_REF and isinstance(launch["token_sha256"], str) \
            and isinstance(launch["marker_sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", launch["marker_sha256"]) \
            and S3.launch_marker_problems(git, commit=launch["commit"], head=head,
                                          approval_sha256=ext.get("approval_sha256"),
                                          monitor_sha256=approval["monitor_sha256"], digest=digest,
                                          token_sha256=launch["token_sha256"],
                                          marker_sha256=launch["marker_sha256"]) == []
    except Exception:                     # noqa: BLE001 — 確かめられない：受理しない
        return False


def _completed_checks(S3, git, repo, step, digest, ext, record, out, inp, attempt, claim_raw, local_names, tip, tree,
                      supervision, sealed_matches, accept_disk: bool) -> tuple[dict, dict]:
    """完了のときの C1〜C8 と上限の真偽（ACCEPT_CHECKS・LIMIT_RULES）。確かめられないものは偽。"""
    G = S3.G
    fixed = json.loads((repo / FIXED).read_text(encoding="utf-8"))
    limits = limits_of(fixed, step)
    fc = (attempt or {}).get("final_check") if isinstance(attempt, dict) else None
    c: dict[str, bool] = {}
    c["C1"] = all(v is True for v in supervision.values()) and ext.get("started") is True and \
        ext.get("exit_code") == 0 and ext.get("stopped_by_monitor") is None and ext.get("leftover_after_exit") == 0 \
        and ext.get("remaining_after_leftover_stop") == 0 and ext.get("child_stopped") is True
    c["C2"] = ext.get("tool_stdout_category") == "json_status_completed" and ext.get("tool_stderr_category") == "empty"
    try:
        claim = json.loads(claim_raw)
        head = claim["head"]
        approval_raw = git.show(head, f"{S3.APPROVALS_REL}/study3_{step}.json")
        approval = json.loads(approval_raw)
        want_cmd = tool_command(repo.resolve(), step, out.resolve(), None if inp is None else inp.resolve(), True)
        c["C3"] = ext.get("repo_head") == head and \
            ext.get("approval_sha256") == hashlib.sha256(approval_raw).hexdigest() == claim["approval_sha256"] and \
            ext.get("monitor_sha256") == approval["monitor_sha256"] and \
            isinstance(ext.get("command"), list) and ext["command"][1:] == want_cmd[1:] and \
            Path(ext["command"][0]).name.startswith("python")
        c["C3"] = c["C3"] and (_launch_ok(S3, git, ext, head, approval, digest) if step in LAUNCH_STEPS
                               else ext.get("launch") is None)
    except (TypeError, ValueError, KeyError, AttributeError, G.AttemptRefused):
        claim, approval, head, c["C3"] = None, None, None, False
    try:
        lines = (record / "tool_stdout.txt").read_text(encoding="utf-8").splitlines()
        printed = json.loads(lines[0]) if len(lines) == 1 else None
        public_file = json.loads((out / "public_report.json").read_text(encoding="utf-8"))
        c["C4"] = printed is not None and printed == public_file == attempt["public"] and \
            S3._public_ok(step, public_file, digest, S3.limits_for(step, fixed))
    except (OSError, TypeError, ValueError, KeyError):
        c["C4"] = False
    try:
        names = sorted([S3.claim_name(step, digest), S3.attempt_name(step, digest, "completed")])
        local_claim = {k: v for k, v in claim.items() if k != "shared_claim_commit"}
        canon = {k: v for k, v in attempt.items() if k not in S3.LOCAL_ONLY_KEYS}
        claim_commit = claim["shared_claim_commit"]
        parents = S3._parents(git, tip)
        c["C5"] = local_names == names and set(attempt) == S3.ATTEMPT_RECORD_KEYS and attempt["step"] == step \
            and attempt["status"] == "completed" and attempt["prereg_sha256"] == digest \
            and attempt["prereg_id"] == S3.PREREG_ID and set(fc) == S3.FINAL_CHECK_KEYS \
            and fc["measured_at"] == "after_push" and claim["step"] == step and claim["status"] == "started" \
            and tip == attempt["shared_attempt_commit"] and tree == ["attempt.completed.json", "claim.json"] \
            and S3._blob_json(git, tip, "attempt.completed.json") == canon \
            and S3._blob_json(git, tip, "claim.json") == local_claim \
            and parents == [claim_commit] and S3._parents(git, claim_commit) == [head] \
            and git.out("ls-tree", "--name-only", claim_commit).split() == ["claim.json"] \
            and all(claim[k] == approval[k] for k in ("go", "measurement_commit", "environment", "checked_files",
                                                       "tool_files", "prereg_sha256", "prereg_id")) \
            and claim.get("git_config") == S3.GIT_SAFE_VALUES
    except (TypeError, ValueError, KeyError, AttributeError, G.AttemptRefused):
        c["C5"] = False
    c["C6"] = sealed_matches is True and isinstance(fc, dict) and ext.get("sealed_dir_bytes") == fc.get("sealed_bytes")
    nums = [ext.get(k) for k in ("wall_seconds_to_exit", "ru_maxrss_bytes_tree", "max_session_rss_sum_bytes",
                                 "max_process_hwm_bytes", "monitor_self_maxrss_bytes", "out_dir_bytes",
                                 "sealed_dir_bytes", "disk_total_bytes")]
    try:
        fcn = [fc[k] for k in ("peak_rss_bytes", "peak_rss_bytes_total", "wall_seconds", "sealed_bytes")]
        c["C7"] = all(_num(x) and x > 0 for x in nums + fcn) and fc["peak_rss_bytes"] <= fc["peak_rss_bytes_total"] \
            and ext["wall_seconds_to_exit"] >= fc["wall_seconds"] - 0.0005
    except (TypeError, KeyError):
        c["C7"] = False
    within = monitor_limits_within(ext, limits, fc if isinstance(fc, dict) else {})
    within["disk"] = within["disk"] and accept_disk
    c["C8"] = all(v is True for v in within.values())
    return c, within


def accept(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="0045 ③ の外部の受理（決めた規則だけで分類する）")
    parser.add_argument("--repo", type=Path, required=True, help="走らせた clone（手元の attempts を含む）")
    parser.add_argument("--step", choices=STEPS, required=True)
    parser.add_argument("--record", type=Path, required=True, help="monitor の計測の記録の場所")
    parser.add_argument("--out", type=Path, required=True, help="study3.py の --out")
    parser.add_argument("--input", type=Path, help="解析の段だけ：study3.py の --input")
    parser.add_argument("--monitor-exit", type=int, required=True, help="monitor の終了の値")
    parser.add_argument("--monitor-stdout", type=Path, required=True, help="monitor の stdout を受けたファイル（大きさだけ）")
    parser.add_argument("--monitor-stderr", type=Path, required=True, help="monitor の stderr を受けたファイル（大きさだけ）")
    parser.add_argument("--dest", type=Path, required=True, help="受理の記録を書く場所（まだない場所）")
    args = parser.parse_args(argv)
    if args.step in RETIRED_STEPS:
        print("旧段 capacity は扱わない（変更文書 §5）", file=sys.stderr)
        return EXIT_REFUSED
    dest = args.dest.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    os.chmod(dest, 0o700)
    acc, files = acceptance(repo=args.repo.resolve(), step=args.step, record=args.record.resolve(),
                            out=args.out.resolve(), inp=None if args.input is None else args.input.resolve(),
                            monitor_exit=args.monitor_exit, monitor_stdout=args.monitor_stdout,
                            monitor_stderr=args.monitor_stderr)
    tool = _load_tool(args.repo.resolve())
    tool.G.write_exclusive(dest / "acceptance.json", acc)
    for name, data in files.items():
        tool.G.write_exclusive(dest / "records_for_main" / name, data)
    print(json.dumps({"outcome_class": acc["outcome_class"], "accepted": acc["accepted"]}, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["accept"]:
        return accept(argv[1:])
    if argv[:1] == ["launch"]:
        return launch(argv[1:])
    if argv[:1] == ["precheck"]:
        return precheck(argv[1:])
    return run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
