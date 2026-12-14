"""実験 0045 ③：契約テストを決めた形で走らせる口（STUDY3_TOOL.md §6）。二つの形がある。

【--suite】OP1 の組①：既存の契約テストと seed を使わないテスト（study3.CONTRACT_SUITE）を、測定の commit で走らせ、記録
（study3.SUITE_KEYS）を --out に書く。予約の seed を使わない。承認の記録の contract_tests.suite に、この記録をそのまま置き、
study3.py の prepare が、その場で名前を集め直して照らす。

【既定（合成の seed）】OP1 の組②：③ の合成の seed の契約テスト（tests/integration/test_k4_study3_0045_seeds.py、53 件）。
道具の静的審査の後の、別の明示の技術の GO（具体的な審査の URL と、その GO が対象にした commit）の後だけ。一つの GO につき
一度だけ走る（--out を変えても、計算機を変えても走らない）：
- 走らせる前に、正本に排他の札 refs/heads/claims/0045-k4-study3/contract/<GO の URL の SHA-256> を「ないときだけ」作る
  （札の commit の親は GO の commit、木は claim.json（GO・commit・走らせる前の同一性））。札があれば走らない
- 走らせた後に、結果（study3.CONTRACT_RESULT_KEYS：完全性・終了の値・数・既定の名前の SHA-256・前後の同一性）を、札の
  commit を親にした commit で札に進める。技術の失敗・完全でない・予期しない例外でも結果を書き、札と結果を消さない
- 正本に書けなかった・確かめられなかったとき、手元の記録を書けなかったときは「未確定」（終了の値 4）で、成功にしない
- GO の URL は形だけを確かめる。形は GO の真正を示さない。真正と結果は、独立の結果の受理の審査が確かめる（承認の記録の
  study3_seeds.acceptance）
環境変数 ANIMA_0045_STUDY3_CONTRACT_SEEDS は、誤って集めないための補助で、GO そのものではない。この口は、それを自分で置く。

関門の口（run_contract_seeds.py。凍結）と同じ守りを、③ のテストのモジュール・既定の名前・範囲の照合の既知の道に当てる。
決めた環境の子の pytest・出力の封印・junit の読み・子の環境の確かめは、関門の口の関数を import して使う（写して直さない）。
完全性の判定（evaluate）は、既定の件数を引数にした形でここに置く（関門の口の文は 54 件に結び付いているため）。

守ること（関門の口と同じ）
- origin が正本で、HEAD が GO の commit とちょうど同じ、作業木に変更も追跡されないファイルもない、六つのファイル（関門の五つと
  ③ の事前登録）が固定の SHA-256、--out が作業木の外で空、GO の URL の形が具体的
- 範囲の照合：正本の全 branch の先端で、39301〜39399 の数が出るのは KNOWN_PATHS だけ（必要だが十分でない。使用の履歴の照合は
  GO の手続きで別に行う）
- 走らせる前に、同じ環境で、集めるテストの名前が既定の EXPECTED_COUNT 件とちょうど同じことを確かめる（seed を使わない）
- 外に出すのは、既定のテストの名前と結末、その数、完全性の区分、札と結果の commit だけ。値・例外の本文・時間を出さない
"""

import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


R = _load("run_contract_seeds_for_0045_study3", HERE / "run_contract_seeds.py")    # 関門の口（凍結）
S3 = _load("study3_for_0045_contract", HERE / "study3.py")
G = R.G

CONTRACT_RANGE = (39301, 39399)
ENV_NAME = "ANIMA_0045_STUDY3_CONTRACT_SEEDS"
ENV_VALUE = "39301-39399"
SEED_MODULE = "tests/integration/test_k4_study3_0045_seeds.py"
KNOWN_PATHS = R.KNOWN_PATHS | frozenset({
    "experiments/0045_k4_forward_gate/study3_preregistration.json", "experiments/0045_k4_forward_gate/STUDY3_TOOL.md",
    "experiments/0045_k4_forward_gate/run_study3_contract.py", "tests/integration/test_k4_study3_0045_seeds.py",
    "tests/integration/test_k4_study3_0045.py"})
OUTCOMES = R.OUTCOMES
ALLOWED_STRAY = R.ALLOWED_STRAY

