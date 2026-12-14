"""PYTEST_DONT_REWRITE

実験 0045 ③ の道具の契約テストのうち、合成の seed で脳を組み立てて走らせるもの（固定の設計の operation_checks の contract_only、
事前登録の structural_silence.use）。

【走らせる条件】道具の静的審査の後の、別の明示の技術の GO の後だけ（ChatGPT さん 2026-12-14：合成 seed の契約テストは別の GO）。
走らせるのは `experiments/0045_k4_forward_gate/run_study3_contract.py` だけ（GO の commit・正本・範囲の照合・決めたコマンド・
出力の封印。外に出すのはテストの名前と結末だけ）。環境変数 ANIMA_0045_STUDY3_CONTRACT_SEEDS は、誤って集めないための補助で、
GO ではない。PYTEST_DONT_REWRITE は assert の式の値だけを隠す。assert の後ろの文は検査や系の名前だけにし、軌道の値を入れない。

【seed】契約テストの合成の範囲（39301〜39399）のうち、関門の契約テスト（#222：39301〜39303 の本体、39301〜39330 の出生、
39399 の宣言の予定）が使っていない番号だけを、この用途にだけ使う。個体の選び方は番号だけで決まり、結果を見て seed・予定・
テストを変えない。失敗の後の技術の確かめの再実行は、同じ用途で、新しい GO の後だけ。
- SEEDS（39331〜39333）：短い予定の個体（記録の道・全確認・壊した記録・SE-T9・SE-T11・補題 L1-K4・L2-K4・札の取り下げ）
- FORMAL_SEED（39334）：宣言の予定（P_E ＝ 1,065、終わり 2,072）の 29 系の 1 個体で、全確認
- CORNER_SEEDS（39335・39336）：Unit の値を範囲の角に置いた合成の個体（S-1-K4・S-1・L1-K4・L2-K4・札の規則）

【表示しない量】s・n_U・T・S・I・δ・Δ・k*・札の数・選択の数・結果の刺激の数・発火の数・重み・痕跡は、計算しても表示しない。
確かめるのは整合の真偽だけ。
"""

import copy
import dataclasses
import functools
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

CONTRACT_RANGE = "39301-39399"
pytestmark = pytest.mark.skipif(
    os.environ.get("ANIMA_0045_STUDY3_CONTRACT_SEEDS") != CONTRACT_RANGE,
    reason="合成の seed の実行は、道具の静的審査の後の別の技術の GO の後だけ（ChatGPT さん 2026-12-14）")

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments" / "0045_k4_forward_gate"


def _shared(name: str, path: Path):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


C = _shared("study3_checks_0045", EXP / "study3_checks.py")
AN, M = C.AN, C.M
S3 = _shared("study3_0045_seed_test", EXP / "study3.py")
K4, A, AS1 = M.K4, M.A, M.AS1

SEEDS = (39331, 39332, 39333)
FORMAL_SEED = 39334
CORNER_SEEDS = (39335, 39336)
ALL_SEEDS = SEEDS + (FORMAL_SEED,) + CORNER_SEEDS
TEST_PLAN = M.M42.Plan(30, 80, 14, 2, 60, 2, 7)          # 道具の確かめ用の短い予定（関門の契約テストと同じ形。P_E ＝ 589）
DECL = json.loads((EXP / "gate_declaration.json").read_text(encoding="utf-8"))
FIXED = json.loads((EXP / "fixed_before_gate.json").read_text(encoding="utf-8"))
FORMAL = M.plan_from(DECL, FIXED)
CHECKED = S3.checked_hashes(S3.CHECKED_FILES)
THETA, DRIVE = (0.45, 0.55), (0.072, 0.088)               # 出生の θ・c の範囲
EASY = (THETA[0], DRIVE[1])                                # 最も発火しやすい角
LAMBDA = 0.85


def _meta(seed: int) -> dict:
    return S3._record_meta("contract", seed, {"prereg_sha256": S3.PREREG_SHA256, "checked_files": CHECKED,
                                              "tool_files": S3.tool_file_hashes(ROOT), "measurement_commit": "contract"})


def expected(plan) -> "C.Expected":
    return C.make_expected(plan, "contract", ALL_SEEDS, [], S3.PREREG_SHA256, CHECKED, S3.tool_file_hashes(ROOT),
                           "contract")


