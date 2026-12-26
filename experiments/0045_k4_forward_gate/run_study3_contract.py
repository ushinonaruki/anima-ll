"""実験 0045 ③：契約テストを決めた形で走らせる口（STUDY3_TOOL.md §6）。二つの組を、同じ一回性の形で走らせる。

【--suite】OP1 の組①：既存の契約テスト（AS1・AS2b・0039〜0042）と、関門と ③ の seed を使わないテスト（study3.CONTRACT_SUITE）。
既存の契約テストは、それぞれの事前登録で技術の確認の専用に決めた合成の seed を使い、脳を作って走らせる（AS1 9001〜9006、
AS2b 9101〜9106、0039 32301〜32399、0040 33301〜33399、0041 34301〜34399、0042 35301〜35399 の中の決めた番号）。研究の seed・
旧い raw・封印・39000 番台の予約は使わない。「seed を使わないテスト」（test_k4_study3_0045.py など）とは区別し、別の明示の GO の
後にだけ走らせる。
【既定（--suite なし）】OP1 の組②：③ の合成の seed の契約テスト（tests/integration/test_k4_study3_0045_seeds.py、53 件、
39331〜39336）。道具の静的審査の後の、別の明示の技術の GO の後だけ。

どちらの組も、一つの組の一つの GO につき一度だけ走る（--out を変えても、計算機を変えても走らない）：
- 走らせる前に、同じ決めた環境の子で名前だけを集め（走らせない）、正本に排他の札 refs/heads/claims/0045-k4-study3/contract/
  <SHA-256(組 "\n" GO の URL)> を「ないときだけ」作る（gate._create_shared_claim：created ／ rejected ／ unknown）。札の commit
  の親は GO の commit、木は claim.json（study3.CONTRACT_CLAIM_KEYS：組・GO・commit・対象・集めた名前の SHA-256 と数・走らせる前の
  同一性）。札があれば（rejected）走らない。成否が分からない（unknown：打ち切り・通信の途絶など）ときは、遠隔に札ができた可能性を
  否定できないので「未確定」（終了の値 4）として、組・GO・候補の commit・札の名を手元に書き、走らせない。同じ GO を使い直さない
- 走らせた後に、結果（study3.CONTRACT_RESULT_KEYS：名前ごとの結末・完全性・終了の値・数・前後の同一性）を、札の commit を親に
  した commit で札に進める（木は claim.json と result.json。claim.json は札の commit と同じバイト）。技術の失敗・完全でない・
  予期しない例外でも結果を書き、札と結果を消さない
- 正本に書けなかった・確かめられなかったとき、手元の記録を書けなかったときは「未確定」（終了の値 4）で、成功にしない
- GO の URL は形だけを確かめる。形は GO の真正を示さない。真正と結果は、独立の結果の受理の審査が確かめる（承認の記録の
  contract_tests の acceptance）。段の実行の時は、study3.py が、正本の札に確定した記録とファイルの同一性だけを照らす
  （テストの名前を集め直さない）
環境変数 ANIMA_0045_STUDY3_CONTRACT_SEEDS は、組②を誤って集めないための補助で、GO そのものではない。この口は、それを自分で置く。

関門の口（run_contract_seeds.py。凍結）と同じ守りを当てる。決めた環境の子の pytest・出力の封印・junit の読み・子の環境の
確かめは、関門の口の関数を import して使う（写して直さない）。完全性の判定（evaluate）は、既定の名前を引数にした形でここに置く。

守ること（関門の口と同じ）
- origin が正本で、HEAD が GO の commit とちょうど同じ、作業木に変更も追跡されないファイルもない、六つのファイル（関門の五つと
  ③ の事前登録）が固定の SHA-256、--out が作業木の外で空、GO の URL の形が具体的
- 組②の範囲の照合：正本の全 branch の先端で、39301〜39399 の数が出るのは KNOWN_PATHS と、審査済みの旧い組②の結果
  （REVIEWED_RECORDS）だけ（必要だが十分でない）。旧い結果は、札の名・先端の commit・道・blob・中身の SHA-256 がすべて同じ
  出現だけを区別し、一つでも違えば止める。result.json という名・claims の全体は許さない。旧い結果に必ずある数が検索の結果に
  そろわない・branch の一覧か先端が照合の間に変わったのが見えた・照合の git のどれかが読めないものを示したときも止める
- 組②は、集める名前が既定の EXPECTED_COUNT 件とちょうど同じ。組①は、集めた名前が空でなく重複がない
- 外に出すのは、テストの名前と結末、その数、完全性の区分、札と結果の commit だけ。値・例外の本文・時間を出さない

pytest の一時の場所（容量の試験に限る変更 #233 v0.3 §8）
- 親の TMPDIR は、回ごとの新しい空の専用の場所（絶対の実の道・0700・自分の所有・--out と同じ装置、既定の候補 /tmp・/var/tmp・
  /usr/tmp そのものでも、その中の pytest-of-<利用者> の中でもなく、作業木・--out と等しくなく、どちら向きにも包含しない）に限る。
  道の判断を先にすべて終え、合ったときだけ、TMPDIR だけを置いた子で tempfile.gettempdir() を試す（不正な場所で試さない）
- 実際の子（集める・走らせる）には、凍結の口の env_extra で TMPDIR・PYTEST_DEBUG_TEMPROOT・PYTEST_ADDOPTS の
  --basetemp=<TMPDIR>/basetemp-<collect|run> と、ANIMA_0045_TEMP_GUARD（子の開始時の確かめの指定）を明示する。凍結の口は変えない
- 子の開始時の確かめ（tests/integration/conftest.py の pytest_configure。集める前）：その子の環境の TMPDIR・PYTEST_DEBUG_TEMPROOT、
  tempfile の一時の場所（その process で求め直して固定する）、--basetemp が決めた値で未使用であること。成否だけを
  <TMPDIR>/temp-guard-<区分>.json に書き、合わなければ終了の値 97 で止まる。この口は、使う直前に基底と成否の file がないこと、
  子の後に成否が {"ok": true} であることを確かめる（封印した出力は読まない）。テストの中で子の pytest を起動するテストも、
  同じ指定をその子に渡す（入れ子の収集）
- 既定の候補の pytest-of-<利用者> の名前の一覧と、TMPDIR の同一性（装置・inode・0700・所有）を、集める前・集めた後・
  走らせる前・走らせた後に比べ、集めた後に変われば札を作らずに止め、走らせる前に変われば走らせず、走らせた後に変われば結果を
  完全でないとする。手元の public_summary.json に、git の実効の値と子の一時の場所を書く
- この口の git の命令には、study3.Git と同じく自動の gc・保守・fsmonitor を止める指定を付け、最初の fetch の前に実効の値を
  確かめる（取得できなければ止める）
"""

