"""実験 0045 ③ の測定（fixed_before_gate.json v0.2 の systems_per_individual・boundary、study3_preregistration.json v0.2）。

【この PR では走らせない】③ の道具の PR。脳と seed を動かすのは、合成の seed の契約テスト（静的審査の後の別の GO）と、
容量の試験・盲検の smoke・本番（それぞれ別の GO と承認の記録）だけ。

1 個体で 29 系（固定の設計の systems_per_individual。名前は道具の側で決める）：
- 本体 6 本（出生から P_E ＝ 1,065 まで）：B_K4WC_A1・B_K4WC_A2・B_K4WR_A1・B_K4WR_A2・B_K3WC_A1・B_K3WC_A2
  （K3 の 2 本は W_C だけの橋渡しで、重みだけを使う）
- B′ 3 本（P_E まで、足す記録なし）：Bp_K4WC_A1・Bp_K4WR_A1・Bp_K3WC_A1
- 複製 20 本（P_E から 2,072 まで）：K4 の背景 (W, c) ごとに 5 本 G_<W>_<c>_<腕>。腕は Wc（移植しない）・Wd（同じ世界の
  もう一方の本体の 12 本へ移植）・tr（自分の値への移植）・X1・X2（人工の端）

境界の操作（固定の設計の boundary.order_0042_S0_S5。0042 の measure.py の S0〜S5 の形を 29 系に延ばしたもの）：
- S0：9 本の本体（B′ を含む）を P_E まで進める。本体は 0042 と同じく、組み立てた直後の Σ（Σ_0）と、E の最初の決まった
  窓 k* の意図の Pulse の処理の後の Σ を書き出す（k* は B_<g>_A1 の層 A から見つけ、B_<g>_A2 は同じ Pulse で書き出す）。
  B′ は、関門の本体と同じ組み立てと既定の来歴のログで、P_E まで一度に進め、P_E の後にだけ記録を読む
- S1：6 本の本体の重み（K4 は 12 本、K3 は 6 本）と、P_E の記録（Σ の値の全体を含む）を読む。本体はここで止める
- S2：K4 の各本体から 5 本ずつ、計 20 本を丸ごと複製する（AS2b の clone）
- S3：移植する（介入の状態が空のとき。Wc は移植しない）。20 本の Σ (a)
- S4：各複製で、一度の宣言で 12 本を FREEZE（advance）。20 本の Σ (b)
- S5：20 本を 1 Pulse ずつ 2,072 まで進め、各 Pulse の処理の後の 12 本の重みを実測して記録する。Pulse 1,066 の処理の後の
  Σ（OP9）と、終わりの記録を書き出す
S1〜S4 のあいだに Pulse を進めない。

生の記録だけを返す。s・T・S・I・δ・札・判定の量は計算しない（study3_analysis.py）。操作の確認は study3_checks.py。
Core・設計図・Unit の力学・可塑性の規則・既存の道具（k4.py・as2b.py・as1.py・0042 の measure.py・gate.py）は変えず、
import して使う（写して直さない）。
"""

import importlib.util
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


K4 = _load("k4_for_0045_study3", HERE / "k4.py")
M42 = _load("measure_0042_for_0045_study3", REPO / "experiments" / "0042_as2b_rule_weight_transplant" / "measure.py")
A = K4.AS2B
AS1 = K4.AS1

# ---- 系の名前（固定の設計の systems_per_individual の順） ---------------------------------------------------------

