"""本番の解析・独立の検算の、一度だけの起動（ChatGPT の明示の実行 GO の後だけ）。

使い方：python /kit/launch.py analyze  ／  python /kit/launch.py recheck（compose の analyze・recheck サービス）

起動の前に、次をこの順に確かめる。どれかが通らなければ、起動の印を書かずに 0 でない終了コードで止める。
  1. 排他の鍵：/work/launch/.lock を flock（解析と検算、同時の起動は互いに拒む。鍵は処理が終わるまで持つ）
  2. 起動の印：内側（/work/launch/<段階>.started）と外側（/out/run/<段階>.started）のどちらもないこと
  3. EXECUTION_GO：6 桁以上の数字（手作業の事故を防ぐためのもので、GO が本物かは確かめない。Claude が PR #202 と照合する）
  4. 検算だけ：解析の起動の印が内外とも同じ内容で、同じ GO 番号、解析の終了コードが内外とも 0、完了の記録があり、
     report.json の SHA-256 が完了の記録と同じで valid が true、analysis_log.jsonl が start・complete の 2 行で
     入力（raw の SHA-256）が manifest と一致、検算の JSON がまだないこと
  5. 容量試験の合格：同じキットの版・同じイメージ・同じ目安で合格した、最も新しい capacity_summary.json があること
  6. 資源：env_report.py（実効 RAM・RAM＋swap・今の余裕 ≥ 容量試験が求めた余裕・ディスク）、上限が容量試験のときと変わっていないこと
  7. 来歴：preflight.py pre-analyze ／ pre-recheck
通ったら、内側・外側の起動の印を排他的に作り（どちらかが書けなければ止める。印は消さない）、起動の直前の印（spawned）を書いて、
固定 commit の直下で analyze.py・recheck.py を、引数・環境を変えずに /usr/bin/time -v で包んで起動する。パイプは使わない。
終わったら終了コードと完了の記録（出力の SHA-256）を内外に書く。印やボリュームを消してのやり直しは禁止（README）。
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import resources
from common import (DATA, DISKS, EXPECTED, EXP_DIR, LAUNCH, OUT_CAP, OUT_RUN, PACKAGE, REPO, RESULTS, create_exclusive,
                    identity, now, sha256_file)

KIT_DIR = Path(__file__).resolve().parent
PYTHON = "python"                                                  # GO のコマンドと同じ（PATH の python ＝ イメージの Python 3.13.18）
COMMANDS = {"analyze": [PYTHON, str(EXP_DIR / "analyze.py")],
            "recheck": [PYTHON, str(EXP_DIR / "recheck.py"), EXPECTED["data_root"], "--write", str(RESULTS / EXPECTED["recheck_json"])]}


class Refuse(Exception):
    pass


def latest_pass() -> dict:
    """同じキットの版・同じイメージ・同じ目安で合格した、最も新しい容量試験の要約。"""
    mine = identity()
    found = []
    for p in sorted(OUT_CAP.glob("*/capacity_summary.json")):
        try:
            s = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if s.get("passed") is True and s.get("identity") == mine:
            found.append(s)
    if not found:
        raise Refuse("同じキットの版・イメージ・目安で合格した容量試験がない")
    return max(found, key=lambda s: s["run_id"])


def check_resources(step: str, summary: dict) -> None:
    need = summary["required_available_gib"]
    p = subprocess.run([sys.executable, str(KIT_DIR / "env_report.py"), f"pre-{step}", str(need)])
    if p.returncode != 0:
        raise Refuse(f"メモリー・swap・ディスクの確認が通らない（要る余裕 {need} GiB）")
    now_res = resources.assess(EXPECTED["thresholds"], need, DISKS)
    if not now_res["passed"]:
        raise Refuse("メモリー・swap・ディスクの確認が通らない（二度目の読み取り）")
    drift = EXPECTED["thresholds"]["limit_drift_gib_max"]
    for k in ("ram_gib", "ram_plus_swap_gib"):
        if abs(now_res["effective"][k] - summary["effective"][k]) > drift:
            raise Refuse(f"{k} が容量試験のとき（{summary['effective'][k]}）と変わった（今 {now_res['effective'][k]}）")


def check_preflight(step: str) -> None:
    p = subprocess.run([sys.executable, str(KIT_DIR / "preflight.py"), f"pre-{step}"], cwd=REPO)
    if p.returncode != 0:
        raise Refuse("事前の確認（preflight）が通らない")


GATES = {"capacity": latest_pass, "resources": check_resources, "preflight": check_preflight}   # 試験では差し替える


def _read(p: Path) -> str | None:
    try:
        return p.read_text(encoding="utf-8")
    except OSError:
        return None


def check_analysis_evidence(go: str) -> None:
    inner, outer = _read(LAUNCH / "analyze.started"), _read(OUT_RUN / "analyze.started")
    if inner is None or outer is None or inner != outer:
        raise Refuse("解析の起動の印が内外でそろっていない")
    if json.loads(inner).get("execution_go") != go:
        raise Refuse("解析の起動の印の GO 番号と、今の EXECUTION_GO が違う")
    if (_read(LAUNCH / "analyze.exit") or "").strip() != "0" or (_read(OUT_RUN / "analyze.exit") or "").strip() != "0":
        raise Refuse("解析が内外とも exit 0 で終わっていない")
    done = _read(LAUNCH / "analyze.done")
    if done is None or done != _read(OUT_RUN / "analyze.done"):
        raise Refuse("解析の完了の記録が内外でそろっていない")
    done = json.loads(done)
    report_path, log_path = DATA / "report.json", DATA / "analysis_log.jsonl"
    if not report_path.is_file() or sha256_file(report_path) != done.get("report_sha256"):
        raise Refuse("report.json が解析の完了の記録と違う")
    if not log_path.is_file() or sha256_file(log_path) != done.get("analysis_log_sha256"):
        raise Refuse("analysis_log.jsonl が解析の完了の記録と違う")
    if json.loads(report_path.read_text(encoding="utf-8")).get("valid") is not True:
        raise Refuse("report の valid が true ではない（GO の決まりで検算は起動しない）")
    manifest = json.loads((PACKAGE / "manifest_601.json").read_text(encoding="utf-8"))
    inputs = {f["path"].split("/")[1]: f["sha256"] for f in manifest["files"] if f["path"].endswith("/raw.json.gz")}
    events = [json.loads(x) for x in log_path.read_text(encoding="utf-8").splitlines() if x.strip()]
    if [e.get("event") for e in events] != ["start", "complete"] or any(e.get("inputs") != inputs for e in events):
        raise Refuse("analysis_log が start・complete の 2 行でないか、入力の SHA-256 が manifest と違う")
    if (RESULTS / EXPECTED["recheck_json"]).exists():
        raise Refuse("検算の JSON が既にある")


def launch(step: str) -> int:
    LAUNCH.mkdir(parents=True, exist_ok=True)
    lock_fd = os.open(LAUNCH / ".lock", os.O_CREAT | os.O_RDWR, 0o644)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(lock_fd)
        print("NG: 別の解析・検算の起動が進行中。起動しない")
        return 2
    try:
        return _launch_locked(step)
    finally:                                                         # 鍵は処理の終わりまで持ち、最後に放す
        fcntl.flock(lock_fd, fcntl.LOCK_UN)
        os.close(lock_fd)


def _launch_locked(step: str) -> int:
    inner, outer = LAUNCH / f"{step}.started", OUT_RUN / f"{step}.started"
    try:
        if inner.exists() or outer.exists():
            raise Refuse(f"{step} は既に起動の印がある（内側 {inner.exists()}、外側 {outer.exists()}）。二度目は起動しない")
        go = os.environ.get("EXECUTION_GO", "")
        if not re.fullmatch(r"[0-9]{6,}", go):
            raise Refuse("EXECUTION_GO（ChatGPT の実行 GO のコメントの番号）がない")
        print(f"EXECUTION_GO {go}（手作業の事故を防ぐための番号。GO が本物かは Claude が PR #202 と照合する）")
        if step == "recheck":
            check_analysis_evidence(go)
        summary = GATES["capacity"]()
        GATES["resources"](step, summary)
        GATES["preflight"](step)
    except Refuse as e:
        print(f"NG: {e}")
        return 2
    marker = json.dumps({"step": step, "execution_go": go, "started_at": now(), "identity": identity(),
                         "capacity_run_id": summary["run_id"], "required_available_gib": summary["required_available_gib"],
                         "command": COMMANDS[step]}, ensure_ascii=False) + "\n"
    try:
        create_exclusive(inner, marker)
    except OSError as e:
        print(f"NG: 内側の起動の印を書けない（{type(e).__name__}）。起動しない")
        return 3
    try:
        create_exclusive(outer, marker)
    except OSError as e:
        print(f"NG: 外側の起動の印を書けない（{type(e).__name__}）。起動しない。内側の印は残す（やり直しは ChatGPT の判断）")
        return 3
    try:
        OUT_RUN.mkdir(parents=True, exist_ok=True)
        if step == "recheck":
            RESULTS.mkdir(parents=True, exist_ok=True)
        so = open(OUT_RUN / f"{step}.stdout", "xb")
        se = open(OUT_RUN / f"{step}.stderr", "xb")
        create_exclusive(LAUNCH / f"{step}.spawned", now() + "\n")
    except OSError as e:
        print(f"NG: 起動の前の準備に失敗した（{type(e).__name__}）。起動しない。印は残す（やり直しは ChatGPT の判断）")
        return 3
    with so, se:
        p = subprocess.run(["/usr/bin/time", "-v", "-o", str(OUT_RUN / f"{step}.time"), *COMMANDS[step]],
                           cwd=REPO, stdout=so, stderr=se)
    code = p.returncode
    done = {"step": step, "exit": code, "finished_at": now()}
    if step == "analyze":
        for k, f in (("report_sha256", DATA / "report.json"), ("analysis_log_sha256", DATA / "analysis_log.jsonl")):
            done[k] = sha256_file(f) if f.is_file() else None
    else:
        out = RESULTS / EXPECTED["recheck_json"]
        done["recheck_sha256"] = sha256_file(out) if out.is_file() else None
    text = json.dumps(done, ensure_ascii=False) + "\n"
    failed = []
    for path, content in ((LAUNCH / f"{step}.exit", f"{code}\n"), (OUT_RUN / f"{step}.exit", f"{code}\n"),
                          (LAUNCH / f"{step}.done", text), (OUT_RUN / f"{step}.done", text)):
        try:
            create_exclusive(path, content)
        except OSError as e:
            failed.append(f"{path.name}（{type(e).__name__}）")
    subprocess.run([sys.executable, str(KIT_DIR / "env_report.py"), f"post-{step}", "0"])
    print(f"{step} の終了コード {code}")
    if failed:
        print(f"NG: 終了の記録を書けなかった：{failed}（time の記録は {OUT_RUN / (step + '.time')}）")
        return code if code != 0 else 4
    return code


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        raise SystemExit("使い方：launch.py analyze か launch.py recheck")
    return launch(sys.argv[1])


if __name__ == "__main__":
    sys.exit(main())