import argparse
import datetime
import getpass
import hashlib
import importlib.util
import json
import os
import re
import shlex
import stat
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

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
SCAN_GLOBS = ("*.py", "*.json", "*.yaml", "*.yml", "*.md", "*.toml", "*.txt", "*.csv")      # gate.scan_seed_mentions と同じ


class ReviewedRecord(NamedTuple):
    """範囲の照合で、決めた道のほかの出現として区別する、審査済みの確定した契約の結果（一つの札の一つのファイル）。"""

    ref: str
    commit: str
    path: str
    blob: str
    sha256: str


# 受理した旧い組②の結果（#228 の独立受理 #6336090723）だけ。五つの欄がすべて同じ出現だけに当たる。足すには、独立の審査と、
# この口を変えた新しい版（測定の commit の固定のやり直し）が要る
REVIEWED_RECORDS = (
    ReviewedRecord(
        ref="refs/heads/claims/0045-k4-study3/contract/f65ddc5026228c4d7189ab7ef6a91fad70ae8610df5ee5701710bd97964e078b",
        commit="1ee913478aeb794b4f4f8522a9ba119f227e7e71", path="result.json",
        blob="8c45c8d2803e0d46f2d039185eead48af04c7b67",
        sha256="aae2eac2b541192de9ca4c82edfb4e1b655c79b7539957f3ee6be6358d738a48"),)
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