# 既定の名前（承認したモジュールの関数と parametrize から。走らせずに、集めた名前と照合する）
SEEDS = ("39331", "39332", "39333")
_MOD = "tests.integration.test_k4_study3_0045_seeds::"
GROUPS = ("K4WC", "K4WR", "K3WC")
MUTATIONS = ("records", "OP2_meta", "OP2_destination", "OP3", "OP4", "OP5", "OP6", "OP7", "OP8", "OP9", "OP10", "OP11",
             "OP12", "OP13", "OP14")


def _named(func: str, params=("",)) -> list[str]:
    return [f"{_MOD}{func}{p}" for p in params]


EXPECTED_NAMES = frozenset(
    _named("test_recording_does_not_touch_the_bodies_for_either_rule",
           [f"[{s}-{c}-{g}]" for g in GROUPS for c in ("A1", "A2") for s in SEEDS])
    + _named("test_a_short_individual_passes_every_operation_check", [f"[{s}]" for s in SEEDS])
    + _named("test_the_declared_plan_individual_passes_every_operation_check")
    + _named("test_each_broken_record_is_stopped_by_its_named_check", [f"[{m}]" for m in MUTATIONS])
    + _named("test_frozen_traces_do_not_move_the_trajectory", [f"[{s}-{w}]" for w in ("K4WC", "K4WR") for s in SEEDS])
    + _named("test_the_label_swap_keeps_the_quantities_the_tool_computes", [f"[{s}]" for s in SEEDS])
    + _named("test_the_receptor_and_refire_lemmas_hold_in_every_system", [f"[{s}]" for s in SEEDS])
    + _named("test_a_corner_source_never_fires_and_results_exist", [f"[{x}]" for x in ("source1", "source2")])
    + _named("test_both_sources_silent_give_undefined_or_zero_without_any_source_firing")
    + _named("test_a_label_violation_withdraws_the_labels_without_changing_the_judgment"))
EXPECTED_COUNT = 18 + 3 + 1 + len(MUTATIONS) + 6 + 3 + 3 + 2 + 1 + 1


def evaluate_run(collected: list[str] | None, run: dict, expected: frozenset[str] = EXPECTED_NAMES) -> dict:
    """完全性と合否（関門の口の evaluate_run と同じ規則。文の件数を既定の件数にする）。"""
    n = len(expected)
    problems = []
    if collected is None:
        problems.append("走らせる前に、集めるテストの名前を得られなかった")
    elif len(collected) != n or set(collected) != expected:
        problems.append(f"集めるテストの名前が、既定の {n} 件と違う")
    code, results = run["returncode"], run["results"]
    if code is None:
        problems.append("子の pytest が打ち切られた・中断された")
    elif code not in (0, 1):
        problems.append("子の pytest の終了の値が、走り終えた値（0・1）でない")
    if run["junit_problem"]:
        problems.append(run["junit_problem"])
    tests, extra = [], 0
    if results is not None:
        names = [x for x, _o in results]
        if len(names) != len(set(names)):
            problems.append("junit の記録に、同じ名前が二度以上ある")
        if set(names) != expected:
            problems.append(f"junit の記録の名前の集合が、既定の {n} 件と違う（欠落・余分）")
        if any(o in ("skipped", "error") for _x, o in results):
            problems.append("skip か error の結末がある")
        tests = [[x, o] for x, o in results if x in expected]
        extra = sum(1 for x, _o in results if x not in expected)
    counts = {o: sum(1 for _x, r in tests if r == o) for o in OUTCOMES}
    complete = not problems
    all_passed = complete and code == 0 and counts["passed"] == n
    if complete and code == 0 and not all_passed:
        problems.append("子の pytest の終了の値が 0 なのに、passed でない結末がある")
        complete = False
    if complete and code == 1 and counts["failed"] == 0:
        problems.append("子の pytest の終了の値が 1 なのに、failed の結末がない")
        complete = False
    return {"complete": complete, "all_passed": all_passed and complete, "pytest_exit": code, "problems": problems,
            "tests": tests, "counts": counts, "names_outside_the_default": extra}


EXIT_ALL_PASSED, EXIT_NOT_ALL_PASSED, EXIT_REFUSED, EXIT_INCOMPLETE, EXIT_UNCONFIRMED = 0, 1, 2, 3, 4
SUITE_FILES = S3.CONTRACT_SUITE


