"""PYTEST_DONT_REWRITE

実験 0045 の関門の道具の契約テストのうち、合成の seed で脳を組み立てて走らせるもの（README §7 の「関門の道具」の共通の契約）。

【走らせる条件】合成の seed の実行は、範囲の照合と明示の技術の GO の後だけ（#221 の再審査 6211368299）。この PR の時点では
走らせていない。環境変数 ANIMA_0045_CONTRACT_SEEDS に範囲の文字列（下の CONTRACT_RANGE）が入っているときだけ集める。

【seed】契約テストの合成の範囲（`fixed_before_gate.json` の seeds_reserved.contract_synthetic）だけを使い、ほかの用途に転用しない。
- SEEDS（3 個体）：構造の検査・K3 との一致・WB-9 型の還元・世界の規則
- 出生の prefix：範囲の最初から順に、手がかりの Unit の役がそれぞれ一度ずつ出るまでの個体（役の流れだけで決まる。結果を見て選ばない）
- DECLARED_SEED：宣言の予定（50 窓・2,072 Pulse）で、関門の run_body と有効性の検査を実物の runtime に通す確かめ
個体の選び方は構成の条件だけで決まり、結果を見て seed や予定を選ばない。

【表示しない量】選択の数・割合・A1／A2 の別々の数・時間の変化・規則 c や世界の違う本体の差・発火の数・重み・痕跡・合否の評価の量は、
計算しても表示しない。確かめるのは整合の真偽だけ。このモジュールの assert は pytest に書き換えさせない（先頭の PYTEST_DONT_REWRITE）。
assert の後ろの文は、検査の名前だけにし、軌道から求めた値を入れない。
"""

import copy
import importlib.util
import os
from pathlib import Path

import pytest

CONTRACT_RANGE = "39301-39399"
pytestmark = pytest.mark.skipif(
    os.environ.get("ANIMA_0045_CONTRACT_SEEDS") != CONTRACT_RANGE,
    reason="合成の seed の実行は、範囲の照合と明示の技術の GO の後だけ（#221 再審査 6211368299）")

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments" / "0045_k4_forward_gate"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


G = _load("gate_0045_seed_test", EXP / "gate.py")
K4 = _load("k4_0045_seed_test", EXP / "k4.py")
AS2B = K4.AS2B
DECL, _DIGEST = G.load_declaration()

SEEDS = (39301, 39302, 39303)
BIRTH_RANGE = range(39301, 39331)
DECLARED_SEED = 39399
L = 2
# 道具の確かめ用の予定（関門の宣言の値ではない。AS2b の契約テストと同じ形）：窓が広く、決定が起きやすい
TEST_SCHEDULE = AS2B.TrialSchedule.periodic(first=30, spacing=80, count=14, offset=2, length=60)
N_TEST = TEST_SCHEDULE.last_outcome_pulse(L)
BODIES = (("W_C", "A1"), ("W_C", "A2"), ("W_R", "A1"), ("W_R", "A2"))


def run(seed, until, **kw):
    kw.setdefault("schedule", TEST_SCHEDULE)
    system = K4.build(seed, **kw)
    K4.advance_to(system.app, until)
    return system


def brain_view(system):
    s = K4.sigma(system)
    return {k: s[k] for k in ("units", "connections", "drives")}


def test_decl_for_test_schedule() -> dict:
    """宣言の写しの予定と長さだけを、道具の確かめ用の予定に替える（有効性の検査を短い本体に当てるため）。"""
    d = copy.deepcopy(DECL)
    d["schedule"] = {"cue_pulses": {"first": 30, "spacing": 80, "count": 14}, "window_offset_o": 2,
                     "window_length_W": 60}
    d["bodies"]["pulses"] = N_TEST
    return d


test_decl_for_test_schedule.__test__ = False


# ---- 旧の K3 との整合（一般化した道具が、K3 で AS2b の道具とビット単位で同じ） ---------------

@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("rule_c", ["A1", "A2"])
@pytest.mark.parametrize(("respond", "outlet"), [(True, True), (False, True), (True, False)])
def test_k3_w_c_bodies_reproduce_the_as2b_tool_bit_for_bit(seed, rule_c, respond, outlet) -> None:
    new = run(seed, N_TEST, config="K3", world="W_C", rule_c=rule_c, respond=respond, outlet=outlet)
    old = AS2B.build(seed, schedule=TEST_SCHEDULE, rule_c=rule_c, respond=respond, outlet=outlet)
    AS2B.advance_to(old.app, N_TEST)
    assert new.log.activity() == old.log.activity(), "activity"
    assert new.log.sensory() == old.log.sensory(), "sensory"
    assert new.world.intents == old.world.intents, "layer B"
    assert (new.decider is None) == (old.decider is None), "exit"
    if new.decider is not None:
        assert new.decider.records == old.decider.records, "layer A"
    paths = K4.sigma_diff(K4.sigma(new), AS2B.sigma(old))
    assert paths == [G.DESTINATION_PATH], "sigma differs only in the added world field"


