"""実験 0045：K4 の前方の関門と、その前の容量の確かめを走らせるコード（README §1・§7・§8、`gate_declaration.json` v0.2）。

【この PR では走らせない】#221 の設計の受理は、この道具の受理でも実行の GO でもない。容量の確かめ（--step capacity_check）と
関門（--step gate）は、それぞれ別の独立の GO の後に、承認の記録（approvals/<step>.json）が正本の main にあるときだけ走る。
TOOL.md に、守ること・限界・手順を書いた。要点：

- 正本：origin の取得先と送り先が正本（github.com/ushinonaruki/anima-ll）で、GitHub の API で見た main が origin/main と同じ
  ときだけ走る。照合の対象の五つのファイルの SHA-256、承認の記録（具体的な独立審査の URL・測定の commit・道具・環境・seed の
  範囲とその照合）、HEAD ＝ origin/main・作業木の清さ・測定の commit から HEAD までに記録のほかの変更がないこと、を確かめる
- 一度だけ：最初の seed の前に、正本に共有の札（refs/heads/claims/0045-k4-forward-gate/<段>/<宣言の SHA-256>）を作る。
  作るのは「その ref がないときだけ」の比較と交換（--force-with-lease=<ref>:）。同じ commit の札が既にあると git は何もしない
  （"="）ので、それも拒否として扱う。push の成否が分からなければ、読み直して進まずに一律に未確定で止まる。結末も
  札の commit からの比較と交換で書く。正本の札・main の記録のどちらかがあれば、別の計算機・checkout・--out でも走らない。
  同じ段の札と記録は、宣言の版（SHA-256）に依らずに拒む。この道具の形でない 0045 の札があっても止まる
- 測定は fork した子のプロセス（worker）で行う。worker の標準出力と標準エラーは封印の場所に向け、外に出さない。worker は
  本体ごとに記録を封印の場所に書き、個体ごとに有効性の検査をして記録を手放す（全記録を持ち続けない）
- 資源：親（supervisor）が、worker の群れ（同じプロセスグループ）の各プロセスの VmHWM と VmRSS の和 ＋ 親の VmRSS、封印の場所の
  大きさ、時間を 0.05 秒ごとに見張り、上限を超えたら群れを止める。見張りは 0.05 秒ごとの標本なので、その間だけの超過や短命の子を
  必ずは捉えない。そのため終わりに、kernel の実測の最大（worker の wait4、親と子の getrusage）と、見張りで見た和の最大を合わせて
  もう一度確かめ、超えていれば完走にしない。研究の本体は子のプロセスを作らない（作れば完走にしない。残った群れは止める）。
  worker の中でも、書く前に封印の総量を確かめ、RLIMIT_FSIZE を置く。封印の上限の中に、失敗の小さな記録のための余裕を分けて取る
- 期限：札から数えて上限の時間の中で、測定と結末（完了・無効）の確定まで終える。結末の commit の各 git の命令・push・読み直しは、
  その都度計り直した残りで打ち切る。期限の中で正本に結末を書けなければ完了・無効にしない。失敗の結末だけは、上限の後の小さな
  余裕（60 秒）の中で記録してよい（Linux に限る。cgroup は使わない）。これは各手順の前後の確かめで、全工程の保証ではない
- 封印と最終の資源：完了・無効には封印の SHA-256（逐次に読む）の成功が要る。その後に封印の総量と資源を測り直し（容量の公開の
  資源はこの時点の値）、push の後にも最終の資源と時刻を技術記録（final_check）として測る。超えていれば、正本に結末が残っても
  未確定とし、次の段に使わない（正本の結末は消さない・上書きしない・走らせ直さない）
- 盲検：公開するのは宣言の allowed_outputs だけ。結末は、正本の札に比較と交換で書けたと確かめたときにだけ公開する。札や結末の
  push の成否が分からなければ「未確定」で止まり、合否を出さない（独立審査が正本を照合する。走らせ直さない）。失敗は区分だけを出す
"""

import argparse
import datetime
import hashlib
import importlib.util
import json
import math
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
MIN_STEP_SECONDS = 1.0                # 結末の確定の一つの手順（git の一つの命令）に最低限要る時間


# ---- 例外 ------------------------------------------------------------------------------

class DeclarationMismatch(RuntimeError):
    """照合の対象のファイルのハッシュが、固定した値と違う（札の前。seed に触れない）。"""


class AttemptRefused(RuntimeError):
    """走らせない（札の前。seed に触れない）。"""


class DeadlineExceeded(RuntimeError):
    """結末の確定の絶対の期限の中に、次の手順の時間が残っていない。"""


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


