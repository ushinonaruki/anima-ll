"""実験 0045 の関門の道具（`gate.py`・`run_contract_seeds.py`）と K4 の部品（`k4.py`）の契約テストのうち、脳を組み立てないもの。

脳（Birth State・Pulse）を組み立てない・進めない。39000 番台の予約の範囲（本番・smoke・契約・関門・容量）は、どれも走らせない。
- 手で作った記録に付けた数（1・2・3・4）は記録の札で、個体を走らせる seed ではない
- 役の期待値（expected_roles・assign_roles）は、名前で分けた乱数の流れ `as2b-roles-{seed}` を引くが、脳の Birth State も Pulse も
  動かさない（脳を使わないテスト。seed を使わないこととは区別して書く）
- 走らせる段のテストは、一時の bare の git を origin にし、正本の照合（GitHub の API）だけを差し替える。本体を走らせる部品は、
  手で作った記録を返す偽物に差し替え、worker は実際に fork して見張る（資源の上限・失敗・中断・通信の途絶を、故障を入れて確かめる）

seed を使う契約テスト（`test_k4_gate_0045_seeds.py`、合成の seed 39301〜39399）は、範囲の照合と明示の技術の GO の後にだけ、
`run_contract_seeds.py` で走らせる。
"""

import copy
import importlib.util
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import time
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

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
R = _load("run_contract_seeds_0045_test", EXP / "run_contract_seeds.py")
DECL, DIGEST = G.load_declaration()
FIXED = G.load_fixed()
LABELS = (1, 2)                # 手で作った記録の札（脳を作らない）
CAP_LABELS = (3, 4)


def make_test_decl(**limits) -> dict:
    """seed の範囲だけを札に替えた、テスト用の宣言の写し（ファイルのハッシュは本物のまま照合する）。"""
    d = copy.deepcopy(DECL)
    d["synthetic_seeds"] = {"first": LABELS[0], "last": LABELS[-1], "count": len(LABELS)}
    d["resource_limits"].update(limits)
    return d


def make_test_fixed() -> dict:
    f = copy.deepcopy(FIXED)
    f["seeds_reserved"]["capacity_synthetic"]["gate"] = list(CAP_LABELS)
    return f


# ---- ハッシュ・宣言・設計図 -----------------------------------------------------------------

def test_the_five_checked_files_have_the_fixed_hashes_and_the_readme_records_them() -> None:
    assert G.check_files() == {name: digest for name, (_rel, digest) in G.CHECKED_FILES.items()}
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


def test_the_declared_schedule_seed_ranges_and_limits_without_running() -> None:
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
    limits = G.Limits.from_declaration(DECL)
    assert (limits.rss_per_process, limits.rss_total, limits.disk_bytes, limits.wall_seconds) == \
           (2 * 1024 ** 3, 4 * 1024 ** 3, 200 * 1000 ** 2, 1800.0)
    assert limits.finalize_seconds == 120


def test_k3_closed_loop_manifest_is_the_as1_manifest_and_k4_appends_only_the_declared_parts() -> None:
    assert K4.manifest_raw("K3") == K4.AS1.as1_manifest_raw()
    k3 = K4.wiring_of_manifest(K4.expected_manifest("K3"))
    k4 = K4.wiring_of_manifest(K4.expected_manifest("K4"))
    assert k4[:9] == k3[:9]
    assert [r[0] for r in k4[9:16]] == ["receptor.x4.main->s4", "s1.main->s4", "s2.main->s4", "s3.main->s4",
                                         "s4.main->s1", "s4.main->s2", "s4.main->s3"]
    assert [r[0] for r in k4[16:]] == [f"s{k}.intent->effector.y1" for k in range(1, 5)]
    values = K4.brain_values_of_manifest(K4.expected_manifest("K4"))
    k3_values = K4.brain_values_of_manifest(K4.expected_manifest("K3"))
    assert values["units"][:3] == k3_values["units"] and values["plasticity"] == k3_values["plasticity"]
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
    w = copy.deepcopy(wiring); w[12][4] = 0.004; cases.append((w, values))
    w = copy.deepcopy(wiring); w.pop(); cases.append((w, values))
    w = copy.deepcopy(wiring); w[0][4] = 0.5; cases.append((w, values))
    w = copy.deepcopy(wiring); w.append(["s1.main->s1", "s1", "main", "s1", 0.005, True]); cases.append((w, values))
    v = copy.deepcopy(values); v["units"] = v["units"][:3]; cases.append((wiring, v))
    for w, v in cases:
        assert G.structural_wiring_problems(w, v)


@pytest.mark.parametrize("wrapped", [False, True])
def test_connection_weights_reads_all_twenty_projections_with_or_without_the_intervention_wrapper(wrapped) -> None:
    """実物と同じ部品（ConnectionStore と InterventionConnections）で、固定と可塑の全 20 投射を読む。脳は組み立てない。"""
    manifest = K4.expected_manifest("K4")
    from anima_ll.neuroarchitecture.connections import ConnectionStore
    store = ConnectionStore(manifest)
    conns = K4.AS1.InterventionConnections(store, manifest) if wrapped else store
    weights = K4.connection_weights(SimpleNamespace(connections=conns), manifest)
    assert weights == {r[0]: r[4] for r in K4.wiring_of_manifest(manifest)} and len(weights) == 20
    if wrapped:
        assert conns.last_inner is None and conns.last_returned is None       # 読み出しで包みの観察を変えない


def test_roles_use_the_as2b_stream_and_fix_r_to_s4() -> None:
    """名前で分けた役の乱数の流れだけを引く（脳を使わないテスト）。"""
    for label in range(1, 7):
        base = K4.AS2B.assign_roles(label)
        roles = K4.assign_roles(label, "K4")
        assert (roles.cue, roles.source1, roles.source2, roles.result) == (base.cue, base.source1, base.source2, "s4")
        assert roles.as_dict() == G.expected_roles(label)
        assert roles.consequence_receptor("W_C") == base.cue_receptor and roles.consequence_receptor("W_R") == "receptor.x4"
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
    else:
        assert consequences == []
    assert all(r[2] == "receptor.x1" for r in state["reserved"] if r[1] == "cue")
    assert state["rule"]["consequence_receptor"] == "receptor.x4"
    calls_c = [c for c in calls if not (c[0] == "drain" and c[1] == "receptor.x4")]
    w_c = K4.K4World(cue_receptor="receptor.x1", consequence_receptor="receptor.x1", delay=2, rule_c=rule_c,
                     cues=cues, respond=respond)
    old = K4.AS2B.AS2bWorld(cue_receptor="receptor.x1", delay=2, rule_c=rule_c, cues=cues, respond=respond)
    assert K4.sigma_diff({"world": _drive_world(w_c, calls_c)}, {"world": _drive_world(old, calls_c)}) == \
           [("world", "rule", "consequence_receptor")]


@pytest.mark.parametrize("world", ["W_C", "W_R"])
def test_a_fixed_intent_travels_effector_world_receptor_to_the_declared_destination(world) -> None:
    """帰還の経路の正常性を、固定の意図で確かめる（自然な本体に結果が起きるかは、道具の合否にしない）。脳は組み立てない。"""
    import asyncio
    from anima_ll.domain.model.delta import DeltaKind, StateDelta
    dest = "receptor.x1" if world == "W_C" else "receptor.x4"
    w = K4.K4World(cue_receptor="receptor.x1", consequence_receptor=dest, delay=2, rule_c="A2", cues=[41])
    effector = K4.AS2B.AS2bEffector("effector.y1", w)
    receptors = {r: K4.AS1.WorldReceptor(r, w) for r in ("receptor.x1", "receptor.x2", "receptor.x3", "receptor.x4")}

    def delta(pulse, did, src, action):
        return StateDelta(delta_id=did, source_id=src, output_port="intent", target_id="effector.y1",
                          created_pulse=pulse, kind=DeltaKind.INTENT, payload=action, parent_delta_ids=(),
                          origin_snapshot_id=None, origin_task_id=None, expires_after_pulse=pulse + 10)

    events = []
    for pulse in range(1, 80):
        if pulse == 50:
            asyncio.run(effector.execute(delta(50, "d-a2", "s3", "A2")))
            asyncio.run(effector.execute(delta(50, "d-a1", "s2", "A1")))
        for rid, rec in receptors.items():
            events += [(pulse, rid) for _ in rec.drain(pulse)]
    assert effector.received == ["d-a2", "d-a1"]
    assert sorted(events) == sorted([(41, "receptor.x1"), (51, dest)])       # A2 だけに、意図の Pulse ＋ L − 1 に


# ---- 手で作った記録（脳を作らない） ---------------------------------------------------------

WIRING = K4.wiring_of_manifest(K4.expected_manifest("K4"))
VALUES = G._normalize(K4.brain_values_of_manifest(K4.expected_manifest("K4")))


def make_body(decl: dict, seed: int, world: str, rule_c: str, *, decided_every: int = 1, pad: int = 0):
    """整合する (報告の行, 記録) を手で作る。役は役の流れの期待値。pad は記録の大きさを足す（資源のテスト用）。"""
    L = decl["world"]["delay_L"]
    roles = G.expected_roles(seed)
    src_of = {"A1": roles["source1"], "A2": roles["source2"]}
    dest = roles["cue_receptor"] if world == "W_C" else "receptor.x4"
    windows, cues = G.declared_windows(decl), G.declared_cues(decl)
    layer_a, intents = [], []
    for k, a, b in windows:
        if k % decided_every == 0:
            action = "A1" if k % 2 else "A2"
            d = a + 1
            layer_a.append({"window": k, "open": a, "close": b, "outcome": action, "decision_pulse": d,
                            "winner_unit": src_of[action], "action": action, "emit_pulse": d + 1, "emitted": True})
            intents.append([d + 1, f"delta-{k}", src_of[action], action])
        elif k % 2:
            layer_a.append({"window": k, "open": a, "close": b, "outcome": "tie", "decision_pulse": a + 3,
                            "winner_unit": None, "action": None, "emit_pulse": None, "emitted": False})
        else:
            layer_a.append({"window": k, "open": a, "close": b, "outcome": "none", "decision_pulse": None,
                            "winner_unit": None, "action": None, "emit_pulse": None, "emitted": False})
    cue_rows = [[i + 1, "cue", roles["cue_receptor"], c, None] for i, c in enumerate(cues)]
    reserved = copy.deepcopy(cue_rows)
    for p, did, _u, act in intents:
        if act == rule_c:
            reserved.append([len(reserved) + 1, "consequence", dest, p + L - 1, did])
    realized = [[r[3], r[2], [r[0]], 1] for r in sorted(reserved, key=lambda r: (r[3], r[0]))]
    units = {u: {"activity": 0.1 * k, "dynamics": {"threshold": 0.5}} for k, u in enumerate(("s1", "s2", "s3", "s4"))}
    sigma0 = {"pulse": 0, "clock": 0.0, "units": units, "connections": {}, "drives": [], "deltas": [], "issuer": {},
              "runtime": {}, "interventions": {"active": [], "frozen": {}},
              "world": {"rule": {"cue_receptor": roles["cue_receptor"], "delay": L, "rule_c": rule_c, "respond": True,
                                 "multiplicity": "per_reservation", "consequence_receptor": dest},
                        "pending": copy.deepcopy(cue_rows), "cancelled": [], "reserved": copy.deepcopy(cue_rows),
                        "intents": [], "realized": [], "last_drained": {}, "next_rid": len(cues)},
              "exit": {"windows": [list(w) for w in windows], "records": [], "cursor": 0, "pending": None,
                       "reports_pulse": None, "reports": {},
                       "action_of": {roles["source1"]: "A1", roles["source2"]: "A2"}}}
    record = {"seed": seed, "world": world, "rule_c": rule_c, "roles": roles, "consequence_receptor": dest,
              "pulse0": {"sigma": sigma0, "weights": {r[0]: r[4] for r in WIRING}, "wiring": copy.deepcopy(WIRING),
                         "brain_values": copy.deepcopy(VALUES)},
              "k3_birth_units": {u: units[u] for u in ("s1", "s2", "s3")},
              "layer_a": layer_a,
              "world_final": {"reserved": reserved, "realized": realized, "pending": [], "cancelled": [],
                              "intents": intents},
              "receptor_events": sorted([[r[3], r[2]] for r in reserved]),
              "log_intents": [[p, src, act, did] for p, did, src, act in intents],
              "audit": {"ok": True, "log_matches_world": True, "carried_over_windows": []},
              "reached_windows": len(windows), "final_pulse": decl["bodies"]["pulses"], "pad": "x" * pad}
    outcomes = [r["outcome"] for r in layer_a]
    row = {"windows": len(windows), "decided": outcomes.count("A1") + outcomes.count("A2"),
           "tie": outcomes.count("tie"), "none": outcomes.count("none"),
           "A1_occurred": "A1" in outcomes, "A2_occurred": "A2" in outcomes}
    return row, G._normalize(record)


