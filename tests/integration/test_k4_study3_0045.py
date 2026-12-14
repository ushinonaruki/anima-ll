"""実験 0045 ③ の道具の契約テストのうち、seed を使わないもの（脳を組み立てない・Pulse を進めない）。

- 固定の設計・事前登録の値：区間・29 系・移植の先・X1・X2・閾値の表・札の E と規則
- 量と判定の算術（手で作った s と、手で作った最小の記録）：T・S・I の定義と書き下しの一致、区分の順、SE-T11 の代数、J_T の境、
  E_T、Clopper–Pearson と五数（0042 と同じ計算）、結果の形（reporting_order）
- 操作の確認の部品：役の期待、層 A の整合、組の和、最初の分かれ、S0〜S5 の順、形の崩れた記録の fail-closed、盲検（測定の段で
  現象の量を計算しない）
- 段の監督（一時の bare の git を origin にする。測定と確認は偽物）：段の順、公開の出力、無効、札の前の拒否、一度だけ、失敗、
  資源の上限、解析は全確認の後にだけ量を計算する
- 共通の monitor：実効の cgroup（v1・v2・祖先）、読めないときの停止、止めた数と残った数、このセッションだけを止める
- 合成の seed の口：既定の名前（集めるだけ）、完全性の判定、範囲の既知の道
"""

import copy
import importlib.util
import json
import os
import random
import shutil
import signal
import subprocess
import sys
import time
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

import pytest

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
S3 = _shared("study3_0045_test", EXP / "study3.py")
MON = _shared("monitor_0045_test", EXP / "monitor_0045.py")
RC = _shared("run_study3_contract_0045_test", EXP / "run_study3_contract.py")
G = S3.G
DECL = json.loads((EXP / "gate_declaration.json").read_text(encoding="utf-8"))
FIXED = json.loads((EXP / "fixed_before_gate.json").read_text(encoding="utf-8"))
PREREG = json.loads((EXP / "study3_preregistration.json").read_text(encoding="utf-8"))
ROLES = {"cue": "s2", "source1": "s3", "source2": "s1"}     # 手で置いた役（脳を作らない）


# ---- 固定の設計の値 ----------------------------------------------------------------------------------------------

def test_the_six_checked_files_have_the_fixed_hashes() -> None:
    assert G.check_files(ROOT, S3.CHECKED_FILES)["preregistration"] == S3.PREREG_SHA256
    assert {n: d for n, (_r, d) in S3.CHECKED_FILES.items() if n != "preregistration"} == \
        {n: d for n, (_r, d) in G.CHECKED_FILES.items()}
    assert PREREG["binding"]["checked_files"] == {k: {"path": r, "sha256": d} for k, (r, d) in G.CHECKED_FILES.items()
                                                 if k != "declaration_0038"} | {
        "declaration_0038": {"path": G.CHECKED_FILES["declaration_0038"][0],
                             "sha256": G.CHECKED_FILES["declaration_0038"][1]}}


def test_the_plan_and_the_29_systems_follow_the_fixed_design() -> None:
    plan = M.plan_from(DECL, FIXED)
    assert plan == M.M42.Plan(41, 41, 50, 2, 19, 2, 25) and (plan.p_e, plan.end) == (1065, 2072)
    assert len(M.BODIES) == 6 and len(M.RERUNS) == 3 and len(M.CLONES) == 20 and len(M.SYSTEMS) == 29
    assert len(set(M.SYSTEMS)) == 29
    assert 9 * plan.p_e + 20 * (plan.end - plan.p_e) == 29725
    assert [(M.GROUPS[M.GROUP_OF[n]][0], M.GROUPS[M.GROUP_OF[n]][1], M.RULE_OF[n]) for n in M.BODIES] == \
        [(b["config"], b["world"], b["rule_c"]) for b in FIXED["systems_per_individual"]["bodies_to_P_E"]]
    assert [(M.GROUPS[M.GROUP_OF[n]][0], M.GROUPS[M.GROUP_OF[n]][1], M.RULE_OF[n]) for n in M.RERUNS] == \
        [(b["config"], b["world"], b["rule_c"]) for b in FIXED["systems_per_individual"]["non_interference_B_prime_to_P_E"]]
    assert all(M.GROUP_OF[n] in M.K4_GROUPS for n in M.CLONES)
    bad = copy.deepcopy(FIXED)
    bad["boundary"]["P_E"] = 1066
    with pytest.raises(ValueError):
        M.plan_from(DECL, bad)


def test_transplant_targets_and_frozen_values() -> None:
    for n in M.CLONES:
        g, c, arm = M.GROUP_OF[n], M.RULE_OF[n], M.ARM_OF[n]
        d = M.other_rule(c)
        want = {"Wc": None, "Wd": f"W:B_{g}_{d}", "tr": f"W:B_{g}_{c}", "X1": "X1", "X2": "X2"}[arm]
        assert M.target_of(n) == want and M.TRANSPLANTS.get(n) == want
        assert M.frozen_value_of(n) == (want or f"W:B_{g}_{c}")
        assert M.BACKGROUND[n] == f"B_{g}_{c}"
    assert len(M.TRANSPLANTS) == 16


def test_the_extremes_follow_the_fixed_x_values_and_keep_f1() -> None:
    nums = M.manifest_numbers("K4")
    assert nums == {"w_min": 0.0, "w_max": 0.01, "w0": 0.005} == M.manifest_numbers("K3")
    x = M.extremes(ROLES, nums)
    c, s1, s2 = ROLES["cue"], ROLES["source1"], ROLES["source2"]
    assert x["X1"][M.cid(c, s1)] == 0.01 and x["X1"][M.cid(s1, c)] == 0.0
    assert x["X1"][M.cid(c, s2)] == 0.0 and x["X1"][M.cid(s2, c)] == 0.01
    assert all(x["X2"][k] == (0.01 - v if k in {M.cid(c, s1), M.cid(s1, c), M.cid(c, s2), M.cid(s2, c)} else v)
               for k, v in x["X1"].items())
    for key in ("X1", "X2"):
        assert len(x[key]) == 12 and sum(1 for v in x[key].values() if v == 0.005) == 8
        assert C.pair_deviation(x[key], 0.01) == 0


# ---- 事前登録の値 ------------------------------------------------------------------------------------------------

def test_the_threshold_table_is_the_exact_binomial_and_matches_the_preregistration() -> None:
    table = AN.k_table(PREREG)
    assert sorted(table) == list(range(10, 201))
    assert table[10] == 9 and table[200] == 117
    assert AN.binom_upper_tail(10, 9) == Fraction(11, 1024) and AN.binom_upper_tail(10, 8) > Fraction(1, 80)
    assert all(AN.binom_upper_tail(m, table[m]) <= Fraction(1, 80) < AN.binom_upper_tail(m, table[m] - 1)
               for m in table)
    broken = copy.deepcopy(PREREG)
    broken["thresholds"]["table_runs"][0][2] = 8
    with pytest.raises(ValueError):
        AN.k_table(broken)


