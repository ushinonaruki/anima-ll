"""実験 0045 ③ の道具の契約テストのうち、seed を使わないもの（脳を組み立てない・Pulse を進めない）。

- 固定の設計・事前登録の値：区間・29 系・移植の先・X1・X2・閾値の表・札の E と規則
- 量と判定の算術（手で作った s と、手で作った最小の記録）：T・S・I の定義と書き下しの一致、区分の順、SE-T11 の代数、J_T の境、
  E_T、Clopper–Pearson と五数（0042 と同じ計算）、結果の形（reporting_order）
- 操作の確認の部品：役の期待、層 A の整合、組の和、最初の分かれ、S0〜S5 の順、形の崩れた記録の fail-closed、盲検（技術の確認は
  現象の量を計算しない）、OP13 の算術の照合（T・S・I と δ_C・Δ・δ_R の独立の書き下し、構造の前提）
- 記述：S に構造の札を付けない、ビット単位の一致、全個体の分母、T ≠ 0 で S が 0・NA の内訳、S の NA の系の名
- 解析の順（実物の analysis_worker を fork せずに）：全個体の技術の確認 → 算術 → 量。後ろの無効・同じ個体の前の不成立・二巡目の
  改変で、算術・量に進まない
- 段の監督（一時の bare の git を origin にする。測定と確認は偽物）：段の順、公開の出力（解析は結果の SHA-256 だけ）、無効、札の
  前の拒否（OP1 の三つの組・関門の valid_pass・前の段の外部の受理）、一度だけ、失敗、資源の上限、手元の書き込みの失敗は未確定、
  結果の本体の別の公開
- 共通の monitor：実効の cgroup（v1・v2・祖先・隠れた祖先・途中の階の欠け）、読めないときの停止（VmRSS の欠け・ディスクの範囲）、
  止めた数と残った数、このセッションだけを止める（born が分からなければ止めない・pidfd で確かめて送る）、monitor の判定と終了の値、
  外部の受理の分類（決めた規則）と main に置く記録
- 契約テストの口：既定の名前（集めるだけ）、完全性の判定、組①（--suite）・組②の、一つの組の一つの GO につき一度だけの札と結果、
  札の push の成否不明は未確定、範囲の既知の道。段の実行の時の OP1 は確定した記録だけを照らす（名前を集め直さない）
- 組②の範囲の照合（架空の正本と、架空の範囲）：全 branch の先端を凍結の照合と同じ出現で読む、審査済みの結果の札だけを区別する、
  五つの欄の違い・検索の空と欠け・一覧の途中の変化・どの git の読み取りの失敗と警告も通さない、前から手元に残る ref も読む。
  拒んだときは、集める・走らせる・push がどれも 0 回
- seed の範囲の手元の照合：許した根、祖先の symlink・ハードリンク・除外の実体を読まない
"""

import copy
import errno
import hashlib
import importlib.util
import json
import os
import random
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable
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


def _install_capacity2_guard(module):
    """capacity2_seeds の入口で、実物の予約なら算出の前に止める（記録して、道具の拒否として飲み込まれても後で落とす）。
    step_seeds・reserved_ranges・forbidden_for もこの名を通る。この file を別の名で読み込んでも、一つの守りを共有する。"""
    if getattr(module.capacity2_seeds, "guarded", False):
        return module.capacity2_seeds
    original = module.capacity2_seeds

    class RealCapacity2Computation(AssertionError):
        """実物の固定の設計の予約が capacity2 の組の算出に届いた（テストでは算出しない。変更文書 §4・承認の範囲）。"""

    attempts: list[str] = []

    def guarded(fixed: dict) -> range:
        if fixed.get("seeds_reserved") == REAL_RESERVED:
            attempts.append("capacity2_seeds")
            raise RealCapacity2Computation("実物の固定の設計から capacity2 の組を算出しない")
        return original(fixed)
    guarded.guarded, guarded.error, guarded.attempts = True, RealCapacity2Computation, attempts
    module.capacity2_seeds = guarded
    return guarded


_GUARD = _install_capacity2_guard(S3)
RealCapacity2Computation = _GUARD.error
REAL_CAPACITY2_ATTEMPTS = _GUARD.attempts


@pytest.fixture(autouse=True)
def no_real_capacity2_computation():
    """どのテストも、実物の固定の設計の予約を capacity2 の組の算出に渡さない（渡せば、このテストを失敗にする）。"""
    REAL_CAPACITY2_ATTEMPTS.clear()
    yield
    assert REAL_CAPACITY2_ATTEMPTS == [], "実物の固定の設計から capacity2 の組を算出しようとした"
DECL = json.loads((EXP / "gate_declaration.json").read_text(encoding="utf-8"))
FIXED = json.loads((EXP / "fixed_before_gate.json").read_text(encoding="utf-8"))
REAL_RESERVED = copy.deepcopy(FIXED["seeds_reserved"])   # 実物の固定の設計の予約（capacity2 の組の算出に渡さない）
PREREG = json.loads((EXP / "study3_preregistration.json").read_text(encoding="utf-8"))
ROLES = {"cue": "s2", "source1": "s3", "source2": "s1"}     # 手で置いた役（脳を作らない）


# ---- 固定の設計の値 ----------------------------------------------------------------------------------------------

def test_the_six_checked_files_have_the_fixed_hashes() -> None:
    assert G.check_files(ROOT, S3.CHECKED_FILES)["preregistration"] == S3.PREREG_SHA256
    assert {n: d for n, (_r, d) in S3.CHECKED_FILES.items() if n not in ("preregistration", "capacity_amendment")} == \
        {n: d for n, (_r, d) in G.CHECKED_FILES.items()}
    assert S3.CHECKED_FILES["capacity_amendment"] == (S3.AMENDMENT_REL, S3.AMENDMENT_SHA256)    # #233 の受理版 v0.3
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


def _exp() -> "C.Expected":
    return C.Expected(PLAN, "smoke", (1, 2), ((10, 20),), "f" * 64, {"x": "y"}, {"t": "h"}, "c" * 40)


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


def test_the_technical_checks_compute_no_phenomenon_quantity(monkeypatch) -> None:
    """盲検：技術の確認の OP13（測定の段と解析の一巡目）は数え直しの整合だけで、量の関数（s・T・δ）を呼ばない。量に触れるのは
    解析の二巡目の arithmetic_problems だけ。"""
    called = []

    def trap(*a, **k):
        called.append(1)
        raise RuntimeError("quantity computed")
    for name in ("quantities", "individual", "share", "delta_c", "delta_r", "counts"):
        monkeypatch.setattr(AN, name, trap)
    out = []
    C._op13(_blank_run(), _exp(), out)
    assert out == [] and called == []
    with pytest.raises(RuntimeError):
        C.arithmetic_problems(_blank_run(), _exp())
    assert called


# ---- OP13 の算術の照合（手で作った記録。脳を作らない） ---------------------------------------------------------------

def _arith_run(**kw) -> dict:
    """fake_run に、P_E の Σ の接続（境界の W と同じ値）を足した記録（arithmetic_problems が読む欄）。"""
    run = fake_run({"G_K4WC_A1_Wc": (3, 1), "G_K4WR_A2_Wd": (2, 2), "G_K4WC_A2_X1": (4, 0)}, **kw)
    for n in M.BODIES:
        run["bodies"][n]["sigma_end"] = {"connections": {k: {"weight": v} for k, v in run["boundary"]["W"][n].items()}}
    return run


def _aexp() -> "C.Expected":
    return C.Expected(PLAN, "main", (1,), (), "f" * 64, {}, {}, "c" * 40)


def test_the_arithmetic_check_recomputes_t_s_i_and_the_weight_quantities_independently() -> None:
    run = _arith_run()
    assert C.arithmetic_problems(run, _aexp()) == []
    wo = C.written_out_weights(run)
    ind = AN.individual(run)
    assert wo["Delta"] == ind["Delta"] and wo["delta_R"]["W_R"] == ind["delta_R"]["W_R"]
    r = run["roles"]["K4"]
    edge = M.cid(r["cue"], r["source1"])
    broken = copy.deepcopy(run)                                  # 境界の W だけが Σ と違う：δ_C・Δ が合わない
    broken["boundary"]["W"]["B_K4WR_A1"][edge] += 0.001
    found = C.arithmetic_problems(broken, _aexp())
    assert any("δ_C" in x for x in found) and any("Δ" in x for x in found)
    broken = copy.deepcopy(run)                                  # R → 源の重みだけが違う：δ_R が合わない
    broken["bodies"]["B_K4WC_A2"]["sigma_end"]["connections"][M.cid("s4", r["source2"])]["weight"] += 0.001
    assert any("δ_R" in x for x in C.arithmetic_problems(broken, _aexp()))


def test_the_arithmetic_check_holds_the_structural_premises(monkeypatch) -> None:
    run = _arith_run(k_star=None)                                # k* なしなのに T が 0 でない記録
    assert any("構造的な 0" in x for x in C.arithmetic_problems(run, _aexp()))
    run = _arith_run()
    real = AN.individual

    def labelled(r):                                            # S に構造の札を付ける解析は止める
        out = real(r)
        out["class_S"]["W_C"] = "structural_identity"
        return out
    monkeypatch.setattr(AN, "individual", labelled)
    assert any("S に構造の札" in x for x in C.arithmetic_problems(run, _aexp()))


# ---- 記述（E）：S に構造の札を付けない・ビット単位の一致・全個体の分母 --------------------------------------------------

def test_s_never_carries_a_structural_label_and_weights_compare_bitwise() -> None:
    f = Fraction
    assert AN.classify_s(None, {"A1": None, "A2": f(1)}) == "undefined"
    assert AN.classify_s(f(0), {"A1": f(0), "A2": f(0)}) == "both_zero"
    assert AN.classify_s(f(0), {"A1": f(1, 3), "A2": f(-1, 3)}) == "cancellation"
    assert AN.classify_s(f(1, 5), {"A1": f(1, 5), "A2": f(0)}) == "plus"
    assert AN.bitwise_equal({"a": 0.005}, {"a": 0.005}) and not AN.bitwise_equal({"a": 0.0}, {"a": -0.0})
    assert not AN.bitwise_equal({"a": float("nan")}, {"a": float("nan")})
    assert not AN.bitwise_equal({"a": 1.0}, {"b": 1.0})
    for kw in ({"k_star": None, "equal_w": True}, {"equal_w": True}):
        ind = AN.individual(fake_run({}, **kw))
        assert set(ind["class_T"].values()) <= {"structural_zero", "structural_identity"}
        assert set(ind["class_S"].values()) == {"both_zero"}           # T の構造の札は S に移らない
    run = fake_run({}, equal_w=True)
    r = run["roles"]["K4"]
    edge = M.cid(r["cue"], r["source1"])
    run["boundary"]["W"]["B_K4WC_A1"][edge], run["boundary"]["W"]["B_K4WC_A2"][edge] = 0.0, -0.0
    ind = AN.individual(run)
    assert ind["W_equal"]["K4WC"] is False and ind["class_T"]["W_C"] == "both_zero"   # 数で等しくても恒等にしない
    assert ind["delta_C_zero"]["W_C"] == "numerically_equal"


def test_the_descriptions_use_all_individuals_and_name_undefined_s_systems() -> None:
    rng = random.Random(5)
    individuals = {}
    for seed in range(1, 21):
        counts = {n: (rng.randint(0, 4), rng.randint(0, 4)) for n in M.CLONES}
        individuals[seed] = AN.individual(fake_run(counts, k_star=rng.choice([None, 3])))
    d = AN.aggregate(individuals, PREREG)["descriptions"]
    for w in AN.WORLDS:
        e = d[f"E_T_{w}"]
        assert e["n_all"] == 20
        assert e["p_nz_of_all"]["denominator"] == 20 and e["p_nz_of_all"]["denominator_name"] == "all_individuals"
        assert e["p_any_of_all"]["denominator"] == 20 and e["p_nz"]["denominator_name"] == "defined"
        assert e["p_nz_of_all"]["count"] == e["m_nonzero"]
        s = d[f"S_{w}"]
        want = {k: sum(1 for i in individuals.values() if i["class_T"][w] in ("plus", "minus") and i["class_S"][w] == k)
                for k in ("undefined", "both_zero", "cancellation")}
        assert s["T_nonzero_with_S_zero_or_undefined"] == want
        names = [n for i in individuals.values() for n in i["undefined_S"][w]]
        assert s["undefined_breakdown"]["by_system"] == {n: names.count(n) for n in sorted(set(names))}
        assert all(n.endswith(("_X1", "_X2")) for n in names)
        assert sum(sum(v.values()) for v in s["S_classes_by_T_class"].values()) == 20


# ---- 段の監督（偽の測定と確認。一時の bare の git） -------------------------------------------------------------------

def _git(repo: Path, *args, check=True):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    res = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env, check=False)
    if check and res.returncode != 0:
        raise AssertionError(res.stderr)
    return res.stdout.strip()


GO = "https://github.com/ushinonaruki/anima-ll/pull/999#pullrequestreview-123"
SEED_GO = "https://github.com/ushinonaruki/anima-ll/pull/999#pullrequestreview-456"
ACCEPT = "https://github.com/ushinonaruki/anima-ll/pull/999#pullrequestreview-789"
LABELS = {"main": [1, 2], "smoke": [3, 4], "capacity": [5, 6], "analysis": [1, 2],
          "capacity2": [253, 260]}          # make_test_fixed の範囲の上端の最大 252 の次の 8 個（変更文書 §4 の規則。手で作った番号）
EXCEPTION = {"amendment_sha256": S3.AMENDMENT_SHA256, "old_approval_sha256": S3.OLD_APPROVAL_SHA256,
             "old_external_sha256": S3.OLD_EXTERNAL_SHA256,
             "decision": S3.DECISION_URL, "amendment_acceptance": S3.AMENDMENT_ACCEPTANCE_URL,
             "disk_estimate": dict(S3.DISK_ESTIMATE)}
SUITE_NAMES = ["tests.integration.test_x::test_a", "tests.integration.test_x::test_b"]


def make_test_fixed(**wall) -> dict:
    """seed の範囲を手で作った札の番号にした固定の設計の写し（脳を作らない）。"""
    f = copy.deepcopy(FIXED)
    f["seeds_reserved"] |= {"main": [1, 2], "smoke_blind": [3, 4], "contract_synthetic": [101, 199],
                            "gate_synthetic": [201, 240], "capacity_synthetic": {"gate": [251, 252], "study": [5, 6]}}
    f["sample"] = {"individuals": 2, "main_seeds": {"first": 1, "last": 2}, "no_exclusion": True}
    f["resource_limits"]["wall_time_minutes"] |= wall
    return f


SUITE_GO = "https://github.com/ushinonaruki/anima-ll/pull/999#pullrequestreview-654"


def _contract_claim(repo: dict, kind: str, go: str, *, names=None, outcome="passed", extra_file=False,
                    claim_change=None) -> dict:
    """契約の組の札と結果を、run_study3_contract.py と同じ形で正本に置く（走らせない。手で作った結果）。"""
    git, head = S3.Git(repo["work"]), repo["measurement"]
    files = RC.KIND_FILES[kind]
    names = sorted(RC.EXPECTED_NAMES) if names is None else list(names)
    claim = {"kind": kind, "go": go, "commit": head, "test_files": files, "collected_sha256": S3.names_digest(names),
             "collected_count": len(names), "identity_before_sha256": "0" * 64, "claimed_at": "t"}
    claim_bytes = G._json_bytes(claim)
    c1 = git.commit_files({"claim.json": claim_bytes}, head, "claim")
    assert git.push_create(c1, S3.contract_ref(kind, go)) == "created"
    tests = [[n, outcome if i == 0 else "passed"] for i, n in enumerate(names)]
    verdict = {"complete": True, "all_passed": outcome == "passed", "pytest_exit": 0 if outcome == "passed" else 1,
               "problems": [], "tests": tests, "names_outside_the_default": 0,
               "counts": {o: sum(1 for _n, r in tests if r == o) for o in RC.OUTCOMES}}
    result = RC.result_record(kind, head, go, {f: G.sha256_file(repo["work"] / f) for f in files}, verdict, True)
    tree = {"claim.json": G._json_bytes({**claim, **(claim_change or {})}), "result.json": G._json_bytes(result)}
    if extra_file:
        tree["extra.json"] = b"{}\n"
    c2 = git.commit_files(tree, c1, "result")
    assert git.push_update(c2, S3.contract_ref(kind, go), c1)
    return {"go": go, "acceptance": ACCEPT, "run_commit": head, "claim_digest": S3.contract_claim_digest(kind, go),
            "result_commit": c2}


