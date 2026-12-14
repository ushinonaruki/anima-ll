"""実験 0045 ③ の操作の確認（fixed_before_gate.json v0.2 の operation_checks OP1〜OP14、validity_fail_closed）。

すべて、保存した生の記録（study3_measure.py の 1 個体の記録に meta を足して封印したもの）から確かめる。一つでも合わなければ
全体を無効にする（量を見る前に、確認の真偽だけから。study3.py）。0042 の analyze.py の O2〜O15 を、29 系・12 本・二つの世界に
延ばしたもの（N と D に関わるものは除く）。OP1（契約テスト）は、承認の記録の照合として、札の前に study3.py が確かめる。

二つに分ける（#228 の審査 6331820300 の A）
- check_individual：技術の確認（記録の形・meta・OP2〜OP12、OP13 のうち層 A・層 B の数え直しと Σ の SHA-256、OP14）。現象の量
  （s・T・S・I・δ・Δ）の関数を一切呼ばない。どの段でも、全個体に先に当てる
- arithmetic_problems：OP13 の算術の照合（s・T・S・I・δ_C・Δ・δ_R を二つの独立の道で計算して照らし、構造の札の前提 T ＝ 0 を
  確かめる）。解析の段で、全個体の技術の確認と封印の照合がすべて通った後にだけ呼ぶ。計算した値は返さず、照合の真偽の理由
  だけを返す（中間の値は非公開で、保存しない）
OP4 の k*（E の最初の決まった窓の番号）は SE-T2 の確かめに要るので、技術の確認でも使う（表示・保存しない）。重みの一致は、
固定の設計どおり binary64 のビット単位で比べる（study3_analysis.bitwise_equal）。

返すのは 確認の名 → 合わなかった理由の列（理由は系の名と欄の名だけで、量の値を書かない）。
"""

import importlib.util
import math
import random
import sys
from collections import Counter
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _shared(name: str, path: Path):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            del sys.modules[name]
            raise
    return sys.modules[name]


AN = _shared("study3_analysis_0045", HERE / "study3_analysis.py")
M = AN.M
AS1 = M.AS1
CUE, CONSEQUENCE = M.A.CUE, M.A.CONSEQUENCE
OUTCOMES = ("A1", "A2", M.A.TIE, M.A.NONE)
CHECK_IDS = ("records",) + tuple(f"OP{i}" for i in range(1, 15))
PER_INDIVIDUAL = ("records",) + tuple(f"OP{i}" for i in range(2, 15))    # OP1 は札の前（承認の記録）
EMPTY_INTERVENTIONS = {"active": [], "frozen": {}}
RUN_KEYS = {"seed", "plan", "roles", "connection_order", "X", "bodies", "boundary", "clones"}
META_KEYS = {"experiment", "step", "seed", "prereg_sha256", "checked_files", "tool_files", "measurement_commit"}
END_KEYS = {"activity", "sensory", "delta_log", "layer_a", "layer_b", "audit", "world_end", "world_switches",
            "sigma_end", "sigma_end_sha256", "history", "pulse_end"}
BODY_KEYS = END_KEYS | {"sigma_0", "first_intent", "pulse0_manifest"}
CLONE_KEYS = END_KEYS | {"pulse_weights", "sigma_after_first"}
BOUNDARY_KEYS = {"steps", "W", "sigma_a", "sigma_b"}
AUDIT_KEYS = {"ok", "matched", "only_in_layer_a", "only_in_layer_b", "win_windows", "issued",
              "identity_issued_plus_carried_equals_wins", "duplicate_delta_ids", "carried_over_windows", "log_matches_world"}
IDENTITY_KEYS = ("activity", "sensory", "layer_a", "layer_b", "delta_log", "sigma_end")
EXPERIMENT = "0045_study3"


@dataclass(frozen=True)
class Expected:
    """確認の基準（道具とは別に、宣言・固定の設計・事前登録と設計図から作る）。"""

    plan: object                                  # study3_measure.plan_from の Plan
    record_step: str                              # 記録を書いた段（解析の段では "main"）
    seeds: tuple[int, ...]                        # その段の seed（ちょうどこの集合）
    forbidden: tuple[tuple[int, int], ...]        # 重なってはいけない範囲（ほかの予約・使用済み）
    prereg_sha256: str
    checked_files: dict[str, str]                 # 名 → SHA-256（事前登録を含む六つ）
    tool_files: dict[str, str]                    # 道の名 → SHA-256（承認の記録と同じ）
    measurement_commit: str                       # 承認の記録の測定の commit
    manifests: dict[str, dict] = field(default_factory=dict)       # 設計図 → {"wiring", "brain_values"}
    numbers: dict[str, float] = field(default_factory=dict)        # w_min・w_max・w0
    f1_tolerance: Fraction = Fraction(1, 10 ** 12)


def make_expected(plan, record_step: str, seeds, forbidden, prereg_sha256: str, checked_files: dict,
                  tool_files: dict, measurement_commit: str) -> Expected:
    manifests = {c: M.M42._jsonable({"wiring": M.K4.wiring_of_manifest(M.K4.expected_manifest(c)),
                                     "brain_values": M.K4.brain_values_of_manifest(M.K4.expected_manifest(c))})
                 for c in ("K4", "K3")}
    return Expected(plan, record_step, tuple(seeds), tuple(tuple(r) for r in forbidden), prereg_sha256,
                    dict(checked_files), dict(tool_files), measurement_commit, manifests, M.manifest_numbers("K4"))


# ---- 基準の小さな道具 ---------------------------------------------------------------------------------------------

def expected_roles(seed: int) -> dict[str, dict]:
    """役の期待値を、AS2b と同じ名前の乱数の流れ（`as2b-roles-{seed}`）から、道具とは別に計算する。"""
    order = ["s1", "s2", "s3"]
    random.Random(f"as2b-roles-{seed}").shuffle(order)
    cue, s1, s2 = order
    base = {"cue": cue, "source1": s1, "source2": s2, "cue_receptor": f"receptor.x{cue[1:]}",
            "source1_action": "A1", "source2_action": "A2"}
    return {"K4": base | {"result": "s4", "result_receptor": "receptor.x4", "config": "K4"},
            "K3": base | {"result": None, "result_receptor": None, "config": "K3"}}