def sha256_stream(path: Path, chunk: int = 1 << 20) -> str:
    """逐次に読んで SHA-256 を計算する（封印の記録を一度にメモリに載せない）。"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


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

    def out_bytes(self, *args: str, **kw) -> bytes:
        res = self.run(*args, **kw)
        if res.returncode != 0:
            raise AttemptRefused(f"git {' '.join(args[:2])} が失敗した")
        return res.stdout

    def out(self, *args: str, **kw) -> str:
        return self.out_bytes(*args, **kw).decode("utf-8").strip()

    def stray_files(self, *paths: str, allowed_parts: tuple[str, ...] = ("__pycache__",)) -> list[str]:
        """追跡されないファイル（ignored を含む）。allowed_parts の名の場所の中は除く（src や道具の隣に置かれたコードを拒む）。"""
        listed = self.out_bytes("ls-files", "--others", "-z", "--", *paths).decode("utf-8")
        return sorted(p for p in listed.split("\0") if p and not any(
            part in allowed_parts or part.endswith(".egg-info") for part in Path(p).parts))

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

    def commit_files(self, files: dict[str, bytes], parent: str, message: str, timeout: float = 120,
                     time_left: Callable[[], float] | None = None) -> str:
        """作業木に触れずに、files だけを持つ木の commit を作る（親は parent）。

        各 git の命令の前に、time_left()（絶対の期限までの残り）を計り直し、その残りで打ち切る（命令の数だけ同じ時間を渡さない）。
        残りが MIN_STEP_SECONDS 未満なら DeadlineExceeded。time_left がなければ、各命令を timeout 秒で打ち切る。
        """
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
        ident = {"GIT_AUTHOR_NAME": "anima-0045-gate", "GIT_AUTHOR_EMAIL": "noreply@anthropic.com",
                 "GIT_COMMITTER_NAME": "anima-0045-gate", "GIT_COMMITTER_EMAIL": "noreply@anthropic.com"}
        return self.out("commit-tree", tree, "-p", parent, "-m", message, env=ident, timeout=limit())

    def push_create(self, commit: str, ref: str) -> str:
        """ref がないときだけ作る（比較と交換。期待する値は「ない」）。戻り値は三つに分ける。

        - created：その ref が新しく作られた（porcelain の "*"、終了の値 0）
        - rejected：明確な拒否か、何もしなかった（"!" の [rejected]・[remote rejected]、"=" の [up to date]）。既に同じ
          commit の札があるときも、git は何もせずに "=" を返すので、拒否として扱う（自分が作ったとはみなさない）
        - unknown：上のどれとも読めない（その ref の行がない、[remote failure] など）。打ち切りの例外は呼ぶ側で unknown とする
        """
        res = self.run("push", "--porcelain", f"--force-with-lease={ref}:", self.remote, f"{commit}:{ref}",
                       timeout=GIT_PUSH_TIMEOUT)
        return _create_status(res, ref)

    def push_update(self, commit: str, ref: str, expected: str, timeout: float = GIT_PUSH_TIMEOUT) -> bool:
        """ref が expected のときだけ commit に進める（比較と交換）。"""
        res = self.run("push", "--porcelain", f"--force-with-lease={ref}:{expected}", self.remote, f"{commit}:{ref}",
                       timeout=timeout)
        return res.returncode == 0 and _pushed(res.stdout, ref)


def _create_status(res: subprocess.CompletedProcess, ref: str) -> str:
    for line in res.stdout.decode("utf-8", "replace").splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[1].endswith(f":{ref}"):
            flag, summary = parts[0], parts[2]
            if flag == "*" and res.returncode == 0:
                return "created"
            if flag == "=" or (flag == "!" and summary.startswith(("[rejected]", "[remote rejected]"))):
                return "rejected"
            return "unknown"
    return "unknown"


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
    scopes = recheck.get("scopes") if isinstance(recheck.get("scopes"), dict) else {}
    if (recheck.get("use") != step or recheck.get("range") != [seeds[0], seeds[-1]] or recheck.get("result") != "no_overlap"
            or not isinstance(recheck.get("known_non_seed_mentions"), list) or not recheck.get("checked_at_commit")
            or any(not str(scopes.get(s, "")).strip() for s in SEED_RECHECK_SCOPES)):
        problems.append("seed_recheck")
    return problems


# 道具の照合（正本の全 branch の先端の文書・設定・コード）は必要だが十分でない。承認の記録には、次の範囲の照合の結果と根拠を
# 書き、独立の GO の審査がそれを確かめる（道具は欄がそろっていることだけを確かめる）
SEED_RECHECK_SCOPES = ("branch_tips", "history", "claims", "ledger", "local_runs")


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


def _finite_in(x, upper) -> bool:
    """真偽値でない有限の数で、0 より大きく upper 以下。"""
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and 0 < x <= upper


CAPACITY_PUBLIC_KEYS = {"declaration_sha256", "step", "status", "peak_rss_bytes", "peak_rss_bytes_total", "wall_seconds",
                        "sealed_bytes"}
ATTEMPT_RECORD_KEYS = {"declaration_id", "declaration_sha256", "step", "status", "recorded_at", "public", "sealed_sha256",
                       "shared_attempt_commit", "final_check"}
FINAL_CHECK_KEYS = {"peak_rss_bytes", "peak_rss_bytes_total", "wall_seconds", "sealed_bytes", "measured_at"}
LOCAL_ONLY_KEYS = ("shared_attempt_commit", "final_check")      # 正本の結末の push の後に、手元の記録にだけ足す欄


def verify_capacity_record(git: Git, digest: str, gate_approval: dict, limits: Limits) -> list[str]:
    """関門の前に、容量の確かめが正本で完了し、上限の中だったことを確かめる（ファイルの有無だけで通さない）。

    main の結末と札の記録、正本の札の先端、札と結末の commit の親子・木・中身、札の中身（段・状態・宣言・承認の SHA-256・GO・
    測定の commit・環境・五つのファイル・道具）、資源の三つの量（真偽値でない有限の数で上限の中）をすべて照合する。
    """
    problems = []
    try:
        cap_approval, cap_approval_sha = load_approval(git, "capacity_check")
    except AttemptRefused:
        return ["容量の確かめの承認の記録がない"]
    for key in ("measurement_commit", "environment", "declaration_id", "declaration_sha256", "checked_files", "tool_files"):
        if cap_approval.get(key) != gate_approval.get(key):
            problems.append(f"容量の確かめと関門の承認の {key} が違う")
    others = [s for s in ATTEMPT_STATUSES if s != "completed"
              and git.show("HEAD", f"{ATTEMPTS_REL}/{attempt_name('capacity_check', digest, s)}") is not None]
    if others:
        problems.append("容量の確かめに完了のほかの結末がある")
    raw = git.show("HEAD", f"{ATTEMPTS_REL}/{attempt_name('capacity_check', digest, 'completed')}")
    raw_claim = git.show("HEAD", f"{ATTEMPTS_REL}/{claim_name('capacity_check', digest)}")
    if raw is None or raw_claim is None:
        return problems + ["容量の確かめの完了の記録か札の記録が HEAD にない"]
    try:
        record = json.loads(raw.decode("utf-8"))
        local_claim = json.loads(raw_claim.decode("utf-8"))
        public = record["public"]
        shared, claim_commit = record["shared_attempt_commit"], local_claim["shared_claim_commit"]
        ok = (set(record) == ATTEMPT_RECORD_KEYS and record["step"] == "capacity_check"
              and record["status"] == "completed" and record["declaration_sha256"] == digest
              and record["declaration_id"] == DECLARATION_ID
              and isinstance(record["sealed_sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", record["sealed_sha256"])
              and set(public) == CAPACITY_PUBLIC_KEYS and public["status"] == "completed"
              and public["step"] == "capacity_check" and public["declaration_sha256"] == digest
              and _finite_in(public["peak_rss_bytes"], limits.rss_per_process)
              and _finite_in(public["peak_rss_bytes_total"], limits.rss_total)
              and public["peak_rss_bytes"] <= public["peak_rss_bytes_total"]
              and _finite_in(public["wall_seconds"], limits.wall_seconds)
              and _finite_in(public["sealed_bytes"], limits.disk_bytes))
        if not ok:
            problems.append("容量の確かめの完了の記録の中身")
        final = record["final_check"]
        if not (isinstance(final, dict) and set(final) == FINAL_CHECK_KEYS and final["measured_at"] == "after_push"
                and _finite_in(final["peak_rss_bytes"], limits.rss_per_process)
                and _finite_in(final["peak_rss_bytes_total"], limits.rss_total)
                and _finite_in(final["wall_seconds"], limits.wall_seconds)
                and _finite_in(final["sealed_bytes"], limits.disk_bytes)
                and final["sealed_bytes"] == public["sealed_bytes"]
                and all(final[k] >= public[k] for k in ("peak_rss_bytes", "peak_rss_bytes_total", "wall_seconds"))):
            problems.append("容量の確かめの push の後の最終の確かめ（技術記録）")
        claim_payload = {k: v for k, v in local_claim.items() if k != "shared_claim_commit"}
        want_claim = {"declaration_id": DECLARATION_ID, "declaration_sha256": digest, "step": "capacity_check",
                      "status": "started", "measurement_commit": gate_approval.get("measurement_commit"),
                      "approval_sha256": cap_approval_sha, "go": cap_approval.get("go"),
                      "checked_files": gate_approval.get("checked_files"), "tool_files": gate_approval.get("tool_files"),
                      "environment": gate_approval.get("environment")}
        if any(claim_payload.get(k) != v for k, v in want_claim.items()) or \
                set(claim_payload) != set(want_claim) | {"started_at", "head"}:
            problems.append("容量の確かめの札の中身（段・状態・宣言・承認・GO・測定の commit・環境・ファイル・道具）")
        approval_then = git.show(str(claim_payload.get("head")), f"{APPROVALS_REL}/capacity_check.json")
        if approval_then is None or hashlib.sha256(approval_then).hexdigest() != cap_approval_sha:
            problems.append("容量の確かめを走らせた時の承認の記録が、今の承認の記録と違う")
        tip = git.remote_refs(CLAIM_REF_PREFIX).get(claim_ref("capacity_check", digest))
        if tip != shared:
            problems.append("容量の確かめの正本の札の先端が、記録の結末と違う")
        else:
            parents = git.out("rev-list", "--parents", "-n", "1", shared).split()[1:]
            claim_parents = git.out("rev-list", "--parents", "-n", "1", claim_commit).split()[1:]
            if parents != [claim_commit] or claim_parents != [str(claim_payload.get("head"))]:
                problems.append("容量の確かめの札と結末の commit の親子")
            if git.out("ls-tree", "--name-only", shared).split() != ["attempt.completed.json", "claim.json"] or \
                    git.out("ls-tree", "--name-only", claim_commit).split() != ["claim.json"]:
                problems.append("容量の確かめの札と結末の commit の木")
            blob = git.run("cat-file", "blob", f"{shared}:attempt.completed.json")
            claim_then = git.run("cat-file", "blob", f"{claim_commit}:claim.json")
            claim_now = git.run("cat-file", "blob", f"{shared}:claim.json")
            if blob.returncode != 0 or json.loads(blob.stdout) != {k: v for k, v in record.items()
                                                                     if k not in LOCAL_ONLY_KEYS}:
                problems.append("容量の確かめの正本の結末の中身")
            if claim_then.returncode != 0 or claim_now.stdout != claim_then.stdout or \
                    json.loads(claim_then.stdout) != claim_payload:
                problems.append("容量の確かめの正本の札の中身")
    except (KeyError, TypeError, ValueError, AttributeError, AttemptRefused):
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


def expected_pulse0_world(decl: dict, roles: dict, world: str, rule_c: str) -> dict:
    """Pulse 0 の世界の状態の期待値（宣言と役の流れから。予約の origin・番号・drain の状態まで）。"""
    cues = declared_cues(decl)
    cue_rows = [[i + 1, "cue", roles["cue_receptor"], c, None] for i, c in enumerate(cues)]
    dest = roles["cue_receptor"] if world == "W_C" else roles["result_receptor"]
    return {"rule": {"cue_receptor": roles["cue_receptor"], "delay": decl["world"]["delay_L"], "rule_c": rule_c,
                     "respond": True, "multiplicity": "per_reservation", "consequence_receptor": dest},
            "pending": cue_rows, "cancelled": [], "reserved": [list(r) for r in cue_rows], "intents": [],
            "realized": [], "last_drained": {}, "next_rid": len(cues)}


def expected_pulse0_exit(decl: dict, roles: dict) -> dict:
    """Pulse 0 の出口（I2 の決定の部品）の状態の期待値（窓・行動の割り当て・位置・予定・報告・層 A がすべて初め）。"""
    return {"windows": [list(w) for w in declared_windows(decl)],
            "action_of": dict(sorted({roles["source1"]: "A1", roles["source2"]: "A2"}.items())),
            "cursor": 0, "pending": None, "reports_pulse": None, "reports": {}, "records": []}


def _check_pulse0(seed: int, bodies: dict, decl: dict, k4) -> list[str]:
    """検査 3：4 本の相互の違いが世界の行き先と規則 c だけで、どの本体も Pulse 0 の絶対の条件を満たす。"""
    problems = []
    ref = bodies.get(("W_C", "A1"))
    if ref is None:
        return [f"{seed}：基準の本体（W_C・A1）がない"]
    roles_want = expected_roles(seed)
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
        absolute = (
            s0["pulse"] == 0 and s0["drives"] == [] and s0["deltas"] == []
            and s0["interventions"] == {"active": [], "frozen": {}}
            and s0["world"] == expected_pulse0_world(decl, roles_want, world, rule_c)
            and s0["exit"] == expected_pulse0_exit(decl, roles_want)
            and a.get("consequence_receptor") == dest)
        if not absolute:
            problems.append(f"{tag}：Pulse 0 の絶対の条件（世界の規則・予定・出口・介入・行き先）")
    return problems


def _check_body(a: dict, row: dict | None, decl: dict, expected_wiring: list, expected_brain_values: dict) -> dict:
    """検査 4〜11 を一つの本体に当てる。返すのは 検査の名 → 合わなかった理由の列。"""
    windows, cues = declared_windows(decl), declared_cues(decl)
    L, final_pulse = decl["world"]["delay_L"], decl["bodies"]["pulses"]
    out: dict[str, list[str]] = {}
    roles = a.get("roles") if isinstance(a, dict) else None
    if not isinstance(a, dict) or not isinstance(roles, dict) or \
            not all(isinstance(roles.get(k), str) for k in ("source1", "source2", "cue_receptor", "result_receptor")):
        return {name: ["記録の形が崩れている・欄が欠けている（役）"] for name in CHECK_IDS[3:]}
    sources = {roles["source1"], roles["source2"]}
    dest = a.get("consequence_receptor")
    source_receptors = {f"receptor.x{u[1:]}" for u in sources}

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
    by_key = {body_key(a): a for a in records if body_key(a) is not None}     # 形の崩れた鍵は検査 2 が無効にする
    rows_by_key = {body_key(r): r for r in rows if body_key(r) is not None}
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


def body_key(x) -> tuple | None:
    """(seed, 世界, 規則 c) の鍵。型が違う・欠ける・ハッシュできない欄なら None（例外にしない）。"""
    if not isinstance(x, dict):
        return None
    seed, world, rule_c = x.get("seed"), x.get("world"), x.get("rule_c")
    if not (isinstance(seed, int) and not isinstance(seed, bool) and isinstance(world, str) and isinstance(rule_c, str)):
        return None
    return seed, world, rule_c


def body_set_problems(rows: list, records: list, decl: dict, seeds) -> list[str]:
    """検査 2：行と記録の (seed, 世界, 規則 c) が、それぞれ宣言の集合とちょうど一致する（順に依らない）。"""
    expected = declared_bodies(decl, seeds)
    if not isinstance(rows, list) or not isinstance(records, list) or \
            Counter(body_key(r) for r in rows) != expected or Counter(body_key(a) for a in records) != expected:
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

FAILURE_RESERVE_BYTES = 1_000_000     # 封印の上限の中に、失敗と見張りの小さな記録のために取っておく分
SMALL_RECORD_MAX_BYTES = 200_000      # 失敗・見張りの小さな記録の一つの上限（長い文字列は切る）
FAILURE_RECORD_SECONDS = 60           # 失敗の結末を記録するためだけに、上限の時間の後に別に取っておく余裕
REMOTE_TIP_TIMEOUT = 20               # 正本の札の先端を読み直す時間の上限（残りの時間でも打ち切る）


def _truncate(data, limit: int = 20_000):
    if isinstance(data, str):
        return data if len(data) <= limit else data[:limit] + "…（切った）"
    if isinstance(data, dict):
        return {k: _truncate(v, limit) for k, v in data.items()}
    if isinstance(data, list):
        return [_truncate(v, limit) for v in data[:200]]
    return data


@dataclass
class Sealed:
    """作業木の外の封印の場所。ファイルは O_EXCL・0o400 で書き、上書きも削除もしない。

    研究の記録（本体・結果）は「上限 − 小さな記録の余裕」の中だけで書く。失敗と見張りの小さな記録は、大きさを抑えたうえで、
    封印の上限の中の余裕で書く（失敗の記録が上限を迂回しない）。
    """

    path: Path
    limit: int
    written: dict[str, str] = field(default_factory=dict)

    @property
    def reserve(self) -> int:
        return min(FAILURE_RESERVE_BYTES, self.limit // 10)

    @property
    def research_limit(self) -> int:
        return self.limit - self.reserve

    def open(self) -> "Sealed":
        self.path.mkdir(parents=True, exist_ok=False)
        os.chmod(self.path, 0o700)
        return self

    def write(self, name: str, data) -> None:
        raw = data if isinstance(data, bytes) else _json_bytes(data)
        if dir_bytes(self.path) + len(raw) > self.research_limit:
            raise ResourceLimitExceeded("封印の記録の上限")
        self.written[name] = write_exclusive(self.path / name, raw, mode=0o400)

    def write_small(self, name: str, data) -> bool:
        """失敗・見張りの小さな記録。大きさを抑え、封印の上限の中でだけ書く。書けなければ偽（例外にしない）。"""
        try:
            raw = _json_bytes(_truncate(data))
            if len(raw) > SMALL_RECORD_MAX_BYTES:
                raw = _json_bytes({"truncated": True, "category": data.get("category") if isinstance(data, dict) else None})
            if not self.path.exists():
                self.open()
            if (self.path / name).exists() or dir_bytes(self.path) + len(raw) > self.limit:
                return False
            self.written[name] = write_exclusive(self.path / name, raw, mode=0o400)
            return True
        except BaseException:             # noqa: BLE001
            return False

    def digest(self) -> str:
        """封印した全ファイルの (名前, SHA-256) の列の SHA-256（数を外に出さずに、改変を後で検出する）。"""
        found = {p.name: sha256_stream(p) for p in sorted(self.path.iterdir()) if p.is_file()}
        return hashlib.sha256(json.dumps(sorted(found.items())).encode("utf-8")).hexdigest()


def src_digest(root: Path) -> str:
    """作業木の src の中身（__pycache__ と .pyc を除く全ファイルの道と SHA-256）の SHA-256。走らせる前と後で比べる。"""
    base = root / "src"
    files = sorted(p for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc")
    return hashlib.sha256(json.dumps([[str(p.relative_to(base)), sha256_file(p)] for p in files]).encode()).hexdigest()


def current_identity(root: Path, checked_files: dict) -> dict:
    return {"checked_files": {n: sha256_file(root / rel) for n, (rel, _d) in checked_files.items()},
            "tool_files": tool_file_hashes(root), "environment": current_environment(), "src": src_digest(root)}


def worker(step: str, decl: dict, seeds, sealed: Sealed, ctx: "Context", expected_identity: dict) -> None:
    """測定の本体：本体を走らせて封印し、個体ごとに検査して記録を手放し、最後に結果を封印に書く。子のプロセスは作らない。"""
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
            seed_rows.append({"seed": seed, "world": body["world"], "rule_c": body["rule_c"], **row})
            seed_records.append(record)
        for name, problems in check_seed(seed, seed_rows, seed_records, decl, k4, expected_wiring=expected_wiring,
                                         expected_brain_values=expected_values).items():
            failed[name] += problems
        rows += seed_rows
        keys += [{"seed": a.get("seed"), "world": a.get("world"), "rule_c": a.get("rule_c")}
                 if isinstance(a, dict) else None for a in seed_records]
        del seed_records                                   # 記録は個体ごとに手放す（全記録を持ち続けない）
    if current_identity(ctx.root, ctx.checked_files) != expected_identity:
        identity_problems.append("走らせている間に、照合したファイル・道具・環境・src が変わった")
    failed["V1_identity"] += identity_problems
    failed["V2_body_set"] += body_set_problems(rows, keys, decl, seeds)
    names = [c for c in CHECK_IDS if failed.get(c)]
    valid = not names
    evaluation = evaluate(rows, decl, seeds) if (step == "gate" and valid) else None   # 容量の確かめでは評価しない
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    sealed.write("worker_result.json", {"status": "valid" if valid else "invalid", "failed_checks": names,
                                         "details": {k: failed[k] for k in names}, "rows": rows,
                                         "evaluation": evaluation,
                                         "children_rusage": {"maxrss_kib": children.ru_maxrss,
                                                             "cpu_seconds": children.ru_utime + children.ru_stime}})


def _worker_child(step, decl, seeds, sealed: Sealed, ctx, expected_identity, log_path: Path) -> None:
    """fork した子の入口。標準出力・標準エラーを封印の場所のログに向け、OS の上限を置き、終わったら os._exit で抜ける。"""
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
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)       # 上限を超える書き込みは OSError（EFBIG）にする
        resource.setrlimit(resource.RLIMIT_FSIZE, (sealed.research_limit, sealed.research_limit))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        worker(step, decl, seeds, sealed, ctx, expected_identity)
        code = 0
    except BaseException as exc:          # noqa: BLE001 — 子の中の例外は、封印した技術の記録にだけ書く
        category = "resource_limit" if isinstance(exc, (ResourceLimitExceeded, MemoryError)) or \
            getattr(exc, "errno", None) == 27 else "exception"         # 27 ＝ EFBIG
        code = 3 if category == "resource_limit" else 4
        sealed.write_small("worker_failure.json", {"category": category, "error": repr(exc),
                                                    "traceback": traceback.format_exc(limit=12)})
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
                if int(fields[2]) == pgid and fields[0] != "Z":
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


def group_memory(pgid: int) -> tuple[list[int], int, int]:
    """worker の群れ（同じプロセスグループ）の (プロセスの番号, 各プロセスの VmHWM の最大, VmRSS の和) をバイトで返す。"""
    pids = _proc_group(pgid)
    peak = max((_status_kib(p, "VmHWM") for p in pids), default=0) * 1024
    total = sum(_status_kib(p, "VmRSS") for p in pids) * 1024
    return pids, peak, total


def self_rss_bytes() -> int:
    return _status_kib(os.getpid(), "VmRSS") * 1024


def self_peak_bytes() -> int:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024      # Linux は KiB


def children_peak_bytes() -> int:
    return resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * 1024


@dataclass
class Monitored:
    status: str                       # finished / killed_limit / died
    exit_code: int | None
    signal_number: int | None
    worker_peak: int                  # worker の最大 RSS（wait4 の ru_maxrss と、見張りで見た VmHWM の大きい方）
    observed_total_peak: int          # 見張りで見た、群れの VmRSS の和 ＋ 親の VmRSS の最大（見張りの間の値。下限）
    foreign_pids_seen: int            # worker のほかに群れにいたプロセスの数（研究の本体は子を作らない）
    remnants: int                     # worker の終わりに群れに残っていたプロセスの数（止めた）
    reason: str = ""


def run_worker_monitored(step, decl, seeds, sealed: Sealed, ctx: "Context", expected_identity: dict,
                         limits: Limits, deadline: float) -> Monitored:
    """worker を fork し、群れの RSS（各プロセスの最大と和）・封印の大きさ・時間を見張り、上限を超えたら群れを SIGKILL で止める。"""
    sys.stdout.flush()
    sys.stderr.flush()
    log_path = sealed.path / "worker_output.log"
    pid = os.fork()
    if pid == 0:
        _worker_child(step, decl, seeds, sealed, ctx, expected_identity, log_path)
    peak_seen, total_seen, foreign = 0, 0, set()
    try:
        while True:
            done, status, usage = os.wait4(pid, os.WNOHANG)
            if done == pid:
                remnants = ctx.group_pids(pid)
                if remnants:
                    _kill_group(pid)
                worker_peak = max(usage.ru_maxrss * 1024, peak_seen)
                if os.WIFSIGNALED(status):
                    return Monitored("died", None, os.WTERMSIG(status), worker_peak, total_seen, len(foreign),
                                     len(remnants))
                return Monitored("finished", os.WEXITSTATUS(status), None, worker_peak, total_seen, len(foreign),
                                 len(remnants))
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
            elif dir_bytes(sealed.path) > limits.disk_bytes:
                reason = "封印の記録の大きさ"
            elif ctx.clock() > deadline:
                reason = "時間"
            if reason:
                _kill_group(pid)
                _, status, usage = os.wait4(pid, 0)
                return Monitored("killed_limit", None, signal.SIGKILL, max(usage.ru_maxrss * 1024, peak_seen),
                                 total_seen, len(foreign), 0, reason)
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


def measured_resources(mon: Monitored, sealed: Sealed, ctx: "Context", elapsed: float) -> dict:
    """公開できる資源の量（容量の確かめの公開の報告の欄）と、その意味。

    - peak_rss_bytes：プロセスごとの最大 RSS の最大。worker は wait4 の ru_maxrss（kernel の実測の最大）と見張りの VmHWM、
      親は RUSAGE_SELF、git などの子は RUSAGE_CHILDREN（どれも kernel の実測の最大）
    - peak_rss_bytes_total：同時の和の保守的な上界。親の最大 ＋ 子（worker・git。同時には走らせない）の最大と、見張りで実際に
      見た和の最大の、大きい方。見張りの和は 0.05 秒ごとの値なので、それだけでは同時の和の最大を必ずは捉えない
    """
    self_peak, children = ctx.self_peak(), ctx.children_peak()
    per_process = max(mon.worker_peak, self_peak, children)
    total = max(mon.observed_total_peak, self_peak + max(mon.worker_peak, children))
    return {"peak_rss_bytes": per_process, "peak_rss_bytes_total": total, "wall_seconds": round(elapsed, 3),
            "sealed_bytes": dir_bytes(sealed.path)}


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
    group_memory: Callable[[int], tuple[list[int], int, int]] = group_memory
    group_pids: Callable[[int], list[int]] = _proc_group
    self_rss: Callable[[], int] = self_rss_bytes
    self_peak: Callable[[], int] = self_peak_bytes
    children_peak: Callable[[], int] = children_peak_bytes


@dataclass
class Outcome:
    status: str                    # completed / invalid / failed / unconfirmed
    public: dict | None
    exit_code: int


@dataclass
class Deadlines:
    """札の時刻 t0 から数える絶対の期限。end までに測定と結末（完了・無効）の確定を終える。worker は end − 結末の確定の時間
    までに終える。失敗の結末だけは、end の後の小さな余裕（fail）の中で記録してよい（測定にも完了にも使わない）。"""

    t0: float
    end: float
    worker: float
    fail: float

    @classmethod
    def start(cls, t0: float, limits: Limits) -> "Deadlines":
        end = t0 + limits.wall_seconds
        return cls(t0, end, end - limits.finalize_seconds, end + FAILURE_RECORD_SECONDS)


EXIT_DONE, EXIT_REFUSED, EXIT_INVALID, EXIT_FAILED, EXIT_UNCONFIRMED = 0, 2, 3, 4, 5


CLAIM_REF_FORM = re.compile(rf"^{re.escape(CLAIM_REF_PREFIX)}/(capacity_check|gate)/[0-9a-f]{{64}}$")


def _step_record_pattern(step: str) -> re.Pattern:
    """この段の札と結末の記録の名前（宣言の SHA-256 に依らない）。"""
    return re.compile(r"^(claim|attempt)-[0-9a-f]{64}" if step == "gate" else r"^capacity-(claim|attempt)-[0-9a-f]{64}")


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
    # 点検：作業木の外の空の出力先。この段の札と結末が、手元・main・正本のどこにもない（宣言の SHA-256 に依らずに）
    root, out = ctx.root.resolve(), out_dir.resolve()
    if out == root or root in out.parents:
        raise AttemptRefused("--out は作業木の外に置く")
    if out.exists() and any(out.iterdir()):
        raise AttemptRefused("--out に前のファイルがある")
    blocked = (step,) if step == "gate" else STEPS       # 容量の確かめは、関門の札や結末があっても走らせない
    in_head = ctx.git.out("ls-tree", "--name-only", "HEAD", f"{ATTEMPTS_REL}/").splitlines()
    local = [p.name for p in ctx.attempts_dir.iterdir()] if ctx.attempts_dir.is_dir() else []
    if any(_step_record_pattern(s).match(Path(n).name) for s in blocked for n in in_head + local):
        raise AttemptRefused("この段の札か結末が、手元か main にもうある（宣言の版に依らない）")
    refs = [r for r in ctx.git.remote_refs("refs/heads/claims") if len(r.split("/")) > 3 and "0045" in r.split("/")[3]]
    if any(not CLAIM_REF_FORM.match(r) for r in refs):
        raise AttemptRefused("正本に、この道具の形でない 0045 の札がある（旧い札。独立審査が扱う）")
    if any(r.startswith(f"{CLAIM_REF_PREFIX}/{s}/") for r in refs for s in blocked):
        raise AttemptRefused("この段の共有の札が正本にもうある（宣言の版・別の計算機・別の checkout に依らない）")
    stray = ctx.git.stray_files("src", *sorted({str(Path(t).parent) for t in TOOL_FILES}))
    if stray:
        raise AttemptRefused("src か道具の場所に、追跡されないファイルがある（ignored を含む。__pycache__ を除く）")
    # 札の直前に、正本と main をもう一度照らす（seed の範囲の照合のあいだに main が動いていないこと）
    ctx.canonical(ctx.git)
    if ctx.git.check_checkout() != head:
        raise AttemptRefused("照合のあいだに正本の main が動いた")
    identity = {"checked_files": files, "tool_files": tools, "environment": environment, "src": src_digest(ctx.root)}
    return {"seeds": seeds, "files": files, "tools": tools, "environment": environment, "head": head,
            "approval": approval, "approval_sha256": approval_sha, "limits": limits, "identity": identity}


def _remote_tip(git: Git, ref: str, timeout: float = REMOTE_TIP_TIMEOUT) -> str | None:
    """正本の ref の先端（なければ None）。読めなければ AttemptRefused、時間が残っていなければ DeadlineExceeded。"""
    if timeout < MIN_STEP_SECONDS:
        raise DeadlineExceeded("正本の札を読み直す時間が残っていない")
    res = git.run("ls-remote", git.remote, ref, timeout=timeout)
    if res.returncode != 0:
        raise AttemptRefused("正本の札を読めない")
    for line in res.stdout.decode("utf-8").splitlines():
        sha, name = line.split("\t", 1)
        if name == ref:
            return sha
    return None


def _create_shared_claim(ctx: Context, commit: str, ref: str) -> str:
    """共有の札を作る。created ／ rejected ／ unknown（Git.push_create の区分。打ち切り・通信の途絶・中断の例外は unknown）。

    正本を読み直して成功に戻すことはしない。既に同じ commit の札があっても、自分が作ったとはみなさない（rejected）。
    成否が分からないときは、呼ぶ側が一律に未確定で止める（seed に触れない。走らせ直さない）。
    """
    try:
        status = ctx.git.push_create(commit, ref)
    except BaseException:                 # noqa: BLE001 — 打ち切り・通信の途絶・中断：成否不明
        return "unknown"
    return status if status in ("created", "rejected") else "unknown"


PEAK_KEYS = ("peak_rss_bytes", "peak_rss_bytes_total")


def merge_peaks(earlier: dict, now: dict) -> dict:
    """前に測った最大と今の値の、最大の方を保つ（経過と封印の大きさは今の値）。

    生きているプロセスの kernel の最大 RSS（ru_maxrss・VmHWM）は、遅れて更新されるので、読むたびに小さく見えることがある。
    そのため、読んだ値の最大をこちらで保つ。
    """
    return {**now, **{k: max(earlier[k], now[k]) for k in PEAK_KEYS}}


def over_limits(resources: dict, limits: Limits) -> str:
    """資源の量のどれかが上限を超えていれば、その名（超えていなければ空）。"""
    for key, upper in (("peak_rss_bytes", limits.rss_per_process), ("peak_rss_bytes_total", limits.rss_total),
                       ("sealed_bytes", limits.disk_bytes), ("wall_seconds", limits.wall_seconds)):
        if resources[key] > upper:
            return key
    return ""


def run_step(step: str, decl: dict, fixed: dict, digest: str, out_dir: Path, ctx: Context) -> Outcome:
    """照合 → 共有の札 → 手元の札 → worker（見張り）→ 資源の再確認 → 封印と最終の資源 → 正本への結末（期限つき）→ 手元の記録と公開。"""
    prep = prepare(step, decl, fixed, digest, out_dir, ctx)
    limits: Limits = prep["limits"]
    payload = {"declaration_id": DECLARATION_ID, "declaration_sha256": digest, "step": step, "status": "started",
               "started_at": _now(), "measurement_commit": prep["approval"]["measurement_commit"],
               "head": prep["head"], "approval_sha256": prep["approval_sha256"], "go": prep["approval"]["go"],
               "checked_files": prep["files"], "tool_files": prep["tools"], "environment": prep["environment"]}
    ref = claim_ref(step, digest)
    claim_commit = ctx.git.commit_files({"claim.json": _json_bytes(payload)}, prep["head"],
                                        f"claim 0045 {step} {digest}")
    state = _create_shared_claim(ctx, claim_commit, ref)
    if state == "rejected":
        raise AttemptRefused("共有の札を正本に作れなかった（既にあるか、拒まれた）。走らせない")
    if state == "unknown":                # 札が成り立ったかどうか分からない：一律に、seed に触れず未確定で止める
        _write_unconfirmed(step, digest, ctx, None, "共有の札の push の成否が分からない。独立審査が正本を照合する。"
                                                    "走らせ直さない", {"claim_commit": claim_commit})
        return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)
    # ここから先は、この段の一度だけの試み。どの経路でも結末を一つだけ残し、例外を外に出さない
    times = sealed = None
    try:
        times = Deadlines.start(ctx.clock(), limits)
        sealed = Sealed(out_dir / "sealed", limits.disk_bytes)
        write_exclusive(ctx.attempts_dir / claim_name(step, digest), {**payload, "shared_claim_commit": claim_commit})
        sealed.open()
        mon = run_worker_monitored(step, decl, prep["seeds"], sealed, ctx, prep["identity"], limits, times.worker)
        log = sealed.path / "worker_output.log"
        if log.exists():
            os.chmod(log, 0o400)
        at_worker_end = measured_resources(mon, sealed, ctx, ctx.clock() - times.t0)
        sealed.write_small("supervisor_resources.json", {"monitor": mon.__dict__, "at_worker_end": at_worker_end})
        if mon.status == "killed_limit" or (mon.status == "finished" and mon.exit_code == 3) or \
                over_limits(at_worker_end, limits) or ctx.clock() > times.worker:
            return _finish_failed(step, digest, "resource_limit", sealed, ctx, claim_commit, ref, times,
                                  {"monitor": mon.__dict__, "at_worker_end": at_worker_end})
        if mon.status != "finished" or mon.exit_code != 0:
            return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref, times,
                                  {"monitor": mon.__dict__})
        result = json.loads((sealed.path / "worker_result.json").read_text(encoding="utf-8"))
        children = result.get("children_rusage") or {}
        if mon.foreign_pids_seen or mon.remnants or children.get("maxrss_kib", 1) != 0:
            return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref, times,
                                  {"monitor": mon.__dict__, "reason": "研究の本体が想定外の子のプロセスを作った"})
        status = "completed" if result["status"] == "valid" else "invalid"
        return _settle(step, digest, status, result, mon, sealed, ctx, claim_commit, ref, times, limits, at_worker_end)
    except BaseException as exc:          # noqa: BLE001 — 札の後の例外（中断を含む）は失敗として結末を残す
        times = times or Deadlines.start(ctx.clock(), limits)
        sealed = sealed or Sealed(out_dir / "sealed", limits.disk_bytes)
        return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref, times,
                              {"supervisor_error": repr(exc), "traceback": traceback.format_exc(limit=12)})


def _settle(step, digest, status, result, mon, sealed, ctx, claim_commit, ref, times: Deadlines,
            limits: Limits, at_worker_end: dict) -> Outcome:
    """完了・無効の結末の前の、封印と資源の最終の確かめ。

    - 封印の SHA-256（逐次に読む）の成功を必須とする。失敗すれば完了・無効にせず、失敗（exception）
    - 封印の SHA-256 の後に、封印の総量・最大 RSS（プロセスごと・和）・経過をもう一度測る。これが容量の確かめの公開の資源で、
      「札から、封印の SHA-256 の計算まで（結末の commit・push の前）」の値。上限か期限を超えていれば完了・無効にしない
    - 結末の commit・push の後にしか分からない最終の資源と時刻は、_finish が非現象の技術記録（final_check）として手元の記録に残す
    """
    try:
        seal = sealed.digest()
    except BaseException as exc:          # noqa: BLE001
        return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref, times,
                              {"reason": "封印の SHA-256 を計算できなかった", "error": repr(exc)})
    resources = merge_peaks(at_worker_end, measured_resources(mon, sealed, ctx, ctx.clock() - times.t0))
    exceeded = over_limits(resources, limits)
    if exceeded or times.end - ctx.clock() < MIN_STEP_SECONDS:
        return _finish_failed(step, digest, "resource_limit", sealed, ctx, claim_commit, ref, times,
                              {"reason": f"封印の後の資源の確かめ（{exceeded or '時間'}）", "before_commit": resources})
    if step == "capacity_check":
        public = public_report(step, digest, status, resources=resources)
    else:
        public = public_report(step, digest, status, evaluation=result["evaluation"],
                               failed_checks=result["failed_checks"])

    def final() -> dict:
        now = merge_peaks(resources, measured_resources(mon, sealed, ctx, ctx.clock() - times.t0))
        return {**now, "measured_at": "after_push"}

    return _finish(step, digest, status, public, sealed, ctx, claim_commit, ref, times, seal=seal, final=final,
                   limits=limits)


def _finish_failed(step, digest, category, sealed, ctx, claim_commit, ref, times, technical) -> Outcome:
    sealed.write_small("supervisor_failure.json", {"category": category, **technical})
    return _finish(step, digest, "failed", public_report(step, digest, "failed", category=category), sealed, ctx,
                   claim_commit, ref, times)


def _write_unconfirmed(step, digest, ctx, seal, note, extra: dict | None = None) -> None:
    try:
        write_exclusive(ctx.attempts_dir / attempt_name(step, digest, "unconfirmed"),
                        {"declaration_id": DECLARATION_ID, "declaration_sha256": digest, "step": step,
                         "status": "unconfirmed", "recorded_at": _now(), "sealed_sha256": seal, "note": note,
                         **(extra or {})})
    except BaseException:                 # noqa: BLE001
        pass


UNCONFIRMED_AFTER_PUSH = ("正本に結末は書けたが、push の後の最終の確かめで上限か期限を超えた（か、確かめられなかった）。"
                          "独立の受理の前は未確定として扱い、次の段に使わない。正本の結末は消さない・上書きしない・"
                          "走らせ直さない（正本の札には許された集計が載っている）")


def _finish(step, digest, status, public, sealed, ctx, claim_commit, ref, times: Deadlines, *, seal=None,
            final: Callable[[], dict] | None = None, limits: Limits | None = None) -> Outcome:
    """結末を正本の札に、札の commit からの比較と交換で書く。書けたと確かめられたときだけ、手元に記録して公開する。

    - 完了・無効：封印の SHA-256（_settle で計算済み）が必須。結末の commit の各 git の命令と push は、期限 end までの残りを
      その都度計り直して打ち切る。期限の中で push が成り立たなければ、完了・無効にしない。正本が札のままなら、失敗（資源の
      上限）の結末を失敗の余裕の中で書く。push の後に、最終の資源と時刻（final_check）を測り、上限か期限を超えていれば、
      正本に結末が残っていても未確定（独立の受理の前に次の段に使わない）。手元の記録と公開の報告の直前にも期限を確かめる
    - 失敗：期限 fail（end ＋ 失敗の余裕）までに書く。push の返事が失われても、正本がこの結末に進んでいれば確定とする
    - どちらでも、成否が分からなければ未確定で止まる（走らせ直さない。独立審査が正本を照合する）
    """
    if status == "failed":
        try:
            seal = sealed.digest() if sealed.path.exists() else None
        except BaseException:             # noqa: BLE001
            seal = None
    elif not (isinstance(seal, str) and final is not None and limits is not None):
        return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref, times,
                              {"reason": "封印の SHA-256 か最終の確かめがないまま、完了・無効を書こうとした"})
    record = {"declaration_id": DECLARATION_ID, "declaration_sha256": digest, "step": step, "status": status,
              "recorded_at": _now(), "public": public, "sealed_sha256": seal}
    deadline = times.fail if status == "failed" else times.end

    def left() -> float:
        return deadline - ctx.clock()

    def out_of_time(reason: str) -> Outcome:
        if status != "failed":           # 完了・無効の結末を書く時間がもうない：完了・無効にしない
            return _finish_failed(step, digest, "resource_limit", sealed, ctx, claim_commit, ref, times,
                                  {"reason": reason})
        _write_unconfirmed(step, digest, ctx, seal, "失敗の結末を書く余裕の時間も過ぎた。走らせ直さない")
        return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)

    if left() < MIN_STEP_SECONDS:
        return out_of_time("結末の確定の期限を過ぎた")
    try:
        claim_blob = ctx.git.out_bytes("cat-file", "blob", f"{claim_commit}:claim.json", timeout=left())
        candidate = ctx.git.commit_files({"claim.json": claim_blob, f"attempt.{status}.json": _json_bytes(record)},
                                         claim_commit, f"attempt 0045 {step} {digest} {status}", time_left=left)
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
    except BaseException:                 # noqa: BLE001 — 打ち切り・中断・通信の失敗：正本を読み直して決める
        pushed = False
    tip = candidate if pushed else None
    if pushed and left() < 0:
        pushed = False                    # 期限の後に成り立った完了・無効は、完了・無効と確かめない（未確定）
    elif not pushed:
        try:                              # 読み直しも、失敗の余裕の期限までの残りで打ち切る
            tip = _remote_tip(ctx.git, ref, timeout=min(REMOTE_TIP_TIMEOUT, times.fail - ctx.clock()))
        except BaseException:             # noqa: BLE001
            tip = "unknown"
        if tip == candidate and left() >= 0:
            pushed = True                 # push の返事は失われたが、正本はこの結末に進んでいる（期限の中で確かめた）
    if not pushed:
        if tip == claim_commit and status != "failed" and left() < MIN_STEP_SECONDS:
            return out_of_time("結末の確定の期限の中で正本に書けなかった")
        note = (UNCONFIRMED_AFTER_PUSH if tip == candidate else
                "正本に結末を書けたか確かめられなかった。独立審査が封印した結果と正本を照合する。走らせ直さない")
        _write_unconfirmed(step, digest, ctx, seal, note, {"shared_attempt_commit": candidate})
        return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)
    local = {**record, "shared_attempt_commit": candidate}
    if status != "failed":                # push の後の最終の資源と時刻（非現象の技術記録）。超えていれば未確定
        try:
            check = final()
            exceeded = over_limits(check, limits) or ("wall_seconds" if left() < 0 else "")
        except BaseException:             # noqa: BLE001
            check, exceeded = None, "final_check"
        if exceeded:
            _write_unconfirmed(step, digest, ctx, seal, UNCONFIRMED_AFTER_PUSH,
                               {"shared_attempt_commit": candidate, "final_check": check, "exceeded": exceeded})
            return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)
        local["final_check"] = check
    try:
        if status != "failed" and left() < 0:
            raise DeadlineExceeded("手元の記録の前に期限を過ぎた")
        write_exclusive(ctx.attempts_dir / attempt_name(step, digest, status), local)
        if status != "failed":
            write_exclusive(sealed.path.parent / "public_report.json", public)
    except DeadlineExceeded:
        _write_unconfirmed(step, digest, ctx, seal, UNCONFIRMED_AFTER_PUSH,
                           {"shared_attempt_commit": candidate, "final_check": local.get("final_check")})
        return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)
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
