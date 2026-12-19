"""実験 0045 ③ の独立の検算を走らせる口（RECHECK_TOOL.md。固定の設計 v0.2 の go_stages の 9、resource_limits の
independent_recheck）。

【この PR では走らせない】検算は、解析が正本で完了し、外部の監督を含めて受理された後の、別の独立の GO と承認の記録
（approvals/study3_recheck.json）が正本の main にあるときだけ、一度だけ走る。

核（recheck_0045.py。標準のライブラリだけ）が、本番の封印の個体の記録から、解析の結果の全ての欄を組み立て直し、解析の封印の
結果と照らす。この口は、③ の道具（study3.py。凍結）の監督の部品をそのまま import して使い、段の名前 recheck に結び付いた部分
（承認の記録の照合・入力・worker・公開の報告・受理の命令と範囲）だけをここに置く。③ の道具・monitor・関門の道具は変えない。

- 照合（札の前。どれかに当たれば走らない・札を作らない。入力のファイルのバイトは読まない＝SHA-256 も取らない）：六つの
  ファイルが固定の SHA-256、正本と main（canonical・check_checkout）、関門の valid_pass、承認の記録（段・事前登録・GO・測定の
  commit・照合のファイル・③ の道具・monitor・検算のファイル・環境・seed・OP1 の組・前の段の受理の審査と外部の受理の記録の
  SHA-256）、測定の commit から HEAD までは記録のほかに変更がなく、③ の道具と検算のファイルが測定の commit と同じ。本番と解析が
  正本で完了し、外部の監督を含めて受理されたこと（study3.verify_prior。#226 の形）。検算の札・結末・形の分からない札がない。
  追跡されないファイルがない。--out が作業木の外で空。二つの入力が既存の封印の形（sealed_input_problems：絶対の道、根から
  自分まで symlink なし、中は別名のない通常のファイルだけ。名前と stat だけで確かめる）で、--out と重ならない
- 一度だけ：入力を読む前に、正本に共有の札 refs/heads/claims/0045-k4-study3/recheck/<事前登録の SHA-256> を「ないときだけ」
  作る（gate._create_shared_claim）。札には、正本の本番と解析の結末から取った入力の期待の SHA-256 を結ぶ。札・結末が手元・
  main・正本のどこかにあれば、出力先・計算機に依らずに走らない。札の push の成否が分からなければ未確定（走らせ直さない）
- worker（③ の run_worker_monitored の見張りの中。上限は固定の設計の independent_recheck：60 分・各 2 GiB・和 4 GiB・記録 1 GB）：
  二つの封印の形と SHA-256・結果の本体の SHA-256 を札の期待の値と照らし、同一性を確かめてから核を呼び、読み終えた後にもう一度
  確かめる。合わないか変わっていれば、検算の記録を書かずに無効（札の後なので一度だけのまま）。核の出力（照らした数・不一致の
  道と理由・判定の組み立て直しの要約）は封印に書き、公開しない
- 結末：③ の _finish（正本の札への比較と交換・期限・未確定の扱い）をそのまま使う。完了 ＝ 入力の問題がなく、不一致が 0。
  無効 ＝ 入力の問題か、不一致がある（解析の結果を独立に確かめられなかった。どちらが正しいかはこの道具では決めない）
- 公開：状態、照らした解析の結果の SHA-256、封印した検算の記録の SHA-256、不一致の数、入力の問題の区分だけ。失敗は区分だけ。
  未確定は状態だけ。照らした数・不一致の欄の道・判定の組み立て直しは封印の中だけ
- 外部の監督（monitor）と受理（accept）：monitor_0045.py の計測と監督（_supervise。測定の段でないので、解析と同じく個体の記録の
  標本は取らない）と受理の部品をそのまま使い、命令・範囲（--out・--record・手元の attempts・二つの入力）・上限・承認の記録の
  道だけを検算のものにする。分類・C1〜C8・上限・監督・main に置く記録の規則は monitor_0045.py と同じ
- --publish：外部の受理が main に入った後に、封印した検算の記録の本体を書き出す（study3.py の --publish と同じ守り）
"""

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


S3 = _load("study3_for_0045_recheck", HERE / "study3.py")              # ③ の道具（凍結。部品だけを使う）
G = S3.G                                                                # 関門の道具（凍結）
MON = _load("monitor_0045_for_recheck", HERE / "monitor_0045.py")      # 共通の monitor（凍結）

EXP_REL = S3.EXP_REL
STEP = "recheck"
PRIOR = ("main", "analysis")
CORE_REL = f"{EXP_REL}/recheck_0045.py"
RUNNER_REL = f"{EXP_REL}/run_recheck_0045.py"
RECHECK_TEST_REL = "tests/integration/test_k4_recheck_0045.py"
RECHECK_FILES = (CORE_REL, RUNNER_REL, RECHECK_TEST_REL)
APPROVAL_REL = f"{S3.APPROVALS_REL}/study3_{STEP}.json"
WALL_KEY = "independent_recheck"
RESULT_NAME = "analysis_result.json"
RECHECK_NAME = "recheck_result.json"
CLAIM_REF_FORM = re.compile(rf"^{re.escape(S3.CLAIM_REF_PREFIX)}/{STEP}/[0-9a-f]{{64}}$")
APPROVAL_KEYS = {"step", "prereg_id", "prereg_sha256", "go", "measurement_commit", "checked_files", "tool_files",
                 "monitor_sha256", "recheck_files", "environment", "seeds", "contract_tests", "prior_acceptance"}
INPUT_KEYS = ("main_sealed_sha256", "analysis_sealed_sha256", "result_sha256")
CLAIM_KEYS = {"prereg_id", "prereg_sha256", "step", "status", "started_at", "measurement_commit", "head",
              "approval_sha256", "go", "checked_files", "tool_files", "recheck_files", "environment", "inputs",
              "git_config"}
INPUT_PROBLEMS = ("main_sealed", "analysis_sealed", "result_sha256", "identity")
PUBLIC_KEYS = {"prereg_sha256", "step", "status", "result_sha256", "recheck_sha256", "mismatches", "input_problems"}
SUPERVISE_AS = "analysis"      # monitor の _supervise の段の引数は、個体の記録の標本を取るか（測定の段か）だけに使われる
HEX64 = re.compile(r"[0-9a-f]{64}")

EXIT_DONE, EXIT_REFUSED, EXIT_INVALID, EXIT_FAILED, EXIT_UNCONFIRMED = S3.EXIT_DONE, S3.EXIT_REFUSED, S3.EXIT_INVALID, \
    S3.EXIT_FAILED, S3.EXIT_UNCONFIRMED
AttemptRefused, DeclarationMismatch = G.AttemptRefused, G.DeclarationMismatch


# ---- 段の値・同一性 ------------------------------------------------------------------------------------------------

def limits_for(fixed: dict) -> "G.Limits":
    """固定の設計の resource_limits（全プロセスの和 4 GiB・各 2 GiB・記録 1 GB・検算の時間 60 分）。"""
    r = fixed["resource_limits"]
    return G.Limits(rss_per_process=int(r["memory_per_process_gib"] * 1024 ** 3),
                    rss_total=int(r["memory_total_all_processes_gib"] * 1024 ** 3),
                    disk_bytes=int(r["disk_raw_and_outputs_gb"] * 1000 ** 3),
                    wall_seconds=float(r["wall_time_minutes"][WALL_KEY] * 60))


def monitor_limits(fixed: dict) -> dict:
    """monitor の上限の形（monitor_0045.limits_of と同じ欄。時間だけが検算のもの）。"""
    lim = limits_for(fixed)
    return {"deadline_seconds": lim.wall_seconds, "per_process_bytes": lim.rss_per_process,
            "total_bytes": lim.rss_total, "disk_bytes": lim.disk_bytes}


def recheck_hashes(root: Path = ROOT) -> dict[str, str]:
    return {rel: G.sha256_file(root / rel) for rel in RECHECK_FILES}


def current_identity(root: Path, checked_files: dict) -> dict:
    """③ の同一性（照合のファイル・道具・環境・src）に、検算のファイルを足したもの。"""
    return S3.current_identity(root, checked_files) | {"recheck_files": recheck_hashes(root)}