def make_set(decl: dict, seeds=LABELS):
    rows, records = [], []
    for seed in seeds:
        for b in decl["bodies"]["per_individual"]:
            row, record = make_body(decl, seed, b["world"], b["rule_c"])
            rows.append({"seed": seed, "world": b["world"], "rule_c": b["rule_c"], **row})
            records.append(record)
    return rows, records


def validity(rows, records, decl=None, **kw):
    decl = decl or make_test_decl()
    return G.check_validity(rows, records, decl, range(LABELS[0], LABELS[-1] + 1), K4,
                            expected_wiring=WIRING, expected_brain_values=VALUES, **kw)


def test_a_consistent_handmade_set_is_valid_in_any_order() -> None:
    rows, records = make_set(make_test_decl())
    assert validity(rows, records) == {"valid": True, "failed_checks": [], "details": {}}
    assert validity(rows[::-1], records[3:] + records[:3])["valid"] is True       # 順に依らない（鍵で対応）


def _body(records, seed, world, rule_c):
    return next(r for r in records if (r["seed"], r["world"], r["rule_c"]) == (seed, world, rule_c))


def _all(records, fn):
    for r in records:
        fn(r)


MUTATIONS = {
    "V1_identity": lambda rows, recs: {"identity_problems": ["changed"]},
    "V2_body_set": lambda rows, recs: (rows.append(dict(rows[0])), recs.append(copy.deepcopy(recs[0]))),
    "V3_same_birth_and_pulse0": lambda rows, recs: _body(recs, 1, "W_R", "A2")["pulse0"]["sigma"]["units"]["s4"]
        .update(activity=9.0),
    "V4_birth_prefix": lambda rows, recs: _body(recs, 2, "W_C", "A1")["k3_birth_units"]["s2"].update(activity=9.0),
    "V5_wiring_and_brain_values": lambda rows, recs: _body(recs, 1, "W_C", "A2")["pulse0"]["weights"]
        .update({"receptor.x4.main->s4": 0.5}),
    "V6_no_nonsource_intent": lambda rows, recs: _body(recs, 1, "W_C", "A1")["log_intents"][0].__setitem__(1, "s4"),
    "V7_receptor_events": lambda rows, recs: _body(recs, 2, "W_C", "A2")["receptor_events"].append([5, "receptor.x4"]),
    "V8_consequence_one_to_one": lambda rows, recs: next(r for r in _body(recs, 1, "W_R", "A1")["world_final"]["reserved"]
                                                       if r[1] == "consequence").__setitem__(3, 999),
    "V9_ct_e10": lambda rows, recs: _body(recs, 2, "W_R", "A1")["log_intents"].pop(),
    "V10_windows_reached_and_closed": lambda rows, recs: rows[3].update(decided=rows[3]["decided"] + 1),
    "V11_nothing_pending_at_end": lambda rows, recs: _body(recs, 2, "W_R", "A2")["world_final"]["pending"]
        .append([999, "consequence", "receptor.x4", 2073, "x"]),
}


@pytest.mark.parametrize("check", list(MUTATIONS))
def test_each_broken_record_is_stopped_by_its_named_check(check) -> None:
    rows, records = make_set(make_test_decl())
    extra = MUTATIONS[check](rows, records)
    result = validity(rows, records, **(extra if isinstance(extra, dict) else {}))
    assert result["valid"] is False and check in result["failed_checks"]
    assert set(result["failed_checks"]) <= set(G.CHECK_IDS)


SAME_ERROR_IN_ALL_BODIES = {   # 全本体に同じ誤りがあっても通らない（4 本の相互の比べだけに頼らない）
    "roles_swapped": lambda r: r.update(roles={**r["roles"], "source1": r["roles"]["source2"],
                                               "source2": r["roles"]["source1"]}),
    "schedule_in_exit": lambda r: r["pulse0"]["sigma"]["exit"]["windows"].pop(),
    "respond_false": lambda r: r["pulse0"]["sigma"]["world"]["rule"].update(respond=False),
    "intervention_declared": lambda r: r["pulse0"]["sigma"]["interventions"]["active"].append(["FREEZE", [], "advance"]),
    "nonzero_pulse": lambda r: r["pulse0"]["sigma"].update(pulse=1),
    "weights_all_changed": lambda r: r["pulse0"]["weights"].update({"s1.main->s2": 0.006}),
    "audit_missing_log_check": lambda r: r["audit"].update(log_matches_world=None),
    "duplicate_delta_ids": lambda r: r["world_final"]["intents"][1].__setitem__(1, r["world_final"]["intents"][0][1]),
    "pending_key_missing": lambda r: r["world_final"].pop("pending"),
    "carried_key_missing": lambda r: r["audit"].pop("carried_over_windows"),
    "duplicate_reservation_id": lambda r: r["world_final"]["reserved"][1].__setitem__(0, 1),
    "exit_pending_at_pulse0": lambda r: r["pulse0"]["sigma"]["exit"].update(
        pending={"unit": r["roles"]["source1"], "action": "A1", "pulse": 1, "record": 0}),
    "exit_cursor_at_pulse0": lambda r: r["pulse0"]["sigma"]["exit"].update(cursor=1),
    "exit_reports_at_pulse0": lambda r: r["pulse0"]["sigma"]["exit"].update(reports_pulse=0,
                                                                            reports={r["roles"]["source1"]: True}),
    "exit_record_at_pulse0": lambda r: r["pulse0"]["sigma"]["exit"]["records"].append({"window": 1}),
    "cue_origin": lambda r: [row.__setitem__(4, "delta-x") for key in ("pending", "reserved")
                             for row in r["pulse0"]["sigma"]["world"][key][:1]],
    "cue_kind": lambda r: [row.__setitem__(1, "exogenous") for key in ("pending", "reserved")
                           for row in r["pulse0"]["sigma"]["world"][key][:1]],
    "next_rid_at_pulse0": lambda r: r["pulse0"]["sigma"]["world"].update(next_rid=0),
    "drained_at_pulse0": lambda r: r["pulse0"]["sigma"]["world"].update(last_drained={"receptor.x4": 0}),
    "extra_world_key": lambda r: r["pulse0"]["sigma"]["world"].update(extra=[]),
    "missing_exit_key": lambda r: r["pulse0"]["sigma"]["exit"].pop("reports"),
}


@pytest.mark.parametrize("mutation", list(SAME_ERROR_IN_ALL_BODIES))
def test_the_same_error_in_every_body_is_still_invalid(mutation) -> None:
    rows, records = make_set(make_test_decl())
    _all(records, SAME_ERROR_IN_ALL_BODIES[mutation])
    assert validity(rows, records)["valid"] is False


@pytest.mark.parametrize("mutation", ["missing_body", "seed_out_of_range", "w_r_destination_is_cue", "x4_event_in_w_c",
                                      "event_at_source_receptor", "consequence_for_other_action",
                                      "missing_cue_reservation", "intent_from_the_result_unit", "carried_over",
                                      "final_pulse", "unreached_window", "malformed_record", "log_order"])
def test_more_broken_records_make_the_attempt_invalid(mutation) -> None:
    rows, records = make_set(make_test_decl())
    if mutation == "missing_body":
        del rows[2], records[2]
    elif mutation == "seed_out_of_range":
        rows[0]["seed"] = records[0]["seed"] = 3
    elif mutation == "w_r_destination_is_cue":
        rec = _body(records, 1, "W_R", "A1")
        rec["consequence_receptor"] = rec["roles"]["cue_receptor"]
    elif mutation == "x4_event_in_w_c":
        _body(records, 1, "W_C", "A1")["receptor_events"].append([3, "receptor.x4"])
    elif mutation == "event_at_source_receptor":
        rec = _body(records, 1, "W_R", "A1")
        rec["receptor_events"].append([3, f"receptor.x{rec['roles']['source1'][1:]}"])
    elif mutation == "consequence_for_other_action":
        rec = _body(records, 2, "W_C", "A1")
        other = next(x for x in rec["world_final"]["intents"] if x[3] == "A2")
        rec["world_final"]["reserved"].append([500, "consequence", rec["consequence_receptor"], other[0] + 1, other[1]])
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
    elif mutation == "log_order":
        rec = _body(records, 1, "W_R", "A2")
        rec["receptor_events"] = rec["receptor_events"][::-1]
    assert validity(rows, records)["valid"] is False


# ---- 評価と公開する出力 -------------------------------------------------------------------------

def _rows(decl, feasible_seeds, seeds=LABELS, decided=10):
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
    decl = make_test_decl()
    rows = _rows(decl, {1, 2})
    assert G.evaluate(rows, decl, LABELS)["feasible_individuals"] == 2
    rows[5]["A1_occurred"] = False
    assert G.evaluate(rows, decl, LABELS)["feasible_individuals"] == 1
    assert G.evaluate(rows[:-1], decl, LABELS)["feasible_individuals"] == 1


@pytest.mark.parametrize(("feasible", "expected"), [(20, False), (21, True)])
def test_pass_needs_a_strict_majority_of_the_forty_with_the_declared_denominator(feasible, expected) -> None:
    seeds = range(1, 41)
    ev = G.evaluate(_rows(DECL, set(range(1, feasible + 1)), seeds=seeds), DECL, seeds)
    assert (ev["pass"], ev["individuals"], ev["feasible_individuals"]) == (expected, 40, feasible)
    assert ev["short_counts"] == {"decided_below_q": 4 * (40 - feasible), "A1_absent": 0, "A2_absent": 0}


def test_public_report_holds_only_the_allowed_outputs() -> None:
    ev = {"individuals": 40, "feasible_individuals": 23, "pass": True,
          "short_counts": {"decided_below_q": 3, "A1_absent": 1, "A2_absent": 0}}
    done = G.public_report("gate", DIGEST, "completed", evaluation=ev)
    assert set(done) == {"declaration_sha256", "step", "status", "pass", "feasible_individuals", "short_counts"}
    assert G.public_report("gate", DIGEST, "invalid", failed_checks=["V9_ct_e10", "V2_body_set", "x"])["failed_checks"] \
        == ["V2_body_set", "V9_ct_e10"]
    assert set(G.public_report("gate", DIGEST, "failed", category="exception")) == \
           {"declaration_sha256", "step", "status", "category"}
    with pytest.raises(ValueError):
        G.public_report("gate", DIGEST, "failed", category="Traceback ...")
    with pytest.raises(ValueError):
        G.public_report("gate", DIGEST, "unconfirmed")
    res = {"peak_rss_bytes": 1, "peak_rss_bytes_total": 2, "wall_seconds": 2.0, "sealed_bytes": 3, "rows": [1]}
    cap = G.public_report("capacity_check", DIGEST, "completed", evaluation=ev, resources=res)
    assert set(cap) == {"declaration_sha256", "step", "status", "peak_rss_bytes", "peak_rss_bytes_total",
                        "wall_seconds", "sealed_bytes"}
    assert set(G.public_report("capacity_check", DIGEST, "invalid")) == {"declaration_sha256", "step", "status"}