# ---- 出生・役・Pulse 0 ------------------------------------------------------------------------

def test_k4_birth_of_s1_to_s3_equals_k3_for_every_cue_role() -> None:
    chosen = {}
    for seed in BIRTH_RANGE:
        chosen.setdefault(K4.assign_roles(seed).cue, seed)
    assert sorted(chosen) == ["s1", "s2", "s3"], "every cue role found"
    for seed in chosen.values():
        k4 = K4.build(seed, config="K4", world="W_C", schedule=TEST_SCHEDULE)
        k3 = K4.build(seed, config="K3", world="W_C", schedule=TEST_SCHEDULE)
        k4_passive, _ = K4.build_passive(seed, "K4", exogenous=())
        k3_passive, _ = K4.build_passive(seed, "K3", exogenous=())
        a, b = K4.unit_states(k4.app), K4.unit_states(k3.app)
        assert all(a[u] == b[u] for u in ("s1", "s2", "s3")), "birth prefix closed loop"
        assert K4.unit_states(k4_passive) == a, "K4 passive birth"
        assert all(K4.unit_states(k3_passive)[u] == b[u] for u in ("s1", "s2", "s3")), "K3 passive birth"


@pytest.mark.parametrize("seed", SEEDS)
def test_the_four_bodies_share_birth_ids_and_roles_and_differ_at_pulse_zero_only_as_declared(seed) -> None:
    systems = {(w, c): K4.build(seed, config="K4", world=w, schedule=TEST_SCHEDULE, rule_c=c) for w, c in BODIES}
    ref = K4.sigma(systems[("W_C", "A1")])
    for (w, c), system in systems.items():
        assert system.roles == systems[("W_C", "A1")].roles and system.roles.result == "s4", "roles"
        allowed = set()
        if w != "W_C":
            allowed.add(G.DESTINATION_PATH)
        if c != "A1":
            allowed.add(G.RULE_PATH)
        assert {tuple(p) for p in K4.sigma_diff(ref, K4.sigma(system))} == allowed, "pulse zero differences"
        want = system.roles.cue_receptor if w == "W_C" else "receptor.x4"
        assert system.world.consequence_receptor == want, "destination"


@pytest.mark.parametrize("seed", SEEDS)
def test_built_bodies_have_the_declared_wiring_brain_values_and_initial_weights(seed) -> None:
    expected = K4.expected_manifest("K4")
    for w, c in BODIES:
        system = K4.build(seed, config="K4", world=w, schedule=TEST_SCHEDULE, rule_c=c)
        manifest = K4.runtime_manifest(system.app)
        wiring = K4.wiring_of_manifest(manifest)
        values = G._normalize(K4.brain_values_of_manifest(manifest))
        assert wiring == K4.wiring_of_manifest(expected), "wiring"
        assert values == G._normalize(K4.brain_values_of_manifest(expected)), "brain values"
        assert G.structural_wiring_problems(wiring, values) == [], "structural wiring"
        assert K4.connection_weights(system.app) == {r[0]: r[4] for r in wiring}, "initial weights"
        taps = {t.unit_id for t in system.taps()}
        assert taps == {system.roles.source1, system.roles.source2}, "only the two sources are wrapped"


# ---- 走らせた本体：有効性の検査 4〜11 を実物の記録に当てる ------------------------------------

def test_short_runs_of_all_bodies_pass_the_gate_validity_checks() -> None:
    decl = test_decl_for_test_schedule()
    rows, records = [], []
    for seed in SEEDS:
        k3_units = G.k3_birth_units(K4, decl, seed)
        for w, c in BODIES:
            row, record = G.run_body(K4, decl, seed, w, c, k3_units)
            rows.append({"seed": seed, "world": w, "rule_c": c, **row})
            records.append(record)
    expected = K4.expected_manifest("K4")
    result = G.check_validity(rows, records, decl, SEEDS, K4, expected_wiring=K4.wiring_of_manifest(expected),
                              expected_brain_values=G._normalize(K4.brain_values_of_manifest(expected)))
    assert result["valid"] is True, "validity on real short bodies"