def config_of(name: str) -> str:
    return M.GROUPS[M.GROUP_OF[name]][0]


def world_of(name: str) -> str:
    return M.GROUPS[M.GROUP_OF[name]][1]


def record_of(run: Mapping, name: str) -> Mapping:
    return run["clones"][name] if name in M.CLONES else run["bodies"][name]


def destination(run: Mapping, name: str) -> str:
    roles = run["roles"][config_of(name)]
    return roles["cue_receptor"] if world_of(name) == "W_C" else roles["result_receptor"]


def windows(plan) -> list[list[int]]:
    return [list(w) for w in M.schedule_of(plan).windows]


def cues(plan) -> list[int]:
    return list(M.schedule_of(plan).cues)


def end_pulse(plan, name: str) -> int:
    return plan.end if name in M.CLONES else plan.p_e


def reached(plan, name: str) -> list[int]:
    return list(range(1, (plan.count if name in M.CLONES else plan.e_windows) + 1))


def weights_of(sigma: Mapping) -> dict[str, float]:
    return {k: v["weight"] for k, v in sorted(sigma["connections"].items())}


def expand_realized(world: Mapping) -> list[list]:
    return [[p, r] for p, r, _rids, n in world["realized"] for _ in range(n)]


def values_of(run: Mapping, key: str) -> dict[str, float]:
    """S3 の移植の先・FREEZE の値の名（W:<本体> か X1・X2）→ 12 本。"""
    return run["boundary"]["W"][key[2:]] if key.startswith("W:") else run["X"][key]


def pair_deviation(weights: Mapping[str, float], w_max: float) -> Fraction:
    """各相互の組の、2 本の重みの和と w_max の差の絶対値の最大（保存した binary64 の値の正確な分数で）。"""
    sums: dict[frozenset, Fraction] = {}
    for k, v in weights.items():
        key = frozenset(k.split(".main->"))
        sums[key] = sums.get(key, Fraction(0)) + Fraction(v)
    return max(abs(s - Fraction(w_max)) for s in sums.values())


def sigma_paths(a, b) -> list[tuple]:
    return sorted(tuple(p) for p in AS1.sigma_diff(a, b))


def first_divergence(act_a: list, act_b: list, lo: int, hi: int) -> int | None:
    def by_pulse(act):
        out: dict[int, list] = {}
        for p, u in act:
            if lo <= p <= hi:
                out.setdefault(p, []).append(u)
        return {p: sorted(us) for p, us in out.items()}
    a, b = by_pulse(act_a), by_pulse(act_b)
    return next((p for p in range(lo, hi + 1) if a.get(p, []) != b.get(p, [])), None)


# ---- 1 個体の確認 ---------------------------------------------------------------------------------------------------

def check_individual(data: Mapping, seed: int, exp: Expected) -> dict[str, list[str]]:
    """1 個体の封印した記録（{"meta", "run"}）の確認。確認の名 → 理由（空なら成り立った）。記録の形が崩れていても止めず、
    その確認を不成立にする（fail-closed）。"""
    out = {k: [] for k in PER_INDIVIDUAL}
    try:
        _records(data, seed, exp, out["records"])
        if not out["records"]:
            run = data["run"]
            for name, f in (("OP2", _op2), ("OP3", _op3), ("OP4", _op4), ("OP5", _op5), ("OP6", _op6), ("OP7", _op7),
                            ("OP8", _op8), ("OP9", _op9), ("OP10", _op10), ("OP11", _op11), ("OP12", _op12),
                            ("OP13", _op13)):
                try:
                    f(data if name == "OP2" else run, exp, out[name])
                except Exception as e:                       # noqa: BLE001
                    out[name].append(f"記録を読めない：{type(e).__name__}")
        _op14(seed, exp, out["OP14"])
    except Exception as e:                                   # noqa: BLE001
        out["records"].append(f"記録を読めない：{type(e).__name__}")
    return out


def _records(data, seed, exp: Expected, out) -> None:
    """記録の形：最上位・系の組・欄。量の欄を raw に入れない。"""
    if not isinstance(data, Mapping) or set(data) != {"meta", "run"}:
        out.append("最上位の欄が meta・run ではない")
        return
    run, meta = data["run"], data["meta"]
    if not isinstance(meta, Mapping) or set(meta) != META_KEYS or not isinstance(run, Mapping) or set(run) != RUN_KEYS:
        out.append("meta か run の欄が違う")
        return
    want_bodies = {n: BODY_KEYS for n in M.BODIES} | {n: END_KEYS for n in M.RERUNS}
    if set(run["bodies"]) != set(want_bodies) or any(set(run["bodies"][n]) != k for n, k in want_bodies.items()):
        out.append("bodies の系の組・欄が違う（B′ に足した記録がないことを含む）")
    if set(run["clones"]) != set(M.CLONES) or any(set(run["clones"][n]) != CLONE_KEYS for n in M.CLONES):
        out.append("clones の系の組・欄が違う")
    b = run["boundary"]
    if set(b) != BOUNDARY_KEYS or set(b["W"]) != set(M.BODIES) or set(b["sigma_a"]) != set(M.CLONES) \
            or set(b["sigma_b"]) != set(M.CLONES):
        out.append("boundary の欄・系の組が違う")
    if set(run["X"]) != {"X1", "X2"} or set(run["roles"]) != {"K4", "K3"} or set(run["connection_order"]) != {"K4", "K3"}:
        out.append("X・役・接続の順の欄が違う")
    if out:
        return
    for n in M.SYSTEMS:
        want = AUDIT_KEYS - set(M.M42.CLONE_AUDIT_DROPS) if n in M.CLONES else AUDIT_KEYS
        if set(record_of(run, n)["audit"]) != want:
            out.append(f"{n}：道具の突合の記録の欄が違う")
    if run["seed"] != seed or meta["seed"] != seed or meta["step"] != exp.record_step or meta["experiment"] != EXPERIMENT:
        out.append("記録の seed・段・実験の札が、封印の名・段と違う")
    if run["plan"] != asdict(exp.plan):
        out.append("記録の区間（plan）が、宣言と固定の設計から作った区間と違う")