def _read(git, *args: str, codes: tuple[int, ...] = (0,), timeout: float = 120) -> str:
    """範囲の照合の git の読み取り。終了の値が codes にない・標準エラーに何か出たときは拒む。

    凍結の Git.out・remote_refs は、終了の値が 0 なら標準エラーを捨てる。git は、読めないものがあっても終了の値を 0 や 1 のまま
    標準エラーにだけ書くことがあるので、照合に使う命令はすべてここを通す。"""
    res = git.run(*args, timeout=timeout)
    if res.returncode not in codes or res.stderr:
        raise G.AttemptRefused(f"範囲の照合で、git {args[0]} が失敗したか、読めないものを示した")
    return res.stdout.decode("utf-8", "surrogateescape")


def remote_heads(git) -> dict[str, str]:
    """正本の全 branch の名（refs/heads/…）と先端の commit。一つもないときは拒む。"""
    heads = {}
    for line in _read(git, "ls-remote", git.remote, "refs/heads/*").splitlines():
        commit, ref = line.split("\t")
        if ref.startswith("refs/heads/"):
            heads[ref] = commit
    if not heads:
        raise G.AttemptRefused("正本の branch の一覧を読めない")
    return heads


def tracked_heads(git) -> dict[str, str]:
    """手元の追跡の ref を、正本の branch の名と先端の commit で読んだもの。除くのは、別の先端を指すだけの origin/HEAD だけ
    （名が /HEAD で終わる branch は残す）。"""
    space, tips = f"refs/remotes/{git.remote}", {}
    for line in _read(git, "for-each-ref", "--format=%(objectname)%09%(symref)%09%(refname)", space).splitlines():
        commit, points_to, ref = line.split("\t")
        if not (points_to and ref == f"{space}/HEAD"):
            tips["refs/heads/" + ref.removeprefix(f"{space}/")] = commit
    return tips


def refreshed_heads(git, heads: dict[str, str]) -> dict[str, str]:
    """正本の全 branch を取り直し、照合する先端の一覧を返す。

    取り直した後の追跡の ref は、heads（取り直す前に正本から読んだ一覧）と、取り直す前から手元に残る、正本にない ref を合わせた
    ものと、ちょうど同じでなければならない（増えた・欠けた・動いたものがあれば拒む）。前から残る ref は、消さずに照合の対象に残す。"""
    left = {ref: commit for ref, commit in tracked_heads(git).items() if ref not in heads}
    _read(git, "fetch", "--quiet", git.remote, f"+refs/heads/*:refs/remotes/{git.remote}/*", timeout=600)
    tips = tracked_heads(git)
    if tips != left | heads:
        raise G.AttemptRefused("範囲の照合の間に、正本の branch の一覧か先端が変わった")
    return tips


def _range_pattern(first: int, last: int) -> str:
    return r"\b(" + "|".join(str(n) for n in range(first, last + 1)) + r")\b"


def contract_mentions(git, tips: dict[str, str], first: int, last: int) -> list[tuple[str, str, str, int]]:
    """tips の文書・設定・コードの中の、範囲の数の出現を (branch, 先端の commit, 道, 数) で、見つかった数だけ返す（重ねて返す）。

    ファイルの種類と語の形は、凍結の gate.scan_seed_mentions と同じ。branch と commit を落とさない。先端は名でなく commit で
    読む（読む間に動かない）。"""
    branches: dict[str, list[str]] = {}
    for ref, commit in tips.items():
        branches.setdefault(commit, []).append(ref)
    found = []
    for line in _read(git, "grep", "-I", "-o", "-E", _range_pattern(first, last), *branches, "--", *SCAN_GLOBS,
                      codes=(0, 1), timeout=900).splitlines():
        place, number = line.rsplit(":", 1)
        commit, path = place.split(":", 1)
        found += [(ref, commit, path, int(number)) for ref in branches[commit]]
    return sorted(found)


