"""実験 0045 の関門の道具（`gate.py`）と K4 の部品（`k4.py`）の契約テストのうち、seed を使わないもの。

脳を組み立てない・Pulse を進めない。ここで使う数（1・2・3・4 など）は、手で作った記録の札で、個体の seed ではない。
39000 番台の予約の範囲（本番・smoke・契約・関門・容量）は、どれも使わない。確かめるのは次だけ：
- 照合する五つのファイルのハッシュ、宣言の形の受け入れ、設計図の読み込み（脳は作らない）と閉ループの足し分、K4World の規則
- 有効性の検査 1〜11 が、手で作った整合する記録を通し、壊した記録をそれぞれの検査の名で止めること
- 評価（4 本すべて・q ＝ 10／50・過半 21／40・分母）と、公開する出力が allowed_outputs だけであること
- 承認の記録・checkout・共有の札（一時の bare の git を origin にする）・手元の札・封印・失敗の区分・資源の上限・終了の値
  （本体を走らせる部品は、手で作った記録を返す偽物に差し替える）

seed を使う契約テスト（`test_k4_gate_0045_seeds.py`、合成の seed 39301〜39399）は、範囲の照合と明示の技術の GO の後にだけ走らせる。
"""

import copy
import hashlib
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from collections import Counter
from fractions import Fraction
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments" / "0045_k4_forward_gate"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


G = _load("gate_0045_test", EXP / "gate.py")
K4 = _load("k4_0045_test", EXP / "k4.py")
DECL, DIGEST = G.load_declaration()
FIXED = G.load_fixed()
TEST_SEEDS = (1, 2)            # 手で作った記録の札（脳を作らない）


def test_decl() -> dict:
    """seed の範囲だけを札に替えた、テスト用の宣言の写し（ファイルのハッシュは本物のまま照合する）。"""
    d = copy.deepcopy(DECL)
    d["synthetic_seeds"] = {"first": TEST_SEEDS[0], "last": TEST_SEEDS[-1], "count": len(TEST_SEEDS)}
    return d


def test_fixed() -> dict:
    f = copy.deepcopy(FIXED)
    f["seeds_reserved"]["capacity_synthetic"]["gate"] = [3, 4]
    return f


test_decl.__test__ = False
test_fixed.__test__ = False


# ---- ハッシュ・宣言・設計図 -----------------------------------------------------------------

def test_the_five_checked_files_have_the_fixed_hashes_and_the_readme_records_them() -> None:
    found = G.check_files()
    assert found == {name: digest for name, (_rel, digest) in G.CHECKED_FILES.items()}
    assert DIGEST == G.DECLARATION_SHA256
    readme = (EXP / "README.md").read_text(encoding="utf-8")
    assert all(d in readme for _n, (_r, d) in G.CHECKED_FILES.items())
    assert DECL["fixed_before_gate"]["sha256"] == G.CHECKED_FILES["fixed_before_gate"][1]
    assert DECL["integrity"]["K3_manifest"]["sha256"] == G.CHECKED_FILES["K3_manifest"][1]
    assert DECL["basis"]["value_forms_from"]["sha256"] == G.CHECKED_FILES["declaration_0038"][1]


