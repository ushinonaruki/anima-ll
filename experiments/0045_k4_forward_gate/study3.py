"""実験 0045 ③（両方の世界の統合の研究）の段を走らせるコード：容量の試験・盲検の smoke・本番・解析（STUDY3_TOOL.md）。

【この PR では走らせない】③ の道具の PR（ChatGPT さんの許可 2026-12-14）。どの段も、それぞれ別の独立の GO の後に、
承認の記録（approvals/study3_<段>.json）が正本の main にあるときだけ走る。合成の seed の契約テストも別の GO。

固定の設計（fixed_before_gate.json v0.2 の execution_rules・resource_limits・validity_fail_closed）と事前登録
（study3_preregistration.json v0.2）を変えない。関門の道具 gate.py は凍結なので変えず、葉の部品（正本の照合・git・排他の
書き込み・封印・資源の見張り・上限・期限・共有の札の作成・seed の照合）を import して使う。段の名前・札の場所・記録の名前・
承認の記録の照合・worker・公開の報告に結び付いた監督の部分だけを、ここに置く（関門の run_step・_settle・_finish の形のまま）。

- 一度だけ：最初の seed（解析では最初の記録）の前に、正本に共有の札
  refs/heads/claims/0045-k4-study3/<段>/<事前登録の SHA-256> を「ないときだけ」作る。札・結末が手元・main・正本のどこかに
  あれば、出力先・計算機・事前登録の版に依らずに走らない（その段と後の段のもの）
- 段の順：smoke は容量の試験の完了、本番は容量の試験と smoke の完了（全確認 ok）、解析は本番の完了（全確認 ok）を、正本の札と
  main の記録の両方から確かめる
- 測定（容量・smoke・本番）：1 個体ずつ 29 系を走らせ、記録を gzip（無損失）で封印の場所に書き、書いたバイトを読み直して操作の
  確認（OP2〜OP14。現象の量を計算しない盲検の形）を当て、記録を手放す。全個体の後に、記録の組の欠け・重複を確かめる
- 解析：本番の封印の SHA-256 を正本の本番の結末と照らした後に、全 200 個体の確認（現象の量の照合を含む）を先に行い、すべて
  通ったときだけ量・判定・記述を計算する（無効なら量を計算しない）
- 公開：容量は資源の 4 つの量、smoke と本番は確認ごとの ok・fail、解析は確認の ok と結果。失敗は区分だけ。未確定は状態だけ
"""

import argparse
import gzip
import hashlib
import importlib.util
import json
import os
import re
import resource
import signal
import sys
import time
import traceback
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


G = _load("gate_for_0045_study3", HERE / "gate.py")          # 凍結した関門の道具（葉の部品だけを使う）

EXP_REL = G.EXP_REL
APPROVALS_REL, ATTEMPTS_REL = G.APPROVALS_REL, G.ATTEMPTS_REL
ATTEMPTS_DIR = ROOT / ATTEMPTS_REL
PREREG_REL = f"{EXP_REL}/study3_preregistration.json"
PREREG_SHA256 = "9f18939ab9509fb68a80be4bd928caf30ceb26a5229bd7378fe9517e28a6f642"
PREREG_ID = f"{PREREG_REL} v0.2"
CHECKED_FILES = dict(G.CHECKED_FILES) | {"preregistration": (PREREG_REL, PREREG_SHA256)}
TOOL_FILES = (f"{EXP_REL}/study3.py", f"{EXP_REL}/study3_measure.py", f"{EXP_REL}/study3_checks.py",
              f"{EXP_REL}/study3_analysis.py", f"{EXP_REL}/monitor_0045.py", f"{EXP_REL}/run_study3_contract.py",
              f"{EXP_REL}/seed_recheck_0045.py",
              f"{EXP_REL}/gate.py", f"{EXP_REL}/k4.py", "experiments/0042_as2b_rule_weight_transplant/measure.py",
              "experiments/as2b_choice/as2b.py", "experiments/as1_closed_loop/as1.py")
MONITOR_REL = f"{EXP_REL}/monitor_0045.py"
STEPS = ("capacity", "smoke", "main", "analysis")
MEASURE_STEPS = ("capacity", "smoke", "main")
PRIOR = {"capacity": (), "smoke": ("capacity",), "main": ("capacity", "smoke"), "analysis": ("main",)}
WALL_KEY = {"capacity": "capacity_test", "smoke": "smoke", "main": "main_measurement", "analysis": "analysis"}
CLAIM_REF_PREFIX = "refs/heads/claims/0045-k4-study3"
CLAIM_REF_FORM = re.compile(rf"^{re.escape(CLAIM_REF_PREFIX)}/({'|'.join(STEPS)})/[0-9a-f]{{64}}$")
EXPERIMENT = "0045_study3"
CHECK_IDS = ("records",) + tuple(f"OP{i}" for i in range(1, 15))
FAILURE_CATEGORIES = G.FAILURE_CATEGORIES
RESOURCE_KEYS = ("peak_rss_bytes", "peak_rss_bytes_total", "wall_seconds", "sealed_bytes")
CONTRACT_TEST_FILES = (
    "tests/integration/test_as1_contract.py", "tests/integration/test_as2b_contract.py",
    "tests/integration/test_as2b_rule_dependence_0039.py", "tests/integration/test_as2b_weight_extremes_0040.py",
    "tests/integration/test_as2b_rule_weight_direction_0041.py", "tests/integration/test_as2b_rule_weight_transplant_0042.py",
    "tests/integration/test_k4_gate_0045.py", "tests/integration/test_k4_gate_0045_seeds.py",
    "tests/integration/test_k4_study3_0045.py", "tests/integration/test_k4_study3_0045_seeds.py")
CONTRACT_KEYS = {"measurement_commit", "commands", "exit_codes", "summaries", "test_files_sha256", "at"}
SEED_RECHECK_SCOPES = G.SEED_RECHECK_SCOPES
EXIT_DONE, EXIT_REFUSED, EXIT_INVALID, EXIT_FAILED, EXIT_UNCONFIRMED = G.EXIT_DONE, G.EXIT_REFUSED, G.EXIT_INVALID, \
    G.EXIT_FAILED, G.EXIT_UNCONFIRMED
AttemptRefused, DeclarationMismatch, DeadlineExceeded, ResourceLimitExceeded = \
    G.AttemptRefused, G.DeclarationMismatch, G.DeadlineExceeded, G.ResourceLimitExceeded
MIN_STEP_SECONDS = G.MIN_STEP_SECONDS


# ---- 段の値（固定の設計から） --------------------------------------------------------------------------------------