def reviewed_numbers(git, record: ReviewedRecord, first: int, last: int) -> list[int]:
    """審査済みの記録の blob と中身の SHA-256 を確かめ、その中身にある範囲の数を（重ねて）返す。検索（git grep）とは別に読む。"""
    place = f"{record.commit}:{record.path}"
    blob = _read(git, "rev-parse", "--verify", place).strip()
    content = _read(git, "cat-file", "blob", place).encode("utf-8", "surrogateescape")
    if blob != record.blob or hashlib.sha256(content).hexdigest() != record.sha256:
        raise G.AttemptRefused("審査済みの契約の結果の中身が、審査した値と違う")
    numbers = sorted(int(n) for n in re.findall(_range_pattern(first, last).encode("ascii"), content))
    if not numbers:
        raise G.AttemptRefused("審査済みの契約の結果に範囲の数がなく、検索が読めたことを確かめられない")
    return numbers


def unknown_contract_mentions(git, first: int, last: int, known: frozenset[str] = KNOWN_PATHS,
                              reviewed: tuple[ReviewedRecord, ...] = REVIEWED_RECORDS) -> list[tuple[str, str]]:
    """決めた道でも、審査済みの記録そのものでもない出現の (道, branch)。空なら照合が通る（必要だが十分でない）。

    - 審査済みの記録は、五つの欄（札の名・先端の commit・道・blob・中身の SHA-256）のどれか一つでも違えば拒む
    - その記録に必ずある数が、検索の結果にも、同じ札・commit・道で同じ数だけ出ていることを求める。検索が空・一部だけのときは
      拒む。これは検索がその一つを読めたことの確かめで、ほかの全部の先端を読めたことの証明ではない
    - 区別するのは、その札のその道の出現だけ。同じ中身・同じ commit でも、別の branch にあれば未知とする（道と数にまとめた後に
      差し引かない）
    - 正本の branch の一覧は、取り直す前・取り直した時・検索の後の三回読み、違いが見えれば拒む。読む時点の間に起きて消えた変化は
      分からない
    known と reviewed は契約テストのためだけに差し替える。"""
    heads = remote_heads(git)
    if any(heads.get(r.ref) != r.commit for r in reviewed):
        raise G.AttemptRefused("審査済みの契約の結果の札が、正本にないか、先端が違う")
    tips = refreshed_heads(git, heads)
    found = contract_mentions(git, tips, first, last)
    same = set()
    for r in reviewed:
        want = reviewed_numbers(git, r, first, last)
        if sorted(n for ref, commit, path, n in found if (ref, commit, path) == (r.ref, r.commit, r.path)) != want:
            raise G.AttemptRefused("審査済みの契約の結果にある範囲の数が、検索の結果にそろっていない")
        same.add((r.ref, r.commit, r.path))
    if remote_heads(git) != heads or tracked_heads(git) != tips:
        raise G.AttemptRefused("範囲の照合の間に、正本の branch の一覧か先端が変わった")
    return sorted({(path, ref) for ref, commit, path, _n in found if path not in known and (ref, commit, path) not in same})


EXIT_ALL_PASSED, EXIT_NOT_ALL_PASSED, EXIT_REFUSED, EXIT_INCOMPLETE, EXIT_UNCONFIRMED = 0, 1, 2, 3, 4
DEFAULT_TEMP_ROOTS = ("/tmp", "/var/tmp", "/usr/tmp")       # CPython の tempfile が TMPDIR の後に試す既定の候補


def default_pytest_areas(roots: tuple[str, ...] = DEFAULT_TEMP_ROOTS) -> dict[str, list[str] | None]:
    """既定の候補の pytest-of-<利用者> の名前の一覧（中身は読まない）。ないものは None。読めなければ例外（呼ぶ側が止める）。"""
    user = getpass.getuser()
    areas = {}
    for base in roots:
        path = Path(base) / f"pytest-of-{user}"
        areas[str(path)] = sorted(os.listdir(path)) if os.path.lexists(path) else None
    return areas