GROUPS = {"K4WC": ("K4", "W_C"), "K4WR": ("K4", "W_R"), "K3WC": ("K3", "W_C")}      # 本体の組：(設計図, 世界)
K4_GROUPS = ("K4WC", "K4WR")
WORLD_GROUP = {"W_C": "K4WC", "W_R": "K4WR"}
RULES = tuple(A.ACTION_IDS)                                                        # 規則 c ＝ A1・A2
ARMS = ("Wc", "Wd", "tr", "X1", "X2")
BODIES = tuple(f"B_{g}_{c}" for g in GROUPS for c in RULES)
RERUNS = tuple(f"Bp_{g}_A1" for g in GROUPS)
CLONES = tuple(f"G_{g}_{c}_{arm}" for g in K4_GROUPS for c in RULES for arm in ARMS)
SYSTEMS = BODIES + RERUNS + CLONES                                                  # 29 系
GROUP_OF = {n: n.split("_")[1] for n in SYSTEMS}
RULE_OF = {n: n.split("_")[2] for n in SYSTEMS}
ARM_OF = {n: n.split("_")[3] for n in CLONES}
BACKGROUND = {n: f"B_{GROUP_OF[n]}_{RULE_OF[n]}" for n in CLONES}                  # 複製の元の本体
RERUN_OF = {f"Bp_{g}_A1": f"B_{g}_A1" for g in GROUPS}                             # B′ → 対応する本体
S4_LABEL = "S4"


def other_rule(c: str) -> str:
    return RULES[1] if c == RULES[0] else RULES[0]


def target_of(name: str) -> str | None:
    """複製の系の S3 の移植の先（W:<本体の名> か X1・X2）。Wc は移植しない（None）。"""
    g, c, arm = GROUP_OF[name], RULE_OF[name], ARM_OF[name]
    return {"Wc": None, "Wd": f"W:B_{g}_{other_rule(c)}", "tr": f"W:B_{g}_{c}", "X1": "X1", "X2": "X2"}[arm]


TRANSPLANTS = {n: target_of(n) for n in CLONES if target_of(n) is not None}


def frozen_value_of(name: str) -> str:
    """複製の系の、試しの区間で FREEZE が保つ 12 本（Wc は自分の本体の値。ほかは移植の先）。"""
    return target_of(name) or f"W:B_{GROUP_OF[name]}_{RULE_OF[name]}"


# ---- 区間（関門の宣言 v0.2 と固定の設計の P_E から） ------------------------------------------------------------

def plan_from(decl: dict, fixed: dict) -> "M42.Plan":
    """関門の宣言の予定・o・W・L と、固定の設計の P_E から Plan（0042 の measure.Plan）を作り、固定の数と照らす。

    e（E の窓の数）は P_E ＝ c_(e＋1) − 1 から決める。本体の長さ（b_K ＋ L）が宣言の本体の Pulse、複製の試しが窓 e＋1〜K、
    1 個体の Pulse の数が固定の設計の pulses_per_individual と同じことを確かめる（違えば止める。読み替えない）。
    """
    cp, s, w = decl["schedule"]["cue_pulses"], decl["schedule"], decl["world"]
    p_e = fixed["boundary"]["P_E"]
    e, rest = divmod(p_e + 1 - cp["first"], cp["spacing"])
    if rest:
        raise ValueError("P_E が手がかりの直前の Pulse ではない")
    plan = M42.Plan(cp["first"], cp["spacing"], cp["count"], s["window_offset_o"], s["window_length_W"], w["delay_L"], e)
    M42.check_plan(plan)
    per = fixed["systems_per_individual"]["pulses_per_individual"]
    problems = []
    if plan.p_e != p_e or plan.end != decl["bodies"]["pulses"]:
        problems.append("P_E・本体の長さ")
    if per != {"bodies": (len(BODIES) + len(RERUNS)) * p_e, "clones": len(CLONES) * (plan.end - p_e),
               "total": (len(BODIES) + len(RERUNS)) * p_e + len(CLONES) * (plan.end - p_e)}:
        problems.append("1 個体の Pulse の数")
    if len(fixed["systems_per_individual"]["bodies_to_P_E"]) != len(BODIES) or \
            len(fixed["systems_per_individual"]["non_interference_B_prime_to_P_E"]) != len(RERUNS):
        problems.append("本体・B′ の数")
    if problems:
        raise ValueError(f"区間が固定の設計と合わない: {problems}")
    return plan