# ---- 正本・承認・札・worker・失敗（一時の bare の git を origin にする。本体は偽物） ----------------

def _git(repo: Path, *args, check=True):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    res = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env, check=False)
    if check and res.returncode != 0:
        raise AssertionError(res.stderr)
    return res.stdout.strip()


GO = "https://github.com/ushinonaruki/anima-ll/pull/999#pullrequestreview-123"


@pytest.fixture
def repo(tmp_path):
    """照合の対象と道具のファイルを写した作業木（src は実物への symlink）と、origin の bare の git（ネットワークなし）。"""
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    _git(tmp_path, "init", "--quiet", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "init", "--quiet", "-b", "main", str(work))
    for rel in [r for r, _d in G.CHECKED_FILES.values()] + list(G.TOOL_FILES):
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, work / rel)
    (work / "src").symlink_to(ROOT / "src")
    _git(work, "add", "-A")
    _git(work, "commit", "--quiet", "-m", "base")
    _git(work, "remote", "add", "origin", str(origin))
    _git(work, "push", "--quiet", "origin", "main")
    _git(work, "branch", "--quiet", "--set-upstream-to=origin/main")
    return {"origin": origin, "work": work, "tmp": tmp_path, "measurement": _git(work, "rev-parse", "HEAD")}


def _approval(repo, step: str, labels, **override) -> dict:
    work = repo["work"]
    data = {"step": step, "declaration_id": G.DECLARATION_ID, "declaration_sha256": DIGEST, "go": GO,
            "measurement_commit": repo["measurement"],
            "checked_files": {n: d for n, (_r, d) in G.CHECKED_FILES.items()},
            "tool_files": G.tool_file_hashes(work), "environment": G.current_environment(),
            "seeds": [labels[0], labels[-1]],
            "seed_recheck": {"use": step, "range": [labels[0], labels[-1]], "result": "no_overlap",
                             "checked_at_commit": repo["measurement"], "method": "scan_seed_mentions",
                             "known_non_seed_mentions": [],
                             "scopes": {s: "照合した（テスト）" for s in G.SEED_RECHECK_SCOPES}}}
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
    _commit(repo["work"], {f"{G.APPROVALS_REL}/{step}.json": json.dumps(data, ensure_ascii=False, indent=1) + "\n"},
            f"approve {step}")


def _fake_body(k4, d, seed, world, rule_c, k3_units):
    return make_body(d, seed, world, rule_c)


def _ctx(work: Path, *, body=_fake_body, scan=lambda git, a, b: [], poll_hook=None, **kw):
    """本番の supervisor は新しいプロセスなので、RUSAGE_CHILDREN はその git と worker だけを数える。テストのプロセスは、
    ほかのテストの子（大きな worker を含む）の最大 RSS をためているので、既定ではそれを 0 とする（worker の最大 RSS は wait4
    で直接に測る）。子の最大 RSS を数えることは、別のテストで偽の値を入れて確かめる。"""
    kw.setdefault("children_peak", lambda: 0)
    return G.Context(git=G.Git(work), root=work, attempts_dir=work / G.ATTEMPTS_REL, canonical=lambda git: None,
                     seed_scan=scan, load_k4=lambda root: K4, run_body=body,
                     k3_birth_units=lambda k4, d, seed: make_body(d, seed, "W_C", "A1")[1]["k3_birth_units"],
                     poll_hook=poll_hook, **kw)


def _run(repo, step="gate", decl=None, out="out", **ctx_kw):
    return G.run_step(step, decl or make_test_decl(), make_test_fixed(), DIGEST, repo["tmp"] / out,
                      _ctx(repo["work"], **ctx_kw))


def _ready(repo, step="gate"):
    """容量の確かめの承認 → 容量の確かめ（偽の本体）→ その記録を main へ → 関門の承認（関門のとき）。"""
    _commit_approval(repo, "capacity_check", _approval(repo, "capacity_check", CAP_LABELS))
    if step == "capacity_check":
        return
    outcome = _run(repo, "capacity_check", out="cap")
    assert outcome.status == "completed"
    _git(repo["work"], "add", "-A")
    _git(repo["work"], "commit", "--quiet", "-m", "record capacity")
    _git(repo["work"], "push", "--quiet", "origin", "main")
    _commit_approval(repo, "gate", _approval(repo, "gate", LABELS))


def test_a_complete_gate_run_confirms_the_outcome_on_the_shared_claim_before_publishing(repo) -> None:
    _ready(repo)
    outcome = _run(repo)
    assert outcome.status == "completed" and outcome.exit_code == G.EXIT_DONE
    assert outcome.public == {"declaration_sha256": DIGEST, "step": "gate", "status": "completed", "pass": True,
                              "feasible_individuals": 2,
                              "short_counts": {"decided_below_q": 0, "A1_absent": 0, "A2_absent": 0}}
    out = repo["tmp"] / "out"
    assert json.loads((out / "public_report.json").read_text(encoding="utf-8")) == outcome.public
    sealed = out / "sealed"
    assert stat.S_IMODE(sealed.stat().st_mode) == 0o700
    names = sorted(p.name for p in sealed.iterdir())
    assert len([n for n in names if n.startswith("body_")]) == 8 and "worker_result.json" in names
    assert "worker_output.log" in names and all(stat.S_IMODE((sealed / n).stat().st_mode) == 0o400 for n in names)
    attempts = repo["work"] / G.ATTEMPTS_REL
    record = json.loads((attempts / G.attempt_name("gate", DIGEST, "completed")).read_text(encoding="utf-8"))
    ref = G.claim_ref("gate", DIGEST)
    assert record["shared_attempt_commit"] == _git(repo["origin"], "rev-parse", ref)
    assert _git(repo["origin"], "ls-tree", "--name-only", ref).split() == ["attempt.completed.json", "claim.json"]
    claim = json.loads(_git(repo["origin"], "show", f"{ref}:claim.json"))
    assert not {"host", "checkout", "out_dir", "pid"} & set(claim)
    assert claim["measurement_commit"] == repo["measurement"] and claim["go"] == GO


def test_a_second_run_is_refused_with_another_out_from_another_checkout_or_after_the_ref_is_deleted(repo) -> None:
    _ready(repo)
    _run(repo, out="out1")
    with pytest.raises(G.AttemptRefused):
        _run(repo, out="out2")
    other = repo["tmp"] / "other"
    _git(repo["tmp"], "clone", "--quiet", str(repo["origin"]), str(other))
    with pytest.raises(G.AttemptRefused):
        G.run_step("gate", make_test_decl(), make_test_fixed(), DIGEST, repo["tmp"] / "out3", _ctx(other))
    _git(repo["work"], "add", "-A")                             # 結末を main に記録した後で、正本の札を消しても走らない
    _git(repo["work"], "commit", "--quiet", "-m", "record gate")
    _git(repo["work"], "push", "--quiet", "origin", "main")
    _git(repo["origin"], "update-ref", "-d", G.claim_ref("gate", DIGEST))
    with pytest.raises(G.AttemptRefused):
        _run(repo, out="out4")


def test_create_only_claims_reject_an_existing_ref_even_with_the_same_commit(repo) -> None:
    git = G.Git(repo["work"])
    head = git.head()
    commit = git.commit_files({"claim.json": b"{}\n"}, head, "c")
    ref = G.claim_ref("gate", "0" * 64)
    assert git.push_create(commit, ref) == "created"
    assert git.push_create(commit, ref) == "rejected"          # 同じ commit でも、既にあれば作らない（git は何もしない "="）
    other = git.commit_files({"claim.json": b"{\"x\": 1}\n"}, head, "d")
    assert git.push_create(other, ref) == "rejected"           # 違う commit なら [rejected] (stale info)
    child = git.commit_files({"a.json": b"{}\n"}, commit, "e")
    assert git.push_update(child, ref, other) is False         # 期待した値と違えば進めない
    assert git.push_update(child, ref, commit) is True
    assert git.remote_refs(G.CLAIM_REF_PREFIX) == {ref: child}


def test_a_race_after_the_preflight_is_lost_at_the_shared_claim_without_touching_any_body(repo, monkeypatch) -> None:
    _ready(repo)
    other = repo["tmp"] / "other"
    _git(repo["tmp"], "clone", "--quiet", str(repo["origin"]), str(other))
    _run(repo, out="out1")
    touched = []
    original = G.Git.remote_refs
    monkeypatch.setattr(G.Git, "remote_refs",                                   # 点検の後に関門の札が置かれた場合
                        lambda self, prefix: {k: v for k, v in original(self, prefix).items() if "/gate/" not in k})
    with pytest.raises(G.AttemptRefused):
        G.run_step("gate", make_test_decl(), make_test_fixed(), DIGEST, repo["tmp"] / "out2",
                   _ctx(other, body=lambda *a: touched.append(a)))
    assert touched == [] and not (other / G.ATTEMPTS_REL / G.claim_name("gate", DIGEST)).exists()


REFUSALS = ["no_approval", "go_generic", "go_other_repo", "measurement_not_ancestor", "unrelated_change_after_approval",
            "tool_files", "environment", "seeds", "seed_recheck_use", "unknown_seed_mention", "capacity_record_empty",
            "capacity_record_altered", "capacity_ref_mismatch", "capacity_other_outcome", "head_not_main",
            "dirty_tree", "out_inside_repo", "old_out", "declaration_id", "seed_recheck_scopes",
            "capacity_claim_altered", "capacity_resource_bool", "capacity_resource_nan", "capacity_parent_mismatch",
            "capacity_approval_changed_since", "capacity_final_check_missing", "capacity_final_check_below_public",
            "same_step_other_digest_ref", "same_step_old_form_ref",
            "same_step_other_digest_record", "stray_ignored_code"]