def test_some_w_r_body_has_consequences_at_r_and_some_w_c_body_at_the_cue() -> None:
    """結果があること（決まった窓と結果の刺激）を真偽だけで確かめる（0041 の CT-41-7 の教訓）。"""
    found = {"W_C": False, "W_R": False}
    for seed in SEEDS:
        for w, c in BODIES:
            system = run(seed, N_TEST, config="K4", world=w, rule_c=c)
            dest = system.world.consequence_receptor
            if any(r.kind == AS2B.CONSEQUENCE and r.receptor_id == dest for r in system.world.reserved):
                found[w] = True
    assert found == {"W_C": True, "W_R": True}, "consequences exist in both worlds"


def test_the_gate_run_body_on_the_declared_schedule_is_valid_and_deterministic() -> None:
    k3_units = G.k3_birth_units(K4, DECL, DECLARED_SEED)
    rows, records = [], []
    for w, c in BODIES:
        row, record = G.run_body(K4, DECL, DECLARED_SEED, w, c, k3_units)
        rows.append({"seed": DECLARED_SEED, "world": w, "rule_c": c, **row})
        records.append(record)
    expected = K4.expected_manifest("K4")
    result = G.check_validity(rows, records, DECL, range(DECLARED_SEED, DECLARED_SEED + 1), K4,
                              expected_wiring=K4.wiring_of_manifest(expected),
                              expected_brain_values=G._normalize(K4.brain_values_of_manifest(expected)))
    assert result["valid"] is True, "validity on the declared schedule"
    again_row, again_record = G.run_body(K4, DECL, DECLARED_SEED, "W_R", "A2", k3_units)
    assert again_row == {k: rows[3][k] for k in G.REPORT_KEYS}, "determinism of the row"
    assert G._json_bytes(again_record) == G._json_bytes(records[3]), "bit-identical record"


# ---- WB-9 型の還元（出口なし・応答なし。K4 の受け身の基準と同じ感覚の列） -------------------------

@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("world", ["W_C", "W_R"])
def test_removing_the_outlet_reproduces_the_k4_passive_form_with_the_same_cues(seed, world) -> None:
    system = run(seed, N_TEST, config="K4", world=world, outlet=False)
    log = K4.AS1.AS1Log()
    passive, _ = K4.build_passive(seed, "K4", exogenous=K4.cue_events(system), log=log)
    K4.advance_to(passive, N_TEST)
    assert system.decider is None and system.world.intents == [], "no exit"
    assert K4.unit_states(system.app) == K4.unit_states(passive), "units"
    assert system.app.connections.export_state() == passive.connections.export_state(), "connections"
    assert system.log.activity() == log.activity() and system.log.sensory() == log.sensory(), "trajectory"


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("world", ["W_C", "W_R"])
def test_an_unanswering_world_leaves_the_brain_as_without_the_outlet(seed, world) -> None:
    quiet = run(seed, N_TEST, config="K4", world=world, respond=False)
    bare = run(seed, N_TEST, config="K4", world=world, outlet=False)
    assert brain_view(quiet) == brain_view(bare), "brain"
    assert quiet.log.activity() == bare.log.activity(), "activity"
    assert not any(r.kind == AS2B.CONSEQUENCE for r in quiet.world.reserved), "no consequence"


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("world", ["W_C", "W_R"])
@pytest.mark.parametrize("rule_c", ["A1", "A2"])
def test_the_exit_touches_the_brain_only_through_sensory_events(seed, world, rule_c) -> None:
    system = run(seed, N_TEST, config="K4", world=world, rule_c=rule_c)
    sensory = system.log.sensory()
    log = K4.AS1.AS1Log()
    passive, _ = K4.build_passive(seed, "K4", exogenous=sensory, log=log)
    K4.advance_to(passive, N_TEST)
    assert log.sensory() == sensory, "same sensory sequence"
    assert log.activity() == system.log.activity(), "activity"
    assert K4.unit_states(passive) == K4.unit_states(system.app), "units"
    assert passive.connections.export_state() == system.app.connections.export_state(), "connections"


# ---- 複製・Σ（後の ③ の道具の前提。ここでは AS2b の clone が K4 の系をそのまま写すことだけ） ----------

@pytest.mark.parametrize("seed", SEEDS)
def test_a_k4_clone_continues_exactly_like_the_original_and_shares_nothing(seed) -> None:
    original = run(seed, 400, config="K4", world="W_R")
    copy_ = K4.clone(original)
    assert K4.sigma_diff(K4.sigma(original), K4.sigma(copy_)) == [], "clone sigma"
    assert copy_.world is not original.world and copy_.decider is not original.decider, "no sharing"
    K4.advance_to(original.app, N_TEST)
    K4.advance_to(copy_.app, N_TEST)
    assert K4.sigma_diff(K4.sigma(original), K4.sigma(copy_)) == [], "same continuation"
    assert original.decider.records == copy_.decider.records, "layer A"