def temp_isolation_problems(out: Path, root: Path, roots: tuple[str, ...] = DEFAULT_TEMP_ROOTS,
                            ) -> tuple[list[str], Path | None]:
    """子の pytest の一時の場所が、親の TMPDIR に置いた回ごとの専用の場所に限られるか（§8）。(合わない点の名前, 場所)。

    先に道の判断をすべて終え、一つでも合わなければ、その場所で一時のファイルを試さない（存在しない・不正な場所で probe を
    しない）。道が合ったときだけ、決めた環境の子（TMPDIR を明示した env）で tempfile.gettempdir() がその場所と同じことを
    確かめる。roots は既定の候補（契約テストのためだけに差し替える）。"""
    raw = os.environ.get("TMPDIR")
    if not raw or not os.path.isabs(raw):
        return ["TMPDIR が絶対の道で置かれていない"], None
    tmp = Path(raw)
    try:
        st = os.lstat(tmp)
        parent_dev = os.lstat(out.parent).st_dev
    except OSError:
        return ["TMPDIR か --out の親を確かめられない"], None
    problems = []
    if os.path.realpath(tmp) != str(tmp) or not stat.S_ISDIR(st.st_mode):
        problems.append("TMPDIR が実のディレクトリでない（symlink を含む）")
    elif os.listdir(tmp):
        problems.append("TMPDIR が空でない（回ごとの新しい場所にする）")
    if stat.S_IMODE(st.st_mode) != 0o700 or st.st_uid != os.getuid():
        problems.append("TMPDIR が 0700 で自分の所有でない")
    if st.st_dev != parent_dev:
        problems.append("TMPDIR が --out と同じ装置にない")
    bases = [Path(b) for b in roots]
    if tmp in bases or any(p.parent in bases and p.name.startswith("pytest-of-") for p in (tmp, *tmp.parents)):
        problems.append("TMPDIR が既定の候補そのものか、その中の pytest-of- の中")
    for name, other in (("作業木", root), ("--out", out)):        # 等しい・どちら向きの包含も拒む（基底の初期化で記録を消さない）
        if tmp == other or other in tmp.parents or tmp in other.parents:
            problems.append(f"TMPDIR と{name}が同じか、一方が他方の中にある")
    if problems:
        return problems, None                              # 不正な場所では probe をしない
    probe = [sys.executable, "-I", "-c", "import sys, tempfile; sys.stdout.write(tempfile.gettempdir())"]
    try:
        got = subprocess.run(probe, env=R.child_env({"TMPDIR": str(tmp)}), capture_output=True, timeout=60,
                             check=False).stdout.decode()
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
        got = None
    if got != str(tmp) or os.listdir(tmp):
        return ["決めた環境の子の実効の一時の場所が TMPDIR と同じでない（既定の候補に戻る）か、試しの後に残りがある"], None
    return [], tmp


GUARD_ENV = "ANIMA_0045_TEMP_GUARD"         # tests/integration/conftest.py が、実際の子の開始時に確かめる（§8）


def guard_paths(tmp: Path, phase: str) -> tuple[Path, Path]:
    """子の pytest の基底と、子の開始時の確かめの成否を書く file（どちらも専用の一時の場所の中）。"""
    return tmp / f"basetemp-{phase}", tmp / f"temp-guard-{phase}.json"


def child_temp_env(tmp: Path, phase: str) -> dict[str, str]:
    """実際の子（集める・走らせる）に明示する一時の場所。TMPDIR（stdlib の tempfile）、PYTEST_DEBUG_TEMPROOT（pytest の既定の
    根）、PYTEST_ADDOPTS の --basetemp（pytest の基底。与えると既定の候補の pytest-of-<利用者> を計算も片づけもしない）と、
    子の開始時の確かめ（tests/integration/conftest.py）の指定。凍結の口（run_contract_seeds.py）の child_env の env_extra として
    渡す（口は変えない）。"""
    base, status = guard_paths(tmp, phase)
    guard = json.dumps({"tmpdir": str(tmp), "basetemp": str(base), "status": str(status), "phase": phase},
                       sort_keys=True)
    return {"TMPDIR": str(tmp), "PYTEST_DEBUG_TEMPROOT": str(tmp), "PYTEST_ADDOPTS": "--basetemp=" + shlex.quote(str(base)),
            GUARD_ENV: guard}


def unused_before(tmp: Path, phase: str) -> bool:
    """使う直前に、その子の基底と成否の file がまだないこと（pytest は既にある基底を消して作り直すため）。"""
    return not any(os.path.lexists(p) for p in guard_paths(tmp, phase))