@pytest.mark.parametrize("problem", REFUSALS)
def test_runs_are_refused_before_any_claim_when_the_canonical_records_do_not_match(repo, problem) -> None:
    work = repo["work"]
    scan = lambda git, a, b: []                                   # noqa: E731
    out = "out"
    if problem != "no_approval":
        _ready(repo)
    attempts = f"{G.ATTEMPTS_REL}/"
    cap_record = attempts + G.attempt_name("capacity_check", DIGEST, "completed")
    overrides = {"go_generic": {"go": "https://github.com/ushinonaruki/anima-ll"},
                 "go_other_repo": {"go": "https://github.com/someone/else/pull/1#pullrequestreview-1"},
                 "measurement_not_ancestor": {"measurement_commit": "f" * 40},
                 "tool_files": {"tool_files": {**G.tool_file_hashes(work), G.TOOL_FILES[0]: "0" * 64}},
                 "environment": {"environment": {**G.current_environment(), "python": "0.0.0"}},
                 "seeds": {"seeds": [1, 3]},
                 "seed_recheck_use": {"seed_recheck": {"use": "capacity_check", "range": [1, 2], "result": "no_overlap",
                                                       "checked_at_commit": "x", "known_non_seed_mentions": []}},
                 "declaration_id": {"declaration_id": "other"},
                 "seed_recheck_scopes": {"seed_recheck": {**_approval(repo, "gate", LABELS)["seed_recheck"],
                                                          "scopes": {"branch_tips": "x"}}}}
    cap_claim = attempts + G.claim_name("capacity_check", DIGEST)
    if problem in overrides:
        _commit_approval(repo, "gate", _approval(repo, "gate", LABELS, **overrides[problem]))
    elif problem == "unrelated_change_after_approval":
        _commit(work, {"docs/unrelated.md": "x\n"}, "unrelated")
    elif problem == "unknown_seed_mention":
        scan = lambda git, a, b: [("experiments/0099/plan.json", 1)]       # noqa: E731
    elif problem == "capacity_record_empty":
        (work / cap_record).chmod(0o644)
        _commit(work, {cap_record: "{}\n"}, "empty capacity record")
    elif problem == "capacity_record_altered":
        data = json.loads((work / cap_record).read_text(encoding="utf-8"))
        data["public"]["sealed_bytes"] = 10 ** 12
        (work / cap_record).chmod(0o644)
        _commit(work, {cap_record: json.dumps(data) + "\n"}, "altered capacity record")
    elif problem == "capacity_ref_mismatch":
        _git(repo["origin"], "update-ref", G.claim_ref("capacity_check", DIGEST), repo["measurement"])
    elif problem == "capacity_claim_altered":
        data = json.loads((work / cap_claim).read_text(encoding="utf-8"))
        data["go"] = GO + "0"
        (work / cap_claim).chmod(0o644)
        _commit(work, {cap_claim: json.dumps(data) + "\n"}, "altered capacity claim")
    elif problem in ("capacity_resource_bool", "capacity_resource_nan"):
        data = json.loads((work / cap_record).read_text(encoding="utf-8"))
        data["public"]["wall_seconds"] = True if problem == "capacity_resource_bool" else float("nan")
        (work / cap_record).chmod(0o644)
        _commit(work, {cap_record: json.dumps(data) + "\n"}, "capacity record with a non-number")
    elif problem == "capacity_parent_mismatch":                     # 同じ木の結末を、札でない親に付け替える
        ref = G.claim_ref("capacity_check", DIGEST)
        shared = _git(repo["origin"], "rev-parse", ref)
        tree = _git(repo["origin"], "rev-parse", f"{shared}^{{tree}}")
        forged = _git(repo["origin"], "commit-tree", tree, "-p", repo["measurement"], "-m", "forged")
        _git(repo["origin"], "update-ref", ref, forged)
        data = json.loads((work / cap_record).read_text(encoding="utf-8"))
        data["shared_attempt_commit"] = forged
        (work / cap_record).chmod(0o644)
        _commit(work, {cap_record: json.dumps(data) + "\n"}, "forged capacity outcome")
    elif problem in ("capacity_final_check_missing", "capacity_final_check_below_public"):
        data = json.loads((work / cap_record).read_text(encoding="utf-8"))
        if problem == "capacity_final_check_missing":
            data.pop("final_check")
        else:
            data["final_check"]["wall_seconds"] = data["public"]["wall_seconds"] / 2
        (work / cap_record).chmod(0o644)
        _commit(work, {cap_record: json.dumps(data) + "\n"}, "capacity final check altered")
    elif problem == "capacity_approval_changed_since":              # 走らせた後に容量の承認の記録を書き換えた
        _commit_approval(repo, "capacity_check", _approval(repo, "capacity_check", CAP_LABELS, go=GO + "1"))
    elif problem == "same_step_other_digest_ref":
        _git(repo["origin"], "update-ref", G.claim_ref("gate", "e" * 64), repo["measurement"])
    elif problem == "same_step_old_form_ref":
        _git(repo["origin"], "update-ref", "refs/heads/claims/0045-k4-forward-gate/gate", repo["measurement"])
    elif problem == "same_step_other_digest_record":
        _commit(work, {attempts + G.attempt_name("gate", "e" * 64, "failed"): "{}\n"}, "other digest outcome")
    elif problem == "stray_ignored_code":
        (work / "experiments" / "as2b_choice" / "shadow.pyc").write_bytes(b"\0")      # ignored（*.pyc）だが拒む
    elif problem == "capacity_other_outcome":
        _commit(work, {attempts + G.attempt_name("capacity_check", DIGEST, "failed"): "{}\n"}, "other outcome")
    elif problem == "head_not_main":
        (work / "x.txt").write_text("x", encoding="utf-8")
        _git(work, "add", "-A")
        _git(work, "commit", "--quiet", "-m", "local only")
    elif problem == "dirty_tree":
        (work / "x.txt").write_text("x", encoding="utf-8")
    elif problem == "out_inside_repo":
        out = str(work / "results")
    elif problem == "old_out":
        (repo["tmp"] / "out").mkdir()
        (repo["tmp"] / "out" / "old.json").write_text("{}", encoding="utf-8")
    touched = []
    with pytest.raises(G.AttemptRefused):
        _run(repo, out=out, body=lambda *a: touched.append(a), scan=scan)
    assert touched == []
    assert not (work / G.ATTEMPTS_REL / G.claim_name("gate", DIGEST)).exists()
    assert _git(repo["origin"], "ls-remote", ".", G.claim_ref("gate", DIGEST), check=False) == ""


def test_the_real_canonical_check_refuses_a_non_canonical_origin(repo) -> None:
    with pytest.raises(G.AttemptRefused):
        G.canonical_check(G.Git(repo["work"]))


def test_the_seed_scan_finds_mentions_on_every_branch(repo) -> None:
    work = repo["work"]
    _git(work, "checkout", "--quiet", "-b", "side")
    _commit(work, {"experiments/x/plan.json": '{"seeds": [39401, 39412]}\n', "notes.md": "39999 39440\n"}, "side")
    _git(work, "push", "--quiet", "origin", "side")
    found = G.scan_seed_mentions(G.Git(work), 39401, 39440)
    side = [("experiments/x/plan.json", 39401), ("experiments/x/plan.json", 39412), ("notes.md", 39440)]
    design = sorted(x for x in found if x[0].startswith(G.EXP_REL + "/"))     # 宣言・固定の設計の範囲の表記
    assert sorted(found) == sorted(side + design) and {p for p, _n in design} == \
           {G.CHECKED_FILES["declaration"][0], G.CHECKED_FILES["fixed_before_gate"][0]}
    known = [{"path": p, "numbers": [n for q, n in design if q == p], "reason": "範囲の表記"} for p in {p for p, _ in design}]
    recheck = {"known_non_seed_mentions": known + [{"path": "notes.md", "numbers": [39440], "reason": "a note"}]}
    assert G.check_seed_mentions(found, recheck) == side[:2]
    assert G.check_seed_mentions(found, {"known_non_seed_mentions": [{"path": "notes.md", "numbers": [39440]}]})


def test_the_capacity_check_publishes_only_resources_and_does_not_evaluate(repo) -> None:
    _ready(repo, "capacity_check")
    outcome = _run(repo, "capacity_check", out="cap")
    assert outcome.status == "completed"
    assert set(outcome.public) == {"declaration_sha256", "step", "status", "peak_rss_bytes", "peak_rss_bytes_total",
                                   "wall_seconds", "sealed_bytes"}
    sealed_result = json.loads((repo["tmp"] / "cap" / "sealed" / "worker_result.json").read_text(encoding="utf-8"))
    assert sealed_result["evaluation"] is None and sealed_result["status"] == "valid"
    with pytest.raises(G.AttemptRefused):
        _run(repo, "capacity_check", out="cap2")


def test_an_invalid_run_names_only_the_failed_checks(repo) -> None:
    _ready(repo)

    def body(k4, d, seed, world, rule_c, k3_units):
        row, record = make_body(d, seed, world, rule_c)
        if (seed, world, rule_c) == (2, "W_R", "A1"):
            record["log_intents"].pop()
        return row, record

    outcome = _run(repo, body=body)
    assert (outcome.status, outcome.exit_code) == ("invalid", G.EXIT_INVALID)
    assert outcome.public == {"declaration_sha256": DIGEST, "step": "gate", "status": "invalid",
                              "failed_checks": ["V9_ct_e10"]}


def test_a_worker_exception_publishes_only_the_category_and_seals_the_rest(repo, capsys) -> None:
    _ready(repo)
    calls = []

    def body(k4, d, seed, world, rule_c, k3_units):
        calls.append(seed)
        print("progress 0.777 leaked?")
        if len(calls) == 3:
            raise KeyError("a value 0.123 that must not be shown")
        return make_body(d, seed, world, rule_c)

    outcome = _run(repo, body=body)
    captured = capsys.readouterr()
    assert (outcome.status, outcome.public) == ("failed", {"declaration_sha256": DIGEST, "step": "gate",
                                                           "status": "failed", "category": "exception"})
    record = (repo["work"] / G.ATTEMPTS_REL / G.attempt_name("gate", DIGEST, "failed")).read_text(encoding="utf-8")
    assert "0.123" not in record + captured.out + captured.err and "0.777" not in captured.out + captured.err
    sealed = repo["tmp"] / "out" / "sealed"
    assert "0.123" in (sealed / "worker_failure.json").read_text(encoding="utf-8")
    assert "0.777" in (sealed / "worker_output.log").read_text(encoding="utf-8")
    assert not (repo["tmp"] / "out" / "public_report.json").exists()
    with pytest.raises(G.AttemptRefused):
        _run(repo, out="out2")


def _rss_now() -> int:
    return max(G._status_kib(os.getpid(), "VmHWM"), G._status_kib(os.getpid(), "VmRSS")) * 1024


def _small_memory_decl() -> dict:
    per = (_rss_now() + 150 * 1024 ** 2) / 1024 ** 3
    return make_test_decl(memory_per_process_gib=per, memory_total_all_processes_gib=2 * per)


@pytest.mark.parametrize("kind", ["rss", "rss_spike_at_the_end", "child_process", "disk", "deadline"])
def test_resource_limits_stop_the_run_as_a_resource_limit_failure(repo, kind) -> None:
    _ready(repo)
    decl = make_test_decl()
    calls = []
    big = _rss_now() + 300 * 1024 ** 2

    def body(k4, d, seed, world, rule_c, k3_units):
        calls.append(1)
        if kind == "rss" and len(calls) == 2:
            hold = b"x" * (300 * 1024 ** 2)               # 書き込んで常駐させる
            time.sleep(2)
            del hold
        if kind == "rss_spike_at_the_end" and len(calls) == 8:
            spike = b"x" * (300 * 1024 ** 2)              # 見張りの間に消えても、wait4 の最大 RSS で見つかる
            del spike
        if kind == "child_process" and len(calls) == 1:
            size = big
            subprocess.run([sys.executable, "-c", f"x = b'x' * {size}; import time; time.sleep(3)"], check=False)
        if kind == "deadline" and len(calls) == 1:
            time.sleep(10)
        return make_body(d, seed, world, rule_c, pad=300_000 if kind == "disk" else 0)

    if kind in ("rss", "rss_spike_at_the_end", "child_process"):
        decl = _small_memory_decl()
    elif kind == "disk":
        decl = make_test_decl(disk_mb=1)
    else:
        decl = make_test_decl(wall_time_minutes=0.05)
    outcome = _run(repo, decl=decl, body=body)
    assert (outcome.status, outcome.public["category"]) == ("failed", "resource_limit")
    assert not (repo["tmp"] / "out" / "public_report.json").exists()
    sealed = repo["tmp"] / "out" / "sealed"
    failure = json.loads((sealed / "supervisor_failure.json").read_text(encoding="utf-8"))
    mon = failure["monitor"]
    if kind in ("rss", "child_process"):
        assert mon["status"] == "killed_limit" and "RSS" in mon["reason"]
    elif kind == "rss_spike_at_the_end":                   # 見張りが見落としても、終わりの最大 RSS で完走にしない
        assert failure["at_worker_end"]["peak_rss_bytes"] > G.Limits.from_declaration(decl).rss_per_process
    elif kind == "disk":
        assert mon["exit_code"] == 3 and json.loads((sealed / "worker_failure.json").read_text(
            encoding="utf-8"))["category"] == "resource_limit"
    else:
        assert mon["status"] == "killed_limit" and mon["reason"] == "時間"


