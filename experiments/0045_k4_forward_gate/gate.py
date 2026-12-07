"""実験 0045：K4 の前方の関門と、その前の容量の確かめを走らせるコード（README §1・§7・§8、`gate_declaration.json` v0.2）。

【この PR では走らせない】#221 の設計の受理は、この道具の受理でも実行の GO でもない。容量の確かめ（--step capacity_check）と
関門（--step gate）は、それぞれ別の独立の GO の後に、承認の記録（approvals/<step>.json）が正本の main にあるときだけ走る。
TOOL.md に、守ること・限界・手順を書いた。要点：

- 正本：origin の取得先と送り先が正本（github.com/ushinonaruki/anima-ll）で、GitHub の API で見た main が origin/main と同じ
  ときだけ走る。照合の対象の五つのファイルの SHA-256、承認の記録（具体的な独立審査の URL・測定の commit・道具・環境・seed の
  範囲とその照合）、HEAD ＝ origin/main・作業木の清さ・測定の commit から HEAD までに記録のほかの変更がないこと、を確かめる
- 一度だけ：最初の seed の前に、正本に共有の札（refs/heads/claims/0045-k4-forward-gate/<段>/<宣言の SHA-256>）を作る。
  作るのは「その ref がないときだけ」の比較と交換（--force-with-lease=<ref>:）で、同じ commit でも既にあれば拒まれる。結末も
  札の commit からの比較と交換で書く。正本の札・main の記録のどちらかがあれば、別の計算機・checkout・--out でも走らない
- 測定は fork した子のプロセス（worker）で行う。worker の標準出力と標準エラーは封印の場所に向け、外に出さない。worker は
  本体ごとに記録を封印の場所に書き、個体ごとに有効性の検査をして記録を手放す（全記録を持ち続けない）
- 資源：親（supervisor）が、worker とその子孫の RSS（VmRSS・VmHWM）、封印の場所の大きさ、時間を 0.05 秒ごとに見張り、上限を
  超えたら worker の群れを止める。worker の中でも、書く前に封印の総量を確かめ、RLIMIT_FSIZE を置く。終わった後に、worker の
  最大 RSS（wait4）・親の最大 RSS・子の最大 RSS・封印の総量・時間をもう一度確かめ、超えていたら完走にしない（Linux に限る）
- 盲検：公開するのは宣言の allowed_outputs だけ。結末は、正本の札に比較と交換で書けたときにだけ公開する。書けなければ
  「未確定」で止まり、合否を出さない（独立審査が扱う。走らせ直さない）。失敗は区分だけを出す
"""

import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import platform
import random
import re
import resource
import signal
import subprocess
import sys
import time
import traceback
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DECLARATION = HERE / "gate_declaration.json"
FIXED = HERE / "fixed_before_gate.json"
EXP_REL = "experiments/0045_k4_forward_gate"
APPROVALS_REL = f"{EXP_REL}/approvals"
ATTEMPTS_REL = f"{EXP_REL}/attempts"
ATTEMPTS_DIR = ROOT / ATTEMPTS_REL

CANONICAL_REPO = "ushinonaruki/anima-ll"
CANONICAL_URLS = (f"https://github.com/{CANONICAL_REPO}", f"https://github.com/{CANONICAL_REPO}.git")
DECLARATION_ID = "experiments/0045_k4_forward_gate/gate_declaration.json v0.2"
CLAIM_REF_PREFIX = "refs/heads/claims/0045-k4-forward-gate"
GO_URL = re.compile(rf"^https://github\.com/{re.escape(CANONICAL_REPO)}/pull/\d+#(pullrequestreview|issuecomment)-\d+$")
RECORD_PATH = re.compile(rf"^{re.escape(EXP_REL)}/(approvals|attempts)/[^/]+\.json$")

DECLARATION_SHA256 = "898394b45ef09458510172b50888a0c570653dfae7325e8e0fa6135c84fc6fbe"
CHECKED_FILES = {   # 名前 → (リポジトリの中の道、固定した SHA-256)
    "declaration": (f"{EXP_REL}/gate_declaration.json", DECLARATION_SHA256),
    "fixed_before_gate": (f"{EXP_REL}/fixed_before_gate.json",
                          "360bbf95bc6435f5baa163bd470bc1ad2f1f7058b91d587467fd6f7eee852bc1"),
    "K4_manifest": (f"{EXP_REL}/neuroarchitecture_k4.yaml",
                    "dc3beaa37455e501e8085e8bf11baf06731540959fc56ff62c531f6a3cead235"),
    "K3_manifest": ("experiments/0012_passive_world/neuroarchitecture.yaml",
                    "b07dd2f8fa906e16279202d8539c5bf1e67d826d8eec9b04a10da8aa99277dfd"),
    "declaration_0038": ("experiments/0038_as2b_forward_gate/gate_declaration.json",
                         "e612efc5e6b084e1712520de64a877e0dd477d737b88695252f4cc234a64e1cb"),
}
TOOL_FILES = (f"{EXP_REL}/gate.py", f"{EXP_REL}/k4.py", "experiments/as2b_choice/as2b.py",
              "experiments/as1_closed_loop/as1.py")
STEPS = ("capacity_check", "gate")
REPORT_KEYS = ("windows", "decided", "tie", "none", "A1_occurred", "A2_occurred")
OUTCOMES = ("A1", "A2", "tie", "none")
CHECK_IDS = ("V1_identity", "V2_body_set", "V3_same_birth_and_pulse0", "V4_birth_prefix", "V5_wiring_and_brain_values",
             "V6_no_nonsource_intent", "V7_receptor_events", "V8_consequence_one_to_one", "V9_ct_e10",
             "V10_windows_reached_and_closed", "V11_nothing_pending_at_end")
FAILURE_CATEGORIES = ("resource_limit", "exception")
POLL_SECONDS = 0.05
FINALIZE_SECONDS_MAX = 120          # 結末の確定（正本への書き込みと手元の記録）に取っておく時間の上限
GIT_PUSH_TIMEOUT = 60


# ---- 例外 ------------------------------------------------------------------------------

class DeclarationMismatch(RuntimeError):
    """照合の対象のファイルのハッシュが、固定した値と違う（札の前。seed に触れない）。"""


class AttemptRefused(RuntimeError):
    """走らせない（札の前。seed に触れない）。"""


class ResourceLimitExceeded(RuntimeError):
    """資源の上限を超えた（失敗の区分 resource_limit）。"""


# ---- 小さな道具 --------------------------------------------------------------------------

def _now() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat()


def _json_bytes(data) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8")


def _normalize(data):
    """JSON に通した形（タプル → 列）。記録どうしの比べはこの形で行う。"""
    return json.loads(json.dumps(data, ensure_ascii=False))