def test_the_silence_bounds_are_the_preregistered_values() -> None:
    e = AN.silence_bounds()
    assert float(e["W_C"]) == pytest.approx(0.063756835005, abs=1e-12)
    assert float(e["W_R"]) == pytest.approx(0.068422274452, abs=1e-12)
    assert float(e["K3"]) == pytest.approx(0.045027928961, abs=1e-12)
    assert all(isinstance(v, Fraction) for v in e.values())


def _unit(theta: float, c: float, decay: float = 0.85) -> dict:
    return {"dynamics": {"kind": "simple_activity", "decay_per_second": decay, "threshold": theta,
                         "refractory_pulses": 0, "intrinsic_drive_per_second": c, "adaptation_increment": 0.01,
                         "adaptation_tau_seconds": 300.0}}


def test_the_labeling_rule_uses_exact_values_and_the_margin() -> None:
    e = AN.silence_bounds()["W_R"]
    theta = 0.55
    below = (theta - float(e) - 1e-6) * 0.15
    near = (theta - float(e) - 2e-10) * 0.15
    assert AN.silence_label(_unit(theta, below), e) is True
    assert AN.silence_label(_unit(theta, near), e) is False                 # 境界が 10⁻⁹ の中：札を付けない
    assert AN.silence_label(_unit(theta, below, decay=0.86), e) is False    # 力学の値が設計図の形でない
    assert AN.silence_label(_unit(0.5, 0.08), e) is False
    assert AN.silence_label({"dynamics": None}, e) is False


# ---- 量と判定の算術 ----------------------------------------------------------------------------------------------

def _random_s(rng: random.Random, none_rate: float = 0.15) -> dict:
    return {n: (None if rng.random() < none_rate else Fraction(rng.randint(0, 25), rng.randint(1, 25)))
            for n in M.CLONES}


def test_t_s_i_follow_the_definition_and_the_written_out_form() -> None:
    rng = random.Random(0)
    for _ in range(300):
        s = _random_s(rng)
        q = AN.quantities(s)
        assert q == C.written_out(s)
        for w, g in (("W_C", "K4WC"), ("W_R", "K4WR")):
            t1 = None if None in (s[f"G_{g}_A1_Wc"], s[f"G_{g}_A1_Wd"]) else s[f"G_{g}_A1_Wc"] - s[f"G_{g}_A1_Wd"]
            t2 = None if None in (s[f"G_{g}_A2_Wd"], s[f"G_{g}_A2_Wc"]) else s[f"G_{g}_A2_Wd"] - s[f"G_{g}_A2_Wc"]
            assert q["T"][w]["A1"] == t1 and q["T"][w]["A2"] == t2
            assert (q["T"][w]["sum"] is None) == (t1 is None or t2 is None)
    s = {n: Fraction(1, 2) for n in M.CLONES} | {"G_K4WC_A1_Wc": Fraction(3, 4)}
    assert AN.quantities(s)["T"]["W_C"] == {"A1": Fraction(1, 4), "A2": 0, "sum": Fraction(1, 4)}
    assert AN.quantities(s)["I"]["sum"] == Fraction(-1, 4)


def test_the_classification_follows_the_fixed_order() -> None:
    f = Fraction
    assert AN.classify(None, {"A1": None, "A2": f(1)}, None, False) == "undefined"
    assert AN.classify(f(0), {"A1": f(0), "A2": f(0)}, None, False) == "structural_zero"
    assert AN.classify(f(0), {"A1": f(0), "A2": f(0)}, 3, True) == "structural_identity"
    assert AN.classify(f(0), {"A1": f(0), "A2": f(0)}, 3, False) == "both_zero"
    assert AN.classify(f(0), {"A1": f(1, 3), "A2": f(-1, 3)}, 3, False) == "cancellation"
    assert AN.classify(f(1, 7), {"A1": f(1, 7), "A2": f(0)}, 3, False) == "plus"
    assert AN.classify(f(-1, 7), {"A1": f(-1, 7), "A2": f(0)}, 3, False) == "minus"


def test_the_label_swap_keeps_t_s_i_and_delta() -> None:
    """SE-T11 の代数：札を入れ替える（背景 A1 ↔ A2、X1 ↔ X2、s → 1 − s、源 1 ↔ 源 2、W^{A1} ↔ W^{A2}）と、T^W・S^W・I・δ_C・δ_R
    は同じ値で、背景ごとの量は入れ替わる。"""
    rng = random.Random(1)
    swap_arm = {"X1": "X2", "X2": "X1"}
    for _ in range(200):
        s = {n: (v if v is None else min(v, Fraction(1))) for n, v in _random_s(rng).items()}
        t = {}
        for n in M.CLONES:
            g, c, arm = M.GROUP_OF[n], M.RULE_OF[n], M.ARM_OF[n]
            t[f"G_{g}_{M.other_rule(c)}_{swap_arm.get(arm, arm)}"] = None if s[n] is None else 1 - s[n]
        a, b = AN.quantities(s), AN.quantities(t)
        for w in AN.WORLDS:
            assert a["T"][w]["sum"] == b["T"][w]["sum"] and a["S"][w]["sum"] == b["S"][w]["sum"]
            assert (a["T"][w]["A1"], a["T"][w]["A2"]) == (b["T"][w]["A2"], b["T"][w]["A1"])
        assert a["I"]["sum"] == b["I"]["sum"]
    w1 = {k: Fraction(rng.randint(0, 100), 10000) for k in ("C->S1", "C->S2", "R->S1", "R->S2")}
    w2 = {k: Fraction(rng.randint(0, 100), 10000) for k in w1}
    flip = {"C->S1": "C->S2", "C->S2": "C->S1", "R->S1": "R->S2", "R->S2": "R->S1"}
    v1, v2 = {flip[k]: v for k, v in w2.items()}, {flip[k]: v for k, v in w1.items()}
    assert AN.delta_c(w1, w2)["delta"] == AN.delta_c(v1, v2)["delta"]
    assert AN.delta_r(w1, w2)["delta"] == AN.delta_r(v1, v2)["delta"]


def test_j_t_has_the_declared_boundaries_in_both_directions() -> None:
    table = AN.k_table(PREREG)
    base = ["undefined"] * 3 + ["both_zero"] * 5
    assert AN.judge(base + ["plus"] * 9, table)["outcome"] == "undeterminable"
    assert AN.judge(base + ["plus"] * 9 + ["minus"], table)["outcome"] == "plus"
    assert AN.judge(base + ["minus"] * 9 + ["plus"], table)["outcome"] == "minus"
    assert AN.judge(base + ["plus"] * 8 + ["minus"] * 2, table)["outcome"] == "not_established"
    j = AN.judge(["plus"] * 117 + ["minus"] * 83, table)
    assert (j["outcome"], j["k"], j["m_nonzero"]) == ("plus", 117, 200)
    assert AN.judge(["plus"] * 116 + ["minus"] * 84, table)["outcome"] == "not_established"
    assert AN.judge(["minus"] * 117 + ["plus"] * 83, table)["outcome"] == "minus"
    j = AN.judge(base + ["plus"] * 9 + ["minus"], table)
    assert (j["m_def"], j["zero"], j["undefined"]) == (15, 5, 3)