def load_core(root: Path):
    """検算の核（標準のライブラリだけ）。その作業木のファイルから読む（同一性は current_identity で照らす）。"""
    spec = importlib.util.spec_from_file_location("recheck_0045_core", root / CORE_REL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def public_report(digest: str, status: str, *, result_sha256: str | None = None, recheck_sha256: str | None = None,
                  mismatches: int | None = None, input_problems=(), category: str | None = None) -> dict:
    """公開する出力だけを組み立てる。ほかの欄を入れる口はない。照らした数・不一致の道・判定の組み立て直しは入れない。"""
    out = {"prereg_sha256": digest, "step": STEP, "status": status}
    if status == "failed":
        if category not in S3.FAILURE_CATEGORIES:
            raise ValueError("失敗の区分")
        return out | {"category": category}
    if status not in ("completed", "invalid"):
        raise ValueError("状態")
    problems = list(input_problems or [])
    if any(p not in INPUT_PROBLEMS for p in problems) or len(set(problems)) != len(problems):
        raise ValueError("入力の問題の区分")
    if not (isinstance(result_sha256, str) and HEX64.fullmatch(result_sha256)):
        raise ValueError("照らした結果の SHA-256")
    if problems:
        if status != "invalid" or recheck_sha256 is not None or mismatches is not None:
            raise ValueError("入力の問題があるときは、検算の記録も不一致の数もない無効")
    elif not (isinstance(recheck_sha256, str) and HEX64.fullmatch(recheck_sha256) and type(mismatches) is int
              and mismatches >= 0 and (status == "completed") == (mismatches == 0)):
        raise ValueError("検算の記録の SHA-256・不一致の数と状態")
    return out | {"result_sha256": result_sha256, "recheck_sha256": recheck_sha256, "mismatches": mismatches,
                  "input_problems": problems}


def public_ok(public, digest: str) -> bool:
    """完了の公開の報告の形（monitor の C4・--publish の照合）。"""
    return (isinstance(public, dict) and set(public) == PUBLIC_KEYS and public["prereg_sha256"] == digest
            and public["step"] == STEP and public["status"] == "completed"
            and isinstance(public["result_sha256"], str) and bool(HEX64.fullmatch(public["result_sha256"]))
            and isinstance(public["recheck_sha256"], str) and bool(HEX64.fullmatch(public["recheck_sha256"]))
            and type(public["mismatches"]) is int and public["mismatches"] == 0 and public["input_problems"] == [])


# ---- 承認の記録と札の前の照合 ----------------------------------------------------------------------------------------

def check_approval(approval: dict, *, digest: str, files: dict, tools: dict, recheck: dict, environment: dict,
                   seeds: range, git, head: str) -> list[str]:
    """承認の記録を照合し、合わない欄の名前を返す（study3.check_approval の形に、検算のファイルと二つの前の段を足した）。"""
    problems = []
    if not isinstance(approval, dict) or set(approval) != APPROVAL_KEYS:
        return ["承認の記録の欄の組"]
    if approval["step"] != STEP:
        problems.append("step")
    if approval["prereg_id"] != S3.PREREG_ID or approval["prereg_sha256"] != digest:
        problems.append("prereg")
    if not G.GO_URL.match(str(approval["go"])):
        problems.append("go")
    if approval["checked_files"] != files:
        problems.append("checked_files")
    if approval["tool_files"] != tools:
        problems.append("tool_files")
    if approval["monitor_sha256"] != tools.get(S3.MONITOR_REL):
        problems.append("monitor_sha256")
    if approval["recheck_files"] != recheck:
        problems.append("recheck_files")
    commit = str(approval["measurement_commit"])
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or not git.is_ancestor(commit, head):
        problems.append("measurement_commit")
    else:
        if any(not G.RECORD_PATH.match(p) for p in git.changed_paths(commit, head)):
            problems.append("measurement_commit から HEAD までに、記録のほかの変更がある")
        if {rel: S3._sha_at(git, commit, rel) for rel in S3.TOOL_FILES} != tools:
            problems.append("measurement_commit の ③ の道具のファイル")
        if {rel: S3._sha_at(git, commit, rel) for rel in RECHECK_FILES} != recheck:
            problems.append("measurement_commit の検算のファイル")
    if approval["environment"] != environment or environment.get("system") != "Linux":
        problems.append("environment")
    if approval["seeds"] != [seeds[0], seeds[-1]]:
        problems.append("seeds")
    acc = approval["prior_acceptance"]
    if not isinstance(acc, dict) or set(acc) != set(PRIOR) or any(
            not isinstance(v, dict) or set(v) != {"review", "external_sha256"} or not G.GO_URL.match(str(v["review"]))
            for v in acc.values()):
        problems.append("prior_acceptance（本番と解析の独立の受理の審査と外部の受理の記録）")
    problems += S3.contract_problems(approval, git, head)
    return problems


def sealed_input_problems(path, name: str) -> list[str]:
    """既存の封印（入力）の形を、ファイルのバイトを読まずに、resolve の前に確かめる（monitor・口・worker・受理で同じもの）：
    . と .. を含まない絶対の道で、根から自分までのどの段も symlink でない実のディレクトリ。中は通常のファイルだけで、
    ディレクトリ・symlink・ハードリンクの別名（リンクの数が 1 でないもの）がない。SHA-256 を取るのは、この形のものだけ。"""
    if path is None:
        return [f"{name} がない"]
    p = Path(path)
    if not p.is_absolute() or ".." in p.parts or os.path.normpath(str(path)) != str(path):
        return [f"{name} は . と .. を含まない絶対の道にする"]
    if any(q.is_symlink() for q in (p, *p.parents)):
        return [f"{name} の道（根から自分まで）に symlink がある"]
    if not p.is_dir() or p.resolve() != p:
        return [f"{name}（封印の場所）が実のディレクトリではない"]
    with os.scandir(p) as entries:
        for entry in entries:
            st = entry.stat(follow_symlinks=False)
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                return [f"{name} に通常のファイルでないもの（ディレクトリ・symlink・別名のあるファイル）がある"]
    return []


def _overlap(a: Path, b: Path) -> bool:
    return a == b or a in b.parents or b in a.parents


def write_target_problems(target, protected, name: str, *, must_not_exist: bool = True) -> list[str]:
    """書き込む場所を、作る・書く前に、保全する場所（封印・入力・出力）と分ける（monitor の --record・--out、accept の
    --dest、--publish の --out で同じもの）。must_not_exist なら、target そのものがない（symlink も含めて）。既存の祖先の
    symlink を辿った target（strict でない realpath）が、保全する場所（書いた道と、辿った道の両方）と同じでも、その中でも、
    それを中に含むのでもない。狭い道の比較だけで、bind mount の別名・競合の対策は置かない。"""
    if target is None:
        return [f"{name} がない"]
    if must_not_exist and os.path.lexists(target):
        return [f"{name} がもうある（symlink を含む）"]
    real = Path(os.path.realpath(target))
    for prot in protected:
        if prot is None:
            continue
        for q in {Path(os.path.abspath(prot)), Path(os.path.realpath(prot))}:
            if _overlap(real, q):
                return [f"{name} が、保全する場所（封印・入力・出力）と重なる"]
    return []


@dataclass
class Prepared:
    seeds: range
    files: dict
    tools: dict
    recheck: dict
    environment: dict
    head: str
    approval: dict
    approval_sha256: str
    limits: "G.Limits"
    inputs: dict
    meta: dict
    git_config: dict | None = None


def prepare(fixed: dict, digest: str, out_dir: Path, ctx: "Context") -> Prepared:
    """札の前のすべての照合。どれかに当たれば AttemptRefused（札を作らない）。札の前には、入力のファイルのバイトを読まない
    （SHA-256 も取らない）：正本・承認・前の段の受理 → 検算の札・結末・形の分からない札 → 追跡されないファイル → 出力と入力の
    場所の形（名前と stat だけ）→ 正本の再照合。入力の期待の SHA-256 は、正本の本番と解析の結末から取り、札に結ぶ。"""
    git_config = S3.git_config_of(ctx.git)                  # 最初の fetch の前に、自動の保守の停止の実効の値（§8）
    if git_config is None:
        raise AttemptRefused("道具の git で自動の gc・保守・fsmonitor が止まっていると確かめられない（最初の fetch の前）")
    seeds = S3.step_seeds("analysis", fixed)                # 解析と同じ本番の seed の記録を読む
    files = G.check_files(ctx.root, ctx.checked_files)
    if files["preregistration"] != digest:
        raise DeclarationMismatch("渡された事前登録のハッシュが、照合したファイルと違う")
    ctx.canonical(ctx.git)
    head = ctx.git.check_checkout()
    ctx.fetch(ctx.git)
    tools, recheck = S3.tool_file_hashes(ctx.root), recheck_hashes(ctx.root)
    environment = G.current_environment()
    approval, approval_sha = S3.load_approval(ctx.git, STEP)
    prereg = json.loads((ctx.root / S3.PREREG_REL).read_text(encoding="utf-8"))
    problems = ctx.gate_pass(ctx.git, prereg)
    problems += check_approval(approval, digest=digest, files=files, tools=tools, recheck=recheck,
                               environment=environment, seeds=seeds, git=ctx.git, head=head)
    records = {}
    if not problems:
        for prior in PRIOR:
            found, records[prior] = S3.verify_prior(ctx.git, digest, prior, approval, fixed)
            problems += found
    if problems:
        raise AttemptRefused(f"承認の記録・正本の記録が合わない：{problems}")
    in_head = ctx.git.out("ls-tree", "--name-only", "HEAD", f"{S3.ATTEMPTS_REL}/").splitlines()
    local = [p.name for p in ctx.attempts_dir.iterdir()] if ctx.attempts_dir.is_dir() else []
    if any(S3.step_record_pattern(STEP).match(Path(n).name) for n in in_head + local):
        raise AttemptRefused("検算の札・結末が、手元か main にもうある")
    refs = [r for r in ctx.git.remote_refs("refs/heads/claims") if len(r.split("/")) > 3 and "0045" in r.split("/")[3]]
    if any(not (CLAIM_REF_FORM.match(r) or S3.CLAIM_REF_FORM.match(r) or G.CLAIM_REF_FORM.match(r)) for r in refs):
        raise AttemptRefused("正本に、関門・③・検算の道具の形でない 0045 の札がある（独立審査が扱う）")
    if any(r.startswith(f"{S3.CLAIM_REF_PREFIX}/{STEP}/") for r in refs):
        raise AttemptRefused("検算の共有の札が正本にもうある（事前登録の版・別の計算機・別の checkout に依らない）")
    stray = ctx.git.stray_files("src", *sorted({str(Path(t).parent) for t in (*S3.TOOL_FILES, *RECHECK_FILES)}))
    if stray:
        raise AttemptRefused("src か道具の場所に、追跡されないファイルがある（ignored を含む。__pycache__ を除く）")
    root, out = ctx.root.resolve(), out_dir.resolve()      # 場所の照合（名前と形だけ。入力のバイトは読まない）
    if out == root or root in out.parents:
        raise AttemptRefused("--out は作業木の外に置く")
    if out.exists() and any(out.iterdir()):
        raise AttemptRefused("--out に前のファイルがある")
    for path, name in ((ctx.main_sealed, "--main-input"), (ctx.analysis_sealed, "--analysis-input")):
        found = sealed_input_problems(path, name)
        if found:
            raise AttemptRefused(found[0])
    main_in, analysis_in = Path(ctx.main_sealed), Path(ctx.analysis_sealed)
    if _overlap(main_in, analysis_in) or _overlap(out, main_in) or _overlap(out, analysis_in):
        raise AttemptRefused("--out と二つの入力を重ねない")
    if not (analysis_in / RESULT_NAME).is_file():
        raise AttemptRefused("--analysis-input に解析の結果の本体がない")
    # 入力の SHA-256 は札の前に計算しない。正本の受理された結末の値を期待の値として札に結び、札の後の worker が照らす
    inputs = {"main_sealed_sha256": records["main"]["sealed_sha256"],
              "analysis_sealed_sha256": records["analysis"]["sealed_sha256"],
              "result_sha256": records["analysis"]["public"]["result_sha256"]}
    ctx.canonical(ctx.git)                               # 札の直前に、正本と main をもう一度照らす
    if ctx.git.check_checkout() != head:
        raise AttemptRefused("照合のあいだに正本の main が動いた")
    identity = {"checked_files": files, "tool_files": tools, "environment": environment, "src": G.src_digest(ctx.root),
                "recheck_files": recheck}
    meta = {"prereg_sha256": digest, "identity": identity, "main_input": str(main_in), "analysis_input": str(analysis_in),
            **inputs, "expected_meta": {"checked_files": files, "tool_files": tools,
                                        "measurement_commit": approval["measurement_commit"]}}
    return Prepared(seeds, files, tools, recheck, environment, head, approval, approval_sha, limits_for(fixed),
                    inputs, meta, git_config)


# ---- worker（fork した子のプロセス。③ の run_worker_monitored の見張りの中） ---------------------------------------------

def recheck_worker(step: str, decl: dict, fixed: dict, seeds, sealed, ctx: "Context", prep_meta: dict) -> None:
    """入力の封印の形と SHA-256（札に結んだ、正本の受理された結末の値）と同一性を確かめてから核を呼び、読み終えた後にもう一度
    確かめる。合わないか変わっていれば、検算の記録を書かずに無効（札の後なので、一度だけのまま）。"""
    main_in, analysis_in = Path(prep_meta["main_input"]), Path(prep_meta["analysis_input"])

    def input_problems() -> list[str]:
        found = []                                         # 形を確かめた封印だけの SHA-256 を、札に結んだ期待の値と照らす
        if sealed_input_problems(main_in, "main") or G.Sealed(main_in, 0).digest() != prep_meta["main_sealed_sha256"]:
            found.append("main_sealed")
        if sealed_input_problems(analysis_in, "analysis") or \
                G.Sealed(analysis_in, 0).digest() != prep_meta["analysis_sealed_sha256"]:
            found.append("analysis_sealed")
        if current_identity(ctx.root, ctx.checked_files) != prep_meta["identity"]:
            found.append("identity")
        return found

    def finish(status: str, problems: list[str], mismatches: int | None = None, recheck_sha: str | None = None) -> None:
        sealed.write("worker_result.json", {"status": status, "input_problems": problems, "mismatch_count": mismatches,
                                             "recheck_sha256": recheck_sha, "children_rusage": S3._children()})

    problems = input_problems()
    if problems:
        finish("invalid", problems)
        return
    blob = (analysis_in / RESULT_NAME).read_bytes()
    if hashlib.sha256(blob).hexdigest() != prep_meta["result_sha256"]:
        finish("invalid", ["result_sha256"])
        return
    core = ctx.load_core(ctx.root)
    out = core.recheck(main_in, json.loads(blob.decode("utf-8")), base=ctx.root / EXP_REL, seeds=list(seeds),
                       expected_meta=prep_meta["expected_meta"])
    del blob
    problems = input_problems()                            # 読んでいる間に、入力・道具・環境が変わらなかったか
    if problems:
        finish("invalid", problems)
        return
    sealed.write(RECHECK_NAME, out)
    found = len(out["mismatches"])
    finish("valid" if found == 0 and out["recomputed"] is not None else "invalid", [], found,
           sealed.written[RECHECK_NAME])


# ---- 走らせる段（supervisor） -----------------------------------------------------------------------------------

@dataclass
class Context(S3.Context):
    """③ の Context に、検算の worker・核の読み込み・二つの入力を足したもの（契約テストは差し替える。コマンドの口からは
    差し替えられない）。"""

    workers: dict = field(default_factory=lambda: {STEP: recheck_worker})
    load_core: Callable = load_core
    main_sealed: Path | None = None
    analysis_sealed: Path | None = None


def run_recheck(decl: dict, fixed: dict, digest: str, out_dir: Path, ctx: Context) -> "S3.Outcome":
    """照合 → 共有の札 → 手元の札 → worker（見張り）→ 資源の再確認 → 封印と最終の資源 → 正本への結末 → 手元の記録と公開。
    study3.run_step と同じ手順（札の中身と結末の公開の形だけが検算のもの）。"""
    prep = prepare(fixed, digest, out_dir, ctx)
    limits = prep.limits
    payload = {"prereg_id": S3.PREREG_ID, "prereg_sha256": digest, "step": STEP, "status": "started",
               "started_at": G._now(), "measurement_commit": prep.approval["measurement_commit"], "head": prep.head,
               "approval_sha256": prep.approval_sha256, "go": prep.approval["go"], "checked_files": prep.files,
               "tool_files": prep.tools, "recheck_files": prep.recheck, "environment": prep.environment,
               "inputs": prep.inputs, "git_config": prep.git_config}
    ref = S3.claim_ref(STEP, digest)
    claim_commit = ctx.git.commit_files({"claim.json": G._json_bytes(payload)}, prep.head,
                                        f"claim 0045 study3 {STEP} {digest}")
    state = G._create_shared_claim(ctx, claim_commit, ref)
    if state == "rejected":
        raise AttemptRefused("共有の札を正本に作れなかった（既にあるか、拒まれた）。走らせない")
    if state == "unknown":
        S3._write_unconfirmed(STEP, digest, ctx, None, "共有の札の push の成否が分からない。独立審査が正本を照合する。"
                                                      "走らせ直さない", {"claim_commit": claim_commit})
        return S3.Outcome("unconfirmed", None, EXIT_UNCONFIRMED)
    times = sealed = None
    try:                                                   # ここから先は一度だけの試み。結末を一つだけ残す
        times = G.Deadlines.start(ctx.clock(), limits)
        sealed = G.Sealed(out_dir / "sealed", limits.disk_bytes)
        G.write_exclusive(ctx.attempts_dir / S3.claim_name(STEP, digest), {**payload, "shared_claim_commit": claim_commit})
        sealed.open()
        mon = S3.run_worker_monitored(STEP, decl, fixed, prep.seeds, sealed, ctx, prep.meta, limits, times.worker)
        log = sealed.path / "worker_output.log"
        if log.exists():
            os.chmod(log, 0o400)
        at_worker_end = G.measured_resources(mon, sealed, ctx, ctx.clock() - times.t0)
        sealed.write_small("supervisor_resources.json", {"monitor": mon.__dict__, "at_worker_end": at_worker_end})
        if mon.status == "killed_limit" or (mon.status == "finished" and mon.exit_code == 3) or \
                G.over_limits(at_worker_end, limits) or ctx.clock() > times.worker:
            return S3._finish_failed(STEP, digest, "resource_limit", sealed, ctx, claim_commit, ref, times,
                                     {"monitor": mon.__dict__, "at_worker_end": at_worker_end})
        if mon.status != "finished" or mon.exit_code != 0:
            return S3._finish_failed(STEP, digest, "exception", sealed, ctx, claim_commit, ref, times,
                                     {"monitor": mon.__dict__})
        result = json.loads((sealed.path / "worker_result.json").read_text(encoding="utf-8"))
        children = result.get("children_rusage") or {}
        if mon.foreign_pids_seen or mon.remnants or mon.remaining_after_kill or children.get("maxrss_kib", 1) != 0:
            return S3._finish_failed(STEP, digest, "exception", sealed, ctx, claim_commit, ref, times,
                                     {"monitor": mon.__dict__, "reason": "検算が想定外の子のプロセスを作った"})
        status = "completed" if result["status"] == "valid" else "invalid"
        return _settle(digest, status, result, mon, sealed, ctx, claim_commit, ref, times, limits, at_worker_end, prep)
    except BaseException as exc:          # noqa: BLE001 — 札の後の例外（中断を含む）は失敗として結末を残す
        times = times or G.Deadlines.start(ctx.clock(), limits)
        sealed = sealed or G.Sealed(out_dir / "sealed", limits.disk_bytes)
        return S3._finish_failed(STEP, digest, "exception", sealed, ctx, claim_commit, ref, times,
                                 {"supervisor_error": repr(exc), "traceback": traceback.format_exc(limit=12)})


def _settle(digest, status, result, mon, sealed, ctx, claim_commit, ref, times, limits, at_worker_end,
            prep: Prepared) -> "S3.Outcome":
    """完了・無効の前の、封印の SHA-256 と資源の最終の確かめ（study3._settle と同じ。公開の形だけが検算のもの）。"""
    try:
        seal = sealed.digest()
    except BaseException as exc:          # noqa: BLE001
        return S3._finish_failed(STEP, digest, "exception", sealed, ctx, claim_commit, ref, times,
                                 {"reason": "封印の SHA-256 を計算できなかった", "error": repr(exc)})
    resources = G.merge_peaks(at_worker_end, G.measured_resources(mon, sealed, ctx, ctx.clock() - times.t0))
    exceeded = G.over_limits(resources, limits)
    if exceeded or times.end - ctx.clock() < S3.MIN_STEP_SECONDS:
        return S3._finish_failed(STEP, digest, "resource_limit", sealed, ctx, claim_commit, ref, times,
                                 {"reason": f"封印の後の資源の確かめ（{exceeded or '時間'}）", "before_commit": resources})
    path = sealed.path / RECHECK_NAME                      # 検算の記録の本体は読まない（封印のまま）。SHA-256 だけを結ぶ
    recheck_sha = G.sha256_file(path) if path.exists() else None
    if recheck_sha != result.get("recheck_sha256"):
        return S3._finish_failed(STEP, digest, "exception", sealed, ctx, claim_commit, ref, times,
                                 {"reason": "検算の記録の SHA-256 が worker の記録と違う"})
    try:
        public = public_report(digest, status, result_sha256=prep.inputs["result_sha256"], recheck_sha256=recheck_sha,
                               mismatches=result.get("mismatch_count"), input_problems=result.get("input_problems"))
    except ValueError as exc:
        return S3._finish_failed(STEP, digest, "exception", sealed, ctx, claim_commit, ref, times,
                                 {"reason": "worker の記録が公開の形にならない", "error": repr(exc)})

    def final() -> dict:
        now = G.merge_peaks(resources, G.measured_resources(mon, sealed, ctx, ctx.clock() - times.t0))
        return {**now, "measured_at": "after_push"}

    return S3._finish(STEP, digest, status, public, sealed, ctx, claim_commit, ref, times, seal=seal, final=final,
                      limits=limits)


# ---- 検算の記録の本体の公開（外部の受理の後の別の処理） -------------------------------------------------------------

def _head_json(git, name: str):
    raw = git.show("HEAD", f"{S3.ATTEMPTS_REL}/{name}")
    return None if raw is None else json.loads(raw.decode("utf-8"))


def inputs_on_main(git, digest: str) -> dict | None:
    """main の本番と解析の完了の記録から、検算の入力の SHA-256 を読む（札の inputs と照らす）。"""
    main_rec = _head_json(git, S3.attempt_name("main", digest, "completed"))
    analysis_rec = _head_json(git, S3.attempt_name("analysis", digest, "completed"))
    if not (isinstance(main_rec, dict) and isinstance(analysis_rec, dict)):
        return None
    return {"main_sealed_sha256": main_rec.get("sealed_sha256"),
            "analysis_sealed_sha256": analysis_rec.get("sealed_sha256"),
            "result_sha256": (analysis_rec.get("public") or {}).get("result_sha256")}


def verify_completed(git, digest: str) -> tuple[list[str], dict | None, bytes | None]:
    """検算が正本で完了し、外部の監督を含めて受理されたことを確かめる（study3.verify_completed の形。段が recheck）。"""
    problems = []
    try:
        approval, approval_sha = S3.load_approval(git, STEP)
    except AttemptRefused:
        return ["検算の承認の記録がない"], None, None
    if any(git.show("HEAD", f"{S3.ATTEMPTS_REL}/{S3.attempt_name(STEP, digest, s)}") is not None
           for s in S3.ATTEMPT_STATUSES if s != "completed"):
        problems.append("検算に完了のほかの結末がある")
    raw = git.show("HEAD", f"{S3.ATTEMPTS_REL}/{S3.attempt_name(STEP, digest, 'completed')}")
    raw_claim = git.show("HEAD", f"{S3.ATTEMPTS_REL}/{S3.claim_name(STEP, digest)}")
    raw_ext = git.show("HEAD", f"{S3.ATTEMPTS_REL}/{S3.external_name(STEP, digest)}")
    if raw is None or raw_claim is None or raw_ext is None:
        return problems + ["検算の完了の記録・札の記録・外部の受理の記録が HEAD にそろっていない"], None, raw_ext
    record = None
    try:
        record = json.loads(raw.decode("utf-8"))
        local_claim = json.loads(raw_claim.decode("utf-8"))
        ext = json.loads(raw_ext.decode("utf-8"))
        shared, claim_commit = record["shared_attempt_commit"], local_claim["shared_claim_commit"]
        if not (set(record) == S3.MAIN_RECORD_KEYS and record["step"] == STEP and record["status"] == "completed"
                and record["prereg_sha256"] == digest and record["prereg_id"] == S3.PREREG_ID
                and isinstance(record["sealed_sha256"], str) and HEX64.fullmatch(record["sealed_sha256"])
                and public_ok(record["public"], digest)):
            problems.append("検算の main の完了の記録の中身（final_check を除いた形）")
        claim_payload = {k: v for k, v in local_claim.items() if k != "shared_claim_commit"}
        want = {"prereg_id": S3.PREREG_ID, "prereg_sha256": digest, "step": STEP, "status": "started",
                "measurement_commit": approval.get("measurement_commit"), "approval_sha256": approval_sha,
                "go": approval.get("go"), "checked_files": approval.get("checked_files"),
                "tool_files": approval.get("tool_files"), "recheck_files": approval.get("recheck_files"),
                "environment": approval.get("environment"), "inputs": inputs_on_main(git, digest),
                "git_config": S3.GIT_SAFE_VALUES}
        if set(claim_payload) != CLAIM_KEYS or any(claim_payload.get(k) != v for k, v in want.items()) or \
                claim_payload["inputs"]["result_sha256"] != record["public"]["result_sha256"]:
            problems.append("検算の札の中身（段・状態・事前登録・承認・GO・測定の commit・環境・ファイル・道具・入力）")
        approval_then = git.show(str(claim_payload.get("head")), APPROVAL_REL)
        if approval_then is None or hashlib.sha256(approval_then).hexdigest() != approval_sha:
            problems.append("検算を走らせた時の承認の記録が、今の承認の記録と違う")
        tip = git.remote_refs(S3.CLAIM_REF_PREFIX).get(S3.claim_ref(STEP, digest))
        problems += S3.external_problems(ext, step=STEP, digest=digest, claim_bytes=raw_claim, record=record, tip=tip)
        if tip != shared:
            problems.append("検算の正本の札の先端が、記録の結末と違う")
        else:
            if S3._parents(git, shared) != [claim_commit] or \
                    S3._parents(git, claim_commit) != [str(claim_payload.get("head"))]:
                problems.append("検算の札と結末の commit の親子")
            if S3._tree(git, shared) != ["attempt.completed.json", "claim.json"] or \
                    S3._tree(git, claim_commit) != ["claim.json"]:
                problems.append("検算の札と結末の commit の木")
            if S3._blob_json(git, shared, "attempt.completed.json") != \
                    {k: v for k, v in record.items() if k != "shared_attempt_commit"}:
                problems.append("検算の正本の結末の中身")
            if git.show(claim_commit, "claim.json") != git.show(shared, "claim.json") or \
                    S3._blob_json(git, claim_commit, "claim.json") != claim_payload:
                problems.append("検算の正本の札の中身")
    except (KeyError, TypeError, ValueError, AttributeError, AttemptRefused):
        problems.append("検算の完了の記録の形")
    return problems, record, raw_ext


def publish_recheck(sealed_dir: Path, dest: Path, digest: str, ctx: Context) -> dict:
    """検算の記録の本体の公開（study3.publish_result と同じ守り。走らせる段とは別の明示の処理）。

    この checkout が正本の main と同じで、その main に検算の札・結末（final_check を除いた形）・外部の受理（accepted_completed）が
    あり、正本の札の先端と結び付くことを確かめる。封印の SHA-256 と検算の記録の SHA-256 が記録と同じときだけ、書く直前に main を
    取り直して HEAD と外部の受理の記録が変わっていないことを確かめてから、バイトをそのまま --out（作業木の外の、まだないファイル
    で、検算の封印そのものもその中も指さないもの。祖先の symlink の別名を含む。最初と書く直前に確かめる）に書く。解析の結果の本体の公開（study3.py --publish）とは別の処理で、どちらも、それぞれの外部の受理が main に入った後だけ。
    """
    separate = write_target_problems(dest, [sealed_dir], "--out")       # 何かを読む・書く前に、書く場所を封印と分ける
    if separate:
        raise AttemptRefused(separate[0])
    files = G.check_files(ctx.root, ctx.checked_files)
    if files["preregistration"] != digest:
        raise DeclarationMismatch("事前登録のハッシュが、照合したファイルと違う")
    ctx.canonical(ctx.git)
    head = ctx.git.check_checkout()
    ctx.fetch(ctx.git)
    problems, record, raw_ext = verify_completed(ctx.git, digest)
    if problems:
        raise AttemptRefused(f"検算の完了・外部の受理が main で確かめられない：{problems}")
    root, out = ctx.root.resolve(), dest.resolve()
    if sealed_dir.is_symlink() or not sealed_dir.is_dir() or \
            any(p.is_symlink() or not p.is_file() for p in sealed_dir.iterdir()):
        raise AttemptRefused("--input（検算の封印の場所）が実のディレクトリと通常のファイルではない")
    if out.exists() or out == root or root in out.parents:
        raise AttemptRefused("--out は作業木の外の、まだないファイルにする")
    if write_target_problems(dest, [sealed_dir], "--out"):                 # 書く直前にもう一度（同じ狭い比較）
        raise AttemptRefused("--out が検算の封印と重なる")
    if G.Sealed(sealed_dir, 0).digest() != record["sealed_sha256"]:
        raise AttemptRefused("検算の封印の SHA-256 が、正本の検算の結末と違う")
    blob = (sealed_dir / RECHECK_NAME).read_bytes()
    sha = hashlib.sha256(blob).hexdigest()
    if sha != record["public"]["recheck_sha256"]:
        raise AttemptRefused("検算の記録の本体の SHA-256 が、正本の検算の結末と違う")
    if ctx.git.check_checkout() != head or \
            ctx.git.show("HEAD", f"{S3.ATTEMPTS_REL}/{S3.external_name(STEP, digest)}") != raw_ext:
        raise AttemptRefused("書く直前に、正本の main か外部の受理の記録が変わった")
    G.write_exclusive(out, blob)
    return {"prereg_sha256": digest, "status": "published", "recheck_sha256": sha}


# ---- 外部の計測と監督（monitor_0045 の _supervise をそのまま使う） ----------------------------------------------------

def recheck_command(repo: Path, out: Path, main_in: Path, analysis_in: Path, execute: bool) -> list[str]:
    command = [sys.executable, "-I", str(repo / RUNNER_REL)]
    if execute:
        command.append("--execute")
    return command + ["--out", str(out), "--main-input", str(main_in), "--analysis-input", str(analysis_in)]


def _scopes(repo: Path, out: Path, record: Path, main_in: Path, analysis_in: Path) -> list[Path]:
    """ディスクの固定の範囲（記録 1 GB の中）：--out・--record・手元の attempts・本番と解析の封印（入力）。"""
    return [out, record, repo / S3.ATTEMPTS_REL, main_in, analysis_in]


def monitor(argv: list[str] | None = None) -> int:
    """検算を新しいセッションで一度だけ起動し、起動から終了までの経過と資源を測って --record/external.json に書く。
    終了の値・記録の欄・上限・停止は monitor_0045.py と同じ（MON.preflight・MON._supervise・MON.monitor_verdict）。
    二つの入力は resolve しない：起動の前に既存の封印の形（sealed_input_problems）を確かめ、合わなければ起動しない。子に渡す
    道・ディスクの範囲・受理で照らす道は、確かめた道そのもの（symlink を辿った先に置き換えない）。"""
    parser = argparse.ArgumentParser(description="0045 ③ の独立の検算の外部の計測と監督（monitor_0045 の部品）")
    parser.add_argument("--repo", type=Path, required=True, help="正本の main の専用の clone")
    parser.add_argument("--out", type=Path, required=True, help="検算の --out（作業木の外の、空の場所）")
    parser.add_argument("--main-input", type=Path, required=True, help="本番の封印の場所")
    parser.add_argument("--analysis-input", type=Path, required=True, help="解析の封印の場所")
    parser.add_argument("--record", type=Path, required=True, help="この計測の記録の場所（まだない場所）")
    parser.add_argument("--no-execute", action="store_true", help="直前の確かめ：検算を --execute なしで起動する")
    args = parser.parse_args(argv)
    main_in, analysis_in = args.main_input, args.analysis_input            # resolve しない（形を先に確かめる）
    separate = write_target_problems(args.record, [main_in, analysis_in, args.out], "--record") + \
        write_target_problems(args.out, [main_in, analysis_in], "--out", must_not_exist=False)
    if separate:                                           # 書く前に拒む。拒否の記録も作らない（入力の中に作らない）
        print(f"走らせない：{separate[0]}", file=sys.stderr)
        return MON.EXIT_REFUSED
    repo, out, record = args.repo.resolve(), args.out.resolve(), args.record.resolve()
    input_refusal = sealed_input_problems(main_in, "--main-input") + sealed_input_problems(analysis_in, "--analysis-input")
    record.mkdir(parents=True, exist_ok=False)
    os.chmod(record, 0o700)
    fixed_rel = G.CHECKED_FILES["fixed_before_gate"][0]
    limits = monitor_limits(json.loads((repo / fixed_rel).read_text(encoding="utf-8")))
    command = recheck_command(repo, out, main_in, analysis_in, not args.no_execute)
    scopes = _scopes(repo, out, record, main_in, analysis_in)
    cgroup = MON.effective_cgroup()
    result = {
        "monitor": "monitor_0045 (study3 common v2) via run_recheck_0045",
        "monitor_sha256": MON.sha256_bytes(Path(MON.__file__).resolve()),
        "runner_sha256": MON.sha256_bytes(Path(__file__).resolve()),
        "step": STEP, "approval_sha256": MON.sha256_bytes(repo / APPROVAL_REL),
        "fixed_sha256": MON.sha256_bytes(repo / fixed_rel),
        "repo_head": subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True,
                                    check=False).stdout.strip(),
        "command": command, "disk_scope": [str(p) for p in scopes], "python": platform.python_version(),
        "kernel": platform.release(), "cpu_count": os.cpu_count(), "limits": limits, "cgroup": cgroup,
        "cgroup_effective_limit": cgroup.get("effective_limit"), "oom_kills_before": MON.oom_kills(cgroup),
    }
    try:
        mem = MON.meminfo()
        result |= {"mem_total_bytes": mem.get("MemTotal"), "mem_available_bytes_at_start": mem.get("MemAvailable"),
                   "disk_free_bytes_at_start": shutil.disk_usage(out.parent if out.parent.exists() else record).free}
    except (OSError, ValueError, IndexError):
        pass
    refused = "; ".join(input_refusal) or MON.preflight(limits, out, record, cgroup)
    if refused:
        MON.write_record(record, {**result, "started": False, "refused": refused,
                                  "monitor_verdict": {"clean": False, "problems": ["not_started"]}})
        return MON.EXIT_REFUSED
    return supervise(result, command, repo, out, record, scopes, limits)