@pytest.fixture
def repo(tmp_path):
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    _git(tmp_path, "init", "--quiet", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "init", "--quiet", "-b", "main", str(work))
    decl = G.CHECKED_FILES["declaration"][1]
    gate_records = [f"{S3.ATTEMPTS_REL}/{n}" for n in (G.claim_name("gate", decl), G.attempt_name("gate", decl, "completed"),
                                                       f"gate-external-{decl}.json")]     # main の関門の公開の記録
    files = [r for r, _d in S3.CHECKED_FILES.values()] + list(S3.TOOL_FILES) + list(S3.CONTRACT_TEST_FILES) + gate_records
    for rel in files:
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, work / rel)
    (work / "src").symlink_to(ROOT / "src")
    _git(work, "add", "-A")
    _git(work, "commit", "--quiet", "-m", "base")
    _git(work, "remote", "add", "origin", str(origin))
    _git(work, "push", "--quiet", "origin", "main")
    _git(work, "branch", "--quiet", "--set-upstream-to=origin/main")
    r = {"origin": origin, "work": work, "tmp": tmp_path, "measurement": _git(work, "rev-parse", "HEAD"),
         "local": tmp_path / "local_attempts", "accepted": {}}
    r["contract"] = {"suite": _contract_claim(r, "suite", SUITE_GO, names=SUITE_NAMES),
                     "study3_seeds": _contract_claim(r, "study3_seeds", SEED_GO)}
    return r


def _contract_tests(repo) -> dict:
    gate = {"reuse_of": "#222", "acceptance": ACCEPT, "run_commit": repo["measurement"],
            "names_sha256": S3.names_digest(RC.R.EXPECTED_NAMES), "count": 54}
    return {"suite": dict(repo["contract"]["suite"]), "study3_seeds": dict(repo["contract"]["study3_seeds"]),
            "gate_seeds": gate}


def _approval(repo, step: str, **override) -> dict:
    work = repo["work"]
    first, last = LABELS[step]
    tools = S3.tool_file_hashes(work)
    data = {"step": step, "prereg_id": S3.PREREG_ID, "prereg_sha256": S3.PREREG_SHA256, "go": GO,
            "measurement_commit": repo["measurement"], "checked_files": S3.checked_hashes(S3.CHECKED_FILES),
            "tool_files": tools, "monitor_sha256": tools[S3.MONITOR_REL], "environment": G.current_environment(),
            "seeds": [first, last], "contract_tests": _contract_tests(repo),
            "prior_acceptance": {p: {"review": ACCEPT, "external_sha256": repo["accepted"].get(p, "0" * 64)}
                                 for p in S3.PRIOR[step]}}
    if step == "capacity2":
        data["capacity_exception"] = dict(EXCEPTION)
    if step in S3.MEASURE_STEPS:
        data["seed_recheck"] = {"use": step, "range": [first, last], "result": "no_overlap",
                                "checked_at_commit": repo["measurement"], "known_non_seed_mentions": [],
                                "scopes": {s: "照合した（テスト）" for s in S3.SEED_RECHECK_SCOPES}}
    data.update(override)
    return data


def _commit(work: Path, files: dict[str, str | bytes], message: str) -> None:
    for rel, text in files.items():
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            (work / rel).write_bytes(text)
        else:
            (work / rel).write_text(text, encoding="utf-8")
    _git(work, "add", "-A")
    _git(work, "commit", "--quiet", "-m", message)
    _git(work, "push", "--quiet", "origin", "main")


def _commit_approval(repo, step, data) -> None:
    _commit(repo["work"], {f"{S3.APPROVALS_REL}/study3_{step}.json": json.dumps(data, ensure_ascii=False) + "\n"},
            f"approve {step}")


def fake_tools(fail: dict | None = None, *, individual=None, calls: Path | None = None):
    """偽の測定・確認・解析（脳を作らない）。fail：確認の名 → 不成立にする seed の集合。worker は fork した子なので、呼ばれた
    ことは calls のファイルに書く（親の変数には残らない）。"""
    fail = fail or {}

    def note(what: str) -> None:
        if calls is not None:
            with open(calls, "a", encoding="utf-8") as f:
                f.write(what + "\n")

    def check(data, seed, exp):
        assert data["meta"]["seed"] == seed and data["run"] == {"seed": seed, "fake": True}
        note(f"check {seed}")
        return {k: (["偽の不成立"] if seed in fail.get(k, ()) else []) for k in C.PER_INDIVIDUAL}

    def arithmetic(run, exp):
        note(f"arithmetic {run['seed']}")
        return ["偽の算術の不一致"] if run["seed"] in fail.get("arithmetic", ()) else []

    def ind(run):
        note(f"individual {run['seed']}")
        return {"seed": run["seed"]}
    return SimpleNamespace(
        measure=SimpleNamespace(plan_from=lambda d, f: "plan"),
        checks=SimpleNamespace(make_expected=lambda *a, **k: k, check_individual=check, arithmetic_problems=arithmetic),
        analysis=SimpleNamespace(individual=individual or ind, load_prereg=lambda: {},
                                 aggregate=lambda inds, pre: {"fake_result": sorted(inds)}))


def _ctx(work: Path, tools=None, *, measure=None, local: Path | None = None, **kw) -> "S3.Context":
    kw.setdefault("children_peak", lambda: 0)
    kw.setdefault("seed_scan", lambda git, a, b: [])
    kw.setdefault("gate_pass", lambda git, prereg: [])
    kw.setdefault("old_capacity", lambda git, attempts_dir: [])        # 旧容量の状態の照合（§5）は専用のテストで確かめる
    kw.setdefault("launch_check", lambda git, head, approval_sha, monitor_sha, digest, token: [])   # 起動の札（§7）も同じ
    kw.setdefault("canonical", lambda git: None)                    # 正本の照合を差し替えるテストは、ここに渡す
    tools = tools or fake_tools()
    return S3.Context(git=S3.Git(work), root=work, attempts_dir=local or work.parent / "local_attempts",
                      load_tools=lambda root: tools,
                      measure=measure or (lambda t, seed, plan: {"seed": seed, "fake": True}), **kw)


def _run(repo, step, out=None, fixed=None, **ctx_kw):
    ctx = _ctx(repo["work"], local=repo["local"], **ctx_kw)
    return S3.run_step(step, DECL, fixed or make_test_fixed(), S3.PREREG_SHA256, repo["tmp"] / (out or step), ctx)


LAUNCH_TOKEN = "ab" * 32                  # 手で置いた起動の札の token の元の値（テストの版）


def _launch_marker(repo, head: str, approval_sha: str, monitor_sha: str) -> dict:
    """capacity2 の起動の札を、作業木に触れずに fixture の正本に一度だけ置き、external.json の launch の欄を返す。"""
    git = S3.Git(repo["work"])
    tip = S3.G._remote_tip(git, S3.LAUNCH_REF)
    if tip is None:
        payload = marker_payload(head, approval_sha, monitor_sha)
        tip = git.commit_files({"launch.json": S3.G._json_bytes(payload)}, head, "launch (test)")
        assert git.push_create(tip, S3.LAUNCH_REF) == "created"
    raw = git.out_bytes("cat-file", "blob", f"{tip}:launch.json")
    return {"ref": S3.LAUNCH_REF, "commit": tip, "verified": True, "token_sha256": json.loads(raw)["token_sha256"],
            "marker_sha256": hashlib.sha256(raw).hexdigest()}


TEST_P4 = {"free_bytes": 3 * 10 ** 9, "w_remaining_bytes": 0, "budget_bytes": 3 * 10 ** 9, "measured_on": "テストの版"}


def marker_payload(head: str, approval_sha: str, monitor_sha: str, *, token: str = LAUNCH_TOKEN, **change) -> dict:
    """手で作った起動の札の launch.json（S3.marker_field_problems の形を満たす値）。"""
    return {"experiment": S3.EXPERIMENT, "step": "capacity2", "prereg_sha256": S3.PREREG_SHA256,
            "amendment_sha256": S3.AMENDMENT_SHA256, "approval_sha256": approval_sha, "monitor_sha256": monitor_sha,
            "repo_head": head, "token_sha256": hashlib.sha256(token.encode("ascii")).hexdigest(),
            "created_at": "2026-01-01T00:00:00+00:00", "precheck_sha256": "1" * 64, "dry_run_external_sha256": "2" * 64,
            "p4": {"commands2": dict(TEST_P4), "commands3b": dict(TEST_P4)},
            "git_config": dict(S3.GIT_SAFE_VALUES)} | change


def _external(repo, step: str, out: Path, record: Path, inp: Path | None, **change) -> dict:
    """monitor の external.json の手で作った写し（決めた欄。資源の値は上限の中の手で置いた値）。"""
    local, d = repo["local"], S3.PREREG_SHA256
    claim = json.loads((local / S3.claim_name(step, d)).read_text(encoding="utf-8"))
    attempts = [p for p in local.iterdir() if p.name.startswith(f"study3-{step}-attempt-")]
    attempt = json.loads(attempts[0].read_text(encoding="utf-8")) if attempts else {}
    fc = attempt.get("final_check") or {}
    approval_raw = G.Git(repo["work"]).show(claim["head"], f"{S3.APPROVALS_REL}/study3_{step}.json")
    status = attempt.get("status", "unconfirmed")
    limits = MON.limits_of(FIXED, step)
    ext = {"started": True, "refused": None, "exit_code": {"completed": 0, "invalid": 3, "failed": 4}.get(status, 5),
           "stopped_by_monitor": None, "stopped_processes": 0, "remaining_after_stop": 0, "leftover_after_exit": 0,
           "remaining_after_leftover_stop": 0, "unreadable_at_stop": 0, "identity_unknown": False, "child_stopped": True,
           "max_session_processes": 2, "repo_head": claim["head"],
           "approval_sha256": hashlib.sha256(approval_raw).hexdigest(),
           "monitor_sha256": json.loads(approval_raw)["monitor_sha256"],
           "command": MON.tool_command(repo["work"].resolve(), step, out.resolve(),
                                       None if inp is None else inp.resolve(), True),
           "tool_stdout_category": MON.stream_category(record / "tool_stdout.txt", "stdout"),
           "tool_stderr_category": MON.stream_category(record / "tool_stderr.txt", "stderr"),
           "wall_seconds_to_exit": fc.get("wall_seconds", 1.0) + 0.5, "ru_maxrss_bytes_tree": 10 ** 8,
           "max_process_hwm_bytes": 10 ** 8, "max_session_rss_sum_bytes": 2 * 10 ** 8,
           "monitor_self_maxrss_bytes": 2 * 10 ** 7, "out_dir_bytes": MON.scope_bytes(out),
           "sealed_dir_bytes": fc.get("sealed_bytes", MON.scope_bytes(out / "sealed")), "record_dir_bytes": 100,
           "disk_total_bytes": MON.disk_total([out, record, repo["work"] / MON.ATTEMPTS] + ([inp] if inp else [])) + 100,
           "oom_kills_before": 0, "oom_kills_after": 0, "child_cgroup_same_as_monitor": True,
           "cgroup_after_readable": True, "session": {"sid": 1, "born": 1}, "mem_total_bytes": 8 * 10 ** 9,
           "mem_available_bytes_at_start": 7 * 10 ** 9, "disk_free_bytes_at_start": 2 * 10 ** 9, "cpu_count": 2,
           "limits": limits, "cgroup_effective_limit": None}
    if step in MON.LAUNCH_STEPS:
        ext["launch"] = _launch_marker(repo, claim["head"], ext["approval_sha256"], ext["monitor_sha256"])
    ext.update(change)
    ext["monitor_verdict"] = MON.monitor_verdict(ext, limits)
    return ext


def _accept(repo, step: str, *, out: str | None = None, inp: Path | None = None, monitor_exit: int = 0,
            monitor_stderr: bytes = b"", commit: bool = True, external: dict | None = None, remnants=(0, 0),
            git=None, **change) -> tuple[dict, dict[str, bytes]]:
    """外部の受理（monitor_0045 の acceptance）を、手で作った external.json で行い、main に置く記録を commit する。"""
    tmp = repo["tmp"]
    out_dir = tmp / (out or step)
    record = tmp / f"record-{step}-{len(list(tmp.glob('record-*')))}"
    record.mkdir()
    public = out_dir / "public_report.json"
    attempts = [p for p in repo["local"].iterdir() if p.name.startswith(f"study3-{step}-attempt-")]
    printed = json.loads(public.read_text()) if public.exists() else \
        (json.loads(attempts[0].read_text()).get("public") if attempts else None)
    (record / "tool_stdout.txt").write_text("" if printed is None else json.dumps(printed, ensure_ascii=False) + "\n")
    (record / "tool_stderr.txt").write_bytes(b"")
    ext = external if external is not None else _external(repo, step, out_dir, record, inp, **change)
    if ext != {}:
        (record / "external.json").write_text(json.dumps(ext, ensure_ascii=False))
    (tmp / "mon_out").write_bytes(b"")
    (tmp / "mon_err").write_bytes(monitor_stderr)
    acc, files = MON.acceptance(repo=repo["work"], step=step, record=record, out=out_dir, inp=inp,
                                monitor_exit=monitor_exit, monitor_stdout=tmp / "mon_out",
                                monitor_stderr=tmp / "mon_err", tool=S3, git=git or S3.Git(repo["work"]),
                                remnants=lambda sid, born: remnants, attempts_dir=repo["local"])
    if commit and files:
        _commit(repo["work"], {f"{S3.ATTEMPTS_REL}/{n}": b for n, b in files.items()}, f"record {step}")
        repo["accepted"][step] = hashlib.sha256(files[S3.external_name(step, S3.PREREG_SHA256)]).hexdigest()
    return acc, files


def _through(repo, last: str, **kw) -> dict:
    """容量 → smoke → 本番 → 解析 を、last まで順に完了させ、外部の受理の記録を main に入れる。"""
    outcomes = {}
    for step in S3.STEPS[:S3.STEPS.index(last) + 1]:
        _commit_approval(repo, step, _approval(repo, step))
        inp = None
        if step == "analysis":
            inp = repo["tmp"] / "main" / "sealed"
            kw = kw | {"analysis_input": inp}
        outcomes[step] = _run(repo, step, **kw)
        assert outcomes[step].status == "completed", step
        acc, _files = _accept(repo, step, inp=inp)
        assert acc["outcome_class"] == "accepted_completed", (step, acc["checks"], acc["limits_within"])
    return outcomes


def test_the_four_steps_run_in_order_and_publish_only_their_allowed_outputs(repo) -> None:
    out = _through(repo, "analysis")
    d = S3.PREREG_SHA256
    for step in S3.CAPACITY_STEPS:
        cap = out[step].public
        assert set(cap) == {"prereg_sha256", "step", "status", *S3.RESOURCE_KEYS} and cap["status"] == "completed"
    ok = {c: "ok" for c in S3.CHECK_IDS}
    assert out["smoke"].public == {"prereg_sha256": d, "step": "smoke", "status": "completed", "checks": ok}
    assert out["main"].public == {"prereg_sha256": d, "step": "main", "status": "completed", "checks": ok}
    result = repo["tmp"] / "analysis" / "sealed" / "analysis_result.json"
    assert out["analysis"].public == {"prereg_sha256": d, "step": "analysis", "status": "completed", "checks": ok,
                                      "result_sha256": G.sha256_file(result)}     # 結果の本体は公開しない
    sealed = repo["tmp"] / "main" / "sealed"
    assert sorted(p.name for p in sealed.iterdir() if p.name.startswith("individual_")) == \
        ["individual_1.json.gz", "individual_2.json.gz"]
    assert all(oct(p.stat().st_mode)[-3:] == "400" for p in sealed.iterdir())
    record = S3.read_record((sealed / "individual_1.json.gz").read_bytes())
    assert set(record["meta"]) == C.META_KEYS and record["meta"]["step"] == "main"
    for step in S3.STEPS:
        tip = G.Git(repo["work"]).remote_refs(S3.CLAIM_REF_PREFIX)[S3.claim_ref(step, d)]
        assert _git(repo["work"], "ls-tree", "--name-only", tip).split() == ["attempt.completed.json", "claim.json"]
        main_record = json.loads((repo["work"] / S3.ATTEMPTS_REL / S3.attempt_name(step, d, "completed")).read_text())
        assert "final_check" not in main_record                    # 資源の生の値は main に置かない
        local_record = json.loads((repo["local"] / S3.attempt_name(step, d, "completed")).read_text())
        assert set(local_record["final_check"]) == S3.FINAL_CHECK_KEYS