def _inner(system, unit_id):
    u = system.app.units.get(unit_id)
    return u._inner if isinstance(u, A.CompetitionTap) else u


def _place(system, values: dict) -> None:
    """Unit の θ・c と初期の activity（上限 θ/2）を Pulse 0 に置く（契約テストだけ。0042 の CT-42-8 と同じ置き方）。"""
    roles = system.roles.as_dict()
    for role, (theta, c) in values.items():
        inner = _inner(system, roles[role])
        inner._dynamics = dataclasses.replace(inner._dynamics, threshold=theta, intrinsic_drive_per_second=c)
        inner.import_state(inner.export_state() | {"activity": theta / 2})


def silent_values() -> tuple[float, float]:
    """両方の世界と K3 で札が付く (θ, c)：g が −E^{W_R} − 10⁻⁶ になる（出生の範囲の中。10⁻⁹ の余裕より十分に下）。"""
    theta = THETA[1]
    c = (theta - float(AN.silence_bounds()["W_R"]) - 1e-6) * (1 - LAMBDA)
    assert DRIVE[0] <= c <= DRIVE[1], "silent corner inside the birth range"
    return theta, c


CORNERS = {"zero": lambda: {"source1": silent_values(), "source2": silent_values()},
           "silent_source1": lambda: {"source1": silent_values(), "source2": EASY, "cue": EASY},
           "silent_source2": lambda: {"source2": silent_values(), "source1": EASY, "cue": EASY}}


@functools.cache
def _measured(seed: int, plan, corner: str | None) -> bytes:
    if corner is None:
        return S3.record_bytes(_meta(seed), M.measure_individual(seed, plan))
    original = M.build_body

    def build(plan_, seed_, group, rule_c, *, log=None):         # 本番と同じ組み立てに、Pulse 0 で Unit の値を置くだけ
        s = original(plan_, seed_, group, rule_c, log=log)
        _place(s, CORNERS[corner]())
        return s
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(M, "build_body", build)
        return S3.record_bytes(_meta(seed), M.measure_individual(seed, plan))


def measured(seed: int, plan=TEST_PLAN, corner: str | None = None) -> dict:
    """実物の runtime を通した合成の個体の、封印と同じバイトから読んだ記録（返すのは新しい写し）。"""
    return S3.read_record(_measured(seed, plan, corner))


def failures(data: dict, seed: int, plan=TEST_PLAN, exp=None) -> list[str]:
    """解析の段と同じ順：技術の確認（check_individual）がすべて通ったときだけ、OP13 の算術の照合（arithmetic_problems）。"""
    exp = exp or expected(plan)
    found = sorted(k for k, v in C.check_individual(data, seed, exp).items() if v)
    if not found and C.arithmetic_problems(data["run"], exp):
        found = ["OP13"]
    return found


def rec(run: dict, name: str) -> dict:
    return C.record_of(run, name)


# ---- 記録の道が本体に触れない（B′ の c ＝ A2 への一般化） ---------------------------------------------------------

@pytest.mark.parametrize("group", ["K4WC", "K4WR", "K3WC"])
@pytest.mark.parametrize("rule_c", ["A1", "A2"])
@pytest.mark.parametrize("seed", SEEDS)
def test_recording_does_not_touch_the_bodies_for_either_rule(seed, rule_c, group) -> None:
    """測定の道（来歴のログの種類を絞る・E の窓を 1 Pulse ずつ進める・k* の Σ を書き出す）で P_E まで進めた本体が、既定の組み立て
    で一度に進めた本体と、発火・感覚・層 A・層 B・来歴の意図・P_E の Σ の全体で同じ（規則 c に依らない）。"""
    plan = TEST_PLAN
    first = M.build_body(plan, seed, group, "A1", log=AS1.AS1Log(keep=M.M42.LOG_KEEP))
    probe = M.M42._Probe(True, plan.e_windows)
    M.M42._advance_body(first, plan.p_e, plan, {"first_intent": None}, probe)
    recorded = first
    if rule_c == "A2":
        recorded = M.build_body(plan, seed, group, "A2", log=AS1.AS1Log(keep=M.M42.LOG_KEEP))
        M.M42._advance_body(recorded, plan.p_e, plan, {"first_intent": None},
                            M.M42._Probe(False, plan.e_windows, probe.dump_at))
    plain = M.build_body(plan, seed, group, rule_c)
    K4.advance_to(plain.app, plan.p_e)
    assert recorded.log.activity() == plain.log.activity(), "activity"
    assert recorded.log.sensory() == plain.log.sensory(), "sensory"
    assert recorded.decider.records == plain.decider.records, "layer A"
    assert recorded.world.intents == plain.world.intents, "layer B"
    assert sorted(M.M42._intent_log(recorded)) == sorted(M.M42._intent_log(plain)), "intent log"
    assert not AS1.sigma_diff(M.M42._sigma(recorded), M.M42._sigma(plain)), "sigma at P_E"