def test_a_changed_checked_file_stops_before_anything_runs(tmp_path) -> None:
    for rel in [r for r, _d in G.CHECKED_FILES.values()]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, tmp_path / rel)
    G.check_files(tmp_path)
    target = tmp_path / G.CHECKED_FILES["K3_manifest"][0]
    target.write_bytes(target.read_bytes() + b"\n")
    with pytest.raises(G.DeclarationMismatch):
        G.check_files(tmp_path)
    changed = json.loads((EXP / "gate_declaration.json").read_text(encoding="utf-8"))
    changed["evaluation"]["q"] = 0.1
    path = tmp_path / "decl.json"
    path.write_text(json.dumps(changed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with pytest.raises(G.DeclarationMismatch):
        G.load_declaration(path)


def test_the_tool_accepts_only_the_declared_form() -> None:
    G.check_supported(DECL)
    for mutate in (lambda d: d.update(version="0.1"),
                   lambda d: d["world"].update(delay_L=3),
                   lambda d: d["world"]["worlds"]["W_C"].update(consequence_receptor="receptor.x4"),
                   lambda d: d["bodies"]["per_individual"].pop(),
                   lambda d: d["bodies"].update(respond=False),
                   lambda d: d["roles"].update(stream="other-{seed}"),
                   lambda d: d["manifest"].update(plastic_edges=6)):
        d = copy.deepcopy(DECL)
        mutate(d)
        with pytest.raises(ValueError):
            G.check_supported(d)


def test_the_declared_schedule_and_seed_ranges_without_running() -> None:
    schedule = G.schedule_of(DECL, K4.AS2B)
    schedule.check(DECL["world"]["delay_L"])
    assert len(schedule.windows) == 50 and schedule.windows == tuple(G.declared_windows(DECL))
    assert schedule.last_outcome_pulse(DECL["world"]["delay_L"]) == DECL["bodies"]["pulses"] == 2072
    assert list(G.step_seeds("gate", DECL, FIXED)) == list(range(39401, 39441))
    assert list(G.step_seeds("capacity_check", DECL, FIXED)) == [39451, 39452]
    r = FIXED["seeds_reserved"]
    ranges = [r["main"], r["smoke_blind"], r["contract_synthetic"], r["gate_synthetic"],
              r["capacity_synthetic"]["gate"], r["capacity_synthetic"]["study"]]
    sets = [set(range(a, b + 1)) for a, b in ranges]
    assert all(not (sets[i] & sets[j]) for i in range(len(sets)) for j in range(i + 1, len(sets)))
    assert G.Limits.from_declaration(DECL) == G.Limits(2 * 1024 ** 3, 200 * 1000 ** 2, 1800)


def test_k3_closed_loop_manifest_is_the_as1_manifest_and_k4_appends_only_the_declared_parts() -> None:
    assert K4.manifest_raw("K3") == K4.AS1.as1_manifest_raw()
    k3 = K4.wiring_of_manifest(K4.expected_manifest("K3"))
    k4 = K4.wiring_of_manifest(K4.expected_manifest("K4"))
    assert k4[:9] == k3[:9]                                   # 前の 9 本は K3 と同じ順と値
    assert [r[0] for r in k4[9:16]] == ["receptor.x4.main->s4", "s1.main->s4", "s2.main->s4", "s3.main->s4",
                                         "s4.main->s1", "s4.main->s2", "s4.main->s3"]
    assert [r[0] for r in k4[16:]] == [f"s{k}.intent->effector.y1" for k in range(1, 5)]
    values = K4.brain_values_of_manifest(K4.expected_manifest("K4"))
    assert values["units"][:3] == K4.brain_values_of_manifest(K4.expected_manifest("K3"))["units"]
    assert values["plasticity"] == K4.brain_values_of_manifest(K4.expected_manifest("K3"))["plasticity"]
    assert G.structural_wiring_problems(k4, G._normalize(values)) == []
    passive = K4.wiring_of_manifest(K4.AS1.parse_neuroarchitecture(K4.manifest_raw("K4", closed_loop=False)))
    assert passive == k4[:16]


def test_the_k3_environment_is_the_as1_environment_and_k4_adds_only_receptor_x4() -> None:
    assert K4.environment_raw("K3", with_effector=True) == K4.AS1.environment_raw(with_effector=True)
    assert K4.environment_raw("K3", with_effector=False) == K4.AS1.environment_raw(with_effector=False)
    k4 = K4.environment_raw("K4", with_effector=True)
    assert sorted(k4["receptors"]) == [f"receptor.x{k}" for k in range(1, 5)]
    assert {k: v for k, v in k4.items() if k != "receptors"} == \
           {k: v for k, v in K4.AS1.environment_raw(with_effector=True).items() if k != "receptors"}


def test_structural_wiring_check_catches_each_change() -> None:
    wiring = K4.wiring_of_manifest(K4.expected_manifest("K4"))
    values = G._normalize(K4.brain_values_of_manifest(K4.expected_manifest("K4")))
    cases = []
    w = copy.deepcopy(wiring); w[12][4] = 0.004; cases.append((w, values))                 # 初めの値
    w = copy.deepcopy(wiring); w.pop(); cases.append((w, values))                            # intent が欠ける
    w = copy.deepcopy(wiring); w[0][4] = 0.5; cases.append((w, values))                      # Receptor の重み
    w = copy.deepcopy(wiring); w.append(["s1.main->s1", "s1", "main", "s1", 0.005, True]); cases.append((w, values))
    v = copy.deepcopy(values); v["units"] = v["units"][:3]; cases.append((wiring, v))
    for w, v in cases:
        assert G.structural_wiring_problems(w, v)


def test_roles_use_the_as2b_stream_and_fix_r_to_s4() -> None:
    for label in range(1, 7):
        base = K4.AS2B.assign_roles(label)
        roles = K4.assign_roles(label, "K4")
        assert (roles.cue, roles.source1, roles.source2, roles.result) == (base.cue, base.source1, base.source2, "s4")
        assert roles.consequence_receptor("W_C") == base.cue_receptor
        assert roles.consequence_receptor("W_R") == "receptor.x4"
        k3 = K4.assign_roles(label, "K3")
        assert k3.result is None
        with pytest.raises(ValueError):
            k3.consequence_receptor("W_R")


def _drive_world(world, calls):
    for kind, *args in calls:
        getattr(world, kind)(*args)
    return world.export_state()


@pytest.mark.parametrize("respond", [True, False])
@pytest.mark.parametrize("rule_c", ["A1", "A2"])
def test_k4world_reserves_only_for_action_c_at_the_destination_and_matches_as2bworld_in_w_c(rule_c, respond) -> None:
    cues = [41, 82]
    calls = [("drain", "receptor.x1", 41), ("receive_intent", 60, "d1", "s2", "A1"),
             ("receive_intent", 70, "d2", "s3", "A2"), ("drain", "receptor.x1", 61), ("drain", "receptor.x4", 61),
             ("drain", "receptor.x1", 71), ("drain", "receptor.x4", 71)]
    w_r = K4.K4World(cue_receptor="receptor.x1", consequence_receptor="receptor.x4", delay=2, rule_c=rule_c,
                     cues=cues, respond=respond)
    state = _drive_world(w_r, calls)
    consequences = [r for r in state["reserved"] if r[1] == "consequence"]
    if respond:
        expected_pulse = 61 if rule_c == "A1" else 71
        assert [(r[2], r[3]) for r in consequences] == [("receptor.x4", expected_pulse)]
        assert ["receptor.x4" in (r[1],) for r in state["realized"] if r[0] == expected_pulse] == [True]
    else:
        assert consequences == []
    assert all(r[2] == "receptor.x1" for r in state["reserved"] if r[1] == "cue")
    assert state["rule"]["consequence_receptor"] == "receptor.x4"
    # W_C：行き先が手がかりの Receptor なら、AS2bWorld と、Σ の一つの欄のほかは同じ
    calls_c = [c for c in calls if not (c[0] == "drain" and c[1] == "receptor.x4")]
    w_c = K4.K4World(cue_receptor="receptor.x1", consequence_receptor="receptor.x1", delay=2, rule_c=rule_c,
                     cues=cues, respond=respond)
    old = K4.AS2B.AS2bWorld(cue_receptor="receptor.x1", delay=2, rule_c=rule_c, cues=cues, respond=respond)
    a, b = _drive_world(w_c, calls_c), _drive_world(old, calls_c)
    assert K4.sigma_diff({"world": a}, {"world": b}) == [("world", "rule", "consequence_receptor")]


# ---- 手で作った記録（脳を作らない） ---------------------------------------------------------

ROLES = {"cue": "s1", "source1": "s2", "source2": "s3", "result": "s4", "cue_receptor": "receptor.x1",
         "result_receptor": "receptor.x4", "source1_action": "A1", "source2_action": "A2", "config": "K4"}
WIRING = K4.wiring_of_manifest(K4.expected_manifest("K4"))
VALUES = G._normalize(K4.brain_values_of_manifest(K4.expected_manifest("K4")))


def make_body(decl: dict, seed: int, world: str, rule_c: str, *, decided_every: int = 1, only: str | None = None):
    """整合する (報告の行, 記録) を手で作る。decided_every 窓ごとに決まった窓を置く（ほかは引き分け・発火なし）。"""
    L = decl["world"]["delay_L"]
    dest = "receptor.x1" if world == "W_C" else "receptor.x4"
    windows, cues = G.declared_windows(decl), G.declared_cues(decl)
    layer_a, intents = [], []
    for k, a, b in windows:
        if k % decided_every == 0:
            action = only or ("A1" if k % 2 else "A2")
            unit = "s2" if action == "A1" else "s3"
            d = a + 1
            layer_a.append({"window": k, "open": a, "close": b, "outcome": action, "decision_pulse": d,
                            "winner_unit": unit, "action": action, "emit_pulse": d + 1, "emitted": True})
            intents.append([d + 1, f"delta-{k}", unit, action])
        elif k % 2:
            layer_a.append({"window": k, "open": a, "close": b, "outcome": "tie", "decision_pulse": a + 3,
                            "winner_unit": None, "action": None, "emit_pulse": None, "emitted": False})
        else:
            layer_a.append({"window": k, "open": a, "close": b, "outcome": "none", "decision_pulse": None,
                            "winner_unit": None, "action": None, "emit_pulse": None, "emitted": False})
    reserved = [[i + 1, "cue", "receptor.x1", c, None] for i, c in enumerate(cues)]
    for p, did, _u, act in intents:
        if act == rule_c:
            reserved.append([len(reserved) + 1, "consequence", dest, p + L - 1, did])
    realized = [[r[3], r[2], [r[0]], 1] for r in sorted(reserved, key=lambda r: (r[3], r[0]))]
    events = sorted([[r[3], r[2]] for r in reserved])
    units = {u: {"activity": 0.1 * k, "dynamics": {"threshold": 0.5}} for k, u in enumerate(("s1", "s2", "s3", "s4"))}
    sigma0 = {"pulse": 0, "units": units, "connections": {}, "drives": [],
              "world": {"rule": {"cue_receptor": "receptor.x1", "delay": L, "rule_c": rule_c, "respond": True,
                                 "multiplicity": "per_reservation", "consequence_receptor": dest},
                        "pending": [[i + 1, "cue", "receptor.x1", c, None] for i, c in enumerate(cues)]},
              "exit": {"windows": [list(w) for w in windows]}}
    record = {"seed": seed, "world": world, "rule_c": rule_c, "roles": dict(ROLES), "consequence_receptor": dest,
              "pulse0": {"sigma": sigma0, "weights": {r[0]: r[4] for r in WIRING}, "wiring": copy.deepcopy(WIRING),
                         "brain_values": copy.deepcopy(VALUES)},
              "k3_birth_units": {u: units[u] for u in ("s1", "s2", "s3")},
              "layer_a": layer_a,
              "world_final": {"reserved": reserved, "realized": realized, "pending": [], "cancelled": [],
                              "intents": intents},
              "receptor_events": events, "log_intent_sources": [x[2] for x in intents],
              "audit": {"ok": True, "log_matches_world": True, "carried_over_windows": []},
              "reached_windows": len(windows), "final_pulse": decl["bodies"]["pulses"]}
    outcomes = [r["outcome"] for r in layer_a]
    row = {"windows": len(windows), "decided": outcomes.count("A1") + outcomes.count("A2"),
           "tie": outcomes.count("tie"), "none": outcomes.count("none"),
           "A1_occurred": "A1" in outcomes, "A2_occurred": "A2" in outcomes}
    return row, G._normalize(record)


def make_set(decl: dict, seeds=TEST_SEEDS, **kw):
    rows, records = [], []
    for seed in seeds:
        for b in decl["bodies"]["per_individual"]:
            row, record = make_body(decl, seed, b["world"], b["rule_c"], **kw)
            rows.append({"seed": seed, "world": b["world"], "rule_c": b["rule_c"], **row})
            records.append(record)
    return rows, records


def validity(rows, records, decl=None, **kw):
    decl = decl or test_decl()
    return G.check_validity(rows, records, decl, range(TEST_SEEDS[0], TEST_SEEDS[-1] + 1), K4,
                            expected_wiring=WIRING, expected_brain_values=VALUES, **kw)


def test_a_consistent_handmade_set_is_valid() -> None:
    rows, records = make_set(test_decl())
    result = validity(rows, records)
    assert result == {"valid": True, "failed_checks": [], "details": {}}


def _body(records, seed, world, rule_c):
    return next(r for r in records if (r["seed"], r["world"], r["rule_c"]) == (seed, world, rule_c))


MUTATIONS = {
    "V1_identity": lambda rows, recs: {"files_now": {"a": "1"}, "files_expected": {"a": "2"}},
    "V2_body_set": lambda rows, recs: (rows.append(dict(rows[0])), recs.append(copy.deepcopy(recs[0]))),
    "V3_same_birth_and_pulse0": lambda rows, recs: _body(recs, 1, "W_R", "A2")["pulse0"]["sigma"]["units"]["s4"]
        .update(activity=9.0),
    "V4_birth_prefix": lambda rows, recs: _body(recs, 2, "W_C", "A1")["k3_birth_units"]["s2"].update(activity=9.0),
    "V5_wiring_and_brain_values": lambda rows, recs: _body(recs, 1, "W_C", "A2")["pulse0"]["weights"]
        .update({"s1.main->s4": 0.004}),
    "V6_no_nonsource_intent": lambda rows, recs: _body(recs, 1, "W_C", "A1")["log_intent_sources"].append("s1"),
    "V7_receptor_events": lambda rows, recs: _body(recs, 2, "W_C", "A2")["receptor_events"].append([5, "receptor.x4"]),
    "V8_consequence_one_to_one": lambda rows, recs: next(r for r in _body(recs, 1, "W_R", "A1")["world_final"]["reserved"]
                                                       if r[1] == "consequence").__setitem__(3, 999),
    "V9_ct_e10": lambda rows, recs: _body(recs, 2, "W_R", "A1")["audit"].update(ok=False),
    "V10_windows_reached_and_closed": lambda rows, recs: rows[3].update(decided=rows[3]["decided"] + 1),
    "V11_nothing_pending_at_end": lambda rows, recs: _body(recs, 2, "W_R", "A2")["world_final"]["pending"]
        .append([999, "consequence", "receptor.x4", 2073, "x"]),
}


@pytest.mark.parametrize("check", list(MUTATIONS))
def test_each_broken_record_is_stopped_by_its_named_check(check) -> None:
    rows, records = make_set(test_decl())
    extra = MUTATIONS[check](rows, records)
    result = validity(rows, records, **(extra if isinstance(extra, dict) else {}))
    assert result["valid"] is False
    assert check in result["failed_checks"]
    assert set(result["failed_checks"]) <= set(G.CHECK_IDS)


@pytest.mark.parametrize("mutation", ["missing_body", "seed_out_of_range", "swapped_order", "w_r_destination_is_cue",
                                      "x4_event_in_w_c", "event_at_source_receptor", "consequence_for_other_action",
                                      "missing_cue_reservation", "intent_from_the_result_unit", "carried_over",
                                      "final_pulse", "unreached_window", "malformed_record"])
def test_more_broken_records_make_the_attempt_invalid(mutation) -> None:
    decl = test_decl()
    rows, records = make_set(decl)
    if mutation == "missing_body":
        del rows[2], records[2]
    elif mutation == "seed_out_of_range":
        rows[0]["seed"] = records[0]["seed"] = 3
    elif mutation == "swapped_order":
        rows[0], rows[1] = rows[1], rows[0]
    elif mutation == "w_r_destination_is_cue":
        _body(records, 1, "W_R", "A1")["consequence_receptor"] = "receptor.x1"
    elif mutation == "x4_event_in_w_c":
        _body(records, 1, "W_C", "A1")["receptor_events"].append([3, "receptor.x4"])
    elif mutation == "event_at_source_receptor":
        _body(records, 1, "W_R", "A1")["receptor_events"].append([3, "receptor.x2"])
    elif mutation == "consequence_for_other_action":
        rec = _body(records, 2, "W_C", "A1")
        other = next(x for x in rec["world_final"]["intents"] if x[3] == "A2")
        rec["world_final"]["reserved"].append([500, "consequence", "receptor.x1", other[0] + 1, other[1]])
    elif mutation == "missing_cue_reservation":
        _body(records, 1, "W_C", "A2")["world_final"]["reserved"].pop(0)
    elif mutation == "intent_from_the_result_unit":
        _body(records, 2, "W_R", "A2")["world_final"]["intents"][0][2] = "s4"
    elif mutation == "carried_over":
        _body(records, 1, "W_C", "A1")["audit"]["carried_over_windows"] = [50]
    elif mutation == "final_pulse":
        _body(records, 1, "W_C", "A1")["final_pulse"] = 2071
    elif mutation == "unreached_window":
        rec = _body(records, 2, "W_C", "A1")
        rec["layer_a"].pop()
        rec["reached_windows"] = 49
    elif mutation == "malformed_record":
        del _body(records, 2, "W_R", "A2")["world_final"]["reserved"]
    assert validity(rows, records)["valid"] is False


# ---- 評価と公開する出力 -------------------------------------------------------------------------

def _rows(decl, feasible_seeds, seeds=TEST_SEEDS, decided=10):
    rows = []
    for seed in seeds:
        for b in decl["bodies"]["per_individual"]:
            ok = seed in feasible_seeds
            rows.append({"seed": seed, "world": b["world"], "rule_c": b["rule_c"], "windows": 50,
                         "decided": decided if ok else 9, "tie": 0, "none": 50 - (decided if ok else 9),
                         "A1_occurred": True, "A2_occurred": True})
    return rows


def test_q_is_ten_of_fifty_and_all_four_bodies_must_be_feasible() -> None:
    q = Fraction(str(DECL["evaluation"]["q"]))
    base = {"windows": 50, "A1_occurred": True, "A2_occurred": True}
    assert G.body_feasible({**base, "decided": 10}, q) and not G.body_feasible({**base, "decided": 9}, q)
    assert not G.body_feasible({**base, "decided": 50, "A2_occurred": False}, q)
    decl = test_decl()
    rows = _rows(decl, {1, 2})
    assert G.evaluate(rows, decl, TEST_SEEDS)["feasible_individuals"] == 2
    rows[5]["A1_occurred"] = False                                 # seed 2 の 1 本だけ
    assert G.evaluate(rows, decl, TEST_SEEDS)["feasible_individuals"] == 1
    assert G.evaluate(rows[:-1], decl, TEST_SEEDS)["feasible_individuals"] == 1      # 本体が欠けた個体は数えない


@pytest.mark.parametrize(("feasible", "expected"), [(20, False), (21, True)])
def test_pass_needs_a_strict_majority_of_the_forty_with_the_declared_denominator(feasible, expected) -> None:
    seeds = range(1, 41)
    rows = _rows(DECL, set(range(1, feasible + 1)), seeds=seeds)
    ev = G.evaluate(rows, DECL, seeds)
    assert (ev["pass"], ev["individuals"], ev["feasible_individuals"]) == (expected, 40, feasible)
    assert ev["short_counts"] == {"decided_below_q": 4 * (40 - feasible), "A1_absent": 0, "A2_absent": 0}


def test_public_report_holds_only_the_allowed_outputs() -> None:
    ev = {"individuals": 40, "feasible_individuals": 23, "pass": True,
          "short_counts": {"decided_below_q": 3, "A1_absent": 1, "A2_absent": 0}}
    done = G.public_report("gate", DIGEST, "completed", evaluation=ev)
    assert set(done) == {"declaration_sha256", "step", "status", "pass", "feasible_individuals", "short_counts"}
    invalid = G.public_report("gate", DIGEST, "invalid", failed_checks=["V9_ct_e10", "V2_body_set", "x"])
    assert invalid["failed_checks"] == ["V2_body_set", "V9_ct_e10"]
    failed = G.public_report("gate", DIGEST, "failed", category="exception")
    assert set(failed) == {"declaration_sha256", "step", "status", "category"}
    with pytest.raises(ValueError):
        G.public_report("gate", DIGEST, "failed", category="Traceback ...")
    cap = G.public_report("capacity_check", DIGEST, "completed", evaluation=ev,
                          resources={"peak_rss_bytes": 1, "wall_seconds": 2.0, "sealed_bytes": 3, "per_body": [1]})
    assert set(cap) == {"declaration_sha256", "step", "status", "peak_rss_bytes", "wall_seconds", "sealed_bytes"}
    assert set(G.public_report("capacity_check", DIGEST, "invalid")) == {"declaration_sha256", "step", "status"}


# ---- 承認・checkout・札・封印・失敗（一時の git を origin にする。本体は偽物） ----------------------

def _git(repo: Path, *args, check=True):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    res = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env, check=False)
    if check and res.returncode != 0:
        raise AssertionError(res.stderr)
    return res.stdout.strip()


def _approval(step: str, repo: Path, *, seed_range, **override) -> dict:
    data = {"step": step, "go": "https://github.com/ushinonaruki/anima-ll/pull/0#test",
            "declaration_sha256": DIGEST,
            "checked_files": {n: d for n, (_r, d) in G.CHECKED_FILES.items()},
            "tool_files": G.tool_file_hashes(repo), "environment": G.current_environment(),
            "seeds": [seed_range[0], seed_range[-1]],
            "seed_recheck": {"range": [seed_range[0], seed_range[-1]], "result": "no_overlap"}}
    data.update(override)
    return data


@pytest.fixture
def repo(tmp_path):
    """本物の照合の対象と道具のファイルを写した作業木と、origin の bare の git（ネットワークを使わない）。"""
    origin = tmp_path / "origin.git"
    work = tmp_path / "work"
    _git(tmp_path, "init", "--quiet", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "init", "--quiet", "-b", "main", str(work))
    for rel in [r for r, _d in G.CHECKED_FILES.values()] + list(G.TOOL_FILES):
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, work / rel)
    _git(work, "add", "-A")
    _git(work, "commit", "--quiet", "-m", "base")
    _git(work, "remote", "add", "origin", str(origin))
    _git(work, "push", "--quiet", "origin", "main")
    _git(work, "branch", "--quiet", "--set-upstream-to=origin/main")
    return {"origin": origin, "work": work, "tmp": tmp_path}