def _op2(data, exp: Expected, out) -> None:
    """照合したファイルの SHA-256、すべての系の予定・o・W・同時の扱い・L・役・本体の長さ・規則 c・世界の結果の行き先・
    可塑性・出口が宣言の値。本体は介入の履歴が空。"""
    meta, run = data["meta"], data["run"]
    plan = exp.plan
    if meta["prereg_sha256"] != exp.prereg_sha256 or meta["checked_files"] != exp.checked_files:
        out.append("meta の事前登録・照合したファイルの SHA-256 が承認の値と違う")
    if meta["tool_files"] != exp.tool_files or meta["measurement_commit"] != exp.measurement_commit:
        out.append("meta の道具のファイルの SHA-256 か測定の commit が承認の値と違う")
    if run["roles"] != expected_roles(run["seed"]):
        out.append("役が役の流れ（as2b-roles-{seed}、R ＝ s4）の期待と違う")
    units = {"K4": ("s1", "s2", "s3", "s4"), "K3": ("s1", "s2", "s3")}
    order = {c: sorted(f"{a}.main->{b}" for a in us for b in us if a != b) for c, us in units.items()}
    if run["connection_order"] != order:
        out.append("可塑の辺（K4 は 12 本、K3 は 6 本）の組と順が違う")
    wins = windows(plan)
    for n in M.SYSTEMS:
        rec = record_of(run, n)
        roles = run["roles"][config_of(n)]
        rule = {"cue_receptor": roles["cue_receptor"], "delay": plan.delay, "rule_c": M.RULE_OF[n], "respond": True,
                "multiplicity": AS1.PER_RESERVATION, "consequence_receptor": destination(run, n)}
        if rec["world_end"]["rule"] != rule:
            out.append(f"{n}：世界の規則（L・規則 c・手がかりの Receptor・応じる・多重度・結果の行き先）が違う")
        if [[r["window"], r["open"], r["close"]] for r in rec["layer_a"]] != wins[:len(reached(plan, n))]:
            out.append(f"{n}：窓（番号・区間）が宣言の予定・o・W と違う")
        if sorted([r[1], r[2], r[3]] for r in rec["world_end"]["reserved"] if r[1] == CUE) != \
                [[CUE, roles["cue_receptor"], c] for c in cues(plan)]:
            out.append(f"{n}：手がかりの予約が宣言の予定と違う")
        if rec["pulse_end"] != end_pulse(plan, n) or rec["sigma_end"]["pulse"] != end_pulse(plan, n):
            out.append(f"{n}：終わりの Pulse が、本体は P_E・複製は b_K ＋ L ではない")
        ex = rec["sigma_end"]["exit"]
        if not isinstance(ex, Mapping) or ex["windows"] != wins or \
                ex["action_of"] != {roles["source1"]: "A1", roles["source2"]: "A2"}:
            out.append(f"{n}：出口（I2 の決定の部品）の窓の写しか行動 ID の対応が違う（同時の扱いを含む）")
        if n not in M.CLONES and rec["history"] != []:
            out.append(f"{n}：本体・B′ に介入の宣言の履歴がある")
    for n in M.BODIES:
        a = run["bodies"][n]
        cfg = config_of(n)
        if a["pulse0_manifest"] != exp.manifests[cfg]:
            out.append(f"{n}：配線か脳の値（可塑性を含む）が設計図と違う")
        roles = run["roles"][cfg]
        s0 = a["sigma_0"]
        dest = destination(run, n)
        pulse0_world = M.M42._jsonable(_expected_pulse0_world(exp, roles, dest, M.RULE_OF[n]))
        pulse0_exit = M.M42._jsonable(_expected_pulse0_exit(exp, roles))
        if not (s0["pulse"] == 0 and s0["drives"] == [] and s0["deltas"] == [] and s0["interventions"] == EMPTY_INTERVENTIONS
                and s0["world"] == pulse0_world and s0["exit"] == pulse0_exit
                and weights_of(s0) == {k: exp.numbers["w0"] for k in order[cfg]}):
            out.append(f"{n}：Pulse 0 の絶対の条件（世界の規則・予定・出口・介入・初めの重み）")
    ref = run["bodies"]["B_K4WC_A1"]["sigma_0"]
    if sigma_paths(ref, run["bodies"]["B_K4WR_A1"]["sigma_0"]) != [("world", "rule", "consequence_receptor")]:
        out.append("K4 の W_C と W_R の本体の Pulse 0 の Σ の違いが、結果の行き先だけではない")
    k3 = run["bodies"]["B_K3WC_A1"]["sigma_0"]["units"]
    if any(ref["units"][u] != k3[u] for u in ("s1", "s2", "s3")):
        out.append("K4 の s1〜s3 の出生の状態が K3 と違う")


def _expected_pulse0_world(exp: Expected, roles: Mapping, dest: str, rule_c: str) -> dict:
    cue_rows = [[i + 1, CUE, roles["cue_receptor"], c, None] for i, c in enumerate(cues(exp.plan))]
    return {"rule": {"cue_receptor": roles["cue_receptor"], "delay": exp.plan.delay, "rule_c": rule_c, "respond": True,
                     "multiplicity": AS1.PER_RESERVATION, "consequence_receptor": dest},
            "pending": cue_rows, "cancelled": [], "reserved": [list(r) for r in cue_rows], "intents": [],
            "realized": [], "last_drained": {}, "next_rid": len(cue_rows)}


def _expected_pulse0_exit(exp: Expected, roles: Mapping) -> dict:
    return {"windows": windows(exp.plan), "action_of": dict(sorted({roles["source1"]: "A1", roles["source2"]: "A2"}.items())),
            "cursor": 0, "pending": None, "reports_pulse": None, "reports": {}, "records": []}