def test_an_interrupt_after_the_claim_ends_as_a_recorded_failure_without_a_traceback(repo, capsys) -> None:
    _ready(repo)

    def interrupt():
        raise KeyboardInterrupt

    outcome = _run(repo, poll_hook=interrupt)
    assert (outcome.status, outcome.public["category"]) == ("failed", "exception")
    assert "Traceback" not in capsys.readouterr().err
    assert (repo["work"] / G.ATTEMPTS_REL / G.attempt_name("gate", DIGEST, "failed")).exists()


def test_a_lost_connection_after_the_claim_ends_unconfirmed_without_publishing_and_is_not_rerun(repo) -> None:
    _ready(repo)
    origin, hidden = repo["origin"], repo["tmp"] / "origin-hidden.git"

    def cut():
        if origin.exists():
            origin.rename(hidden)

    outcome = _run(repo, poll_hook=cut)
    assert (outcome.status, outcome.public, outcome.exit_code) == ("unconfirmed", None, G.EXIT_UNCONFIRMED)
    assert not (repo["tmp"] / "out" / "public_report.json").exists()
    attempts = repo["work"] / G.ATTEMPTS_REL
    assert (attempts / G.attempt_name("gate", DIGEST, "unconfirmed")).exists()
    assert not (attempts / G.attempt_name("gate", DIGEST, "completed")).exists()
    hidden.rename(origin)
    with pytest.raises(G.AttemptRefused):
        _run(repo, out="out2")


def test_a_failure_to_write_the_local_claim_after_the_shared_claim_is_recorded_as_a_failure(repo) -> None:
    _ready(repo)
    blocked = repo["tmp"] / "attempts-is-a-file"           # 手元の札の場所に書けない（root でも書けない形で故障を入れる）
    blocked.write_text("x", encoding="utf-8")
    touched = []
    ctx = _ctx(repo["work"], body=lambda *a: touched.append(a))
    ctx.attempts_dir = blocked
    outcome = G.run_step("gate", make_test_decl(), make_test_fixed(), DIGEST, repo["tmp"] / "out", ctx)
    assert (outcome.status, outcome.public["category"]) == ("failed", "exception") and touched == []
    ref = G.claim_ref("gate", DIGEST)
    assert "attempt.failed.json" in _git(repo["origin"], "ls-tree", "--name-only", ref).split()


def test_main_prints_only_the_confirmed_public_report_or_the_failure_category(repo, capsys, monkeypatch) -> None:
    _ready(repo)

    def body(k4, d, seed, world, rule_c, k3_units):
        raise ValueError("secret 0.456")

    monkeypatch.setattr(G, "load_fixed", lambda path=None: make_test_fixed())
    monkeypatch.setattr(G, "load_declaration", lambda path=None, expected=None: (make_test_decl(), DIGEST))
    code = G.main(["--step", "gate", "--execute", "--out", str(repo["tmp"] / "o")], ctx=_ctx(repo["work"], body=body))
    captured = capsys.readouterr()
    assert code == G.EXIT_FAILED and json.loads(captured.out) == {"status": "failed", "category": "exception"}
    assert "0.456" not in captured.out + captured.err and "Traceback" not in captured.err


def test_main_refuses_without_a_traceback_on_an_unexpected_error_before_the_claim(repo, capsys, monkeypatch) -> None:
    def broken(*a, **k):
        raise ZeroDivisionError("pre-claim 0.321")

    monkeypatch.setattr(G, "run_step", broken)
    code = G.main(["--step", "gate", "--execute", "--out", str(repo["tmp"] / "o")], ctx=_ctx(repo["work"]))
    captured = capsys.readouterr()
    assert code == G.EXIT_REFUSED and "Traceback" not in captured.err and "0.321" not in captured.err


def test_without_execute_nothing_runs_or_is_claimed(repo, capsys) -> None:
    ctx = _ctx(repo["work"])
    assert G.main(["--step", "gate", "--out", str(repo["tmp"] / "o")], ctx=ctx) == G.EXIT_DONE
    assert "走らせない" in capsys.readouterr().out
    assert not ctx.attempts_dir.exists()


# ---- 合成の seed の契約テストの口（run_contract_seeds.py）と、そのモジュールの形 ---------------------

def test_the_isolated_pytest_shows_only_names_and_outcomes_even_for_exceptions_prints_and_warnings(tmp_path) -> None:
    """故障を入れて確かめる：任意の例外・print・警告・assert の値が、外に出す要約に入らない。seed は使わない。"""
    module = tmp_path / "test_secret_probe.py"
    module.write_text(
        "import warnings\n"
        "def test_raises():\n    raise KeyError('secret 0.9911')\n"
        "def test_prints_and_warns():\n    print('secret 0.9912'); warnings.warn('secret 0.9913')\n"
        "def test_assert():\n    x = 0.9914\n    assert x == 1\n"
        "def test_ok():\n    assert True\n", encoding="utf-8")
    run = R.run_isolated_pytest(ROOT, [str(module)], {}, tmp_path / "sealed")
    results = run["results"]
    text = json.dumps(run)
    assert not re.search(r"0\.991[1-4]", text)
    assert run["returncode"] == 1 and run["junit_problem"] is None
    assert sorted(o for _n, o in results) == ["failed", "failed", "passed", "passed"]
    assert R.summarize(results) == {"passed": 2, "failed": 2, "error": 0, "skipped": 0}
    log = (tmp_path / "sealed" / "pytest_output.log").read_text(encoding="utf-8")
    assert "0.9911" in log and stat.S_IMODE((tmp_path / "sealed" / "pytest_output.log").stat().st_mode) == 0o400


@pytest.mark.parametrize("problem", ["head_is_not_the_go_commit", "go_not_specific", "out_inside_repo",
                                     "unknown_mention", "dirty_tree"])
def test_the_contract_seed_runner_refuses_before_running_anything(repo, problem, capsys) -> None:
    work = repo["work"]
    head = _git(work, "rev-parse", "HEAD")
    args = {"--approved-commit": head, "--go": GO, "--out": str(repo["tmp"] / "cs")}
    scan = lambda git, a, b: [("experiments/0045_k4_forward_gate/TOOL.md", 39301)]     # noqa: E731
    if problem == "head_is_not_the_go_commit":
        args["--approved-commit"] = "0" * 40
    elif problem == "go_not_specific":
        args["--go"] = "https://github.com/ushinonaruki/anima-ll/pull/222"
    elif problem == "out_inside_repo":
        args["--out"] = str(work / "cs")
    elif problem == "unknown_mention":
        scan = lambda git, a, b: [("experiments/0099/plan.json", 39301)]               # noqa: E731
    elif problem == "dirty_tree":
        (work / "x.txt").write_text("x", encoding="utf-8")
    argv = [x for kv in args.items() for x in kv]
    code = R.main(argv, git=R.G.Git(work), canonical=lambda git: None, seed_scan=scan)
    assert code == 2 and not (repo["tmp"] / "cs").exists() and not (work / "cs").exists()


def test_the_seed_module_is_gated_value_free_and_uses_only_the_contract_range() -> None:
    path = ROOT / "tests" / "integration" / "test_k4_gate_0045_seeds.py"
    text = path.read_text(encoding="utf-8")
    assert text.startswith('"""PYTEST_DONT_REWRITE')
    assert "ANIMA_0045_CONTRACT_SEEDS" in text and "pytestmark" in text
    numbers = {int(n) for n in re.findall(r"\b39\d{3}\b", text)}
    assert numbers and numbers <= set(range(39301, 39400))
    assert "test_some_w_r" not in text                       # 自然な結果の有無を道具の合否にしない
    assert R.SEED_MODULE == "tests/integration/test_k4_gate_0045_seeds.py" and R.ENV_VALUE == "39301-39399"


def test_a_failing_assert_under_the_seed_module_mechanism_prints_no_evaluated_value(tmp_path) -> None:
    """PYTEST_DONT_REWRITE は assert の式の値だけを隠す（任意の例外や捕まえた出力は隠さないので、run_contract_seeds.py が
    出力全体を封印する）。置かないモジュールでは出る（確かめが空でない）。seed は使わない。"""
    body = "def test_hidden():\n    secret = sum(range(7)) / 17\n    assert secret == 1, 'label'\n"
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


# ---- 審査 6220095101 の持ち越し (a)〜(d) の故障テスト（脳を組み立てない） ------------------------------

# (d) Pulse 0 の絶対の条件：期待値が、実物の世界と決定の部品を組み立てた直後の書き出しとちょうど同じ（脳は作らない）

@pytest.mark.parametrize("seed", LABELS)
@pytest.mark.parametrize("world", ["W_C", "W_R"])
@pytest.mark.parametrize("rule_c", ["A1", "A2"])
def test_the_absolute_pulse0_world_and_exit_equal_fresh_exports_of_the_real_parts(seed, world, rule_c) -> None:
    """k4.build は、K4World(…, cues=schedule.cues, respond=True) と I2Decider(schedule.windows, action_of) を作り、
    run_body は Pulse を進める前に Σ を写す。同じ部品を同じ引数で作った直後の書き出しが、検査 3 の期待値とちょうど同じ。"""
    schedule = G.schedule_of(DECL, K4.AS2B)
    roles = K4.assign_roles(seed)
    the_world = K4.K4World(cue_receptor=roles.cue_receptor, consequence_receptor=roles.consequence_receptor(world),
                           delay=DECL["world"]["delay_L"], rule_c=rule_c, cues=schedule.cues, respond=True, exogenous=[])
    decider = K4.AS2B.I2Decider(schedule.windows, roles.action_of)
    want = G.expected_roles(seed)
    assert G._normalize(the_world.export_state()) == G.expected_pulse0_world(DECL, want, world, rule_c)
    assert G._normalize(decider.export_state()) == G.expected_pulse0_exit(DECL, want)
    assert G._normalize(the_world.export_state())["next_rid"] == len(G.declared_cues(DECL))


@pytest.mark.parametrize("mutation", ["roles_not_a_dict", "role_not_a_string", "unhashable_seed", "bool_seed",
                                      "record_not_a_dict", "row_not_a_dict", "sigma_not_a_dict", "world_final_list",
                                      "layer_a_not_a_list"])
def test_malformed_records_make_the_attempt_invalid_without_an_exception(mutation) -> None:
    """記録の欠落・不正な型は、検査の外の例外にならず、無効（技術の故障）になる。"""
    rows, records = make_set(make_test_decl())
    rec = _body(records, 1, "W_C", "A2")
    if mutation == "roles_not_a_dict":
        rec["roles"] = ["s1", "s2"]
    elif mutation == "role_not_a_string":
        rec["roles"]["source1"] = 5
    elif mutation == "unhashable_seed":
        rec["seed"] = [1]
        rows[1]["seed"] = {"x": 1}
    elif mutation == "bool_seed":                                   # True ＝ 1 と読み替えない
        rows[0]["seed"] = records[0]["seed"] = True
    elif mutation == "record_not_a_dict":
        records[2] = "broken"
    elif mutation == "row_not_a_dict":
        rows[2] = ["broken"]
    elif mutation == "sigma_not_a_dict":
        rec["pulse0"]["sigma"] = None
    elif mutation == "world_final_list":
        rec["world_final"] = []
    elif mutation == "layer_a_not_a_list":
        rec["layer_a"] = {"window": 1}
    result = validity(rows, records)
    assert result["valid"] is False and set(result["failed_checks"]) <= set(G.CHECK_IDS)