def _commit_approval(work: Path, step: str, data: dict) -> None:
    path = work / G.APPROVALS_REL / f"{step}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    _git(work, "add", "-A")
    _git(work, "commit", "--quiet", "-m", f"approve {step}")
    _git(work, "push", "--quiet", "origin", "main")


class FakeClock:
    def __init__(self, step: float = 0.0):
        self.t, self.step = 0.0, step

    def __call__(self) -> float:
        self.t += self.step
        return self.t


def _ctx(work: Path, *, body=None, rss=lambda: 1, clock=None, use_alarm=False):
    decl = test_decl()

    def fake_body(k4, d, seed, world, rule_c, k3_units):
        return make_body(d, seed, world, rule_c)

    return G.Context(git=G.Git(work), attempts_dir=work / "experiments/0045_k4_forward_gate/attempts", root=work,
                     load_k4=lambda: K4, run_body=body or fake_body, k3_birth_units=lambda k4, d, seed: None,
                     peak_rss=rss, clock=clock or FakeClock(), use_alarm=use_alarm), decl


def _ready(repo, step="gate"):
    work = repo["work"]
    if step == "gate":
        _commit_approval(work, "capacity_check", _approval("capacity_check", work, seed_range=[3, 4]))
        rel = Path("experiments/0045_k4_forward_gate/attempts") / G.attempt_name("capacity_check", DIGEST, "completed")
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_text("{}\n", encoding="utf-8")
        _commit_approval(work, "gate", _approval("gate", work, seed_range=list(TEST_SEEDS)))
    else:
        _commit_approval(work, "capacity_check", _approval("capacity_check", work, seed_range=[3, 4]))
    return work