def _op3(run, exp: Expected, out) -> None:
    """CT-E10：保存した層 A・層 B・来歴のログから計算し直す。本体は窓 e まで閉じて P_E で止まり、複製は 50 窓に達し、
    終わりに未発行の予定がない。"""
    plan = exp.plan
    for n in M.SYSTEMS:
        rec = record_of(run, n)
        la, lb = rec["layer_a"], rec["layer_b"]
        emitted = Counter((r["emit_pulse"], r["winner_unit"], r["action"]) for r in la if r["emitted"])
        received = Counter((p, src, act) for p, _did, src, act in lb)
        wins = sum(1 for r in la if r["winner_unit"] is not None)
        carried = [r["window"] for r in la if r["winner_unit"] is not None and not r["emitted"]]
        ids = [did for _p, did, _src, _act in lb]
        if emitted != received or len(set(emitted.elements())) != sum(emitted.values()):
            out.append(f"{n}：層 A の「出した」記録と層 B の意図の記録が一対一でない")
        if len(lb) + len(carried) != wins or carried:
            out.append(f"{n}：発行済み ＋ 未発行の予定 ≠ 勝ちの窓、または終わりに未発行の予定がある")
        if len(ids) != len(set(ids)):
            out.append(f"{n}：Delta の識別子が重複している")
        if [r["window"] for r in la] != reached(plan, n):
            out.append(f"{n}：窓への到達が、本体は窓 1〜e、複製は窓 1〜K ちょうどではない")
        want_log = sorted(lb) if n not in M.CLONES else sorted(x for x in lb if x[0] > plan.p_e)
        if sorted(rec["delta_log"]) != want_log:
            out.append(f"{n}：来歴のログの意図が、世界の受けた意図の記録と違う")
        au = rec["audit"]
        ok = (au["only_in_layer_a"] == [] and au["only_in_layer_b"] == [] and au["duplicate_delta_ids"] == 0
              and au["identity_issued_plus_carried_equals_wins"] is True and au["carried_over_windows"] == []
              and au["win_windows"] == wins and au["issued"] == len(lb) and au["matched"] == len(lb))
        if n not in M.CLONES:
            ok = ok and au["ok"] is True and au["log_matches_world"] is True
        if not ok:
            out.append(f"{n}：道具の突合の記録が ok でないか、計算し直した値と違う")


def _op4(run, exp: Expected, out) -> None:
    """SE-T2（世界ごとと K3）：Pulse 0 の Σ の違いは規則 c だけ。窓 1〜k* が同じ。k* の意図の Pulse の処理の後の脳の側の Σ が同じ。
    k* がなければ P_E の Σ の違いが規則 c だけで、W^{A1} ＝ W^{A2}。"""
    plan = exp.plan

    def allowed(path) -> bool:
        p = tuple(path)
        return p in (("world", "rule", "rule_c"), ("world", "next_rid")) or p[:2] in (("world", "pending"),
                                                                                       ("world", "reserved"))
    for g in M.GROUPS:
        ra, rb = run["bodies"][f"B_{g}_A1"], run["bodies"][f"B_{g}_A2"]
        if sigma_paths(ra["sigma_0"], rb["sigma_0"]) != [("world", "rule", "rule_c")]:
            out.append(f"{g}：A1 と A2 の本体の Pulse 0 の Σ の違いが、規則 c だけではない")
        ka, kb = AN.k_star(ra["layer_a"], plan.e_windows), AN.k_star(rb["layer_a"], plan.e_windows)
        if ka != kb:
            out.append(f"{g}：A1 と A2 の本体で、E の最初の決まった窓が違う")
            continue
        if ka is None:
            if ra["first_intent"] is not None or rb["first_intent"] is not None:
                out.append(f"{g}：E に決まった窓がないのに、最初の意図の Σ がある")
            if sigma_paths(ra["sigma_end"], rb["sigma_end"]) != [("world", "rule", "rule_c")]:
                out.append(f"{g}：k* がない個体で、P_E の Σ の違いが規則 c だけではない")
            if not AN.bitwise_equal(run["boundary"]["W"][f"B_{g}_A1"], run["boundary"]["W"][f"B_{g}_A2"]):
                out.append(f"{g}：k* がない個体で、W^{{A1}} と W^{{A2}} が違う")
            for key in ("activity", "sensory", "layer_a"):
                if ra[key] != rb[key]:
                    out.append(f"{g}：k* がない個体で、P_E までの {key} が違う")
            continue
        if ra["layer_a"][:ka] != rb["layer_a"][:ka]:
            out.append(f"{g}：A1 と A2 の本体の窓 1〜k* の記録が違う")
            continue
        t = ra["layer_a"][ka - 1]["decision_pulse"] + 1
        ia, ib = ra["first_intent"], rb["first_intent"]
        if ia is None or ib is None or not (ia["pulse"] == ib["pulse"] == ia["sigma"]["pulse"] == ib["sigma"]["pulse"] == t):
            out.append(f"{g}：k* の意図の Pulse（決定の翌 Pulse）の処理の後の Σ がない")
            continue
        if not all(allowed(p) for p in AS1.sigma_diff(ia["sigma"], ib["sigma"])):
            out.append(f"{g}：k* の意図の Pulse の後の脳の側の Σ（世界の規則 c と予約のほか）が違う")
        if [x for x in ra["activity"] if x[0] <= t] != [x for x in rb["activity"] if x[0] <= t]:
            out.append(f"{g}：k* の意図の Pulse までの発火が違う")