def step_seeds(step: str, fixed: dict) -> range:
    """段の seed（固定の設計の seeds_reserved）。解析は本番の seed の記録を読む。"""
    r = fixed["seeds_reserved"]
    first, last = {"capacity": r["capacity_synthetic"]["study"], "smoke": r["smoke_blind"], "main": r["main"],
                   "analysis": r["main"]}[step]
    seeds = range(first, last + 1)
    if step in ("main", "analysis") and (len(seeds) != fixed["sample"]["individuals"]
                                         or [first, last] != [fixed["sample"]["main_seeds"]["first"],
                                                              fixed["sample"]["main_seeds"]["last"]]):
        raise ValueError("本番の seed の範囲が標本の数と合わない")
    return seeds


def reserved_ranges(fixed: dict) -> dict[str, tuple[int, int]]:
    r = fixed["seeds_reserved"]
    return {"main": tuple(r["main"]), "smoke": tuple(r["smoke_blind"]), "contract": tuple(r["contract_synthetic"]),
            "gate": tuple(r["gate_synthetic"]), "gate_capacity": tuple(r["capacity_synthetic"]["gate"]),
            "capacity": tuple(r["capacity_synthetic"]["study"])}


def forbidden_for(step: str, fixed: dict) -> list[tuple[int, int]]:
    """OP14：その段の seed が重なってはいけない範囲（ほかの予約と使用済み）。範囲どうしが重ならないことも確かめる。"""
    ranges = reserved_ranges(fixed)
    items = sorted(ranges.values())
    if any(a[1] >= b[0] for a, b in zip(items, items[1:])):
        raise ValueError("seed の予約の範囲どうしが重なる")
    own = "main" if step == "analysis" else step
    return [v for k, v in sorted(ranges.items()) if k != own]


def limits_for(step: str, fixed: dict) -> "G.Limits":
    """固定の設計の resource_limits（全プロセスの和 4 GiB・各 2 GiB・記録 1 GB・段ごとの時間）。"""
    r = fixed["resource_limits"]
    return G.Limits(rss_per_process=int(r["memory_per_process_gib"] * 1024 ** 3),
                    rss_total=int(r["memory_total_all_processes_gib"] * 1024 ** 3),
                    disk_bytes=int(r["disk_raw_and_outputs_gb"] * 1000 ** 3),
                    wall_seconds=float(r["wall_time_minutes"][WALL_KEY[step]] * 60))


def individual_name(seed: int) -> str:
    return f"individual_{seed}.json.gz"


def record_bytes(meta: dict, raw: dict) -> bytes:
    """1 個体の封印する記録（{"meta", "run"} の JSON を gzip で無損失に縮める。時刻を入れない）。"""
    text = json.dumps({"meta": meta, "run": raw}, ensure_ascii=False, separators=(",", ":"))
    return gzip.compress(text.encode("utf-8"), compresslevel=6, mtime=0)


def read_record(blob: bytes) -> dict:
    return json.loads(gzip.decompress(blob).decode("utf-8"))


def tool_file_hashes(root: Path = ROOT) -> dict[str, str]:
    return {rel: G.sha256_file(root / rel) for rel in TOOL_FILES}


def checked_hashes(checked_files: dict) -> dict[str, str]:
    return {name: digest for name, (_rel, digest) in checked_files.items()}


# ---- git（commit の名だけを ③ のものにする） --------------------------------------------------------------------

@dataclass
class Git(G.Git):
    def commit_files(self, files: dict[str, bytes], parent: str, message: str, timeout: float = 120,
                     time_left: Callable[[], float] | None = None) -> str:
        """関門の Git.commit_files と同じ（作業木に触れない・命令ごとに残りの時間で打ち切る）。commit の名だけが違う。"""
        def limit() -> float:
            if time_left is None:
                return timeout
            left = time_left()
            if left < MIN_STEP_SECONDS:
                raise DeadlineExceeded("結末の commit を作る時間が残っていない")
            return min(timeout, left)

        entries = []
        for name, data in sorted(files.items()):
            blob = self.out("hash-object", "-w", "--stdin", input_bytes=data, timeout=limit())
            entries.append(f"100644 blob {blob}\t{name}\n")
        tree = self.out("mktree", input_bytes="".join(entries).encode("utf-8"), timeout=limit())
        ident = {"GIT_AUTHOR_NAME": "anima-0045-study3", "GIT_AUTHOR_EMAIL": "noreply@anthropic.com",
                 "GIT_COMMITTER_NAME": "anima-0045-study3", "GIT_COMMITTER_EMAIL": "noreply@anthropic.com"}
        return self.out("commit-tree", tree, "-p", parent, "-m", message, env=ident, timeout=limit())


def claim_ref(step: str, digest: str) -> str:
    return f"{CLAIM_REF_PREFIX}/{step}/{digest}"


def claim_name(step: str, digest: str) -> str:
    return f"study3-{step}-claim-{digest}.json"


def attempt_name(step: str, digest: str, status: str) -> str:
    return f"study3-{step}-attempt-{digest}.{status}.json"


def step_record_pattern(step: str) -> re.Pattern:
    """その段の札と結末の記録の名前（事前登録の SHA-256 に依らない）。"""
    return re.compile(rf"^study3-{step}-(claim|attempt)-[0-9a-f]{{64}}")


ATTEMPT_STATUSES = ("completed", "invalid", "failed", "unconfirmed")
ATTEMPT_RECORD_KEYS = {"prereg_id", "prereg_sha256", "step", "status", "recorded_at", "public", "sealed_sha256",
                       "shared_attempt_commit", "final_check"}
FINAL_CHECK_KEYS = set(RESOURCE_KEYS) | {"measured_at"}
LOCAL_ONLY_KEYS = ("shared_attempt_commit", "final_check")


def load_approval(git: Git, step: str, rev: str = "HEAD") -> tuple[dict, str]:
    raw = git.show(rev, f"{APPROVALS_REL}/study3_{step}.json")
    if raw is None:
        raise AttemptRefused(f"承認の記録 {APPROVALS_REL}/study3_{step}.json が HEAD にない（独立の GO の後に正本の main に置く）")
    return json.loads(raw.decode("utf-8")), hashlib.sha256(raw).hexdigest()


def contract_problems(approval: dict, git: Git) -> list[str]:
    """OP1：測定の commit で、決めた契約テスト（AS1・AS2b・0039〜0042・関門・③）がすべて通った記録が承認にあり、テストの
    ファイルの SHA-256 が測定の commit のものと同じ（seed に触れる前に実行して記録する。結果の行は数だけ）。"""
    rec = approval.get("contract_tests")
    if not isinstance(rec, dict) or set(rec) != CONTRACT_KEYS:
        return ["contract_tests（OP1）の欄"]
    problems = []
    commit = approval.get("measurement_commit")
    if rec["measurement_commit"] != commit:
        problems.append("契約テストを走らせた commit が測定の commit と違う")
    codes, summaries = rec["exit_codes"], rec["summaries"]
    if not isinstance(codes, list) or not codes or any(c != 0 for c in codes):
        problems.append("契約テストの終了の値が、すべて 0 ではない")
    if not isinstance(summaries, list) or len(summaries) != len(codes or []) or any(
            not isinstance(s, str) or " passed" not in s or any(w in s for w in (" failed", " error", " skipped"))
            for s in summaries):
        problems.append("契約テストの結果の行が、すべて通ったことを示していない")
    files = rec["test_files_sha256"]
    if not isinstance(files, dict) or set(files) != set(CONTRACT_TEST_FILES):
        problems.append("契約テストのファイルの組が違う")
    elif isinstance(commit, str) and re.fullmatch(r"[0-9a-f]{40}", commit):
        for f, sha in files.items():
            if sha != hashlib.sha256(git.show(commit, f) or b"").hexdigest():
                problems.append(f"{f} の SHA-256 が、測定の commit のものと違う")
    return problems


