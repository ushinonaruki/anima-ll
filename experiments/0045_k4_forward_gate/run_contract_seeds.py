"""実験 0045：合成の seed（39301〜39399）を使う共通の契約テストを、決めた形で一度ずつ走らせる口（TOOL.md §5.3）。

【走らせる条件】範囲の照合と、明示の技術の GO（具体的な審査の URL と、その GO が対象にした commit）の後だけ。環境変数
ANIMA_0045_CONTRACT_SEEDS は、誤って集めないための補助で、GO そのものではない。この口は、その環境変数を自分で置く。

守ること
- origin が正本で、HEAD が GO の commit とちょうど同じ、作業木に変更がない、--out が作業木の外で空、GO の URL の形が具体的
- 範囲の照合：正本の全 branch で、39301〜39399 の数が出るのは、下の KNOWN_PATHS（設計の文書・契約テスト・この口）だけ
- 走らせるのは決めたコマンドだけ（pytest、決めたモジュール 1 つ、junit の XML を封印の場所へ）。pytest の標準出力と標準エラー
  （例外の本文・警告・捕まえた出力を含む）は封印の場所のログに向け、外に出さない
- 外に出すのは、テストの名前と結末（passed・failed・error・skipped）と、その数だけ。値・例外の本文・時間を出さない
- 契約の seed は契約テストにだけ使う。失敗の後の技術の確かめのための再実行は、新しい GO（同じ契約の用途）の後だけで、結果を
  見て seed・予定・テストを変えない
"""

import argparse
import datetime
import json
import os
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


def run_isolated_pytest(root: Path, test_paths: list[str], env_extra: dict[str, str], sealed: Path) -> list[list[str]]:
    """pytest を別のプロセスで走らせ、出力をすべて封印の場所に向け、junit の XML から (名前, 結末) だけを読む。"""
    sealed.mkdir(parents=True, exist_ok=False)
    os.chmod(sealed, 0o700)
    junit = sealed / "junit.xml"
    log = sealed / "pytest_output.log"
    env = {**os.environ, **env_extra, "PYTHONDONTWRITEBYTECODE": "1"}
    with open(log, "wb") as out:
        subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", str(root),
                        "-c", str(root / "pyproject.toml"), f"--junitxml={junit}", *test_paths],
                       cwd=root, env=env, stdout=out, stderr=subprocess.STDOUT, check=False)
    os.chmod(log, 0o400)
    results = []
    if junit.exists():
        os.chmod(junit, 0o400)
        for case in ET.parse(junit).getroot().iter("testcase"):
            outcome = "passed"
            for child in case:
                if child.tag in ("failure", "error", "skipped"):
                    outcome = {"failure": "failed", "error": "error", "skipped": "skipped"}[child.tag]
                    break
            results.append([f"{case.get('classname')}::{case.get('name')}", outcome])
    else:
        results.append(["(junit の記録がない)", "error"])
    return results


def summarize(results: list[list[str]]) -> dict[str, int]:
    return {o: sum(1 for _n, r in results if r == o) for o in OUTCOMES}


def main(argv: list[str] | None = None, *, git=None, canonical=None, seed_scan=None) -> int:
    parser = argparse.ArgumentParser(description="実験 0045 の合成の seed の契約テスト（TOOL.md §5.3）")
    parser.add_argument("--approved-commit", required=True, help="GO が対象にした commit（40 字）")
    parser.add_argument("--go", required=True, help="明示の技術の GO の具体的な審査の URL")
    parser.add_argument("--out", type=Path, required=True, help="作業木の外の、空の場所")
    args = parser.parse_args(argv)
    git = git or G.Git(ROOT)
    try:
        (canonical or G.canonical_check)(git)
        head = git.check_clean_and_published()
        if head != args.approved_commit:
            raise G.AttemptRefused("HEAD が GO の commit と違う")
        if not G.GO_URL.match(args.go):
            raise G.AttemptRefused("GO の URL が具体的な審査の形でない")
        root, out = Path(git.repo).resolve(), args.out.resolve()
        if out == root or root in out.parents or (out.exists() and any(out.iterdir())):
            raise G.AttemptRefused("--out は作業木の外の空の場所に置く")
        unknown = [(p, n) for p, n in (seed_scan or G.scan_seed_mentions)(git, *CONTRACT_RANGE) if p not in KNOWN_PATHS]
        if unknown:
            raise G.AttemptRefused(f"契約の seed の範囲が、決めた文書とテストのほかに出る：{sorted({p for p, _n in unknown})}")
    except G.AttemptRefused as exc:
        print(f"走らせない：{exc}", file=sys.stderr)
        return 2
    results = run_isolated_pytest(root, [SEED_MODULE], {"ANIMA_0045_CONTRACT_SEEDS": ENV_VALUE}, out / "sealed")
    public = {"commit": head, "go": args.go, "ran_at": datetime.datetime.now(datetime.UTC).isoformat(),
              "tests": results, "counts": summarize(results)}
    G.write_exclusive(out / "public_summary.json", public)
    print(json.dumps(public, ensure_ascii=False))
    return 0 if public["counts"]["failed"] == 0 and public["counts"]["error"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
