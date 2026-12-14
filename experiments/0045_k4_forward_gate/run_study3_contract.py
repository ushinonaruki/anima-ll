"""実験 0045 ③：合成の seed を使う契約テスト（tests/integration/test_k4_study3_0045_seeds.py）を、決めた形で一度ずつ走らせる口。

【走らせる条件】道具の静的審査の後の、別の明示の技術の GO（具体的な審査の URL と、その GO が対象にした commit）の後だけ。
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
- 外に出すのは、既定のテストの名前と結末、その数、完全性の区分だけ。値・例外の本文・時間を出さない。走らせ直さない
"""

import argparse
import datetime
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


EXIT_ALL_PASSED, EXIT_NOT_ALL_PASSED, EXIT_REFUSED, EXIT_INCOMPLETE = 0, 1, 2, 3


def main(argv: list[str] | None = None, *, git=None, canonical=None, seed_scan=None, runner=None,
         collector=None) -> int:
    """終了の値：0 ＝ 完全で全件 passed、1 ＝ 完全だが passed でない結末がある、2 ＝ 走らせない、3 ＝ 完全でない・予期しない例外。

    キーワードの引数は契約テストのためだけ（コマンドの口からは差し替えられない）。
    """
    parser = argparse.ArgumentParser(description="実験 0045 ③ の合成の seed の契約テスト（STUDY3_TOOL.md）")
    parser.add_argument("--approved-commit", required=True, help="GO が対象にした commit（40 字）")
    parser.add_argument("--go", required=True, help="明示の技術の GO の具体的な審査の URL")
    parser.add_argument("--out", type=Path, required=True, help="作業木の外の、空の場所")
    args = parser.parse_args(argv)
    try:
        git = git or G.Git(ROOT)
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
        unknown = [(p, n) for p, n in (seed_scan or G.scan_seed_mentions)(git, *CONTRACT_RANGE) if p not in KNOWN_PATHS]
        if unknown:
            raise G.AttemptRefused(f"契約の seed の範囲が、決めた文書とテストのほかに出る：{sorted({p for p, _n in unknown})}")
        environment = R.child_environment(root)
        if environment is None or (root / "src").resolve() not in Path(environment["core"]).resolve().parents:
            raise G.AttemptRefused("子の環境で、Core（anima_ll）がこの作業木の src から読まれない")
        src_before = G.src_digest(root)
        sealed = out / "sealed"
        sealed.mkdir(parents=True, exist_ok=False)
        os.chmod(sealed, 0o700)
        env_extra = {ENV_NAME: ENV_VALUE}
        collected = (collector or R.collect_names)(root, [SEED_MODULE], env_extra, sealed)   # 走らせない（seed を使わない）
        if collected is None or len(collected) != EXPECTED_COUNT or set(collected) != EXPECTED_NAMES:
            raise G.AttemptRefused(f"集めるテストの名前が、既定の {EXPECTED_COUNT} 件とちょうど同じでない")
    except (G.AttemptRefused, G.DeclarationMismatch) as exc:
        print(f"走らせない：{exc}", file=sys.stderr)
        return EXIT_REFUSED
    except BaseException as exc:          # noqa: BLE001 — 走らせる前の予期しない例外・中断。中身を出さない
        print(f"走らせない（予期しない例外 {type(exc).__name__}）", file=sys.stderr)
        return EXIT_REFUSED
    try:
        run = (runner or R.run_isolated_pytest)(root, [SEED_MODULE], env_extra, sealed)
        verdict = evaluate_run(collected, run)
        if G.src_digest(root) != src_before:
            verdict["problems"].append("走らせている間に src が変わった")
            verdict["complete"] = verdict["all_passed"] = False
        public = {"commit": head, "go": args.go, "ran_at": datetime.datetime.now(datetime.UTC).isoformat(),
                  "environment": {k: v for k, v in environment.items() if k != "core"}, **verdict}
        G.write_exclusive(out / "public_summary.json", public)
        print(json.dumps(public, ensure_ascii=False))
    except BaseException as exc:          # noqa: BLE001 — 走らせた後の予期しない例外・中断。区分だけを出す
        print(json.dumps({"complete": False, "problems": [f"予期しない例外 {type(exc).__name__}"]}, ensure_ascii=False))
        return EXIT_INCOMPLETE
    if not public["complete"]:
        return EXIT_INCOMPLETE
    return EXIT_ALL_PASSED if public["all_passed"] else EXIT_NOT_ALL_PASSED


if __name__ == "__main__":
    raise SystemExit(main())