def test_clopper_pearson_and_five_numbers_are_the_0042_calculations() -> None:
    old = _shared("analyze_0042_for_study3_test", ROOT / "experiments" / "0042_as2b_rule_weight_transplant" / "analyze.py")
    for n in (1, 2, 7, 10, 50, 200):
        for x in sorted({0, 1, n // 3, n // 2, n - 1, n}):
            assert AN.clopper_pearson(x, n) == old.clopper_pearson(x, n)
    rng = random.Random(2)
    for k in (0, 1, 2, 5, 11):
        vals = [rng.random() for _ in range(k)]
        assert AN.five_numbers(vals) == old.five_numbers(vals)


# ---- 手で作った最小の記録（individual が読む欄だけ。脳を作らない） --------------------------------------------------

PLAN = M.M42.Plan(41, 41, 50, 2, 19, 2, 25)
K4_UNITS, K3_UNITS = ("s1", "s2", "s3", "s4"), ("s1", "s2", "s3")


def _layer(outcomes: list[str], first: int = 1) -> list[dict]:
    return [{"window": first + i, "outcome": o, "action": o if o in ("A1", "A2") else None}
            for i, o in enumerate(outcomes)]


def _u_outcomes(a1: int, a2: int) -> list[str]:
    return ["A1"] * a1 + ["A2"] * a2 + ["none"] * (25 - a1 - a2)


def fake_run(s_counts: dict[str, tuple[int, int]], *, k_star: int | None = 3, equal_w: bool = False,
             theta_c: tuple[float, float] = (0.5, 0.08)) -> dict:
    """individual が読む欄だけを持つ記録。s_counts：複製の名 → (#A1, #A2)（窓 26〜50）。"""
    roles4 = {"cue": "s2", "source1": "s3", "source2": "s1", "result": "s4", "cue_receptor": "receptor.x2",
              "result_receptor": "receptor.x4"}
    roles3 = roles4 | {"result": None, "result_receptor": None}
    e_layer = _layer(["none"] * 25 if k_star is None else ["none"] * (k_star - 1) + ["A1"] + ["none"] * (25 - k_star))
    units = {u: _unit(*theta_c) for u in K4_UNITS}
    bodies = {}
    w = {}
    rng = random.Random(3)
    for n in M.BODIES:
        us = K4_UNITS if n.startswith("B_K4") else K3_UNITS
        bodies[n] = {"layer_a": e_layer, "activity": [[10, "s2"]], "sigma_0": {"units": units},
                     "world_end": {"reserved": [[1, "cue", "receptor.x2", 41, None]]}}
        w[n] = {M.cid(a, b): (0.005 if equal_w else round(rng.uniform(0, 0.01), 6)) for a in us for b in us if a != b}
    for n in M.RERUNS:
        bodies[n] = {"activity": [[10, "s2"]]}
    clones = {n: {"layer_a": e_layer + _layer(_u_outcomes(*s_counts.get(n, (1, 1))), 26), "activity": [],
                  "world_end": {"reserved": []}} for n in M.CLONES}
    return {"plan": {"first": 41, "spacing": 41, "count": 50, "offset": 2, "length": 19, "delay": 2, "e_windows": 25},
            "bodies": bodies, "clones": clones, "roles": {"K4": roles4, "K3": roles3}, "boundary": {"W": w}}


def test_individual_counts_s_from_windows_26_to_50_and_classifies() -> None:
    run = fake_run({"G_K4WC_A1_Wc": (3, 1), "G_K4WC_A1_Wd": (1, 1), "G_K4WR_A2_Wc": (0, 0)})
    ind = AN.individual(run)
    assert ind["s"]["G_K4WC_A1_Wc"] == Fraction(3, 4) and ind["s"]["G_K4WR_A2_Wc"] is None
    assert ind["T"]["W_C"]["sum"] == Fraction(1, 4) and ind["class_T"]["W_C"] == "plus"
    assert ind["class_T"]["W_R"] == "undefined" and ind["undefined_T"]["W_R"] == ["G_K4WR_A2_Wc"]
    assert ind["I"]["sum"] is None and ind["class_I"] == "undefined"
    assert ind["k_star"] == {"K4WC": 3, "K4WR": 3, "K3WC": 3}
    zero = AN.individual(fake_run({}, k_star=None, equal_w=True))
    assert zero["class_T"] == {"W_C": "structural_zero", "W_R": "structural_zero"}
    ident = AN.individual(fake_run({}, equal_w=True))
    assert ident["class_T"] == {"W_C": "structural_identity", "W_R": "structural_identity"}
    assert ident["delta_C_zero"] == {"W_C": "bitwise_equal", "W_R": "bitwise_equal", "K3": "bitwise_equal"}
    assert ident["Delta"] == 0 and ident["Delta_zero"] == "both_zero" and ident["ratio"]["kind"] == "0/0"


def test_aggregate_follows_the_reporting_order_and_is_json_without_fractions() -> None:
    rng = random.Random(4)
    individuals = {}
    for seed in range(1, 31):
        counts = {n: (rng.randint(0, 6), rng.randint(0, 6)) for n in M.CLONES}
        individuals[seed] = AN.individual(fake_run(counts, k_star=rng.choice([None, 2, 5])))
    result = AN.aggregate(individuals, PREREG)
    assert list(result)[:5] == ["gate", "study3_invalid", "individuals", "J_T", "breakdown"]
    assert list(result["J_T"]) == ["W_R", "W_C"]
    assert result["gate"] == PREREG["precondition_gate"]["public_report"]
    for w in AN.WORLDS:
        b = result["breakdown"][w]
        assert sum(b.values()) == 30
        assert result["J_T"][w]["m_nonzero"] == b["plus"] + b["minus"]
    assert sum(result["two_by_two"].values()) == 30
    text = json.dumps(result, ensure_ascii=False)
    assert json.loads(text) == result
    required = {"T_W_C", "E_T_W_C", "s_counts_W_C", "T_by_background_W_C", "E_T_with_k_star_W_C",
                "one_window_differences_W_C", "S_W_C", "delta_C_W_C", "edge_diff_W_C", "delta_R_W_C", "I", "Delta",
                "K3_bridge", "counts", "scale", "zero_table", "silence"}
    assert required <= set(result["descriptions"])


# ---- 操作の確認の部品 --------------------------------------------------------------------------------------------

def test_expected_roles_are_the_as2b_stream_with_r_fixed_to_s4() -> None:
    for label in (1, 2, 3, 4, 5, 6):
        want = M.A.assign_roles(label).as_dict()
        got = C.expected_roles(label)
        assert {k: got["K4"][k] for k in ("cue", "source1", "source2", "cue_receptor")} == \
            {k: want[k] for k in ("cue", "source1", "source2", "cue_receptor")}
        assert got["K4"]["result"] == "s4" and got["K3"]["result"] is None
        assert got["K4"] | {"config": "K4"} == M.K4.assign_roles(label, "K4").as_dict()
        assert got["K3"] == M.K4.assign_roles(label, "K3").as_dict()


def test_the_layer_a_check_catches_each_inconsistency() -> None:
    wins = [(1, 43, 61), (2, 84, 102)]
    roles = {"source1": "s3", "source2": "s1"}
    good = [{"window": 1, "open": 43, "close": 61, "outcome": "A1", "decision_pulse": 50, "winner_unit": "s3",
             "action": "A1", "emit_pulse": 51, "emitted": True},
            {"window": 2, "open": 84, "close": 102, "outcome": "none", "decision_pulse": None, "winner_unit": None,
             "action": None, "emit_pulse": None, "emitted": False}]
    assert C.layer_a_problems(good, wins, roles) == []
    for key, value in (("winner_unit", "s1"), ("emit_pulse", 52), ("decision_pulse", 70), ("action", "A2"),
                       ("emitted", False), ("outcome", "tie")):
        bad = copy.deepcopy(good)
        bad[0][key] = value
        assert C.layer_a_problems(bad, wins, roles), key
    assert C.layer_a_problems(good[:1], wins, roles)


def test_expected_steps_cover_s0_to_s5_in_order() -> None:
    run = {"connection_order": {"K4": sorted(M.cid(a, b) for a in K4_UNITS for b in K4_UNITS if a != b)}}
    steps = C.expected_steps(run, PLAN)
    assert [s[0] for s in steps] == ["S0"] * 9 + ["S1"] * 6 + ["S2"] * 20 + ["S3"] * 16 + ["S4"] * 20 + ["S5"] * 20
    assert all(s[2] == 1065 for s in steps if s[0] != "S5") and all(s[2] == 2072 for s in steps if s[0] == "S5")


def test_first_divergence_and_pair_deviation() -> None:
    a, b = [[5, "s1"], [7, "s2"]], [[5, "s1"], [8, "s2"]]
    assert C.first_divergence(a, b, 1, 10) == 7 and C.first_divergence(a, a, 1, 10) is None
    w = {M.cid("s1", "s2"): 0.004, M.cid("s2", "s1"): 0.006, M.cid("s1", "s3"): 0.003, M.cid("s3", "s1"): 0.0071}
    assert C.pair_deviation(w, 0.01) == abs(Fraction(0.003) + Fraction(0.0071) - Fraction(0.01))


def _exp(full: bool = False) -> "C.Expected":
    return C.Expected(PLAN, "smoke", (1, 2), ((10, 20),), "f" * 64, {"x": "y"}, full)


@pytest.mark.parametrize("data", [None, {}, {"meta": {}, "run": {}}, {"meta": {"seed": 1}}, [1, 2]])
def test_malformed_records_fail_closed_without_an_exception(data) -> None:
    out = C.check_individual(data, 1, _exp())
    assert out["records"] and set(out) == set(C.PER_INDIVIDUAL)


def test_the_op14_range_check() -> None:
    out = {"x": []}
    C._op14(1, _exp(), out["x"])
    assert out["x"] == []
    C._op14(15, _exp(), out["x"])
    assert len(out["x"]) == 2


def _blank_run() -> dict:
    """OP13 の記録の部分だけを持つ、全窓が発火なしの記録（数え直しの整合が成り立つ形）。"""
    wins = C.windows(PLAN)
    run = {"bodies": {}, "clones": {}, "roles": {"K4": {"source1": "s3", "source2": "s1"},
                                                  "K3": {"source1": "s3", "source2": "s1"}}}
    for n in M.SYSTEMS:
        k = C.reached(PLAN, n)
        layer = [{"window": i, "open": wins[i - 1][1], "close": wins[i - 1][2], "outcome": "none", "decision_pulse": None,
                  "winner_unit": None, "action": None, "emit_pulse": None, "emitted": False} for i in k]
        sigma = {"pulse": C.end_pulse(PLAN, n)}
        rec = {"layer_a": layer, "layer_b": [], "sigma_end": sigma, "sigma_end_sha256": M.M42.sigma_sha256(sigma)}
        (run["clones"] if n in M.CLONES else run["bodies"])[n] = rec
    return run


def test_the_measurement_steps_compute_no_phenomenon_quantity(monkeypatch) -> None:
    """盲検：測定の段（full が偽）の OP13 は数え直しの整合だけで、量の計算（s・T・δ）を呼ばない。解析の段（full が真）は呼ぶ。"""
    called = []

    def trap(*a, **k):
        called.append(1)
        raise RuntimeError("quantity computed")
    for name in ("quantities", "individual", "share", "delta_c"):
        monkeypatch.setattr(AN, name, trap)
    out = []
    C._op13(_blank_run(), _exp(full=False), out)
    assert out == [] and called == []
    with pytest.raises(RuntimeError):
        C._op13(_blank_run(), _exp(full=True), [])
    assert called


# ---- 段の監督（偽の測定と確認。一時の bare の git） -------------------------------------------------------------------

def _git(repo: Path, *args, check=True):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    res = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env, check=False)
    if check and res.returncode != 0:
        raise AssertionError(res.stderr)
    return res.stdout.strip()


GO = "https://github.com/ushinonaruki/anima-ll/pull/999#pullrequestreview-123"
LABELS = {"main": [1, 2], "smoke": [3, 4], "capacity": [5, 6], "analysis": [1, 2]}


def make_test_fixed(**wall) -> dict:
    """seed の範囲を手で作った札の番号にした固定の設計の写し（脳を作らない）。"""
    f = copy.deepcopy(FIXED)
    f["seeds_reserved"] |= {"main": [1, 2], "smoke_blind": [3, 4], "contract_synthetic": [101, 199],
                            "gate_synthetic": [201, 240], "capacity_synthetic": {"gate": [251, 252], "study": [5, 6]}}
    f["sample"] = {"individuals": 2, "main_seeds": {"first": 1, "last": 2}, "no_exclusion": True}
    f["resource_limits"]["wall_time_minutes"] |= wall
    return f


@pytest.fixture
def repo(tmp_path):
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    _git(tmp_path, "init", "--quiet", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "init", "--quiet", "-b", "main", str(work))
    files = [r for r, _d in S3.CHECKED_FILES.values()] + list(S3.TOOL_FILES) + list(S3.CONTRACT_TEST_FILES)
    for rel in files:
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, work / rel)
    (work / "src").symlink_to(ROOT / "src")
    _git(work, "add", "-A")
    _git(work, "commit", "--quiet", "-m", "base")
    _git(work, "remote", "add", "origin", str(origin))
    _git(work, "push", "--quiet", "origin", "main")
    _git(work, "branch", "--quiet", "--set-upstream-to=origin/main")
    return {"origin": origin, "work": work, "tmp": tmp_path, "measurement": _git(work, "rev-parse", "HEAD")}