def check_approval(approval: dict, *, step: str, digest: str, files: dict[str, str], tools: dict[str, str],
                   environment: dict[str, str], seeds: range, git: Git, head: str) -> list[str]:
    """承認の記録を照合し、合わない欄の名前を返す（関門の check_approval の形に、事前登録・monitor・OP1 を足したもの）。"""
    problems = []
    if approval.get("step") != step:
        problems.append("step")
    if approval.get("prereg_id") != PREREG_ID or approval.get("prereg_sha256") != digest:
        problems.append("prereg")
    if not G.GO_URL.match(str(approval.get("go", ""))):
        problems.append("go")
    if approval.get("checked_files") != files:
        problems.append("checked_files")
    if approval.get("tool_files") != tools:
        problems.append("tool_files")
    if approval.get("monitor_sha256") != tools.get(MONITOR_REL):
        problems.append("monitor_sha256")
    commit = str(approval.get("measurement_commit", ""))
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or not git.is_ancestor(commit, head):
        problems.append("measurement_commit")
    else:
        if any(not G.RECORD_PATH.match(p) for p in git.changed_paths(commit, head)):
            problems.append("measurement_commit から HEAD までに、記録のほかの変更がある")
        at_commit = {rel: hashlib.sha256(git.show(commit, rel) or b"").hexdigest() for rel in TOOL_FILES}
        if at_commit != tools:
            problems.append("measurement_commit の道具のファイル")
    if approval.get("environment") != environment or environment.get("system") != "Linux":
        problems.append("environment")
    if approval.get("seeds") != [seeds[0], seeds[-1]]:
        problems.append("seeds")
    if step in MEASURE_STEPS:
        recheck = approval.get("seed_recheck") or {}
        scopes = recheck.get("scopes") if isinstance(recheck.get("scopes"), dict) else {}
        if (recheck.get("use") != step or recheck.get("range") != [seeds[0], seeds[-1]]
                or recheck.get("result") != "no_overlap" or not isinstance(recheck.get("known_non_seed_mentions"), list)
                or not recheck.get("checked_at_commit") or any(not str(scopes.get(s, "")).strip()
                                                               for s in SEED_RECHECK_SCOPES)):
            problems.append("seed_recheck")
    problems += contract_problems(approval, git)
    return problems


def _resources_ok(public: dict, limits: "G.Limits") -> bool:
    return (G._finite_in(public.get("peak_rss_bytes"), limits.rss_per_process)
            and G._finite_in(public.get("peak_rss_bytes_total"), limits.rss_total)
            and public["peak_rss_bytes"] <= public["peak_rss_bytes_total"]
            and G._finite_in(public.get("wall_seconds"), limits.wall_seconds)
            and G._finite_in(public.get("sealed_bytes"), limits.disk_bytes))


def _public_ok(prior: str, public: dict, digest: str, limits: "G.Limits") -> bool:
    base = public.get("prereg_sha256") == digest and public.get("step") == prior and public.get("status") == "completed"
    if prior == "capacity":
        return base and set(public) == {"prereg_sha256", "step", "status", *RESOURCE_KEYS} and _resources_ok(public, limits)
    return base and set(public) == {"prereg_sha256", "step", "status", "checks"} and \
        public["checks"] == {c: "ok" for c in CHECK_IDS}