def test_a_complete_gate_run_publishes_only_allowed_outputs_and_seals_the_rest(repo) -> None:
    work = _ready(repo)
    ctx, decl = _ctx(work)
    out = repo["tmp"] / "out"
    public = G.run_step("gate", decl, test_fixed(), DIGEST, out, ctx)
    assert public == {"declaration_sha256": DIGEST, "step": "gate", "status": "completed", "pass": True,
                      "feasible_individuals": 2, "short_counts": {"decided_below_q": 0, "A1_absent": 0, "A2_absent": 0}}
    assert json.loads((out / "public_report.json").read_text(encoding="utf-8")) == public
    sealed = out / "sealed"
    assert stat.S_IMODE(sealed.stat().st_mode) == 0o700
    files = sorted(p.name for p in sealed.iterdir())
    assert len(files) == 9 and "sealed_report.json" in files
    assert all(stat.S_IMODE((sealed / f).stat().st_mode) == 0o400 for f in files)
    attempt = json.loads((ctx.attempts_dir / G.attempt_name("gate", DIGEST, "completed")).read_text(encoding="utf-8"))
    assert attempt["public"] == public and attempt["shared_attempt_commit"]
    assert set(attempt) == {"declaration_sha256", "step", "status", "recorded_at", "public", "sealed_sha256",
                            "shared_attempt_commit"}
    remote = _git(repo["origin"], "ls-tree", "--name-only", G.claim_ref("gate", DIGEST))
    assert remote.split() == ["attempt.completed.json", "claim.json"]