# ---- 操作の確認が実物の記録で通る ----------------------------------------------------------------------------------

@pytest.mark.parametrize("seed", SEEDS)
def test_a_short_individual_passes_every_operation_check(seed) -> None:
    assert failures(measured(seed), seed) == [], "operation checks"


def test_the_declared_plan_individual_passes_every_operation_check() -> None:
    """宣言の予定（本番と同じ区間・29 系）の 1 個体が、量の照合を含む全確認（OP2〜OP14）を通る。"""
    data = measured(FORMAL_SEED, FORMAL)
    assert data["run"]["plan"] == dataclasses.asdict(FORMAL), "formal plan"
    assert failures(data, FORMAL_SEED, FORMAL) == [], "operation checks"


# ---- 壊した記録は、名前の確認で止まる ----------------------------------------------------------------------------

def _first_key(d: dict) -> str:
    return sorted(d)[0]


def _break_records(run, meta):
    del run["clones"]["G_K4WR_A2_X2"]


def _break_op2_meta(run, meta):
    meta["prereg_sha256"] = "0" * 64


def _break_op2_destination(run, meta):
    rec(run, "G_K4WR_A1_Wc")["world_end"]["rule"]["consequence_receptor"] = run["roles"]["K4"]["cue_receptor"]


def _break_op3(run, meta):
    r = rec(run, "G_K4WC_A1_Wc")
    r["layer_b"].append([TEST_PLAN.end, "fake-delta", run["roles"]["K4"]["source1"], "A1"])


def _break_op4(run, meta):
    units = run["bodies"]["B_K4WC_A2"]["sigma_0"]["units"]
    units[_first_key(units)]["fire_count"] += 1


def _break_op5(run, meta):
    rec(run, "B_K4WC_A1")["sensory"].append([1, f"receptor.x{run['roles']['K4']['source1'][1:]}"])


def _break_op6(run, meta):
    run["boundary"]["steps"].pop(10)


def _break_op7(run, meta):
    row = rec(run, "G_K4WC_A2_X1")["pulse_weights"][3][1]
    row[0] = row[0] + 0.001 if row[0] < 0.005 else row[0] - 0.001


def _break_op8(run, meta):
    rec(run, "G_K4WR_A2_tr")["activity"].append([TEST_PLAN.end, "s4"])


def _break_op9(run, meta):
    units = rec(run, "G_K4WC_A1_Wd")["sigma_after_first"]["units"]
    units[_first_key(units)]["adaptation"] += 1e-3


def _break_op10(run, meta):
    run["X"]["X1"][_first_key(run["X"]["X1"])] = 0.5


def _break_op11(run, meta):
    run["bodies"]["Bp_K4WR_A1"]["sigma_end"]["exit"]["cursor"] += 1


def _break_op12(run, meta):
    run["bodies"]["Bp_K3WC_A1"]["activity"].append([1, "s1"])


def _break_op13(run, meta):
    run["clones"]["G_K4WR_A1_Wd"]["sigma_end_sha256"] = "0" * 64


MUTATIONS = {"records": (_break_records, "records"), "OP2_meta": (_break_op2_meta, "OP2"),
             "OP2_destination": (_break_op2_destination, "OP2"), "OP3": (_break_op3, "OP3"), "OP4": (_break_op4, "OP4"),
             "OP5": (_break_op5, "OP5"), "OP6": (_break_op6, "OP6"), "OP7": (_break_op7, "OP7"), "OP8": (_break_op8, "OP8"),
             "OP9": (_break_op9, "OP9"), "OP10": (_break_op10, "OP10"), "OP11": (_break_op11, "OP11"),
             "OP12": (_break_op12, "OP12"), "OP13": (_break_op13, "OP13"), "OP14": (None, "OP14")}