def _approval(repo, step: str, **override) -> dict:
    work = repo["work"]
    first, last = LABELS[step]
    tools = S3.tool_file_hashes(work)
    data = {"step": step, "prereg_id": S3.PREREG_ID, "prereg_sha256": S3.PREREG_SHA256, "go": GO,
            "measurement_commit": repo["measurement"], "checked_files": S3.checked_hashes(S3.CHECKED_FILES),
            "tool_files": tools, "monitor_sha256": tools[S3.MONITOR_REL], "environment": G.current_environment(),
            "seeds": [first, last],
            "contract_tests": {"measurement_commit": repo["measurement"], "commands": ["pytest (test)"],
                               "exit_codes": [0], "summaries": ["10 passed"], "at": "test",
                               "test_files_sha256": {f: G.sha256_file(work / f) for f in S3.CONTRACT_TEST_FILES}}}
    if step in S3.MEASURE_STEPS:
        data["seed_recheck"] = {"use": step, "range": [first, last], "result": "no_overlap",
                                "checked_at_commit": repo["measurement"], "known_non_seed_mentions": [],
                                "scopes": {s: "照合した（テスト）" for s in S3.SEED_RECHECK_SCOPES}}
    data.update(override)
    return data


def _commit(work: Path, files: dict[str, str], message: str) -> None:
    for rel, text in files.items():
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_text(text, encoding="utf-8")
    _git(work, "add", "-A")
    _git(work, "commit", "--quiet", "-m", message)
    _git(work, "push", "--quiet", "origin", "main")