def command_form(paths: list[str], *, seeds: bool) -> list[str]:
    """走らせる命令の形（機械や場所に依らない部分）。関門の口の pytest_command と同じ引数に、junit の XML を封印へ向ける。
    seeds が真なら、誤って集めないための環境変数を置く（GO ではない）。"""
    env = [f"{ENV_NAME}={ENV_VALUE}"] if seeds else []
    return [*env, "python", "-I", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", "<root>", "-c",
            "<root>/pyproject.toml", "--junitxml=<sealed>/junit.xml", *paths]


def identity(root: Path) -> dict:
    """走らせる前後で比べる同一性：src の digest、③ の道具のファイル、seed のテストのモジュールと、③ の seed を使わないテスト。"""
    files = (*S3.TOOL_FILES, SEED_MODULE, *SUITE_FILES)
    return {"src": G.src_digest(root), "files": {rel: G.sha256_file(root / rel) for rel in files}}


def contract_ref(go: str) -> str:
    return f"{S3.CLAIM_REF_PREFIX}/contract/{S3.contract_claim_digest(go)}"


def result_record(head: str, go: str, verdict: dict, unchanged: bool) -> dict:
    """正本の契約の札に置く結果（study3.CONTRACT_RESULT_KEYS）。値・例外の本文・時間の長さを入れない。"""
    names = [x for x, _o in verdict["tests"]]
    rec = {"commit": head, "go": go, "command": command_form([SEED_MODULE], seeds=True),
           "complete": verdict["complete"] and unchanged,
           "all_passed": verdict["all_passed"] and verdict["complete"] and unchanged, "pytest_exit": verdict["pytest_exit"],
           "counts": verdict["counts"], "names_sha256": S3.names_digest(names), "tests": verdict["tests"],
           "names_outside_the_default": verdict["names_outside_the_default"],
           "problems": verdict["problems"] + ([] if unchanged else ["走らせている間に src・道具・テストのファイルが変わった"]),
           "identity_unchanged": unchanged, "ran_at": datetime.datetime.now(datetime.UTC).isoformat()}
    assert set(rec) == S3.CONTRACT_RESULT_KEYS
    return rec


def failure_verdict(category: str) -> dict:
    return {"complete": False, "all_passed": False, "pytest_exit": None, "problems": [category], "tests": [],
            "counts": {o: 0 for o in OUTCOMES}, "names_outside_the_default": 0}


def _preflight(args, git, canonical) -> tuple[str, Path, Path]:
    """走らせる前の確かめ（両方の形に共通）。HEAD・正本・作業木・出力先・照合のファイル。"""
    (canonical or G.canonical_check)(git)
    head = git.check_clean_and_published()
    if head != args.approved_commit:
        raise G.AttemptRefused("HEAD が GO の commit と違う")
    if not G.GO_URL.match(args.go):
        raise G.AttemptRefused("GO の URL が具体的な審査の形でない")
    root, out = Path(git.repo).resolve(), args.out.resolve()
    if out == root or root in out.parents or (out.exists() and any(out.iterdir())):
        raise G.AttemptRefused("--out は作業木の外の空の場所に置く")
    if git.stray_files(".", allowed_parts=ALLOWED_STRAY):
        raise G.AttemptRefused("作業木に追跡されないファイルがある（ignored を含む。__pycache__・.pytest_cache を除く）")
    G.check_files(root, S3.CHECKED_FILES)
    environment = R.child_environment(root)
    if environment is None or (root / "src").resolve() not in Path(environment["core"]).resolve().parents:
        raise G.AttemptRefused("子の環境で、Core（anima_ll）がこの作業木の src から読まれない")
    return head, root, out