# (a) 資源：見張りの合計の最大の保持・子の最大 RSS・想定外の子・残った子・結末の確定の絶対の期限・封印の余裕

def _sleepy_body(seconds=0.3):
    calls = []

    def body(k4, d, seed, world, rule_c, k3_units):
        calls.append(1)
        if len(calls) == 1:
            time.sleep(seconds)                                     # 見張りが少なくとも数回は回る
        return make_body(d, seed, world, rule_c)
    return body


def test_the_observed_total_peak_is_kept_and_used_in_the_published_total(repo) -> None:
    _ready(repo, "capacity_check")
    fake_total = 500 * 1024 ** 3                                    # 見張りの間だけ見えた、群れの RSS の和
    decl = make_test_decl(memory_total_all_processes_gib=1000)
    outcome = G.run_step("capacity_check", decl, make_test_fixed(), DIGEST, repo["tmp"] / "cap",
                         _ctx(repo["work"], body=_sleepy_body(),
                              group_memory=lambda pgid: ([pgid], 0, fake_total)))
    assert outcome.status == "completed"
    assert outcome.public["peak_rss_bytes_total"] >= fake_total
    assert outcome.public["peak_rss_bytes"] <= outcome.public["peak_rss_bytes_total"]


def test_an_observed_total_over_the_limit_at_one_poll_stops_the_run(repo) -> None:
    _ready(repo)
    limits = G.Limits.from_declaration(make_test_decl())
    seen = []

    def group(pgid):
        seen.append(1)
        return [pgid], 0, (limits.rss_total + 1 if len(seen) == 2 else 0)

    outcome = _run(repo, body=_sleepy_body(), group_memory=group)
    assert (outcome.status, outcome.public["category"]) == ("failed", "resource_limit")
    failure = json.loads((repo["tmp"] / "out" / "sealed" / "supervisor_failure.json").read_text(encoding="utf-8"))
    assert failure["monitor"]["reason"] == "全プロセスの RSS の和"


def test_the_largest_child_rss_counts_against_the_per_process_limit(repo) -> None:
    _ready(repo)
    limits = G.Limits.from_declaration(make_test_decl())
    outcome = _run(repo, children_peak=lambda: limits.rss_per_process + 1)
    assert (outcome.status, outcome.public["category"]) == ("failed", "resource_limit")


@pytest.mark.parametrize("kind", ["waited_child", "remnant"])
def test_a_research_body_that_starts_a_child_process_is_a_failure_and_no_child_survives(repo, kind) -> None:
    """研究の本体は子のプロセスを作らない。作れば（待っても、残しても）完走にせず、残った群れは止める。"""
    _ready(repo)
    marker = repo["tmp"] / "child.pid"

    def body(k4, d, seed, world, rule_c, k3_units):
        if not marker.exists():
            code = "import os, time; open(%r, 'w').write(str(os.getpid())); time.sleep(%s)" % (
                str(marker), 0.3 if kind == "waited_child" else 60)
            proc = subprocess.Popen([sys.executable, "-c", code])
            if kind == "waited_child":
                proc.wait()
            else:
                while not marker.exists():
                    time.sleep(0.01)
        return make_body(d, seed, world, rule_c)

    outcome = _run(repo, body=body)
    assert (outcome.status, outcome.public["category"]) == ("failed", "exception")
    failure = json.loads((repo["tmp"] / "out" / "sealed" / "supervisor_failure.json").read_text(encoding="utf-8"))
    assert "子のプロセス" in failure["reason"]
    if kind == "remnant":
        pid = int(marker.read_text())
        assert failure["monitor"]["remnants"] >= 1
        time.sleep(0.2)
        state = Path(f"/proc/{pid}/stat")
        assert not state.exists() or state.read_text().rsplit(")", 1)[1].split()[0] == "Z"


class _Clock:
    """time.monotonic にずらしを足す時計（結末の確定の期限を、待たずに過ぎさせる）。"""

    def __init__(self):
        self.shift = 0.0

    def __call__(self):
        return time.monotonic() + self.shift


def _patch_push(monkeypatch, *, apply: bool, then, clock=None, jump=0.0):
    """最初の結末の push（push_update）だけを差し替える：apply なら実際に進めてから、then（例外か偽）を返す。"""
    original = G.Git.push_update
    calls = []

    def push_update(self, commit, ref, expected, timeout=G.GIT_PUSH_TIMEOUT):
        calls.append(timeout)
        if len(calls) > 1:
            return original(self, commit, ref, expected, timeout=timeout)
        if apply:
            assert original(self, commit, ref, expected, timeout=timeout)
        if clock is not None:
            clock.shift += jump
        if isinstance(then, BaseException):
            raise then
        return then

    monkeypatch.setattr(G.Git, "push_update", push_update)
    return calls


def test_a_completed_outcome_that_cannot_be_pushed_before_the_deadline_is_a_resource_limit_failure(repo, monkeypatch):
    _ready(repo)
    clock = _Clock()
    wall = G.Limits.from_declaration(make_test_decl()).wall_seconds
    calls = _patch_push(monkeypatch, apply=False, then=subprocess.TimeoutExpired("git push", 1), clock=clock,
                        jump=wall + 1)
    outcome = _run(repo, clock=clock)
    assert (outcome.status, outcome.public["category"]) == ("failed", "resource_limit")
    assert calls[0] <= wall and len(calls) == 2                     # 完了の push は残りの時間で打ち切り、失敗は余裕の中で書く
    ref = G.claim_ref("gate", DIGEST)
    assert _git(repo["origin"], "ls-tree", "--name-only", ref).split() == ["attempt.failed.json", "claim.json"]
    assert not (repo["tmp"] / "out" / "public_report.json").exists()


def test_a_push_whose_reply_is_lost_is_confirmed_by_reading_the_canonical_ref_within_the_deadline(repo, monkeypatch):
    _ready(repo)
    _patch_push(monkeypatch, apply=True, then=subprocess.TimeoutExpired("git push", 1))
    outcome = _run(repo)
    assert outcome.status == "completed"
    assert json.loads((repo["tmp"] / "out" / "public_report.json").read_text(encoding="utf-8")) == outcome.public


def test_a_completed_outcome_that_landed_only_after_the_deadline_stays_unconfirmed(repo, monkeypatch) -> None:
    _ready(repo)
    clock = _Clock()
    wall = G.Limits.from_declaration(make_test_decl()).wall_seconds
    _patch_push(monkeypatch, apply=True, then=subprocess.TimeoutExpired("git push", 1), clock=clock, jump=wall + 1)
    outcome = _run(repo, clock=clock)
    assert (outcome.status, outcome.public, outcome.exit_code) == ("unconfirmed", None, G.EXIT_UNCONFIRMED)
    assert not (repo["tmp"] / "out" / "public_report.json").exists()
    assert (repo["work"] / G.ATTEMPTS_REL / G.attempt_name("gate", DIGEST, "unconfirmed")).exists()


def test_no_time_left_for_the_outcome_makes_a_resource_limit_failure_without_a_completed_push(repo, monkeypatch):
    _ready(repo)
    clock = _Clock()
    limits = G.Limits.from_declaration(make_test_decl())
    original = G.Git.commit_files

    def slow_commit(self, files, parent, message, **kw):            # 結末の commit を作る間に、期限の直前まで時間が経つ
        if any(n == "attempt.completed.json" for n in files):
            clock.shift += limits.wall_seconds
        return original(self, files, parent, message, **kw)

    monkeypatch.setattr(G.Git, "commit_files", slow_commit)
    pushes, push = [], G.Git.push_update
    monkeypatch.setattr(G.Git, "push_update", lambda self, commit, ref, expected, timeout=60: (
        pushes.append(commit), push(self, commit, ref, expected, timeout=timeout))[1])
    outcome = _run(repo, clock=clock)
    assert (outcome.status, outcome.public["category"]) == ("failed", "resource_limit")
    ref = G.claim_ref("gate", DIGEST)
    assert len(pushes) == 1 and _git(repo["origin"], "rev-parse", ref) == pushes[0]      # 完了の push は試みない
    assert _git(repo["origin"], "ls-tree", "--name-only", ref).split() == ["attempt.failed.json", "claim.json"]


def test_the_sealed_research_records_leave_a_reserve_for_the_small_failure_records(tmp_path) -> None:
    sealed = G.Sealed(tmp_path / "sealed", 1_000_000).open()
    assert sealed.research_limit == 900_000 and sealed.reserve == 100_000
    sealed.write("a.bin", b"x" * 850_000)
    with pytest.raises(G.ResourceLimitExceeded):
        sealed.write("b.bin", b"x" * 60_000)
    assert sealed.write_small("failure.json", {"category": "resource_limit", "error": "e" * 500_000})
    assert G.dir_bytes(sealed.path) <= 1_000_000
    assert (sealed.path / "failure.json").stat().st_size < 30_000      # 長い文字列は切る
    assert not sealed.write_small("failure.json", {"x": 1})        # 上書きしない
    assert sealed.write_small("huge.json", {"rows": ["y" * 19_000] * 200})        # 大きすぎる記録は印だけにする
    assert (sealed.path / "huge.json").stat().st_size < 1_000
    assert sealed.write_small("big1.json", {"rows": ["z" * 19_000] * 5})
    assert not sealed.write_small("big2.json", {"rows": ["z" * 19_000] * 5})    # 封印の上限を超えるなら書かない
    assert G.dir_bytes(sealed.path) <= 1_000_000


# (b) 共有の札：push の結果が分からない・中断・正本の main が動いた

def _patch_push_create(monkeypatch, *, apply: bool, then, before=None):
    """push_create を差し替える：apply なら実際に作ってから、then（例外か区分）を返す。"""
    original = G.Git.push_create

    def push_create(self, commit, ref):
        if before is not None:
            before()
        if apply:
            assert original(self, commit, ref) == "created"
        if isinstance(then, BaseException):
            raise then
        return then

    monkeypatch.setattr(G.Git, "push_create", push_create)


def _claim_ref_files(repo) -> list[str]:
    ref = G.claim_ref("gate", DIGEST)
    if not _git(repo["origin"], "ls-remote", ".", ref, check=False):
        return []
    return _git(repo["origin"], "ls-tree", "--name-only", ref).split()


@pytest.mark.parametrize("case", ["raised_without_landing", "raised_after_landing", "interrupted_after_landing",
                                  "origin_unreachable", "unknown_status"])