def _commit_approval(repo, step, data) -> None:
    _commit(repo["work"], {f"{S3.APPROVALS_REL}/study3_{step}.json": json.dumps(data, ensure_ascii=False) + "\n"},
            f"approve {step}")


def _commit_records(repo, step) -> None:
    _git(repo["work"], "add", "-A")
    _git(repo["work"], "commit", "--quiet", "-m", f"record {step}")
    _git(repo["work"], "push", "--quiet", "origin", "main")


def fake_tools(fail: dict | None = None, *, individual=None, calls: list | None = None):
    """偽の測定・確認・解析（脳を作らない）。fail：確認の名 → 不成立にする seed の集合。"""
    fail = fail or {}

    def check(data, seed, exp):
        assert data["meta"]["seed"] == seed and data["run"] == {"seed": seed, "fake": True}
        return {k: (["偽の不成立"] if seed in fail.get(k, ()) else []) for k in C.PER_INDIVIDUAL}

    def ind(run):
        if calls is not None:
            calls.append(run["seed"])
        return {"seed": run["seed"]}
    return SimpleNamespace(
        measure=SimpleNamespace(plan_from=lambda d, f: "plan"),
        checks=SimpleNamespace(make_expected=lambda *a, **k: k, check_individual=check),
        analysis=SimpleNamespace(individual=individual or ind, load_prereg=lambda: {},
                                 aggregate=lambda inds, pre: {"fake_result": sorted(inds)}))


def _ctx(work: Path, tools=None, *, measure=None, **kw) -> "S3.Context":
    kw.setdefault("children_peak", lambda: 0)
    kw.setdefault("seed_scan", lambda git, a, b: [])
    tools = tools or fake_tools()
    return S3.Context(git=S3.Git(work), root=work, attempts_dir=work / S3.ATTEMPTS_REL, canonical=lambda git: None,
                      load_tools=lambda root: tools,
                      measure=measure or (lambda t, seed, plan: {"seed": seed, "fake": True}), **kw)


def _run(repo, step, out=None, fixed=None, **ctx_kw):
    ctx = _ctx(repo["work"], **ctx_kw)
    return S3.run_step(step, DECL, fixed or make_test_fixed(), S3.PREREG_SHA256, repo["tmp"] / (out or step), ctx)


def _through(repo, last: str, **kw) -> dict:
    """容量 → smoke → 本番 → 解析 を、last まで順に完了させる（記録を main に入れる）。"""
    outcomes = {}
    for step in S3.STEPS[:S3.STEPS.index(last) + 1]:
        _commit_approval(repo, step, _approval(repo, step))
        if step == "analysis":
            kw = kw | {"analysis_input": repo["tmp"] / "main" / "sealed"}
        outcomes[step] = _run(repo, step, **kw)
        assert outcomes[step].status == "completed", step
        _commit_records(repo, step)
    return outcomes


def test_the_four_steps_run_in_order_and_publish_only_their_allowed_outputs(repo) -> None:
    out = _through(repo, "analysis")
    d = S3.PREREG_SHA256
    cap = out["capacity"].public
    assert set(cap) == {"prereg_sha256", "step", "status", *S3.RESOURCE_KEYS} and cap["status"] == "completed"
    ok = {c: "ok" for c in S3.CHECK_IDS}
    assert out["smoke"].public == {"prereg_sha256": d, "step": "smoke", "status": "completed", "checks": ok}
    assert out["main"].public == {"prereg_sha256": d, "step": "main", "status": "completed", "checks": ok}
    assert out["analysis"].public == {"prereg_sha256": d, "step": "analysis", "status": "completed", "checks": ok,
                                      "result": {"fake_result": [1, 2]}}
    sealed = repo["tmp"] / "main" / "sealed"
    assert sorted(p.name for p in sealed.iterdir() if p.name.startswith("individual_")) == \
        ["individual_1.json.gz", "individual_2.json.gz"]
    assert all(oct(p.stat().st_mode)[-3:] == "400" for p in sealed.iterdir())
    record = S3.read_record((sealed / "individual_1.json.gz").read_bytes())
    assert set(record["meta"]) == C.META_KEYS and record["meta"]["step"] == "main"
    for step in S3.STEPS:
        tip = G.Git(repo["work"]).remote_refs(S3.CLAIM_REF_PREFIX)[S3.claim_ref(step, d)]
        assert _git(repo["work"], "ls-tree", "--name-only", tip).split() == ["attempt.completed.json", "claim.json"]


def test_an_invalid_smoke_names_only_the_failed_checks_and_stops_the_main(repo) -> None:
    _through(repo, "capacity")
    _commit_approval(repo, "smoke", _approval(repo, "smoke"))
    outcome = _run(repo, "smoke", tools=fake_tools({"OP8": {3}}))
    assert outcome.status == "invalid" and outcome.exit_code == S3.EXIT_INVALID
    assert outcome.public["checks"] == {c: ("fail" if c == "OP8" else "ok") for c in S3.CHECK_IDS}
    assert set(outcome.public) == {"prereg_sha256", "step", "status", "checks"}
    _commit_records(repo, "smoke")
    _commit_approval(repo, "main", _approval(repo, "main"))
    with pytest.raises(S3.AttemptRefused):
        _run(repo, "main")


def test_the_analysis_computes_no_quantity_when_any_check_fails(repo) -> None:
    _through(repo, "main")
    _commit_approval(repo, "analysis", _approval(repo, "analysis"))
    calls = []
    outcome = _run(repo, "analysis", tools=fake_tools({"OP13": {2}}, calls=calls),
                   analysis_input=repo["tmp"] / "main" / "sealed")
    assert outcome.status == "invalid" and "result" not in outcome.public and calls == []
    assert outcome.public["checks"]["OP13"] == "fail"