def _op5(run, exp: Expected, out) -> None:
    """世界の規則（SE-T3）：源の Receptor の出来事が 0。結果の刺激は行動 ID が規則 c の意図にだけ一対一で、意図の Pulse ＋ L − 1 に、
    その世界の行き先にだけ成立し、数が c の決まった窓の数。W_C の x4 に出来事がない。Receptor の出来事は手がかりと結果だけ。"""
    plan = exp.plan
    p_e = plan.p_e
    for n in M.SYSTEMS:
        rec = record_of(run, n)
        w = rec["world_end"]
        roles = run["roles"][config_of(n)]
        dest = destination(run, n)
        allowed_r = {roles["cue_receptor"], dest}
        end = end_pulse(plan, n)
        if any(r not in allowed_r for _p, r in rec["sensory"]) or any(row[1] not in allowed_r for row in w["realized"]):
            out.append(f"{n}：手がかりの Receptor と結果の行き先のほかに感覚の出来事がある（源の Receptor・W_C の x4 を含む）")
        if world_of(n) == "W_C" and any(r == "receptor.x4" for _p, r in rec["sensory"]):
            out.append(f"{n}：W_C の x4 に出来事がある")
        want = sorted([dest, p + plan.delay - 1, did] for p, did, _src, act in rec["layer_b"] if act == M.RULE_OF[n])
        got = sorted([r[2], r[3], r[4]] for r in w["reserved"] if r[1] == CONSEQUENCE)
        if got != want:
            out.append(f"{n}：結果の予約が、行動 ID が規則 c の意図ごとに意図の Pulse ＋ L − 1 の行き先へ 1 つ、だけではない")
        if len(got) != sum(1 for r in rec["layer_a"] if r["outcome"] == M.RULE_OF[n]):
            out.append(f"{n}：結果の刺激の数が、行動 ID が規則 c の決まった窓の数と違う（SE-T3）")
        if any(r[1] not in (CUE, CONSEQUENCE) for r in w["reserved"]) or w["cancelled"]:
            out.append(f"{n}：手がかり・結果のほかの予約か、取り消しがある")
        if any(len(rids) != 1 or cnt != 1 for _p, _r, rids, cnt in w["realized"]):
            out.append(f"{n}：予約が同じ Pulse に重なった")
        if sorted(expand_realized(w)) != sorted([r[3], r[2]] for r in w["reserved"] if r[3] <= end):
            out.append(f"{n}：成立した感覚の出来事が、終わりまでの手がかりと結果の予約と違う")
        if sorted(tuple(r) for r in w["pending"]) != sorted(tuple(r) for r in w["reserved"] if r[3] > end) \
                or any(r[1] != CUE for r in w["pending"]):
            out.append(f"{n}：終わりに残る予約が、終わりの後の手がかりの予約ちょうどではない")
        logged = expand_realized(w) if n not in M.CLONES else [x for x in expand_realized(w) if x[0] > p_e]
        if sorted(map(list, rec["sensory"])) != sorted(logged) or \
                [p for p, _r in rec["sensory"]] != sorted(p for p, _r in rec["sensory"]):
            out.append(f"{n}：来歴のログの感覚の出来事が、世界の成立の記録と違う")
        if rec["world_switches"] != []:
            out.append(f"{n}：世界の切り替えの記録がある（③ は切り替えない）")
    for n in M.CLONES:
        src, rec = run["bodies"][M.BACKGROUND[n]], run["clones"][n]
        if [x for x in expand_realized(rec["world_end"]) if x[0] <= p_e] != expand_realized(src["world_end"]):
            out.append(f"{n}：E の成立の記録が、複製の元の本体と違う")
        if rec["layer_a"][:plan.e_windows] != src["layer_a"] or [x for x in rec["layer_b"] if x[0] <= p_e] != src["layer_b"]:
            out.append(f"{n}：E の層 A・層 B が、複製の元の本体と違う")


def expected_steps(run, plan) -> list:
    p_e, end = plan.p_e, plan.end
    order = run["connection_order"]["K4"]
    steps = [["S0", n, p_e, "advance_to", {"from": 0}] for n in M.BODIES + M.RERUNS]
    steps += [["S1", n, p_e, "read_weights_and_sigma", None] for n in M.BODIES]
    steps += [["S2", n, p_e, "clone", {"from": M.BACKGROUND[n]}] for n in M.CLONES]
    steps += [["S3", n, p_e, "transplant", {"to": key, "intervention_state_at_transplant": EMPTY_INTERVENTIONS}]
              for n, key in M.TRANSPLANTS.items()]
    steps += [["S4", n, p_e, "declare", {"FREEZE": order, "trace_policy": AS1.ADVANCE}] for n in M.CLONES]
    steps += [["S5", n, end, "advance_to", {"from": p_e}] for n in M.CLONES]
    return steps


def _freeze(run) -> list:
    return [["FREEZE", run["connection_order"]["K4"], AS1.ADVANCE]]


def _op6(run, exp: Expected, out) -> None:
    """境界の順序と差の目録：S0 の後に未決のものがない（OP11）、S1〜S4 は P_E のまま、移植は介入が空のとき、FREEZE は一度。
    (a) S3 の直後の同じ背景の系どうしの Σ の違いは移植した重みだけ、tr と Wc は違いなし、Wc と本体は違いなし。
    (b) S4 の直後に FREEZE の値がそれぞれの系の重み・痕跡と一致し、介入の状態のほかは変わらない。"""
    plan = exp.plan
    p_e, b = plan.p_e, run["boundary"]
    if b["steps"] != expected_steps(run, plan):
        out.append("S0〜S5 の記録が、決めた順序・Pulse・操作と違う（移植の時の介入の状態が空でないものを含む）")
    for n in M.CLONES:
        sa, sb = b["sigma_a"][n], b["sigma_b"][n]
        base = b["sigma_a"][f"G_{M.GROUP_OF[n]}_{M.RULE_OF[n]}_Wc"]
        own = b["W"][M.BACKGROUND[n]]
        target = values_of(run, M.frozen_value_of(n))
        if sa["pulse"] != p_e or sb["pulse"] != p_e:
            out.append(f"{n}：Σ (a)・(b) の Pulse の番号が P_E ではない（S1〜S4 のあいだに Pulse を進めた）")
        if sa["interventions"] != EMPTY_INTERVENTIONS:
            out.append(f"(a) {n} の介入の状態が空ではない")
        if weights_of(sa) != target:
            out.append(f"(a) {n} の 12 本が、移植の先（Wc は自分の本体の値）と違う")
        want = sorted(("connections", k, "weight") for k in own if own[k] != target[k])
        if sigma_paths(base, sa) != want:
            out.append(f"(a) {n} と移植しない複製の Σ の違いが、移植した重みだけではない")
        if M.ARM_OF[n] == "Wc" and AS1.sigma_diff(run["bodies"][M.BACKGROUND[n]]["sigma_end"], sa):
            out.append(f"(a) {n} の Σ が、複製の元の本体の P_E の Σ と違う")
        frozen = sb["interventions"]["frozen"]
        if sb["interventions"]["active"] != _freeze(run) or set(frozen) != set(run["connection_order"]["K4"]):
            out.append(f"(b) {n} の介入が 12 本の FREEZE（advance）ではない")
        elif any(frozen[k] != {"policy": AS1.ADVANCE, "post_trace": v["post_trace"], "pre_trace": v["pre_trace"],
                               "weight": v["weight"]} for k, v in sb["connections"].items()):
            out.append(f"(b) {n} の FREEZE の値が、宣言の時点の重み・痕跡と違う")
        if any(p[0] != "interventions" for p in AS1.sigma_diff(sa, sb)):
            out.append(f"(b) {n}：S4 で、介入の状態のほかが変わった")
        if run["clones"][n]["history"] != [[p_e, M.S4_LABEL, _freeze(run)]]:
            out.append(f"{n}：介入の履歴が、P_E での 12 本の FREEZE の宣言（一度だけ）ではない")