def verify_prior(git: Git, digest: str, prior: str, approval: dict, fixed: dict) -> tuple[list[str], dict | None]:
    """前の段が正本で完了したことを確かめる（関門の verify_capacity_record を ③ の段に一般化。ファイルの有無だけで通さない）。

    main の結末と札の記録、正本の札の先端、札と結末の commit の親子・木・中身、札の中身（段・状態・事前登録・承認の SHA-256・GO・
    測定の commit・環境・ファイル・道具）、公開の報告（容量は資源が上限の中、smoke と本番は全確認 ok）、push の後の最終の確かめ。
    """
    problems = []
    limits = limits_for(prior, fixed)
    try:
        prior_approval, prior_sha = load_approval(git, prior)
    except AttemptRefused:
        return [f"{prior} の承認の記録がない"], None
    for key in ("measurement_commit", "environment", "prereg_id", "prereg_sha256", "checked_files", "tool_files",
                "monitor_sha256"):
        if prior_approval.get(key) != approval.get(key):
            problems.append(f"{prior} とこの段の承認の {key} が違う")
    if any(git.show("HEAD", f"{ATTEMPTS_REL}/{attempt_name(prior, digest, s)}") is not None
           for s in ATTEMPT_STATUSES if s != "completed"):
        problems.append(f"{prior} に完了のほかの結末がある")
    raw = git.show("HEAD", f"{ATTEMPTS_REL}/{attempt_name(prior, digest, 'completed')}")
    raw_claim = git.show("HEAD", f"{ATTEMPTS_REL}/{claim_name(prior, digest)}")
    if raw is None or raw_claim is None:
        return problems + [f"{prior} の完了の記録か札の記録が HEAD にない"], None
    record = None
    try:
        record = json.loads(raw.decode("utf-8"))
        local_claim = json.loads(raw_claim.decode("utf-8"))
        public = record["public"]
        shared, claim_commit = record["shared_attempt_commit"], local_claim["shared_claim_commit"]
        if not (set(record) == ATTEMPT_RECORD_KEYS and record["step"] == prior and record["status"] == "completed"
                and record["prereg_sha256"] == digest and record["prereg_id"] == PREREG_ID
                and isinstance(record["sealed_sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", record["sealed_sha256"])
                and _public_ok(prior, public, digest, limits)):
            problems.append(f"{prior} の完了の記録の中身")
        final = record["final_check"]
        if not (isinstance(final, dict) and set(final) == FINAL_CHECK_KEYS and final["measured_at"] == "after_push"
                and _resources_ok(final, limits)):
            problems.append(f"{prior} の push の後の最終の確かめ（技術記録）")
        claim_payload = {k: v for k, v in local_claim.items() if k != "shared_claim_commit"}
        want_claim = {"prereg_id": PREREG_ID, "prereg_sha256": digest, "step": prior, "status": "started",
                      "measurement_commit": approval.get("measurement_commit"), "approval_sha256": prior_sha,
                      "go": prior_approval.get("go"), "checked_files": approval.get("checked_files"),
                      "tool_files": approval.get("tool_files"), "environment": approval.get("environment")}
        if any(claim_payload.get(k) != v for k, v in want_claim.items()) or \
                set(claim_payload) != set(want_claim) | {"started_at", "head"}:
            problems.append(f"{prior} の札の中身（段・状態・事前登録・承認・GO・測定の commit・環境・ファイル・道具）")
        approval_then = git.show(str(claim_payload.get("head")), f"{APPROVALS_REL}/study3_{prior}.json")
        if approval_then is None or hashlib.sha256(approval_then).hexdigest() != prior_sha:
            problems.append(f"{prior} を走らせた時の承認の記録が、今の承認の記録と違う")
        tip = git.remote_refs(CLAIM_REF_PREFIX).get(claim_ref(prior, digest))
        if tip != shared:
            problems.append(f"{prior} の正本の札の先端が、記録の結末と違う")
        else:
            parents = git.out("rev-list", "--parents", "-n", "1", shared).split()[1:]
            claim_parents = git.out("rev-list", "--parents", "-n", "1", claim_commit).split()[1:]
            if parents != [claim_commit] or claim_parents != [str(claim_payload.get("head"))]:
                problems.append(f"{prior} の札と結末の commit の親子")
            if git.out("ls-tree", "--name-only", shared).split() != ["attempt.completed.json", "claim.json"] or \
                    git.out("ls-tree", "--name-only", claim_commit).split() != ["claim.json"]:
                problems.append(f"{prior} の札と結末の commit の木")
            blob = git.run("cat-file", "blob", f"{shared}:attempt.completed.json")
            claim_then = git.run("cat-file", "blob", f"{claim_commit}:claim.json")
            claim_now = git.run("cat-file", "blob", f"{shared}:claim.json")
            if blob.returncode != 0 or json.loads(blob.stdout) != {k: v for k, v in record.items()
                                                                     if k not in LOCAL_ONLY_KEYS}:
                problems.append(f"{prior} の正本の結末の中身")
            if claim_then.returncode != 0 or claim_now.stdout != claim_then.stdout or \
                    json.loads(claim_then.stdout) != claim_payload:
                problems.append(f"{prior} の正本の札の中身")
    except (KeyError, TypeError, ValueError, AttributeError, AttemptRefused):
        problems.append(f"{prior} の完了の記録の形")
    return problems, record


# ---- worker（fork した子のプロセス） -------------------------------------------------------------------------------

def load_tools(root: Path):
    """③ の測定・確認・解析の部品を読む。Core（anima_ll）は、その作業木の src から読まれていなければならない（OP2 で照合）。"""
    src = str(root / "src")
    if sys.path[:1] != [src]:
        sys.path.insert(0, src)
    name = "study3_checks_0045"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, root / EXP_REL / "study3_checks.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    checks = sys.modules[name]
    return SimpleNamespace(checks=checks, analysis=checks.AN, measure=checks.M)


def measure_seed(tools, seed: int, plan) -> dict:
    return tools.measure.measure_individual(seed, plan)


def current_identity(root: Path, checked_files: dict) -> dict:
    return {"checked_files": {n: G.sha256_file(root / rel) for n, (rel, _d) in checked_files.items()},
            "tool_files": tool_file_hashes(root), "environment": G.current_environment(), "src": G.src_digest(root)}


def _record_meta(step: str, seed: int, prep_meta: dict) -> dict:
    return {"experiment": EXPERIMENT, "step": step, "seed": seed, "prereg_sha256": prep_meta["prereg_sha256"],
            "checked_files": prep_meta["checked_files"], "tool_files": prep_meta["tool_files"],
            "measurement_commit": prep_meta["measurement_commit"]}


def _children() -> dict:
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    return {"maxrss_kib": children.ru_maxrss, "cpu_seconds": children.ru_utime + children.ru_stime}


def _finish_worker(sealed, failed: dict, extra: dict | None = None) -> None:
    names = [c for c in CHECK_IDS if failed.get(c)]
    sealed.write("worker_result.json", {"status": "invalid" if names else "valid", "failed_checks": names,
                                         "details": {k: failed[k] for k in names}, **(extra or {}),
                                         "children_rusage": _children()})


def measure_worker(step: str, decl: dict, fixed: dict, seeds, sealed, ctx: "Context", prep_meta: dict) -> None:
    """測定の段：1 個体ずつ走らせて封印し、書いたバイトを読み直して確認し、記録を手放す。子のプロセスは作らない。"""
    tools = ctx.load_tools(ctx.root)
    failed: dict[str, list[str]] = defaultdict(list)
    if not G.core_location_ok(ctx.root):
        failed["OP2"].append("Core（anima_ll）がこの作業木の src から読まれていない")
    plan = tools.measure.plan_from(decl, fixed)
    exp = tools.checks.make_expected(plan, step, seeds, forbidden_for(step, fixed), PREREG_SHA256,
                                     checked_hashes(ctx.checked_files), full=False)
    for seed in seeds:
        raw = ctx.measure(tools, seed, plan)
        blob = record_bytes(_record_meta(step, seed, prep_meta), raw)
        del raw
        sealed.write(individual_name(seed), blob)
        del blob
        saved = read_record((sealed.path / individual_name(seed)).read_bytes())     # 書いたバイトから確かめる
        for name, why in tools.checks.check_individual(saved, seed, exp).items():
            failed[name] += [f"{seed}：{w}" for w in why]
        del saved                                          # 記録は個体ごとに手放す（全記録を持ち続けない）
    written = sorted(p.name for p in sealed.path.iterdir() if p.name.startswith("individual_"))
    if written != sorted(individual_name(s) for s in seeds):
        failed["records"].append("封印の個体の記録の組が、段の seed とちょうど同じではない（欠け・重複・余分）")
    if current_identity(ctx.root, ctx.checked_files) != prep_meta["identity"]:
        failed["OP2"].append("走らせている間に、照合したファイル・道具・環境・src が変わった")
    _finish_worker(sealed, failed)


def analysis_worker(step: str, decl: dict, fixed: dict, seeds, sealed, ctx: "Context", prep_meta: dict) -> None:
    """解析の段：本番の記録の全個体に確認（現象の量の照合を含む）を先に当て、すべて通ったときだけ量・判定・記述を計算する。"""
    tools = ctx.load_tools(ctx.root)
    source = Path(prep_meta["analysis_input"])
    failed: dict[str, list[str]] = defaultdict(list)
    if not G.core_location_ok(ctx.root):
        failed["OP2"].append("Core（anima_ll）がこの作業木の src から読まれていない")
    plan = tools.measure.plan_from(decl, fixed)
    exp = tools.checks.make_expected(plan, "main", seeds, forbidden_for("main", fixed), PREREG_SHA256,
                                     checked_hashes(ctx.checked_files), full=True)

    def read(seed: int) -> dict:
        path = source / individual_name(seed)
        if path.is_symlink() or not path.is_file():
            raise ValueError("本番の個体の記録が通常のファイルではない")
        return read_record(path.read_bytes())

    for seed in seeds:                                     # 一巡目：確認だけ（量を計算しない）
        try:
            data = read(seed)
        except (OSError, ValueError, EOFError):
            failed["records"].append(f"{seed}：本番の記録を読めない")
            continue
        for name, why in tools.checks.check_individual(data, seed, exp).items():
            failed[name] += [f"{seed}：{w}" for w in why]
        del data
    names = sorted(p.name for p in source.iterdir() if p.name.startswith("individual_"))
    if names != sorted(individual_name(s) for s in seeds):
        failed["records"].append("本番の個体の記録の組が、本番の seed とちょうど同じではない")
    if G.Sealed(source, 0).digest() != prep_meta["main_sealed_sha256"]:
        failed["records"].append("本番の封印の SHA-256 が、正本の本番の結末と違う（読んでいる間に変わった）")
    if current_identity(ctx.root, ctx.checked_files) != prep_meta["identity"]:
        failed["OP2"].append("走らせている間に、照合したファイル・道具・環境・src が変わった")
    if any(failed.values()):
        _finish_worker(sealed, failed)                    # 無効：量を計算しない
        return
    individuals = {}
    for seed in seeds:                                     # 二巡目：全個体の確認が通った後にだけ量を計算する
        individuals[seed] = tools.analysis.individual(read(seed)["run"])
    result = tools.analysis.aggregate(individuals, tools.analysis.load_prereg())
    sealed.write("analysis_result.json", result)
    _finish_worker(sealed, failed, {"result_sha256": sealed.written["analysis_result.json"]})


WORKERS = {"capacity": measure_worker, "smoke": measure_worker, "main": measure_worker, "analysis": analysis_worker}


def _worker_child(step, decl, fixed, seeds, sealed, ctx, prep_meta, log_path: Path) -> None:
    """fork した子の入口（関門と同じ）。標準出力・標準エラーを封印の場所のログに向け、OS の上限を置き、os._exit で抜ける。"""
    code = 4
    try:
        os.setpgid(0, 0)
        sys.dont_write_bytecode = True
        fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.dup2(fd, 1)
        os.dup2(fd, 2)
        os.close(fd)
        sys.stdout = os.fdopen(1, "w", closefd=False)
        sys.stderr = os.fdopen(2, "w", closefd=False)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (sealed.research_limit, sealed.research_limit))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        ctx.workers[step](step, decl, fixed, seeds, sealed, ctx, prep_meta)
        code = 0
    except BaseException as exc:          # noqa: BLE001 — 子の中の例外は、封印した技術の記録にだけ書く
        category = "resource_limit" if isinstance(exc, (ResourceLimitExceeded, MemoryError)) or \
            getattr(exc, "errno", None) == 27 else "exception"
        code = 3 if category == "resource_limit" else 4
        sealed.write_small("worker_failure.json", {"category": category, "error": repr(exc),
                                                    "traceback": traceback.format_exc(limit=12)})
    finally:
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        finally:
            os._exit(code)