def test_a_capacity_step_that_fails_its_checks_publishes_only_the_status(repo) -> None:
    _commit_approval(repo, "capacity", _approval(repo, "capacity"))
    outcome = _run(repo, "capacity", tools=fake_tools({"OP5": {5}}))
    assert outcome.status == "invalid" and outcome.public == {"prereg_sha256": S3.PREREG_SHA256, "step": "capacity",
                                                              "status": "invalid"}


REFUSALS = ["no_approval", "prereg", "go_generic", "contract_missing", "contract_exit", "contract_file",
            "monitor", "seeds", "tool_changed_after_approval", "seed_scan_unknown", "out_not_empty"]


@pytest.mark.parametrize("problem", REFUSALS)
def test_capacity_is_refused_before_any_claim_when_records_do_not_match(repo, problem) -> None:
    work = repo["work"]
    data = _approval(repo, "capacity")
    ctx_kw = {}
    if problem == "prereg":
        data["prereg_sha256"] = "0" * 64
    elif problem == "go_generic":
        data["go"] = "https://github.com/ushinonaruki/anima-ll/pull/999"
    elif problem == "contract_missing":
        del data["contract_tests"]
    elif problem == "contract_exit":
        data["contract_tests"]["exit_codes"] = [1]
    elif problem == "contract_file":
        data["contract_tests"]["test_files_sha256"][S3.CONTRACT_TEST_FILES[0]] = "0" * 64
    elif problem == "monitor":
        data["monitor_sha256"] = "0" * 64
    elif problem == "seeds":
        data["seeds"] = [5, 7]
    if problem != "no_approval":
        _commit_approval(repo, "capacity", data)
    if problem == "tool_changed_after_approval":
        _commit(work, {f"{S3.EXP_REL}/study3_measure.py": (work / S3.EXP_REL / "study3_measure.py").read_text() + "\n"},
                "change tool")
    if problem == "seed_scan_unknown":
        ctx_kw["seed_scan"] = lambda git, a, b: [("docs/x.md", 5)]
    if problem == "out_not_empty":
        (repo["tmp"] / "capacity").mkdir()
        (repo["tmp"] / "capacity" / "x").write_text("x")
    with pytest.raises((S3.AttemptRefused, S3.DeclarationMismatch)):
        _run(repo, "capacity", **ctx_kw)
    assert G.Git(work).remote_refs(S3.CLAIM_REF_PREFIX) == {}


def test_steps_are_refused_without_the_completed_earlier_step(repo) -> None:
    _commit_approval(repo, "smoke", _approval(repo, "smoke"))
    with pytest.raises(S3.AttemptRefused):
        _run(repo, "smoke")
    _commit_approval(repo, "analysis", _approval(repo, "analysis"))
    with pytest.raises(S3.AttemptRefused):
        _run(repo, "analysis", analysis_input=repo["tmp"])


def test_a_step_runs_only_once_and_blocks_earlier_steps(repo) -> None:
    _through(repo, "smoke")
    with pytest.raises(S3.AttemptRefused):
        _run(repo, "smoke", out="smoke2")                    # 同じ段の札と結末がある
    with pytest.raises(S3.AttemptRefused):
        _run(repo, "capacity", out="cap2")                   # 後の段の札があれば前の段も走らない
    _git(repo["work"], "push", "--quiet", "origin", "--delete",
         S3.claim_ref("smoke", S3.PREREG_SHA256).replace("refs/heads/", ""))
    with pytest.raises(S3.AttemptRefused):
        _run(repo, "smoke", out="smoke3")                    # 正本の札を消しても、main の記録で止まる


def test_the_analysis_input_must_match_the_main_seal(repo) -> None:
    _through(repo, "main")
    _commit_approval(repo, "analysis", _approval(repo, "analysis"))
    copy_dir = repo["tmp"] / "copy"
    shutil.copytree(repo["tmp"] / "main" / "sealed", copy_dir)
    os.chmod(copy_dir / "individual_1.json.gz", 0o600)
    (copy_dir / "individual_1.json.gz").write_bytes(b"changed")
    with pytest.raises(S3.AttemptRefused):
        _run(repo, "analysis", analysis_input=copy_dir)
    with pytest.raises(S3.AttemptRefused):
        _run(repo, "analysis", analysis_input=None)
    good = repo["tmp"] / "copy2"
    shutil.copytree(repo["tmp"] / "main" / "sealed", good)
    assert _run(repo, "analysis", analysis_input=good).status == "completed"   # 封印の SHA-256 が同じ写しなら使える


def test_a_worker_exception_is_a_failure_with_only_the_category(repo, capsys) -> None:
    _commit_approval(repo, "capacity", _approval(repo, "capacity"))

    def boom(tools, seed, plan):
        raise RuntimeError("secret value 0.123")
    outcome = _run(repo, "capacity", measure=boom)
    assert outcome.status == "failed" and outcome.public == {"prereg_sha256": S3.PREREG_SHA256, "step": "capacity",
                                                             "status": "failed", "category": "exception"}
    printed = capsys.readouterr()
    assert "secret" not in printed.out + printed.err
    assert (repo["tmp"] / "capacity" / "sealed" / "worker_failure.json").exists()


def test_the_time_limit_stops_the_worker_as_a_resource_limit_failure(repo) -> None:
    _commit_approval(repo, "capacity", _approval(repo, "capacity"))

    def slow(tools, seed, plan):
        time.sleep(30)
        return {"seed": seed, "fake": True}
    outcome = _run(repo, "capacity", measure=slow, fixed=make_test_fixed(capacity_test=0.05))
    assert outcome.status == "failed" and outcome.public["category"] == "resource_limit"


def test_a_child_process_of_the_worker_makes_the_step_fail(repo) -> None:
    _commit_approval(repo, "capacity", _approval(repo, "capacity"))

    def spawn(tools, seed, plan):
        subprocess.Popen(["sleep", "5"])
        return {"seed": seed, "fake": True}
    outcome = _run(repo, "capacity", measure=spawn)
    assert outcome.status == "failed" and outcome.public["category"] == "exception"


def test_main_prints_only_the_public_report_and_refuses_without_input_for_analysis(repo, capsys) -> None:
    _commit_approval(repo, "capacity", _approval(repo, "capacity"))
    ctx = _ctx(repo["work"])
    original = S3.run_step

    def run_step(step, decl, fixed, digest, out, ctx_):
        return original(step, decl, make_test_fixed(), digest, out, ctx_)
    S3.run_step = run_step
    try:
        code = S3.main(["--step", "capacity", "--execute", "--out", str(repo["tmp"] / "m")], ctx=ctx)
    finally:
        S3.run_step = original
    printed = capsys.readouterr().out.strip().splitlines()
    assert code == S3.EXIT_DONE and len(printed) == 1 and json.loads(printed[0])["status"] == "completed"
    assert S3.main(["--step", "analysis", "--out", str(repo["tmp"] / "a")], ctx=ctx) == S3.EXIT_REFUSED
    assert S3.main(["--step", "main", "--out", str(repo["tmp"] / "b")], ctx=ctx) == S3.EXIT_DONE   # --execute なし