@pytest.mark.parametrize("mutation", list(MUTATIONS))
def test_each_broken_record_is_stopped_by_its_named_check(mutation) -> None:
    data = measured(SEEDS[0])
    assert failures(data, SEEDS[0]) == [], "unbroken record"
    fn, check = MUTATIONS[mutation]
    if fn is None:                                          # OP14：この段の範囲の外の seed
        exp = dataclasses.replace(expected(TEST_PLAN), seeds=tuple(s for s in ALL_SEEDS if s != SEEDS[0]))
        assert check in failures(data, SEEDS[0], exp=exp), check
        return
    fn(data["run"], data["meta"])
    assert check in failures(data, SEEDS[0]), check


# ---- SE-T9：12 本を止めた区間では、痕跡は軌道に効かない --------------------------------------------------------------

@pytest.mark.parametrize("group", ["K4WC", "K4WR"])
@pytest.mark.parametrize("seed", SEEDS)
def test_frozen_traces_do_not_move_the_trajectory(seed, group) -> None:
    """P_E の複製の 12 本を FREEZE（advance）と FREEZE（hold）で止めて終わりまで進めると、発火・感覚・層 A・層 B が同じで、
    Σ の違いは痕跡と介入の扱いだけ（0037 の命題 Q2-5。0042 の SE-T9 と同じ）。"""
    plan = TEST_PLAN
    body = M.build_body(plan, seed, group, "A1", log=AS1.AS1Log(keep=M.M42.LOG_KEEP))
    K4.advance_to(body.app, plan.p_e)
    twelve = frozenset(M.M42._weights(body))
    runs = []
    for policy in (AS1.ADVANCE, AS1.HOLD):
        s = K4.clone(body)
        s.declare([AS1.Intervention(AS1.FREEZE, twelve, policy)], label="S4")
        K4.advance_to(s.app, plan.end)
        runs.append(s)
    a, b = runs
    assert a.log.activity() == b.log.activity() and a.log.sensory() == b.log.sensory(), "firing and sensory"
    assert a.decider.records == b.decider.records and a.world.intents == b.world.intents, "layers A and B"
    for path in AS1.sigma_diff(M.M42._sigma(a), M.M42._sigma(b)):
        p = tuple(path)
        assert (p[0] == "connections" and p[2] in ("pre_trace", "post_trace")) or p[0] == "interventions", "only traces"
    assert M.M42._weights(a) == M.M42._weights(b), "weights"


# ---- SE-T11：札の入れ替え ----------------------------------------------------------------------------------------

def swap_labels(run: dict) -> dict:
    """源 1 と源 2（A1 と A2）の札を入れ替えた記録：規則 c ＝ A1 の本体は A2 の本体に、X1 は X2 に、窓の結末の A1・A2 も入れ替わる。"""
    out = copy.deepcopy(run)
    flip = {"A1": "A2", "A2": "A1"}

    def name_of(n: str) -> str:
        parts = n.split("_")
        if parts[0] == "B":
            return f"B_{parts[1]}_{flip[parts[2]]}"
        if parts[0] == "G":
            arm = {"X1": "X2", "X2": "X1"}.get(parts[3], parts[3])
            return f"G_{parts[1]}_{flip[parts[2]]}_{arm}"
        return n

    def flip_layer(layer):
        return [r | {"outcome": flip.get(r["outcome"], r["outcome"]), "action": flip.get(r["action"], r["action"])}
                for r in layer]
    out["bodies"] = {name_of(n): v for n, v in out["bodies"].items()}          # 写しの中だけで名と札を替える
    out["clones"] = {name_of(n): v for n, v in out["clones"].items()}
    for group in (out["bodies"], out["clones"]):
        for v in group.values():
            if "layer_a" in v:
                v["layer_a"] = flip_layer(v["layer_a"])
    out["boundary"]["W"] = {name_of(n): v for n, v in out["boundary"]["W"].items()}
    for cfg in ("K4", "K3"):
        r = out["roles"][cfg]
        r["source1"], r["source2"] = run["roles"][cfg]["source2"], run["roles"][cfg]["source1"]
    return out