def test_the_result_body_is_published_only_by_the_separate_step_after_acceptance(repo, capsys) -> None:
    _through(repo, "analysis")
    ctx = _ctx(repo["work"], local=repo["local"])
    sealed = repo["tmp"] / "analysis" / "sealed"
    dest = repo["tmp"] / "published" / "result.json"
    rep = S3.publish_result(sealed, dest, make_test_fixed(), S3.PREREG_SHA256, ctx)
    assert rep == {"prereg_sha256": S3.PREREG_SHA256, "status": "published",
                   "result_sha256": G.sha256_file(sealed / "analysis_result.json")}
    assert dest.read_bytes() == (sealed / "analysis_result.json").read_bytes()
    with pytest.raises(S3.AttemptRefused):
        S3.publish_result(sealed, dest, make_test_fixed(), S3.PREREG_SHA256, ctx)          # 上書きしない
    with pytest.raises(S3.AttemptRefused):
        S3.publish_result(sealed, repo["work"] / "x.json", make_test_fixed(), S3.PREREG_SHA256, ctx)
    copy_dir = repo["tmp"] / "tampered"
    shutil.copytree(sealed, copy_dir)
    os.chmod(copy_dir / "analysis_result.json", 0o600)
    (copy_dir / "analysis_result.json").write_text("{}")
    with pytest.raises(S3.AttemptRefused):
        S3.publish_result(copy_dir, repo["tmp"] / "p2.json", make_test_fixed(), S3.PREREG_SHA256, ctx)
    code = S3.main(["--publish", "--input", str(sealed), "--out", str(repo["tmp"] / "p3.json")], ctx=ctx)
    printed = capsys.readouterr().out.strip().splitlines()
    assert code == S3.EXIT_DONE and len(printed) == 1 and json.loads(printed[0])["status"] == "published"
    assert S3.main(["--publish", "--step", "analysis", "--input", str(sealed), "--out", str(repo["tmp"] / "p4")],
                   ctx=ctx) == S3.EXIT_REFUSED


def test_publication_is_refused_from_an_unmerged_branch_with_the_acceptance_records(repo) -> None:
    """外部の受理の記録を置いた未統合の branch（正本の branch には含まれる）からは公開しない。main に入った後だけ。"""
    _through(repo, "main")
    _commit_approval(repo, "analysis", _approval(repo, "analysis"))
    inp = repo["tmp"] / "main" / "sealed"
    assert _run(repo, "analysis", analysis_input=inp).status == "completed"
    _acc, files = _accept(repo, "analysis", inp=inp, commit=False)
    work = repo["work"]
    _git(work, "checkout", "--quiet", "-b", "records-analysis")
    for n, b in files.items():
        (work / S3.ATTEMPTS_REL / n).write_bytes(b)
    _git(work, "add", "-A")
    _git(work, "commit", "--quiet", "-m", "records (unmerged)")
    _git(work, "push", "--quiet", "origin", "records-analysis")
    ctx = _ctx(work, local=repo["local"])
    sealed = repo["tmp"] / "analysis" / "sealed"
    with pytest.raises(S3.AttemptRefused):
        S3.publish_result(sealed, repo["tmp"] / "p.json", make_test_fixed(), S3.PREREG_SHA256, ctx)
    assert not (repo["tmp"] / "p.json").exists()
    _git(work, "push", "--quiet", "origin", "records-analysis:main")            # 統合の後
    _git(work, "checkout", "--quiet", "main")
    _git(work, "merge", "--quiet", "--ff-only", "origin/main")
    rep = S3.publish_result(sealed, repo["tmp"] / "p.json", make_test_fixed(), S3.PREREG_SHA256, ctx)
    assert rep["status"] == "published"


def test_publication_is_refused_without_the_external_acceptance(repo) -> None:
    _through(repo, "main")
    _commit_approval(repo, "analysis", _approval(repo, "analysis"))
    inp = repo["tmp"] / "main" / "sealed"
    assert _run(repo, "analysis", analysis_input=inp).status == "completed"
    ctx = _ctx(repo["work"], local=repo["local"])
    with pytest.raises(S3.AttemptRefused):
        S3.publish_result(repo["tmp"] / "analysis" / "sealed", repo["tmp"] / "p.json", make_test_fixed(),
                          S3.PREREG_SHA256, ctx)


def test_an_invalid_smoke_names_only_the_failed_checks_and_stops_the_main(repo) -> None:
    _through(repo, "capacity2")
    _commit_approval(repo, "smoke", _approval(repo, "smoke"))
    outcome = _run(repo, "smoke", tools=fake_tools({"OP8": {3}}))
    assert outcome.status == "invalid" and outcome.exit_code == S3.EXIT_INVALID
    assert outcome.public["checks"] == {c: ("fail" if c == "OP8" else "ok") for c in S3.CHECK_IDS}
    assert set(outcome.public) == {"prereg_sha256", "step", "status", "checks"}
    acc, files = _accept(repo, "smoke")
    d = S3.PREREG_SHA256
    assert acc["outcome_class"] == "invalid" and acc["checks"] is None and acc["limits_within"] is None
    assert sorted(files) == sorted([S3.claim_name("smoke", d), S3.attempt_name("smoke", d, "invalid"),
                                    S3.external_name("smoke", d)])
    assert "final_check" not in json.loads(files[S3.attempt_name("smoke", d, "invalid")])
    _commit_approval(repo, "main", _approval(repo, "main"))
    with pytest.raises(S3.AttemptRefused):
        _run(repo, "main")


def _analysis_worker(tmp: Path, tools, *, seeds=(1, 2, 3), records=None, root: Path = ROOT) -> dict:
    """解析の worker を、この作業木の上で直に（fork せずに）走らせ、封印の worker_result を返す（脳を作らない）。"""
    src = tmp / "main_sealed"
    src.mkdir()
    for seed in seeds:
        data = (records or {}).get(seed, {"seed": seed, "fake": True})
        (src / S3.individual_name(seed)).write_bytes(S3.record_bytes({"seed": seed}, data))
    meta = {"analysis_input": str(src), "main_sealed_sha256": G.Sealed(src, 0).digest(),
            "identity": S3.current_identity(root, S3.CHECKED_FILES), "tool_files": S3.tool_file_hashes(root),
            "measurement_commit": "c" * 40, "prereg_sha256": S3.PREREG_SHA256}
    sealed = G.Sealed(tmp / "out" / "sealed", 10 ** 9).open()
    ctx = SimpleNamespace(load_tools=lambda r: tools, root=root, checked_files=S3.CHECKED_FILES)
    S3.analysis_worker("analysis", DECL, make_test_fixed(), range(seeds[0], seeds[-1] + 1), sealed, ctx, meta)
    return json.loads((sealed.path / "worker_result.json").read_text(encoding="utf-8"))


def _events(path: Path) -> list[str]:
    return path.read_text().splitlines() if path.exists() else []


def _tools_for(tmp: Path, results: dict, *, arithmetic=None, on_arith=None):
    """check_individual の結末を seed ごとに決めた偽の部品。呼ばれた順を calls のファイルに書く。"""
    calls = tmp / "calls.txt"

    def note(x):
        with open(calls, "a") as f:
            f.write(x + "\n")

    def check(data, seed, exp):
        note(f"check {seed}")
        return {k: (["x"] if k in results.get(seed, ()) else []) for k in C.PER_INDIVIDUAL}

    def arith(run, exp):
        note(f"arithmetic {run['seed']}")
        if on_arith:
            on_arith(run["seed"])
        return (arithmetic or {}).get(run["seed"], [])

    def ind(run):
        note(f"individual {run['seed']}")
        return {"seed": run["seed"]}
    tools = SimpleNamespace(measure=SimpleNamespace(plan_from=lambda d, f: PLAN),
                            checks=SimpleNamespace(make_expected=lambda *a: "exp", check_individual=check,
                                                   arithmetic_problems=arith),
                            analysis=SimpleNamespace(individual=ind, load_prereg=lambda: {},
                                                     aggregate=lambda inds, pre: {"n": len(inds)}))
    return tools, calls


def test_the_analysis_checks_all_records_before_any_arithmetic_or_quantity(tmp_path) -> None:
    tools, calls = _tools_for(tmp_path, {3: {"OP5"}})               # 先頭は有効、後ろの記録が無効
    res = _analysis_worker(tmp_path, tools)
    assert res["status"] == "invalid" and res["failed_checks"] == ["OP5"] and res["stage"] == "technical"
    assert _events(calls) == ["check 1", "check 2", "check 3"]
    assert not (tmp_path / "out" / "sealed" / "analysis_result.json").exists()


def test_an_earlier_technical_failure_stops_the_arithmetic_of_the_same_individual(tmp_path) -> None:
    tools, calls = _tools_for(tmp_path, {1: {"OP3"}}, arithmetic={1: ["would fail"]})
    res = _analysis_worker(tmp_path, tools)
    assert res["failed_checks"] == ["OP3"] and "arithmetic 1" not in _events(calls)


def test_an_arithmetic_mismatch_is_invalid_without_quantities(tmp_path) -> None:
    tools, calls = _tools_for(tmp_path, {}, arithmetic={2: ["mismatch"]})
    res = _analysis_worker(tmp_path, tools)
    assert res["status"] == "invalid" and res["failed_checks"] == ["OP13"] and res["stage"] == "arithmetic"
    assert _events(calls) == ["check 1", "check 2", "check 3", "arithmetic 1", "arithmetic 2", "arithmetic 3"]


def test_a_record_changed_during_the_second_pass_is_invalid_without_quantities(tmp_path) -> None:
    def tamper(seed):
        if seed == 1:
            path = tmp_path / "main_sealed" / S3.individual_name(2)
            path.write_bytes(S3.record_bytes({"seed": 2}, {"seed": 2, "fake": True, "changed": True}))
    tools, calls = _tools_for(tmp_path, {}, on_arith=tamper)
    res = _analysis_worker(tmp_path, tools)
    assert res["status"] == "invalid" and "records" in res["failed_checks"]
    assert not any(e.startswith("individual") for e in _events(calls))


def test_the_analysis_runs_quantities_only_after_both_passes(tmp_path) -> None:
    tools, calls = _tools_for(tmp_path, {})
    res = _analysis_worker(tmp_path, tools)
    assert res["status"] == "valid" and res["stage"] == "done" and len(res["result_sha256"]) == 64
    assert _events(calls) == [f"{k} {s}" for k in ("check", "arithmetic", "individual") for s in (1, 2, 3)]


def test_the_real_technical_checks_stop_hand_made_records_before_the_arithmetic(tmp_path) -> None:
    """実物の check_individual（宣言・設計図から作った基準）を、手で作った記録に当てる。技術の確認で止まり、算術と量に進まない。"""
    called = []

    def trap(*a, **k):
        called.append(1)
        return []
    tools = SimpleNamespace(measure=SimpleNamespace(plan_from=lambda d, f: PLAN),
                            checks=SimpleNamespace(make_expected=C.make_expected, check_individual=C.check_individual,
                                                   arithmetic_problems=trap),
                            analysis=SimpleNamespace(individual=trap, load_prereg=dict, aggregate=trap))
    res = _analysis_worker(tmp_path, tools, seeds=(1, 2), records={1: _blank_run(), 2: _blank_run()})
    assert res["status"] == "invalid" and res["stage"] == "technical" and called == []


def test_a_capacity_step_that_fails_its_checks_publishes_only_the_status(repo) -> None:
    _commit_approval(repo, "capacity", _approval(repo, "capacity"))
    outcome = _run(repo, "capacity", tools=fake_tools({"OP5": {5}}))
    assert outcome.status == "invalid" and outcome.public == {"prereg_sha256": S3.PREREG_SHA256, "step": "capacity",
                                                              "status": "invalid"}


REFUSALS = ["no_approval", "prereg", "go_generic", "contract_missing", "suite_claim_missing", "suite_failed_test",
            "suite_acceptance_url", "seed_claim_missing", "seed_result_commit", "seed_go_unbound", "seed_kind_swapped",
            "seed_tree_extra", "seed_claim_blob_changed", "seed_names_short", "gate_reuse", "gate_run_commit",
            "gate_pass", "monitor", "seeds", "tool_changed_after_approval", "seed_scan_unknown", "out_not_empty"]


@pytest.mark.parametrize("problem", REFUSALS)
def test_capacity_is_refused_before_any_claim_when_records_do_not_match(repo, problem) -> None:
    work = repo["work"]
    data = _approval(repo, "capacity")
    ctx_kw = {}
    ct = data["contract_tests"]
    if problem == "prereg":
        data["prereg_sha256"] = "0" * 64
    elif problem == "go_generic":
        data["go"] = "https://github.com/ushinonaruki/anima-ll/pull/999"
    elif problem == "contract_missing":
        del data["contract_tests"]
    elif problem == "suite_claim_missing":
        ct["suite"]["claim_digest"] = "0" * 64
    elif problem == "suite_failed_test":                     # 名前ごとの結末に passed でないものがある
        ct["suite"] = _contract_claim(repo, "suite", RUN_GO, names=SUITE_NAMES, outcome="failed")
    elif problem == "suite_acceptance_url":
        ct["suite"]["acceptance"] = "https://github.com/x"
    elif problem == "seed_kind_swapped":                     # 組②の欄に組①の札を置く
        ct["study3_seeds"] = dict(repo["contract"]["suite"])
    elif problem == "seed_tree_extra":                       # 結果の木に余分なファイル
        ct["study3_seeds"] = _contract_claim(repo, "study3_seeds", RUN_GO, extra_file=True)
    elif problem == "seed_claim_blob_changed":               # 結果の commit で札の中身が変わった
        ct["study3_seeds"] = _contract_claim(repo, "study3_seeds", RUN_GO, claim_change={"claimed_at": "u"})
    elif problem == "seed_names_short":                      # 既定の 53 件より少ない名前の全件 passed
        ct["study3_seeds"] = _contract_claim(repo, "study3_seeds", RUN_GO, names=sorted(RC.EXPECTED_NAMES)[:-1])
    elif problem == "seed_claim_missing":
        ct["study3_seeds"]["claim_digest"] = "0" * 64
    elif problem == "seed_result_commit":
        ct["study3_seeds"]["result_commit"] = repo["measurement"]
    elif problem == "seed_go_unbound":
        ct["study3_seeds"]["go"] = GO
    elif problem == "gate_reuse":
        ct["gate_seeds"]["count"] = 53
    elif problem == "gate_run_commit":
        ct["gate_seeds"]["run_commit"] = "0" * 40
    elif problem == "gate_pass":
        ctx_kw["gate_pass"] = lambda git, prereg: ["関門の記録が main にそろっていない"]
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
    assert not any(r.startswith(f"{S3.CLAIM_REF_PREFIX}/capacity/")
                   for r in G.Git(work).remote_refs(S3.CLAIM_REF_PREFIX))


def test_the_approval_needs_the_prior_acceptance_of_the_external_record(repo) -> None:
    _through(repo, "capacity2")
    for broken in ({}, {"capacity2": {"review": ACCEPT, "external_sha256": "0" * 64}},
                   {"capacity2": {"review": "https://github.com/x", "external_sha256": repo["accepted"]["capacity2"]}},
                   {"capacity": {"review": ACCEPT, "external_sha256": repo["accepted"]["capacity"]}}):
        _commit_approval(repo, "smoke", _approval(repo, "smoke", prior_acceptance=broken))
        with pytest.raises(S3.AttemptRefused):
            _run(repo, "smoke")
    _commit_approval(repo, "smoke", _approval(repo, "smoke"))
    assert _run(repo, "smoke").status == "completed"


def test_a_prior_step_without_its_external_acceptance_on_main_blocks_the_next_step(repo) -> None:
    _commit_approval(repo, "capacity2", _approval(repo, "capacity2"))
    assert _run(repo, "capacity2").status == "completed"
    _accept(repo, "capacity2", commit=False)
    _commit_approval(repo, "smoke", _approval(repo, "smoke"))
    with pytest.raises(S3.AttemptRefused):
        _run(repo, "smoke")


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


def test_the_analysis_through_the_supervisor_computes_no_quantity_when_any_check_fails(repo) -> None:
    _through(repo, "main")
    _commit_approval(repo, "analysis", _approval(repo, "analysis"))
    calls = repo["tmp"] / "calls.txt"
    outcome = _run(repo, "analysis", tools=fake_tools({"OP13": {2}}, calls=calls),
                   analysis_input=repo["tmp"] / "main" / "sealed")
    assert outcome.status == "invalid" and "result_sha256" not in outcome.public
    assert outcome.public["checks"]["OP13"] == "fail"
    assert _events(calls) == ["check 1", "check 2"]               # 算術にも量にも進まない（fork した子の記録）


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
    acc, files = _accept(repo, "capacity", commit=False)
    d = S3.PREREG_SHA256
    assert acc["outcome_class"] == "failed" and acc["failure_category"] == "exception"
    assert files[S3.attempt_name("capacity", d, "failed")] == \
        (repo["local"] / S3.attempt_name("capacity", d, "failed")).read_bytes()          # 失敗の記録は書いたまま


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