# ---- 共通の monitor ---------------------------------------------------------------------------------------------

def _fake_proc(tmp: Path, mountinfo: str, cgroup: str) -> Path:
    proc = tmp / "proc"
    proc.mkdir()
    (proc / "mountinfo").write_text(mountinfo)
    (proc / "cgroup").write_text(cgroup)
    return proc


def _level(path: Path, files: dict[str, str]) -> None:
    path.mkdir(parents=True, exist_ok=True)
    for k, v in files.items():
        (path / k).write_text(v)


def test_the_monitor_reads_the_effective_v1_limit_over_the_ancestors(tmp_path) -> None:
    mem = tmp_path / "sys" / "memory"
    _level(mem, {"memory.limit_in_bytes": "9223372036854771712", "memory.usage_in_bytes": "900"})
    _level(mem / "a", {"memory.limit_in_bytes": "8000000000", "memory.usage_in_bytes": "500"})
    _level(mem / "a" / "b", {"memory.limit_in_bytes": "6000000000", "memory.usage_in_bytes": "5900000000",
                             "memory.oom_control": "oom_kill_disable 0\nunder_oom 0\noom_kill 2\n"})
    proc = _fake_proc(tmp_path, f"40 38 0:33 / {mem} rw - cgroup cgroup rw,memory\n", "4:memory:/a/b\n0::/\n")
    info = MON.effective_cgroup(proc)
    assert info["readable"] and info["effective_limit"] == 6000000000 and info["min_headroom"] == 100000000
    assert [lv["own"] for lv in info["levels"]] == [True, False, False] and MON.oom_kills(info) == 2
    limits = {"total_bytes": 4 * 1024 ** 3, "disk_bytes": 10}
    assert MON.preflight(limits, tmp_path / "out", tmp_path, info) == "cgroup_headroom_below_total_limit"


def test_the_monitor_reads_v2_and_refuses_when_its_own_level_is_unreadable(tmp_path) -> None:
    root = tmp_path / "sys" / "unified"
    _level(root / "x" / "y", {"memory.max": "max", "memory.current": "10"})
    _level(root / "x", {"memory.max": "7000000000", "memory.current": "20"})
    proc = _fake_proc(tmp_path, f"41 38 0:34 / {root} rw - cgroup2 cgroup2 rw\n", "0::/x/y\n")
    info = MON.effective_cgroup(proc)
    assert info["readable"] and info["effective_limit"] == 7000000000 and info["min_headroom"] == 6999999980
    (root / "x" / "y" / "memory.max").unlink()
    info = MON.effective_cgroup(proc)
    assert not info["readable"] and info["reason"] == "own_level_unreadable"
    assert MON.preflight({"total_bytes": 1, "disk_bytes": 1}, tmp_path / "o", tmp_path, info) == \
        "cgroup_own_level_unreadable"
    empty = tmp_path / "p2"
    empty.mkdir()
    (empty / "mountinfo").write_text("")
    (empty / "cgroup").write_text("0::/\n")
    assert MON.effective_cgroup(empty)["reason"] == "no_memory_controller_visible"


def test_this_container_has_a_readable_effective_cgroup() -> None:
    info = MON.effective_cgroup()
    assert info["readable"] and any(lv["own"] for lv in info["levels"])


def test_unreadable_sizes_are_not_zero(tmp_path, monkeypatch) -> None:
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "f").write_bytes(b"12345")
    assert MON.tree_bytes(tmp_path / "d") == 5
    assert MON.tree_bytes(tmp_path / "missing") is None
    real = os.lstat

    def broken(path, *a, **k):
        if str(path).endswith("/f"):
            raise PermissionError("no")
        return real(path, *a, **k)
    monkeypatch.setattr(MON.os, "lstat", broken)
    assert MON.tree_bytes(tmp_path / "d") is None


def test_the_monitor_stops_only_this_session_and_counts_what_remains() -> None:
    other = subprocess.Popen(["sleep", "30"], start_new_session=True)
    leader = subprocess.Popen(["bash", "-c", "sleep 30 & sleep 30 & wait"], start_new_session=True)
    try:
        time.sleep(0.3)
        born = MON.start_time(leader.pid)
        procs, unreadable = MON.session_processes(leader.pid, born)
        assert len(procs) == 3 and unreadable == 0
        older, _ = MON.session_processes(os.getsid(0), MON.start_time(leader.pid))
        assert os.getpid() not in {p["pid"] for p in older}
        stop = MON.stop_session(leader.pid, born)
        assert stop["found_or_stopped"] == 3 and stop["remaining"] == 0
        leader.wait(timeout=5)
        assert other.poll() is None                            # ほかのセッションは止めない
    finally:
        for p in (other, leader):
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()


def test_the_monitor_limits_and_output_categories(tmp_path) -> None:
    assert MON.limits_of(FIXED, "capacity")["deadline_seconds"] == 900
    assert MON.limits_of(FIXED, "main") == {"deadline_seconds": 5400, "per_process_bytes": 2 * 1024 ** 3,
                                            "total_bytes": 4 * 1024 ** 3, "disk_bytes": 10 ** 9}
    assert MON.limits_of(FIXED, "analysis")["deadline_seconds"] == 3600
    assert {s: MON.WALL_KEY[s] for s in MON.STEPS} == S3.WALL_KEY
    out = tmp_path / "o.txt"
    out.write_text(json.dumps({"status": "completed", "x": 1}) + "\n")
    assert MON.stream_category(out, "stdout") == "json_status_completed"
    out.write_text("走らせない：x\n")
    assert MON.stream_category(out, "stderr") == "tool_refusal_line"
    out.write_text("")
    assert MON.stream_category(out, "stderr") == "empty"


def test_the_monitor_and_the_tool_agree_on_the_limits() -> None:
    for step in S3.STEPS:
        lim, mon = S3.limits_for(step, FIXED), MON.limits_of(FIXED, step)
        assert (lim.rss_per_process, lim.rss_total, lim.disk_bytes, lim.wall_seconds) == \
            (mon["per_process_bytes"], mon["total_bytes"], mon["disk_bytes"], mon["deadline_seconds"])


# ---- 段の値・seed の範囲 -------------------------------------------------------------------------------------------

def test_the_step_seeds_and_ranges_are_disjoint() -> None:
    assert S3.step_seeds("capacity", FIXED) == range(39453, 39461)
    assert S3.step_seeds("smoke", FIXED) == range(39201, 39207)
    assert S3.step_seeds("main", FIXED) == range(39001, 39201) == S3.step_seeds("analysis", FIXED)
    for step in S3.STEPS:
        own = S3.step_seeds(step, FIXED)
        assert not any(lo <= s <= hi for lo, hi in S3.forbidden_for(step, FIXED) for s in own)
    assert len(S3.forbidden_for("main", FIXED)) == 5