@dataclass
class Monitored(G.Monitored):
    remaining_after_kill: int = 0     # 止めた後にも群れに残っていたプロセスの数（止めた数 remnants とは別に数える）


def _stop_group(ctx: "Context", pgid: int) -> int:
    """群れを SIGKILL で止め、少し待って、なお残るプロセスの数を返す（止めた数と、実際に残った数を分ける）。"""
    G._kill_group(pgid)
    for _ in range(50):
        if not ctx.group_pids(pgid):
            return 0
        time.sleep(0.02)
    return len(ctx.group_pids(pgid))


def run_worker_monitored(step, decl, fixed, seeds, sealed, ctx: "Context", prep_meta: dict, limits: "G.Limits",
                         deadline: float) -> Monitored:
    """関門の run_worker_monitored と同じ見張り（群れの RSS の最大と和・封印の大きさ・時間）。上限を超えたら群れを止める。"""
    sys.stdout.flush()
    sys.stderr.flush()
    log_path = sealed.path / "worker_output.log"
    pid = os.fork()
    if pid == 0:
        _worker_child(step, decl, fixed, seeds, sealed, ctx, prep_meta, log_path)
    peak_seen, total_seen, foreign = 0, 0, set()
    try:
        while True:
            done, status, usage = os.wait4(pid, os.WNOHANG)
            if done == pid:
                remnants = ctx.group_pids(pid)
                remaining = _stop_group(ctx, pid) if remnants else 0
                worker_peak = max(usage.ru_maxrss * 1024, peak_seen)
                if os.WIFSIGNALED(status):
                    return Monitored("died", None, os.WTERMSIG(status), worker_peak, total_seen, len(foreign),
                                     len(remnants), remaining_after_kill=remaining)
                return Monitored("finished", os.WEXITSTATUS(status), None, worker_peak, total_seen, len(foreign),
                                 len(remnants), remaining_after_kill=remaining)
            pids, peak, total = ctx.group_memory(pid)
            foreign |= {p for p in pids if p != pid}
            total_now = total + ctx.self_rss()
            peak_seen, total_seen = max(peak_seen, peak), max(total_seen, total_now)
            if ctx.poll_hook is not None:
                ctx.poll_hook()
            reason = ""
            if peak > limits.rss_per_process or ctx.self_peak() > limits.rss_per_process:
                reason = "プロセスの RSS"
            elif total_now > limits.rss_total:
                reason = "全プロセスの RSS の和"
            elif G.dir_bytes(sealed.path) > limits.disk_bytes:
                reason = "封印の記録の大きさ"
            elif ctx.clock() > deadline:
                reason = "時間"
            if reason:
                G._kill_group(pid)
                _, status, usage = os.wait4(pid, 0)
                remaining = _stop_group(ctx, pid)
                return Monitored("killed_limit", None, signal.SIGKILL, max(usage.ru_maxrss * 1024, peak_seen),
                                 total_seen, len(foreign), 0, reason, remaining_after_kill=remaining)
            time.sleep(ctx.poll_seconds)
    except BaseException:
        G._kill_group(pid)
        try:
            os.wait4(pid, 0)
        except ChildProcessError:
            pass
        raise


# ---- 走らせる段（supervisor） -----------------------------------------------------------------------------------