@pytest.mark.parametrize("suffix", [".completed.json", "public_report.json"])
def test_a_local_write_failure_after_the_canonical_result_is_unconfirmed(repo, monkeypatch, suffix) -> None:
    _commit_approval(repo, "capacity", _approval(repo, "capacity"))
    real = G.write_exclusive

    def failing(path, data, **kw):
        if str(path).endswith(suffix):
            raise OSError("disk")
        return real(path, data, **kw)
    monkeypatch.setattr(G, "write_exclusive", failing)
    outcome = _run(repo, "capacity")
    assert outcome.status == "unconfirmed" and outcome.exit_code == S3.EXIT_UNCONFIRMED and outcome.public is None


def test_main_prints_only_the_public_report_and_refuses_without_input_for_analysis(repo, capsys) -> None:
    _commit_approval(repo, "capacity2", _approval(repo, "capacity2"))
    ctx = _ctx(repo["work"], local=repo["local"])
    original = S3.run_step

    def run_step(step, decl, fixed, digest, out, ctx_):
        return original(step, decl, make_test_fixed(), digest, out, ctx_)
    S3.run_step = run_step
    try:
        code = S3.main(["--step", "capacity2", "--execute", "--out", str(repo["tmp"] / "m")], ctx=ctx)
    finally:
        S3.run_step = original
    printed = capsys.readouterr().out.strip().splitlines()
    assert code == S3.EXIT_DONE and len(printed) == 1 and json.loads(printed[0])["status"] == "completed"
    assert S3.main(["--step", "analysis", "--out", str(repo["tmp"] / "a")], ctx=ctx) == S3.EXIT_REFUSED
    assert S3.main(["--step", "main", "--out", str(repo["tmp"] / "b")], ctx=ctx) == S3.EXIT_DONE   # --execute なし
    assert S3.main(["--out", str(repo["tmp"] / "c")], ctx=ctx) == S3.EXIT_REFUSED              # 段も公開もない


# ---- 関門の valid_pass の同一性（#226。手で置いた git の口。main の実物の記録を読む） ------------------------------------

class _StubGit:
    def __init__(self, files: dict[str, bytes], refs: dict[str, str], blobs: dict[str, bytes]):
        self.files, self.refs, self.blobs = files, refs, blobs

    def show(self, rev, rel):
        return self.files.get(rel)

    def remote_refs(self, prefix):
        return dict(self.refs)

    def run(self, *args, **kw):
        data = self.blobs.get(args[-1])
        return SimpleNamespace(returncode=0 if data is not None else 1, stdout=data or b"")


def _gate_stub() -> tuple[dict, dict, dict]:
    decl = G.CHECKED_FILES["declaration"][1]
    names = [G.claim_name("gate", decl), G.attempt_name("gate", decl, "completed"), f"gate-external-{decl}.json"]
    files = {f"{S3.ATTEMPTS_REL}/{n}": (EXP / "attempts" / n).read_bytes() for n in names}
    rec = json.loads(files[f"{S3.ATTEMPTS_REL}/{names[1]}"])
    tip = rec["shared_attempt_commit"]
    blob = json.dumps({k: v for k, v in rec.items() if k != "shared_attempt_commit"}).encode()
    return files, {G.claim_ref("gate", decl): tip}, {f"{tip}:attempt.completed.json": blob}


def test_the_gate_valid_pass_is_verified_from_the_records_on_main_and_the_canonical_tip() -> None:
    files, refs, blobs = _gate_stub()
    assert S3.verify_gate_pass(_StubGit(files, refs, blobs), PREREG) == []
    tampered = dict(files)
    key = next(k for k in files if "attempt-" in k)
    tampered[key] = files[key] + b" "
    assert S3.verify_gate_pass(_StubGit(tampered, refs, blobs), PREREG)
    assert S3.verify_gate_pass(_StubGit(files, {k: "0" * 40 for k in refs}, blobs), PREREG)
    assert S3.verify_gate_pass(_StubGit({k: v for k, v in files.items() if "external" not in k}, refs, blobs), PREREG)
    assert S3.verify_gate_pass(_StubGit(files, refs, {}), PREREG)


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
    (mem / "a" / "memory.limit_in_bytes").unlink()                  # 途中の階のファイルがない：分からない
    info = MON.effective_cgroup(proc)
    assert not info["readable"] and info["reason"] == "level_unreadable"


def test_the_monitor_refuses_hidden_ancestors(tmp_path) -> None:
    mem = tmp_path / "sys" / "memory"
    _level(mem / "b", {"memory.limit_in_bytes": "6000000000", "memory.usage_in_bytes": "10"})
    _level(mem, {"memory.limit_in_bytes": "9223372036854771712", "memory.usage_in_bytes": "10"})
    proc = _fake_proc(tmp_path, f"40 38 0:33 /a {mem} rw - cgroup cgroup rw,memory\n", "4:memory:/a/b\n")
    info = MON.effective_cgroup(proc)
    assert not info["readable"] and "hidden_ancestors" in info["reasons"]
    assert info["hierarchies"][0]["hidden_ancestors"] is True


def test_the_monitor_reads_v2_and_refuses_when_its_own_level_is_unreadable(tmp_path) -> None:
    root = tmp_path / "sys" / "unified"
    _level(root, {"cgroup.controllers": "cpu memory pids"})
    _level(root / "x" / "y", {"memory.max": "max", "memory.current": "10"})
    _level(root / "x", {"memory.max": "7000000000", "memory.current": "20"})
    proc = _fake_proc(tmp_path, f"41 38 0:34 / {root} rw - cgroup2 cgroup2 rw\n", "0::/x/y\n")
    info = MON.effective_cgroup(proc)
    assert info["readable"] and info["effective_limit"] == 7000000000 and info["min_headroom"] == 6999999980
    (root / "x" / "memory.max").unlink()                            # 本当の根でない途中の階：分からない
    assert MON.effective_cgroup(proc)["reason"] == "level_unreadable"
    (root / "x" / "memory.max").write_text("7000000000")
    (root / "x" / "y" / "memory.max").unlink()
    info = MON.effective_cgroup(proc)
    assert not info["readable"] and info["reason"] == "own_level_unreadable"
    assert MON.preflight({"total_bytes": 1, "disk_bytes": 1}, tmp_path / "o", tmp_path, info) == \
        "cgroup_own_level_unreadable"
    (root / "cgroup.controllers").write_text("cpu pids")            # memory を制御しない v2 は数えない
    assert MON.effective_cgroup(proc)["reason"] == "no_memory_controller_visible"
    empty = tmp_path / "p2"
    empty.mkdir()
    (empty / "mountinfo").write_text("")
    (empty / "cgroup").write_text("0::/\n")
    assert MON.effective_cgroup(empty)["reason"] == "no_memory_controller_visible"


def test_this_container_has_a_readable_effective_cgroup() -> None:
    info = MON.effective_cgroup()
    assert info["readable"] and any(lv["own"] for lv in info["levels"])
    assert isinstance(MON.oom_kills(info), int)


def test_unreadable_sizes_are_not_zero(tmp_path, monkeypatch) -> None:
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "f").write_bytes(b"12345")
    (tmp_path / "r").mkdir()
    (tmp_path / "r" / "g").write_bytes(b"12")
    assert MON.tree_bytes(tmp_path / "d") == 5
    assert MON.tree_bytes(tmp_path / "missing") is None
    assert MON.scope_bytes(tmp_path / "missing") == 0                  # まだない --out は 0
    assert MON.disk_total([tmp_path / "d", tmp_path / "r", tmp_path / "missing"]) == 7
    assert MON.scope_bytes(tmp_path / "missing", True) is None         # あるはずの場所が消えた：0 にしない
    assert MON.disk_total([tmp_path / "d", tmp_path / "missing"], {tmp_path / "missing"}) is None
    (tmp_path / "link").symlink_to(tmp_path / "d")
    assert MON.disk_total([tmp_path / "link"]) is None
    real = os.lstat

    def broken(path, *a, **k):
        if str(path).endswith("/f"):
            raise PermissionError("no")
        return real(path, *a, **k)
    monkeypatch.setattr(MON.os, "lstat", broken)
    assert MON.tree_bytes(tmp_path / "d") is None
    assert MON.disk_total([tmp_path / "r", tmp_path / "d"]) is None


def test_missing_memory_fields_of_a_live_process_are_unreadable(monkeypatch) -> None:
    leader = subprocess.Popen(["sleep", "30"], start_new_session=True)
    try:
        time.sleep(0.2)
        born = MON.start_time(leader.pid)
        monkeypatch.setattr(MON, "_read_status", lambda pid: (None, 100, "sleep"))
        procs, unreadable = MON.session_processes(leader.pid, born)
        assert procs == [] and unreadable == 1                        # 生きているのに VmRSS がない：0 と扱わない
        real_stat = MON._stat_fields
        monkeypatch.setattr(MON, "_stat_fields", lambda pid: ["Z"] + real_stat(pid)[1:] if int(pid) == leader.pid
                            else real_stat(pid))
        assert MON.session_processes(leader.pid, born) == ([], 0)     # ゾンビ・終わりかけは数えない
    finally:
        os.killpg(leader.pid, signal.SIGKILL)
        leader.wait()