@pytest.mark.parametrize("seed", SEEDS)
def test_the_label_swap_keeps_the_quantities_the_tool_computes(seed) -> None:
    """SE-T11：札を入れ替えた記録から道具が計算した T^W・S^W・I・δ_C（三つ）・Δ・δ_R と、区分は同じ。背景ごとの量は入れ替わる。"""
    run = measured(seed)["run"]
    a, b = AN.individual(run), AN.individual(swap_labels(run))
    for w in AN.WORLDS:
        assert a["T"][w]["sum"] == b["T"][w]["sum"] and a["S"][w]["sum"] == b["S"][w]["sum"], "T and S"
        assert a["T"][w]["A1"] == b["T"][w]["A2"] and a["T"][w]["A2"] == b["T"][w]["A1"], "per background T"
        assert a["S"][w]["A1"] == b["S"][w]["A2"] and a["S"][w]["A2"] == b["S"][w]["A1"], "per background S"
        assert a["class_T"][w] == b["class_T"][w], "class"
        assert a["delta_R"][w]["delta"] == b["delta_R"][w]["delta"], "delta_R"
    assert a["I"]["sum"] == b["I"]["sum"], "I"
    assert all(a["delta_C"][k]["delta"] == b["delta_C"][k]["delta"] for k in ("W_C", "W_R", "K3")), "delta_C"
    assert a["Delta"] == b["Delta"], "Delta"


# ---- 補題 L1-K4・L2-K4（Receptor の駆動の到着の発火と、再発火の間隔） --------------------------------------------------

def lemma_problems(run: dict, plan) -> list[str]:
    """L1-K4：Receptor の駆動が届く Unit（C、W_R の R）は到着の Pulse で発火し、到着でない発火は前の発火から 6 Pulse 以上離れる。
    L2-K4：届かない Unit（源、W_C の R）の続く発火は 6 Pulse 以上離れる。複製の記録は試しの区間だけなので、その最初の発火の
    前の発火は問わない。返すのは成り立たなかった系の名だけ。"""
    bad = []
    for n in M.SYSTEMS:
        r = rec(run, n)
        roles = run["roles"][C.config_of(n)]
        lo = plan.p_e + 1 if n in M.CLONES else 1
        hi = C.end_pulse(plan, n)
        units = ("s1", "s2", "s3", "s4") if C.config_of(n) == "K4" else ("s1", "s2", "s3")
        receptor = {roles["cue"]: roles["cue_receptor"]}
        if C.world_of(n) == "W_R":
            receptor["s4"] = "receptor.x4"
        events = C.expand_realized(r["world_end"])
        for u in units:
            fired = sorted(p for p, x in r["activity"] if x == u)
            arrivals = {p + 1 for p, x in events if x == receptor.get(u)} if u in receptor else set()
            if any(lo <= a <= hi and a not in fired for a in arrivals):
                bad.append(n)
                break
            if any(g - f < 6 for f, g in zip(fired, fired[1:]) if g not in arrivals):
                bad.append(n)
                break
    return bad


@pytest.mark.parametrize("seed", SEEDS)
def test_the_receptor_and_refire_lemmas_hold_in_every_system(seed) -> None:
    assert lemma_problems(measured(seed)["run"], TEST_PLAN) == [], "lemmas L1-K4 and L2-K4"


# ---- S-1-K4・S-1・札の規則（範囲の角。宣言の予定、両方の世界、移植・X1・X2・FREEZE を含む） ------------------------------

