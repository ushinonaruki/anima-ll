"""実験 0045：合成の seed（39301〜39399）を使う共通の契約テストを、決めた形で一度ずつ走らせる口（TOOL.md §5.3）。

【走らせる条件】範囲の照合と、明示の技術の GO（具体的な審査の URL と、その GO が対象にした commit）の後だけ。環境変数
ANIMA_0045_CONTRACT_SEEDS は、誤って集めないための補助で、GO そのものではない。この口は、その環境変数を自分で置く。

守ること
- origin が正本で、HEAD が GO の commit とちょうど同じ、作業木に変更も追跡されないファイル（ignored を含む。__pycache__ と
  .pytest_cache を除く）もない、五つのファイルが固定の SHA-256、--out が作業木の外で空、GO の URL の形が具体的
- 範囲の照合：正本の全 branch の先端で、39301〜39399 の数が出るのは、下の KNOWN_PATHS（設計の文書・契約テスト・この口）だけ。
  これは必要だが十分でない。使用の履歴（関連の履歴・台帳・手元の実行）の照合は、GO の手続きで別に行う
- 子の pytest は、決めた環境だけで走らせる（親の環境を継がない。PATH・HOME・TMPDIR・TZ のほかは、決めた値だけ。
  PYTEST_ADDOPTS・PYTHONPATH・プラグインの自動の読み込み・利用者の site を通さない。python は -I で走らせる）
- 走らせる前に、同じ環境で、集めるテストの名前が既定の 54 件（EXPECTED_NAMES）とちょうど同じことを確かめる（seed を使わない）
- 走らせるのは決めたコマンドだけ（pytest、決めたモジュール 1 つ、junit の XML を封印の場所へ）。pytest の標準出力と標準エラー
  （例外の本文・警告・捕まえた出力を含む）は封印の場所のログに向け、外に出さない
- 完全性：子の pytest の終了の値、junit の XML が読めること、名前が既定の 54 件とちょうど同じで一意なこと、skip・error が
  ないことを確かめる。どれかが欠ければ「完全でない」とし、成功にしない（終了の値 3）。走らせ直さない
- 外に出すのは、既定のテストの名前と結末（passed・failed・error・skipped）、その数、完全性の区分だけ。既定にない名前は数だけ。
  値・例外の本文・時間を出さない。予期しない例外は区分だけを出す
- 契約の seed は契約テストにだけ使う。失敗の後の技術の確かめのための再実行は、新しい GO（同じ契約の用途）の後だけで、結果を
  見て seed・予定・テストを変えない
"""