class _Clock:
    """模擬の時計（monotonic と sleep だけ）。sleep は時計を進め、その長さを覚える。"""

    def __init__(self) -> None:
        self.t, self.slept = 1000.0, []

    def monotonic(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.t += seconds


def _leader(command=("sleep", "30")):
    leader = subprocess.Popen(list(command), start_new_session=True)
    time.sleep(0.2)
    return leader, MON.start_time(leader.pid)


def _stop(leader) -> None:
    """自分の子のセッションを止めて回収する。回収が済んだ子には killpg を送らない（番号の再使用を避ける）。"""
    if leader.returncode is not None:
        return
    try:
        os.killpg(leader.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    leader.wait()


def _patch_proc(monkeypatch, mon, pids, *, stat=None, status=None):
    """pids の _stat_fields・_read_status だけを、呼ばれた回（1 から）と本物の関数を受け取る関数に替える。ほかは本物。"""
    real_stat, real_status = mon._stat_fields, mon._read_status
    n = {"stat": {}, "status": {}}

    def fake_stat(entry):
        if stat is None or int(entry) not in pids:
            return real_stat(entry)
        k = n["stat"][int(entry)] = n["stat"].get(int(entry), 0) + 1
        return stat(int(entry), k, real_stat)

    def fake_status(entry):
        if status is None or int(entry) not in pids:
            return real_status(entry)
        k = n["status"][int(entry)] = n["status"].get(int(entry), 0) + 1
        return status(int(entry), k, real_status)
    monkeypatch.setattr(mon, "_stat_fields", fake_stat)
    monkeypatch.setattr(mon, "_read_status", fake_status)
    return n


def _missing_first(pid, k, real):
    return (None, None, "sleep") if k == 1 else real(str(pid))


def session_with_read_error(monkeypatch, mon, where: str):
    """手で作ったセッション（sleep を一つ）の残りの確かめ。where：
    "first"＝最初の stat が権限の誤り、"recheck"＝両方欠けた後の読み直しの stat が権限の誤り（その時に消える）、
    "none"＝誤りなく、読み直しの時に消える。戻り：(leader, remnants の呼び出し)。③ と独立の検算の受理の回帰に使う。"""
    leader, born = _leader()

    def stat(pid, k, real):
        if where == "first" and k == 1:
            raise PermissionError(errno.EACCES, "denied")
        if where in ("recheck", "none") and k == 2:
            _stop(leader)                                            # 読み直しの時に、終わって消える
            if where == "recheck":
                raise PermissionError(errno.EACCES, "denied")
        return real(str(pid))
    _patch_proc(monkeypatch, mon, {leader.pid}, stat=stat, status=_missing_first)

    def remnants(sid, b):                                            # 受理の既定の残りの確かめと同じ形（数・読めない数）
        procs, unreadable = mon.session_processes(leader.pid, born)
        return len(procs), unreadable
    return leader, remnants


def test_a_process_that_exits_after_losing_its_memory_fields_is_gone_not_unreadable(monkeypatch) -> None:
    """故障の再現：VmRSS・VmHWM の両方が消え、読み直しの時に終わって消えるプロセス（mm を放した後、ゾンビになる前）。
    旧い monitor は読めないと数えて止めた（tests/integration/probe_monitor_exit_0045.py）。今は消えたと確かめて数えない。"""
    leader, born = _leader()
    try:
        def stat(pid, k, real):
            if k == 2:
                _stop(leader)
            return real(str(pid))
        _patch_proc(monkeypatch, MON, {leader.pid}, stat=stat, status=_missing_first)
        settled = {}
        assert MON.session_processes(leader.pid, born, settled) == ([], 0) and settled == {"gone": 1}
    finally:
        _stop(leader)


def test_missing_memory_fields_that_come_back_are_read_again(monkeypatch) -> None:
    leader, born = _leader()
    try:
        n = _patch_proc(monkeypatch, MON, {leader.pid}, status=_missing_first)
        settled = {}
        procs, unreadable = MON.session_processes(leader.pid, born, settled)
        assert unreadable == 0 and [p["pid"] for p in procs] == [leader.pid] and procs[0]["rss"] > 0
        assert settled == {"values": 1} and n["status"][leader.pid] == 2       # 両方の値が戻った：その値を使う
    finally:
        _stop(leader)


def test_memory_fields_missing_for_good_stop_within_a_bounded_time(monkeypatch) -> None:
    leader, born = _leader()
    try:
        n = _patch_proc(monkeypatch, MON, {leader.pid}, status=lambda pid, k, real: (None, None, "sleep"))
        t0 = time.monotonic()
        settled = {}
        assert MON.session_processes(leader.pid, born, settled) == ([], 1)   # 状態や名前では無視しない
        assert time.monotonic() - t0 < 5 and settled == {}
        assert 2 <= n["status"][leader.pid] <= MON.EXIT_RECHECK_TRIES + 1
    finally:
        _stop(leader)


@pytest.mark.parametrize("problem", ["denied_then_values", "denied_then_gone", "zombie_of_another_birth",
                                     "short_stat", "bad_status", "status_denied"])
def test_read_problems_while_reading_again_are_unreadable_at_once(monkeypatch, problem) -> None:
    """権限・読み取り・形・同一性の誤りは、読み直しの後の成功や消滅で消さず、その時点で読めないとする（審査 A）。"""
    leader, born = _leader()
    try:
        def stat(pid, k, real):
            fields = real(str(pid))
            if k == 2 and problem == "denied_then_gone":
                _stop(leader)
                raise PermissionError(errno.EACCES, "denied")
            if k == 2 and problem == "denied_then_values":
                raise PermissionError(errno.EACCES, "denied")
            if k == 2 and problem == "zombie_of_another_birth":
                return ["Z"] + fields[1:19] + [str(int(fields[19]) + 1)] + fields[20:]
            if k == 2 and problem == "short_stat":
                return fields[:5]
            return fields

        def status(pid, k, real):
            if k == 1:
                return None, None, "sleep"
            if problem == "bad_status":
                raise ValueError("VmRSS の形が違う")
            if problem == "status_denied":
                raise PermissionError(errno.EACCES, "denied")
            return real(str(pid))
        n = _patch_proc(monkeypatch, MON, {leader.pid}, stat=stat, status=status)
        settled = {}
        assert MON.session_processes(leader.pid, born, settled) == ([], 1) and settled == {}
        assert n["stat"][leader.pid] == 2                                     # 誤りの後に読み直さない
    finally:
        _stop(leader)


@pytest.mark.parametrize("first,again", [((None, 2 * 1024 ** 3 + 1024), None), ((2 * 1024 ** 3 + 1024, None), None),
                                         ((None, None), (None, 2 * 1024 ** 3 + 1024)),
                                         ((None, None), (2 * 1024 ** 3 + 1024, None))])
def test_one_sided_missing_fields_are_unreadable_and_keep_the_known_excess(monkeypatch, first, again) -> None:
    """片方だけ読めた値（上限の超過を含む）を、消滅や小さい値への復帰で捨てない（審査 C）。初回・読み直しとも止める。"""
    leader, born = _leader()
    try:
        def status(pid, k, real):
            if k == 1:
                return (*first, "sleep")
            return (*again, "sleep") if again is not None else (100, 200, "sleep")
        n = _patch_proc(monkeypatch, MON, {leader.pid}, status=status)
        assert MON.session_processes(leader.pid, born) == ([], 1)
        assert n["status"][leader.pid] == (1 if again is None else 2)          # 初回の片側の欠測は読み直さない
    finally:
        _stop(leader)


def test_values_back_after_both_were_missing_are_used_as_read(monkeypatch) -> None:
    leader, born = _leader()
    try:
        _patch_proc(monkeypatch, MON, {leader.pid},
                    status=lambda pid, k, real: (None, None, "sleep") if k == 1 else (100, 200, "sleep"))
        assert MON.session_processes(leader.pid, born) == ([{"pid": leader.pid, "comm": "sleep", "rss": 100, "hwm": 200,
                                                             "born": born}], 0)
    finally:
        _stop(leader)


@pytest.mark.parametrize("outcome", ["values", "gone"])
@pytest.mark.parametrize("late_at", ["first_read", "recheck"])
def test_the_shared_deadline_is_checked_before_reading_again_and_before_taking_a_success(monkeypatch, outcome,
                                                                                         late_at) -> None:
    """一覧に共通の期限（審査 B）：読み直しを始める前に過ぎていれば、値の復帰や消滅を採らない。読み直しの途中で過ぎた
    成功も採らない。"""
    leader, born = _leader()
    clock = _Clock()
    monkeypatch.setattr(MON, "time", clock)
    try:
        def stat(pid, k, real):
            if k == 2 and late_at == "recheck":
                clock.t += MON.EXIT_RECHECK_BUDGET_SECONDS + 0.001               # 読み直しの途中で期限を過ぎる
                if outcome == "gone":
                    _stop(leader)
            return real(str(pid))

        def status(pid, k, real):
            if k == 1:
                if late_at == "first_read":
                    clock.t += MON.EXIT_RECHECK_BUDGET_SECONDS + 0.001           # 読み直しを始める前に期限を過ぎる
                return None, None, "sleep"
            return real(str(pid))
        _patch_proc(monkeypatch, MON, {leader.pid}, stat=stat, status=status)
        settled = {}
        assert MON.session_processes(leader.pid, born, settled) == ([], 1) and settled == {}
    finally:
        _stop(leader)


def test_several_processes_share_one_deadline_and_never_sleep_past_it(monkeypatch) -> None:
    leader, born = _leader(("bash", "-c", "sleep 30 & sleep 30 & wait"))
    try:
        pids = {p["pid"] for p in MON.session_processes(leader.pid, born)[0]} - {leader.pid}
        assert len(pids) == 2
        clock = _Clock()
        monkeypatch.setattr(MON, "time", clock)

        def status(pid, k, real):
            if k == 1:
                return None, None, "sleep"
            clock.t += 0.45                                                   # 一つ目の読み直しで予算の大半を使う
            return 100, 200, "sleep"
        _patch_proc(monkeypatch, MON, pids, status=status)
        settled = {}
        procs, unreadable = MON.session_processes(leader.pid, born, settled)
        assert {p["pid"] for p in procs} & pids != set() and len({p["pid"] for p in procs} & pids) == 1
        assert unreadable == 1 and settled == {"values": 1}                    # 二つ目は共通の期限の外：読めない
        monkeypatch.setattr(MON, "EXIT_RECHECK_BUDGET_SECONDS", 0.0105)
        _patch_proc(monkeypatch, MON, pids, status=lambda pid, k, real: (None, None, "sleep"))
        clock.slept.clear()
        start = clock.t
        assert MON.session_processes(leader.pid, born)[1] == 2
        assert sum(clock.slept) <= 0.0105 + 1e-9 and all(s >= 0 for s in clock.slept)   # 残りの時間を越えて待たない
        assert clock.t - start <= 0.0105 + 1e-9
    finally:
        _stop(leader)


OVER_KB = 2 * 1024 * 1024 + 1                                          # 2 GiB ＋ 1 KiB（上限 2 GiB を超える）


class _ProcFiles:
    """/proc のファイルの読みの境界（mon.Path）で、選んだ pid の stat・status・comm の読みを差し替える。ほかは本物。
    handler(k, real_read) は、その種類の k 回目（1 から）の読みの中身を返すか、例外を投げる。"""

    def __init__(self, mon, pid: int, **handlers) -> None:
        self.mon, self.pid, self.real, self.handlers = mon, pid, mon.Path, handlers
        self.calls = dict.fromkeys(handlers, 0)

    def __call__(self, *args):
        path = self.real(*args)
        parts = str(path).split("/")
        if len(parts) == 4 and parts[1] == "proc" and parts[2] == str(self.pid) and parts[3] in self.handlers:
            return _ProcFile(self, parts[3], path)
        return path


class _ProcFile:
    def __init__(self, owner: _ProcFiles, kind: str, path) -> None:
        self.owner, self.kind, self.path = owner, kind, path

    def read_text(self) -> str:
        self.owner.calls[self.kind] += 1
        return self.owner.handlers[self.kind](self.owner.calls[self.kind], self.path.read_text)


def _status_with(text: str, rss_kb, hwm_kb) -> str:
    """本物の status の中身の VmRSS・VmHWM を、与えた値に替える（None はその欄を除く）。"""
    lines = [line for line in text.splitlines() if not line.startswith(("VmRSS:", "VmHWM:"))]
    lines += [f"VmRSS:\t{rss_kb} kB"] if rss_kb is not None else []
    lines += [f"VmHWM:\t{hwm_kb} kB"] if hwm_kb is not None else []
    return "\n".join(lines) + "\n"


def _vanishing_comm(leader):
    """comm を開く時には、もう終わって回収されている（status を読んだ直後に終わったプロセス）。"""
    def comm(k, real):
        _stop(leader)
        raise FileNotFoundError(errno.ENOENT, "comm がない")
    return comm


def proc_file_scenario(mon, leader, scenario: str) -> _ProcFiles:
    """ファイルの読みの境界で作る場面（③ と独立の検算の回帰に使う）。
    initial_one_sided：初回の status で VmRSS 欠測・VmHWM＝2 GiB＋1 KiB、その直後に終わって comm がない。
    initial_both_over：初回の status で両欄とも 2 GiB＋1 KiB、その直後に終わって comm がない。
    recheck_values_then_exit：初回は両欄欠測、読み直しの status で両欄 2 GiB＋1 KiB を読んだ直後に終わる。
    recheck_one_sided_then_exit：初回は両欄欠測、読み直しの status で VmHWM だけ 2 GiB＋1 KiB を読んだ直後に終わる。
    both_missing_then_gone：初回は両欄欠測、読み直しの前に終わって消える（短命のプロセスの消滅の確認は保つ）。"""
    def status(k, real):
        text = real()
        if scenario == "initial_one_sided":
            return _status_with(text, None, OVER_KB)
        if scenario == "initial_both_over":
            return _status_with(text, OVER_KB, OVER_KB)
        if k == 1:
            if scenario == "both_missing_then_gone":
                _stop(leader)
            return _status_with(text, None, None)
        rss = OVER_KB if scenario == "recheck_values_then_exit" else None
        _stop(leader)                                                     # 値を読んだ直後に終わる
        return _status_with(text, rss, OVER_KB)
    return _ProcFiles(mon, leader.pid, status=status, comm=_vanishing_comm(leader))


@pytest.mark.parametrize("scenario,expected", [
    ("initial_one_sided", "unreadable"), ("initial_both_over", "kept"), ("recheck_values_then_exit", "unreadable"),
    ("recheck_one_sided_then_exit", "unreadable"), ("both_missing_then_gone", "gone")])
def test_values_read_from_status_are_not_lost_when_the_process_ends_right_after(monkeypatch, scenario,
                                                                                 expected) -> None:
    """審査（再審査 6406983700）の 1：status を読んだ後に名前の読み（comm）が消えても、得た値を失わない。名前は同じ status
    の Name 欄から取る。片側の欠測は必ず読めない。値を得た後に同一性を確かめられなければ読めない。"""
    leader, born = _leader()
    try:
        monkeypatch.setattr(MON, "Path", proc_file_scenario(MON, leader, scenario))
        procs, unreadable = MON.session_processes(leader.pid, born)
    finally:
        _stop(leader)
    if expected == "kept":
        assert unreadable == 0 and [(p["pid"], p["rss"], p["hwm"], p["comm"]) for p in procs] == [
            (leader.pid, OVER_KB * 1024, OVER_KB * 1024, "sleep")]          # 既知の超過が上限の判定に届く
    else:
        assert procs == [] and unreadable == (1 if expected == "unreadable" else 0)


def test_the_name_comes_from_the_same_status_read(monkeypatch) -> None:
    leader, born = _leader()
    try:
        files = _ProcFiles(MON, leader.pid, comm=lambda k, real: (_ for _ in ()).throw(AssertionError("comm を読んだ")))
        monkeypatch.setattr(MON, "Path", files)
        procs, unreadable = MON.session_processes(leader.pid, born)
        assert unreadable == 0 and [p["comm"] for p in procs] == ["sleep"] and files.calls["comm"] == 0
        files = _ProcFiles(MON, leader.pid, status=lambda k, real: "".join(
            line + "\n" for line in real().splitlines() if not line.startswith("Name:")))
        monkeypatch.setattr(MON, "Path", files)
        assert MON.session_processes(leader.pid, born) == ([], 1)         # Name 欄がない：形の誤り
    finally:
        _stop(leader)


@pytest.mark.parametrize("at", [1, 2])
def test_a_stat_without_its_closing_parenthesis_is_unreadable(monkeypatch, at) -> None:
    """審査の 2：stat の形の誤り（閉じ括弧がない）は、初回でも読み直しでも読めない。例外を外に出さない。"""
    leader, born = _leader()
    try:
        files = _ProcFiles(MON, leader.pid,
                           stat=lambda k, real: real().replace(")", "") if k == at else real(),
                           status=lambda k, real: _status_with(real(), None, None) if k == 1 else real())
        monkeypatch.setattr(MON, "Path", files)
        assert MON.session_processes(leader.pid, born) == ([], 1)
    finally:
        _stop(leader)


def _count_rechecks(monkeypatch, clock):
    """_recheck_once を呼んだ時の模擬の時計の時刻を覚える。"""
    times = []
    real = MON._recheck_once

    def counted(*args):
        times.append(clock.t)
        return real(*args)
    monkeypatch.setattr(MON, "_recheck_once", counted)
    return times


def test_no_rereading_starts_after_the_deadline_while_getting_the_pidfd(monkeypatch) -> None:
    leader, born = _leader()
    try:
        clock = _Clock()
        monkeypatch.setattr(MON, "time", clock)
        real_open = os.pidfd_open

        def slow_open(pid, *a):
            clock.t += MON.EXIT_RECHECK_BUDGET_SECONDS + 0.25                # pidfd を取る間に期限が来る
            return real_open(pid, *a)
        monkeypatch.setattr(os, "pidfd_open", slow_open)
        times = _count_rechecks(monkeypatch, clock)
        _patch_proc(monkeypatch, MON, {leader.pid}, status=_missing_first)
        assert MON.session_processes(leader.pid, born) == ([], 1) and times == []
    finally:
        _stop(leader)


def test_no_rereading_starts_after_the_deadline_while_waiting_and_no_wait_after_the_last_try(monkeypatch) -> None:
    leader, born = _leader()
    try:
        clock = _Clock()
        monkeypatch.setattr(MON, "time", clock)
        monkeypatch.setattr(MON, "EXIT_RECHECK_WAIT_SECONDS", 0.25)
        monkeypatch.setattr(MON, "EXIT_RECHECK_BUDGET_SECONDS", 0.625)      # 2 進で割り切れる値（時計の丸めを避ける）
        times = _count_rechecks(monkeypatch, clock)
        _patch_proc(monkeypatch, MON, {leader.pid}, status=lambda pid, k, real: (None, None, "sleep"))
        start = clock.t
        assert MON.session_processes(leader.pid, born) == ([], 1)
        assert times == [start, start + 0.25, start + 0.5]                   # 待つ間に期限が来たら、もう読み直さない
        assert clock.slept == [0.25, 0.25, 0.125] and clock.t == start + 0.625
        monkeypatch.setattr(MON, "EXIT_RECHECK_TRIES", 3)
        monkeypatch.setattr(MON, "EXIT_RECHECK_BUDGET_SECONDS", 100.0)
        times.clear()
        clock.slept.clear()
        assert MON.session_processes(leader.pid, born) == ([], 1)
        assert len(times) == 3 and clock.slept == [0.25, 0.25]               # 最後の回の後は待たない
    finally:
        _stop(leader)


@pytest.mark.parametrize("scenario,expected", [
    ("both_missing_then_gone", "refused_before_claim"), ("initial_one_sided", "unconfirmed"),
    ("initial_both_over", "unconfirmed"), ("recheck_values_then_exit", "unconfirmed")])
def test_the_acceptance_keeps_values_read_before_the_process_ended(repo, monkeypatch, scenario, expected) -> None:
    """③ の受理の回帰（再審査 6406983700 の 1）：札の前の拒否の記録で、status の値を読んだ直後にプロセスが終わって
    comm が消えても、札の前の拒否（残り 0）にしない。両欄が最初からなく消えたときだけ refused_before_claim。"""
    record = _refusal_record(repo)
    leader, remnants = session_with_proc_files(MON, scenario)
    try:
        acc, _files = MON.acceptance(repo=repo["work"], step="smoke", record=record, out=repo["tmp"] / "smoke",
                                     inp=None, monitor_exit=MON.EXIT_NOT_CLEAN, monitor_stdout=repo["tmp"] / "e",
                                     monitor_stderr=repo["tmp"] / "e", tool=S3, git=S3.Git(repo["work"]),
                                     remnants=remnants, attempts_dir=repo["local"])
    finally:
        _stop(leader)
    assert acc["outcome_class"] == expected and acc["canonical_state"] == "absent"


def session_with_proc_files(mon, scenario: str):
    """手で作ったセッション（sleep を一つ）と、ファイルの読みの境界で場面を作って残りを確かめる呼び出し。
    差し替えは、その呼び出しの間だけ（受理のほかの読みには触れない）。③ と独立の検算の受理の回帰に使う。"""
    leader, born = _leader()
    files = proc_file_scenario(mon, leader, scenario)

    def remnants(sid, b):
        real = mon.Path
        mon.Path = files
        try:
            procs, unreadable = mon.session_processes(leader.pid, born)
        finally:
            mon.Path = real
        return len(procs), unreadable
    return leader, remnants


def _refusal_record(repo):
    """札の前の拒否の記録（終了の値 2、札なし、ほかの条件は正常）を作る。"""
    repo["local"].mkdir(exist_ok=True)
    (repo["tmp"] / "smoke").mkdir(exist_ok=True)
    record = repo["tmp"] / "rec"
    record.mkdir()
    (record / "tool_stdout.txt").write_text("")
    (record / "tool_stderr.txt").write_text("走らせない：x\n")
    ext = {"started": True, "exit_code": 2, "stopped_by_monitor": None, "session": {"sid": 1, "born": 1},
           "child_stopped": True, "tool_stdout_category": "empty", "tool_stderr_category": "tool_refusal_line",
           "monitor_verdict": {}}
    (record / "external.json").write_text(json.dumps(ext))
    (repo["tmp"] / "e").write_text("")
    return record


@pytest.mark.parametrize("error", [OSError("VmRSS を読めない"), ValueError("形が違う"), IndexError("欄がない")])
def test_the_monitor_stops_when_its_own_rss_cannot_be_read(tmp_path, monkeypatch, error) -> None:
    limits = MON.limits_of(FIXED, "analysis") | {"deadline_seconds": 30}
    record = tmp_path / "rec"
    record.mkdir()

    def broken():
        raise error
    monkeypatch.setattr(MON, "self_rss", broken)
    result = {"oom_kills_before": MON.oom_kills(MON.effective_cgroup())}
    rc = MON._supervise(result, [sys.executable, "-c", "import time; time.sleep(30)"], tmp_path, tmp_path / "out",
                        record, [tmp_path / "out", record], limits, "analysis")
    ext = json.loads((record / "external.json").read_text())
    assert rc == MON.EXIT_NOT_CLEAN and ext["stopped_by_monitor"] == "monitor_self_unreadable"
    assert ext["child_stopped"] is True and ext["proc_missing_settled"] == {"gone": 0, "values": 0}


@pytest.mark.parametrize("where,expected", [("none", "refused_before_claim"), ("first", "unconfirmed"),
                                            ("recheck", "unconfirmed")])
def test_the_acceptance_does_not_depend_on_where_a_read_error_happens(repo, monkeypatch, where, expected) -> None:
    """③ の受理の回帰（審査 A）：札の前の拒否の記録で、残りの確かめの読みの誤りが最初の stat でも読み直しの stat でも、
    分類は同じ（読めない → 札の前の拒否にしない）。誤りがなく消えたときだけ refused_before_claim。"""
    repo["local"].mkdir()
    (repo["tmp"] / "smoke").mkdir()
    record = repo["tmp"] / "rec"
    record.mkdir()
    (record / "tool_stdout.txt").write_text("")
    (record / "tool_stderr.txt").write_text("走らせない：x\n")
    ext = {"started": True, "exit_code": 2, "stopped_by_monitor": None, "session": {"sid": 1, "born": 1},
           "child_stopped": True, "tool_stdout_category": "empty", "tool_stderr_category": "tool_refusal_line",
           "monitor_verdict": {}}
    (record / "external.json").write_text(json.dumps(ext))
    (repo["tmp"] / "e").write_text("")
    leader, remnants = session_with_read_error(monkeypatch, MON, where)
    try:
        acc, _files = MON.acceptance(repo=repo["work"], step="smoke", record=record, out=repo["tmp"] / "smoke", inp=None,
                                    monitor_exit=MON.EXIT_NOT_CLEAN, monitor_stdout=repo["tmp"] / "e",
                                    monitor_stderr=repo["tmp"] / "e", tool=S3, git=S3.Git(repo["work"]),
                                    remnants=remnants, attempts_dir=repo["local"])
    finally:
        _stop(leader)
    assert acc["outcome_class"] == expected and acc["canonical_state"] == "absent"
    assert acc["supervision"]["remnants_external_readable"] is (where == "none")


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
        assert MON.kill_verified(leader.pid, leader.pid, born + 10 ** 9) is False     # 生まれた時刻が合わない：送らない
        unknown = MON.stop_session(leader.pid, None)                  # 子の生まれた時刻が分からない：止めない
        assert unknown["identity_unknown"] and unknown["found_or_stopped"] == 0 and unknown["remaining"] == 3
        assert leader.poll() is None
        stop = MON.stop_session(leader.pid, born)
        assert stop["found_or_stopped"] == 3 and stop["remaining"] == 0 and not stop["identity_unknown"]
        leader.wait(timeout=5)
        assert other.poll() is None                            # ほかのセッションは止めない
    finally:
        for p in (other, leader):
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()


def _clean_external() -> tuple[dict, dict]:
    limits = MON.limits_of(FIXED, "main")
    r = {"started": True, "exit_code": 0, "wall_seconds_to_exit": 10.0, "ru_maxrss_bytes_tree": 10 ** 8,
         "max_process_hwm_bytes": 10 ** 8, "max_session_rss_sum_bytes": 2 * 10 ** 8, "monitor_self_maxrss_bytes": 10 ** 7,
         "out_dir_bytes": 10, "sealed_dir_bytes": 5, "record_dir_bytes": 5, "disk_total_bytes": 15,
         "oom_kills_before": 0, "oom_kills_after": 0, "child_cgroup_same_as_monitor": True,
         "cgroup_after_readable": True, "stopped_by_monitor": None, "remaining_after_stop": 0,
         "remaining_after_leftover_stop": 0, "unreadable_at_stop": 0, "leftover_after_exit": 0,
         "identity_unknown": False, "child_stopped": True}
    return r, limits


@pytest.mark.parametrize("change, problem", [
    ({"oom_kills_after": 1}, "oom_kills_increased"), ({"oom_kills_after": None}, "final_null_oom_kills_after"),
    ({"child_cgroup_same_as_monitor": None}, "child_cgroup_not_same_or_unknown"),
    ({"remaining_after_leftover_stop": 1}, "processes_remaining_after_leftover_stop"),
    ({"leftover_after_exit": 2}, "processes_leftover_after_exit"),
    ({"disk_total_bytes": None}, "final_null_disk_total_bytes"),
    ({"max_process_hwm_bytes": 3 * 1024 ** 3}, "limit_per_process"),
    ({"max_session_rss_sum_bytes": 5 * 1024 ** 3}, "limit_total"),
    ({"disk_total_bytes": 2 * 10 ** 9}, "limit_disk"), ({"wall_seconds_to_exit": 10 ** 6}, "limit_wall"),
    ({"stopped_by_monitor": "deadline"}, "stopped_by_monitor"), ({"identity_unknown": True}, "identity_unknown"),
    ({"cgroup_after_readable": False}, "cgroup_after_unreadable"), ({"child_stopped": False}, "child_not_stopped"),
    ({"exit_code": None}, "final_null_exit_code"), ({"disk_total_bytes": 10 ** 9 - 10}, "limit_disk")])
def test_the_monitor_verdict_is_not_clean_for_each_problem(change, problem) -> None:
    r, limits = _clean_external()
    assert MON.monitor_verdict(r, limits) == {"clean": True, "problems": []}
    v = MON.monitor_verdict(r | change, limits)
    assert not v["clean"] and problem in v["problems"]
    assert MON.monitor_verdict({"started": False}, limits)["clean"] is False


def test_the_monitor_exit_is_not_zero_when_processes_are_left(tmp_path) -> None:
    limits = MON.limits_of(FIXED, "analysis")

    def supervise(name: str, code: str) -> tuple[int, dict]:
        record = tmp_path / name
        record.mkdir()
        result = {"oom_kills_before": MON.oom_kills(MON.effective_cgroup())}
        command = [sys.executable, "-c", code]
        rc = MON._supervise(result, command, tmp_path, tmp_path / f"out-{name}", record, [tmp_path / f"out-{name}", record],
                            limits, "analysis")
        return rc, json.loads((record / "external.json").read_text())
    rc, ext = supervise("clean", "import json,time; time.sleep(0.3); print(json.dumps({'status': 'completed'}))")
    assert rc == MON.EXIT_CLEAN and ext["monitor_verdict"]["clean"], ext["monitor_verdict"]
    assert ext["tool_stdout_category"] == "json_status_completed" and ext["child_cgroup_same_as_monitor"] is True
    rc, ext = supervise("left", "import subprocess; subprocess.Popen(['sleep', '30']); print('{}')")
    assert rc == MON.EXIT_NOT_CLEAN and "processes_leftover_after_exit" in ext["monitor_verdict"]["problems"]
    assert ext["remaining_after_leftover_stop"] == 0


def test_a_child_that_cannot_be_stopped_is_recorded_without_waiting_forever(tmp_path, monkeypatch) -> None:
    limits = MON.limits_of(FIXED, "analysis") | {"deadline_seconds": 0.3}
    record = tmp_path / "rec"
    record.mkdir()
    monkeypatch.setattr(MON, "_kill_child", lambda fd: False)          # 止められない（同一性を確かめられない）とする
    monkeypatch.setattr(MON, "kill_verified", lambda pid, sid, born: False)
    monkeypatch.setattr(MON, "STOP_WAIT_SECONDS", 0.5)
    result = {"oom_kills_before": MON.oom_kills(MON.effective_cgroup())}
    t0 = time.monotonic()
    rc = MON._supervise(result, [sys.executable, "-c", "import time; time.sleep(30)"], tmp_path, tmp_path / "out",
                        record, [tmp_path / "out", record], limits, "analysis")
    elapsed = time.monotonic() - t0
    ext = json.loads((record / "external.json").read_text())
    sid = ext["session"]["sid"]
    try:
        assert rc == MON.EXIT_NOT_CLEAN and elapsed < 10                # 無期限に待たない
        assert ext["child_stopped"] is False and ext["exit_code"] is None and ext["stopped_by_monitor"] == "deadline"
        assert {"child_not_stopped", "final_null_exit_code"} <= set(ext["monitor_verdict"]["problems"])
    finally:
        os.killpg(sid, signal.SIGKILL)
        os.waitpid(sid, 0)


def test_a_stopped_child_is_reaped_and_still_not_clean(tmp_path) -> None:
    limits = MON.limits_of(FIXED, "analysis") | {"deadline_seconds": 0.3}
    record = tmp_path / "rec"
    record.mkdir()
    result = {"oom_kills_before": MON.oom_kills(MON.effective_cgroup())}
    rc = MON._supervise(result, [sys.executable, "-c", "import time; time.sleep(30)"], tmp_path, tmp_path / "out",
                        record, [tmp_path / "out", record], limits, "analysis")
    ext = json.loads((record / "external.json").read_text())
    assert rc == MON.EXIT_NOT_CLEAN and ext["child_stopped"] is True and ext["child_signalled"] is True
    assert ext["exit_code"] == -signal.SIGKILL and "stopped_by_monitor" in ext["monitor_verdict"]["problems"]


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


def test_the_monitor_and_the_tool_agree_on_the_limits_and_the_acceptance_rules() -> None:
    for step in S3.STEPS:
        lim, mon = S3.limits_for(step, FIXED), MON.limits_of(FIXED, step)
        assert (lim.rss_per_process, lim.rss_total, lim.disk_bytes, lim.wall_seconds) == \
            (mon["per_process_bytes"], mon["total_bytes"], mon["disk_bytes"], mon["deadline_seconds"])
    assert tuple(MON.ACCEPT_CHECKS) == S3.EXTERNAL_CHECKS and tuple(MON.LIMIT_RULES) == S3.EXTERNAL_LIMITS
    assert set(MON.RECORDS_FOR_MAIN) == set(MON.OUTCOME_CLASSES) and MON.MONITOR_REL == S3.MONITOR_REL
    assert set(MON.SUPERVISION_KEYS) == S3.EXTERNAL_SUPERVISION and MON.ATTEMPTS == S3.ATTEMPTS_REL


# ---- 外部の受理の分類（手で作った external.json。決めた規則だけ） --------------------------------------------------------

def test_the_external_acceptance_classifies_by_the_fixed_rules(repo) -> None:
    _commit_approval(repo, "capacity", _approval(repo, "capacity"))
    assert _run(repo, "capacity").status == "completed"
    d = S3.PREREG_SHA256
    acc, files = _accept(repo, "capacity", commit=False)
    assert acc["outcome_class"] == "accepted_completed" and acc["accepted"] is True
    assert set(acc) == S3.EXTERNAL_KEYS and acc["sealed_sha256_recomputed_matches"] is True
    assert sorted(files) == sorted([S3.claim_name("capacity", d), S3.attempt_name("capacity", d, "completed"),
                                    S3.external_name("capacity", d)])
    assert set(acc["external"]) == set(MON.REPORTABLE_EXTERNAL)
    acc, files = _accept(repo, "capacity", commit=False, monitor_stderr=b"x")          # monitor の stderr が空でない
    assert acc["outcome_class"] == "not_accepted" and acc["checks"]["C1"] is False and not acc["accepted"]
    assert sorted(files) == sorted([S3.claim_name("capacity", d), S3.external_name("capacity", d)])
    acc, _ = _accept(repo, "capacity", commit=False, max_session_rss_sum_bytes=5 * 1024 ** 3)
    assert acc["outcome_class"] == "not_accepted" and acc["limits_within"]["total"] is False
    acc, _ = _accept(repo, "capacity", commit=False, tool_stderr_category="other")
    assert acc["outcome_class"] == "not_accepted" and acc["checks"]["C2"] is False
    acc, _ = _accept(repo, "capacity", commit=False, repo_head="0" * 40)
    assert acc["checks"]["C3"] is False
    acc, files = _accept(repo, "capacity", commit=False, external={})                  # external.json がない
    assert acc["outcome_class"] == "monitor_abnormal" and sorted(files) == sorted(
        [S3.claim_name("capacity", d), S3.external_name("capacity", d)])
    acc, _ = _accept(repo, "capacity", commit=False, monitor_exit=MON.EXIT_MONITOR_ERROR)
    assert acc["outcome_class"] == "monitor_abnormal"
    acc, _ = _accept(repo, "capacity", commit=False, exit_code=-9, stopped_by_monitor="deadline")
    assert acc["outcome_class"] == "unconfirmed"
    acc, files = _accept(repo, "capacity", commit=False, started=False)
    assert acc["outcome_class"] == "not_started" and files == {}
    for left, readable, zero in (((0, 1), False, False), ((2, 0), True, False), (None, False, False)):
        acc, _ = _accept(repo, "capacity", commit=False, remnants=left)   # 確認不能・不成立は成功にしない
        assert acc["supervision"]["remnants_external_readable"] is readable
        assert acc["supervision"]["remnants_external_zero"] is zero and acc["outcome_class"] == "not_accepted"
    acc, _ = _accept(repo, "capacity", commit=False, child_stopped=False, exit_code=None)
    assert acc["outcome_class"] == "unconfirmed"

    class NoRemote(G.Git):
        def remote_refs(self, prefix):
            raise S3.AttemptRefused("network")
    acc, files = _accept(repo, "capacity", commit=False, git=NoRemote(repo["work"]))
    assert acc["outcome_class"] == "unconfirmed" and acc["canonical_state"] == "unknown"
    assert sorted(files) == sorted([S3.claim_name("capacity", d), S3.external_name("capacity", d)])


def test_the_acceptance_rechecks_the_disk_scope_and_its_own_output_reserve(repo, monkeypatch) -> None:
    _commit_approval(repo, "capacity", _approval(repo, "capacity"))
    assert _run(repo, "capacity").status == "completed"
    d = S3.PREREG_SHA256
    monkeypatch.setattr(MON, "ACCEPT_RESERVE_BYTES", 10 ** 9)        # 計り直した範囲 ＋ 予約が上限を越える
    acc, _ = _accept(repo, "capacity", commit=False)
    assert acc["outcome_class"] == "not_accepted" and acc["limits_within"]["disk"] is False
    monkeypatch.setattr(MON, "ACCEPT_RESERVE_BYTES", 10)             # 受理の出力が予約を越える
    acc, files = _accept(repo, "capacity", commit=False)
    assert acc["outcome_class"] == "not_accepted" and acc["checks"]["C8"] is False
    assert sorted(files) == sorted([S3.claim_name("capacity", d), S3.external_name("capacity", d)])
    monkeypatch.undo()
    out = repo["tmp"] / "capacity"
    for d, _dirs, _files in os.walk(out):
        os.chmod(d, 0o700)
    shutil.rmtree(out)                                                 # あるはずの --out が受理の前に消えた
    acc, _ = _accept(repo, "capacity", commit=False)
    assert acc["outcome_class"] == "not_accepted" and acc["limits_within"]["disk"] is False


def test_a_refused_tool_without_any_claim_is_refused_before_claim(repo) -> None:
    repo["local"].mkdir()
    (repo["tmp"] / "smoke").mkdir()
    record = repo["tmp"] / "rec"
    record.mkdir()
    (record / "tool_stdout.txt").write_text("")
    (record / "tool_stderr.txt").write_text("走らせない：x\n")
    ext = {"started": True, "exit_code": 2, "stopped_by_monitor": None, "session": {"sid": 1, "born": 1},
           "child_stopped": True, "tool_stdout_category": "empty", "tool_stderr_category": "tool_refusal_line",
           "monitor_verdict": {}}
    (record / "external.json").write_text(json.dumps(ext))
    (repo["tmp"] / "e").write_text("")
    acc, files = MON.acceptance(repo=repo["work"], step="smoke", record=record, out=repo["tmp"] / "smoke", inp=None,
                                monitor_exit=MON.EXIT_NOT_CLEAN, monitor_stdout=repo["tmp"] / "e",
                                monitor_stderr=repo["tmp"] / "e", tool=S3, git=S3.Git(repo["work"]),
                                remnants=lambda sid, born: (0, 0), attempts_dir=repo["local"])
    assert acc["outcome_class"] == "refused_before_claim" and files == {} and acc["canonical_claim_tip"] is None
    assert acc["canonical_state"] == "absent"

    class NoRemote(G.Git):                                     # 正本を取得できない：「ない」にしない
        def remote_refs(self, prefix):
            raise S3.AttemptRefused("network")
    acc, files = MON.acceptance(repo=repo["work"], step="smoke", record=record, out=repo["tmp"] / "smoke", inp=None,
                                monitor_exit=MON.EXIT_NOT_CLEAN, monitor_stdout=repo["tmp"] / "e",
                                monitor_stderr=repo["tmp"] / "e", tool=S3, git=NoRemote(repo["work"]),
                                remnants=lambda sid, born: (0, 0), attempts_dir=repo["local"])
    assert acc["outcome_class"] == "unconfirmed" and acc["canonical_state"] == "unknown"
    assert list(files) == [S3.external_name("smoke", S3.PREREG_SHA256)]          # 記録を残す


# ---- 段の値・seed の範囲 -------------------------------------------------------------------------------------------

def test_the_real_fixed_ranges_are_read_without_computing_capacity2() -> None:
    """実物の固定の設計：六つの範囲と、capacity2 を除く段の seed だけ（capacity2 の組・禁止の範囲は算出しない）。"""
    ranges = S3._fixed_ranges(FIXED)
    assert ranges["capacity"] == (39453, 39460) and ranges["smoke"] == (39201, 39206) and ranges["main"] == (39001, 39200)
    assert S3.step_seeds("capacity", FIXED) == range(39453, 39461)
    assert S3.step_seeds("smoke", FIXED) == range(39201, 39207)
    assert S3.step_seeds("main", FIXED) == range(39001, 39201) == S3.step_seeds("analysis", FIXED)
    items = sorted(ranges.values())
    assert len(items) == 6 and all(items[i][1] < items[i + 1][0] for i in range(len(items) - 1))


def test_the_new_set_and_the_forbidden_ranges_on_fictional_fixed_values() -> None:
    """架空の固定値（make_test_fixed）：capacity2 の組、段ごとの禁止の範囲（七つから自分を除いた六つ）、旧容量の範囲は今の段の
    すべてで禁止。"""
    f = make_test_fixed()
    ranges = S3.reserved_ranges(f)
    assert ranges["capacity2"] == (253, 260) and len(ranges) == 7
    for step in S3.STEPS:
        own, forbidden = S3.step_seeds(step, f), S3.forbidden_for(step, f)
        assert len(forbidden) == 6 and not any(lo <= s <= hi for lo, hi in forbidden for s in own)
    current = ("capacity2", "smoke", "main", "analysis")
    assert {s for s in S3.STEPS if ranges["capacity"] in S3.forbidden_for(s, f)} == set(current)
    assert all(ranges["capacity2"] in S3.forbidden_for(s, f) for s in ("smoke", "main", "analysis"))


def test_a_real_fixed_design_stops_before_the_capacity2_computation() -> None:
    """実物の予約が算出の関数に届く前に止まることを確かめる（この保護が外れたら、このテストが失敗する）。"""
    for call in (lambda: S3.capacity2_seeds(FIXED), lambda: S3.step_seeds("capacity2", FIXED),
                 lambda: S3.reserved_ranges(FIXED), lambda: S3.forbidden_for("main", FIXED)):
        with pytest.raises(RealCapacity2Computation):
            call()
    assert len(REAL_CAPACITY2_ATTEMPTS) == 4
    REAL_CAPACITY2_ATTEMPTS.clear()                           # 意図して起こした 4 回（算出の前に止まった）


def test_public_reports_have_no_other_fields() -> None:
    d = S3.PREREG_SHA256
    res = {k: 1 for k in S3.RESOURCE_KEYS}
    assert S3.public_report("capacity", d, "completed", resources=res | {"extra": 2}) == \
        {"prereg_sha256": d, "step": "capacity", "status": "completed", **res}
    assert S3.public_report("main", d, "failed", category="exception") == \
        {"prereg_sha256": d, "step": "main", "status": "failed", "category": "exception"}
    assert S3.public_report("analysis", d, "completed", result_sha256="a" * 64) == \
        {"prereg_sha256": d, "step": "analysis", "status": "completed", "checks": {c: "ok" for c in S3.CHECK_IDS},
         "result_sha256": "a" * 64}
    with pytest.raises(ValueError):
        S3.public_report("analysis", d, "completed")
    with pytest.raises(ValueError):
        S3.public_report("main", d, "completed", failed_checks=["OP3"])
    with pytest.raises(ValueError):
        S3.public_report("main", d, "failed", category="other")


# ---- 契約テストの口（--suite と、一つの GO につき一度だけの合成の seed） ---------------------------------------------------

def test_the_contract_runner_expects_the_names_of_the_seed_module(tmp_path) -> None:
    assert len(RC.EXPECTED_NAMES) == RC.EXPECTED_COUNT == 53
    inner = tmp_path / "inner_tmp"                           # 子の pytest の一時の場所を、このテストの一時の場所の中に限る
    inner.mkdir(mode=0o700)
    guard = {"tmpdir": str(inner), "basetemp": str(inner / "basetemp"), "status": str(inner / "guard.json"),
             "phase": "inner"}                                # 子の開始時の確かめ（tests/integration/conftest.py）
    env = {k: os.environ[k] for k in ("PATH", "HOME") if k in os.environ} | {
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTHONDONTWRITEBYTECODE": "1", RC.ENV_NAME: RC.ENV_VALUE,
        "TMPDIR": str(inner), "PYTEST_DEBUG_TEMPROOT": str(inner), RC.GUARD_ENV: json.dumps(guard)}
    res = subprocess.run([sys.executable, "-I", "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", str(ROOT),
                          "-c", str(ROOT / "pyproject.toml"), f"--basetemp={inner / 'basetemp'}", "--collect-only",
                          RC.SEED_MODULE],
                         cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
    assert res.returncode == 0
    assert json.loads((inner / "guard.json").read_text(encoding="utf-8")) == {"ok": True, "phase": "inner"}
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


RUN_GO = "https://github.com/ushinonaruki/anima-ll/pull/999#pullrequestreview-2468"


def _rc_tmp(repo) -> Path:
    """契約の口の子に渡す、手で作った回ごとの新しい専用の一時の場所（0700）。repo["rc_tmp"] に最後のものを置く。道の判断と
    子の確かめは専用のテストで確かめる。"""
    repo["rc_n"] = repo.get("rc_n", 0) + 1
    tmp = repo["tmp"] / f"rc_tmp{repo['rc_n']}"
    tmp.mkdir(mode=0o700)
    os.chmod(tmp, 0o700)
    repo["rc_tmp"] = tmp
    return tmp


def _guard_ok(env: dict) -> None:
    """偽の子（集める・走らせる）が、本物の子の開始時の確かめ（tests/integration/conftest.py）と同じ形で成否を書く。"""
    spec = json.loads(env[RC.GUARD_ENV])
    Path(spec["status"]).write_text(json.dumps({"ok": True, "phase": spec["phase"]}), encoding="utf-8")


def _fake_run(names) -> Callable:
    def runner(root, paths, env, sealed):
        _guard_ok(env)
        return {"returncode": 0, "junit_problem": None, "results": [[n, "passed"] for n in names]}
    return runner


def _fake_collect(names) -> Callable:
    def collector(root, paths, env, sealed):
        _guard_ok(env)
        return list(names)
    return collector


def _rc_kw(repo, runner=None, collector=None, git=None, names=None) -> dict:
    names = sorted(RC.EXPECTED_NAMES) if names is None else names
    tmp = _rc_tmp(repo)
    return {"git": git or S3.Git(repo["work"]), "canonical": lambda g: None, "seed_scan": lambda g, a, b: [],
            "runner": runner or _fake_run(names), "collector": collector or _fake_collect(names),
            "temp_check": lambda out, root: ([], tmp), "default_areas": dict}    # 一時の場所の確かめは専用のテストで


def _rc_args(repo, out: Path, go: str = RUN_GO, *extra: str) -> list[str]:
    return [*extra, "--approved-commit", repo["measurement"], "--go", go, "--out", str(out)]


def _group(repo, kind: str, go: str, tip: str) -> dict:
    return {"go": go, "acceptance": ACCEPT, "run_commit": repo["measurement"],
            "claim_digest": S3.contract_claim_digest(kind, go), "result_commit": tip}


def test_the_seed_contract_runs_once_per_go_and_binds_its_result_to_the_claim(repo, capsys) -> None:
    assert RC.main(_rc_args(repo, repo["tmp"] / "c1"), **_rc_kw(repo)) == RC.EXIT_ALL_PASSED
    printed = json.loads(capsys.readouterr().out.strip())
    ref = S3.contract_ref("study3_seeds", RUN_GO)
    git = S3.Git(repo["work"])
    tip = git.remote_refs(f"{S3.CLAIM_REF_PREFIX}/contract")[ref]
    assert printed["result_commit"] == tip and printed["identity_unchanged"] is True
    assert _git(repo["work"], "ls-tree", "--name-only", tip).split() == ["claim.json", "result.json"]
    assert S3.run_group_problems("study3_seeds", _group(repo, "study3_seeds", RUN_GO, tip), git, repo["measurement"],
                                 repo["measurement"]) == []
    assert RC.main(_rc_args(repo, repo["tmp"] / "c2"), **_rc_kw(repo)) == RC.EXIT_REFUSED   # 別の --out でも二度目はない
    assert git.remote_refs(f"{S3.CLAIM_REF_PREFIX}/contract")[ref] == tip


def test_a_failure_after_the_contract_claim_is_recorded_on_the_claim(repo, capsys) -> None:
    def boom(root, paths, env, sealed):
        raise RuntimeError("secret 0.5")
    assert RC.main(_rc_args(repo, repo["tmp"] / "c1"), **_rc_kw(repo, runner=boom)) == RC.EXIT_INCOMPLETE
    printed = capsys.readouterr()
    assert "secret" not in printed.out + printed.err
    git = S3.Git(repo["work"])
    tip = git.remote_refs(f"{S3.CLAIM_REF_PREFIX}/contract")[S3.contract_ref("study3_seeds", RUN_GO)]
    result = json.loads(git.out_bytes("cat-file", "blob", f"{tip}:result.json"))
    assert result["complete"] is False and result["problems"] == ["予期しない例外 RuntimeError"]
    assert S3.run_group_problems("study3_seeds", _group(repo, "study3_seeds", RUN_GO, tip), git, repo["measurement"],
                                 repo["measurement"])                       # 完全でない結果は OP1 を通らない
    assert RC.main(_rc_args(repo, repo["tmp"] / "c2"), **_rc_kw(repo)) == RC.EXIT_REFUSED      # 走らせ直さない


def test_an_unconfirmed_contract_result_is_not_success(repo, capsys) -> None:
    class NoPush(S3.Git):
        def push_update(self, commit, ref, expected, timeout=60):
            return False
    git = NoPush(repo["work"])
    assert RC.main(_rc_args(repo, repo["tmp"] / "c1"), **_rc_kw(repo, git=git)) == RC.EXIT_UNCONFIRMED
    assert json.loads(capsys.readouterr().out.strip())["status"] == "unconfirmed"
    assert RC.main(_rc_args(repo, repo["tmp"] / "c2"), **_rc_kw(repo)) == RC.EXIT_REFUSED      # 札は残る


def test_a_lost_claim_push_is_unconfirmed_and_does_not_run(repo, capsys) -> None:
    """札を作る push の通信が途絶えた（例外）なら、遠隔に札ができた可能性があるので未確定。走らせない。明確な拒否とは分ける。"""
    ran = []

    class Lost(S3.Git):
        def push_create(self, commit, ref):
            raise TimeoutError("network")

    def runner(root, paths, env, sealed):
        ran.append(1)
        return {"returncode": 0, "junit_problem": None, "results": []}
    out = repo["tmp"] / "lost"
    code = RC.main(_rc_args(repo, out), **_rc_kw(repo, git=Lost(repo["work"]), runner=runner))
    note = json.loads(capsys.readouterr().out.strip())
    assert code == RC.EXIT_UNCONFIRMED and ran == [] and note["stage"] == "claim" and note["go"] == RUN_GO
    assert note["claim_ref"] == S3.contract_ref("study3_seeds", RUN_GO) and len(note["candidate_commit"]) == 40
    assert json.loads((out / "claim_unconfirmed.json").read_text()) == note

    class Rejected(S3.Git):
        def push_create(self, commit, ref):
            return "rejected"
    code = RC.main(_rc_args(repo, repo["tmp"] / "rej", GO), **_rc_kw(repo, git=Rejected(repo["work"]), runner=runner))
    assert code == RC.EXIT_REFUSED and ran == []


def test_the_suite_is_run_once_per_go_and_recorded_on_its_own_claim(repo, capsys) -> None:
    def runner(root, paths, env, sealed):
        assert paths == list(S3.CONTRACT_SUITE) and env == RC.child_temp_env(repo["rc_tmp"], "run")   # 一時の場所だけ
        _guard_ok(env)
        return {"returncode": 0, "junit_problem": None, "results": [[n, "passed"] for n in SUITE_NAMES]}
    kw = _rc_kw(repo, runner=runner, names=SUITE_NAMES)
    assert RC.main(_rc_args(repo, repo["tmp"] / "s", RUN_GO, "--suite"), **kw) == RC.EXIT_ALL_PASSED
    git = S3.Git(repo["work"])
    tip = git.remote_refs(f"{S3.CLAIM_REF_PREFIX}/contract")[S3.contract_ref("suite", RUN_GO)]
    result = json.loads(git.out_bytes("cat-file", "blob", f"{tip}:result.json"))
    assert set(result) == S3.CONTRACT_RESULT_KEYS and result["kind"] == "suite"
    assert result["command"] == RC.command_form(list(S3.CONTRACT_SUITE), seeds=False)
    assert S3.run_group_problems("suite", _group(repo, "suite", RUN_GO, tip), git, repo["measurement"],
                                 repo["measurement"]) == []
    assert RC.main(_rc_args(repo, repo["tmp"] / "s2", RUN_GO, "--suite"), **kw) == RC.EXIT_REFUSED
    assert RC.contract_ref("study3_seeds", RUN_GO) != RC.contract_ref("suite", RUN_GO)       # 組ごとに別の札
    capsys.readouterr()


# ---- 組②の範囲の照合：審査済みの旧い結果だけを、札の名・先端・道・中身で区別する（架空の正本と、架空の範囲） ------------------

FAKE_RANGE = (770001, 770009)              # 架空の範囲。実物の番号のどの範囲でもない
FAKE_KNOWN = frozenset({"known.md", "tests/integration/test_k4_study3_0045.py"})     # 決めた道とみなすもの（このファイルを含む）
FAKE_CLAIM, FAKE_OTHER = "refs/heads/claims/old/f1", "refs/heads/claims/old/f2"
FAKE_RESULT = (b'{"command": ["X=770001-770009"],\n "tests": [["t::a[770002]", "passed"],\n  ["t::b[770002-w]", "passed"],\n'
               b'  ["t::c[770003]", "passed"]]}\n')
FAKE_NUMBERS = [770001, 770002, 770002, 770003, 770009]
REFUSED = (RC.G.AttemptRefused, G.AttemptRefused)           # 口が読む gate と、テストの git が読む gate（中身は同じファイル）


def _put_branch(work: Path, ref: str, files: dict[str, bytes]) -> str:
    """files だけを持つ commit を、架空の正本の ref に置く（作業木に触れない。手元の追跡の ref も進む）。"""
    commit = S3.Git(work).commit_files(files, _git(work, "rev-parse", "HEAD"), "fake")
    _git(work, "push", "--quiet", "--force", "origin", f"{commit}:{ref}")
    return commit


def _put_record(work: Path):
    """審査済みとみなす札を架空の正本に置き、その五つの欄を返す。"""
    commit = _put_branch(work, FAKE_CLAIM, {"claim.json": b"{}\n", "result.json": FAKE_RESULT})
    return RC.ReviewedRecord(FAKE_CLAIM, commit, "result.json", _git(work, "rev-parse", f"{commit}:result.json"),
                             hashlib.sha256(FAKE_RESULT).hexdigest())


def _watched(work: Path, before=None, after=None):
    """呼んだ git の命令を控える git と、その控え。before(args) を命令の前に呼び、after(args, res) が返したもので応答を替える。"""
    calls: list[str] = []

    class Watched(S3.Git):
        def run(self, *args, **kw):
            calls.append(args[0])
            if before:
                before(args)
            res = super().run(*args, **kw)
            return (after(args, res) if after else None) or res
    return Watched(work), calls


def _answer(res, *, code=None, out=None, err=None):
    """git の応答の一部だけを替えた写し。"""
    return subprocess.CompletedProcess(res.args, res.returncode if code is None else code,
                                       res.stdout if out is None else out, res.stderr if err is None else err)


def _without(res, drop: Callable[[bytes], bool]):
    return _answer(res, out=b"".join(x for x in res.stdout.splitlines(keepends=True) if not drop(x)))


@pytest.fixture
def scan_repo(tmp_path):
    """小さな架空の正本：main（決めた道 known.md と、語でない数だけの plain.md）と、審査済みとみなす札の branch。"""
    origin, work = tmp_path / "scan_origin.git", tmp_path / "scan_work"
    _git(tmp_path, "init", "--quiet", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "init", "--quiet", "-b", "main", str(work))
    (work / "known.md").write_text("range 770001-770009\n", encoding="utf-8")
    (work / "plain.md").write_text("7700010 x770002y\n", encoding="utf-8")
    _git(work, "add", "-A")
    _git(work, "commit", "--quiet", "-m", "base")
    _git(work, "remote", "add", "origin", str(origin))
    _git(work, "push", "--quiet", "origin", "main")
    return {"work": work, "origin": origin, "record": _put_record(work)}


def _unknown(git, *reviewed) -> list[tuple[str, str]]:
    return RC.unknown_contract_mentions(git, *FAKE_RANGE, known=FAKE_KNOWN, reviewed=reviewed)


def test_the_scan_keeps_every_mention_of_the_frozen_scan_and_tells_only_the_reviewed_result_apart(scan_repo) -> None:
    git, record = S3.Git(scan_repo["work"]), scan_repo["record"]
    found = RC.contract_mentions(git, RC.refreshed_heads(git, RC.remote_heads(git)), *FAKE_RANGE)
    want = {("known.md", 770001), ("known.md", 770009), *(("result.json", n) for n in FAKE_NUMBERS)}
    assert {(p, n) for _ref, _c, p, n in found} == set(G.scan_seed_mentions(git, *FAKE_RANGE)) == want
    assert [n for ref, c, p, n in found if (ref, c, p) == (record.ref, record.commit, record.path)] == FAKE_NUMBERS
    assert RC.reviewed_numbers(git, record, *FAKE_RANGE) == FAKE_NUMBERS         # 検索とは別に、中身から読んだ数
    assert _unknown(git) == [("result.json", FAKE_CLAIM)]              # 審査済みの記録がなければ、旧い結果は未知
    assert _unknown(git, record) == []


@pytest.mark.parametrize("change", ["same_content_elsewhere", "same_commit_elsewhere", "similar_content", "another_file",
                                    "branch_named_like_head"])
def test_a_mention_outside_the_reviewed_claim_stays_unknown(scan_repo, change) -> None:
    work, record = scan_repo["work"], scan_repo["record"]
    want = [("result.json", FAKE_OTHER)]
    if change == "same_content_elsewhere":
        _put_branch(work, FAKE_OTHER, {"result.json": FAKE_RESULT})
    elif change == "same_commit_elsewhere":
        _git(work, "push", "--quiet", "origin", f"{record.commit}:{FAKE_OTHER}")
    elif change == "similar_content":
        _put_branch(work, FAKE_OTHER, {"result.json": FAKE_RESULT + b"\n"})
    elif change == "another_file":
        _put_branch(work, "refs/heads/topic", {"notes.md": b"770001 770002\n"})
        want = [("notes.md", "refs/heads/topic")]
    else:
        _put_branch(work, "refs/heads/topic/HEAD", {"notes.md": b"770001\n"})
        want = [("notes.md", "refs/heads/topic/HEAD")]
    assert _unknown(S3.Git(work), record) == want


@pytest.mark.parametrize("change", ["moved", "deleted", "other_blob", "other_sha256", "other_path"])
def test_a_reviewed_record_that_differs_in_any_field_is_refused(scan_repo, change) -> None:
    work, record = scan_repo["work"], scan_repo["record"]
    if change == "moved":
        _put_branch(work, FAKE_CLAIM, {"claim.json": b"{}\n", "result.json": b"{}\n"})      # 範囲の数がなくても止める
    elif change == "deleted":
        _git(work, "push", "--quiet", "origin", "--delete", FAKE_CLAIM)
    else:
        field, value = {"other_blob": ("blob", "0" * 40), "other_sha256": ("sha256", "0" * 64),
                        "other_path": ("path", "claim.json")}[change]
        record = record._replace(**{field: value})
    with pytest.raises(REFUSED, match="審査済みの契約の結果の(札|中身)"):
        _unknown(S3.Git(work), record)


@pytest.mark.parametrize("missing", ["everything", "the_reviewed_file", "one_occurrence", "the_file_and_a_wrong_blob"])
def test_a_search_that_does_not_show_the_reviewed_result_is_refused(scan_repo, missing) -> None:
    """旧い結果は正しくあるのに、検索（git grep）の応答だけが空・欠けている。標準エラーは空のまま。"""
    record, dropped = scan_repo["record"], []

    def after(args, res):
        if args[0] != "grep":
            return None
        if missing == "everything":
            return _answer(res, code=1, out=b"")
        if missing == "one_occurrence":
            return _without(res, lambda x: b":result.json:770002" in x and not dropped and not dropped.append(x))
        return _without(res, lambda x: b":result.json:" in x)          # 終了の値は 0 のまま、決めた道だけが残る
    text = "検索の結果にそろっていない"
    if missing == "the_file_and_a_wrong_blob":
        record, text = record._replace(blob="0" * 40), "審査した値と違う"
    with pytest.raises(REFUSED, match=text):
        _unknown(_watched(scan_repo["work"], after=after)[0], record)


@pytest.mark.parametrize("change", ["only_in_the_middle", "moved_in_the_middle", "after_the_search"])
def test_a_change_of_the_branches_seen_during_the_scan_is_refused(scan_repo, change) -> None:
    """正本の一覧は、照合の前と後で同じ。どの変化にも、範囲の数はない。"""
    work, origin, record = scan_repo["work"], scan_repo["origin"], scan_repo["record"]
    first = _put_branch(work, "refs/heads/topic", {"notes.md": b"none\n"})
    second = _put_branch(work, "refs/heads/spare", {"notes.md": b"none either\n"})

    def before(args):
        if args[0] == "fetch" and change != "after_the_search":
            ref, commit = ("refs/heads/late", first) if change == "only_in_the_middle" else ("refs/heads/topic", second)
            _git(origin, "update-ref", ref, commit)

    def after(args, res):
        if args[0] == "fetch" and change == "only_in_the_middle":
            _git(origin, "update-ref", "-d", "refs/heads/late")
        elif args[0] == "fetch" and change == "moved_in_the_middle":
            _git(origin, "update-ref", "refs/heads/topic", first)
        elif args[0] == "grep" and change == "after_the_search":
            _git(origin, "update-ref", "refs/heads/late", first)
    with pytest.raises(REFUSED, match="範囲の照合の間に"):
        _unknown(_watched(work, before, after)[0], record)
    if change != "after_the_search":
        assert _git(origin, "for-each-ref", "--format=%(refname)", "refs/heads/late") == ""


@pytest.mark.parametrize("content, want", [pytest.param(b"none\n", [], id="without_the_numbers"),
                                           pytest.param(b"770001\n", [("notes.md", "refs/heads/left")], id="with_the_numbers")])
def test_a_tracked_ref_left_from_before_is_kept_and_read(scan_repo, content, want) -> None:
    """正本から消えた branch の追跡の ref が、照合の前から手元に残っている。変化とはみなさず、消さずに中身を読む。"""
    work, origin, record = scan_repo["work"], scan_repo["origin"], scan_repo["record"]
    commit = _put_branch(work, "refs/heads/left", {"notes.md": content})
    _git(origin, "update-ref", "-d", "refs/heads/left")
    assert _unknown(S3.Git(work), record) == want
    assert _git(work, "rev-parse", "refs/remotes/origin/left") == commit


@pytest.mark.parametrize("command", ["ls-remote", "fetch", "for-each-ref", "grep", "rev-parse", "cat-file"])
@pytest.mark.parametrize("how", ["failed", "warned"])
def test_every_git_read_of_the_scan_must_succeed_without_a_word_on_stderr(scan_repo, command, how) -> None:
    def after(args, res):
        if args[0] == command:
            return _answer(res, code=128) if how == "failed" else _answer(res, err=b"error: unable to read\n")
        return None
    git, calls = _watched(scan_repo["work"], after=after)
    with pytest.raises(REFUSED, match=f"git {command} が失敗したか、読めないものを示した"):
        _unknown(git, scan_repo["record"])
    assert command in calls


def test_the_reviewed_records_name_one_exact_claim_file() -> None:
    record, = RC.REVIEWED_RECORDS                                      # 空なら、検索が読めたことの確かめがなくなる
    assert S3.CLAIM_REF_FORM.match(record.ref) and record.ref.startswith(f"{S3.CLAIM_REF_PREFIX}/contract/")
    assert record.path == "result.json" and record.path not in RC.KNOWN_PATHS
    for value, length in ((record.commit, 40), (record.blob, 40), (record.sha256, 64)):
        assert len(value) == length and set(value) <= set("0123456789abcdef")


def _main_with_counts(repo, git, calls, out: str, **kw) -> tuple[int, int, int, int]:
    """口の入口から走らせ、(終了の値, 集めた回数, 走らせた回数, push の回数) を返す（集める・走らせる子は偽物）。"""
    names, collected, ran = sorted(RC.EXPECTED_NAMES), [], []

    def collector(*args):
        collected.append(1)
        return _fake_collect(names)(*args)

    def runner(*args):
        ran.append(1)
        return _fake_run(names)(*args)
    code = RC.main(_rc_args(repo, repo["tmp"] / out), **(_rc_kw(repo, runner=runner, collector=collector, git=git) | kw))
    return code, len(collected), len(ran), calls.count("push")


@pytest.mark.parametrize("trouble, reason", [
    pytest.param("none", "", id="none"), pytest.param("empty_search", "検索の結果にそろっていない", id="empty_search"),
    pytest.param("wrong_blob", "審査した値と違う", id="wrong_blob"),
    pytest.param("branch_only_in_the_middle", "範囲の照合の間に", id="branch_only_in_the_middle"),
    pytest.param("listing_warned", "git ls-remote が失敗したか", id="listing_warned"),
    pytest.param("tracking_warned", "git for-each-ref が失敗したか", id="tracking_warned")])
def test_a_scan_that_cannot_be_trusted_ends_with_2_and_nothing_collected_run_or_pushed(repo, capsys, trouble, reason) -> None:
    record, late = _put_record(repo["work"]), []
    notes = _put_branch(repo["work"], "refs/heads/topic", {"notes.md": b"none\n"})
    if trouble == "wrong_blob":
        record = record._replace(blob="0" * 40)

    def before(args):
        if trouble == "branch_only_in_the_middle" and args[0] == "fetch":        # 取り直すたびに、別の名で一瞬だけ現れる
            late.append(f"refs/heads/late{len(late)}")
            _git(repo["origin"], "update-ref", late[-1], notes)

    def after(args, res):
        if trouble == "branch_only_in_the_middle" and args[0] == "fetch":
            _git(repo["origin"], "update-ref", "-d", late[-1])
        if (trouble, args[0]) == ("empty_search", "grep"):
            return _answer(res, code=1, out=b"")
        if (trouble, args[0]) in (("listing_warned", "ls-remote"), ("tracking_warned", "for-each-ref")):
            return _answer(res, err=b"warning: something is missing\n")
        return None
    git, calls = _watched(repo["work"], before, after)

    def scan(g, _first, _last):
        return RC.unknown_contract_mentions(g, *FAKE_RANGE, known=FAKE_KNOWN, reviewed=(record,))
    got = _main_with_counts(repo, git, calls, "m", seed_scan=scan)
    assert got == ((RC.EXIT_ALL_PASSED, 1, 1, 2) if trouble == "none" else (RC.EXIT_REFUSED, 0, 0, 0))   # 札と結果の 2 回
    assert reason in capsys.readouterr().err                           # ほかの確かめで拒んだのではない


def test_an_unknown_mention_refuses_the_seed_group_and_the_command_line_uses_the_scan(repo, capsys, monkeypatch) -> None:
    unknown = [("docs/x.md", "refs/heads/a"), ("docs/x.md", "refs/heads/b")]
    git, calls = _watched(repo["work"])
    assert _main_with_counts(repo, git, calls, "u", seed_scan=lambda g, a, b: unknown) == (RC.EXIT_REFUSED, 0, 0, 0)
    err = capsys.readouterr().err
    assert "docs/x.md" in err and "refs/heads/a" in err
    seen = []                                                          # コマンドの口からは、上の照合をそのまま使う
    monkeypatch.setattr(RC, "unknown_contract_mentions", lambda g, a, b: seen.append((a, b)) or [])
    assert _main_with_counts(repo, git, calls, "d", seed_scan=None) == (RC.EXIT_ALL_PASSED, 1, 1, 2)
    assert seen == [RC.CONTRACT_RANGE]
    capsys.readouterr()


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
    assert rec["counts"]["excluded_dirs"] == 2 and rec["counts"]["aliased"] == 0
    ok = SR.scan(39201, 39206, [docs], [run_dir], known + [{"path": str(docs / "sub" / "b.json"), "numbers": [39203],
                                                            "reason": "テスト"}])
    assert ok["result"] == "no_unknown"
    assert SR.scan(39201, 39206, [docs / "link.md"], [], [])["result"] == "stopped"
    assert SR.scan(39201, 39206, [run_dir], [run_dir], [])["result"] == "stopped"
    assert SR.scan(39201, 39206, [docs / "sealed"], [], [])["result"] == "stopped"
    os.mkfifo(docs / "fifo")
    assert SR.scan(39201, 39206, [docs], [run_dir], [])["result"] == "stopped"     # 判断できないものがあれば止める


def test_the_local_seed_check_stops_at_ancestor_symlinks_aliases_and_targets_outside_the_allowed_roots(tmp_path) -> None:
    real, sealed_run, docs = tmp_path / "real", tmp_path / "run" / "out" / "sealed2", tmp_path / "docs"
    for d in (real / "inner", sealed_run, docs):
        d.mkdir(parents=True)
    (real / "inner" / "x.md").write_text("39201\n")
    (sealed_run / "record.json").write_text("39202\n")
    (tmp_path / "alias").symlink_to(real)                             # 祖先が symlink の対象
    rec = SR.scan(39201, 39206, [tmp_path / "alias" / "inner"], [], [], [tmp_path])
    assert rec["result"] == "stopped" and rec["counts"]["files_read"] == 0
    rec = SR.scan(39201, 39206, [real], [], [], [docs])               # 許した根の外
    assert rec["result"] == "stopped" and rec["counts"]["files_read"] == 0
    (docs / "hard.json").hardlink_to(sealed_run / "record.json")       # 除外の実体へのハードリンク（別名）
    (docs / "ok.md").write_text("39203\n")
    rec = SR.scan(39201, 39206, [docs], [tmp_path / "run"], [], [docs])
    assert rec["result"] == "stopped" and rec["counts"]["aliased"] == 1
    assert {m["path"] for m in rec["matches"]} == {str(docs / "ok.md")}   # 別名の中身は読まない
    rec = SR.scan(39201, 39206, [docs], [], [], [tmp_path / "alias"])  # 許した根そのものが symlink
    assert rec["result"] == "stopped"


def test_the_local_seed_check_reads_nothing_when_any_input_judgement_is_invalid(tmp_path) -> None:
    docs, other = tmp_path / "docs", tmp_path / "other"
    for d in (docs, other):
        d.mkdir()
    (docs / "a.md").write_text("39201\n")
    (other / "b.md").write_text("39202\n")
    rec = SR.scan(39201, 39206, [docs, other], [], [], [docs])        # 正当な docs と、許した根の外の other
    assert rec["result"] == "stopped" and rec["counts"]["files_read"] == 0 and rec["matches"] == []
    rec = SR.scan(39201, 39206, [docs], [], [], [docs, tmp_path / "missing"])   # 許した根の一つがない
    assert rec["result"] == "stopped" and rec["counts"]["files_read"] == 0
    assert SR.scan(39201, 39206, [docs], [], [], [docs])["counts"]["files_read"] == 1


def test_the_local_seed_check_cli_writes_the_record_once(tmp_path, capsys) -> None:
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "x.md").write_text("39001\n")
    record = tmp_path / "rec.json"
    args = ["--first", "39001", "--last", "39200", "--allowed-root", str(tmp_path / "d"), "--target", str(tmp_path / "d"),
            "--record", str(record)]
    code = SR.main(args)
    assert code == 1 and json.loads(record.read_text())["unknown"][0]["numbers"] == [39001]
    out = json.loads(capsys.readouterr().out)
    assert set(out) == {"result", "counts", "unknown_paths"}
    with pytest.raises(FileExistsError):
        SR.main(args)
    with pytest.raises(SystemExit):
        SR.main(["--first", "39001", "--last", "39200", "--target", str(tmp_path / "d"), "--record",
                 str(tmp_path / "r2.json")])                          # 許した根なしでは走らない