@pytest.mark.parametrize("silent", ["source1", "source2"])
def test_a_corner_source_never_fires_and_results_exist(silent) -> None:
    """一方の源を g ＜ −E^{W_R} − 10⁻⁶ に、もう一方の源と手がかりの Unit を最も発火しやすい角に置いた個体を、宣言の予定で
    measure_individual に通す。札は両方の世界と K3 で付き、札の源は 29 系のどれでも発火しない（違反なし）。結果があること：
    もう一方の源はどの系でも発火し、どの複製にも試しの区間の決まった窓があり、規則 c がその行動の本体と複製には結果の刺激がある。
    T と S は両方の世界で定まり 0。補題 L1-K4・L2-K4 も成り立つ（真偽だけ）。"""
    run = measured(CORNER_SEEDS[0], FORMAL, f"silent_{silent}")["run"]
    firing = "source2" if silent == "source1" else "source1"
    action = {"source1": "A1", "source2": "A2"}[firing]
    ind = AN.individual(run)
    for key in ("W_C", "W_R", "K3"):
        assert ind["silence"]["labels"][key] == {silent: True, firing: False}, "labels"
        assert ind["silence"]["violations"][key] == [], "violations"
    for n in M.SYSTEMS:
        roles = run["roles"][C.config_of(n)]
        fired = {u for _p, u in rec(run, n)["activity"]}
        assert roles[silent] not in fired and roles[firing] in fired, n
    for n in M.CLONES:
        u_windows = [r for r in rec(run, n)["layer_a"] if r["window"] > FORMAL.e_windows]
        assert any(r["outcome"] == action for r in u_windows), n
        assert all(r["outcome"] in (action, A.NONE) for r in u_windows), n
    for g in M.GROUPS:
        assert any(r[1] == A.CONSEQUENCE for r in run["bodies"][f"B_{g}_{action}"]["world_end"]["reserved"]), g
    for g in M.K4_GROUPS:
        assert any(r[1] == A.CONSEQUENCE and r[3] > FORMAL.p_e
                   for r in run["clones"][f"G_{g}_{action}_Wc"]["world_end"]["reserved"]), g
    for w in AN.WORLDS:
        assert ind["T"][w]["sum"] == 0 and ind["S"][w]["sum"] == 0, w
    assert lemma_problems(run, FORMAL) == [], "lemmas"


def test_both_sources_silent_give_undefined_or_zero_without_any_source_firing() -> None:
    """両方の源を札の角に置いた個体（短い予定）：どの系でも源は発火せず、手がかりの Unit は発火する。決まった窓がないので s は
    定まらず、T と S はどちらの世界でも定まらない（NA。0 に潰さない）。札は両方の源に付き、違反はない。"""
    run = measured(CORNER_SEEDS[1], TEST_PLAN, "zero")["run"]
    for n in M.SYSTEMS:
        roles = run["roles"][C.config_of(n)]
        fired = {u for _p, u in rec(run, n)["activity"]}
        assert roles["source1"] not in fired and roles["source2"] not in fired, n
    assert any(run["roles"]["K4"]["cue"] in {u for _p, u in rec(run, n)["activity"]} for n in M.SYSTEMS), "cue fires"
    ind = AN.individual(run)
    for w in AN.WORLDS:
        assert ind["class_T"][w] == "undefined" and ind["class_S"][w] == "undefined", w
    for key in ("W_C", "W_R", "K3"):
        assert ind["silence"]["labels"][key] == {"source1": True, "source2": True}, key
        assert ind["silence"]["violations"][key] == [], key
    assert lemma_problems(run, TEST_PLAN) == [], "lemmas"


def test_a_label_violation_withdraws_the_labels_without_changing_the_judgment() -> None:
    """記録の上だけで源 1 の出生の値を札の角にする。源 1 がその世界の系で発火していれば違反として数え、その世界の札の報告を
    取り下げる。判定（J_T）と T の区分は札に依らない。"""
    run = measured(SEEDS[0])["run"]
    base = AN.individual(run)
    edited = copy.deepcopy(run)
    src = edited["roles"]["K4"]["source1"]
    d = edited["bodies"]["B_K4WC_A1"]["sigma_0"]["units"][src]["dynamics"]
    d["threshold"], d["intrinsic_drive_per_second"] = silent_values()
    ind = AN.individual(edited)
    for w in AN.WORLDS:
        fired = any(u == src for n in M.SYSTEMS if f"_{AN.WORLD_GROUP[w]}_" in n for _p, u in rec(run, n)["activity"])
        assert ind["silence"]["labels"][w]["source1"] is True, w
        assert ind["silence"]["violations"][w] == (["source1"] if fired else []), w
        assert ind["class_T"][w] == base["class_T"][w], w
    prereg = AN.load_prereg()
    with_labels, without = AN.aggregate({1: ind}, prereg), AN.aggregate({1: base}, prereg)
    assert with_labels["J_T"] == without["J_T"], "judgment does not depend on labels"
    for w in AN.WORLDS:
        withdrawn = bool(ind["silence"]["violations"][w])
        assert with_labels["descriptions"]["silence"]["labels_withdrawn"][w] is withdrawn, w