@dataclass
class Context:
    """走らせる段の部品。契約テストは、ここを差し替えて、seed に触れずに論理を確かめる（コマンドの口からは差し替えられない）。"""

    git: Git
    root: Path = ROOT
    attempts_dir: Path = ATTEMPTS_DIR
    checked_files: dict = field(default_factory=lambda: dict(CHECKED_FILES))
    canonical: Callable[[Git], None] = G.canonical_check
    seed_scan: Callable[[Git, int, int], list] = G.scan_seed_mentions
    load_tools: Callable = load_tools
    measure: Callable = measure_seed
    workers: dict = field(default_factory=lambda: dict(WORKERS))
    analysis_input: Path | None = None
    clock: Callable[[], float] = time.monotonic
    poll_seconds: float = G.POLL_SECONDS
    poll_hook: Callable[[], None] | None = None
    group_memory: Callable[[int], tuple[list[int], int, int]] = G.group_memory
    group_pids: Callable[[int], list[int]] = G._proc_group
    self_rss: Callable[[], int] = G.self_rss_bytes
    self_peak: Callable[[], int] = G.self_peak_bytes
    children_peak: Callable[[], int] = G.children_peak_bytes


@dataclass
class Outcome:
    status: str
    public: dict | None
    exit_code: int


def public_report(step: str, digest: str, status: str, *, failed_checks: list[str] | None = None,
                  category: str | None = None, resources: dict | None = None, result: dict | None = None) -> dict:
    """公開する出力だけを組み立てる（固定の設計の execution_rules）。ほかの欄を入れる口はない。

    - 容量：完了なら最大 RSS・時間・記録の大きさだけ（無効は状態だけ）。smoke と本番：確認ごとの ok・fail だけ（現象の量なし）
    - 解析：完了なら確認の ok と結果（固定の設計の reporting_order）、無効なら確認ごとの ok・fail だけ（量を計算しない）
    - 失敗：区分だけ
    """
    out = {"prereg_sha256": digest, "step": step, "status": status}
    if status == "failed":
        if category not in FAILURE_CATEGORIES:
            raise ValueError("失敗の区分")
        return out | {"category": category}
    if status not in ("completed", "invalid"):
        raise ValueError("状態")
    if step == "capacity":
        return out | ({k: resources[k] for k in RESOURCE_KEYS} if status == "completed" else {})
    checks = {c: ("fail" if c in (failed_checks or []) else "ok") for c in CHECK_IDS}
    if status == "completed" and any(v == "fail" for v in checks.values()):
        raise ValueError("完了なのに不成立の確認がある")
    out["checks"] = checks
    if step == "analysis" and status == "completed":
        out["result"] = result
    return out


@dataclass
class Prepared:
    seeds: range
    files: dict
    tools: dict
    environment: dict
    head: str
    approval: dict
    approval_sha256: str
    limits: "G.Limits"
    meta: dict


def prepare(step: str, fixed: dict, digest: str, out_dir: Path, ctx: Context) -> Prepared:
    """札の前のすべての照合。どれかに当たれば AttemptRefused（seed に触れない・札を作らない）。"""
    seeds = step_seeds(step, fixed)
    files = G.check_files(ctx.root, ctx.checked_files)
    if files["preregistration"] != digest:
        raise DeclarationMismatch("渡された事前登録のハッシュが、照合したファイルと違う")
    ctx.canonical(ctx.git)
    head = ctx.git.check_checkout()
    tools = tool_file_hashes(ctx.root)
    environment = G.current_environment()
    approval, approval_sha = load_approval(ctx.git, step)
    problems = check_approval(approval, step=step, digest=digest, files=files, tools=tools, environment=environment,
                              seeds=seeds, git=ctx.git, head=head)
    main_record = None
    for prior in PRIOR[step]:
        found, record = verify_prior(ctx.git, digest, prior, approval, fixed)
        problems += found
        if prior == "main":
            main_record = record
    if problems:
        raise AttemptRefused(f"承認の記録・正本の記録が合わない：{problems}")
    if step in MEASURE_STEPS:
        unknown = G.check_seed_mentions(ctx.seed_scan(ctx.git, seeds[0], seeds[-1]), approval["seed_recheck"])
        if unknown:
            raise AttemptRefused(f"seed の範囲の照合で、承認にない出現がある：{sorted({p for p, _n in unknown})}")
    root, out = ctx.root.resolve(), out_dir.resolve()
    if out == root or root in out.parents:
        raise AttemptRefused("--out は作業木の外に置く")
    if out.exists() and any(out.iterdir()):
        raise AttemptRefused("--out に前のファイルがある")
    analysis_input = None
    if step == "analysis":
        src = ctx.analysis_input
        if src is None or src.is_symlink() or not src.is_dir():
            raise AttemptRefused("--input（本番の封印の場所。実のディレクトリ）がない")
        analysis_input = src.resolve()
        if out == analysis_input or analysis_input in out.parents or out in analysis_input.parents:
            raise AttemptRefused("--out と --input を重ねない")
        if any(p.is_symlink() or not p.is_file() for p in analysis_input.iterdir()):
            raise AttemptRefused("--input に通常のファイルでないものがある")
        if G.Sealed(analysis_input, 0).digest() != main_record["sealed_sha256"]:
            raise AttemptRefused("--input の封印の SHA-256 が、正本の本番の結末と違う")
    blocked = STEPS[STEPS.index(step):]                  # その段と後の段の札・結末があれば走らない
    in_head = ctx.git.out("ls-tree", "--name-only", "HEAD", f"{ATTEMPTS_REL}/").splitlines()
    local = [p.name for p in ctx.attempts_dir.iterdir()] if ctx.attempts_dir.is_dir() else []
    if any(step_record_pattern(s).match(Path(n).name) for s in blocked for n in in_head + local):
        raise AttemptRefused("この段か後の段の札・結末が、手元か main にもうある（事前登録の版に依らない）")
    refs = [r for r in ctx.git.remote_refs("refs/heads/claims") if len(r.split("/")) > 3 and "0045" in r.split("/")[3]]
    if any(not (CLAIM_REF_FORM.match(r) or G.CLAIM_REF_FORM.match(r)) for r in refs):
        raise AttemptRefused("正本に、関門と ③ の道具の形でない 0045 の札がある（独立審査が扱う）")
    if any(r.startswith(f"{CLAIM_REF_PREFIX}/{s}/") for r in refs for s in blocked):
        raise AttemptRefused("この段か後の段の共有の札が正本にもうある（事前登録の版・別の計算機・別の checkout に依らない）")
    stray = ctx.git.stray_files("src", *sorted({str(Path(t).parent) for t in TOOL_FILES}))
    if stray:
        raise AttemptRefused("src か道具の場所に、追跡されないファイルがある（ignored を含む。__pycache__ を除く）")
    ctx.canonical(ctx.git)                               # 札の直前に、正本と main をもう一度照らす
    if ctx.git.check_checkout() != head:
        raise AttemptRefused("照合のあいだに正本の main が動いた")
    identity = {"checked_files": files, "tool_files": tools, "environment": environment, "src": G.src_digest(ctx.root)}
    meta = {"prereg_sha256": digest, "checked_files": files, "tool_files": tools,
            "measurement_commit": approval["measurement_commit"], "identity": identity,
            "analysis_input": None if analysis_input is None else str(analysis_input),
            "main_sealed_sha256": None if main_record is None else main_record["sealed_sha256"]}
    return Prepared(seeds, files, tools, environment, head, approval, approval_sha, limits_for(step, fixed), meta)