def supervise(result: dict, command: list[str], repo: Path, out: Path, record: Path, scopes: list[Path],
              limits: dict) -> int:
    """MON._supervise（測定の段でないので、解析と同じく個体の記録の標本を取らない）。monitor 自体の異常は MON.run と同じ扱い。"""
    try:
        return MON._supervise(result, command, repo, out, record, scopes, limits, SUPERVISE_AS)
    except BaseException as exc:          # noqa: BLE001 — monitor 自体の異常：対象のセッションだけを止め、区分を残す
        sid, born = (result.get("session") or {}).get("sid"), (result.get("session") or {}).get("born")
        stop = MON.stop_session(sid, born) if sid is not None else None
        try:
            MON.write_record(record, {**result, "started": sid is not None, "monitor_error": type(exc).__name__,
                                      "stop_after_monitor_error": stop,
                                      "monitor_verdict": {"clean": False, "problems": ["monitor_error"]}})
        except BaseException:             # noqa: BLE001
            pass
        return MON.EXIT_MONITOR_ERROR


# ---- 外部の受理（monitor_0045 の acceptance と同じ規則。段・命令・範囲・公開の形だけが検算のもの） ---------------------

def acceptance(*, repo: Path, record: Path, out: Path, main_in: Path, analysis_in: Path, monitor_exit: int | None,
               monitor_stdout: Path | None, monitor_stderr: Path | None, git=None, remnants=None,
               attempts_dir: Path | None = None) -> tuple[dict, dict[str, bytes]]:
    """外部の受理の記録（study3.EXTERNAL_KEYS）と、main に置く記録（名前 → バイト）を決めた規則（MON.OUTCOME_CLASSES・
    MON.ACCEPT_CHECKS・MON.LIMIT_RULES・MON.RECORDS_FOR_MAIN）だけで作る。git・remnants・attempts_dir は契約テストのためだけ。"""
    git = git or S3.Git(repo)
    digest = S3.PREREG_SHA256
    attempts = attempts_dir or repo / S3.ATTEMPTS_REL
    ext_path = record / "external.json"
    ext = MON._json_file(ext_path)
    ext_ok = isinstance(ext, dict) and isinstance(ext.get("started"), bool)
    session = (ext or {}).get("session") if ext_ok else None
    if remnants is None:
        def remnants(sid, born):
            if born is None:
                return None
            procs, unreadable = MON.session_processes(sid, born)
            return len(procs), unreadable
    left = remnants(session["sid"], session["born"]) if isinstance(session, dict) and session.get("sid") else None
    readable = isinstance(left, tuple) and len(left) == 2 and left[1] == 0
    supervision = {
        "monitor_exit_clean": monitor_exit == MON.EXIT_CLEAN,
        "monitor_stdout_empty": MON._empty(monitor_stdout) is True,
        "monitor_stderr_empty": MON._empty(monitor_stderr) is True,
        "external_record_present": ext_ok,
        "remnants_external_readable": readable,
        "remnants_external_zero": readable and left[0] == 0,
        "monitor_verdict_clean": ext_ok and (ext.get("monitor_verdict") or {}).get("clean") is True,
    }
    local_names = sorted(p.name for p in attempts.iterdir() if S3.step_record_pattern(STEP).match(p.name)) \
        if attempts.is_dir() else []
    local_raw = {n: (attempts / n).read_bytes() for n in local_names}
    try:
        S3.fetch_claims(git)
        tip = git.remote_refs(S3.CLAIM_REF_PREFIX).get(S3.claim_ref(STEP, digest))
        tree = git.out("ls-tree", "--name-only", tip).split() if tip else None
        canonical = "present" if tip else "absent"
    except BaseException:                 # noqa: BLE001 — 取得できない：「ない」にしない
        tip, tree, canonical = None, None, "unknown"
    claim_n = S3.claim_name(STEP, digest)
    claim_raw = local_raw.get(claim_n)
    tool_exit = ext.get("exit_code") if ext_ok else None
    category = (ext or {}).get("tool_stdout_category", "") if ext_ok else ""
    tool_status = category[len("json_status_"):] if category.startswith("json_status_") else None
    status_exit = {"completed": 0, "invalid": 3, "failed": 4, "unconfirmed": 5}
    attempt_n = S3.attempt_name(STEP, digest, tool_status) if tool_status else None
    attempt = MON._json_file(attempts / attempt_n) if attempt_n and attempt_n in local_raw else None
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
    if not ext_ok or monitor_exit not in (MON.EXIT_CLEAN, MON.EXIT_REFUSED, MON.EXIT_NOT_CLEAN):
        cls = "monitor_abnormal"
    elif not ext["started"]:
        cls = "not_started"
    elif canonical == "unknown":
        cls = "unconfirmed"
    elif tool_exit == 2 and canonical == "absent" and not local_names and base_ok:
        cls = "refused_before_claim"
    elif tool_status == "completed" and tool_exit == 0:
        checks, limits_within = _completed_checks(git, repo, digest, ext, record, out, main_in, analysis_in, attempt,
                                                  claim_raw, local_names, tip, tree, supervision, sealed_matches,
                                                  monitor_stdout, monitor_stderr)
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
    for part in MON.RECORDS_FOR_MAIN[cls]:
        if part == "claim" and claim_raw is not None:
            names_main.append(claim_n)
        elif part.startswith("attempt") and attempt_n in local_raw:
            names_main.append(attempt_n)
    reportable = {k: ext.get(k) for k in MON.REPORTABLE_EXTERNAL} if ext_ok else None
    acc = {"prereg_sha256": digest, "amendment_sha256": S3.AMENDMENT_SHA256, "step": STEP, "outcome_class": cls,
           "accepted": cls == "accepted_completed",
           "tool_exit_code": tool_exit, "tool_status": tool_status, "failure_category": failure, "checks": checks,
           "limits_within": limits_within, "supervision": supervision, "external": reportable,
           "external_json_sha256": MON.sha256_bytes(ext_path) if ext_ok else None, "local_records": local_names,
           "local_record_sha256": {n: hashlib.sha256(b).hexdigest() for n, b in local_raw.items()},
           "canonical_state": canonical, "canonical_claim_tip": tip, "canonical_tip_tree": tree,
           "sealed_sha256_recomputed_matches": sealed_matches}
    assert set(acc) == S3.EXTERNAL_KEYS
    files = MON._main_files(acc, names_main, claim_n, local_raw, cls, S3, STEP, digest)
    size = len(G._json_bytes(acc)) + sum(len(b) for b in files.values())
    if size > MON.ACCEPT_RESERVE_BYTES and limits_within is not None:
        limits_within = {**limits_within, "disk": False}
        checks = {**checks, "C8": False}
        acc |= {"limits_within": limits_within, "checks": checks, "outcome_class": "not_accepted", "accepted": False}
        files = MON._main_files(acc, [n for n in names_main if n == claim_n], claim_n, local_raw, "not_accepted", S3,
                                STEP, digest)
    return acc, files