import argparse
import datetime
import json
import os
import signal
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _load_gate():
    import importlib.util
    spec = importlib.util.spec_from_file_location("gate_0045_for_contract_seeds", HERE / "gate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


G = _load_gate()

CONTRACT_RANGE = (39301, 39399)
ENV_VALUE = "39301-39399"
SEED_MODULE = "tests/integration/test_k4_gate_0045_seeds.py"
KNOWN_PATHS = frozenset({
    "experiments/0045_k4_forward_gate/README.md", "experiments/0045_k4_forward_gate/gate_declaration.json",
    "experiments/0045_k4_forward_gate/fixed_before_gate.json", "experiments/0045_k4_forward_gate/TOOL.md",
    "experiments/0045_k4_forward_gate/run_contract_seeds.py", "docs/n6-configuration-candidates-f2-review.md",
    "tests/integration/test_k4_gate_0045_seeds.py", "tests/integration/test_k4_gate_0045.py",
})
OUTCOMES = ("passed", "failed", "error", "skipped")
PASS_ENV = ("PATH", "HOME", "TMPDIR", "TZ")
FIXED_ENV = {"PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1",
             "LC_ALL": "C.UTF-8"}
PYTEST_TIMEOUT_SECONDS = 4 * 3600
ALLOWED_STRAY = ("__pycache__", ".pytest_cache")

# 既定の 54 件（承認したモジュールの 10 の関数と parametrize から。走らせずに、集めた名前と照合する）
_SEEDS = ("39301", "39302", "39303")
_MOD = "tests.integration.test_k4_gate_0045_seeds::"


def _named(func: str, params=("",)) -> list[str]:
    return [f"{_MOD}{func}{p}" for p in params]


EXPECTED_NAMES = frozenset(
    _named("test_k3_w_c_bodies_reproduce_the_as2b_tool_bit_for_bit",
           [f"[{r}-{o}-{c}-{s}]" for r, o in (("True", "True"), ("False", "True"), ("True", "False"))
            for c in ("A1", "A2") for s in _SEEDS])
    + _named("test_k4_birth_of_s1_to_s3_equals_k3_for_every_cue_role")
    + _named("test_the_four_bodies_share_birth_ids_and_roles_and_differ_at_pulse_zero_only_as_declared",
             [f"[{s}]" for s in _SEEDS])
    + _named("test_built_bodies_have_the_declared_wiring_brain_values_and_initial_weights", [f"[{s}]" for s in _SEEDS])
    + _named("test_short_runs_of_all_bodies_pass_the_gate_validity_checks")
    + _named("test_the_gate_run_body_on_the_declared_schedule_is_valid_and_deterministic")
    + _named("test_removing_the_outlet_reproduces_the_k4_passive_form_with_the_same_cues",
             [f"[{w}-{s}]" for w in ("W_C", "W_R") for s in _SEEDS])
    + _named("test_an_unanswering_world_leaves_the_brain_as_without_the_outlet",
             [f"[{w}-{s}]" for w in ("W_C", "W_R") for s in _SEEDS])
    + _named("test_the_exit_touches_the_brain_only_through_sensory_events",
             [f"[{c}-{w}-{s}]" for c in ("A1", "A2") for w in ("W_C", "W_R") for s in _SEEDS])
    + _named("test_a_k4_clone_continues_exactly_like_the_original_and_shares_nothing", [f"[{s}]" for s in _SEEDS]))
EXPECTED_COUNT = 54


def child_env(env_extra: dict[str, str]) -> dict[str, str]:
    """子の環境：親から継ぐのは PASS_ENV だけ。ほかは決めた値（PYTEST_ADDOPTS・PYTHONPATH などは通らない）。"""
    env = {k: os.environ[k] for k in PASS_ENV if k in os.environ}
    env.update(FIXED_ENV)
    env.update(env_extra)
    return env


def pytest_command(root: Path, *args: str) -> list[str]:
    return [sys.executable, "-I", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", str(root),
            "-c", str(root / "pyproject.toml"), *args]


def node_to_name(node: str) -> str:
    """"tests/integration/test_x.py::test_y[p]" → "tests.integration.test_x::test_y[p]"（junit の classname::name の形）。"""
    path, name = node.split("::", 1)
    return path[:-3].replace("/", ".") + "::" + name


def _run_sealed(cmd: list[str], root: Path, env: dict, log: Path, timeout: float) -> int | None:
    """子を新しいセッションで走らせ、出力をすべて log に向ける。打ち切り・中断では群れを止めて None を返す。"""
    with open(log, "xb") as out:
        proc = subprocess.Popen(cmd, cwd=root, env=env, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            return proc.wait(timeout=timeout)
        except BaseException:             # noqa: BLE001 — 打ち切り・中断：子の群れを止めて、完全でないとする
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            return None
        finally:
            os.chmod(log, 0o400)


def collect_names(root: Path, test_paths: list[str], env_extra: dict[str, str], sealed: Path) -> list[str] | None:
    """同じ環境で、集めるテストの名前だけを得る（走らせない）。出力は封印の場所へ。読めなければ None。"""
    log = sealed / "collect_output.log"
    code = _run_sealed(pytest_command(root, "--collect-only", *test_paths), root, child_env(env_extra), log, 600)
    if code != 0:
        return None
    nodes = [line.strip() for line in log.read_text(encoding="utf-8", errors="replace").splitlines()
             if "::" in line and not line.startswith(" ")]
    return [node_to_name(n) for n in nodes]


def read_junit(junit: Path) -> tuple[list[list[str]] | None, str | None]:
    """junit の XML から (名前, 結末) の列を読む。ない・壊れている・testcase がないときは (None, 区分)。"""
    if not junit.exists():
        return None, "junit の記録がない"
    try:
        root = ET.parse(junit).getroot()
    except (ET.ParseError, OSError):
        return None, "junit の記録が壊れている"
    results = []
    for case in root.iter("testcase"):
        outcome = "passed"
        for child in case:
            if child.tag in ("failure", "error", "skipped"):
                outcome = {"failure": "failed", "error": "error", "skipped": "skipped"}[child.tag]
                break
        results.append([f"{case.get('classname')}::{case.get('name')}", outcome])
    if not results:
        return None, "junit の記録にテストがない"
    return results, None


def run_isolated_pytest(root: Path, test_paths: list[str], env_extra: dict[str, str], sealed: Path,
                        timeout: float = PYTEST_TIMEOUT_SECONDS) -> dict:
    """pytest を決めた環境の別のプロセスで走らせ、出力をすべて封印の場所に向け、終了の値と junit の (名前, 結末) を返す。"""
    if not sealed.exists():
        sealed.mkdir(parents=True, exist_ok=False)
        os.chmod(sealed, 0o700)
    junit = sealed / "junit.xml"
    code = _run_sealed(pytest_command(root, f"--junitxml={junit}", *test_paths), root, child_env(env_extra),
                       sealed / "pytest_output.log", timeout)
    if junit.exists():
        os.chmod(junit, 0o400)
    results, problem = read_junit(junit)
    return {"returncode": code, "results": results, "junit_problem": problem}


def evaluate_run(collected: list[str] | None, run: dict, expected: frozenset[str] = EXPECTED_NAMES) -> dict:
    """完全性と合否を決める。公開する欄は、既定の名前の結末・数・完全性の区分（決めた文の列）・子の終了の値だけ。"""
    problems = []
    if collected is None:
        problems.append("走らせる前に、集めるテストの名前を得られなかった")
    elif len(collected) != len(expected) or set(collected) != expected:
        problems.append("集めるテストの名前が、既定の 54 件と違う")
    code, results = run["returncode"], run["results"]
    if code is None:
        problems.append("子の pytest が打ち切られた・中断された")
    elif code not in (0, 1):
        problems.append("子の pytest の終了の値が、走り終えた値（0・1）でない")
    if run["junit_problem"]:
        problems.append(run["junit_problem"])
    tests, extra = [], 0
    if results is not None:
        names = [n for n, _o in results]
        if len(names) != len(set(names)):
            problems.append("junit の記録に、同じ名前が二度以上ある")
        if set(names) != expected:
            problems.append("junit の記録の名前の集合が、既定の 54 件と違う（欠落・余分）")
        if any(o in ("skipped", "error") for _n, o in results):
            problems.append("skip か error の結末がある")
        tests = [[n, o] for n, o in results if n in expected]
        extra = sum(1 for n, _o in results if n not in expected)
    counts = {o: sum(1 for _n, r in tests if r == o) for o in OUTCOMES}
    complete = not problems
    all_passed = complete and code == 0 and counts["passed"] == len(expected)
    if complete and code == 0 and not all_passed:
        problems.append("子の pytest の終了の値が 0 なのに、passed でない結末がある")
        complete = False
    if complete and code == 1 and counts["failed"] == 0:
        problems.append("子の pytest の終了の値が 1 なのに、failed の結末がない")
        complete = False
    return {"complete": complete, "all_passed": all_passed and complete, "pytest_exit": code, "problems": problems,
            "tests": tests, "counts": counts, "names_outside_the_default": extra}


def summarize(results: list[list[str]]) -> dict[str, int]:
    return {o: sum(1 for _n, r in results if r == o) for o in OUTCOMES}


def child_environment(root: Path) -> dict | None:
    """子と同じ環境・同じ path の並びで、Core の場所と依存の版を読む（pytest の pythonpath と同じく src・tests を前に置く）。"""
    code = ("import sys, json, platform; sys.path[:0] = [sys.argv[1] + '/src', sys.argv[1] + '/tests']\n"
            "import anima_ll, yaml, pytest\n"
            "print(json.dumps({'core': anima_ll.__file__, 'python': platform.python_version(),"
            " 'implementation': platform.python_implementation(), 'machine': platform.machine(),"
            " 'system': platform.system(), 'pyyaml': yaml.__version__, 'pytest': pytest.__version__}))")
    res = subprocess.run([sys.executable, "-I", "-c", code, str(root)], cwd=root, env=child_env({}),
                         capture_output=True, timeout=120, check=False)
    if res.returncode != 0:
        return None
    try:
        return json.loads(res.stdout.decode("utf-8").strip().splitlines()[-1])
    except (ValueError, IndexError):
        return None


EXIT_ALL_PASSED, EXIT_NOT_ALL_PASSED, EXIT_REFUSED, EXIT_INCOMPLETE = 0, 1, 2, 3


def main(argv: list[str] | None = None, *, git=None, canonical=None, seed_scan=None, runner=None,
         collector=None) -> int:
    """終了の値：0 ＝ 完全で全件 passed、1 ＝ 完全だが passed でない結末がある、2 ＝ 走らせない、3 ＝ 完全でない・予期しない例外。

    キーワードの引数は契約テストのためだけ（コマンドの口からは差し替えられない）。
    """
    parser = argparse.ArgumentParser(description="実験 0045 の合成の seed の契約テスト（TOOL.md §5.3）")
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
        G.check_files(root)
        unknown = [(p, n) for p, n in (seed_scan or G.scan_seed_mentions)(git, *CONTRACT_RANGE) if p not in KNOWN_PATHS]
        if unknown:
            raise G.AttemptRefused(f"契約の seed の範囲が、決めた文書とテストのほかに出る：{sorted({p for p, _n in unknown})}")
        environment = child_environment(root)
        if environment is None or (root / "src").resolve() not in Path(environment["core"]).resolve().parents:
            raise G.AttemptRefused("子の環境で、Core（anima_ll）がこの作業木の src から読まれない")
        src_before = G.src_digest(root)
        sealed = out / "sealed"
        sealed.mkdir(parents=True, exist_ok=False)
        os.chmod(sealed, 0o700)
        env_extra = {"ANIMA_0045_CONTRACT_SEEDS": ENV_VALUE}
        collected = (collector or collect_names)(root, [SEED_MODULE], env_extra, sealed)      # 走らせない（seed を使わない）
        if collected is None or len(collected) != EXPECTED_COUNT or set(collected) != EXPECTED_NAMES:
            raise G.AttemptRefused("集めるテストの名前が、既定の 54 件とちょうど同じでない")
    except (G.AttemptRefused, G.DeclarationMismatch) as exc:
        print(f"走らせない：{exc}", file=sys.stderr)
        return EXIT_REFUSED
    except BaseException as exc:          # noqa: BLE001 — 走らせる前の予期しない例外・中断。中身を出さない
        print(f"走らせない（予期しない例外 {type(exc).__name__}）", file=sys.stderr)
        return EXIT_REFUSED
    try:
        run = (runner or run_isolated_pytest)(root, [SEED_MODULE], env_extra, sealed)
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