def run_step(step: str, decl: dict, fixed: dict, digest: str, out_dir: Path, ctx: Context) -> Outcome:
    """照合 → 共有の札 → 手元の札 → worker（見張り）→ 資源の再確認 → 封印と最終の資源 → 正本への結末 → 手元の記録と公開。"""
    prep = prepare(step, fixed, digest, out_dir, ctx)
    limits = prep.limits
    payload = {"prereg_id": PREREG_ID, "prereg_sha256": digest, "step": step, "status": "started",
               "started_at": G._now(), "measurement_commit": prep.approval["measurement_commit"], "head": prep.head,
               "approval_sha256": prep.approval_sha256, "go": prep.approval["go"], "checked_files": prep.files,
               "tool_files": prep.tools, "environment": prep.environment}
    ref = claim_ref(step, digest)
    claim_commit = ctx.git.commit_files({"claim.json": G._json_bytes(payload)}, prep.head,
                                        f"claim 0045 study3 {step} {digest}")
    state = G._create_shared_claim(ctx, claim_commit, ref)
    if state == "rejected":
        raise AttemptRefused("共有の札を正本に作れなかった（既にあるか、拒まれた）。走らせない")
    if state == "unknown":
        _write_unconfirmed(step, digest, ctx, None, "共有の札の push の成否が分からない。独立審査が正本を照合する。"
                                                    "走らせ直さない", {"claim_commit": claim_commit})
        return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)
    times = sealed = None
    try:                                                   # ここから先は一度だけの試み。結末を一つだけ残す
        times = G.Deadlines.start(ctx.clock(), limits)
        sealed = G.Sealed(out_dir / "sealed", limits.disk_bytes)
        G.write_exclusive(ctx.attempts_dir / claim_name(step, digest), {**payload, "shared_claim_commit": claim_commit})
        sealed.open()
        mon = run_worker_monitored(step, decl, fixed, prep.seeds, sealed, ctx, prep.meta, limits, times.worker)
        log = sealed.path / "worker_output.log"
        if log.exists():
            os.chmod(log, 0o400)
        at_worker_end = G.measured_resources(mon, sealed, ctx, ctx.clock() - times.t0)
        sealed.write_small("supervisor_resources.json", {"monitor": mon.__dict__, "at_worker_end": at_worker_end})
        if mon.status == "killed_limit" or (mon.status == "finished" and mon.exit_code == 3) or \
                G.over_limits(at_worker_end, limits) or ctx.clock() > times.worker:
            return _finish_failed(step, digest, "resource_limit", sealed, ctx, claim_commit, ref, times,
                                  {"monitor": mon.__dict__, "at_worker_end": at_worker_end})
        if mon.status != "finished" or mon.exit_code != 0:
            return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref, times,
                                  {"monitor": mon.__dict__})
        result = json.loads((sealed.path / "worker_result.json").read_text(encoding="utf-8"))
        children = result.get("children_rusage") or {}
        if mon.foreign_pids_seen or mon.remnants or mon.remaining_after_kill or children.get("maxrss_kib", 1) != 0:
            return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref, times,
                                  {"monitor": mon.__dict__, "reason": "研究の本体が想定外の子のプロセスを作った"})
        status = "completed" if result["status"] == "valid" else "invalid"
        return _settle(step, digest, status, result, mon, sealed, ctx, claim_commit, ref, times, limits, at_worker_end)
    except BaseException as exc:          # noqa: BLE001 — 札の後の例外（中断を含む）は失敗として結末を残す
        times = times or G.Deadlines.start(ctx.clock(), limits)
        sealed = sealed or G.Sealed(out_dir / "sealed", limits.disk_bytes)
        return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref, times,
                              {"supervisor_error": repr(exc), "traceback": traceback.format_exc(limit=12)})


def _settle(step, digest, status, result, mon, sealed, ctx, claim_commit, ref, times, limits, at_worker_end) -> Outcome:
    """完了・無効の前の、封印の SHA-256 と資源の最終の確かめ（関門の _settle と同じ）。"""
    try:
        seal = sealed.digest()
    except BaseException as exc:          # noqa: BLE001
        return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref, times,
                              {"reason": "封印の SHA-256 を計算できなかった", "error": repr(exc)})
    resources = G.merge_peaks(at_worker_end, G.measured_resources(mon, sealed, ctx, ctx.clock() - times.t0))
    exceeded = G.over_limits(resources, limits)
    if exceeded or times.end - ctx.clock() < MIN_STEP_SECONDS:
        return _finish_failed(step, digest, "resource_limit", sealed, ctx, claim_commit, ref, times,
                              {"reason": f"封印の後の資源の確かめ（{exceeded or '時間'}）", "before_commit": resources})
    analysis = None
    if step == "analysis" and status == "completed":
        analysis = json.loads((sealed.path / "analysis_result.json").read_text(encoding="utf-8"))
        if G.sha256_file(sealed.path / "analysis_result.json") != result.get("result_sha256"):
            return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref, times,
                                  {"reason": "解析の結果の SHA-256 が worker の記録と違う"})
    public = public_report(step, digest, status, failed_checks=result["failed_checks"], resources=resources,
                           result=analysis)

    def final() -> dict:
        now = G.merge_peaks(resources, G.measured_resources(mon, sealed, ctx, ctx.clock() - times.t0))
        return {**now, "measured_at": "after_push"}

    return _finish(step, digest, status, public, sealed, ctx, claim_commit, ref, times, seal=seal, final=final,
                   limits=limits)


def _finish_failed(step, digest, category, sealed, ctx, claim_commit, ref, times, technical) -> Outcome:
    sealed.write_small("supervisor_failure.json", {"category": category, **technical})
    return _finish(step, digest, "failed", public_report(step, digest, "failed", category=category), sealed, ctx,
                   claim_commit, ref, times)


def _write_unconfirmed(step, digest, ctx, seal, note, extra: dict | None = None) -> None:
    try:
        G.write_exclusive(ctx.attempts_dir / attempt_name(step, digest, "unconfirmed"),
                          {"prereg_id": PREREG_ID, "prereg_sha256": digest, "step": step, "status": "unconfirmed",
                           "recorded_at": G._now(), "sealed_sha256": seal, "note": note, **(extra or {})})
    except BaseException:                 # noqa: BLE001
        pass