def test_an_unknown_claim_push_always_ends_unconfirmed_without_touching_any_body(repo, monkeypatch, case) -> None:
    """札の push の成否が分からなければ、正本を読み直して進むことをせず、一律に未確定で止まる（seed に触れない）。"""
    _ready(repo)
    origin, hidden = repo["origin"], repo["tmp"] / "origin-hidden.git"
    if case == "raised_without_landing":
        _patch_push_create(monkeypatch, apply=False, then=subprocess.TimeoutExpired("git push", 1))
    elif case == "raised_after_landing":
        _patch_push_create(monkeypatch, apply=True, then=subprocess.TimeoutExpired("git push", 1))
    elif case == "interrupted_after_landing":
        _patch_push_create(monkeypatch, apply=True, then=KeyboardInterrupt())
    elif case == "unknown_status":
        _patch_push_create(monkeypatch, apply=True, then="unknown")
    touched = []
    if case == "origin_unreachable":                                 # 本物の git：その ref の行のない失敗は unknown
        real = G.Git.push_create
        monkeypatch.setattr(G.Git, "push_create", lambda self, c, r: (origin.rename(hidden), real(self, c, r))[1])
    try:
        outcome = _run(repo, body=lambda *a: touched.append(a))
    finally:
        if hidden.exists():
            hidden.rename(origin)
    assert (outcome.status, outcome.public, outcome.exit_code) == ("unconfirmed", None, G.EXIT_UNCONFIRMED)
    assert touched == [] and not (repo["tmp"] / "out" / "sealed").exists()
    attempts = repo["work"] / G.ATTEMPTS_REL
    record = json.loads((attempts / G.attempt_name("gate", DIGEST, "unconfirmed")).read_text(encoding="utf-8"))
    assert record["status"] == "unconfirmed" and re.fullmatch(r"[0-9a-f]{40}", record["claim_commit"])
    assert not (attempts / G.claim_name("gate", DIGEST)).exists()
    assert _claim_ref_files(repo) == ([] if case in ("raised_without_landing", "origin_unreachable") else ["claim.json"])


def test_create_shared_claim_never_takes_an_existing_ref_as_its_own(repo) -> None:
    """関数の水準：既に札があれば（同じ commit でも）rejected。成否不明は unknown。読み直して created に戻さない。"""
    git = G.Git(repo["work"])
    ctx = _ctx(repo["work"])
    commit = git.commit_files({"claim.json": b"{}\n"}, git.head(), "c")
    ref = G.claim_ref("gate", "1" * 64)
    assert G._create_shared_claim(ctx, commit, ref) == "created"
    assert G._create_shared_claim(ctx, commit, ref) == "rejected"           # 同じ commit の札が既にある
    other = git.commit_files({"claim.json": b"{\"y\": 2}\n"}, git.head(), "d")
    assert G._create_shared_claim(ctx, other, ref) == "rejected"

    class Broken(G.Git):
        def push_create(self, commit, ref):
            raise subprocess.TimeoutExpired("git push", 1)

    broken = G.Context(git=Broken(repo["work"]), root=repo["work"])
    assert G._create_shared_claim(broken, commit, G.claim_ref("gate", "2" * 64)) == "unknown"


@pytest.mark.parametrize("stdout, code, want", [
    (b"*\tc:REF\t[new branch]\n", 0, "created"),
    (b"=\tc:REF\t[up to date]\n", 0, "rejected"),
    (b"!\tc:REF\t[rejected] (stale info)\n", 1, "rejected"),
    (b"!\tc:REF\t[remote rejected] (hook declined)\n", 1, "rejected"),
    (b"!\tc:REF\t[remote failure] (remote failed to report status)\n", 1, "unknown"),
    (b"*\tc:REF\t[new branch]\n", 1, "unknown"),
    (b"", 128, "unknown"),
    (b"*\tc:refs/heads/other\t[new branch]\n", 0, "unknown"),
])
def test_the_claim_push_status_separates_clear_rejections_from_unknown_results(stdout, code, want) -> None:
    ref = "refs/heads/claims/0045-k4-forward-gate/gate/" + "a" * 64
    res = subprocess.CompletedProcess([], code, stdout.replace(b"REF", ref.encode()), b"")
    assert G._create_status(res, ref) == want


def test_a_run_whose_claim_already_exists_with_the_same_commit_is_refused_without_touching_any_body(repo, monkeypatch):
    """同じ commit の札が先にある（git は何もせず "=" を返す）とき、自分の札とみなさずに走らせない。"""
    _ready(repo)
    original = G.Git.push_create

    def push_create(self, commit, ref):
        assert original(self, commit, ref) == "created"              # 誰かが同じ commit の札を先に作った
        return original(self, commit, ref)

    monkeypatch.setattr(G.Git, "push_create", push_create)
    touched = []
    with pytest.raises(G.AttemptRefused):
        _run(repo, body=lambda *a: touched.append(a))
    assert touched == [] and _claim_ref_files(repo) == ["claim.json"]


def test_a_main_that_moves_during_the_seed_scan_is_refused_before_the_claim(repo) -> None:
    _ready(repo)
    other = repo["tmp"] / "mover"
    _git(repo["tmp"], "clone", "--quiet", str(repo["origin"]), str(other))

    def scan(git, a, b):
        _commit(other, {"docs/moved.md": "x\n"}, "moved")
        return []

    touched = []
    with pytest.raises(G.AttemptRefused):
        _run(repo, body=lambda *a: touched.append(a), scan=scan)
    assert touched == [] and _git(repo["origin"], "ls-remote", ".", G.claim_ref("gate", DIGEST), check=False) == ""


def test_a_capacity_check_is_refused_when_a_gate_claim_already_exists(repo) -> None:
    _ready(repo, "capacity_check")
    _git(repo["origin"], "update-ref", G.claim_ref("gate", DIGEST), repo["measurement"])
    with pytest.raises(G.AttemptRefused):
        _run(repo, "capacity_check", out="cap")


def test_the_worker_checks_the_src_identity_before_and_after(repo) -> None:
    """src の中身の SHA-256 を、札の前と worker の終わりに比べる（V1）。"""
    _ready(repo)
    prep = G.prepare("gate", make_test_decl(), make_test_fixed(), DIGEST, repo["tmp"] / "o", _ctx(repo["work"]))
    assert prep["identity"]["src"] == G.src_digest(repo["work"])
    assert G.current_identity(repo["work"], dict(G.CHECKED_FILES)) == prep["identity"]


# (c) 合成の seed の契約テストの口：子の終了の値・既定の名前の集合・一意性・skip・壊れた XML・環境

def _complete_run(code=0, outcome="passed"):
    return {"returncode": code, "results": [[n, outcome] for n in sorted(R.EXPECTED_NAMES)], "junit_problem": None}


def test_the_default_names_are_the_54_collected_from_the_approved_module_without_running_it(tmp_path) -> None:
    """既定の 54 件の名前を、seed を使わずに集めて照合する（環境変数を置かないので、集めるだけで走らない）。"""
    sealed, inner = tmp_path / "sealed", tmp_path / "inner_tmp"
    sealed.mkdir()
    inner.mkdir(mode=0o700)
    # 子の pytest の一時の場所を、このテストの一時の場所の中に限る（既定の候補の pytest-of-<利用者> を計算も片づけもしない）
    guard = {"tmpdir": str(inner), "basetemp": str(inner / "basetemp"), "status": str(inner / "guard.json"),
             "phase": "inner"}                       # 子の開始時の確かめ（tests/integration/conftest.py。成否だけを書く）
    temp = {"TMPDIR": str(inner), "PYTEST_DEBUG_TEMPROOT": str(inner),
            "PYTEST_ADDOPTS": "--basetemp=" + shlex.quote(str(inner / "basetemp")),
            "ANIMA_0045_TEMP_GUARD": json.dumps(guard)}
    collected = R.collect_names(ROOT, [R.SEED_MODULE], temp, sealed)
    assert json.loads((inner / "guard.json").read_text(encoding="utf-8")) == {"ok": True, "phase": "inner"}
    assert collected is not None and len(collected) == R.EXPECTED_COUNT == len(set(collected)) == 54
    assert set(collected) == R.EXPECTED_NAMES


@pytest.mark.parametrize("case", ["complete", "some_failed", "pytest_interrupted", "pytest_internal_error",
                                  "killed", "no_junit", "broken_junit", "partial", "duplicate", "extra", "skipped",
                                  "error", "zero_with_failure", "one_without_failure", "collected_differs"])
def test_the_runner_never_takes_an_incomplete_run_as_a_success(case) -> None:
    names = sorted(R.EXPECTED_NAMES)
    collected = list(names)
    run = _complete_run()
    if case == "some_failed":
        run = _complete_run(1)
        run["results"][3][1] = "failed"
    elif case == "pytest_interrupted":
        run["returncode"] = 2
    elif case == "pytest_internal_error":
        run["returncode"] = 3
    elif case == "killed":
        run["returncode"] = None
    elif case == "no_junit":
        run.update(results=None, junit_problem="junit の記録がない")
    elif case == "broken_junit":
        run.update(results=None, junit_problem="junit の記録が壊れている")
    elif case == "partial":
        run["results"].pop()
    elif case == "duplicate":
        run["results"][-1] = list(run["results"][0])
    elif case == "extra":
        run["results"].append(["tests.integration.test_k4_gate_0045_seeds::test_new[0.123]", "passed"])
    elif case == "skipped":
        run["results"][5][1] = "skipped"
    elif case == "error":
        run["results"][5][1] = "error"
    elif case == "zero_with_failure":
        run["results"][5][1] = "failed"
    elif case == "one_without_failure":
        run["returncode"] = 1
    elif case == "collected_differs":
        collected = collected[:-1]
    verdict = R.evaluate_run(collected, run)
    assert "0.123" not in json.dumps(verdict)                      # 既定にない名前は数だけ
    if case == "complete":
        assert verdict["complete"] and verdict["all_passed"] and verdict["counts"]["passed"] == 54
    elif case == "some_failed":
        assert verdict["complete"] and not verdict["all_passed"] and verdict["counts"]["failed"] == 1
    else:
        assert not verdict["complete"] and not verdict["all_passed"] and verdict["problems"]
    if case == "extra":
        assert verdict["names_outside_the_default"] == 1


@pytest.mark.parametrize("content", [None, "<testsuites><testsuite>", "<testsuites><testsuite/></testsuites>"])
def test_missing_broken_or_empty_junit_is_reported_as_incomplete(tmp_path, content) -> None:
    junit = tmp_path / "junit.xml"
    if content is not None:
        junit.write_text(content, encoding="utf-8")
    results, problem = R.read_junit(junit)
    assert results is None and problem


def test_the_child_pytest_does_not_inherit_options_paths_or_plugins_from_the_environment(tmp_path, monkeypatch):
    module = tmp_path / "test_env_probe.py"
    module.write_text("import os\n"
                      "def test_a():\n    assert 'PYTHONPATH' not in os.environ and 'PYTEST_ADDOPTS' not in os.environ\n"
                      "def test_b():\n    assert os.environ['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] == '1'\n", encoding="utf-8")
    monkeypatch.setenv("PYTEST_ADDOPTS", "-k test_a")                # 継げば test_b が選ばれない
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "elsewhere"))
    monkeypatch.setenv("PYTEST_PLUGINS", "no_such_plugin_0045")      # 継げば読み込みに失敗する
    env = R.child_env({"X_EXTRA": "1"})
    assert not {"PYTEST_ADDOPTS", "PYTHONPATH", "PYTEST_PLUGINS"} & set(env) and env["X_EXTRA"] == "1"
    run = R.run_isolated_pytest(ROOT, [str(module)], {}, tmp_path / "sealed")
    assert run["returncode"] == 0 and sorted(o for _n, o in run["results"]) == ["passed", "passed"]


def _runner_args(repo, out="cs"):
    head = _git(repo["work"], "rev-parse", "HEAD")
    return ["--approved-commit", head, "--go", GO, "--out", str(repo["tmp"] / out)]