def _accept_disk(scopes: list[Path], monitor_stdout: Path | None, monitor_stderr: Path | None,
                 limits: dict | None) -> bool:
    """受理の時に固定の範囲を計り直す（MON._accept_disk と同じ式。範囲に二つの入力を入れる。上限は承認した固定の設計の値）。"""
    if limits is None:
        return False
    total = MON.disk_total(scopes, set(scopes))
    try:
        logs = sum(os.stat(p).st_size for p in (monitor_stdout, monitor_stderr) if p is not None)
    except OSError:
        return False
    return total is not None and total + logs + MON.ACCEPT_RESERVE_BYTES <= limits["disk_bytes"]


def approved_limits(git, head: str, approval: dict) -> dict | None:
    """走らせた時の HEAD の固定の設計（SHA-256 が承認の記録の照合のファイルと同じもの）から読む上限。合わなければ None。"""
    raw = git.show(head, G.CHECKED_FILES["fixed_before_gate"][0])
    if raw is None or hashlib.sha256(raw).hexdigest() != approval["checked_files"]["fixed_before_gate"]:
        return None
    return monitor_limits(json.loads(raw.decode("utf-8")))


def _completed_checks(git, repo, digest, ext, record, out, main_in, analysis_in, attempt, claim_raw, local_names, tip,
                      tree, supervision, sealed_matches, monitor_stdout, monitor_stderr) -> tuple[dict, dict]:
    """完了のときの C1〜C8 と上限の真偽（MON.ACCEPT_CHECKS・MON.LIMIT_RULES と同じ枠。検算のものは、C3 の命令・道具・監督の
    設定（段・固定の設計の SHA-256・上限・ディスクの範囲・入力の形）、C4 の公開の形、C5 の札の欄・入力・初めの札と結末の札の
    同じバイト、C6 の公開の検算の記録の SHA-256 と実のファイル）。上限は承認した固定の設計から読む。確かめられないものは偽。"""
    fc = (attempt or {}).get("final_check") if isinstance(attempt, dict) else None
    scopes = _scopes(repo, out, record, main_in, analysis_in)
    limits = None
    c: dict[str, bool] = {}
    c["C1"] = all(v is True for v in supervision.values()) and ext.get("started") is True and \
        ext.get("exit_code") == 0 and ext.get("stopped_by_monitor") is None and ext.get("leftover_after_exit") == 0 \
        and ext.get("remaining_after_leftover_stop") == 0 and ext.get("child_stopped") is True
    c["C2"] = ext.get("tool_stdout_category") == "json_status_completed" and ext.get("tool_stderr_category") == "empty"
    try:
        claim = json.loads(claim_raw)
        head = claim["head"]
        approval_raw = git.show(head, APPROVAL_REL)
        approval = json.loads(approval_raw)
        limits = approved_limits(git, head, approval)
        want_cmd = recheck_command(repo, out, main_in, analysis_in, True)
        c["C3"] = ext.get("repo_head") == head and \
            ext.get("approval_sha256") == hashlib.sha256(approval_raw).hexdigest() == claim["approval_sha256"] and \
            ext.get("monitor_sha256") == approval["monitor_sha256"] and \
            ext.get("runner_sha256") == approval["recheck_files"][RUNNER_REL] and \
            isinstance(ext.get("command"), list) and ext["command"][1:] == want_cmd[1:] and \
            Path(ext["command"][0]).name.startswith("python") and \
            ext.get("step") == STEP and ext.get("fixed_sha256") == approval["checked_files"]["fixed_before_gate"] and \
            limits is not None and ext.get("limits") == limits and ext.get("disk_scope") == [str(p) for p in scopes] and \
            not sealed_input_problems(main_in, "main") and not sealed_input_problems(analysis_in, "analysis")
    except (TypeError, ValueError, KeyError, AttributeError, AttemptRefused):
        claim, approval, head, c["C3"] = None, None, None, False
    try:
        lines = (record / "tool_stdout.txt").read_text(encoding="utf-8").splitlines()
        printed = json.loads(lines[0]) if len(lines) == 1 else None
        public_file = json.loads((out / "public_report.json").read_text(encoding="utf-8"))
        c["C4"] = printed is not None and printed == public_file == attempt["public"] and public_ok(public_file, digest)
    except (OSError, TypeError, ValueError, KeyError):
        c["C4"] = False
    try:
        names = sorted([S3.claim_name(STEP, digest), S3.attempt_name(STEP, digest, "completed")])
        local_claim = {k: v for k, v in claim.items() if k != "shared_claim_commit"}
        canon = {k: v for k, v in attempt.items() if k not in S3.LOCAL_ONLY_KEYS}
        claim_commit = claim["shared_claim_commit"]
        parents = S3._parents(git, tip)
        first_claim = git.show(claim_commit, "claim.json")
        c["C5"] = local_names == names and set(attempt) == S3.ATTEMPT_RECORD_KEYS and attempt["step"] == STEP \
            and attempt["status"] == "completed" and attempt["prereg_sha256"] == digest \
            and attempt["prereg_id"] == S3.PREREG_ID and set(fc) == S3.FINAL_CHECK_KEYS \
            and fc["measured_at"] == "after_push" and set(local_claim) == CLAIM_KEYS and claim["step"] == STEP \
            and claim["status"] == "started" and tip == attempt["shared_attempt_commit"] \
            and tree == ["attempt.completed.json", "claim.json"] \
            and S3._blob_json(git, tip, "attempt.completed.json") == canon \
            and S3._blob_json(git, tip, "claim.json") == local_claim \
            and first_claim is not None and first_claim == git.show(tip, "claim.json") \
            and S3._blob_json(git, claim_commit, "claim.json") == local_claim \
            and parents == [claim_commit] and S3._parents(git, claim_commit) == [head] \
            and git.out("ls-tree", "--name-only", claim_commit).split() == ["claim.json"] \
            and all(claim[k] == approval[k] for k in ("go", "measurement_commit", "environment", "checked_files",
                                                       "tool_files", "recheck_files", "prereg_sha256", "prereg_id")) \
            and claim["inputs"] == inputs_on_main(git, digest) and claim["git_config"] == S3.GIT_SAFE_VALUES \
            and claim["inputs"]["result_sha256"] == attempt["public"]["result_sha256"]
    except (TypeError, ValueError, KeyError, AttributeError, AttemptRefused):
        c["C5"] = False
    try:                                                   # 公開した検算の記録の SHA-256 と、封印の実のファイル（バイトの SHA-256 だけ）
        body = out / "sealed" / RECHECK_NAME
        recheck_ok = stat.S_ISREG(os.lstat(body).st_mode) and \
            G.sha256_file(body) == attempt["public"]["recheck_sha256"]
    except (OSError, TypeError, KeyError):
        recheck_ok = False
    c["C6"] = sealed_matches is True and recheck_ok and isinstance(fc, dict) and \
        ext.get("sealed_dir_bytes") == fc.get("sealed_bytes")
    nums = [ext.get(k) for k in ("wall_seconds_to_exit", "ru_maxrss_bytes_tree", "max_session_rss_sum_bytes",
                                 "max_process_hwm_bytes", "monitor_self_maxrss_bytes", "out_dir_bytes",
                                 "sealed_dir_bytes", "disk_total_bytes")]
    try:
        fcn = [fc[k] for k in ("peak_rss_bytes", "peak_rss_bytes_total", "wall_seconds", "sealed_bytes")]
        c["C7"] = all(MON._num(x) and x > 0 for x in nums + fcn) and fc["peak_rss_bytes"] <= fc["peak_rss_bytes_total"] \
            and ext["wall_seconds_to_exit"] >= fc["wall_seconds"] - 0.0005
    except (TypeError, KeyError):
        c["C7"] = False
    if limits is None:                                     # 承認した上限が読めなければ、どの上限も確かめられない
        within = {k: False for k in MON.LIMIT_KEYS}
    else:
        within = MON.monitor_limits_within(ext, limits, fc if isinstance(fc, dict) else {})
        within["disk"] = within["disk"] and _accept_disk(scopes, monitor_stdout, monitor_stderr, limits)
    c["C8"] = all(v is True for v in within.values())
    return c, within