def _finish(step, digest, status, public, sealed, ctx, claim_commit, ref, times, *, seal=None,
            final: Callable[[], dict] | None = None, limits=None) -> Outcome:
    """結末を正本の札に、札の commit からの比較と交換で書く（関門の _finish と同じ手順・同じ期限の扱い）。"""
    if status == "failed":
        try:
            seal = sealed.digest() if sealed.path.exists() else None
        except BaseException:             # noqa: BLE001
            seal = None
    elif not (isinstance(seal, str) and final is not None and limits is not None):
        return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref, times,
                              {"reason": "封印の SHA-256 か最終の確かめがないまま、完了・無効を書こうとした"})
    record = {"prereg_id": PREREG_ID, "prereg_sha256": digest, "step": step, "status": status,
              "recorded_at": G._now(), "public": public, "sealed_sha256": seal}
    deadline = times.fail if status == "failed" else times.end

    def left() -> float:
        return deadline - ctx.clock()

    def out_of_time(reason: str) -> Outcome:
        if status != "failed":
            return _finish_failed(step, digest, "resource_limit", sealed, ctx, claim_commit, ref, times,
                                  {"reason": reason})
        _write_unconfirmed(step, digest, ctx, seal, "失敗の結末を書く余裕の時間も過ぎた。走らせ直さない")
        return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)

    if left() < MIN_STEP_SECONDS:
        return out_of_time("結末の確定の期限を過ぎた")
    try:
        claim_blob = ctx.git.out_bytes("cat-file", "blob", f"{claim_commit}:claim.json", timeout=left())
        candidate = ctx.git.commit_files({"claim.json": claim_blob, f"attempt.{status}.json": G._json_bytes(record)},
                                         claim_commit, f"attempt 0045 study3 {step} {digest} {status}", time_left=left)
    except DeadlineExceeded:
        return out_of_time("結末の commit を期限の中で作れなかった")
    except BaseException:                 # noqa: BLE001
        if left() < MIN_STEP_SECONDS:
            return out_of_time("結末の commit を期限の中で作れなかった")
        _write_unconfirmed(step, digest, ctx, seal, "結末の commit を作れなかった。走らせ直さない")
        return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)
    if left() < MIN_STEP_SECONDS:
        return out_of_time("結末の確定の期限を過ぎた")
    try:
        pushed = ctx.git.push_update(candidate, ref, claim_commit, timeout=left())
    except BaseException:                 # noqa: BLE001
        pushed = False
    tip = candidate if pushed else None
    if pushed and left() < 0:
        pushed = False
    elif not pushed:
        try:
            tip = G._remote_tip(ctx.git, ref, timeout=min(G.REMOTE_TIP_TIMEOUT, times.fail - ctx.clock()))
        except BaseException:             # noqa: BLE001
            tip = "unknown"
        if tip == candidate and left() >= 0:
            pushed = True
    if not pushed:
        if tip == claim_commit and status != "failed" and left() < MIN_STEP_SECONDS:
            return out_of_time("結末の確定の期限の中で正本に書けなかった")
        note = (G.UNCONFIRMED_AFTER_PUSH if tip == candidate else
                "正本に結末を書けたか確かめられなかった。独立審査が封印した結果と正本を照合する。走らせ直さない")
        _write_unconfirmed(step, digest, ctx, seal, note, {"shared_attempt_commit": candidate})
        return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)
    local = {**record, "shared_attempt_commit": candidate}
    if status != "failed":
        try:
            check = final()
            exceeded = G.over_limits(check, limits) or ("wall_seconds" if left() < 0 else "")
        except BaseException:             # noqa: BLE001
            check, exceeded = None, "final_check"
        if exceeded:
            _write_unconfirmed(step, digest, ctx, seal, G.UNCONFIRMED_AFTER_PUSH,
                               {"shared_attempt_commit": candidate, "final_check": check, "exceeded": exceeded})
            return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)
        local["final_check"] = check
    try:
        if status != "failed" and left() < 0:
            raise DeadlineExceeded("手元の記録の前に期限を過ぎた")
        G.write_exclusive(ctx.attempts_dir / attempt_name(step, digest, status), local)
        if status != "failed":
            G.write_exclusive(sealed.path.parent / "public_report.json", public)
    except DeadlineExceeded:
        _write_unconfirmed(step, digest, ctx, seal, G.UNCONFIRMED_AFTER_PUSH,
                           {"shared_attempt_commit": candidate, "final_check": local.get("final_check")})
        return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)
    except BaseException:                 # noqa: BLE001
        pass
    code = {"completed": EXIT_DONE, "invalid": EXIT_INVALID, "failed": EXIT_FAILED}[status]
    return Outcome(status, public, code)


def load_prereg(path: Path = ROOT / PREREG_REL, expected_sha256: str | None = PREREG_SHA256) -> tuple[dict, str]:
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        raise DeclarationMismatch(f"事前登録のハッシュ {digest} が、固定した {expected_sha256} と違う")
    return json.loads(raw.decode("utf-8")), digest


def main(argv: list[str] | None = None, *, ctx: Context | None = None) -> int:
    """終了の値：0 ＝ 有効に完走、2 ＝ 走らせない（札の前）、3 ＝ 無効、4 ＝ 失敗、5 ＝ 未確定（関門と同じ）。

    標準出力に出すのは、正本で確定した公開の報告だけ。失敗は区分だけ、未確定は状態だけ。例外の本文・進捗・件数・時間を出さない。
    キーワードの引数は契約テストのためだけ（コマンドの口からは差し替えられない）。
    """
    parser = argparse.ArgumentParser(description="実験 0045 ③ の段（STUDY3_TOOL.md を読むこと）")
    parser.add_argument("--step", choices=STEPS, required=True)
    parser.add_argument("--execute", action="store_true", help="その段の独立の GO と承認の記録の後にだけ付ける")
    parser.add_argument("--out", type=Path, required=True, help="作業木の外の、空の場所")
    parser.add_argument("--input", type=Path, help="解析の段だけ：本番の封印の場所")
    args = parser.parse_args(argv)
    try:
        root = ROOT if ctx is None else ctx.root
        checked = CHECKED_FILES if ctx is None else ctx.checked_files
        _prereg, digest = load_prereg(root / PREREG_REL, checked["preregistration"][1])
        decl, _ = G.load_declaration(root / G.CHECKED_FILES["declaration"][0], checked["declaration"][1])
        G.check_supported(decl)
        if (args.input is not None) != (args.step == "analysis"):
            raise AttemptRefused("--input は解析の段にだけ、必ず付ける")
        if not args.execute:
            G.check_files(root, checked)
            print(f"事前登録と照合の対象を確かめた（事前登録の SHA-256 {digest}）。--execute がないので走らせない")
            return EXIT_DONE
        ctx = ctx if ctx is not None else Context(git=Git(ROOT))
        if args.input is not None:
            ctx.analysis_input = args.input
        fixed = json.loads((root / G.CHECKED_FILES["fixed_before_gate"][0]).read_text(encoding="utf-8"))
        outcome = run_step(args.step, decl, fixed, digest, args.out, ctx)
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


if __name__ == "__main__":
    raise SystemExit(main())