def _op7(run, exp: Expected, out) -> None:
    """20 本の複製で、12 本の重みが試しの区間のすべての Pulse で宣言の値。"""
    plan = exp.plan
    order = run["connection_order"]["K4"]
    for n in M.CLONES:
        rows = run["clones"][n]["pulse_weights"]
        if [p for p, _ in rows] != list(range(plan.p_e + 1, plan.end + 1)):
            out.append(f"{n}：試しの区間の Pulse ごとの重みの記録がそろっていない")
        target = values_of(run, M.frozen_value_of(n))
        if any(w != [target[k] for k in order] for _, w in rows):
            out.append(f"{n}：試しの区間のある Pulse で、12 本の重みが宣言の値と違う")


def _op8(run, exp: Expected, out) -> None:
    """SE-T4・SE-T7：tr は Wc と同じ。W^{A1} ＝ W^{A2}（構造上の恒等・k* なし）なら Wd も Wc と同じ。"""
    for g in M.K4_GROUPS:
        same = AN.bitwise_equal(run["boundary"]["W"][f"B_{g}_A1"], run["boundary"]["W"][f"B_{g}_A2"])
        for c in M.RULES:
            pairs = [(f"G_{g}_{c}_Wc", f"G_{g}_{c}_tr")] + ([(f"G_{g}_{c}_Wc", f"G_{g}_{c}_Wd")] if same else [])
            for a, b in pairs:
                for key in IDENTITY_KEYS:
                    if run["clones"][a][key] != run["clones"][b][key]:
                        out.append(f"{b} が {a} と違う（{key}）")
                        break


def _op9(run, exp: Expected, out) -> None:
    """SE-T5：同じ背景の対（Wc と Wd・X1・X2）で、Pulse P_E ＋ 1 の発火・層 A・Unit の内部の状態が同じ。届く途中の駆動は、重みの差が
    ある接続の送り手が P_E ＋ 1 に発火したときだけその分が違う。最初に分かれた Pulse は P_E ＋ 2 以後。"""
    plan = exp.plan
    first, end = plan.p_e + 1, plan.end
    for g in M.K4_GROUPS:
        for c in M.RULES:
            a = f"G_{g}_{c}_Wc"
            for arm in ("Wd", "X1", "X2"):
                b = f"G_{g}_{c}_{arm}"
                ua, ub = run["clones"][a], run["clones"][b]
                fa = sorted(u for p, u in ua["activity"] if p == first)
                fb = sorted(u for p, u in ub["activity"] if p == first)
                sa, sb = ua["sigma_after_first"], ub["sigma_after_first"]
                if sa["pulse"] != first or sb["pulse"] != first:
                    out.append(f"(a) {a}・{b} の保存した Σ が Pulse P_E ＋ 1 の処理の後ではない")
                if fa != fb or sa["exit"] != sb["exit"]:
                    out.append(f"(a) {a} と {b} の Pulse P_E ＋ 1 の発火・層 A が違う")
                if sa["units"] != sb["units"]:
                    out.append(f"(a) {a} と {b} の Pulse P_E ＋ 1 の Unit の内部の状態が違う")
                wa = weights_of(run["boundary"]["sigma_b"][a])
                wb = weights_of(run["boundary"]["sigma_b"][b])
                da, db = sa["drives"], sb["drives"]
                if len(da) != len(db):
                    out.append(f"(b) {a} と {b} の届く途中の駆動の数が違う")
                else:
                    for x, y in zip(da, db):
                        if x[0] != y[0] or x[1] != y[1] or x[3] != y[3]:
                            out.append(f"(b) {a} と {b} の届く途中の駆動の送り手・受け手・Pulse が違う")
                            break
                        if x[2] != y[2]:
                            k = f"{x[0]}.main->{x[1]}"
                            if not (k in wa and wa[k] != wb[k] and x[0] in fa and x[3] == first
                                    and x[2] == wa[k] and y[2] == wb[k]):
                                out.append(f"(b) {a} と {b} の駆動が、重みの差のある接続の送り手の発火の分の外で違う")
                                break
                fd = first_divergence(ua["activity"], ub["activity"], first, end)
                if fd is not None and fd < plan.p_e + 2:
                    out.append(f"(c) {a} と {b} の最初に分かれた Pulse が P_E ＋ 2 より前")


def _op10(run, exp: Expected, out) -> None:
    """SE-T8：6 本の本体の P_E の重みと、20 本の複製の移植の後の重みが有限で [0, w_max] にあり、各相互の組で
    |w_ij ＋ w_ji − w_max| ≤ 1e-12。X1・X2 の値が宣言（役と w_min・w_max・w0 から）と一致する。"""
    nums = exp.numbers
    if run["X"] != M.extremes(run["roles"]["K4"], nums):
        out.append("X1・X2 の値が、役と設計図の w_min・w_max・w0 から決まる値と違う")
    if any(v not in (nums["w_min"], nums["w0"], nums["w_max"]) for x in run["X"].values() for v in x.values()):
        out.append("X1・X2 に w_min・w0・w_max のほかの値がある")
    sets = {n: run["boundary"]["W"][n] for n in M.BODIES}
    sets |= {f"(a) {n}": weights_of(run["boundary"]["sigma_a"][n]) for n in M.CLONES}
    for label, ws in sets.items():
        cfg = "K3" if label.startswith("B_K3") else "K4"
        vals = list(ws.values())
        if sorted(ws) != run["connection_order"][cfg] or not all(
                isinstance(v, float) and math.isfinite(v) and nums["w_min"] <= v <= nums["w_max"] for v in vals):
            out.append(f"{label}：重みが有限の [w_min, w_max] の外か、辺の組が違う")
        elif pair_deviation(ws, nums["w_max"]) > exp.f1_tolerance:
            out.append(f"{label}：相互の組の和が w_max から 1e-12 より離れている")