def run_suite(args, *, git=None, canonical=None, runner=None, collector=None) -> int:
    """OP1 の組①（seed を使わない）。記録を --out/suite_record.json に書き、標準出力にも同じものを出す。"""
    try:
        git = git or G.Git(ROOT)
        head, root, out = _preflight(args, git, canonical)
        before = identity(root)
        sealed = out / "sealed"
        sealed.mkdir(parents=True, exist_ok=False)
        os.chmod(sealed, 0o700)
        collected = (collector or R.collect_names)(root, list(SUITE_FILES), {}, sealed)
        if not collected or len(collected) != len(set(collected)):
            raise G.AttemptRefused("走らせる前に、集めるテストの名前を得られなかった")
    except (G.AttemptRefused, G.DeclarationMismatch) as exc:
        print(f"走らせない：{exc}", file=sys.stderr)
        return EXIT_REFUSED
    except BaseException as exc:          # noqa: BLE001 — 走らせる前の予期しない例外・中断。中身を出さない
        print(f"走らせない（予期しない例外 {type(exc).__name__}）", file=sys.stderr)
        return EXIT_REFUSED
    try:
        run = (runner or R.run_isolated_pytest)(root, list(SUITE_FILES), {}, sealed)
        verdict = evaluate_run(collected, run, frozenset(collected))
        unchanged = identity(root) == before
        record = {"commit": head, "command": command_form(list(SUITE_FILES), seeds=False), "test_files": list(SUITE_FILES),
                  "files_sha256": {f: G.sha256_file(root / f) for f in SUITE_FILES},
                  "names_sha256": S3.names_digest(collected), "count": len(collected), "counts": verdict["counts"],
                  "pytest_exit": verdict["pytest_exit"], "complete": verdict["complete"] and unchanged,
                  "all_passed": verdict["all_passed"] and unchanged,
                  "ran_at": datetime.datetime.now(datetime.UTC).isoformat()}
        assert set(record) == S3.SUITE_KEYS
        G.write_exclusive(out / "suite_record.json", record)
        print(json.dumps(record, ensure_ascii=False))
    except BaseException as exc:          # noqa: BLE001 — 走らせた後の予期しない例外。区分だけを出す
        print(json.dumps({"complete": False, "problems": [f"予期しない例外 {type(exc).__name__}"]}, ensure_ascii=False))
        return EXIT_INCOMPLETE
    if not record["complete"]:
        return EXIT_INCOMPLETE
    return EXIT_ALL_PASSED if record["all_passed"] else EXIT_NOT_ALL_PASSED