def accept(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="0045 ③ の独立の検算の外部の受理（決めた規則だけで分類する）")
    parser.add_argument("--repo", type=Path, required=True, help="走らせた clone（手元の attempts を含む）")
    parser.add_argument("--record", type=Path, required=True, help="monitor の計測の記録の場所")
    parser.add_argument("--out", type=Path, required=True, help="検算の --out")
    parser.add_argument("--main-input", type=Path, required=True, help="本番の封印の場所")
    parser.add_argument("--analysis-input", type=Path, required=True, help="解析の封印の場所")
    parser.add_argument("--monitor-exit", type=int, required=True, help="monitor の終了の値")
    parser.add_argument("--monitor-stdout", type=Path, required=True, help="monitor の stdout を受けたファイル（大きさだけ）")
    parser.add_argument("--monitor-stderr", type=Path, required=True, help="monitor の stderr を受けたファイル（大きさだけ）")
    parser.add_argument("--dest", type=Path, required=True, help="受理の記録を書く場所（まだない場所）")
    args = parser.parse_args(argv)
    separate = write_target_problems(args.dest, [args.main_input, args.analysis_input, args.out, args.record], "--dest")
    if separate:                                           # 受理の判定と書き込みの前に拒む（何も作らない）
        print(f"受理しない：{separate[0]}", file=sys.stderr)
        return EXIT_REFUSED
    dest = args.dest.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    os.chmod(dest, 0o700)
    acc, files = acceptance(repo=args.repo.resolve(), record=args.record.resolve(), out=args.out.resolve(),
                            main_in=args.main_input, analysis_in=args.analysis_input,       # monitor と同じ道（resolve しない）
                            monitor_exit=args.monitor_exit, monitor_stdout=args.monitor_stdout,
                            monitor_stderr=args.monitor_stderr)
    G.write_exclusive(dest / "acceptance.json", acc)
    for name, data in files.items():
        G.write_exclusive(dest / "records_for_main" / name, data)
    print(json.dumps({"outcome_class": acc["outcome_class"], "accepted": acc["accepted"]}, ensure_ascii=False))
    return 0