@pytest.mark.parametrize("case", ["complete", "nonzero_exit", "collected_differs", "runner_raises", "stray_file"])
def test_the_runner_main_publishes_only_names_outcomes_and_completeness(repo, capsys, case) -> None:
    names = sorted(R.EXPECTED_NAMES)
    collector = lambda root, paths, env, sealed: list(names)                  # noqa: E731
    runner = lambda root, paths, env, sealed: _complete_run()                 # noqa: E731
    if case == "nonzero_exit":
        runner = lambda root, paths, env, sealed: {**_complete_run(), "returncode": 2}      # noqa: E731
    elif case == "collected_differs":
        collector = lambda root, paths, env, sealed: names[:-1]               # noqa: E731
    elif case == "runner_raises":
        def runner(root, paths, env, sealed):
            raise KeyError("secret 0.654")
    elif case == "stray_file":
        (repo["work"] / "experiments" / "as1_closed_loop" / "stray.pyc").write_bytes(b"\0")
    code = R.main(_runner_args(repo), git=R.G.Git(repo["work"]), canonical=lambda git: None,
                  seed_scan=lambda git, a, b: [], runner=runner, collector=collector)
    captured = capsys.readouterr()
    assert "0.654" not in captured.out + captured.err and "Traceback" not in captured.err
    summary = repo["tmp"] / "cs" / "public_summary.json"
    if case == "complete":
        public = json.loads(summary.read_text(encoding="utf-8"))
        assert code == R.EXIT_ALL_PASSED and public["complete"] and public["all_passed"]
        assert set(public) == {"commit", "go", "ran_at", "environment", "complete", "all_passed", "pytest_exit",
                               "problems", "tests", "counts", "names_outside_the_default"}
        assert "core" not in public["environment"] and public["environment"]["pytest"]
    elif case == "nonzero_exit":
        assert code == R.EXIT_INCOMPLETE and json.loads(summary.read_text(encoding="utf-8"))["complete"] is False
    elif case == "runner_raises":
        assert code == R.EXIT_INCOMPLETE and json.loads(captured.out) == {
            "complete": False, "problems": ["予期しない例外 KeyError"]}
    else:
        assert code == R.EXIT_REFUSED and not summary.exists()


# ---- 再審査 6237013359 の A：最終処理の資源・絶対の期限・封印の fail-closed（脳を組み立てない） ----------------

def test_a_failed_seal_digest_never_becomes_a_completed_outcome(repo, monkeypatch) -> None:
    _ready(repo)

    def broken(self):
        raise OSError("封印を読めない")

    monkeypatch.setattr(G.Sealed, "digest", broken)
    outcome = _run(repo)
    assert (outcome.status, outcome.public["category"]) == ("failed", "exception")
    assert _claim_ref_files(repo) == ["attempt.failed.json", "claim.json"]
    assert not (repo["tmp"] / "out" / "public_report.json").exists()
    failure = json.loads((repo["tmp"] / "out" / "sealed" / "supervisor_failure.json").read_text(encoding="utf-8"))
    assert failure["reason"] == "封印の SHA-256 を計算できなかった"


@pytest.mark.parametrize("what", ["rss_while_hashing", "sealed_bytes_after_the_worker"])
def test_resources_that_grow_after_the_worker_are_checked_before_the_outcome(repo, monkeypatch, what) -> None:
    """worker の後の記録・封印の SHA-256 の計算で増えた資源を、結末の前に測り直す。超えていれば完了にしない。"""
    _ready(repo)
    limits = G.Limits.from_declaration(make_test_decl())
    grown = []
    original = G.Sealed.digest

    def digest(self):
        if what == "rss_while_hashing":
            grown.append(1)                                            # 封印の計算の間に、親の最大 RSS が上限を超えた
        else:
            (self.path / "late.bin").write_bytes(b"x" * (limits.disk_bytes + 1))   # 想定外の後からの書き込み
        return original(self)

    monkeypatch.setattr(G.Sealed, "digest", digest)
    self_peak = (lambda: limits.rss_per_process + 1 if grown else 1)
    outcome = _run(repo, self_peak=self_peak)
    assert (outcome.status, outcome.public["category"]) == ("failed", "resource_limit")
    assert _claim_ref_files(repo) == ["attempt.failed.json", "claim.json"]
    failure_path = repo["tmp"] / "out" / "sealed" / "supervisor_failure.json"
    if what == "rss_while_hashing":
        failure = json.loads(failure_path.read_text(encoding="utf-8"))
        assert failure["reason"] == "封印の後の資源の確かめ（peak_rss_bytes）"
    else:                                                            # 封印が上限を超えているので、失敗の記録も足さない
        assert not failure_path.exists()
        assert G.dir_bytes(repo["tmp"] / "out" / "sealed") > limits.disk_bytes
    assert not (repo["tmp"] / "out" / "public_report.json").exists()


def test_resources_over_the_limit_after_the_push_leave_the_outcome_unconfirmed(repo, monkeypatch) -> None:
    """push の後の最終の確かめ（git の子の最大 RSS を含む）で上限を超えれば、正本に結末があっても未確定。消さず、公開しない。"""
    _ready(repo)
    limits = G.Limits.from_declaration(make_test_decl())
    pushed, original = [], G.Git.push_update

    def push_update(self, commit, ref, expected, timeout=G.GIT_PUSH_TIMEOUT):
        ok = original(self, commit, ref, expected, timeout=timeout)
        pushed.append(ok)
        return ok

    monkeypatch.setattr(G.Git, "push_update", push_update)
    outcome = _run(repo, children_peak=lambda: limits.rss_per_process + 1 if pushed else 0)
    assert (outcome.status, outcome.public, outcome.exit_code) == ("unconfirmed", None, G.EXIT_UNCONFIRMED)
    assert _claim_ref_files(repo) == ["attempt.completed.json", "claim.json"]      # 正本の結末は消さない・上書きしない
    attempts = repo["work"] / G.ATTEMPTS_REL
    record = json.loads((attempts / G.attempt_name("gate", DIGEST, "unconfirmed")).read_text(encoding="utf-8"))
    assert record["exceeded"] == "peak_rss_bytes" and record["final_check"]["measured_at"] == "after_push"
    assert record["shared_attempt_commit"] == _git(repo["origin"], "rev-parse", G.claim_ref("gate", DIGEST))
    assert not (attempts / G.attempt_name("gate", DIGEST, "completed")).exists()
    assert not (repo["tmp"] / "out" / "public_report.json").exists()


def test_a_completed_record_carries_the_final_check_measured_after_the_push(repo) -> None:
    _ready(repo)
    assert _run(repo).status == "completed"
    record = json.loads((repo["work"] / G.ATTEMPTS_REL / G.attempt_name("gate", DIGEST, "completed"))
                        .read_text(encoding="utf-8"))
    final = record["final_check"]
    assert set(final) == G.FINAL_CHECK_KEYS and final["measured_at"] == "after_push"
    shared = json.loads(_git(repo["origin"], "cat-file", "blob",
                             f"{G.claim_ref('gate', DIGEST)}:attempt.completed.json"))
    assert shared == {k: v for k, v in record.items() if k not in G.LOCAL_ONLY_KEYS}    # 正本の結末には足さない


def test_each_git_command_of_the_outcome_commit_gets_the_time_left_at_that_moment(repo, monkeypatch) -> None:
    """commit_files は、各命令の前に残りの時間を計り直す（同じ時間を命令の数だけ渡さない）。残りがなければ止まる。"""
    git = G.Git(repo["work"])
    head = git.head()
    lefts = iter([30.0, 20.0, 10.0, 0.5])
    seen, original = [], G.Git.run

    def run(self, *args, timeout=120, **kw):
        seen.append((args[0], timeout))
        return original(self, *args, timeout=timeout, **kw)

    monkeypatch.setattr(G.Git, "run", run)
    with pytest.raises(G.DeadlineExceeded):
        git.commit_files({"a.json": b"{}\n", "b.json": b"[]\n"}, head, "m", time_left=lambda: next(lefts))
    assert seen == [("hash-object", 30.0), ("hash-object", 20.0), ("mktree", 10.0)]   # commit-tree は走らない


def test_reading_the_canonical_ref_back_is_bounded_by_the_time_left(repo) -> None:
    git = G.Git(repo["work"])
    with pytest.raises(G.DeadlineExceeded):
        G._remote_tip(git, G.claim_ref("gate", DIGEST), timeout=0.5)
    assert G._remote_tip(git, G.claim_ref("gate", DIGEST), timeout=5) is None


def test_the_outcome_push_and_read_back_use_the_remaining_time(repo, monkeypatch) -> None:
    """結末の push は end までの残りで、読み直しは失敗の余裕の期限までの残り（と 20 秒の小さい方）で打ち切る。"""
    _ready(repo)
    clock = _Clock()
    limits = G.Limits.from_declaration(make_test_decl())
    timeouts, original_run = [], G.Git.run

    def run(self, *args, timeout=120, **kw):
        if args[0] in ("push", "ls-remote"):
            timeouts.append((args[0], timeout))
        return original_run(self, *args, timeout=timeout, **kw)

    monkeypatch.setattr(G.Git, "run", run)
    _patch_push(monkeypatch, apply=False, then=False, clock=clock, jump=limits.wall_seconds - 5)
    outcome = _run(repo, clock=clock)
    assert outcome.status == "unconfirmed"                           # 正本は札のまま、期限の中：独立審査が扱う
    first_push = [name for name, _t in timeouts].index("push")      # 札の push。その後の ls-remote は結末の読み直しだけ
    reads = [t for name, t in timeouts[first_push:] if name == "ls-remote"]
    assert reads and all(0 < t <= G.REMOTE_TIP_TIMEOUT for t in reads)


def test_merging_peaks_keeps_the_largest_reading_and_the_latest_time_and_size() -> None:
    assert G.merge_peaks({"peak_rss_bytes": 9, "peak_rss_bytes_total": 20, "wall_seconds": 1, "sealed_bytes": 5},
                         {"peak_rss_bytes": 7, "peak_rss_bytes_total": 21, "wall_seconds": 2, "sealed_bytes": 5}) == {
        "peak_rss_bytes": 9, "peak_rss_bytes_total": 21, "wall_seconds": 2, "sealed_bytes": 5}


def test_peaks_keep_the_largest_reading_because_kernel_maxima_can_look_smaller_later(repo, monkeypatch) -> None:
    """生きているプロセスの ru_maxrss・VmHWM は遅れて更新され、後の読みが小さく見えることがある（繰り返しの中で見た）。
    最大はこちらで保ち、容量の公開の値と push の後の最終の確かめが、その順に小さくならない。"""
    pushed, original = [], G.Git.push_update

    def push_update(self, *a, **kw):
        pushed.append(1)
        return original(self, *a, **kw)

    monkeypatch.setattr(G.Git, "push_update", push_update)
    wobbly = lambda: 800_000_000 if pushed else 900_000_000          # noqa: E731 — push の後の読みが小さく見える
    _commit_approval(repo, "capacity_check", _approval(repo, "capacity_check", CAP_LABELS))
    assert _run(repo, "capacity_check", out="cap", self_peak=wobbly).status == "completed"
    record = json.loads((repo["work"] / G.ATTEMPTS_REL / G.attempt_name("capacity_check", DIGEST, "completed"))
                        .read_text(encoding="utf-8"))
    for key in G.PEAK_KEYS:
        assert record["final_check"][key] >= record["public"][key]
    _git(repo["work"], "add", "-A")
    _git(repo["work"], "commit", "--quiet", "-m", "record capacity")
    _git(repo["work"], "push", "--quiet", "origin", "main")
    _commit_approval(repo, "gate", _approval(repo, "gate", LABELS))
    monkeypatch.setattr(G.Git, "push_update", original)
    assert _run(repo).status == "completed"                          # 容量の記録の照合を通る