def future_cues(run, plan, cue_receptor: str) -> Counter:
    return Counter((CUE, cue_receptor, c, None) for c in cues(plan) if c > plan.p_e)


def _op11(run, exp: Expected, out) -> None:
    """SE-T1：9 本の本体（B′ を含む）の Pulse の番号が P_E で、未決の窓・出す予定の意図・結果の予約がない。世界に残る予約は
    宣言の予定の U の手がかりちょうど。本体の W は P_E の Σ の重みで、介入がない。Σ の SHA-256 が値と合う。"""
    plan = exp.plan
    for n in M.BODIES + M.RERUNS:
        rec = run["bodies"][n]
        s = rec["sigma_end"]
        ex = s["exit"]
        roles = run["roles"][config_of(n)]
        if s["pulse"] != plan.p_e or ex["pending"] is not None or ex["reports"] != {} or ex["reports_pulse"] is not None \
                or ex["cursor"] != plan.e_windows:
            out.append(f"S0：{n} に未決の窓・出す予定の意図があるか、P_E の Σ ではない")
        pending = s["world"]["pending"]
        if Counter((r[1], r[2], r[3], r[4]) for r in pending) != future_cues(run, plan, roles["cue_receptor"]):
            out.append(f"S0：{n} の世界に残る予約が、U の手がかりちょうど（結果の予約なし）ではない")
        if s["interventions"] != EMPTY_INTERVENTIONS:
            out.append(f"S1：{n} に介入がある")
        if n in M.BODIES and not AN.bitwise_equal(run["boundary"]["W"][n], weights_of(s)):
            out.append(f"S1：{n} の重みの記録が P_E の Σ の重みと違う")
        if rec["sigma_end_sha256"] != M.M42.sigma_sha256(s):
            out.append(f"{n}：P_E の Σ の SHA-256 が値と合わない")


def _op12(run, exp: Expected, out) -> None:
    """SE-T12：B′ 3 本の全 Unit の発火・層 A・層 B・感覚の出来事と、P_E の Σ の値の全体（来歴のログを除く）が、対応する本体と同じ。
    B′ に足した記録がない（記録の形の確認と OP2 の介入の履歴）。"""
    for r_name, b_name in M.RERUN_OF.items():
        r, m = run["bodies"][r_name], run["bodies"][b_name]
        for key in ("activity", "sensory", "layer_a", "layer_b", "delta_log"):
            if r[key] != m[key]:
                out.append(f"{r_name} の {key} が {b_name} と違う")
        if AS1.sigma_diff(r["sigma_end"], m["sigma_end"]) or r["sigma_end_sha256"] != m["sigma_end_sha256"]:
            out.append(f"{r_name} の P_E の Σ が {b_name} と違う")


def layer_a_problems(layer_a: list, wins: list, roles: Mapping) -> list[str]:
    """層 A の窓ごとの欄の整合（番号・区間・結末・勝った源と行動 ID・決定と出した Pulse）。"""
    problems = []
    action_of = {roles["source1"]: "A1", roles["source2"]: "A2"}
    if [r["window"] for r in layer_a] != [k for k, _a, _b in wins]:
        return ["窓の番号が予定と違う"]
    for r, (k, a, b) in zip(layer_a, wins):
        o, d = r["outcome"], r["decision_pulse"]
        if (r["open"], r["close"]) != (a, b) or o not in OUTCOMES:
            problems.append(f"窓 {k}：区間か結末が違う")
            continue
        inside = d is not None and a <= d <= b
        if o in M.RULES:
            ok = inside and r["action"] == o and action_of.get(r["winner_unit"]) == o and r["emit_pulse"] == d + 1 \
                and r["emitted"] is True
        elif o == M.A.TIE:
            ok = inside and r["winner_unit"] is None and r["action"] is None and r["emit_pulse"] is None \
                and r["emitted"] is False
        else:
            ok = d is None and r["winner_unit"] is None and r["action"] is None and r["emit_pulse"] is None \
                and r["emitted"] is False
        if not ok:
            problems.append(f"窓 {k}：結末と記録の欄が合わない")
    return problems


def _minus(a, b):
    return None if a is None or b is None else a - b


def written_out(s: Mapping) -> dict:
    """T・S・I の定義の書き下し（study3_analysis.quantities と独立に書く。OP13 の照合だけに使う）。"""
    def d(a, b):
        return _minus(s[a], s[b])

    def add(x, y):
        return None if x is None or y is None else x + y
    q = {"T": {}, "S": {}}
    for w, g in (("W_C", "K4WC"), ("W_R", "K4WR")):
        t1 = d(f"G_{g}_A1_Wc", f"G_{g}_A1_Wd")          # 背景 A1：W^{A1} は自分（Wc）、W^{A2} は移植（Wd）
        t2 = d(f"G_{g}_A2_Wd", f"G_{g}_A2_Wc")          # 背景 A2：W^{A1} は移植（Wd）、W^{A2} は自分（Wc）
        s1, s2 = d(f"G_{g}_A1_X1", f"G_{g}_A1_X2"), d(f"G_{g}_A2_X1", f"G_{g}_A2_X2")
        q["T"][w] = {"A1": t1, "A2": t2, "sum": add(t1, t2)}
        q["S"][w] = {"A1": s1, "A2": s2, "sum": add(s1, s2)}
    q["I"] = {k: _minus(q["T"]["W_R"][k], q["T"]["W_C"][k]) for k in ("sum", "A1", "A2")}
    return q