def _push_result(git, head: str, go: str, ref: str, claim_commit: str, claim_bytes: bytes, result: dict) -> str | None:
    """結果を札の commit の子として正本の札に進める。進めたら結果の commit、確かめられなければ None。"""
    try:
        result_bytes = (json.dumps(result, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
        commit = git.commit_files({"claim.json": claim_bytes, "result.json": result_bytes}, claim_commit,
                                  f"0045 study3 contract result {S3.contract_claim_digest(go)}")
        if not git.push_update(commit, ref, claim_commit):
            return None
        return commit if git.remote_refs(f"{S3.CLAIM_REF_PREFIX}/contract").get(ref) == commit else None
    except BaseException:                 # noqa: BLE001 — 確かめられない
        return None


def main(argv: list[str] | None = None, *, git=None, canonical=None, seed_scan=None, runner=None,
         collector=None) -> int:
    """終了の値：0 ＝ 完全で全件 passed、1 ＝ 完全だが passed でない結末がある、2 ＝ 走らせない（札の前）、3 ＝ 完全でない・
    予期しない例外（結果は札に書いた）、4 ＝ 未確定（札・結果・手元の記録を確かめられない。成功にしない）。

    キーワードの引数は契約テストのためだけ（コマンドの口からは差し替えられない）。
    """
    parser = argparse.ArgumentParser(description="実験 0045 ③ の契約テスト（STUDY3_TOOL.md §6）")
    parser.add_argument("--suite", action="store_true", help="OP1 の組①（seed を使わない）。承認の記録の準備で走らせる")
    parser.add_argument("--approved-commit", required=True, help="GO が対象にした commit（40 字）")
    parser.add_argument("--go", required=True, help="明示の技術の GO の具体的な審査の URL（形だけを確かめる）")
    parser.add_argument("--out", type=Path, required=True, help="作業木の外の、空の場所")
    args = parser.parse_args(argv)
    if args.suite:
        return run_suite(args, git=git, canonical=canonical, runner=runner, collector=collector)
    try:
        git = git or G.Git(ROOT)
        head, root, out = _preflight(args, git, canonical)
        unknown = [(p, n) for p, n in (seed_scan or G.scan_seed_mentions)(git, *CONTRACT_RANGE) if p not in KNOWN_PATHS]
        if unknown:
            raise G.AttemptRefused(f"契約の seed の範囲が、決めた文書とテストのほかに出る：{sorted({p for p, _n in unknown})}")
        ref = contract_ref(args.go)
        if git.remote_refs(f"{S3.CLAIM_REF_PREFIX}/contract").get(ref) is not None:
            raise G.AttemptRefused("この GO の契約の札が正本に既にある（一つの GO につき一度だけ。走らせ直さない）")
        before = identity(root)
        sealed = out / "sealed"
        sealed.mkdir(parents=True, exist_ok=False)
        os.chmod(sealed, 0o700)
        env_extra = {ENV_NAME: ENV_VALUE}
        collected = (collector or R.collect_names)(root, [SEED_MODULE], env_extra, sealed)   # 走らせない（seed を使わない）
        if collected is None or len(collected) != EXPECTED_COUNT or set(collected) != EXPECTED_NAMES:
            raise G.AttemptRefused(f"集めるテストの名前が、既定の {EXPECTED_COUNT} 件とちょうど同じでない")
        claim = {"go": args.go, "commit": head, "identity_before_sha256":
                 hashlib.sha256(json.dumps(before, sort_keys=True).encode("utf-8")).hexdigest(),
                 "claimed_at": datetime.datetime.now(datetime.UTC).isoformat()}
        claim_bytes = (json.dumps(claim, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
        claim_commit = git.commit_files({"claim.json": claim_bytes}, head,
                                        f"0045 study3 contract claim {S3.contract_claim_digest(args.go)}")
        status = git.push_create(claim_commit, ref)
    except (G.AttemptRefused, G.DeclarationMismatch) as exc:
        print(f"走らせない：{exc}", file=sys.stderr)
        return EXIT_REFUSED
    except BaseException as exc:          # noqa: BLE001 — 走らせる前の予期しない例外・中断。中身を出さない
        print(f"走らせない（予期しない例外 {type(exc).__name__}）", file=sys.stderr)
        return EXIT_REFUSED
    if status == "rejected":
        print("走らせない：この GO の契約の札を作れなかった（既にある）", file=sys.stderr)
        return EXIT_REFUSED
    if status != "created":
        print(json.dumps({"status": "unconfirmed", "stage": "claim"}, ensure_ascii=False))
        return EXIT_UNCONFIRMED
    # ---- 札の後：何が起きても結果を札に書く（技術の失敗を含む）。走らせ直さない ----
    try:
        run = (runner or R.run_isolated_pytest)(root, [SEED_MODULE], env_extra, sealed)
        verdict = evaluate_run(collected, run)
        unchanged = identity(root) == before
    except BaseException as exc:          # noqa: BLE001 — 走らせた後の予期しない例外。区分だけを書く
        verdict = failure_verdict(f"予期しない例外 {type(exc).__name__}")
        try:
            unchanged = identity(root) == before
        except BaseException:             # noqa: BLE001 — 同一性を確かめられない：変わったとみなす
            unchanged = False
    result = result_record(head, args.go, verdict, unchanged)
    result_commit = _push_result(git, head, args.go, ref, claim_commit, claim_bytes, result)
    public = {"claim_ref": ref, "claim_commit": claim_commit, "result_commit": result_commit, **result}
    try:
        G.write_exclusive(out / "claim.json", claim_bytes)
        G.write_exclusive(out / "result.json", result)
        G.write_exclusive(out / "public_summary.json", public)
        local_ok = True
    except BaseException:                 # noqa: BLE001 — 手元に書けない：未確定
        local_ok = False
    if result_commit is None or not local_ok:
        print(json.dumps({"status": "unconfirmed", "stage": "result" if result_commit is None else "local",
                          "claim_commit": claim_commit}, ensure_ascii=False))
        return EXIT_UNCONFIRMED
    print(json.dumps(public, ensure_ascii=False))
    if not result["complete"]:
        return EXIT_INCOMPLETE
    return EXIT_ALL_PASSED if result["all_passed"] else EXIT_NOT_ALL_PASSED


if __name__ == "__main__":
    raise SystemExit(main())