def test_public_reports_have_no_other_fields() -> None:
    d = S3.PREREG_SHA256
    res = {k: 1 for k in S3.RESOURCE_KEYS}
    assert S3.public_report("capacity", d, "completed", resources=res | {"extra": 2}) == \
        {"prereg_sha256": d, "step": "capacity", "status": "completed", **res}
    assert S3.public_report("main", d, "failed", category="exception") == \
        {"prereg_sha256": d, "step": "main", "status": "failed", "category": "exception"}
    with pytest.raises(ValueError):
        S3.public_report("main", d, "completed", failed_checks=["OP3"])
    with pytest.raises(ValueError):
        S3.public_report("main", d, "failed", category="other")


# ---- 合成の seed の口 -----------------------------------------------------------------------------------------------

def test_the_contract_runner_expects_the_names_of_the_seed_module() -> None:
    assert len(RC.EXPECTED_NAMES) == RC.EXPECTED_COUNT == 53
    env = {k: os.environ[k] for k in ("PATH", "HOME") if k in os.environ} | {
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTHONDONTWRITEBYTECODE": "1", RC.ENV_NAME: RC.ENV_VALUE}
    res = subprocess.run([sys.executable, "-I", "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", str(ROOT),
                          "-c", str(ROOT / "pyproject.toml"), "--collect-only", RC.SEED_MODULE],
                         cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
    assert res.returncode == 0
    nodes = [line.strip() for line in res.stdout.splitlines() if "::" in line and not line.startswith(" ")]
    assert {R_node(n) for n in nodes} == RC.EXPECTED_NAMES


def R_node(node: str) -> str:
    return RC.R.node_to_name(node)


def test_the_contract_runner_judges_completeness() -> None:
    names = sorted(RC.EXPECTED_NAMES)
    ok = {"returncode": 0, "results": [[n, "passed"] for n in names], "junit_problem": None}
    v = RC.evaluate_run(names, ok)
    assert v["complete"] and v["all_passed"] and v["counts"]["passed"] == 53
    one_failed = {"returncode": 1, "results": [[n, "failed" if i == 0 else "passed"] for i, n in enumerate(names)],
                  "junit_problem": None}
    v = RC.evaluate_run(names, one_failed)
    assert v["complete"] and not v["all_passed"]
    skipped = {"returncode": 0, "results": [[n, "skipped"] for n in names], "junit_problem": None}
    assert not RC.evaluate_run(names, skipped)["complete"]
    assert not RC.evaluate_run(names[:-1], ok)["complete"]
    assert RC.evaluate_run(None, ok)["complete"] is False


def test_every_mention_of_the_contract_range_is_a_known_path() -> None:
    res = subprocess.run(["git", "-C", str(ROOT), "grep", "-I", "-l", "--untracked", "-E",
                          r"\b(3930[1-9]|393[1-9][0-9])\b", "--", "*.py", "*.json", "*.yaml", "*.yml", "*.md",
                          "*.toml", "*.txt", "*.csv"], capture_output=True, text=True, check=False)
    assert res.returncode in (0, 1)
    found = {p for p in res.stdout.splitlines() if p}
    assert found and found <= RC.KNOWN_PATHS


def test_the_seed_module_uses_only_unused_contract_numbers() -> None:
    """③ の契約テストの seed は、契約の範囲の中で、関門の契約テストが使った番号（39301〜39330 と 39399）と重ならない。"""
    seeds = _shared("study3_seed_module_for_numbers", ROOT / RC.SEED_MODULE)      # 読むだけ（テストを走らせない）
    gate_used = set(range(39301, 39331)) | {39399}
    ours = set(seeds.ALL_SEEDS)
    assert ours == {39331, 39332, 39333, 39334, 39335, 39336} and not (ours & gate_used)
    assert all(39301 <= s <= 39399 for s in ours) and tuple(RC.SEEDS) == tuple(str(s) for s in seeds.SEEDS)


# ---- seed の範囲の手元の照合の口（先に決めた対象だけ） -----------------------------------------------------------------

SR = _shared("seed_recheck_0045_test", EXP / "seed_recheck_0045.py")


def test_the_local_seed_check_reads_only_regular_files_in_the_declared_targets(tmp_path) -> None:
    docs, run_dir, other = tmp_path / "docs", tmp_path / "run0045-x", tmp_path / "elsewhere"
    for d in (docs / "sub", docs / "sealed", run_dir, other, docs / ".git"):
        d.mkdir(parents=True)
    (docs / "a.md").write_text("範囲 39201 と 39999、x39202y は語でない\n")
    (docs / "sub" / "b.json").write_text('{"seed": 39203}\n')
    (docs / "sealed" / "s.json").write_text("39204\n")                 # 封印の名の場所には入らない
    (docs / ".git" / "c").write_text("39205\n")
    (run_dir / "r.json").write_text("39206\n")                         # 除外の根
    (other / "o.md").write_text("39201\n")
    (docs / "link.md").symlink_to(other / "o.md")                      # symlink はたどらない
    (docs / "dirlink").symlink_to(other)
    (docs / "bin.dat").write_bytes(b"\0 39201")
    known = [{"path": str(docs / "a.md"), "numbers": [39201], "reason": "範囲の表記"}]
    rec = SR.scan(39201, 39206, [docs], [run_dir], known)
    assert {m["path"]: m["numbers"] for m in rec["matches"]} == {str(docs / "a.md"): [39201],
                                                                  str(docs / "sub" / "b.json"): [39203]}
    assert rec["unknown"] == [{"path": str(docs / "sub" / "b.json"), "numbers": [39203]}]
    assert rec["result"] == "unknown_found" and rec["stopped"] == []
    assert rec["counts"]["symlinks_skipped"] == 2 and rec["counts"]["binary_skipped"] == 1
    assert rec["counts"]["excluded_dirs"] == 2
    ok = SR.scan(39201, 39206, [docs], [run_dir], known + [{"path": str(docs / "sub" / "b.json"), "numbers": [39203],
                                                            "reason": "テスト"}])
    assert ok["result"] == "no_unknown"
    assert SR.scan(39201, 39206, [docs / "link.md"], [], [])["result"] == "stopped"
    assert SR.scan(39201, 39206, [run_dir], [run_dir], [])["result"] == "stopped"
    assert SR.scan(39201, 39206, [docs / "sealed"], [], [])["result"] == "stopped"
    os.mkfifo(docs / "fifo")
    assert SR.scan(39201, 39206, [docs], [run_dir], [])["result"] == "stopped"     # 判断できないものがあれば止める


def test_the_local_seed_check_cli_writes_the_record_once(tmp_path, capsys) -> None:
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "x.md").write_text("39001\n")
    record = tmp_path / "rec.json"
    code = SR.main(["--first", "39001", "--last", "39200", "--target", str(tmp_path / "d"), "--record", str(record)])
    assert code == 1 and json.loads(record.read_text())["unknown"][0]["numbers"] == [39001]
    out = json.loads(capsys.readouterr().out)
    assert set(out) == {"result", "counts", "unknown_paths"}
    with pytest.raises(FileExistsError):
        SR.main(["--first", "39001", "--last", "39200", "--target", str(tmp_path / "d"), "--record", str(record)])