def write_exclusive(path: Path, data, *, mode: int = 0o644) -> str:
    """排他に作って書く（あれば FileExistsError）。上書きしない。書いた中身の SHA-256 を返す。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = data if isinstance(data, bytes) else _json_bytes(data)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(path, mode)
    return hashlib.sha256(raw).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dir_bytes(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) if path.exists() else 0


def current_environment() -> dict[str, str]:
    import yaml
    return {"python": platform.python_version(), "implementation": platform.python_implementation(),
            "machine": platform.machine(), "system": platform.system(), "pyyaml": yaml.__version__}


def tool_file_hashes(root: Path = ROOT) -> dict[str, str]:
    return {rel: sha256_file(root / rel) for rel in TOOL_FILES}


def expected_roles(seed: int) -> dict[str, str]:
    """役の期待値を、AS2b と同じ名前の乱数の流れ（`as2b-roles-{seed}`）から、道具とは別に計算する（検査 3）。"""
    order = ["s1", "s2", "s3"]
    random.Random(f"as2b-roles-{seed}").shuffle(order)
    cue, source1, source2 = order
    return {"cue": cue, "source1": source1, "source2": source2, "result": "s4",
            "cue_receptor": f"receptor.x{cue[1:]}", "result_receptor": "receptor.x4",
            "source1_action": "A1", "source2_action": "A2", "config": "K4"}


# ---- 宣言と照合 --------------------------------------------------------------------------

def check_files(root: Path = ROOT, expected: dict[str, tuple[str, str]] = CHECKED_FILES) -> dict[str, str]:
    """五つのファイルの SHA-256 を照合する。一つでも違えば DeclarationMismatch。"""
    found, problems = {}, []
    for name, (rel, digest) in expected.items():
        actual = sha256_file(root / rel)
        found[name] = actual
        if actual != digest:
            problems.append(f"{name}（{rel}）の SHA-256 が固定した値と違う")
    if problems:
        raise DeclarationMismatch("; ".join(problems))
    return found


def load_declaration(path: Path = DECLARATION, expected_sha256: str | None = DECLARATION_SHA256) -> tuple[dict, str]:
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        raise DeclarationMismatch(f"宣言のハッシュ {digest} が、固定した {expected_sha256} と違う")
    return json.loads(raw.decode("utf-8")), digest


def load_fixed(path: Path = FIXED) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def check_supported(decl: dict) -> None:
    """宣言の中で、この道具が実現する形だけを受ける（それ以外は止める。読み替えない）。"""
    w, b, ev = decl["world"], decl["bodies"], decl["evaluation"]
    problems = []
    if decl.get("version") != "0.2":
        problems.append("version")
    if decl["exit"]["tie_rule"] != "close_window_without_intent":
        problems.append("tie_rule")
    if w["multiplicity"] != "per_reservation" or w["lc3"] is not None or w["delay_L"] != 2:
        problems.append("world")
    if w["rule_c_assignment"] != "both_values_as_separate_bodies":
        problems.append("rule_c_assignment")
    if w["worlds"]["W_C"]["consequence_receptor"] != "cue_receptor" or \
            not w["worlds"]["W_R"]["consequence_receptor"].startswith("receptor.x4"):
        problems.append("worlds")
    if sorted((x["world"], x["rule_c"]) for x in b["per_individual"]) != \
            [("W_C", "A1"), ("W_C", "A2"), ("W_R", "A1"), ("W_R", "A2")]:
        problems.append("bodies.per_individual")
    if (b["plasticity"], b["outlet"], b["respond"], b["interventions"]) != ("on", True, True, "none"):
        problems.append("bodies")
    if decl["roles"]["stream"] != "as2b-roles-{seed}" or decl["roles"]["permuted_units"] != ["s1", "s2", "s3"]:
        problems.append("roles")
    if decl["manifest"]["units"] != ["s1", "s2", "s3", "s4"] or decl["manifest"]["plastic_edges"] != 12:
        problems.append("manifest")
    if not {"q", "body_feasible", "individual_feasible", "pass"} <= set(ev) or "validity" not in decl:
        problems.append("evaluation")
    if problems:
        raise ValueError(f"この道具が実現しない宣言の欄: {problems}")


def step_seeds(step: str, decl: dict, fixed: dict) -> range:
    if step == "gate":
        s = decl["synthetic_seeds"]
        seeds = range(s["first"], s["last"] + 1)
        if len(seeds) != s["count"]:
            raise ValueError("seed の範囲と数が合わない")
        return seeds
    if step == "capacity_check":
        first, last = fixed["seeds_reserved"]["capacity_synthetic"]["gate"]
        return range(first, last + 1)
    raise ValueError(f"段は {STEPS} のどれか（{step}）")


def schedule_of(decl: dict, as2b):
    s = decl["schedule"]
    cp = s["cue_pulses"]
    return as2b.TrialSchedule.periodic(first=cp["first"], spacing=cp["spacing"], count=cp["count"],
                                       offset=s["window_offset_o"], length=s["window_length_W"])


def declared_windows(decl: dict) -> list[tuple[int, int, int]]:
    """宣言の予定から窓 (k, a_k, b_k) を作る（a ＝ c ＋ o、b ＝ c ＋ o ＋ W − 1）。"""
    s = decl["schedule"]
    cp = s["cue_pulses"]
    o, w = s["window_offset_o"], s["window_length_W"]
    return [(k + 1, cp["first"] + cp["spacing"] * k + o, cp["first"] + cp["spacing"] * k + o + w - 1)
            for k in range(cp["count"])]


def declared_cues(decl: dict) -> list[int]:
    cp = decl["schedule"]["cue_pulses"]
    return [cp["first"] + cp["spacing"] * k for k in range(cp["count"])]


def declared_bodies(decl: dict, seeds) -> Counter:
    """宣言の (seed, 世界, 規則 c) の多重集合。各組はちょうど 1 つ。"""
    return Counter((seed, b["world"], b["rule_c"]) for seed in seeds for b in decl["bodies"]["per_individual"])


@dataclass
class Limits:
    rss_per_process: int
    rss_total: int
    disk_bytes: int
    wall_seconds: float

    @classmethod
    def from_declaration(cls, decl: dict) -> "Limits":
        r = decl["resource_limits"]
        return cls(rss_per_process=int(r["memory_per_process_gib"] * 1024 ** 3),
                   rss_total=int(r["memory_total_all_processes_gib"] * 1024 ** 3),
                   disk_bytes=int(r["disk_mb"] * 1000 ** 2), wall_seconds=float(r["wall_time_minutes"] * 60))

    @property
    def finalize_seconds(self) -> float:
        """結末の確定に取っておく時間（30 分なら 120 秒）。測定（worker）はその前に終わらなければならない。"""
        return min(FINALIZE_SECONDS_MAX, 0.1 * self.wall_seconds)


# ---- git：正本・checkout・承認・共有の札 -------------------------------------------------

@dataclass
class Git:
    repo: Path
    remote: str = "origin"
    branch: str = "main"

    def run(self, *args: str, input_bytes: bytes | None = None, env: dict | None = None,
            timeout: float = 120) -> subprocess.CompletedProcess:
        full_env = None if env is None else {**os.environ, **env}
        return subprocess.run(["git", "-C", str(self.repo), *args], input=input_bytes, capture_output=True,
                              timeout=timeout, check=False, env=full_env)

    def out(self, *args: str, **kw) -> str:
        res = self.run(*args, **kw)
        if res.returncode != 0:
            raise AttemptRefused(f"git {' '.join(args[:2])} が失敗した")
        return res.stdout.decode("utf-8").strip()

    def head(self) -> str:
        return self.out("rev-parse", "HEAD")

    def remote_urls(self) -> list[str]:
        fetch = self.out("remote", "get-url", self.remote)
        push = self.out("remote", "get-url", "--push", "--all", self.remote).splitlines()
        return [fetch, *push]

    def check_checkout(self) -> str:
        """origin/main を取り直し、HEAD がそれと同じで、作業木に変更・追跡されないファイルがないことを確かめる。"""
        self.out("fetch", "--quiet", self.remote, f"+refs/heads/{self.branch}:refs/remotes/{self.remote}/{self.branch}")
        head, main = self.head(), self.out("rev-parse", f"{self.remote}/{self.branch}")
        if head != main:
            raise AttemptRefused("HEAD が origin/main と違う（承認の記録を含む正本の main から走らせる）")
        if self.out("status", "--porcelain", "--untracked-files=all"):
            raise AttemptRefused("作業木に変更か追跡されないファイルがある")
        return head

    def check_clean_and_published(self) -> str:
        """作業木に変更がなく、HEAD が正本のどれかの branch に含まれることを確かめて HEAD を返す（契約テストの口）。"""
        self.out("fetch", "--quiet", self.remote, f"+refs/heads/*:refs/remotes/{self.remote}/*", timeout=600)
        if self.out("status", "--porcelain", "--untracked-files=all"):
            raise AttemptRefused("作業木に変更か追跡されないファイルがある")
        head = self.head()
        if not self.out("branch", "-r", "--contains", head):
            raise AttemptRefused("HEAD が正本の branch にない")
        return head

    def show(self, rev: str, rel: str) -> bytes | None:
        res = self.run("show", f"{rev}:{rel}")
        return res.stdout if res.returncode == 0 else None

    def is_ancestor(self, a: str, b: str) -> bool:
        return self.run("merge-base", "--is-ancestor", a, b).returncode == 0

    def changed_paths(self, a: str, b: str) -> list[str]:
        return [p for p in self.out("diff", "--name-only", a, b).splitlines() if p]

    def remote_refs(self, prefix: str) -> dict[str, str]:
        res = self.run("ls-remote", self.remote, f"{prefix}*", f"{prefix}/*")
        if res.returncode != 0:
            raise AttemptRefused("正本の札の一覧を読めない")
        refs = {}
        for line in res.stdout.decode("utf-8").splitlines():
            sha, ref = line.split("\t", 1)
            refs[ref] = sha
        return refs

    def commit_files(self, files: dict[str, bytes], parent: str, message: str) -> str:
        """作業木に触れずに、files だけを持つ木の commit を作る（親は parent）。"""
        entries = []
        for name, data in sorted(files.items()):
            blob = self.out("hash-object", "-w", "--stdin", input_bytes=data)
            entries.append(f"100644 blob {blob}\t{name}\n")
        tree = self.out("mktree", input_bytes="".join(entries).encode("utf-8"))
        ident = {"GIT_AUTHOR_NAME": "anima-0045-gate", "GIT_AUTHOR_EMAIL": "noreply@anthropic.com",
                 "GIT_COMMITTER_NAME": "anima-0045-gate", "GIT_COMMITTER_EMAIL": "noreply@anthropic.com"}
        return self.out("commit-tree", tree, "-p", parent, "-m", message, env=ident)

    def push_create(self, commit: str, ref: str) -> bool:
        """ref がないときだけ作る（比較と交換。期待する値は「ない」）。既にあれば、同じ commit でも拒まれる。"""
        res = self.run("push", "--porcelain", f"--force-with-lease={ref}:", self.remote, f"{commit}:{ref}",
                       timeout=GIT_PUSH_TIMEOUT)
        return res.returncode == 0 and _pushed(res.stdout, ref)

    def push_update(self, commit: str, ref: str, expected: str, timeout: float = GIT_PUSH_TIMEOUT) -> bool:
        """ref が expected のときだけ commit に進める（比較と交換）。"""
        res = self.run("push", "--porcelain", f"--force-with-lease={ref}:{expected}", self.remote, f"{commit}:{ref}",
                       timeout=timeout)
        return res.returncode == 0 and _pushed(res.stdout, ref)


def _pushed(stdout: bytes, ref: str) -> bool:
    """push --porcelain の出力で、その ref が実際に作られた・進んだ（"*" か " "）ことを確かめる（"=" の何もしないを除く）。"""
    for line in stdout.decode("utf-8", "replace").splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and parts[1].endswith(f":{ref}"):
            return parts[0] in ("*", " ", "+")
    return False


def canonical_check(git: Git) -> None:
    """origin の取得先と送り先が正本で、GitHub の API で見た正本の main が origin/main と同じことを確かめる。

    契約テストは、この関数を一時の bare の git に合う形に差し替える（Context の引数。コマンドの口からは差し替えられない）。
    """
    urls = git.remote_urls()
    if any(u not in CANONICAL_URLS for u in urls):
        raise AttemptRefused("origin の取得先か送り先が正本でない")
    git.out("fetch", "--quiet", git.remote, f"+refs/heads/{git.branch}:refs/remotes/{git.remote}/{git.branch}")
    res = subprocess.run(["gh", "api", f"repos/{CANONICAL_REPO}/git/ref/heads/{git.branch}", "--jq", ".object.sha"],
                         capture_output=True, timeout=60, check=False)
    if res.returncode != 0:
        raise AttemptRefused("GitHub の API で正本の main を読めない")
    if res.stdout.decode("utf-8").strip() != git.out("rev-parse", f"{git.remote}/{git.branch}"):
        raise AttemptRefused("GitHub の API の main と origin/main が違う")


def claim_ref(step: str, digest: str) -> str:
    return f"{CLAIM_REF_PREFIX}/{step}/{digest}"


def claim_name(step: str, digest: str) -> str:
    return f"claim-{digest}.json" if step == "gate" else f"capacity-claim-{digest}.json"


def attempt_name(step: str, digest: str, status: str) -> str:
    base = f"attempt-{digest}.{status}.json"
    return base if step == "gate" else f"capacity-{base}"


ATTEMPT_STATUSES = ("completed", "invalid", "failed", "unconfirmed")


def load_approval(git: Git, step: str, rev: str = "HEAD") -> tuple[dict, str]:
    raw = git.show(rev, f"{APPROVALS_REL}/{step}.json")
    if raw is None:
        raise AttemptRefused(f"承認の記録 {APPROVALS_REL}/{step}.json が HEAD にない（独立の GO の後に正本の main に置く）")
    return json.loads(raw.decode("utf-8")), hashlib.sha256(raw).hexdigest()


def check_approval(approval: dict, *, step: str, digest: str, files: dict[str, str], tools: dict[str, str],
                   environment: dict[str, str], seeds: range, git: Git, head: str) -> list[str]:
    """承認の記録を照合し、合わない欄の名前を返す（空なら合う）。

    - go：正本の PR の具体的な審査か意見の URL（形だけの照合。中身は承認の記録の PR を独立審査が確かめて main に入れる）
    - measurement_commit：道具を入れた正本の commit。HEAD の祖先で、そこから HEAD までの変更は承認と試みの記録（JSON）だけ。
      道具のファイルの SHA-256 が、その commit と今の作業木の両方で承認の値と同じ（無関係な後の main の変更を同じ承認にしない）
    - environment：実行環境（Linux に限る）。seeds と seed_recheck：その段の範囲と、照合の用途・時点・根拠
    """
    problems = []
    if approval.get("step") != step:
        problems.append("step")
    if approval.get("declaration_id") != DECLARATION_ID or approval.get("declaration_sha256") != digest:
        problems.append("declaration")
    if not GO_URL.match(str(approval.get("go", ""))):
        problems.append("go")
    if approval.get("checked_files") != files:
        problems.append("checked_files")
    if approval.get("tool_files") != tools:
        problems.append("tool_files")
    commit = str(approval.get("measurement_commit", ""))
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or not git.is_ancestor(commit, head):
        problems.append("measurement_commit")
    else:
        if any(not RECORD_PATH.match(p) for p in git.changed_paths(commit, head)):
            problems.append("measurement_commit から HEAD までに、記録のほかの変更がある")
        at_commit = {rel: hashlib.sha256(git.show(commit, rel) or b"").hexdigest() for rel in TOOL_FILES}
        if at_commit != tools:
            problems.append("measurement_commit の道具のファイル")
    if approval.get("environment") != environment or environment.get("system") != "Linux":
        problems.append("environment")
    if approval.get("seeds") != [seeds[0], seeds[-1]]:
        problems.append("seeds")
    recheck = approval.get("seed_recheck") or {}
    if (recheck.get("use") != step or recheck.get("range") != [seeds[0], seeds[-1]] or recheck.get("result") != "no_overlap"
            or not isinstance(recheck.get("known_non_seed_mentions"), list) or not recheck.get("checked_at_commit")):
        problems.append("seed_recheck")
    return problems


def scan_seed_mentions(git: Git, first: int, last: int) -> list[tuple[str, int]]:
    """正本の全 branch の文書・設定・コードの中の、範囲の数の出現を (道, 数) で返す（実行の前の照合）。"""
    git.out("fetch", "--quiet", git.remote, f"+refs/heads/*:refs/remotes/{git.remote}/*", timeout=600)
    refs = [r for r in git.out("for-each-ref", "--format=%(refname)", f"refs/remotes/{git.remote}").splitlines()
            if r and not r.endswith("/HEAD")]
    pattern = r"\b(" + "|".join(str(n) for n in range(first, last + 1)) + r")\b"
    res = git.run("grep", "-I", "-o", "-E", pattern, *refs, "--", "*.py", "*.json", "*.yaml", "*.yml", "*.md",
                  "*.toml", "*.txt", "*.csv", timeout=900)
    if res.returncode not in (0, 1):
        raise AttemptRefused("seed の範囲の照合を行えない")
    found = set()
    for line in res.stdout.decode("utf-8", "replace").splitlines():
        ref_path, number = line.rsplit(":", 1)
        _ref, path = ref_path.split(":", 1)
        found.add((path, int(number)))
    return sorted(found)


def check_seed_mentions(found: list[tuple[str, int]], recheck: dict) -> list[tuple[str, int]]:
    """承認の known_non_seed_mentions（道と数と理由）にない出現を返す（空なら照合が通る）。"""
    known = {(m["path"], n) for m in recheck.get("known_non_seed_mentions", []) if m.get("reason")
             for n in m.get("numbers", [])}
    return [x for x in found if x not in known]


def verify_capacity_record(git: Git, digest: str, gate_approval: dict, limits: Limits) -> list[str]:
    """関門の前に、容量の確かめが正本で完了し、上限の中だったことを確かめる（ファイルの有無だけで通さない）。"""
    problems = []
    try:
        cap_approval, _ = load_approval(git, "capacity_check")
    except AttemptRefused:
        return ["容量の確かめの承認の記録がない"]
    for key in ("measurement_commit", "environment", "declaration_sha256", "checked_files", "tool_files"):
        if cap_approval.get(key) != gate_approval.get(key):
            problems.append(f"容量の確かめと関門の承認の {key} が違う")
    others = [s for s in ATTEMPT_STATUSES if s != "completed"
              and git.show("HEAD", f"{ATTEMPTS_REL}/{attempt_name('capacity_check', digest, s)}") is not None]
    if others:
        problems.append("容量の確かめに完了のほかの結末がある")
    raw = git.show("HEAD", f"{ATTEMPTS_REL}/{attempt_name('capacity_check', digest, 'completed')}")
    if raw is None:
        return problems + ["容量の確かめの完了の記録が HEAD にない"]
    try:
        record = json.loads(raw.decode("utf-8"))
        public = record["public"]
        shared = record["shared_attempt_commit"]
        ok = (record["step"] == "capacity_check" and record["status"] == "completed"
              and record["declaration_sha256"] == digest and record["declaration_id"] == DECLARATION_ID
              and public["status"] == "completed" and public["step"] == "capacity_check"
              and public["declaration_sha256"] == digest
              and set(public) == {"declaration_sha256", "step", "status", "peak_rss_bytes", "peak_rss_bytes_total",
                                  "wall_seconds", "sealed_bytes"}
              and 0 < public["peak_rss_bytes"] <= limits.rss_per_process
              and 0 < public["peak_rss_bytes_total"] <= limits.rss_total
              and 0 < public["wall_seconds"] <= limits.wall_seconds and 0 < public["sealed_bytes"] <= limits.disk_bytes)
        if not ok:
            problems.append("容量の確かめの完了の記録の中身")
        tip = git.remote_refs(CLAIM_REF_PREFIX).get(claim_ref("capacity_check", digest))
        if tip != shared:
            problems.append("容量の確かめの正本の札の結末が、記録と違う")
        else:
            blob = git.run("cat-file", "blob", f"{shared}:attempt.completed.json")
            claim = git.run("cat-file", "blob", f"{shared}:claim.json")
            if blob.returncode != 0 or json.loads(blob.stdout) != {k: v for k, v in record.items()
                                                                     if k != "shared_attempt_commit"}:
                problems.append("容量の確かめの正本の結末の中身")
            if claim.returncode != 0 or json.loads(claim.stdout).get("measurement_commit") != \
                    gate_approval.get("measurement_commit"):
                problems.append("容量の確かめの札の測定の commit")
    except (KeyError, TypeError, ValueError, AttributeError):
        problems.append("容量の確かめの完了の記録の形")
    return problems


# ---- 本体を走らせる（worker の中） ---------------------------------------------------------

def _load_k4(root: Path = ROOT):
    """K4 の部品を読む。Core（anima_ll）は、その作業木の src から読まれていなければならない（V1 で照合）。"""
    src = str(root / "src")
    if sys.path[:1] != [src]:
        sys.path.insert(0, src)
    spec = importlib.util.spec_from_file_location("k4_for_0045_gate", root / EXP_REL / "k4.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def core_location_ok(root: Path) -> bool:
    import anima_ll
    return (root / "src").resolve() in Path(anima_ll.__file__).resolve().parents


def k3_birth_units(k4, decl: dict, seed: int) -> dict:
    """同じ seed で組み立てた K3（W_C、Pulse 0。進めない）の s1〜s3 の出生の状態（検査 4 の基準）。"""
    schedule = schedule_of(decl, k4.AS2B)
    k3 = k4.build(seed, config="K3", world="W_C", schedule=schedule, delay=decl["world"]["delay_L"], rule_c="A1")
    return _normalize({u: s for u, s in k4.unit_states(k3.app).items() if u in ("s1", "s2", "s3")})


def run_body(k4, decl: dict, seed: int, world: str, rule_c: str, k3_units: dict) -> tuple[dict, dict]:
    """一つの本体を走らせ、(報告の行, 封印する記録) を返す。報告の行には REPORT_KEYS だけを入れる。"""
    schedule = schedule_of(decl, k4.AS2B)
    system = k4.build(seed, config="K4", world=world, schedule=schedule, delay=decl["world"]["delay_L"],
                      rule_c=rule_c, respond=True)
    manifest = k4.runtime_manifest(system.app)
    pulse0 = {"sigma": _normalize(k4.sigma(system)), "weights": k4.connection_weights(system.app, manifest),
              "wiring": k4.wiring_of_manifest(manifest), "brain_values": _normalize(k4.brain_values_of_manifest(manifest))}
    k4.advance_to(system.app, decl["bodies"]["pulses"])
    records = system.decider.records
    outcomes = [r["outcome"] for r in records]
    row = {"windows": len(schedule.windows), "decided": sum(1 for o in outcomes if o in ("A1", "A2")),
           "tie": outcomes.count("tie"), "none": outcomes.count("none"),
           "A1_occurred": "A1" in outcomes, "A2_occurred": "A2" in outcomes}
    record = _normalize({
        "seed": seed, "world": world, "rule_c": rule_c, "roles": system.roles.as_dict(),
        "consequence_receptor": system.world.consequence_receptor, "pulse0": pulse0, "k3_birth_units": k3_units,
        "layer_a": records, "world_final": system.world.export_state(), "receptor_events": k4.receptor_events(system.log),
        "log_intents": k4.log_intents(system.log), "audit": k4.audit(system),
        "reached_windows": len(records), "final_pulse": system.pulse,
    })
    return row, record


# ---- 有効性の検査（宣言の validity。fail-closed） ------------------------------------------

RULE_PATH = ("world", "rule", "rule_c")
DESTINATION_PATH = ("world", "rule", "consequence_receptor")
FORM_ERRORS = (KeyError, TypeError, IndexError, AttributeError, ValueError)


def recount_from_layer_a(layer_a, windows, roles=None) -> tuple[dict, list[str]]:
    """層 A の窓ごとの記録から、報告の行の量を独立に計算し直す。記録の欄どうしの食い違いも挙げる（0038 と同じ形）。"""
    problems = []
    if not isinstance(layer_a, list):
        return {}, ["層 A の記録がない"]
    bounds = {k: (a, b) for k, a, b in windows}
    ids = [r.get("window") if isinstance(r, dict) else None for r in layer_a]
    if Counter(ids) != Counter(list(bounds)):
        problems.append("層 A の窓の番号が、宣言の窓と一致しない（重複・欠落・余分）")
    action_of = None
    if isinstance(roles, dict) and roles.get("source1") and roles.get("source2"):
        action_of = {roles["source1"]: "A1", roles["source2"]: "A2"}
    outcomes = []
    for r in layer_a:
        if not isinstance(r, dict):
            problems.append("層 A に窓の記録でないものがある")
            continue
        k, o, d = r.get("window"), r.get("outcome"), r.get("decision_pulse")
        outcomes.append(o)
        if o not in OUTCOMES:
            problems.append(f"窓 {k}：予期しない結末")
            continue
        inside = k in bounds and isinstance(d, int) and bounds[k][0] <= d <= bounds[k][1]
        if k in bounds and (r.get("open"), r.get("close")) != bounds[k]:
            problems.append(f"窓 {k}：区間が宣言と違う")
        if o in ("A1", "A2"):
            ok = (inside and r.get("action") == o and r.get("winner_unit") is not None
                  and r.get("emit_pulse") == d + 1 and r.get("emitted") is True
                  and (action_of is None or action_of.get(r["winner_unit"]) == o))
        elif o == "tie":
            ok = inside and r.get("winner_unit") is None and r.get("action") is None and r.get("emit_pulse") is None \
                and r.get("emitted") is False
        else:
            ok = all(r.get(x) is None for x in ("winner_unit", "action", "decision_pulse", "emit_pulse")) \
                and r.get("emitted") is False
        if not ok:
            problems.append(f"窓 {k}：結末と記録の欄が合わない")
    counts = {"windows": len(layer_a), "decided": outcomes.count("A1") + outcomes.count("A2"),
              "tie": outcomes.count("tie"), "none": outcomes.count("none"),
              "A1_occurred": "A1" in outcomes, "A2_occurred": "A2" in outcomes}
    return counts, problems


def structural_wiring_problems(wiring: list, brain_values: dict) -> list[str]:
    """設計図の読み込みに依らない形の検査：4 Unit、Receptor の 1 対 1・1.0、相異なる全 12 の組の可塑 w0、全 Unit の intent。"""
    problems = []
    units = ["s1", "s2", "s3", "s4"]
    if [u[0] for u in brain_values.get("units", [])] != units:
        problems.append("Unit の ID と順")
    rows = [tuple(r) for r in wiring]
    receptor = [r for r in rows if r[1].startswith("receptor.")]
    plastic = [r for r in rows if r[5] is True]
    intent = [r for r in rows if r[2] == "intent"]
    if sorted((r[1], r[3], r[4], r[5]) for r in receptor) != \
            [(f"receptor.x{k}", f"s{k}", 1.0, False) for k in range(1, 5)]:
        problems.append("Receptor の投射")
    if sorted((r[1], r[2], r[3], r[4]) for r in plastic) != \
            sorted((a, "main", b, 0.005) for a in units for b in units if a != b):
        problems.append("可塑の 12 本")
    if sorted((r[1], r[3], r[4], r[5]) for r in intent) != [(u, "effector.y1", 1.0, False) for u in units]:
        problems.append("intent の投射")
    if len(rows) != len(receptor) + len(plastic) + len(intent) or len(rows) != 20:
        problems.append("投射の数・ほかの投射")
    return problems


def _sigma_paths(a, b, k4) -> set[tuple]:
    return {tuple(p) for p in k4.sigma_diff(a, b)}


def _check_pulse0(seed: int, bodies: dict, decl: dict, k4) -> list[str]:
    """検査 3：4 本の相互の違いが世界の行き先と規則 c だけで、どの本体も Pulse 0 の絶対の条件を満たす。"""
    problems = []
    ref = bodies.get(("W_C", "A1"))
    if ref is None:
        return [f"{seed}：基準の本体（W_C・A1）がない"]
    roles_want = expected_roles(seed)
    windows = [list(w) for w in declared_windows(decl)]
    cues = declared_cues(decl)
    L = decl["world"]["delay_L"]
    for (world, rule_c), a in sorted(bodies.items()):
        tag = f"{seed}/{world}/{rule_c}"
        roles = a.get("roles")
        if roles != roles_want:
            problems.append(f"{tag}：役が役の流れの期待と違う")
        allowed = set()
        if world != "W_C":
            allowed.add(DESTINATION_PATH)
        if rule_c != "A1":
            allowed.add(RULE_PATH)
        s0 = a["pulse0"]["sigma"]
        if _sigma_paths(ref["pulse0"]["sigma"], s0, k4) != allowed:
            problems.append(f"{tag}：4 本の Pulse 0 の Σ の違いが宣言と違う")
        dest = roles_want["cue_receptor"] if world == "W_C" else roles_want["result_receptor"]
        cue_rows = [[i + 1, "cue", roles_want["cue_receptor"], c, None] for i, c in enumerate(cues)]
        absolute = (
            s0["pulse"] == 0 and s0["drives"] == [] and s0["deltas"] == []
            and s0["interventions"] == {"active": [], "frozen": {}}
            and s0["world"]["rule"] == {"cue_receptor": roles_want["cue_receptor"], "delay": L, "rule_c": rule_c,
                                        "respond": True, "multiplicity": "per_reservation", "consequence_receptor": dest}
            and s0["world"]["pending"] == cue_rows and s0["world"]["reserved"] == cue_rows
            and s0["world"]["intents"] == [] and s0["world"]["cancelled"] == [] and s0["world"]["realized"] == []
            and s0["exit"]["windows"] == windows and s0["exit"]["records"] == []
            and s0["exit"]["action_of"] == {roles_want["source1"]: "A1", roles_want["source2"]: "A2"}
            and a.get("consequence_receptor") == dest)
        if not absolute:
            problems.append(f"{tag}：Pulse 0 の絶対の条件（世界の規則・予定・出口・介入・行き先）")
    return problems


def _check_body(a: dict, row: dict | None, decl: dict, expected_wiring: list, expected_brain_values: dict) -> dict:
    """検査 4〜11 を一つの本体に当てる。返すのは 検査の名 → 合わなかった理由の列。"""
    windows, cues = declared_windows(decl), declared_cues(decl)
    L, final_pulse = decl["world"]["delay_L"], decl["bodies"]["pulses"]
    roles = a.get("roles") or {}
    sources = {roles.get("source1"), roles.get("source2")}
    dest = a.get("consequence_receptor")
    source_receptors = {f"receptor.x{u[1:]}" for u in sources if isinstance(u, str)}
    out: dict[str, list[str]] = {}

    def wf():
        return a["world_final"]

    def v4():
        units0 = a["pulse0"]["sigma"]["units"]
        k3 = a["k3_birth_units"]
        return [] if isinstance(k3, dict) and set(k3) == {"s1", "s2", "s3"} and \
            all(units0[u] == k3[u] for u in ("s1", "s2", "s3")) else ["s1〜s3 の出生の状態が K3 と違う"]

    def v5():
        p = []
        if a["pulse0"]["wiring"] != expected_wiring or a["pulse0"]["brain_values"] != expected_brain_values:
            p.append("配線か脳の値が設計図と違う")
        p += structural_wiring_problems(a["pulse0"]["wiring"], a["pulse0"]["brain_values"])
        if {r[0]: r[4] for r in expected_wiring} != a["pulse0"]["weights"]:
            p.append("Pulse 0 の全投射の重みが設計図の初めの値と違う")
        return p

    def v6():
        bad = any(r[2] not in sources for r in wf()["intents"]) or any(r[1] not in sources for r in a["log_intents"])
        return ["源でない Unit の意図"] if bad else []

    def v7():
        p = []
        events = [tuple(e) for e in a["receptor_events"]]
        derived = [(r[0] + L - 1, dest) for r in wf()["intents"] if r[3] == a.get("rule_c")]
        if sorted(events) != sorted([(c, roles["cue_receptor"]) for c in cues] + derived):
            p.append("感覚の出来事の列が、手がかりと結果の刺激とちょうど一致しない")
        if [e[0] for e in events] != sorted(e[0] for e in events):
            p.append("感覚の出来事の列の順")
        if any(r in source_receptors for _p, r in events):
            p.append("源の Receptor に出来事がある")
        if a.get("world") == "W_C" and any(r == roles.get("result_receptor") for _p, r in events):
            p.append("W_C の x4 に出来事がある")
        return p

    def v8():
        reserved, realized, intents = wf()["reserved"], wf()["realized"], wf()["intents"]
        rids = [r[0] for r in reserved]
        consequences = [r for r in reserved if r[1] == "consequence"]
        want = {r[1]: r[0] for r in intents if r[3] == a.get("rule_c")}
        ok = len(rids) == len(set(rids)) and all(r[1] in ("cue", "consequence") for r in reserved)
        ok = ok and len(consequences) == len(want) and Counter(r[4] for r in consequences) == Counter(list(want))
        ok = ok and all(r[2] == dest and r[3] == want[r[4]] + L - 1 for r in consequences)
        ok = ok and sorted((r[2], r[3]) for r in reserved if r[1] == "cue") == [(roles["cue_receptor"], c) for c in cues]
        by_rid = {r[0]: r for r in reserved}
        realized_rids = [rid for _p, _r, rs, _n in realized for rid in rs]
        ok = ok and all(n == len(rs) for _p, _r, rs, n in realized)
        ok = ok and sorted(realized_rids) == sorted(rids)
        ok = ok and all(by_rid[rid][3] == p and by_rid[rid][2] == rec for p, rec, rs, _n in realized for rid in rs)
        return [] if ok else ["結果の刺激と意図の一対一・予約の ID・時刻・行き先・成立"]

    def v9():
        """CT-E10 を、保存した層 A・層 B・来歴のログの意図の組から独立に照合し直す（audit の真偽だけに頼らない）。"""
        layer_a, intents, log = a["layer_a"], wf()["intents"], a["log_intents"]
        typed = all(isinstance(p, int) and isinstance(d, str) and isinstance(s, str) and isinstance(c, str)
                    for p, d, s, c in intents)
        typed = typed and all(isinstance(p, int) and isinstance(s, str) and isinstance(c, str) and isinstance(d, str)
                              for p, s, c, d in log)
        ids = [d for _p, d, _s, _c in intents]
        emitted = [(r["emit_pulse"], r["winner_unit"], r["action"]) for r in layer_a if r["emitted"] is True]
        carried = [r["window"] for r in layer_a if r["winner_unit"] is not None and r["emitted"] is not True]
        wins = sum(1 for r in layer_a if r["winner_unit"] is not None)
        layer_b = [(p, s, c) for p, _d, s, c in intents]
        ok = (typed and len(ids) == len(set(ids)) and len(set(emitted)) == len(emitted)
              and Counter(emitted) == Counter(layer_b) and len(layer_b) + len(carried) == wins
              and sorted(tuple(x) for x in log) == sorted((p, s, c, d) for p, d, s, c in intents))
        audit = a["audit"]
        ok = ok and audit["ok"] is True and audit["log_matches_world"] is True
        return [] if ok else ["層 A・層 B・来歴のログの意図の照合（CT-E10）"]

    def v10():
        counts, sub = recount_from_layer_a(a["layer_a"], windows, roles)
        if sub or a["reached_windows"] != len(windows) or row is None or \
                set(row) != {"seed", "world", "rule_c", *REPORT_KEYS} or {k: row[k] for k in REPORT_KEYS} != counts:
            return ["窓の到達・閉じ方・報告の行"]
        return []

    def v11():
        w = wf()
        carried = [r["window"] for r in a["layer_a"] if r["winner_unit"] is not None and r["emitted"] is not True]
        ok = (w["pending"] == [] and w["cancelled"] == [] and a["audit"]["carried_over_windows"] == [] and carried == []
              and a["final_pulse"] == final_pulse and windows[-1][2] + L == final_pulse)
        return [] if ok else ["終わりに未処理のもの（明示された空と終端）"]

    for name, fn in (("V4_birth_prefix", v4), ("V5_wiring_and_brain_values", v5), ("V6_no_nonsource_intent", v6),
                     ("V7_receptor_events", v7), ("V8_consequence_one_to_one", v8), ("V9_ct_e10", v9),
                     ("V10_windows_reached_and_closed", v10), ("V11_nothing_pending_at_end", v11)):
        try:
            problems = fn()
        except FORM_ERRORS:                # 形の崩れた・欠けた記録も無効にする
            problems = ["記録の形が崩れている・欄が欠けている"]
        if problems:
            out[name] = problems
    return out


def check_seed(seed: int, rows: list[dict], records: list[dict], decl: dict, k4, *, expected_wiring: list,
               expected_brain_values: dict) -> dict[str, list[str]]:
    """一つの個体の本体（行と記録）に検査 3〜11 を当てる。行と記録は (seed, 世界, 規則 c) の鍵で対応させる（順に依らない）。"""
    failed: dict[str, list[str]] = defaultdict(list)
    key = lambda x: (x.get("seed"), x.get("world"), x.get("rule_c"))   # noqa: E731
    by_key = {key(a): a for a in records if isinstance(a, dict)}
    rows_by_key = {key(r): r for r in rows if isinstance(r, dict)}
    try:
        failed["V3_same_birth_and_pulse0"] += _check_pulse0(
            seed, {(w, c): a for (_s, w, c), a in by_key.items()}, decl, k4)
    except FORM_ERRORS:
        failed["V3_same_birth_and_pulse0"].append(f"{seed}：記録の形が崩れている・欄が欠けている")
    for k, a in sorted(by_key.items(), key=lambda kv: str(kv[0])):
        tag = "/".join(str(x) for x in k)
        for name, problems in _check_body(a, rows_by_key.get(k), decl, expected_wiring, expected_brain_values).items():
            failed[name] += [f"{tag}：{p}" for p in problems]
    return {k: v for k, v in failed.items() if v}


def check_validity(rows: list[dict], records: list[dict], decl: dict, seeds, k4, *,
                   expected_wiring: list, expected_brain_values: dict,
                   identity_problems: list[str] | None = None) -> dict:
    """検査 1〜11（宣言の validity.checks の順）をまとめて当てる（契約テストと、記録を手放さない形の確かめ用）。"""
    failed: dict[str, list[str]] = defaultdict(list)
    failed["V1_identity"] += list(identity_problems or [])
    failed["V2_body_set"] += body_set_problems(rows, records, decl, seeds)
    for seed in seeds:
        sub_rows = [r for r in rows if isinstance(r, dict) and r.get("seed") == seed]
        sub_recs = [a for a in records if isinstance(a, dict) and a.get("seed") == seed]
        for name, problems in check_seed(seed, sub_rows, sub_recs, decl, k4, expected_wiring=expected_wiring,
                                         expected_brain_values=expected_brain_values).items():
            failed[name] += problems
    names = [c for c in CHECK_IDS if failed.get(c)]
    return {"valid": not names, "failed_checks": names, "details": {k: failed[k] for k in names}}


def body_set_problems(rows: list, records: list, decl: dict, seeds) -> list[str]:
    """検査 2：行と記録の (seed, 世界, 規則 c) が、それぞれ宣言の集合とちょうど一致する（順に依らない）。"""
    expected = declared_bodies(decl, seeds)
    key = lambda x: (x.get("seed"), x.get("world"), x.get("rule_c")) if isinstance(x, dict) else None   # noqa: E731
    if Counter(key(r) for r in rows) != expected or Counter(key(a) for a in records) != expected:
        return ["本体の (seed, 世界, 規則 c) が、宣言の集合とちょうど一致しない（重複・欠落・範囲外）"]
    return []


# ---- 評価（宣言の evaluation。関門で有効なときだけ） ------------------------------------------

def body_feasible(row: dict, q: Fraction) -> bool:
    """同じ本体で「決まった窓が q 以上（50 窓で 10 以上）」かつ「A1 と A2 の両方が出た」。"""
    return Fraction(row["decided"], row["windows"]) >= q and row["A1_occurred"] and row["A2_occurred"]


def evaluate(rows: list[dict], decl: dict, seeds) -> dict:
    """同じ seed の 4 本（W_C・W_R × A1・A2）がそろい、すべて本体の条件を満たす個体を数える。分母は宣言の個体の数。"""
    q = Fraction(str(decl["evaluation"]["q"]))
    wanted = sorted((b["world"], b["rule_c"]) for b in decl["bodies"]["per_individual"])
    by_seed: dict[int, list[dict]] = defaultdict(list)
    for r in rows:
        by_seed[r["seed"]].append(r)
    feasible = sum(1 for seed in seeds
                   if sorted((r["world"], r["rule_c"]) for r in by_seed.get(seed, [])) == wanted
                   and all(body_feasible(r, q) for r in by_seed[seed]))
    n = len(seeds)
    short = {"decided_below_q": sum(1 for r in rows if Fraction(r["decided"], r["windows"]) < q),
             "A1_absent": sum(1 for r in rows if not r["A1_occurred"]),
             "A2_absent": sum(1 for r in rows if not r["A2_occurred"])}
    return {"individuals": n, "feasible_individuals": feasible, "pass": 2 * feasible > n, "short_counts": short}


def public_report(step: str, digest: str, status: str, *, evaluation: dict | None = None,
                  failed_checks: list[str] | None = None, category: str | None = None,
                  resources: dict | None = None) -> dict:
    """公開する出力（宣言の allowed_outputs）だけを組み立てる。ほかの欄を入れる口はない。"""
    out = {"declaration_sha256": digest, "step": step, "status": status}
    if status == "failed":
        if category not in FAILURE_CATEGORIES:
            raise ValueError("失敗の区分")
        out["category"] = category
        return out
    if status not in ("completed", "invalid"):
        raise ValueError("状態")
    if step == "capacity_check":
        if status == "completed":
            out.update({k: resources[k] for k in ("peak_rss_bytes", "peak_rss_bytes_total", "wall_seconds",
                                                  "sealed_bytes")})
        return out
    if status == "invalid":
        out["failed_checks"] = [c for c in CHECK_IDS if c in (failed_checks or [])]
        return out
    out.update({"pass": evaluation["pass"], "feasible_individuals": evaluation["feasible_individuals"],
                "short_counts": dict(evaluation["short_counts"])})
    return out


# ---- worker（fork した子のプロセス） ----------------------------------------------------------

@dataclass
class Sealed:
    """作業木の外の封印の場所。ファイルは O_EXCL・0o400 で書き、上書きも削除もしない。書く前に総量の上限を確かめる。"""

    path: Path
    limit: int
    written: dict[str, str] = field(default_factory=dict)

    def open(self) -> "Sealed":
        self.path.mkdir(parents=True, exist_ok=False)
        os.chmod(self.path, 0o700)
        return self

    def write(self, name: str, data) -> None:
        raw = data if isinstance(data, bytes) else _json_bytes(data)
        if dir_bytes(self.path) + len(raw) > self.limit:
            raise ResourceLimitExceeded("封印の記録の上限")
        self.written[name] = write_exclusive(self.path / name, raw, mode=0o400)

    def digest(self) -> str:
        """封印した全ファイルの (名前, SHA-256) の列の SHA-256（数を外に出さずに、改変を後で検出する）。"""
        found = {p.name: sha256_file(p) for p in sorted(self.path.iterdir()) if p.is_file()}
        return hashlib.sha256(json.dumps(sorted(found.items())).encode("utf-8")).hexdigest()


def worker(step: str, decl: dict, seeds, sealed: Sealed, ctx: "Context", expected_identity: dict) -> None:
    """測定の本体：本体を走らせて封印し、個体ごとに検査して記録を手放し、最後に結果を封印に書く。"""
    k4 = ctx.load_k4(ctx.root)
    identity_problems = []
    if not core_location_ok(ctx.root):
        identity_problems.append("Core（anima_ll）がこの作業木の src から読まれていない")
    expected = k4.expected_manifest("K4")
    expected_wiring = k4.wiring_of_manifest(expected)
    expected_values = _normalize(k4.brain_values_of_manifest(expected))
    rows, keys, failed = [], [], defaultdict(list)
    for seed in seeds:
        k3_units = ctx.k3_birth_units(k4, decl, seed)
        seed_rows, seed_records = [], []
        for body in decl["bodies"]["per_individual"]:
            row, record = ctx.run_body(k4, decl, seed, body["world"], body["rule_c"], k3_units)
            sealed.write(f"body_{seed}_{body['world']}_{body['rule_c']}.json", record)
            full = {"seed": seed, "world": body["world"], "rule_c": body["rule_c"], **row}
            seed_rows.append(full)
            seed_records.append(record)
        for name, problems in check_seed(seed, seed_rows, seed_records, decl, k4, expected_wiring=expected_wiring,
                                         expected_brain_values=expected_values).items():
            failed[name] += problems
        rows += seed_rows
        keys += [{"seed": a.get("seed"), "world": a.get("world"), "rule_c": a.get("rule_c")} for a in seed_records]
        del seed_records                                   # 記録は個体ごとに手放す（全記録を持ち続けない）
    now_identity = {"checked_files": {n: sha256_file(ctx.root / rel) for n, (rel, _d) in ctx.checked_files.items()},
                    "tool_files": tool_file_hashes(ctx.root), "environment": current_environment()}
    if now_identity != expected_identity:
        identity_problems.append("走らせている間に、照合したファイル・道具・環境が変わった")
    failed["V1_identity"] += identity_problems
    failed["V2_body_set"] += body_set_problems(rows, keys, decl, seeds)
    names = [c for c in CHECK_IDS if failed.get(c)]
    valid = not names
    evaluation = evaluate(rows, decl, seeds) if (step == "gate" and valid) else None   # 容量の確かめでは評価しない
    sealed.write("worker_result.json", {"status": "valid" if valid else "invalid", "failed_checks": names,
                                         "details": {k: failed[k] for k in names}, "rows": rows,
                                         "evaluation": evaluation})


def _worker_child(step, decl, seeds, sealed: Sealed, ctx, expected_identity, log_path: Path) -> None:
    """fork した子の入口。標準出力・標準エラーを封印の場所のログに向け、OS の上限を置き、終わったら os._exit で抜ける。"""
    code = 4
    try:
        os.setpgid(0, 0)
        fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.dup2(fd, 1)
        os.dup2(fd, 2)
        os.close(fd)
        sys.stdout = os.fdopen(1, "w", closefd=False)
        sys.stderr = os.fdopen(2, "w", closefd=False)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)       # 上限を超える書き込みは OSError（EFBIG）にする
        resource.setrlimit(resource.RLIMIT_FSIZE, (sealed.limit, sealed.limit))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        worker(step, decl, seeds, sealed, ctx, expected_identity)
        code = 0
    except BaseException as exc:          # noqa: BLE001 — 子の中の例外は、封印した技術の記録にだけ書く
        category = "resource_limit" if isinstance(exc, (ResourceLimitExceeded, MemoryError)) or \
            getattr(exc, "errno", None) == 27 else "exception"         # 27 ＝ EFBIG
        code = 3 if category == "resource_limit" else 4
        try:
            sealed.write("worker_failure.json", {"category": category, "error": repr(exc),
                                                  "traceback": traceback.format_exc(limit=12)})
        except BaseException:             # noqa: BLE001
            pass
    finally:
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        finally:
            os._exit(code)


def _proc_group(pgid: int) -> list[int]:
    pids = []
    for entry in os.listdir("/proc"):
        if entry.isdigit():
            try:
                stat = Path(f"/proc/{entry}/stat").read_text()
                fields = stat[stat.rindex(")") + 2:].split()
                if int(fields[2]) == pgid:
                    pids.append(int(entry))
            except (OSError, ValueError, IndexError):
                continue
    return pids


def _status_kib(pid: int, key: str) -> int:
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith(key + ":"):
                return int(line.split()[1])
    except (OSError, ValueError):
        pass
    return 0


def group_memory(pgid: int) -> tuple[int, int]:
    """worker の群れ（同じプロセスグループ）の (各プロセスの VmHWM の最大, VmRSS の和) をバイトで返す。"""
    pids = _proc_group(pgid)
    peak = max((_status_kib(p, "VmHWM") for p in pids), default=0) * 1024
    total = sum(_status_kib(p, "VmRSS") for p in pids) * 1024
    return peak, total


def self_peak_bytes() -> int:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024      # Linux は KiB


def children_peak_bytes() -> int:
    return resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * 1024


@dataclass
class Monitored:
    status: str                       # finished / killed_limit / died
    exit_code: int | None
    signal_number: int | None
    worker_peak: int
    reason: str = ""


def run_worker_monitored(step, decl, seeds, sealed: Sealed, ctx: "Context", expected_identity: dict,
                         limits: Limits, deadline: float) -> Monitored:
    """worker を fork し、群れの RSS・封印の大きさ・時間を見張る。上限を超えたら群れを SIGKILL で止める。"""
    sys.stdout.flush()
    sys.stderr.flush()
    log_path = sealed.path / "worker_output.log"
    pid = os.fork()
    if pid == 0:
        _worker_child(step, decl, seeds, sealed, ctx, expected_identity, log_path)
    peak_seen, reason = 0, ""
    try:
        while True:
            done, status, usage = os.wait4(pid, os.WNOHANG)
            if done == pid:
                worker_peak = max(usage.ru_maxrss * 1024, peak_seen)
                if os.WIFSIGNALED(status):
                    return Monitored("died", None, os.WTERMSIG(status), worker_peak)
                return Monitored("finished", os.WEXITSTATUS(status), None, worker_peak)
            peak, total = group_memory(pid)
            peak_seen = max(peak_seen, peak)
            if ctx.poll_hook is not None:
                ctx.poll_hook()
            if peak > limits.rss_per_process:
                reason = "worker の群れのプロセスの RSS"
            elif total + self_peak_bytes() > limits.rss_total:
                reason = "全プロセスの RSS の和"
            elif dir_bytes(sealed.path) > limits.disk_bytes:
                reason = "封印の記録の大きさ"
            elif ctx.clock() > deadline:
                reason = "時間"
            if reason:
                _kill_group(pid)
                _, status, usage = os.wait4(pid, 0)
                return Monitored("killed_limit", None, signal.SIGKILL, max(usage.ru_maxrss * 1024, peak_seen), reason)
            time.sleep(ctx.poll_seconds)
    except BaseException:
        _kill_group(pid)
        try:
            os.wait4(pid, 0)
        except ChildProcessError:
            pass
        raise


def _kill_group(pgid: int) -> None:
    try:
        os.killpg(pgid, signal.SIGKILL)
    except ProcessLookupError:
        pass


# ---- 走らせる段（supervisor） ------------------------------------------------------------------

@dataclass
class Context:
    """走らせる段の部品。契約テストは、ここを差し替えて、seed に触れずに論理を確かめる（コマンドの口からは差し替えられない）。"""

    git: Git
    root: Path = ROOT
    attempts_dir: Path = ATTEMPTS_DIR
    checked_files: dict = field(default_factory=lambda: dict(CHECKED_FILES))
    canonical: Callable[[Git], None] = canonical_check
    seed_scan: Callable[[Git, int, int], list] = scan_seed_mentions
    load_k4: Callable = _load_k4
    run_body: Callable = run_body
    k3_birth_units: Callable = k3_birth_units
    clock: Callable[[], float] = time.monotonic
    poll_seconds: float = POLL_SECONDS
    poll_hook: Callable[[], None] | None = None


@dataclass
class Outcome:
    status: str                    # completed / invalid / failed / unconfirmed
    public: dict | None
    exit_code: int


EXIT_DONE, EXIT_REFUSED, EXIT_INVALID, EXIT_FAILED, EXIT_UNCONFIRMED = 0, 2, 3, 4, 5


def prepare(step: str, decl: dict, fixed: dict, digest: str, out_dir: Path, ctx: Context) -> dict:
    """札の前のすべての照合。どれかに当たれば AttemptRefused（seed に触れない・札を作らない）。"""
    check_supported(decl)
    seeds = step_seeds(step, decl, fixed)
    files = check_files(ctx.root, ctx.checked_files)
    if files["declaration"] != digest:
        raise DeclarationMismatch("渡された宣言のハッシュが、照合したファイルと違う")
    ctx.canonical(ctx.git)
    head = ctx.git.check_checkout()
    tools = tool_file_hashes(ctx.root)
    environment = current_environment()
    approval, approval_sha = load_approval(ctx.git, step)
    problems = check_approval(approval, step=step, digest=digest, files=files, tools=tools, environment=environment,
                              seeds=seeds, git=ctx.git, head=head)
    limits = Limits.from_declaration(decl)
    if step == "gate":
        problems += verify_capacity_record(ctx.git, digest, approval, limits)
    if problems:
        raise AttemptRefused(f"承認の記録・正本の記録が合わない：{problems}")
    unknown = check_seed_mentions(ctx.seed_scan(ctx.git, seeds[0], seeds[-1]), approval["seed_recheck"])
    if unknown:
        raise AttemptRefused(f"seed の範囲の照合で、承認にない出現がある：{sorted({p for p, _n in unknown})}")
    # 点検：作業木の外の空の出力先、手元・main・正本のどこにも、この段の札と結末がない
    root, out = ctx.root.resolve(), out_dir.resolve()
    if out == root or root in out.parents:
        raise AttemptRefused("--out は作業木の外に置く")
    if out.exists() and any(out.iterdir()):
        raise AttemptRefused("--out に前のファイルがある")
    names = [claim_name(step, digest)] + [attempt_name(step, digest, s) for s in ATTEMPT_STATUSES]
    if any((ctx.attempts_dir / n).exists() or ctx.git.show("HEAD", f"{ATTEMPTS_REL}/{n}") is not None for n in names):
        raise AttemptRefused("この段の札か結末が、手元か main にもうある")
    if any(f"/{step}/{digest}" in ref for ref in ctx.git.remote_refs(CLAIM_REF_PREFIX)):
        raise AttemptRefused("この段の共有の札が正本にもうある（別の計算機・別の checkout でも走らせない）")
    return {"seeds": seeds, "files": files, "tools": tools, "environment": environment, "head": head,
            "approval": approval, "approval_sha256": approval_sha, "limits": limits}


def run_step(step: str, decl: dict, fixed: dict, digest: str, out_dir: Path, ctx: Context) -> Outcome:
    """照合 → 共有の札 → 手元の札 → worker（見張り）→ 資源の再確認 → 正本への結末（比較と交換）→ 手元の記録と公開。"""
    prep = prepare(step, decl, fixed, digest, out_dir, ctx)
    limits: Limits = prep["limits"]
    payload = {"declaration_id": DECLARATION_ID, "declaration_sha256": digest, "step": step, "status": "started",
               "started_at": _now(), "measurement_commit": prep["approval"]["measurement_commit"],
               "head": prep["head"], "approval_sha256": prep["approval_sha256"], "go": prep["approval"]["go"],
               "checked_files": prep["files"], "tool_files": prep["tools"], "environment": prep["environment"]}
    ref = claim_ref(step, digest)
    claim_commit = ctx.git.commit_files({"claim.json": _json_bytes(payload)}, prep["head"],
                                        f"claim 0045 {step} {digest}")
    if not ctx.git.push_create(claim_commit, ref):
        raise AttemptRefused("共有の札を正本に作れなかった（既にあるか、書けない）。走らせない")
    # ここから先は、この段の一度だけの試み。どの経路でも結末を一つだけ残し、例外を外に出さない
    start = ctx.clock()
    sealed = Sealed(out_dir / "sealed", limits.disk_bytes)
    try:
        write_exclusive(ctx.attempts_dir / claim_name(step, digest), {**payload, "shared_claim_commit": claim_commit})
        sealed.open()
        expected_identity = {"checked_files": prep["files"], "tool_files": prep["tools"],
                             "environment": prep["environment"]}
        deadline = start + limits.wall_seconds - limits.finalize_seconds
        mon = run_worker_monitored(step, decl, prep["seeds"], sealed, ctx, expected_identity, limits, deadline)
        elapsed = ctx.clock() - start
        log = sealed.path / "worker_output.log"
        if log.exists():
            os.chmod(log, 0o400)
        resources = {"peak_rss_bytes": max(mon.worker_peak, self_peak_bytes()),
                     "peak_rss_bytes_total": self_peak_bytes() + max(mon.worker_peak, children_peak_bytes()),
                     "wall_seconds": round(elapsed, 3), "sealed_bytes": dir_bytes(sealed.path)}
        over = (resources["peak_rss_bytes"] > limits.rss_per_process
                or resources["peak_rss_bytes_total"] > limits.rss_total
                or resources["sealed_bytes"] > limits.disk_bytes or ctx.clock() > deadline)
        if mon.status == "killed_limit" or (mon.status == "finished" and mon.exit_code == 3) or over:
            return _finish_failed(step, digest, "resource_limit", sealed, ctx, claim_commit, ref,
                                  {"monitor": mon.__dict__, "resources": resources})
        if mon.status != "finished" or mon.exit_code != 0:
            return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref,
                                  {"monitor": mon.__dict__})
        result = json.loads((sealed.path / "worker_result.json").read_text(encoding="utf-8"))
        status = "completed" if result["status"] == "valid" else "invalid"
        if step == "capacity_check":
            public = public_report(step, digest, status, resources=resources)
        else:
            public = public_report(step, digest, status, evaluation=result["evaluation"],
                                   failed_checks=result["failed_checks"])
        return _finish(step, digest, status, public, sealed, ctx, claim_commit, ref)
    except BaseException as exc:          # noqa: BLE001 — 札の後の例外（中断を含む）は失敗として結末を残す
        return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref,
                              {"supervisor_error": repr(exc), "traceback": traceback.format_exc(limit=12)})


def _seal_quietly(sealed: Sealed, name: str, data) -> None:
    try:
        if not sealed.path.exists():
            sealed.open()
        if name not in sealed.written and not (sealed.path / name).exists():
            write_exclusive(sealed.path / name, data, mode=0o400)
    except BaseException:                 # noqa: BLE001
        pass


def _finish_failed(step, digest, category, sealed, ctx, claim_commit, ref, technical) -> Outcome:
    _seal_quietly(sealed, "supervisor_failure.json", {"category": category, **technical})
    return _finish(step, digest, "failed", public_report(step, digest, "failed", category=category), sealed, ctx,
                   claim_commit, ref)


def _finish(step, digest, status, public, sealed, ctx, claim_commit, ref) -> Outcome:
    """結末を正本の札に比較と交換で書き、書けたときだけ手元に記録して公開する。書けなければ「未確定」（合否を出さない）。"""
    try:
        seal = sealed.digest() if sealed.path.exists() else None
    except BaseException:                 # noqa: BLE001
        seal = None
    record = {"declaration_id": DECLARATION_ID, "declaration_sha256": digest, "step": step, "status": status,
              "recorded_at": _now(), "public": public, "sealed_sha256": seal}
    shared = None
    try:
        claim_blob = ctx.git.run("cat-file", "blob", f"{claim_commit}:claim.json").stdout
        candidate = ctx.git.commit_files({"claim.json": claim_blob, f"attempt.{status}.json": _json_bytes(record)},
                                         claim_commit, f"attempt 0045 {step} {digest} {status}")
        if ctx.git.push_update(candidate, ref, claim_commit):
            shared = candidate
    except BaseException:                 # noqa: BLE001
        shared = None
    if shared is None:
        try:
            write_exclusive(ctx.attempts_dir / attempt_name(step, digest, "unconfirmed"),
                            {"declaration_id": DECLARATION_ID, "declaration_sha256": digest, "step": step,
                             "status": "unconfirmed", "recorded_at": _now(), "sealed_sha256": seal,
                             "note": "正本に結末を書けなかった。独立審査が封印した結果から扱う。走らせ直さない"})
        except BaseException:             # noqa: BLE001
            pass
        return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)
    try:
        write_exclusive(ctx.attempts_dir / attempt_name(step, digest, status), {**record, "shared_attempt_commit": shared})
        if status != "failed":
            write_exclusive(sealed.path.parent / "public_report.json", public)
    except BaseException:                 # noqa: BLE001 — 正本の結末が確定しているので、公開は正本の結末に従う
        pass
    code = {"completed": EXIT_DONE, "invalid": EXIT_INVALID, "failed": EXIT_FAILED}[status]
    return Outcome(status, public, code)


def main(argv: list[str] | None = None, *, ctx: Context | None = None,
         declaration: Path = DECLARATION, expected_sha256: str | None = DECLARATION_SHA256) -> int:
    """終了の値：0 ＝ 有効に完走（関門の不合格も 0）、2 ＝ 走らせない（札の前）、3 ＝ 無効、4 ＝ 失敗、5 ＝ 未確定。

    標準出力に出すのは、正本で確定した公開の報告だけ。失敗は区分だけ、未確定は状態だけ。例外の本文・進捗・件数・時間を出さない。
    キーワードの引数は契約テストのためだけ（コマンドの口からは差し替えられない）。
    """
    parser = argparse.ArgumentParser(description="実験 0045 の関門と容量の確かめ（TOOL.md を読むこと）")
    parser.add_argument("--step", choices=STEPS, required=True)
    parser.add_argument("--execute", action="store_true", help="その段の独立の GO と承認の記録の後にだけ付ける")
    parser.add_argument("--out", type=Path, required=True, help="作業木の外の、空の場所")
    args = parser.parse_args(argv)
    try:
        decl, digest = load_declaration(declaration, expected_sha256)
        if not args.execute:
            check_files(ROOT if ctx is None else ctx.root, CHECKED_FILES if ctx is None else ctx.checked_files)
            print(f"宣言と照合の対象を確かめた（宣言の SHA-256 {digest}）。--execute がないので走らせない")
            return EXIT_DONE
        ctx = ctx if ctx is not None else Context(git=Git(ROOT))
        outcome = run_step(args.step, decl, load_fixed(), digest, args.out, ctx)
    except (AttemptRefused, DeclarationMismatch, ValueError) as exc:     # 札の前：seed に触れていない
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
