"""実験 0045：K4 の前方の関門と、その前の容量の確かめを走らせるコード（README §1・§7・§8、`gate_declaration.json` v0.2）。

【この PR では走らせない】#221 の設計の受理は、この道具の受理でも実行の GO でもない。容量の確かめ（--step capacity_check）と
関門（--step gate）は、それぞれ別の独立の GO の後に、承認の記録（approvals/<step>.json）が main にあるときだけ走る。

守ること（宣言の integrity・one_time_execution・outcomes・sealing・resource_limits）
- 読むのは宣言と固定の設計と設計図だけ。値をこのコードに書き込まない。宣言・固定の設計・K4 と K3 の設計図・0038 の宣言の
  SHA-256 が固定した値と違えば止まる（ハッシュは改変の検出だけ。照合はこのコードの義務）
- 承認の記録：main にある approvals/<step>.json の、宣言・五つのファイル・道具のファイルの SHA-256、実行環境、seed の範囲と
  その照合が、今の checkout と一致しなければ走らない。checkout は origin/main と同じ commit で、作業木に変更がないこと
- 一度だけ：最初の seed の前に、共有の札（origin の refs/heads/claims/0045-<step>-<sha の先頭 16 字>。強制なしの push で作る。
  あれば別の計算機・別の checkout・別の --out でも走らない）と、手元の札（attempts/ の O_EXCL）を作る。札を消す口はない。
  ハッシュ・--out・計算機を変えても、承認の記録と共有の札がない限り走らない
- 盲検と封印：本体ごとの記録・有効性の詳細・合否の内訳・失敗の技術の記録は、作業木の外の --out の sealed/（0o700。各ファイル
  0o400、O_EXCL）に書き、報告の前に読まない。公開するのは宣言の allowed_outputs だけ（関門：合否・合格の個体の数・条件ごとに
  足りない本体の数（世界と規則をまとめる）、無効なら合わなかった検査の名、失敗なら「失敗」と区分。容量の確かめ：最大 RSS・
  時間・記録の大きさ）。結果の前に、進捗・例外の本文・終えた本体の数・時間を出さない
- 有効な不合格・無効・失敗を分ける。無効は合否を出さない。失敗の公開は区分だけで、例外の本文・終えた本体の数・時間は封印した
  技術の記録に入れる
- 資源：一つのプロセスで走らせる（全プロセスの合計 ＝ そのプロセス）。最大 RSS 2 GiB・封印の記録 200 MB・時間 30 分を超えたら
  止める（時間は SIGALRM でも止める）。超えたら失敗（区分 resource_limit）
"""

import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import platform
import resource
import signal
import stat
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
ATTEMPTS_DIR = HERE / "attempts"
APPROVALS_REL = "experiments/0045_k4_forward_gate/approvals"

DECLARATION_SHA256 = "898394b45ef09458510172b50888a0c570653dfae7325e8e0fa6135c84fc6fbe"
CHECKED_FILES = {   # 名前 → (リポジトリの中の道、固定した SHA-256)
    "declaration": ("experiments/0045_k4_forward_gate/gate_declaration.json", DECLARATION_SHA256),
    "fixed_before_gate": ("experiments/0045_k4_forward_gate/fixed_before_gate.json",
                          "360bbf95bc6435f5baa163bd470bc1ad2f1f7058b91d587467fd6f7eee852bc1"),
    "K4_manifest": ("experiments/0045_k4_forward_gate/neuroarchitecture_k4.yaml",
                    "dc3beaa37455e501e8085e8bf11baf06731540959fc56ff62c531f6a3cead235"),
    "K3_manifest": ("experiments/0012_passive_world/neuroarchitecture.yaml",
                    "b07dd2f8fa906e16279202d8539c5bf1e67d826d8eec9b04a10da8aa99277dfd"),
    "declaration_0038": ("experiments/0038_as2b_forward_gate/gate_declaration.json",
                         "e612efc5e6b084e1712520de64a877e0dd477d737b88695252f4cc234a64e1cb"),
}
TOOL_FILES = ("experiments/0045_k4_forward_gate/gate.py", "experiments/0045_k4_forward_gate/k4.py",
              "experiments/as2b_choice/as2b.py", "experiments/as1_closed_loop/as1.py")
STEPS = ("capacity_check", "gate")
REPORT_KEYS = ("windows", "decided", "tie", "none", "A1_occurred", "A2_occurred")
OUTCOMES = ("A1", "A2", "tie", "none")
CHECK_IDS = ("V1_identity", "V2_body_set", "V3_same_birth_and_pulse0", "V4_birth_prefix", "V5_wiring_and_brain_values",
             "V6_no_nonsource_intent", "V7_receptor_events", "V8_consequence_one_to_one", "V9_ct_e10",
             "V10_windows_reached_and_closed", "V11_nothing_pending_at_end")