def _op13(run, exp: Expected, out) -> None:
    """OP13 の技術の部分：保存した層 A の窓ごとの欄が整合し、層 A から数えた窓ごとの行動 ID が層 B の意図の記録と一対一で、
    終わりの Σ の SHA-256 が値と合う（量を計算しない。量の照合は arithmetic_problems）。"""
    plan = exp.plan
    wins = [tuple(w) for w in windows(plan)]
    for n in M.SYSTEMS:
        rec = record_of(run, n)
        roles = run["roles"][config_of(n)]
        if layer_a_problems(rec["layer_a"], wins[:len(reached(plan, n))], roles):
            out.append(f"{n}：層 A の記録が整合しない")
            continue
        from_b: dict[int, str] = {}
        for p, _did, _src, act in rec["layer_b"]:
            k = next((k for k, a, b in wins if a <= p - 1 <= b), None)
            if k is None or k in from_b:
                out.append(f"{n}：層 B に、窓の決定に対応しない意図か、同じ窓の二つ目の意図がある")
                break
            from_b[k] = act
        else:
            if from_b != {r["window"]: r["outcome"] for r in rec["layer_a"] if r["outcome"] in M.RULES}:
                out.append(f"{n}：層 A から数えた窓ごとの行動 ID が、層 B の意図の記録と違う")
        if rec["sigma_end_sha256"] != M.M42.sigma_sha256(rec["sigma_end"]):
            out.append(f"{n}：終わりの Σ の SHA-256 が値と合わない")


def written_out_weights(run: Mapping) -> dict:
    """δ_C・Δ・δ_R の定義の書き下し（study3_analysis と独立に、P_E の Σ の接続の値から、Unit の ID で直接読む）。"""
    out: dict = {"delta_C": {}, "delta_R": {}}
    for key, g in (("W_C", "K4WC"), ("W_R", "K4WR"), ("K3", "K3WC")):
        r = run["roles"]["K3" if g == "K3WC" else "K4"]
        sig = {c: run["bodies"][f"B_{g}_{c}"]["sigma_end"]["connections"] for c in M.RULES}

        def w(c: str, a: str, b: str, sig: dict = sig) -> Fraction:
            return Fraction(sig[c][f"{a}.main->{b}"]["weight"])
        q1 = w("A1", r["cue"], r["source1"]) - w("A2", r["cue"], r["source1"])
        q2 = w("A1", r["cue"], r["source2"]) - w("A2", r["cue"], r["source2"])
        out["delta_C"][key] = {"q1": q1, "q2": q2, "delta": q1 - q2}
        if key != "K3":
            r1 = w("A1", "s4", r["source1"]) - w("A2", "s4", r["source1"])
            r2 = w("A1", "s4", r["source2"]) - w("A2", "s4", r["source2"])
            out["delta_R"][key] = {"r1": r1, "r2": r2, "delta": r1 - r2}
    out["Delta"] = out["delta_C"]["W_R"]["delta"] - out["delta_C"]["W_C"]["delta"]
    return out


def arithmetic_problems(run: Mapping, exp: Expected) -> list[str]:
    """OP13 の算術の照合（解析の段で、全個体の技術の確認と封印の照合がすべて通った後にだけ呼ぶ）。

    保存した層 A から数え直した s から、T・S・I を定義の書き下しと解析の関数の二つの道で計算して照らす。P_E の Σ から書き下した
    δ_C（三つ）・Δ・δ_R を、境界の記録の W から計算する解析の値と照らす。構造的な 0（k* なし）・構造上の恒等（12 本がビット単位で
    一致）の個体では T が 0（か NA）で、区分が前提と合うことを確かめる。返すのは合わなかった理由だけ（値を返さない・残さない）。
    """
    out: list[str] = []
    plan = exp.plan
    s = {n: AN.share(AN.counts(run["clones"][n]["layer_a"], plan.e_windows + 1, plan.count)) for n in M.CLONES}
    q = AN.quantities(s)
    if q != written_out(s):
        out.append("層 A から数え直した s からの T・S・I が、定義を書き下した計算と違う")
    ind = AN.individual(run)
    if ind["s"] != s or {k: ind[k] for k in ("T", "S", "I")} != {k: q[k] for k in ("T", "S", "I")}:
        out.append("解析の 1 個体の s・T・S・I が、数え直した s からの量と違う")
    wo = written_out_weights(run)
    if any(ind["delta_C"][k] != wo["delta_C"][k] for k in ("W_C", "W_R", "K3")):
        out.append("P_E の Σ から書き下した δ_C が、境界の記録の W からの解析の δ_C と違う")
    if ind["Delta"] != wo["Delta"]:
        out.append("P_E の Σ から書き下した Δ が、解析の Δ と違う")
    if any(ind["delta_R"][k] != wo["delta_R"][k] for k in ("W_C", "W_R")):
        out.append("P_E の Σ から書き下した δ_R が、解析の δ_R と違う")
    for world in ("W_C", "W_R"):
        g = M.WORLD_GROUP[world]
        k_star = AN.k_star(run["bodies"][f"B_{g}_A1"]["layer_a"], plan.e_windows)
        identity = AN.bitwise_equal(run["boundary"]["W"][f"B_{g}_A1"], run["boundary"]["W"][f"B_{g}_A2"])
        total = q["T"][world]["sum"]
        if (k_star is None or identity) and total not in (None, 0):
            out.append(f"{world}：構造的な 0・恒等の前提（k* なし、または 12 本がビット単位で一致）なのに T が 0 でない")
        want = ("undefined" if total is None else "structural_zero" if k_star is None else
                "structural_identity" if identity else None)
        cls = ind["class_T"][world]
        if want is not None and cls != want:
            out.append(f"{world}：T の区分が前提（NA・k* なし・恒等）と合わない")
        if want is None and cls in ("structural_zero", "structural_identity"):
            out.append(f"{world}：構造の札の前提が確かめられない")
        if ind["class_S"][world] in ("structural_zero", "structural_identity"):
            out.append(f"{world}：S に構造の札が付いている")
    return out


def _op14(seed: int, exp: Expected, out) -> None:
    """seed がこの段の範囲の中で、ほかの予約・使用済みの範囲と重ならない（走らせる前の全 branch・履歴の照合は study3.py）。"""
    if seed not in exp.seeds:
        out.append("seed がこの段の範囲の外")
    if any(lo <= seed <= hi for lo, hi in exp.forbidden):
        out.append("seed がほかの予約・使用済みの範囲と重なる")