def schedule_of(plan) -> "A.TrialSchedule":
    """k4.py が読む AS2b の TrialSchedule（0042 の Plan.schedule と同じ値）。"""
    return A.TrialSchedule.periodic(first=plan.first, spacing=plan.spacing, count=plan.count, offset=plan.offset,
                                    length=plan.length)


# ---- 人工の端（固定の設計の X_values） --------------------------------------------------------------------------

def manifest_numbers(config: str = "K4") -> dict[str, float]:
    """設計図の可塑性の w_min・w_max と、可塑の辺の初めの重み w0（どれも一つの値）。"""
    m = K4.expected_manifest(config)
    w0 = {p.weight for p in m.projections if p.plastic}
    if len(w0) != 1:
        raise ValueError("可塑の辺の初めの重みが一つでない")
    return {"w_min": float(m.plasticity.w_min), "w_max": float(m.plasticity.w_max), "w0": float(w0.pop())}


def cid(a: str, b: str) -> str:
    return f"{a}.main->{b}"


def extremes(roles: dict, numbers: dict[str, float] | None = None) -> dict[str, dict[str, float]]:
    """X1・X2 の 12 本（接続の ID → 値）。X1：C → 源 1 ＝ w_max、源 1 → C ＝ w_min、C → 源 2 ＝ w_min、源 2 → C ＝ w_max。
    X2 はその鏡。ほかの 8 本（源どうしの 2 本と R に関わる 6 本）は w0。"""
    n = numbers or manifest_numbers("K4")
    c, s1, s2 = roles["cue"], roles["source1"], roles["source2"]
    units = ("s1", "s2", "s3", "s4")
    base = {cid(a, b): n["w0"] for a in units for b in units if a != b}
    x1 = base | {cid(c, s1): n["w_max"], cid(s1, c): n["w_min"], cid(c, s2): n["w_min"], cid(s2, c): n["w_max"]}
    x2 = base | {cid(c, s1): n["w_min"], cid(s1, c): n["w_max"], cid(c, s2): n["w_max"], cid(s2, c): n["w_min"]}
    return {"X1": dict(sorted(x1.items())), "X2": dict(sorted(x2.items()))}


# ---- 測定 ----------------------------------------------------------------------------------------------------------

def build_body(plan, seed: int, group: str, rule_c: str, *, log=None):
    """関門の run_body と同じ組み立て（予定・L・規則 c・世界が応じる）。log を渡さなければ、関門と同じ既定の来歴のログ。"""
    config, world = GROUPS[group]
    kwargs = {} if log is None else {"log": log}
    return K4.build(seed, config=config, world=world, schedule=schedule_of(plan), delay=plan.delay, rule_c=rule_c,
                    respond=True, **kwargs)


def _manifest_record(system) -> dict:
    """組み立てた本体の Runtime の設計図の配線と脳の値（Pulse 0。読むだけ。OP2）。"""
    m = K4.runtime_manifest(system.app)
    return M42._jsonable({"wiring": K4.wiring_of_manifest(m), "brain_values": K4.brain_values_of_manifest(m)})