FAILURE_CATEGORIES = ("resource_limit", "exception")


# ---- 例外 ------------------------------------------------------------------------------

class DeclarationMismatch(RuntimeError):
    """宣言・固定の設計・設計図・0038 の宣言のハッシュが、固定した値と違う。"""


class AttemptRefused(RuntimeError):
    """走らせない（承認の記録がない・合わない、checkout が承認と違う、札がもうある、出力先に前の記録がある）。seed に触れない。"""


class ResourceLimitExceeded(RuntimeError):
    """資源の上限を超えた（失敗の区分 resource_limit）。"""


class AttemptFailed(RuntimeError):
    """札の後に止まった（失敗）。公開するのは区分だけ。"""

    def __init__(self, category: str) -> None:
        super().__init__(f"失敗（区分 {category}）")
        self.category = category


# ---- 小さな道具 --------------------------------------------------------------------------

def _now() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat()


def _json_bytes(data) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=1, sort_keys=False) + "\n").encode("utf-8")


def _normalize(data):
    """JSON に通した形（タプル → 列）。記録どうしの比べはこの形で行う。"""
    return json.loads(json.dumps(data, ensure_ascii=False))


def write_exclusive(path: Path, data, *, mode: int = 0o644) -> str:
    """排他に作って書く（あれば FileExistsError）。上書きしない。書いた中身の SHA-256 を返す。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = _json_bytes(data)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, "wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(path, mode)
    return hashlib.sha256(raw).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def current_environment() -> dict[str, str]:
    import yaml
    return {"python": platform.python_version(), "implementation": platform.python_implementation(),
            "machine": platform.machine(), "system": platform.system(), "pyyaml": yaml.__version__}


def tool_file_hashes(root: Path = ROOT) -> dict[str, str]:
    return {rel: sha256_file(root / rel) for rel in TOOL_FILES}


# ---- ハッシュの照合（integrity.must_check） ---------------------------------------------

def check_files(root: Path = ROOT, expected: dict[str, tuple[str, str]] = CHECKED_FILES) -> dict[str, str]:
    """五つのファイルの SHA-256 を照合する。一つでも違えば DeclarationMismatch（走らせない）。"""
    found, problems = {}, []
    for name, (rel, digest) in expected.items():
        actual = sha256_file(root / rel)
        found[name] = actual
        if actual != digest:
            problems.append(f"{name}（{rel}）の SHA-256 {actual} が、固定した {digest} と違う")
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


# ---- 段ごとの seed ----------------------------------------------------------------------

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


# ---- git：checkout・承認の記録・共有の札 -------------------------------------------------

@dataclass
class Git:
    repo: Path
    remote: str = "origin"
    branch: str = "main"

    def run(self, *args: str, input_bytes: bytes | None = None, env: dict | None = None,
            timeout: int = 120) -> subprocess.CompletedProcess:
        full_env = None if env is None else {**os.environ, **env}
        return subprocess.run(["git", "-C", str(self.repo), *args], input=input_bytes, capture_output=True,
                              timeout=timeout, check=False, env=full_env)

    def out(self, *args: str, **kw) -> str:
        res = self.run(*args, **kw)
        if res.returncode != 0:
            raise AttemptRefused(f"git {' '.join(args[:2])} が失敗した：{res.stderr.decode('utf-8', 'replace').strip()}")
        return res.stdout.decode("utf-8").strip()

    def head(self) -> str:
        return self.out("rev-parse", "HEAD")

    def check_checkout(self) -> str:
        """origin/main を取り直し、HEAD がそれと同じで、作業木に変更・追跡されないファイルがないことを確かめる。"""
        self.out("fetch", "--quiet", self.remote, self.branch)
        head, main = self.head(), self.out("rev-parse", f"{self.remote}/{self.branch}")
        if head != main:
            raise AttemptRefused(f"HEAD {head} が {self.remote}/{self.branch} {main} と違う（承認した main から走らせる）")
        dirty = self.out("status", "--porcelain", "--untracked-files=all")
        if dirty:
            raise AttemptRefused("作業木に変更か追跡されないファイルがある（承認した commit のまま走らせる）")
        return head

    def show_head(self, rel: str) -> bytes | None:
        res = self.run("show", f"HEAD:{rel}")
        return res.stdout if res.returncode == 0 else None

    def remote_ref_exists(self, ref: str) -> bool:
        res = self.run("ls-remote", "--exit-code", self.remote, ref)
        if res.returncode == 0:
            return True
        if res.returncode == 2:
            return False
        raise AttemptRefused(f"共有の札の有無を確かめられない（git ls-remote：{res.stderr.decode('utf-8', 'replace').strip()}）")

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

    def push_new(self, commit: str, ref: str) -> bool:
        """強制なしで push する。共有の札の ref がまだなければ作られ、あれば（別の commit から）拒まれる。"""
        return self.run("push", "--quiet", self.remote, f"{commit}:{ref}", timeout=300).returncode == 0


def claim_ref(step: str, digest: str) -> str:
    return f"refs/heads/claims/0045-{step}-{digest[:16]}"


def claim_name(step: str, digest: str) -> str:
    return f"claim-{digest}.json" if step == "gate" else f"capacity-claim-{digest}.json"


def attempt_name(step: str, digest: str, status: str) -> str:
    base = f"attempt-{digest}.{status}.json"
    return base if step == "gate" else f"capacity-{base}"


def load_approval(git: Git, step: str) -> dict:
    raw = git.show_head(f"{APPROVALS_REL}/{step}.json")
    if raw is None:
        raise AttemptRefused(f"承認の記録 {APPROVALS_REL}/{step}.json が HEAD にない（独立の GO の後に main に置く）")
    return json.loads(raw.decode("utf-8"))


def check_approval(approval: dict, *, step: str, digest: str, files: dict[str, str], tools: dict[str, str],
                   environment: dict[str, str], seeds: range, git: Git) -> None:
    """承認の記録が、この段・この宣言・五つのファイル・道具・環境・seed の範囲とその照合に一致することを確かめる。"""
    problems = []
    if approval.get("step") != step:
        problems.append("step")
    if not str(approval.get("go", "")).startswith("https://github.com/"):
        problems.append("go（独立の GO の記録の場所）")
    if approval.get("declaration_sha256") != digest:
        problems.append("declaration_sha256")
    if approval.get("checked_files") != files:
        problems.append("checked_files")
    if approval.get("tool_files") != tools:
        problems.append("tool_files")
    if approval.get("environment") != environment:
        problems.append("environment")
    if approval.get("seeds") != [seeds[0], seeds[-1]]:
        problems.append("seeds")
    recheck = approval.get("seed_recheck") or {}
    if recheck.get("range") != [seeds[0], seeds[-1]] or recheck.get("result") != "no_overlap":
        problems.append("seed_recheck")
    if step == "gate":
        rel = f"experiments/0045_k4_forward_gate/attempts/{attempt_name('capacity_check', digest, 'completed')}"
        if git.show_head(rel) is None:
            problems.append("容量の確かめの完了の記録が HEAD にない")
    if problems:
        raise AttemptRefused(f"承認の記録が今の checkout と合わない：{problems}")


# ---- 本体を走らせる -------------------------------------------------------------------------

def _load_k4():
    spec = importlib.util.spec_from_file_location("k4_for_0045_gate", HERE / "k4.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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
    pulse0 = {"sigma": _normalize(k4.sigma(system)), "weights": k4.connection_weights(system.app),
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
        "log_intent_sources": k4.intent_sources(system.log), "audit": k4.audit(system),
        "reached_windows": len(records), "final_pulse": system.pulse,
    })
    return row, record


# ---- 有効性の検査（宣言の validity。fail-closed） ------------------------------------------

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
        inside = k in bounds and d is not None and bounds[k][0] <= d <= bounds[k][1]
        if k in bounds and (r.get("open"), r.get("close")) != bounds[k]:
            problems.append(f"窓 {k}：区間が宣言と違う")
        if o in ("A1", "A2"):
            ok = (inside and r.get("action") == o and r.get("winner_unit") is not None
                  and r.get("emit_pulse") == d + 1 and r.get("emitted") is True
                  and (action_of is None or action_of.get(r["winner_unit"]) == o))
        elif o == "tie":
            ok = inside and r.get("winner_unit") is None and r.get("action") is None and r.get("emit_pulse") is None \
                and not r.get("emitted")
        else:
            ok = all(r.get(x) is None for x in ("winner_unit", "action", "decision_pulse", "emit_pulse")) \
                and not r.get("emitted")
        if not ok:
            problems.append(f"窓 {k}：結末と記録の欄が合わない")
    counts = {"windows": len(layer_a), "decided": outcomes.count("A1") + outcomes.count("A2"),
              "tie": outcomes.count("tie"), "none": outcomes.count("none"),
              "A1_occurred": "A1" in outcomes, "A2_occurred": "A2" in outcomes}
    return counts, problems


def _sigma_paths(a, b, k4) -> set[tuple]:
    return {tuple(p) for p in k4.sigma_diff(a, b)}


RULE_PATH = ("world", "rule", "rule_c")
DESTINATION_PATH = ("world", "rule", "consequence_receptor")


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


def _check_pulse0(seed: int, bodies: dict, k4) -> list[str]:
    """検査 3：同じ seed の 4 本の出生・ID・役・Pulse 0 の状態が同じで、違いは世界の行き先と規則 c だけ。"""
    problems = []
    ref = bodies.get(("W_C", "A1"))
    if ref is None:
        return [f"{seed}：基準の本体（W_C・A1）がない"]
    for (world, rule_c), a in sorted(bodies.items()):
        roles = a.get("roles") or {}
        if roles != ref.get("roles") or roles.get("result") != "s4":
            problems.append(f"{seed}/{world}/{rule_c}：役")
        allowed = set()
        if world != "W_C":
            allowed.add(DESTINATION_PATH)
        if rule_c != "A1":
            allowed.add(RULE_PATH)
        if _sigma_paths(ref["pulse0"]["sigma"], a["pulse0"]["sigma"], k4) != allowed:
            problems.append(f"{seed}/{world}/{rule_c}：Pulse 0 の Σ の違いが宣言と違う")
        want = roles.get("cue_receptor") if world == "W_C" else roles.get("result_receptor")
        rule = a["pulse0"]["sigma"]["world"]["rule"]
        if a.get("consequence_receptor") != want or rule.get("consequence_receptor") != want or rule.get("rule_c") != rule_c:
            problems.append(f"{seed}/{world}/{rule_c}：世界の行き先か規則 c")
    return problems


def _check_body(a: dict, row: dict | None, decl: dict, expected_wiring: list, expected_brain_values: dict) -> dict:
    """検査 4〜11 を一つの本体に当てる。返すのは 検査の名 → 合わなかった理由の列。"""
    windows, cues = declared_windows(decl), declared_cues(decl)
    L, final_pulse = decl["world"]["delay_L"], decl["bodies"]["pulses"]
    roles = a.get("roles") or {}
    sources = {roles.get("source1"), roles.get("source2")}
    dest = a.get("consequence_receptor")
    source_receptors = {f"receptor.x{u[1:]}" for u in sources if isinstance(u, str)}
    world_final = a.get("world_final") or {}
    layer_b = world_final.get("intents", [])
    audit = a.get("audit") if isinstance(a.get("audit"), dict) else {}
    out: dict[str, list[str]] = {}

    def v4():
        units0 = a["pulse0"]["sigma"]["units"]
        return [] if {u: units0.get(u) for u in ("s1", "s2", "s3")} == a.get("k3_birth_units") \
            else ["s1〜s3 の出生の状態が K3 と違う"]

    def v5():
        p = []
        if a["pulse0"]["wiring"] != expected_wiring or a["pulse0"]["brain_values"] != expected_brain_values:
            p.append("配線か脳の値が設計図と違う")
        p += structural_wiring_problems(a["pulse0"]["wiring"], a["pulse0"]["brain_values"])
        if {r[0]: r[4] for r in expected_wiring} != a["pulse0"]["weights"]:
            p.append("Pulse 0 の重みが設計図の初めの値と違う")
        return p

    def v6():
        bad = any(r[2] not in sources for r in layer_b) or any(s not in sources for s in a.get("log_intent_sources", []))
        return ["源でない Unit の意図"] if bad else []

    def v7():
        p = []
        events = [tuple(e) for e in a["receptor_events"]]
        derived = [(r[0] + L - 1, dest) for r in layer_b if r[3] == a.get("rule_c")]
        if sorted(events) != sorted([(c, roles["cue_receptor"]) for c in cues] + derived):
            p.append("Receptor の出来事の列が、手がかりと結果の刺激と一致しない")
        if any(r in source_receptors for _p, r in events):
            p.append("源の Receptor に出来事がある")
        if a.get("world") == "W_C" and any(r == roles.get("result_receptor") for _p, r in events):
            p.append("W_C の x4 に出来事がある")
        return p

    def v8():
        reserved = world_final["reserved"]
        consequences = [r for r in reserved if r[1] == "consequence"]
        want = {r[1]: r[0] for r in layer_b if r[3] == a.get("rule_c")}
        ok = len(consequences) == len(want) and Counter(r[4] for r in consequences) == Counter(list(want))
        ok = ok and all(r[2] == dest and r[3] == want[r[4]] + L - 1 for r in consequences)
        ok = ok and sorted((r[2], r[3]) for r in reserved if r[1] == "cue") == [(roles["cue_receptor"], c) for c in cues]
        ok = ok and all(r[1] in ("cue", "consequence") for r in reserved)
        realized = world_final["realized"]
        ok = ok and all(n == len(rids) for _p, _r, rids, n in realized)
        ok = ok and sorted(rid for _p, _r, rids, _n in realized for rid in rids) == sorted(r[0] for r in reserved)
        ok = ok and all(any(r[0] == rid and r[3] == p and r[2] == rec for r in reserved)
                        for p, rec, rids, _n in realized for rid in rids)
        return [] if ok else ["結果の刺激と意図の対応・時刻・行き先・成立"]

    def v9():
        return [] if audit.get("ok") is True and audit.get("log_matches_world") is not False else ["CT-E10 の監査が合わない"]

    def v10():
        counts, sub = recount_from_layer_a(a.get("layer_a"), windows, roles)
        if sub or a.get("reached_windows") != len(windows) or row is None or \
                set(row) != {"seed", "world", "rule_c", *REPORT_KEYS} or {k: row.get(k) for k in REPORT_KEYS} != counts:
            return ["窓の到達・閉じ方・報告の行"]
        return []

    def v11():
        bad = (audit.get("carried_over_windows") or world_final.get("pending") or world_final.get("cancelled")
               or a.get("final_pulse") != final_pulse or windows[-1][2] + L != final_pulse)
        return ["終わりに未処理のものがある"] if bad else []

    for name, fn in (("V4_birth_prefix", v4), ("V5_wiring_and_brain_values", v5), ("V6_no_nonsource_intent", v6),
                     ("V7_receptor_events", v7), ("V8_consequence_one_to_one", v8), ("V9_ct_e10", v9),
                     ("V10_windows_reached_and_closed", v10), ("V11_nothing_pending_at_end", v11)):
        try:
            problems = fn()
        except (KeyError, TypeError, IndexError, AttributeError, ValueError):   # 形の崩れた記録も無効にする
            problems = ["記録の形が崩れている"]
        if problems:
            out[name] = problems
    return out


def check_validity(rows: list[dict], records: list[dict], decl: dict, seeds, k4, *,
                   expected_wiring: list, expected_brain_values: dict,
                   files_now: dict[str, str] | None = None, files_expected: dict[str, str] | None = None) -> dict:
    """検査 1〜11（宣言の validity.checks の順）。どれかが合わなければ無効。返すのは合わなかった検査の名と、封印する詳細。"""
    failed: dict[str, list[str]] = defaultdict(list)

    # 1：五つのファイル・道具の同一性（走らせる前に照合し、終わりにもう一度照合する）
    if files_now is not None and files_now != files_expected:
        failed["V1_identity"].append("走らせている間に、照合したファイルの SHA-256 が変わった")

    # 2：本体の集合（重複・欠落・範囲外がなく、行と記録が同じ順で対応する）
    expected = declared_bodies(decl, seeds)
    row_keys = [(r.get("seed"), r.get("world"), r.get("rule_c")) if isinstance(r, dict) else None for r in rows]
    rec_keys = [(a.get("seed"), a.get("world"), a.get("rule_c")) if isinstance(a, dict) else None for a in records]
    if Counter(row_keys) != expected or Counter(rec_keys) != expected or row_keys != rec_keys:
        failed["V2_body_set"].append("本体の (seed, 世界, 規則 c) が、宣言の集合とちょうど一致しない")

    # 3：同じ seed の 4 本
    by_seed: dict = defaultdict(dict)
    for a in records:
        if isinstance(a, dict):
            by_seed[a.get("seed")][(a.get("world"), a.get("rule_c"))] = a
    for seed, bodies in by_seed.items():
        try:
            failed["V3_same_birth_and_pulse0"] += _check_pulse0(seed, bodies, k4)
        except (KeyError, TypeError, IndexError, AttributeError, ValueError):
            failed["V3_same_birth_and_pulse0"].append(f"{seed}：記録の形が崩れている")

    # 4〜11：本体ごと
    rows_by_key = {k: r for k, r in zip(row_keys, rows)}
    for key, a in zip(rec_keys, records):
        if not isinstance(a, dict):
            failed["V2_body_set"].append("記録が辞書でない")
            continue
        tag = "/".join(str(x) for x in key)
        for name, problems in _check_body(a, rows_by_key.get(key), decl, expected_wiring, expected_brain_values).items():
            failed[name] += [f"{tag}：{p}" for p in problems]

    names = [c for c in CHECK_IDS if failed.get(c)]
    return {"valid": not names, "failed_checks": names, "details": {k: failed[k] for k in names}}


# ---- 評価（宣言の evaluation） ----------------------------------------------------------------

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
    if step == "capacity_check":
        if status == "completed":
            out.update({k: resources[k] for k in ("peak_rss_bytes", "wall_seconds", "sealed_bytes")})
        return out
    if status == "invalid":
        out["failed_checks"] = [c for c in CHECK_IDS if c in (failed_checks or [])]
        return out
    out.update({"pass": evaluation["pass"], "feasible_individuals": evaluation["feasible_individuals"],
                "short_counts": dict(evaluation["short_counts"])})
    return out


# ---- 封印と資源 ----------------------------------------------------------------------------

@dataclass
class Sealed:
    """作業木の外の封印の場所。ファイルは O_EXCL・0o400 で書き、上書きも削除もしない。"""

    path: Path
    written: dict[str, str] = field(default_factory=dict)

    def open(self) -> "Sealed":
        self.path.mkdir(parents=True, exist_ok=False)
        os.chmod(self.path, 0o700)
        return self

    def write(self, name: str, data) -> None:
        self.written[name] = write_exclusive(self.path / name, data, mode=0o400)

    def size(self) -> int:
        return sum((self.path / n).stat().st_size for n in self.written)

    def digest(self) -> str:
        """封印した全ファイルの (名前, SHA-256) の列の SHA-256（数を外に出さずに、改変を後で検出する）。"""
        return hashlib.sha256(json.dumps(sorted(self.written.items())).encode("utf-8")).hexdigest()


@dataclass
class Limits:
    rss_bytes: int = 2 * 1024 ** 3
    sealed_bytes: int = 200 * 1000 ** 2
    wall_seconds: float = 30 * 60

    @classmethod
    def from_declaration(cls, decl: dict) -> "Limits":
        r = decl["resource_limits"]
        per_process = min(r["memory_per_process_gib"], r["memory_total_all_processes_gib"])
        return cls(rss_bytes=per_process * 1024 ** 3, sealed_bytes=r["disk_mb"] * 1000 ** 2,
                   wall_seconds=r["wall_time_minutes"] * 60)


def peak_rss_bytes() -> int:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024      # Linux は KiB


def _alarm(_signum, _frame):
    raise ResourceLimitExceeded("時間の上限")


# ---- 走らせる段 -------------------------------------------------------------------------------

@dataclass
class Context:
    """走らせる段の部品（契約テストは、ここを差し替えて、seed に触れずに論理を確かめる）。"""

    git: Git
    attempts_dir: Path = ATTEMPTS_DIR
    root: Path = ROOT
    checked_files: dict = field(default_factory=lambda: dict(CHECKED_FILES))
    load_k4: Callable = _load_k4
    run_body: Callable = run_body
    k3_birth_units: Callable = k3_birth_units
    peak_rss: Callable[[], int] = peak_rss_bytes
    clock: Callable[[], float] = time.monotonic
    use_alarm: bool = True


def preflight(step: str, digest: str, out_dir: Path, ctx: Context) -> None:
    """札を作る前の点検。どれかに当たれば、札を使わずに止める（既存のファイルを消して回避しない）。"""
    problems = []
    root = ctx.root.resolve()
    out = out_dir.resolve()
    if out == root or root in out.parents:
        problems.append("--out は作業木の外に置く（封印の記録を作業木に入れない）")
    if out.exists() and any(out.iterdir()):
        problems.append(f"{out_dir} に前のファイルがある")
    if (ctx.attempts_dir / claim_name(step, digest)).exists() or \
            any((ctx.attempts_dir / attempt_name(step, digest, s)).exists() for s in ("completed", "invalid", "failed")):
        problems.append("この段の手元の札か結末がもうある")
    if ctx.git.remote_ref_exists(claim_ref(step, digest)):
        problems.append("この段の共有の札が origin にもうある（別の計算機・別の checkout でも走らせない）")
    if problems:
        raise AttemptRefused("走らせる前の点検で止めた（札は使っていない）：" + "; ".join(problems))


def claim(step: str, digest: str, head: str, out_dir: Path, ctx: Context, files: dict, tools: dict) -> str:
    """共有の札（origin の ref）を強制なしの push で作り、続けて手元の札を O_EXCL で作る。どちらかがあれば走らない。"""
    payload = {"declaration_sha256": digest, "step": step, "status": "started", "started_at": _now(),
               "head": head, "checked_files": files, "tool_files": tools, "environment": current_environment(),
               "host": platform.node(), "checkout": str(ctx.root), "out_dir": str(out_dir), "pid": os.getpid()}
    commit = ctx.git.commit_files({"claim.json": _json_bytes(payload)}, head, f"claim 0045 {step} {digest[:16]}")
    if not ctx.git.push_new(commit, claim_ref(step, digest)):
        raise AttemptRefused("共有の札を作れなかった（origin にもうあるか、push できない）。走らせない")
    try:
        write_exclusive(ctx.attempts_dir / claim_name(step, digest), {**payload, "shared_claim_commit": commit})
    except FileExistsError as exc:
        raise AttemptRefused("手元の札がもうある。走らせない") from exc
    return commit


def finish_attempt(step: str, digest: str, status: str, public: dict, seal: str | None, ctx: Context,
                   claim_commit: str) -> Path:
    """結末を共有の札の上に push し（早送り）、手元にも O_EXCL で書く。公開するのは public と封印の SHA-256 だけ。"""
    record = {"declaration_sha256": digest, "step": step, "status": status, "recorded_at": _now(),
              "public": public, "sealed_sha256": seal}
    commit = None
    try:                                   # 共有の結末が書けなくても、手元の結末は必ず残す（例外で結末を失わない）
        claim_blob = ctx.git.run("cat-file", "blob", f"{claim_commit}:claim.json").stdout
        candidate = ctx.git.commit_files({"claim.json": claim_blob, f"attempt.{status}.json": _json_bytes(record)},
                                         claim_commit, f"attempt 0045 {step} {digest[:16]} {status}")
        commit = candidate if ctx.git.push_new(candidate, claim_ref(step, digest)) else None
    except Exception:                      # noqa: BLE001
        commit = None
    path = ctx.attempts_dir / attempt_name(step, digest, status)
    write_exclusive(path, {**record, "shared_attempt_commit": commit})
    return path


def run_step(step: str, decl: dict, fixed: dict, digest: str, out_dir: Path, ctx: Context) -> dict:
    """順序：形 → ハッシュ → 承認の記録・checkout・環境・道具 → 点検 → 札（共有・手元）→ 本体（封印）→ 有効性 → 評価 → 結末。

    札の後の例外は、封印した技術の記録と「失敗」の結末を残して AttemptFailed で終わる（中身を公開しない）。
    札の前の例外（AttemptRefused・DeclarationMismatch・ValueError）は seed に触れていない。
    """
    check_supported(decl)
    seeds = step_seeds(step, decl, fixed)
    files = check_files(ctx.root, ctx.checked_files)
    if files["declaration"] != digest:
        raise DeclarationMismatch("渡された宣言のハッシュが、照合したファイルと違う")
    head = ctx.git.check_checkout()
    tools = tool_file_hashes(ctx.root)
    approval = load_approval(ctx.git, step)
    check_approval(approval, step=step, digest=digest, files=files, tools=tools, environment=current_environment(),
                   seeds=seeds, git=ctx.git)
    preflight(step, digest, out_dir, ctx)
    claim_commit = claim(step, digest, head, out_dir, ctx, files, tools)   # ここから先は、この段では二度と走らない

    limits = Limits.from_declaration(decl)
    sealed = Sealed(out_dir / "sealed")
    start = ctx.clock()
    rows, records = [], []
    installed, old_handler = False, None
    try:
        sealed.open()
        if ctx.use_alarm:
            old_handler = signal.signal(signal.SIGALRM, _alarm)
            installed = True
            signal.setitimer(signal.ITIMER_REAL, limits.wall_seconds)
        k4 = ctx.load_k4()
        for seed in seeds:
            k3_units = ctx.k3_birth_units(k4, decl, seed)
            for body in decl["bodies"]["per_individual"]:
                row, record = ctx.run_body(k4, decl, seed, body["world"], body["rule_c"], k3_units)
                sealed.write(f"body_{seed}_{body['world']}_{body['rule_c']}.json", record)
                rows.append({"seed": seed, "world": body["world"], "rule_c": body["rule_c"], **row})
                records.append(record)
                if ctx.peak_rss() > limits.rss_bytes or sealed.size() > limits.sealed_bytes or \
                        ctx.clock() - start > limits.wall_seconds:
                    raise ResourceLimitExceeded("資源の上限")
        expected = k4.expected_manifest("K4")
        validity = check_validity(rows, records, decl, seeds, k4,
                                  expected_wiring=k4.wiring_of_manifest(expected),
                                  expected_brain_values=_normalize(k4.brain_values_of_manifest(expected)),
                                  files_now={**check_files_quiet(ctx.root, ctx.checked_files), **tool_file_hashes(ctx.root)},
                                  files_expected={**files, **tools})
        evaluation = evaluate(rows, decl, seeds) if validity["valid"] else None
        status = "completed" if validity["valid"] else "invalid"
        wall = ctx.clock() - start
        sealed.write("sealed_report.json", {"validity": validity, "per_body": rows, "evaluation": evaluation,
                                            "wall_seconds": wall, "peak_rss_bytes": ctx.peak_rss()})
        if ctx.use_alarm:
            signal.setitimer(signal.ITIMER_REAL, 0)
        if step == "capacity_check":
            # 容量の確かめは資源だけを出す。有効性の詳細・評価は封印した中にだけある。無効なら「invalid」の状態だけを出し、
            # 資源の量も検査の名も出さない（関門の承認には容量の確かめの completed が要る）
            public = public_report(step, digest, status, resources={
                "peak_rss_bytes": ctx.peak_rss(), "wall_seconds": round(wall, 3), "sealed_bytes": sealed.size()})
        else:
            public = public_report(step, digest, status, evaluation=evaluation, failed_checks=validity["failed_checks"])
        write_exclusive(out_dir / "public_report.json", public)
    except BaseException as exc:          # noqa: BLE001 — どの例外でも封印した技術の記録と「失敗」の結末を残す
        if ctx.use_alarm:
            signal.setitimer(signal.ITIMER_REAL, 0)
        category = "resource_limit" if isinstance(exc, (ResourceLimitExceeded, MemoryError)) else "exception"
        try:
            sealed.write("technical_failure.json", {"category": category, "error": repr(exc),
                                                    "traceback": traceback.format_exc(limit=8),
                                                    "finished_bodies": len(rows), "wall_seconds": ctx.clock() - start,
                                                    "peak_rss_bytes": ctx.peak_rss()})
        except Exception:                 # noqa: BLE001 — 封印に書けなくても、失敗の結末は残す
            pass
        finish_attempt(step, digest, "failed", public_report(step, digest, "failed", category=category),
                       sealed.digest() if sealed.written else None, ctx, claim_commit)
        if isinstance(exc, KeyboardInterrupt):
            raise
        raise AttemptFailed(category) from None
    finally:
        if installed:
            signal.signal(signal.SIGALRM, old_handler if old_handler is not None else signal.SIG_DFL)
    try:
        finish_attempt(step, digest, status, public, sealed.digest(), ctx, claim_commit)
    except Exception as exc:              # noqa: BLE001 — 手元の結末が書けないのは失敗（中身は封印）
        sealed.write("technical_failure_after_report.json", {"error": repr(exc)})
        raise AttemptFailed("exception") from None
    return public


def check_files_quiet(root: Path, expected: dict) -> dict[str, str]:
    """終わりの照合用：例外を投げずに今の SHA-256 を返す。"""
    return {name: sha256_file(root / rel) for name, (rel, _d) in expected.items()}


EXIT_DONE, EXIT_REFUSED, EXIT_INVALID, EXIT_FAILED = 0, 2, 3, 4


def main(argv: list[str] | None = None, *, ctx: Context | None = None,
         declaration: Path = DECLARATION, expected_sha256: str | None = DECLARATION_SHA256) -> int:
    """終了の値：0 ＝ 有効に完走（関門の合否は公開の報告の pass。不合格も 0）、2 ＝ 走らせない、3 ＝ 無効、4 ＝ 失敗。

    標準出力に出すのは、公開の報告だけ。失敗のときは区分だけ（例外の本文・進捗・件数・時間を出さない）。
    キーワードの引数は契約テストのためだけ。
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--step", choices=STEPS, required=True)
    parser.add_argument("--execute", action="store_true", help="その段の独立の GO と承認の記録の後にだけ付ける")
    parser.add_argument("--out", type=Path, required=True, help="作業木の外の、空の場所")
    args = parser.parse_args(argv)
    decl, digest = load_declaration(declaration, expected_sha256)
    if not args.execute:
        check_files(ROOT if ctx is None else ctx.root, CHECKED_FILES if ctx is None else ctx.checked_files)
        print(f"宣言と照合の対象を確かめた（宣言の SHA-256 {digest}）。--execute がないので走らせない")
        return EXIT_DONE
    ctx = ctx if ctx is not None else Context(git=Git(ROOT))
    try:
        public = run_step(args.step, decl, load_fixed(), digest, args.out, ctx)
    except (AttemptRefused, DeclarationMismatch, ValueError) as exc:     # 札の前：seed に触れていない
        print(f"走らせない：{exc}", file=sys.stderr)
        return EXIT_REFUSED
    except AttemptFailed as exc:                                          # 札の後：区分だけを出す
        print(json.dumps({"status": "failed", "category": exc.category}, ensure_ascii=False))
        return EXIT_FAILED
    print(json.dumps(public, ensure_ascii=False))
    return EXIT_INVALID if public["status"] == "invalid" else EXIT_DONE


if __name__ == "__main__":
    raise SystemExit(main())