def guard_passed(tmp: Path, phase: str) -> bool:
    """実際の子が開始時の確かめを通したこと：成否の file が通常のファイルで、ちょうど {"ok": true, "phase": 区分}。
    不在・読めない・別の形は、通していないとする（封印した出力は読まない）。"""
    status = guard_paths(tmp, phase)[1]
    try:
        st = os.lstat(status)
        if not stat.S_ISREG(st.st_mode) or st.st_size > 1024:
            return False
        return json.loads(status.read_text(encoding="utf-8")) == {"ok": True, "phase": phase}
    except (OSError, ValueError):
        return False


def same_temp_dir(tmp: Path, before: os.stat_result) -> bool:
    """子の後でも、TMPDIR が同じ実のディレクトリ（装置・inode・0700・所有）のままか。"""
    try:
        st = os.lstat(tmp)
    except OSError:
        return False
    return os.path.realpath(tmp) == str(tmp) and stat.S_ISDIR(st.st_mode) and (st.st_dev, st.st_ino) == \
        (before.st_dev, before.st_ino) and stat.S_IMODE(st.st_mode) == 0o700 and st.st_uid == os.getuid()


SUITE_FILES = S3.CONTRACT_SUITE


def command_form(paths: list[str], *, seeds: bool) -> list[str]:
    """走らせる命令の形（機械や場所に依らない部分）。関門の口の pytest_command と同じ引数に、junit の XML を封印へ向ける。
    seeds が真なら、誤って集めないための環境変数を置く（GO ではない）。"""
    env = [f"{ENV_NAME}={ENV_VALUE}"] if seeds else []
    temp = ["TMPDIR=<tmp>", "PYTEST_DEBUG_TEMPROOT=<tmp>", "PYTEST_ADDOPTS=--basetemp=<tmp>/basetemp-run",
            f"{GUARD_ENV}=<tmp, <tmp>/basetemp-run, <tmp>/temp-guard-run.json, run>"]
    return [*env, *temp, "python", "-I", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", "<root>", "-c",
            "<root>/pyproject.toml", "--junitxml=<sealed>/junit.xml", *paths]


KIND_FILES = {"suite": list(SUITE_FILES), "study3_seeds": [SEED_MODULE]}


def identity(root: Path) -> dict:
    """走らせる前後で比べる同一性：src の digest、③ の道具のファイル、両方の組の対象のテスト。"""
    files = (*S3.TOOL_FILES, SEED_MODULE, *SUITE_FILES)
    return {"src": G.src_digest(root), "files": {rel: G.sha256_file(root / rel) for rel in files}}


def contract_ref(kind: str, go: str) -> str:
    return S3.contract_ref(kind, go)