# ---- 口 --------------------------------------------------------------------------------------------------------

def run(argv: list[str] | None = None, *, ctx: Context | None = None) -> int:
    """終了の値：0 ＝ 完了（不一致 0。--publish では書き出した）、2 ＝ 走らせない（札の前）、3 ＝ 無効（不一致か入力の問題）、
    4 ＝ 失敗、5 ＝ 未確定。標準出力に出すのは、正本で確定した公開の報告だけ。失敗は区分だけ、未確定は状態だけ。"""
    parser = argparse.ArgumentParser(description="実験 0045 ③ の独立の検算（RECHECK_TOOL.md を読むこと）")
    parser.add_argument("--execute", action="store_true", help="独立の GO と承認の記録の後にだけ付ける")
    parser.add_argument("--publish", action="store_true", help="外部の受理の後に、検算の記録の本体を --out に書き出す")
    parser.add_argument("--out", type=Path, required=True, help="作業木の外の、空の場所（--publish ではまだないファイル）")
    parser.add_argument("--main-input", type=Path, help="本番の封印の場所")
    parser.add_argument("--analysis-input", type=Path, help="解析の封印の場所")
    parser.add_argument("--input", type=Path, help="--publish だけ：検算の封印の場所")
    args = parser.parse_args(argv)
    try:
        if args.publish:
            if args.execute or args.main_input is not None or args.analysis_input is not None or args.input is None:
                raise AttemptRefused("--publish には --input だけを付ける（--execute・二つの入力は付けない）")
        elif args.input is not None or args.main_input is None or args.analysis_input is None:
            raise AttemptRefused("検算には --main-input と --analysis-input を必ず付ける（--input は --publish だけ）")
        root = ROOT if ctx is None else ctx.root
        checked = S3.CHECKED_FILES if ctx is None else ctx.checked_files
        _prereg, digest = S3.load_prereg(root / S3.PREREG_REL, checked["preregistration"][1])
        decl, _ = G.load_declaration(root / G.CHECKED_FILES["declaration"][0], checked["declaration"][1])
        G.check_supported(decl)
        fixed = json.loads((root / G.CHECKED_FILES["fixed_before_gate"][0]).read_text(encoding="utf-8"))
        if args.publish:
            ctx = ctx if ctx is not None else Context(git=S3.Git(ROOT))
            print(json.dumps(publish_recheck(args.input, args.out, digest, ctx), ensure_ascii=False))
            return EXIT_DONE
        if not args.execute:
            G.check_files(root, checked)
            print(f"事前登録と照合の対象を確かめた（事前登録の SHA-256 {digest}）。--execute がないので走らせない")
            return EXIT_DONE
        ctx = ctx if ctx is not None else Context(git=S3.Git(ROOT))
        ctx.main_sealed, ctx.analysis_sealed = args.main_input, args.analysis_input
        outcome = run_recheck(decl, fixed, digest, args.out, ctx)
    except (AttemptRefused, DeclarationMismatch, ValueError) as exc:
        print(f"走らせない：{exc}", file=sys.stderr)
        return EXIT_REFUSED
    except BaseException as exc:          # noqa: BLE001 — 札の前の予期しない例外・中断。中身を出さない
        print(f"走らせない（予期しない例外 {type(exc).__name__}）", file=sys.stderr)
        return EXIT_REFUSED
    if outcome.status == "unconfirmed":
        print(json.dumps({"status": "unconfirmed"}, ensure_ascii=False))
    elif outcome.status == "failed":
        print(json.dumps({"status": "failed", "category": outcome.public["category"]}, ensure_ascii=False))
    else:
        print(json.dumps(outcome.public, ensure_ascii=False))
    return outcome.exit_code


def main(argv: list[str] | None = None, *, ctx: Context | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["monitor"]:
        return monitor(argv[1:])
    if argv[:1] == ["accept"]:
        return accept(argv[1:])
    return run(argv, ctx=ctx)


if __name__ == "__main__":
    raise SystemExit(main())