def test_a_second_run_is_refused_with_another_out_or_from_another_checkout(repo) -> None:
    work = _ready(repo)
    ctx, decl = _ctx(work)
    G.run_step("gate", decl, test_fixed(), DIGEST, repo["tmp"] / "out1", ctx)
    with pytest.raises(G.AttemptRefused):
        G.run_step("gate", decl, test_fixed(), DIGEST, repo["tmp"] / "out2", ctx)
    other = repo["tmp"] / "other"                     # 別の計算機・別の checkout に当たる
    _git(repo["tmp"], "clone", "--quiet", str(repo["origin"]), str(other))
    ctx2, _ = _ctx(other)
    with pytest.raises(G.AttemptRefused):
        G.run_step("gate", decl, test_fixed(), DIGEST, repo["tmp"] / "out3", ctx2)
    assert not (ctx2.attempts_dir / G.claim_name("gate", DIGEST)).exists()


def test_a_race_after_the_preflight_is_lost_at_the_shared_claim_without_touching_any_body(repo, monkeypatch) -> None:
    work = _ready(repo)
    other = repo["tmp"] / "other"
    _git(repo["tmp"], "clone", "--quiet", str(repo["origin"]), str(other))
    ctx, decl = _ctx(work)
    G.run_step("gate", decl, test_fixed(), DIGEST, repo["tmp"] / "out1", ctx)
    touched = []
    ctx2, _ = _ctx(other, body=lambda *a: touched.append(a))
    monkeypatch.setattr(G.Git, "remote_ref_exists", lambda self, ref: False)     # 点検の後に札が置かれた場合
    with pytest.raises(G.AttemptRefused):
        G.run_step("gate", decl, test_fixed(), DIGEST, repo["tmp"] / "out2", ctx2)
    assert touched == [] and not (ctx2.attempts_dir / G.claim_name("gate", DIGEST)).exists()