def result_record(kind: str, head: str, go: str, files_sha256: dict, verdict: dict, unchanged: bool) -> dict:
    """正本の契約の札に置く結果（study3.CONTRACT_RESULT_KEYS）。値・例外の本文・時間の長さを入れない。"""
    names = [x for x, _o in verdict["tests"]]
    files = KIND_FILES[kind]
    rec = {"kind": kind, "commit": head, "go": go, "command": command_form(files, seeds=kind == "study3_seeds"),
           "test_files": files, "files_sha256": files_sha256,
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
    """走らせる前の確かめ（両方の組に共通）。HEAD・正本・作業木・出力先・照合のファイル・子の環境。"""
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


def _push_result(git, kind: str, go: str, ref: str, claim_commit: str, claim_bytes: bytes, result: dict) -> str | None:
    """結果を札の commit の子として正本の札に進める。進めたら結果の commit、確かめられなければ None。"""
    try:
        result_bytes = (json.dumps(result, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
        commit = git.commit_files({"claim.json": claim_bytes, "result.json": result_bytes}, claim_commit,
                                  f"0045 study3 contract result {kind} {S3.contract_claim_digest(kind, go)}")
        if not git.push_update(commit, ref, claim_commit):
            return None
        return commit if git.remote_refs(f"{S3.CLAIM_REF_PREFIX}/contract").get(ref) == commit else None
    except BaseException:                 # noqa: BLE001 — 確かめられない
        return None


def _write_local(out: Path, items: dict) -> bool:
    try:
        for name, data in items.items():
            G.write_exclusive(out / name, data)
        return True
    except BaseException:                 # noqa: BLE001 — 手元に書けない：未確定
        return False


def main(argv: list[str] | None = None, *, git=None, canonical=None, seed_scan=None, runner=None,
         collector=None, temp_check=None, default_areas=None) -> int:
    """終了の値：0 ＝ 完全で全件 passed、1 ＝ 完全だが passed でない結末がある、2 ＝ 走らせない（札の前・札が既にある）、
    3 ＝ 完全でない・予期しない例外（結果は札に書いた）、4 ＝ 未確定（札・結果・手元の記録を確かめられない。成功にしない）。

    キーワードの引数は契約テストのためだけ（コマンドの口からは差し替えられない）。
    """
    parser = argparse.ArgumentParser(description="実験 0045 ③ の契約テスト（STUDY3_TOOL.md §6）")
    parser.add_argument("--suite", action="store_true", help="OP1 の組①（既存の契約テスト。旧い技術用の合成の seed を使う）")
    parser.add_argument("--approved-commit", required=True, help="GO が対象にした commit（40 字）")
    parser.add_argument("--go", required=True, help="明示の技術の GO の具体的な審査の URL（形だけを確かめる）")
    parser.add_argument("--out", type=Path, required=True, help="作業木の外の、空の場所")
    args = parser.parse_args(argv)
    kind = "suite" if args.suite else "study3_seeds"
    files = KIND_FILES[kind]
    env_extra = {ENV_NAME: ENV_VALUE} if kind == "study3_seeds" else {}
    try:
        git = git or S3.Git(ROOT)
        git_config = S3.git_config_of(git)                    # 最初の fetch（_preflight）の前に、自動の保守の停止（§8）
        if git_config is None:
            raise G.AttemptRefused("この口の git で自動の gc・保守・fsmonitor が止まっていると確かめられない")
        head, root, out = _preflight(args, git, canonical)
        found, tmp = (temp_check or temp_isolation_problems)(out, root)
        if found or tmp is None:
            raise G.AttemptRefused(f"子の pytest の一時の場所：{(found or ['確かめられない'])[0]}")
        tmp_stat = os.lstat(tmp)
        areas = default_areas or default_pytest_areas
        areas_before = areas()
        if kind == "study3_seeds":
            unknown = (seed_scan or unknown_contract_mentions)(git, *CONTRACT_RANGE)
            if unknown:                                    # 道ごとに、名の順で最初の branch だけを示す
                places = {path: ref for path, ref in reversed(unknown)}
                raise G.AttemptRefused(f"契約の seed の範囲が、決めた文書とテスト・審査済みの記録のほかに出る：{places}")
        ref = contract_ref(kind, args.go)
        if git.remote_refs(f"{S3.CLAIM_REF_PREFIX}/contract").get(ref) is not None:
            raise G.AttemptRefused("この組と GO の契約の札が正本に既にある（一つの GO につき一度だけ。走らせ直さない）")
        before = identity(root)
        files_sha256 = {f: G.sha256_file(root / f) for f in files}
        sealed = out / "sealed"
        sealed.mkdir(parents=True, exist_ok=False)
        os.chmod(sealed, 0o700)
        if not unused_before(tmp, "collect"):
            raise G.AttemptRefused("集める子の基底か成否の file が、使う前からある")
        collected = (collector or R.collect_names)(root, files, env_extra | child_temp_env(tmp, "collect"), sealed)
        if areas() != areas_before or not same_temp_dir(tmp, tmp_stat):
            raise G.AttemptRefused("集める子の後に、既定の pytest の一時の場所か TMPDIR が変わった")
        if not guard_passed(tmp, "collect"):
            raise G.AttemptRefused("集める子の開始時に、一時の場所の確かめが通っていない")
        if not collected or len(collected) != len(set(collected)):
            raise G.AttemptRefused("走らせる前に、集めるテストの名前を得られなかった")
        if kind == "study3_seeds" and (len(collected) != EXPECTED_COUNT or set(collected) != EXPECTED_NAMES):
            raise G.AttemptRefused(f"集めるテストの名前が、既定の {EXPECTED_COUNT} 件とちょうど同じでない")
        expected = EXPECTED_NAMES if kind == "study3_seeds" else frozenset(collected)
        claim = {"kind": kind, "go": args.go, "commit": head, "test_files": files,
                 "collected_sha256": S3.names_digest(collected), "collected_count": len(collected),
                 "identity_before_sha256": hashlib.sha256(json.dumps(before, sort_keys=True).encode("utf-8")).hexdigest(),
                 "claimed_at": datetime.datetime.now(datetime.UTC).isoformat()}
        assert set(claim) == S3.CONTRACT_CLAIM_KEYS
        claim_bytes = (json.dumps(claim, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
        claim_commit = git.commit_files({"claim.json": claim_bytes}, head,
                                        f"0045 study3 contract claim {kind} {S3.contract_claim_digest(kind, args.go)}")
    except (G.AttemptRefused, G.DeclarationMismatch) as exc:
        print(f"走らせない：{exc}", file=sys.stderr)
        return EXIT_REFUSED
    except BaseException as exc:          # noqa: BLE001 — 走らせる前の予期しない例外・中断。中身を出さない
        print(f"走らせない（予期しない例外 {type(exc).__name__}）", file=sys.stderr)
        return EXIT_REFUSED
    status = G._create_shared_claim(SimpleNamespace(git=git), claim_commit, ref)   # 凍結の関門の区分（例外は unknown）
    if status == "rejected":
        print("走らせない：この組と GO の契約の札を作れなかった（既にある）", file=sys.stderr)
        return EXIT_REFUSED
    if status != "created":
        note = {"status": "unconfirmed", "stage": "claim", "kind": kind, "go": args.go, "claim_ref": ref,
                "candidate_commit": claim_commit, "commit": head}
        _write_local(out, {"claim_unconfirmed.json": note, "claim.json": claim_bytes})
        print(json.dumps(note, ensure_ascii=False))
        return EXIT_UNCONFIRMED
    # ---- 札の後：何が起きても結果を札に書く（技術の失敗を含む）。走らせ直さない ----
    try:
        if areas() != areas_before or not same_temp_dir(tmp, tmp_stat) or not unused_before(tmp, "run"):
            run = {"returncode": None, "results": [], "junit_problem": "走らせる前に一時の場所が変わった・基底が使用済み"}
        else:
            run = (runner or R.run_isolated_pytest)(root, files, env_extra | child_temp_env(tmp, "run"), sealed)
        verdict = evaluate_run(collected, run, expected)
        if areas() != areas_before or not same_temp_dir(tmp, tmp_stat) or not guard_passed(tmp, "run"):
            verdict = {**verdict, "complete": False, "all_passed": False,
                       "problems": [*verdict["problems"],
                                    "走らせた子の後に、一時の場所が変わったか、子の開始時の確かめが通っていない"]}
        unchanged = identity(root) == before
    except BaseException as exc:          # noqa: BLE001 — 走らせた後の予期しない例外。区分だけを書く
        verdict = failure_verdict(f"予期しない例外 {type(exc).__name__}")
        try:
            unchanged = identity(root) == before
        except BaseException:             # noqa: BLE001 — 同一性を確かめられない：変わったとみなす
            unchanged = False
    result = result_record(kind, head, args.go, files_sha256, verdict, unchanged)
    result_commit = _push_result(git, kind, args.go, ref, claim_commit, claim_bytes, result)
    public = {"claim_ref": ref, "claim_commit": claim_commit, "result_commit": result_commit, **result,
              "git_config": git_config, "child_temp": {"tmpdir": str(tmp), "basetemp_run": str(tmp / "basetemp-run")}}
    local_ok = _write_local(out, {"claim.json": claim_bytes, "result.json": result, "public_summary.json": public})
    if result_commit is None or not local_ok:
        print(json.dumps({"status": "unconfirmed", "stage": "result" if result_commit is None else "local",
                          "kind": kind, "claim_commit": claim_commit}, ensure_ascii=False))
        return EXIT_UNCONFIRMED
    print(json.dumps(public, ensure_ascii=False))
    if not result["complete"]:
        return EXIT_INCOMPLETE
    return EXIT_ALL_PASSED if result["all_passed"] else EXIT_NOT_ALL_PASSED


if __name__ == "__main__":
    raise SystemExit(main())