def measure_individual(seed: int, plan) -> dict:
    """1 個体の 29 系を走らせ、生の記録を返す（README §13、固定の設計の boundary の S0〜S5）。"""
    M42.check_plan(plan)
    p_e, end = plan.p_e, plan.end
    steps: list[list] = []
    records: dict[str, dict] = {}
    bodies = {}

    # ---- S0：6 本の本体を P_E まで（k* の Σ の目印つき）、B′ 3 本を P_E まで（足す記録なし） ----
    for g in GROUPS:
        probe = None
        for c in RULES:                                                   # A1 が k* を見つけ、A2 は同じ Pulse で書き出す
            name = f"B_{g}_{c}"
            bodies[name] = build_body(plan, seed, g, c, log=AS1.AS1Log(keep=M42.LOG_KEEP))
            records[name] = {"sigma_0": M42._sigma(bodies[name]), "first_intent": None,
                             "pulse0_manifest": _manifest_record(bodies[name])}
            probe = M42._Probe(True, plan.e_windows) if c == RULES[0] else \
                M42._Probe(False, plan.e_windows, probe.dump_at)
            M42._advance_body(bodies[name], p_e, plan, records[name], probe)
            steps.append(["S0", name, bodies[name].pulse, "advance_to", {"from": 0}])
    for name in RERUNS:
        rerun = build_body(plan, seed, GROUP_OF[name], RULE_OF[name])
        K4.advance_to(rerun.app, p_e)
        records[name] = M42._end_record(rerun)                            # P_E に着いた後にだけ読む
        steps.append(["S0", name, rerun.pulse, "advance_to", {"from": 0}])
        del rerun

    # ---- S1：本体の重みと P_E の記録（本体はここで止める） ----
    roles = {"K4": bodies["B_K4WC_A1"].roles.as_dict(), "K3": bodies["B_K3WC_A1"].roles.as_dict()}
    weights = {}
    for name in BODIES:
        weights[name] = M42._weights(bodies[name])
        records[name] |= M42._end_record(bodies[name])
        steps.append(["S1", name, bodies[name].pulse, "read_weights_and_sigma", None])
    order = {"K4": sorted(weights["B_K4WC_A1"]), "K3": sorted(weights["B_K3WC_A1"])}
    twelve = frozenset(order["K4"])
    if any(set(weights[n]) != set(order["K4" if n.startswith("B_K4") else "K3"]) for n in BODIES) or len(twelve) != 12:
        raise ValueError("本体の可塑の辺の組が設計図と合わない")
    for name in ("B_K3WC_A1", "B_K3WC_A2"):                              # K3 は重みだけを使う。複製しない
        del bodies[name]
    x = extremes(roles["K4"])
    values = {f"W:{n}": weights[n] for n in BODIES} | x

    # ---- S2：K4 の各本体から 5 本ずつ複製（このあいだに Pulse を進めない） ----
    clones = {}
    for name in CLONES:
        clones[name] = K4.clone(bodies[BACKGROUND[name]])
        steps.append(["S2", name, clones[name].pulse, "clone", {"from": BACKGROUND[name]}])
    bodies.clear()

    # ---- S3：移植（介入の状態が空のとき）。Σ (a) ----
    for name, key in TRANSPLANTS.items():
        state_before = M42._jsonable(clones[name].connections.export_intervention_state())
        clones[name].transplant(values[key])
        steps.append(["S3", name, clones[name].pulse, "transplant",
                      {"to": key, "intervention_state_at_transplant": state_before}])
    sigma_a = {name: M42._sigma(clones[name]) for name in CLONES}

    # ---- S4：12 本の FREEZE（advance）を一度の宣言で。Σ (b) ----
    for name in CLONES:
        clones[name].declare([AS1.Intervention(AS1.FREEZE, twelve, AS1.ADVANCE)], label=S4_LABEL)
        steps.append(["S4", name, clones[name].pulse, "declare", {"FREEZE": order["K4"], "trace_policy": AS1.ADVANCE}])
    sigma_b = {name: M42._sigma(clones[name]) for name in CLONES}

    # ---- S5：20 本を 1 Pulse ずつ終わりまで（各 Pulse の 12 本の重みを実測） ----
    clone_records = {}
    for name in CLONES:
        s = clones.pop(name)
        rec: dict = {"pulse_weights": []}
        M42._advance_each_pulse(s, p_e + 1, order["K4"], rec)
        rec["sigma_after_first"] = M42._sigma(s)                          # Pulse P_E ＋ 1 の処理の後（OP9）
        M42._advance_each_pulse(s, end, order["K4"], rec)
        clone_records[name] = rec | M42._end_record(s, clone=True)
        steps.append(["S5", name, s.pulse, "advance_to", {"from": p_e}])
        del s

    return {
        "seed": seed,
        "plan": asdict(plan),
        "roles": roles,
        "connection_order": order,
        "X": x,
        "bodies": records,
        "boundary": {"steps": steps, "W": weights, "sigma_a": sigma_a, "sigma_b": sigma_b},
        "clones": clone_records,
    }