@pytest.mark.parametrize("problem", ["no_approval", "environment", "tool_files", "seeds", "seed_recheck", "go",
                                     "no_capacity_completed", "head_not_main", "dirty_tree", "out_inside_repo",
                                     "old_out"])
def test_runs_are_refused_before_any_claim_when_approval_or_checkout_does_not_match(repo, problem) -> None:
    work = repo["work"]
    out = repo["tmp"] / "out"
    if problem == "no_approval":
        pass
    elif problem == "no_capacity_completed":
        _commit_approval(work, "gate", _approval("gate", work, seed_range=list(TEST_SEEDS)))
    elif problem in ("environment", "tool_files", "seeds", "seed_recheck", "go"):
        _ready(repo)
        override = {"environment": {"environment": {**G.current_environment(), "python": "0.0.0"}},
                    "tool_files": {"tool_files": {**G.tool_file_hashes(work), G.TOOL_FILES[0]: "0" * 64}},
                    "seeds": {"seeds": [1, 3]},
                    "seed_recheck": {"seed_recheck": {"range": [1, 2], "result": "overlap"}},
                    "go": {"go": "later"}}[problem]
        _commit_approval(work, "gate", _approval("gate", work, seed_range=list(TEST_SEEDS), **override))
    else:
        _ready(repo)
        if problem == "head_not_main":
            (work / "x.txt").write_text("x", encoding="utf-8")
            _git(work, "add", "-A")
            _git(work, "commit", "--quiet", "-m", "local only")
        elif problem == "dirty_tree":
            (work / "x.txt").write_text("x", encoding="utf-8")
        elif problem == "out_inside_repo":
            out = work / "results"
        elif problem == "old_out":
            out.mkdir()
            (out / "old.json").write_text("{}", encoding="utf-8")
    touched = []
    ctx, decl = _ctx(work, body=lambda *a: touched.append(a))
    with pytest.raises(G.AttemptRefused):
        G.run_step("gate", decl, test_fixed(), DIGEST, out, ctx)
    assert touched == []
    assert not (ctx.attempts_dir / G.claim_name("gate", DIGEST)).exists()
    assert _git(repo["origin"], "ls-remote", ".", G.claim_ref("gate", DIGEST), check=False) == ""


