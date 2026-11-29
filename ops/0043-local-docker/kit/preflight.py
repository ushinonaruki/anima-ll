"""事前の確認（来歴の照合）。固定 commit の道具を checkout の中から読み込み、次を確かめる。

- Python 3.13.18・依存の版（expected.json）・PyYAML の libyaml
- 実際の読み込み元：anima_ll と 0043 の道具が /work/repo の中から読まれ、site-packages の anima-ll がないこと
- Git の HEAD・未追跡を含めた clean（guard.verify_clean_commit）と、tree が固定の tree であること
- protocol（ファイル・正規化した JSON）・関門の SHA-256、alignment
- O1：原 O1 の記録と固定 7 テストファイルの SHA-256（analyze.o1_check・recheck.o1_problems の両方）、結果の行が 1750 passed
- 終了の記録：200 seed が completed・測定 commit が一つ（analyze.verify_records）、seed の集合（recheck.seed_set_problems）
- manifest そのものの SHA-256 が固定の値、原記録 601/601 と run.lock が manifest と一致、解析・検算の出力の有無が段階に合うこと、ほかのプロセスがないこと

使い方：python /kit/preflight.py <check|capacity|pre-analyze|pre-recheck>
表示するのは ok／ng だけ（記録の中身・現象の値は表示しない）。
"""
from __future__ import annotations

import importlib.metadata
import json
import os
import platform
import subprocess
import sys

from common import (DATA, EXPECTED, OUT, PACKAGE, REPO, RESULTS, finish, identity, other_processes, sha256_file, tools,
                    verify_manifest)

STAGES = ("check", "capacity", "pre-analyze", "pre-recheck")


def main() -> int:
    stage = sys.argv[1] if len(sys.argv) > 1 else "check"
    if stage not in STAGES:
        raise SystemExit(f"段階は {STAGES} のどれか")
    checks, record = {}, {"stage": stage, "identity": identity()}
    commit = EXPECTED["measurement_commit"]
    checks["Python が 3.13.18"] = platform.python_version() == EXPECTED["python"]
    versions = {}
    for name, want in EXPECTED["packages"].items():
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    record["packages"] = versions
    checks["依存の版が測定環境と同じ"] = versions == EXPECTED["packages"]
    try:
        importlib.metadata.version("anima-ll")
        checks["anima-ll が site-packages に入っていない（checkout の src だけから読む）"] = False
    except importlib.metadata.PackageNotFoundError:
        checks["anima-ll が site-packages に入っていない（checkout の src だけから読む）"] = True
    checks["PYTHONPATH が checkout の src"] = os.environ.get("PYTHONPATH") == str(REPO / "src")
    checks["今のフォルダが checkout の直下"] = os.getcwd() == str(REPO)

    T = tools()
    AN, RC = T["AN"], T["RC"]
    import anima_ll
    import yaml
    origins = {"anima_ll": anima_ll.__file__, "yaml": yaml.__file__,
               **{k: m.__file__ for k, m in T.items()}, "measure": AN.M.__file__}
    record["import_origins"] = origins
    checks["anima_ll・0043 の道具の読み込み元が checkout の中"] = all(
        str(origins[k]).startswith(str(REPO) + "/") for k in ("anima_ll", "AN", "RC", "R", "measure"))
    checks["PyYAML の libyaml の有無が測定環境と同じ"] = yaml.__with_libyaml__ is EXPECTED["yaml_with_libyaml"]

    try:
        AN.G.verify_clean_commit(REPO, commit)
        checks["guard.verify_clean_commit（HEAD が固定 commit、clean）"] = True
    except AN.G.GuardError:
        checks["guard.verify_clean_commit（HEAD が固定 commit、clean）"] = False
    tree = subprocess.run(["git", "rev-parse", "HEAD^{tree}"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    checks["tree が固定の tree"] = tree == EXPECTED["tree"]
    checks["protocol のファイルの SHA-256"] = AN.PROTOCOL_SHA256 == RC.PROTOCOL_FILE_SHA256 == EXPECTED["protocol_file_sha256"]
    checks["protocol の正規化した JSON の SHA-256"] = (
        RC.canonical_protocol_sha256(AN.PROTOCOL_AS_STORED) == RC.PROTOCOL_JSON_SHA256 == EXPECTED["protocol_json_sha256"])
    checks["関門の SHA-256"] = AN.GATE_SHA256 == RC.GATE_SHA256 == EXPECTED["gate_sha256"]
    try:
        AN.ALIGN.check(AN.PROTOCOL)
        checks["alignment"] = True
    except Exception:                                                # noqa: BLE001  どの失敗も ng
        checks["alignment"] = False
    checks["O1 の契約テストは固定の 7 ファイル"] = len(AN.CONTRACT_TESTS) == EXPECTED["contract_test_files"]
    checks["原 O1 の記録（analyze.o1_check）"] = AN.o1_check(DATA, commit) == []
    checks["原 O1 の記録（recheck.o1_problems）"] = RC.o1_problems(DATA, commit, REPO) == []
    try:
        o1 = json.loads((DATA / AN.O1_FILE).read_text(encoding="utf-8"))
        checks["原 O1 の結果の行が 1750 passed"] = str(o1.get("summary", "")).startswith(EXPECTED["o1_summary_prefix"]) and o1.get("exit_code") == 0
    except (OSError, ValueError):
        checks["原 O1 の結果の行が 1750 passed"] = False

    seeds = AN.expected_seeds("formal")
    records = AN.verify_records(DATA, "formal", seeds)
    checks["200 seed の終了の記録が completed・測定 commit が一つ"] = (
        len(seeds) == EXPECTED["individuals"] and records["state"] == "complete"
        and records["measurement_commit"] == commit and not records["problems"])
    checks["seed の集合（recheck.seed_set_problems）"] = RC.seed_set_problems("formal", list(seeds)) == []
    checks["manifest そのものの SHA-256 が固定の値"] = sha256_file(PACKAGE / "manifest_601.json") == EXPECTED["manifest_sha256"]
    manifest = json.loads((PACKAGE / "manifest_601.json").read_text(encoding="utf-8"))
    m = verify_manifest(DATA, manifest)
    allowed_new = {"report.json", "analysis_log.jsonl"} if stage == "pre-recheck" else set()
    checks["原記録が manifest と 601/601 一致（run.lock を含む）"] = (
        m["matched"] == m["listed"] == EXPECTED["record_count"] and not m["problems"]
        and set(m["unexpected_files"]) <= allowed_new)
    outputs = {n: (DATA / n).exists() for n in ("report.json", "analysis_log.jsonl")}
    if stage == "pre-recheck":
        checks["解析の出力（report・analysis_log）がある"] = all(outputs.values())
    else:
        checks["解析の出力（report・analysis_log）がまだない"] = not any(outputs.values())
    checks["検算の JSON がまだない"] = not (RESULTS / EXPECTED["recheck_json"]).exists()
    procs = other_processes()
    record["other_processes"] = procs
    checks["このコンテナの中に、ほかのプロセスがない"] = procs == []
    return finish(f"preflight_{stage}", checks, record, OUT / "preflight")


if __name__ == "__main__":
    sys.exit(main())