def test_a_failure_mid_run_publishes_only_the_category_and_seals_the_technical_record(repo, capsys) -> None:
    work = _ready(repo)
    calls = []

    def body(k4, d, seed, world, rule_c, k3_units):
        calls.append(seed)
        if len(calls) == 3:
            raise KeyError("a value 0.123 that must not be shown")
        return make_body(d, seed, world, rule_c)

    ctx, decl = _ctx(work, body=body)
    out = repo["tmp"] / "out"
    with pytest.raises(G.AttemptFailed) as info:
        G.run_step("gate", decl, test_fixed(), DIGEST, out, ctx)
    assert info.value.category == "exception" and "0.123" not in str(info.value)
    attempt = json.loads((ctx.attempts_dir / G.attempt_name("gate", DIGEST, "failed")).read_text(encoding="utf-8"))
    assert attempt["public"] == {"declaration_sha256": DIGEST, "step": "gate", "status": "failed",
                                 "category": "exception"}
    assert "0.123" not in json.dumps(attempt) and "finished" not in json.dumps(attempt)
    technical = json.loads((out / "sealed" / "technical_failure.json").read_text(encoding="utf-8"))
    assert technical["finished_bodies"] == 2 and "0.123" in technical["error"]
    assert not (out / "public_report.json").exists()
    with pytest.raises(G.AttemptRefused):                       # 失敗の後も走らない（札が残る）
        G.run_step("gate", decl, test_fixed(), DIGEST, repo["tmp"] / "out2", ctx)


def test_main_prints_only_the_public_report_or_the_failure_category(repo, capsys, monkeypatch) -> None:
    work = _ready(repo)

    def body(k4, d, seed, world, rule_c, k3_units):
        raise ValueError("secret 0.456")

    ctx, decl = _ctx(work, body=body)
    monkeypatch.setattr(G, "load_fixed", lambda path=None: test_fixed())
    monkeypatch.setattr(G, "load_declaration", lambda path=None, expected=None: (decl, DIGEST))
    code = G.main(["--step", "gate", "--execute", "--out", str(repo["tmp"] / "o")], ctx=ctx)
    captured = capsys.readouterr()
    assert code == G.EXIT_FAILED
    assert json.loads(captured.out) == {"status": "failed", "category": "exception"}
    assert "0.456" not in captured.out + captured.err and "Traceback" not in captured.err


@pytest.mark.parametrize("kind", ["rss", "clock", "alarm"])
def test_resource_limits_stop_the_run_as_a_resource_limit_failure(repo, kind) -> None:
    work = _ready(repo)
    if kind == "rss":
        ctx, decl = _ctx(work, rss=lambda: 3 * 1024 ** 3)
    elif kind == "clock":
        ctx, decl = _ctx(work, clock=FakeClock(step=600.0))
    else:
        def slow(k4, d, seed, world, rule_c, k3_units):
            time.sleep(0.5)
            return make_body(d, seed, world, rule_c)
        ctx, decl = _ctx(work, body=slow, use_alarm=True)
        decl["resource_limits"]["wall_time_minutes"] = 0.002          # 0.12 秒
    with pytest.raises(G.AttemptFailed) as info:
        G.run_step("gate", decl, test_fixed(), DIGEST, repo["tmp"] / "out", ctx)
    assert info.value.category == "resource_limit"
    attempt = json.loads((ctx.attempts_dir / G.attempt_name("gate", DIGEST, "failed")).read_text(encoding="utf-8"))
    assert attempt["public"]["category"] == "resource_limit"


def test_an_invalid_run_names_only_the_failed_checks(repo) -> None:
    work = _ready(repo)

    def body(k4, d, seed, world, rule_c, k3_units):
        row, record = make_body(d, seed, world, rule_c)
        if (seed, world, rule_c) == (2, "W_R", "A1"):
            record["audit"]["ok"] = False
        return row, record

    ctx, decl = _ctx(work, body=body)
    public = G.run_step("gate", decl, test_fixed(), DIGEST, repo["tmp"] / "out", ctx)
    assert public == {"declaration_sha256": DIGEST, "step": "gate", "status": "invalid", "failed_checks": ["V9_ct_e10"]}
    assert (ctx.attempts_dir / G.attempt_name("gate", DIGEST, "invalid")).exists()


def test_the_capacity_check_publishes_only_resources_and_has_its_own_claim(repo) -> None:
    work = _ready(repo, step="capacity_check")
    ctx, decl = _ctx(work, rss=lambda: 123456)
    public = G.run_step("capacity_check", decl, test_fixed(), DIGEST, repo["tmp"] / "cap", ctx)
    assert set(public) == {"declaration_sha256", "step", "status", "peak_rss_bytes", "wall_seconds", "sealed_bytes"}
    assert public["status"] == "completed" and public["peak_rss_bytes"] == 123456
    assert (ctx.attempts_dir / G.claim_name("capacity_check", DIGEST)).exists()
    assert not (ctx.attempts_dir / G.claim_name("gate", DIGEST)).exists()
    with pytest.raises(G.AttemptRefused):                       # 容量の確かめも一度だけ
        G.run_step("capacity_check", decl, test_fixed(), DIGEST, repo["tmp"] / "cap2", ctx)


def test_without_execute_nothing_runs_or_is_claimed(repo, capsys) -> None:
    ctx, _ = _ctx(repo["work"])
    assert G.main(["--step", "gate", "--out", str(repo["tmp"] / "o")], ctx=ctx) == G.EXIT_DONE
    assert "走らせない" in capsys.readouterr().out
    assert not ctx.attempts_dir.exists()


# ---- seed を使う契約テストのモジュールの形 -----------------------------------------------------

def test_the_seed_module_is_gated_value_free_and_uses_only_the_contract_range() -> None:
    path = ROOT / "tests" / "integration" / "test_k4_gate_0045_seeds.py"
    text = path.read_text(encoding="utf-8")
    assert text.startswith('"""PYTEST_DONT_REWRITE')
    assert "ANIMA_0045_CONTRACT_SEEDS" in text and "pytestmark" in text
    numbers = {int(n) for n in re.findall(r"\b39\d{3}\b", text)}
    assert numbers and numbers <= set(range(39301, 39400))
    assert not any(str(n) in text for n in (39001, 39200, 39201, 39401, 39440, 39451, 39453, 39460))


def test_a_failing_assert_under_the_seed_module_mechanism_prints_no_evaluated_value(tmp_path) -> None:
    """仕組みの確かめ（0042 と同じ形）：PYTEST_DONT_REWRITE を先頭に置いたモジュールで assert が失敗しても、評価した値は出力に
    出ない。置かないモジュールでは出る（確かめが空でない）。リポジトリの pytest の設定で走らせる。seed は使わない。"""
    body = ("def test_hidden():\n"
            "    secret = sum(range(7)) / 17\n"
            "    assert secret == 1, 'label'\n")
    shown = repr(sum(range(7)) / 17)
    out = {}
    for name, doc in (("test_hidden_quiet.py", '"""PYTEST_DONT_REWRITE\n\nx\n"""\n\n'), ("test_hidden_loud.py", "")):
        f = tmp_path / name
        f.write_text(doc + body, encoding="utf-8")
        proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", str(ROOT),
                               "-c", str(ROOT / "pyproject.toml"), str(f)], capture_output=True, text=True, cwd=ROOT)
        out[name] = (proc.returncode, proc.stdout + proc.stderr)
    quiet, loud = out["test_hidden_quiet.py"], out["test_hidden_loud.py"]
    assert quiet[0] == 1 and "AssertionError" in quiet[1] and shown not in quiet[1]
    assert loud[0] == 1 and shown in loud[1]
