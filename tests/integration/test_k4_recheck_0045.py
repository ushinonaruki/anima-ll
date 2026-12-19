"""実験 0045 ③ の独立の検算の契約テスト（seed を使わない。脳を作らない）。

- 核（recheck_0045.py）：標準のライブラリだけを読むこと。手で作った記録から、解析の道具（study3_analysis.py。ここではテストの
  比べの相手としてだけ使う）と同じ結果を、葉まで組み立て直すこと。結果か記録の一か所の改変を、その欄の不一致として見つけること。
  来歴（記録の組・段・seed・事前登録・予定・境界の W と Σ・出生の Σ_0）の不一致を見つけること。Clopper–Pearson の別の計算
- 口（run_recheck_0045.py）：照合の拒否、排他の札（一度だけ）、札の成否不明は未確定、worker の見張りの中での検算、正本の結末、
  手元の書き込みの失敗は未確定、失敗の記録、外部の monitor と受理の分類

手で作る記録は seed の番号を札（1・2 など）としてだけ使い、脳を作らない（AS2b・K4 の乱数の流れを呼ばない）。
"""

import ast
import copy
import gzip
import hashlib
import importlib.util
import json
import os
import random
import shutil
import subprocess
import sys
import time
from collections import Counter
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


R = _shared("recheck_0045_core_test", EXP / "recheck_0045.py")
AN = _shared("study3_analysis_0045", EXP / "study3_analysis.py")         # 比べの相手（検算の核は読み込まない）
PREREG = json.loads((EXP / "study3_preregistration.json").read_text(encoding="utf-8"))
DESIGN = R.load_design()
PLAN = R.plan_of(DESIGN["declaration"], DESIGN["fixed_before_gate"])
BOUNDS = R.silence_bounds()
KTABLE = R.thresholds(PREREG)
OUTCOMES = ("A1", "A2", "tie", "none")


# ---- 手で作る記録（解析と検算が読む欄。脳を作らない） ------------------------------------------------------------------

def _dyn(theta: float, c: float) -> dict:
    return {"dynamics": {"decay_per_second": 0.85, "refractory_pulses": 0, "threshold": theta,
                         "intrinsic_drive_per_second": c}}


def handmade_run(seed: int, rng: random.Random, *, k_star: str = "some", equal: bool = False,
                 labels: tuple = (), quiet: bool = False) -> dict:
    """1 個体の手で作った記録。k_star：'some'（窓 3 で決まる）か 'none'（E に決まった窓がない）。equal：A1 と A2 の本体の
    重みをビット単位で同じにする。labels：札の付く源（'source1'・'source2'）。quiet：札の源を一度も発火させない。"""
    e, p_e, end = PLAN["e"], PLAN["p_e"], PLAN["end"]
    order = rng.sample(["s1", "s2", "s3"], 3)
    r4 = {"cue": order[0], "source1": order[1], "source2": order[2], "result": "s4", "cue_receptor": "receptor.x2",
          "result_receptor": "receptor.x4"}
    r3 = r4 | {"result": None, "result_receptor": None}
    units = {u: _dyn(round(rng.uniform(0.45, 0.55), 6), round(rng.uniform(0.072, 0.088), 6)) for u in ("s1", "s2", "s3", "s4")}
    for src in labels:
        units[r4[src]] = _dyn(0.55, 0.072)                    # g ＝ 0.48 − 0.55 ＝ −0.07 ＜ −E
    e_out = ["none"] * e if k_star == "none" else ["none", "tie", "A1"] + [rng.choice(OUTCOMES) for _ in range(e - 3)]

    def layer(outs, first=1):
        return [{"window": first + i, "outcome": o, "action": o if o in ("A1", "A2") else None} for i, o in enumerate(outs)]

    def activity(lo, hi, allowed):
        return sorted([[rng.randint(lo, hi), rng.choice(allowed)] for _ in range(rng.randint(0, 12))])

    def reserved(lo, hi):
        return [[i, rng.choice(["cue", "consequence"]), "receptor.x2", rng.randint(lo, hi), None] for i in range(rng.randint(0, 8))]

    silent = {r4[s] for s in labels} if quiet else set()
    bodies, w = {}, {}
    base = {}
    for g in ("K4WC", "K4WR", "K3WC"):
        us = ("s1", "s2", "s3", "s4") if g != "K3WC" else ("s1", "s2", "s3")
        base[g] = {f"{a}.main->{b}": round(rng.uniform(0, 0.01), 6) for a in us for b in us if a != b}
    for g in ("K4WC", "K4WR", "K3WC"):
        us = ("s1", "s2", "s3", "s4") if g != "K3WC" else ("s1", "s2", "s3")
        for c in ("A1", "A2"):
            n = f"B_{g}_{c}"
            vals = dict(base[g]) if (equal or c == "A1") else {k: round(rng.uniform(0, 0.01), 6) for k in base[g]}
            w[n] = vals
            conns = {k: {"weight": v, "trace": 0.0} for k, v in vals.items()} | {"receptor.x2.main->s2": {"weight": 1.0}}
            bodies[n] = {"layer_a": layer(e_out), "activity": activity(1, p_e, [u for u in us if u not in silent]),
                         "sigma_0": {"units": {u: units[u] for u in us}}, "sigma_end": {"connections": conns},
                         "world_end": {"reserved": reserved(1, p_e + 300)}}
    for g in ("K4WC", "K4WR", "K3WC"):
        us = ("s1", "s2", "s3", "s4") if g != "K3WC" else ("s1", "s2", "s3")
        bodies[f"Bp_{g}_A1"] = {"activity": activity(1, p_e, [u for u in us if u not in silent])}
    clones = {}
    for name in R.CLONES:
        outs = [rng.choice(OUTCOMES) for _ in range(PLAN["count"] - e)]
        clones[name] = {"layer_a": layer(e_out) + layer(outs, e + 1),
                        "activity": activity(p_e + 1, end, [u for u in ("s1", "s2", "s3", "s4") if u not in silent]),
                        "world_end": {"reserved": reserved(1, end)}}
    if equal:                                                  # 同じ重みの複製は同じ結末（構造的な 0・恒等の個体）
        for g in ("K4WC", "K4WR"):
            for c in ("A1", "A2"):
                clones[f"G_{g}_{c}_Wd"]["layer_a"] = copy.deepcopy(clones[f"G_{g}_{c}_Wc"]["layer_a"])
    return {"seed": seed, "plan": dict(PLAN["record"]), "roles": {"K4": r4, "K3": r3}, "bodies": bodies,
            "clones": clones, "boundary": {"W": w}}


def population(n: int, rng_seed: int = 7) -> dict[int, dict]:
    rng = random.Random(rng_seed)
    runs = {}
    for seed in range(1, n + 1):
        kind = seed % 6
        runs[seed] = handmade_run(seed, rng, k_star="none" if kind == 1 else "some", equal=kind in (1, 2),
                                  labels=("source1",) if kind == 3 else (("source1", "source2") if kind == 4 else ()),
                                  quiet=kind == 4)
    return runs


def analysis_result(runs: dict[int, dict]) -> dict:
    """比べの相手：③ の解析の道具の結果を、封印に書かれる形（JSON）にしたもの。"""
    return json.loads(json.dumps(AN.aggregate({s: AN.individual(r) for s, r in runs.items()}, PREREG), ensure_ascii=False))


def write_sealed(path: Path, runs: dict[int, dict], *, commit: str = "c" * 40, extra: dict | None = None) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    for s, run in runs.items():
        meta = {"experiment": "0045_study3", "step": "main", "seed": s, "prereg_sha256": R.DESIGN_FILES["preregistration"][1],
                "measurement_commit": commit}
        (path / R.record_name(s)).write_bytes(gzip.compress(json.dumps({"meta": meta, "run": run}).encode("utf-8"), mtime=0))
    for name, text in (extra or {}).items():
        (path / name).write_text(text)
    return path


RUNS = population(36)
THEIRS = analysis_result(RUNS)


# ---- 独立性 --------------------------------------------------------------------------------------------------------

def test_the_core_imports_only_the_standard_library_and_reads_only_its_inputs() -> None:
    tree = ast.parse((EXP / "recheck_0045.py").read_text(encoding="utf-8"))
    names = {a.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for a in node.names}
    names |= {node.module.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    assert names <= {"gzip", "hashlib", "json", "math", "statistics", "struct", "zlib", "collections", "fractions", "pathlib"}
    assert names <= set(sys.stdlib_module_names)
    calls = {node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
             for node in ast.walk(tree) if isinstance(node, ast.Call)}
    assert not calls & {"__import__", "exec", "eval", "spec_from_file_location", "import_module", "open"}


def test_the_runner_does_not_load_the_analysis_or_the_checks() -> None:
    text = (EXP / "run_recheck_0045.py").read_text(encoding="utf-8")
    tree = ast.parse(text)
    loaded = {node.args[1].left.id if isinstance(node.args[1], ast.BinOp) else None
              for node in ast.walk(tree) if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "_load"}
    paths = [c.value for node in ast.walk(tree) if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "_load"
             for c in ast.walk(node) if isinstance(c, ast.Constant) and isinstance(c.value, str) and c.value.endswith(".py")]
    assert loaded == {"HERE"} and sorted(paths) == ["monitor_0045.py", "study3.py"]
    assert "study3_analysis" not in text and "study3_checks" not in text and "load_tools(" not in text


def test_the_design_values_are_the_fixed_files() -> None:
    gate = _shared("gate_for_recheck_test", EXP / "gate.py")
    for name in ("declaration", "fixed_before_gate"):
        assert R.DESIGN_FILES[name][1] == gate.CHECKED_FILES[name][1]
    assert R.DESIGN_FILES["preregistration"][1] == hashlib.sha256((EXP / "study3_preregistration.json").read_bytes()).hexdigest()
    assert PLAN["record"] == {"first": 41, "spacing": 41, "count": 50, "offset": 2, "length": 19, "delay": 2, "e_windows": 25}
    assert (PLAN["p_e"], PLAN["end"]) == (1065, 2072)
    fixed = DESIGN["fixed_before_gate"]
    seeds = R.main_seeds(fixed)                       # 範囲の数をこのファイルに書かない（seed の照合の対象を増やさない）
    assert [seeds[0], seeds[-1]] == fixed["seeds_reserved"]["main"] and len(seeds) == len(set(seeds)) == 200
    assert seeds == list(range(seeds[0], seeds[-1] + 1))
    assert KTABLE[10] == 9 and KTABLE[200] == 117
    assert {k: float(v) for k, v in BOUNDS.items()} == pytest.approx(R.E_PRINTED, abs=5e-13)


def test_the_threshold_table_and_bounds_are_checked_against_their_own_calculation(tmp_path) -> None:
    broken = copy.deepcopy(PREREG)
    broken["thresholds"]["table_runs"][0][2] = 8
    with pytest.raises(R.RecheckInputError):
        R.thresholds(broken)
    for file, _sha in R.DESIGN_FILES.values():
        (tmp_path / file).write_bytes((EXP / file).read_bytes())
    (tmp_path / "fixed_before_gate.json").write_bytes((EXP / "fixed_before_gate.json").read_bytes() + b" ")
    with pytest.raises(R.RecheckInputError):
        R.load_design(tmp_path)


# ---- 組み立て直しと照合 ---------------------------------------------------------------------------------------------

def test_the_core_rebuilds_the_analysis_result_to_every_leaf_from_handmade_records() -> None:
    mine = R.expected_result({s: R.individual(r, PLAN, BOUNDS) for s, r in RUNS.items()}, PREREG, KTABLE, BOUNDS)
    n, found = R.compare(mine, THEIRS)
    assert found == [] and n > 5000
    classes = {c for w in R.WORLDS for c, k in THEIRS["breakdown"][w].items() if k}
    assert {"structural_zero", "structural_identity", "plus", "minus"} <= classes   # 手で作った記録が区分を通る
    assert THEIRS["descriptions"]["silence"]["individuals_with_label"]["W_C"] or \
        THEIRS["descriptions"]["silence"]["labels_withdrawn"]["W_C"]


def test_clopper_pearson_by_the_beta_function_agrees_with_the_binomial_bisection() -> None:
    for n in (1, 2, 3, 7, 10, 31, 50, 117, 199, 200):
        for x in sorted({0, 1, 2, n // 3, n // 2, n - 2, n - 1, n} & set(range(n + 1))):
            a, b = R.interval(x, n), AN.clopper_pearson(x, n)
            assert abs(a[0] - b[0]) <= 1e-10 and abs(a[1] - b[1]) <= 1e-10


@pytest.mark.parametrize("where", ["J_T.W_R.plus", "descriptions.T_W_C.counts.+", "descriptions.delta_C_W_R.per_individual.5.q1.num",
                                   "descriptions.S_W_R.T_nonzero_with_S_zero_or_undefined.both_zero",
                                   "descriptions.zero_table.1.k_star.K3WC", "descriptions.E_T_W_C.p_nz.interval_95.1",
                                   "descriptions.silence.labels_withdrawn.K3", "descriptions.scale.B_K4WR_A2.M.median",
                                   "seeds.3", "notes.J_T"])
def test_one_changed_leaf_of_the_result_is_found_at_its_field(where) -> None:
    mine = R.expected_result({s: R.individual(r, PLAN, BOUNDS) for s, r in RUNS.items()}, PREREG, KTABLE, BOUNDS)
    theirs = copy.deepcopy(THEIRS)
    keys = where.split(".")
    node = theirs
    for k in keys[:-1]:
        node = node[int(k)] if isinstance(node, list) else node[k]
    last = int(keys[-1]) if isinstance(node, list) else keys[-1]
    v = node[last]
    node[last] = (not v) if isinstance(v, bool) else (v + 1e-6 if isinstance(v, float) else
                                                      (v + 1 if isinstance(v, int) else (v + "x" if isinstance(v, str) else 1)))
    _n, found = R.compare(mine, theirs)
    path, node = "result", THEIRS
    for k in keys:
        if isinstance(node, list):
            path, node = f"{path}[{k}]", node[int(k)]
        else:
            path, node = f"{path}.{k}", node[k]
    assert len(found) == 1 and found[0].split("：")[0] == path


def test_types_extra_fields_and_lengths_are_mismatches() -> None:
    mine = {"a": 1, "b": [1.0, 2.0], "c": {"x": True}}
    assert R.compare(mine, {"a": 1.0, "b": [1.0, 2.0], "c": {"x": True}})[1] == ["result.a：型が違う"]
    assert R.compare(mine, {"a": 1, "b": [1.0], "c": {"x": True}})[1] == ["result.b：列の長さが違う"]
    assert R.compare(mine, {"a": 1, "b": [1.0, 2.0], "c": {"x": 1}})[1] == ["result.c.x：型が違う"]
    assert len(R.compare(mine, {"a": 1, "b": [1.0, 2.0], "c": {"x": True, "y": 0}})[1]) == 1
    assert R.compare({"interval_95": [0.1, 0.2]}, {"interval_95": [0.1 + 5e-10, 0.2]})[1] == []
    assert R.compare({"interval_95": [0.1, 0.2]}, {"interval_95": [0.1 + 5e-9, 0.2]})[1]
    assert R.compare({"value": 0.1}, {"value": 0.1 + 5e-10})[1]                    # 端点のほかは許さない


def test_a_changed_record_is_found_although_the_result_is_unchanged(tmp_path) -> None:
    runs = copy.deepcopy(RUNS)
    for win in runs[2]["clones"]["G_K4WC_A1_Wc"]["layer_a"]:
        if win["window"] > PLAN["e"]:
            win["outcome"] = "A2" if win["outcome"] == "A1" else "A1"
    sealed = write_sealed(tmp_path / "sealed", runs)
    res = R.recheck(sealed, THEIRS, seeds=sorted(runs))
    assert res["mismatches"] and res["recomputed"] is not None


def test_the_full_recheck_reads_only_the_individual_records(tmp_path) -> None:
    sealed = write_sealed(tmp_path / "sealed", RUNS, extra={"worker_output.log": "not json \0", "worker_result.json": "{"})
    res = R.recheck(sealed, THEIRS, seeds=sorted(RUNS))
    assert res["mismatches"] == [] and res["checks"] > 5000
    assert res["recomputed"]["W_C"]["outcome"] == THEIRS["J_T"]["W_C"]["outcome"]


@pytest.mark.parametrize("damage", ["missing", "extra", "step", "seed", "prereg", "commit", "plan", "boundary", "birth",
                                    "symlink", "not_gzip", "systems"])
def test_provenance_problems_stop_the_recheck_before_any_comparison(tmp_path, damage) -> None:
    runs = copy.deepcopy(dict(list(RUNS.items())[:6]))
    sealed = write_sealed(tmp_path / "sealed", runs)
    if damage == "missing":
        (sealed / R.record_name(3)).unlink()
    elif damage == "extra":
        (sealed / R.record_name(99)).write_bytes((sealed / R.record_name(3)).read_bytes())
    elif damage == "symlink":
        (sealed / R.record_name(3)).unlink()
        (sealed / R.record_name(3)).symlink_to(sealed / R.record_name(4))
    elif damage == "not_gzip":
        (sealed / R.record_name(3)).write_bytes(b"{}")
    else:
        data = json.loads(gzip.decompress((sealed / R.record_name(3)).read_bytes()))
        if damage == "step":
            data["meta"]["step"] = "smoke"
        elif damage == "seed":
            data["run"]["seed"] = 4
        elif damage == "prereg":
            data["meta"]["prereg_sha256"] = "0" * 64
        elif damage == "commit":
            data["meta"]["measurement_commit"] = "d" * 40
        elif damage == "plan":
            data["run"]["plan"]["e_windows"] = 24
        elif damage == "boundary":                     # 境界の W が Σ と 1 ビットだけ違う
            k = next(iter(data["run"]["boundary"]["W"]["B_K4WR_A2"]))
            data["run"]["boundary"]["W"]["B_K4WR_A2"][k] = -0.0 if data["run"]["boundary"]["W"]["B_K4WR_A2"][k] == 0.0 \
                else data["run"]["boundary"]["W"]["B_K4WR_A2"][k] * (1 + 2 ** -52)
        elif damage == "birth":
            data["run"]["bodies"]["B_K4WR_A2"]["sigma_0"]["units"]["s1"]["dynamics"]["threshold"] += 1e-9
        elif damage == "systems":
            del data["run"]["clones"]["G_K4WR_A2_X2"]
        (sealed / R.record_name(3)).write_bytes(gzip.compress(json.dumps(data).encode("utf-8"), mtime=0))
    res = R.recheck(sealed, analysis_result(dict(list(RUNS.items())[:6])), seeds=sorted(runs))
    assert res["mismatches"] and res["recomputed"] is None


def test_a_negative_zero_weight_is_not_an_identity(tmp_path) -> None:
    rng = random.Random(11)
    run = handmade_run(1, rng, equal=True)
    k = f"{run['roles']['K4']['cue']}.main->{run['roles']['K4']['source1']}"
    for c, v in (("A1", 0.0), ("A2", -0.0)):
        run["bodies"][f"B_K4WC_{c}"]["sigma_end"]["connections"][k]["weight"] = v
        run["boundary"]["W"][f"B_K4WC_{c}"][k] = v
    mine = R.individual(run, PLAN, BOUNDS)
    ind = AN.individual(run)
    assert mine["class_T"] == ind["class_T"] and mine["delta_C_zero"] == ind["delta_C_zero"]
    assert mine["delta_C_zero"]["W_C"] == "numerically_equal" and mine["class_T"]["W_C"] != "structural_identity"


# ---- 修正 A：来歴を全件で先に確かめる順・入力の最小の形・壊れた記録・NA（手で作った決定的な記録） -------------------------

SMALL = dict(list(RUNS.items())[:6])


def _rewrite(sealed: Path, seed: int, change) -> None:
    path = sealed / R.record_name(seed)
    data = json.loads(gzip.decompress(path.read_bytes()))
    change(data)
    path.write_bytes(gzip.compress(json.dumps(data).encode("utf-8"), mtime=0))


def _spy(monkeypatch, name: str) -> list:
    calls, real = [], getattr(R, name)

    def spy(*a, **k):
        calls.append(a[1] if len(a) > 1 else None)
        return real(*a, **k)
    monkeypatch.setattr(R, name, spy)
    return calls


def test_a_later_provenance_problem_stops_before_any_quantity_is_derived(tmp_path, monkeypatch) -> None:
    sealed = write_sealed(tmp_path / "sealed", SMALL)
    _rewrite(sealed, 6, lambda d: d["meta"].update(step="smoke"))          # 先頭は正常、最後の個体だけ meta が合わない
    derived = _spy(monkeypatch, "individual")
    res = R.recheck(sealed, analysis_result(SMALL), seeds=sorted(SMALL))
    assert derived == [] and res["recomputed"] is None and res["mismatches"] == ["6：meta の段・seed と run の seed"]


def test_a_wrong_set_of_records_is_refused_without_reading_any_record(tmp_path, monkeypatch) -> None:
    sealed = write_sealed(tmp_path / "sealed", SMALL)
    (sealed / R.record_name(6)).unlink()
    read, derived = _spy(monkeypatch, "read_bytes"), _spy(monkeypatch, "individual")
    res = R.recheck(sealed, analysis_result(SMALL), seeds=sorted(SMALL))
    assert read == [] and derived == [] and res["recomputed"] is None and len(res["mismatches"]) == 1


def test_a_record_changed_between_the_two_passes_is_found(tmp_path, monkeypatch) -> None:
    sealed = write_sealed(tmp_path / "sealed", SMALL)
    seen, real = Counter(), R.read_bytes

    def second_read_differs(path, seed):
        seen[seed] += 1
        raw = real(path, seed)
        return raw + b"\0" if seed == 4 and seen[seed] == 2 else raw
    monkeypatch.setattr(R, "read_bytes", second_read_differs)
    res = R.recheck(sealed, analysis_result(SMALL), seeds=sorted(SMALL))
    assert res["recomputed"] is None and res["mismatches"] == ["4：記録が第一巡の後に変わった"]


@pytest.mark.parametrize("value", [0, 1, True, "0.001", None, float("inf"), float("nan")])
def test_weights_must_be_finite_binary64_even_when_both_copies_are_equally_wrong(tmp_path, value) -> None:
    sealed = write_sealed(tmp_path / "sealed", SMALL)

    def same_bad_value(d):
        k = next(iter(d["run"]["boundary"]["W"]["B_K4WC_A1"]))
        d["run"]["boundary"]["W"]["B_K4WC_A1"][k] = value
        d["run"]["bodies"]["B_K4WC_A1"]["sigma_end"]["connections"][k]["weight"] = value
    _rewrite(sealed, 2, same_bad_value)
    res = R.recheck(sealed, analysis_result(SMALL), seeds=sorted(SMALL))
    assert res["recomputed"] is None and any("2：B_K4WC_A1 の重みが有限の binary64 でない" in m for m in res["mismatches"])


def _clone_windows(d, name):
    return d["run"]["clones"][name]["layer_a"]


WINDOW_DAMAGES = {
    "trial_missing": lambda d: _clone_windows(d, "G_K4WR_A2_X1").pop(),
    "trial_unknown": lambda d: _clone_windows(d, "G_K4WC_A1_Wd")[-1].update(outcome="maybe"),
    "trial_duplicate": lambda d: _clone_windows(d, "G_K4WC_A2_Wc").append(dict(_clone_windows(d, "G_K4WC_A2_Wc")[-1])),
    "trial_beyond": lambda d: _clone_windows(d, "G_K4WR_A1_tr").append({"window": PLAN["count"] + 1, "outcome": "none"}),
    "trial_not_int": lambda d: _clone_windows(d, "G_K4WR_A1_Wc")[-1].update(window=float(PLAN["count"])),
    "body_e_missing": lambda d: d["run"]["bodies"]["B_K3WC_A1"]["layer_a"].pop(0),
    "body_e_unknown": lambda d: d["run"]["bodies"]["B_K4WR_A1"]["layer_a"][0].update(outcome=None),
    "roles": lambda d: d["run"]["roles"]["K4"].update(source2=d["run"]["roles"]["K4"]["source1"]),
    "birth_inf": lambda d: d["run"]["bodies"]["B_K4WC_A2"]["sigma_0"]["units"]["s2"]["dynamics"].update(threshold=float("inf")),
}


@pytest.mark.parametrize("damage", sorted(WINDOW_DAMAGES))
def test_missing_or_unknown_windows_and_other_minimal_forms_are_not_counted_as_undecided(tmp_path, damage) -> None:
    sealed = write_sealed(tmp_path / "sealed", SMALL)
    _rewrite(sealed, 3, WINDOW_DAMAGES[damage])
    res = R.recheck(sealed, analysis_result(SMALL), seeds=sorted(SMALL))
    assert res["recomputed"] is None and res["mismatches"] and all(m.startswith("3：") for m in res["mismatches"])
    want = {"roles": "役の形", "birth_inf": "出生の θ・c が有限の binary64 でない"}.get(damage, "窓の組か結末")
    assert any(want in m for m in res["mismatches"])


def _bad_gzip(raw: bytes) -> dict[str, bytes]:
    body = bytearray(raw)
    body[len(body) // 2] ^= 0xFF                              # 圧縮の流れの途中を壊す（zlib.error か CRC の誤り）
    return {"corrupt_crc": bytes(body), "invalid_block": raw[:10] + b"\xff" * 8 + raw[18:],   # 後者は zlib.error
            "truncated": raw[: len(raw) // 2], "empty": b"",
            "json_list": gzip.compress(b"[1, 2]", mtime=0), "meta_not_dict": gzip.compress(b'{"meta": [], "run": {}}', mtime=0),
            "not_utf8": gzip.compress(b"\xff\xfe{", mtime=0), "deep": gzip.compress(b"[" * 100000 + b"]" * 100000, mtime=0)}


@pytest.mark.parametrize("kind", sorted(_bad_gzip(b"x" * 64)))
def test_a_broken_record_is_an_invalid_input_not_an_exception(tmp_path, kind) -> None:
    sealed = write_sealed(tmp_path / "sealed", SMALL)
    path = sealed / R.record_name(5)
    path.write_bytes(_bad_gzip(path.read_bytes())[kind])
    res = R.recheck(sealed, analysis_result(SMALL), seeds=sorted(SMALL))
    assert res["recomputed"] is None and len(res["mismatches"]) == 1 and res["mismatches"][0].startswith("5：記録を読めない")
    if kind == "invalid_block":
        assert res["mismatches"] == ["5：記録を読めない（error）"]          # zlib.error


def _set_trial(run: dict, name: str, outcome_of) -> None:
    for win in run["clones"][name]["layer_a"]:
        if win["window"] > PLAN["e"]:
            o = outcome_of(win["window"])
            win["outcome"], win["action"] = o, (o if o in ("A1", "A2") else None)


def na_population() -> dict[int, dict]:
    """決定的な NA の個体：W_R は全個体・全腕が決まらない（W_R の T・S は全て NA、分母 0）。W_C は、1〜4 が背景 A1 だけ NA、
    5〜8 は S だけ NA（T は定まる）、9〜12 は S が 0（X1 と X2 が同じ結末）。"""
    rng = random.Random(29)
    runs = {s: handmade_run(s, rng, k_star="none" if s == 12 else "some") for s in range(1, 13)}
    for s, run in runs.items():
        for name in R.CLONES:
            if name.startswith("G_K4WR_"):
                _set_trial(run, name, lambda w: "tie" if w % 2 else "none")
        if s <= 4:
            _set_trial(run, "G_K4WC_A1_Wc", lambda w: "none")
        elif s <= 8:
            _set_trial(run, "G_K4WC_A2_X1", lambda w: "tie")
        else:
            for c in ("A1", "A2"):
                run["clones"][f"G_K4WC_{c}_X1"]["layer_a"] = copy.deepcopy(run["clones"][f"G_K4WC_{c}_X2"]["layer_a"])
    return runs


def test_na_cases_and_zero_denominators_agree_to_every_leaf(tmp_path) -> None:
    runs = na_population()
    theirs = analysis_result(runs)
    res = R.recheck(write_sealed(tmp_path / "sealed", runs), theirs, seeds=sorted(runs))
    assert res["mismatches"] == [] and res["recomputed"] is not None
    d = theirs["descriptions"]
    assert theirs["J_T"]["W_R"]["outcome"] == "undeterminable" and theirs["J_T"]["W_R"]["m_def"] == 0   # 全 NA・分母 0
    assert theirs["breakdown"]["W_R"]["undefined"] == 12 and d["T_W_R"]["distribution"] is None
    assert d["T_W_R"]["proportion_of_defined"]["+"]["denominator"] == 0
    assert d["T_W_R"]["proportion_of_defined"]["+"]["interval_95"] is None
    assert d["S_W_R"]["classes"]["undefined"] == 12 and d["I"]["m_I"] == 0
    assert d["T_by_background_W_C"]["A1"]["undefined"] == 4 and d["T_by_background_W_C"]["A2"]["undefined"] == 0
    assert theirs["breakdown"]["W_C"]["undefined"] == 4                       # 片方の背景だけ NA の 4 個体
    assert d["S_W_C"]["classes"]["undefined"] >= 4 and d["S_W_C"]["by_background"]["A2"]["undefined"] >= 4
    assert d["S_W_C"]["classes"]["both_zero"] >= 4                             # S が 0 の 4 個体（T は定まる）
    assert d["S_W_C"]["T_nonzero_with_S_zero_or_undefined"]["undefined"] + \
        d["S_W_C"]["T_nonzero_with_S_zero_or_undefined"]["both_zero"] >= 1
    assert res["recomputed"]["W_R"]["outcome"] == "undeterminable"


# ---- 口（run_recheck_0045.py）：一時の bare の git を origin にする。前の段は ③ の道具をそのまま、偽の測定と手で作った記録で
# 通す（受理した test_k4_study3_0045.py の段の監督の助けを読み込んで使う。変えない） ---------------------------------------

H = _shared("test_k4_study3_0045_for_recheck", ROOT / "tests" / "integration" / "test_k4_study3_0045.py")
RR = _shared("run_recheck_0045_test", EXP / "run_recheck_0045.py")
S3, G, MON = H.S3, H.G, H.MON
DIGEST = S3.PREREG_SHA256
FIXED = H.FIXED
no_real_capacity2_computation = H.no_real_capacity2_computation   # 実物の固定の設計から capacity2 の組を算出しない（自動）


def recheck_runs() -> dict[int, dict]:
    """本番の札 1・2 の手で作った記録（脳を作らない）。"""
    rng = random.Random(23)
    return {1: handmade_run(1, rng), 2: handmade_run(2, rng, labels=("source1",))}


def stage_tools(perturb=None) -> SimpleNamespace:
    """前の段の偽の測定・技術の確認（すべて通す）と、実物の解析の量（study3_analysis。perturb は結果の一か所を変える）。"""
    def aggregate(inds, pre):
        out = AN.aggregate(inds, pre)
        return perturb(out) if perturb else out
    return SimpleNamespace(
        measure=SimpleNamespace(plan_from=lambda d, f: "plan"),
        checks=SimpleNamespace(make_expected=lambda *a, **k: k, check_individual=lambda data, seed, exp: {},
                               arithmetic_problems=lambda run, exp: []),
        analysis=SimpleNamespace(individual=AN.individual, load_prereg=lambda: PREREG, aggregate=aggregate))


def make_repo(tmp_path: Path) -> dict:
    """受理した test_k4_study3_0045.py の repo と同じ形に、検算の 3 つのファイルを測定の commit に足したもの。"""
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    H._git(tmp_path, "init", "--quiet", "--bare", "-b", "main", str(origin))
    H._git(tmp_path, "init", "--quiet", "-b", "main", str(work))
    decl = G.CHECKED_FILES["declaration"][1]
    gate_records = [f"{S3.ATTEMPTS_REL}/{n}" for n in (G.claim_name("gate", decl), G.attempt_name("gate", decl, "completed"),
                                                       f"gate-external-{decl}.json")]
    files = [r for r, _d in S3.CHECKED_FILES.values()] + list(S3.TOOL_FILES) + list(S3.CONTRACT_TEST_FILES) + \
        gate_records + list(RR.RECHECK_FILES)
    for rel in files:
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, work / rel)
    (work / "src").symlink_to(ROOT / "src")
    H._git(work, "add", "-A")
    H._git(work, "commit", "--quiet", "-m", "base")
    H._git(work, "remote", "add", "origin", str(origin))
    H._git(work, "push", "--quiet", "origin", "main")
    H._git(work, "branch", "--quiet", "--set-upstream-to=origin/main")
    r = {"origin": origin, "work": work, "tmp": tmp_path, "measurement": H._git(work, "rev-parse", "HEAD"),
         "local": tmp_path / "local_attempts", "accepted": {}}
    r["contract"] = {"suite": H._contract_claim(r, "suite", H.SUITE_GO, names=H.SUITE_NAMES),
                     "study3_seeds": H._contract_claim(r, "study3_seeds", H.SEED_GO)}
    return r


@pytest.fixture
def rrepo(tmp_path):
    return make_repo(tmp_path)


def through_analysis(r, *, perturb=None) -> None:
    """容量 → smoke → 本番（手で作った記録）→ 解析（実物の量）を ③ の道具で完了させ、外部の受理を main に入れる。"""
    runs = recheck_runs()

    def measure(tools, seed, plan):
        return copy.deepcopy(runs[seed]) if seed in runs else {"seed": seed, "fake": True}
    H._through(r, "analysis", tools=stage_tools(perturb), measure=measure)


def main_in(r) -> Path:
    return r["tmp"] / "main" / "sealed"


def analysis_in(r) -> Path:
    return r["tmp"] / "analysis" / "sealed"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """解析まで完了して受理された一時の正本（一度だけ作る。各テストは staged で写しを使う）。"""
    base = tmp_path_factory.mktemp("recheck_pipeline")
    r = make_repo(base)
    through_analysis(r)
    return r


@pytest.fixture
def staged(built, tmp_path):
    """built の写し（origin・作業木・手元の記録・封印）。作業木の origin を写しの origin に向け直す。"""
    copy_root = tmp_path / "copy"
    shutil.copytree(built["tmp"], copy_root, symlinks=True)
    r = {k: (copy_root / v.relative_to(built["tmp"]) if isinstance(v, Path) and built["tmp"] in v.parents else v)
         for k, v in built.items()}
    r["tmp"], r["accepted"] = copy_root, dict(built["accepted"])
    H._git(r["work"], "remote", "set-url", "origin", str(r["origin"]))
    return r


def recheck_approval(r, **override) -> dict:
    data = H._approval(r, "analysis")
    data |= {"step": "recheck", "recheck_files": RR.recheck_hashes(r["work"]),
             "prior_acceptance": {p: {"review": H.ACCEPT, "external_sha256": r["accepted"].get(p, "0" * 64)}
                                  for p in RR.PRIOR}}
    data.update(override)
    return data


def approve(r, data: dict | None = None) -> None:
    H._commit_approval(r, "recheck", recheck_approval(r) if data is None else data)


def _no_study3_tools(root):
    raise AssertionError("検算は ③ の測定・確認・解析の部品を読み込まない")


def rctx(r, **kw):
    kw.setdefault("children_peak", lambda: 0)
    kw.setdefault("load_tools", _no_study3_tools)          # 呼ばれれば worker が失敗し、完了しない
    kw.setdefault("gate_pass", lambda git, prereg: [])
    kw.setdefault("main_sealed", main_in(r))
    kw.setdefault("analysis_sealed", analysis_in(r))
    return RR.Context(git=RR.S3.Git(r["work"]), root=r["work"], attempts_dir=r["local"], canonical=lambda git: None,
                      **kw)


def run_rr(r, out: str = "recheck", fixed: dict | None = None, **kw):
    return RR.run_recheck(H.DECL, fixed or H.make_test_fixed(), DIGEST, r["tmp"] / out, rctx(r, **kw))


def claim_refs(r) -> dict:
    return G.Git(r["work"]).remote_refs(f"{S3.CLAIM_REF_PREFIX}/recheck")


def rexternal(r, out: Path, record: Path, **change) -> dict:
    """monitor の external.json の手で作った写し（H._external と同じ欄。命令・範囲・上限・道具が検算のもの）。"""
    local = r["local"]
    claim = json.loads((local / S3.claim_name("recheck", DIGEST)).read_text(encoding="utf-8"))
    attempts = [p for p in local.iterdir() if p.name.startswith("study3-recheck-attempt-")]
    attempt = json.loads(attempts[0].read_text(encoding="utf-8")) if attempts else {}
    fc = attempt.get("final_check") or {}
    approval_raw = G.Git(r["work"]).show(claim["head"], RR.APPROVAL_REL)
    approval = json.loads(approval_raw)
    status = attempt.get("status", "unconfirmed")
    limits = RR.monitor_limits(FIXED)
    scopes = RR._scopes(r["work"], out, record, main_in(r), analysis_in(r))
    ext = {"started": True, "refused": None, "exit_code": {"completed": 0, "invalid": 3, "failed": 4}.get(status, 5),
           "stopped_by_monitor": None, "stopped_processes": 0, "remaining_after_stop": 0, "leftover_after_exit": 0,
           "remaining_after_leftover_stop": 0, "unreadable_at_stop": 0, "identity_unknown": False, "child_stopped": True,
           "max_session_processes": 2, "repo_head": claim["head"],
           "approval_sha256": hashlib.sha256(approval_raw).hexdigest(), "monitor_sha256": approval["monitor_sha256"],
           "runner_sha256": approval["recheck_files"][RR.RUNNER_REL], "step": "recheck",
           "fixed_sha256": approval["checked_files"]["fixed_before_gate"], "disk_scope": [str(p) for p in scopes],
           "command": RR.recheck_command(r["work"].resolve(), out.resolve(), main_in(r), analysis_in(r), True),
           "tool_stdout_category": MON.stream_category(record / "tool_stdout.txt", "stdout"),
           "tool_stderr_category": MON.stream_category(record / "tool_stderr.txt", "stderr"),
           "wall_seconds_to_exit": fc.get("wall_seconds", 1.0) + 0.5, "ru_maxrss_bytes_tree": 10 ** 8,
           "max_process_hwm_bytes": 10 ** 8, "max_session_rss_sum_bytes": 2 * 10 ** 8,
           "monitor_self_maxrss_bytes": 2 * 10 ** 7, "out_dir_bytes": MON.scope_bytes(out),
           "sealed_dir_bytes": fc.get("sealed_bytes", MON.scope_bytes(out / "sealed")), "record_dir_bytes": 100,
           "disk_total_bytes": MON.disk_total(scopes) + 100, "oom_kills_before": 0, "oom_kills_after": 0,
           "child_cgroup_same_as_monitor": True, "cgroup_after_readable": True, "session": {"sid": 1, "born": 1},
           "mem_total_bytes": 8 * 10 ** 9, "mem_available_bytes_at_start": 7 * 10 ** 9,
           "disk_free_bytes_at_start": 2 * 10 ** 9, "cpu_count": 2, "limits": limits, "cgroup_effective_limit": None}
    ext.update(change)
    ext["monitor_verdict"] = MON.monitor_verdict(ext, limits)
    return ext


def raccept(r, *, out: str = "recheck", monitor_exit: int = 0, monitor_stderr: bytes = b"", commit: bool = True,
            external: dict | None = None, remnants=(0, 0), **change) -> tuple[dict, dict[str, bytes]]:
    tmp = r["tmp"]
    out_dir = tmp / out
    record = tmp / f"record-recheck-{len(list(tmp.glob('record-recheck-*')))}"
    record.mkdir()
    public = out_dir / "public_report.json"
    attempts = [p for p in r["local"].iterdir() if p.name.startswith("study3-recheck-attempt-")]
    printed = json.loads(public.read_text()) if public.exists() else \
        (json.loads(attempts[0].read_text()).get("public") if attempts else None)
    (record / "tool_stdout.txt").write_text("" if printed is None else json.dumps(printed, ensure_ascii=False) + "\n")
    (record / "tool_stderr.txt").write_bytes(b"")
    ext = external if external is not None else rexternal(r, out_dir, record, **change)
    if ext != {}:
        (record / "external.json").write_text(json.dumps(ext, ensure_ascii=False))
    (tmp / "mon_out").write_bytes(b"")
    (tmp / "mon_err").write_bytes(monitor_stderr)
    acc, files = RR.acceptance(repo=r["work"], record=record, out=out_dir, main_in=main_in(r), analysis_in=analysis_in(r),
                               monitor_exit=monitor_exit, monitor_stdout=tmp / "mon_out", monitor_stderr=tmp / "mon_err",
                               git=RR.S3.Git(r["work"]), remnants=lambda sid, born: remnants, attempts_dir=r["local"])
    if commit and files:
        H._commit(r["work"], {f"{S3.ATTEMPTS_REL}/{n}": b for n, b in files.items()}, "record recheck")
    return acc, files


def test_the_recheck_confirms_the_analysis_result_and_publishes_only_its_allowed_outputs(staged) -> None:
    rrepo = staged
    approve(rrepo)
    outcome = run_rr(rrepo)
    assert outcome.status == "completed" and outcome.exit_code == RR.EXIT_DONE
    sealed = rrepo["tmp"] / "recheck" / "sealed"
    result_sha = G.sha256_file(analysis_in(rrepo) / "analysis_result.json")
    assert outcome.public == {"prereg_sha256": DIGEST, "step": "recheck", "status": "completed",
                              "result_sha256": result_sha, "recheck_sha256": G.sha256_file(sealed / RR.RECHECK_NAME),
                              "mismatches": 0, "input_problems": []}
    body = json.loads((sealed / RR.RECHECK_NAME).read_text())
    assert body["mismatches"] == [] and body["checks"] > 1000 and body["recomputed"] is not None
    assert all(oct(p.stat().st_mode)[-3:] == "400" for p in sealed.iterdir())
    tip = claim_refs(rrepo)[S3.claim_ref("recheck", DIGEST)]
    assert H._git(rrepo["work"], "ls-tree", "--name-only", tip).split() == ["attempt.completed.json", "claim.json"]
    claim = json.loads((rrepo["local"] / S3.claim_name("recheck", DIGEST)).read_text())
    assert set(claim) == RR.CLAIM_KEYS | {"shared_claim_commit"}
    assert claim["inputs"] == RR.inputs_on_main(RR.S3.Git(rrepo["work"]), DIGEST)
    local = json.loads((rrepo["local"] / S3.attempt_name("recheck", DIGEST, "completed")).read_text())
    assert set(local["final_check"]) == S3.FINAL_CHECK_KEYS
    acc, files = raccept(rrepo)
    assert acc["outcome_class"] == "accepted_completed", (acc["checks"], acc["limits_within"])
    assert "final_check" not in json.loads(files[S3.attempt_name("recheck", DIGEST, "completed")])
    dest = rrepo["tmp"] / "published" / "recheck.json"
    ctx = rctx(rrepo)
    printed = RR.publish_recheck(sealed, dest, DIGEST, ctx)
    assert printed == {"prereg_sha256": DIGEST, "status": "published", "recheck_sha256": outcome.public["recheck_sha256"]}
    assert dest.read_bytes() == (sealed / RR.RECHECK_NAME).read_bytes()
    with pytest.raises(RR.AttemptRefused):                     # 一度だけ（別の出力先でも）
        run_rr(rrepo, out="again")


def test_a_wrong_analysis_result_is_invalid_with_only_the_count_of_mismatches(tmp_path, capsys) -> None:
    r = make_repo(tmp_path)

    def wrong(out):                                    # 解析の道具の誤りの代わり：結果の一つの文を変える
        return out | {"notes": {**out["notes"], "J_T": out["notes"]["J_T"] + "（誤り）"}}
    through_analysis(r, perturb=wrong)
    approve(r)
    outcome = run_rr(r)
    assert outcome.status == "invalid" and outcome.exit_code == RR.EXIT_INVALID
    assert outcome.public["mismatches"] == 1 and outcome.public["input_problems"] == []
    assert set(outcome.public) == RR.PUBLIC_KEYS
    body = json.loads((r["tmp"] / "recheck" / "sealed" / RR.RECHECK_NAME).read_text())
    assert body["mismatches"] == ["result.notes.J_T：値が違う"]        # 道と理由だけ（値を書かない）
    acc, files = raccept(r, commit=False)
    assert acc["outcome_class"] == "invalid" and not acc["accepted"]
    assert sorted(files) == sorted([S3.claim_name("recheck", DIGEST), S3.attempt_name("recheck", DIGEST, "invalid"),
                                    S3.external_name("recheck", DIGEST)])
    assert "（誤り）" not in capsys.readouterr().out


REFUSALS = {   # 問題 → 拒む理由の文の一部（その理由で拒んだことを確かめる）
    "no_approval": "が HEAD にない", "keys": "欄の組", "step": "'step'", "go": "'go'", "seeds": "'seeds'",
    "recheck_files": "'recheck_files'", "tool_files": "'tool_files'", "prior_missing": "prior_acceptance（",
    "prior_sha": "analysis の外部の受理の記録の SHA-256", "changed_after_measurement": "記録のほかの変更",
    "core_changed": "measurement_commit の検算のファイル", "analysis_not_accepted": "analysis の完了の記録・札の記録・外部の受理",
    "analysis_input_symlink": "--analysis-input の道（根から自分まで）に symlink がある",
    "input_parent_symlink": "--main-input の道（根から自分まで）に symlink がある",
    "input_hardlink": "--analysis-input に通常のファイルでないもの", "input_subdir": "--main-input に通常のファイルでないもの",
    "input_relative": "--main-input は . と .. を含まない絶対の道", "result_missing": "解析の結果の本体がない",
    "out_inside": "作業木の外", "out_not_empty": "前のファイル", "out_overlaps_input": "重ねない",
    "foreign_ref": "形でない 0045 の札", "remote_claim": "検算の共有の札が正本にもうある"}


@pytest.mark.parametrize("problem", sorted(REFUSALS))
def test_the_recheck_is_refused_before_any_claim_when_records_do_not_match(staged, problem, monkeypatch) -> None:
    r, kw = staged, {}
    out = r["tmp"] / "recheck"
    git = G.Git(r["work"])
    approval = recheck_approval(r)
    if problem == "keys":
        approval["extra"] = 1
    elif problem == "step":
        approval["step"] = "analysis"
    elif problem == "go":
        approval["go"] = "https://github.com/ushinonaruki/anima-ll/pull/999"
    elif problem == "seeds":
        approval["seeds"] = [1, 3]
    elif problem == "recheck_files":
        approval["recheck_files"] = {**approval["recheck_files"], RR.CORE_REL: "0" * 64}
    elif problem == "tool_files":
        approval["tool_files"] = {**approval["tool_files"], S3.MONITOR_REL: "0" * 64}
    elif problem == "prior_missing":
        approval["prior_acceptance"] = {"main": approval["prior_acceptance"]["main"]}
    elif problem == "prior_sha":
        approval["prior_acceptance"]["analysis"]["external_sha256"] = "0" * 64
    elif problem == "changed_after_measurement":
        H._commit(r["work"], {"docs/note.md": "x\n"}, "not a record")
    elif problem == "core_changed":
        core = r["work"] / RR.CORE_REL
        H._commit(r["work"], {RR.CORE_REL: core.read_text(encoding="utf-8") + "\n"}, "change the core")
        approval["recheck_files"] = RR.recheck_hashes(r["work"])
    elif problem == "analysis_not_accepted":
        H._git(r["work"], "rm", "--quiet", f"{S3.ATTEMPTS_REL}/{S3.external_name('analysis', DIGEST)}")
        H._git(r["work"], "commit", "--quiet", "-m", "drop")
        H._git(r["work"], "push", "--quiet", "origin", "main")
    elif problem == "analysis_input_symlink":
        (r["tmp"] / "link").symlink_to(analysis_in(r))
        kw["analysis_sealed"] = r["tmp"] / "link"
    elif problem == "input_parent_symlink":                # 祖先が symlink（resolve すれば本物の封印）
        (r["tmp"] / "via").symlink_to(r["tmp"] / "main")
        kw["main_sealed"] = r["tmp"] / "via" / "sealed"
    elif problem == "input_hardlink":                      # 封印の中のファイルに、外の別名がある
        os.link(analysis_in(r) / "worker_result.json", r["tmp"] / "alias.json")
    elif problem == "input_subdir":
        (main_in(r) / "inner").mkdir()
    elif problem == "input_relative":
        kw["main_sealed"] = Path(os.path.relpath(main_in(r)))
    elif problem == "result_missing":
        (analysis_in(r) / "analysis_result.json").unlink()
    elif problem == "out_inside":
        out = r["work"] / "out"
    elif problem == "out_not_empty":
        out.mkdir()
        (out / "x").write_text("x")
    elif problem == "out_overlaps_input":
        out = main_in(r) / "out"
    elif problem == "foreign_ref":
        assert git.push_create(r["measurement"], "refs/heads/claims/0045-other/x") == "created"
    elif problem == "remote_claim":                        # 別の計算機が作った札（手元にも main にもない）
        assert git.push_create(r["measurement"], S3.claim_ref("recheck", DIGEST)) == "created"
    if problem != "no_approval":
        approve(r, approval)
    before = claim_refs(r)
    hashed, digested, cores = _input_spies(monkeypatch)
    with pytest.raises((RR.AttemptRefused, RR.DeclarationMismatch)) as caught:
        RR.run_recheck(H.DECL, H.make_test_fixed(), DIGEST, out, rctx(r, load_core=lambda root: cores.append(root), **kw))
    assert REFUSALS[problem] in str(caught.value)
    assert digested == [] and cores == []                  # 札の前に、入力の SHA-256 も核も呼ばない
    assert not [h for h in hashed if r["tmp"] in h.parents and r["work"] not in h.parents]
    assert claim_refs(r) == before
    assert not (r["local"] / S3.claim_name("recheck", DIGEST)).exists()
    assert not (out / "sealed").exists()


def test_an_unknown_claim_push_is_unconfirmed_without_reading_any_record(staged) -> None:
    approve(staged)
    ctx = rctx(staged)

    def unknown(commit, ref):
        raise TimeoutError("network")
    ctx.git.push_create = unknown
    outcome = RR.run_recheck(H.DECL, H.make_test_fixed(), DIGEST, staged["tmp"] / "recheck", ctx)
    assert outcome.status == "unconfirmed" and outcome.public is None and outcome.exit_code == RR.EXIT_UNCONFIRMED
    note = json.loads((staged["local"] / S3.attempt_name("recheck", DIGEST, "unconfirmed")).read_text())
    assert note["status"] == "unconfirmed" and "claim_commit" in note
    assert not (staged["tmp"] / "recheck" / "sealed").exists()


def _core_that(action):
    """検算の核を、呼ばれる前に action をする形で包む（fork した子の中で動く）。"""
    def load(root):
        core = RR.load_core(root)

        def recheck(sealed, result, **kw):
            action(sealed)
            return core.recheck(sealed, result, **kw)
        return SimpleNamespace(recheck=recheck)
    return load


def test_inputs_changed_while_rechecking_are_invalid_without_a_recheck_record(staged) -> None:
    approve(staged)
    outcome = run_rr(staged, load_core=_core_that(lambda sealed: (sealed / "late.json").write_text("{}")))
    assert outcome.status == "invalid" and outcome.public["input_problems"] == ["main_sealed"]
    assert outcome.public["recheck_sha256"] is None and outcome.public["mismatches"] is None
    assert not (staged["tmp"] / "recheck" / "sealed" / RR.RECHECK_NAME).exists()


def test_a_worker_exception_is_a_failure_with_only_the_category(staged, capsys) -> None:
    approve(staged)

    def boom(sealed):
        raise RuntimeError("secret value 0.123")
    outcome = run_rr(staged, load_core=_core_that(boom))
    assert outcome.public == {"prereg_sha256": DIGEST, "step": "recheck", "status": "failed", "category": "exception"}
    assert "secret" not in capsys.readouterr().out
    assert (staged["tmp"] / "recheck" / "sealed" / "worker_failure.json").exists()
    acc, files = raccept(staged, commit=False)
    assert acc["outcome_class"] == "failed" and acc["failure_category"] == "exception"
    assert files[S3.attempt_name("recheck", DIGEST, "failed")] == \
        (staged["local"] / S3.attempt_name("recheck", DIGEST, "failed")).read_bytes()


def test_the_time_limit_stops_the_recheck_as_a_resource_limit_failure(staged) -> None:
    approve(staged)
    outcome = run_rr(staged, fixed=H.make_test_fixed(independent_recheck=0.05),
                     load_core=_core_that(lambda sealed: time.sleep(30)))
    assert outcome.status == "failed" and outcome.public["category"] == "resource_limit"


def test_a_child_process_of_the_recheck_makes_it_fail(staged) -> None:
    approve(staged)
    outcome = run_rr(staged, load_core=_core_that(lambda sealed: subprocess.Popen(["sleep", "5"])))
    assert outcome.status == "failed" and outcome.public["category"] == "exception"


@pytest.mark.parametrize("suffix", [".completed.json", "public_report.json"])
def test_a_local_write_failure_after_the_canonical_result_is_unconfirmed(staged, monkeypatch, suffix) -> None:
    approve(staged)
    real = RR.G.write_exclusive

    def failing(path, data, **kw):
        if str(path).endswith(suffix):
            raise OSError("disk")
        return real(path, data, **kw)
    monkeypatch.setattr(RR.G, "write_exclusive", failing)
    outcome = run_rr(staged)
    assert outcome.status == "unconfirmed" and outcome.exit_code == RR.EXIT_UNCONFIRMED and outcome.public is None


def test_main_prints_only_the_public_report_and_checks_its_arguments(staged, capsys, monkeypatch) -> None:
    approve(staged)
    ctx = rctx(staged, main_sealed=None, analysis_sealed=None)
    original = RR.run_recheck
    monkeypatch.setattr(RR, "run_recheck", lambda decl, fixed, digest, out, ctx_:
                        original(decl, H.make_test_fixed(), digest, out, ctx_))
    inputs = ["--main-input", str(main_in(staged)), "--analysis-input", str(analysis_in(staged))]
    code = RR.main(["--execute", "--out", str(staged["tmp"] / "m"), *inputs], ctx=ctx)
    printed = capsys.readouterr().out.strip().splitlines()
    assert code == RR.EXIT_DONE and len(printed) == 1 and json.loads(printed[0])["status"] == "completed"
    assert set(json.loads(printed[0])) == RR.PUBLIC_KEYS
    t = staged["tmp"]
    assert RR.main(["--execute", "--out", str(t / "a")], ctx=ctx) == RR.EXIT_REFUSED                  # 入力がない
    assert RR.main(["--execute", "--out", str(t / "b"), "--input", str(t), *inputs], ctx=ctx) == RR.EXIT_REFUSED
    assert RR.main(["--publish", "--out", str(t / "c")], ctx=ctx) == RR.EXIT_REFUSED                  # --input がない
    assert RR.main(["--publish", "--execute", "--input", str(t), "--out", str(t / "d")], ctx=ctx) == RR.EXIT_REFUSED
    assert RR.main(["--publish", "--input", str(t), "--out", str(t / "e"), *inputs], ctx=ctx) == RR.EXIT_REFUSED
    assert RR.main(["--out", str(t / "f"), *inputs], ctx=ctx) == RR.EXIT_DONE                         # --execute なし
    capsys.readouterr()


def test_publication_needs_the_external_acceptance_on_main_and_the_same_seal(staged) -> None:
    approve(staged)
    outcome = run_rr(staged)
    assert outcome.status == "completed"
    sealed = staged["tmp"] / "recheck" / "sealed"
    with pytest.raises(RR.AttemptRefused):                     # 外部の受理が main にない
        RR.publish_recheck(sealed, staged["tmp"] / "p1.json", DIGEST, rctx(staged))
    raccept(staged)
    with pytest.raises(RR.AttemptRefused):                     # 別の封印
        RR.publish_recheck(analysis_in(staged), staged["tmp"] / "p2.json", DIGEST, rctx(staged))
    with pytest.raises(RR.AttemptRefused):                     # 作業木の中
        RR.publish_recheck(sealed, staged["work"] / "p3.json", DIGEST, rctx(staged))
    assert RR.publish_recheck(sealed, staged["tmp"] / "p4.json", DIGEST, rctx(staged))["status"] == "published"
    assert not (staged["tmp"] / "p1.json").exists() and not (staged["tmp"] / "p2.json").exists()


def _input_spies(monkeypatch) -> tuple[list, list, list]:
    """口の親のプロセスで、ファイルの SHA-256 を取った道と、封印の SHA-256 を取った場所を記録する（fork の子は記録しない）。"""
    hashed, digested, cores = [], [], []
    real_file, real_digest = RR.G.sha256_file, RR.G.Sealed.digest

    def file_spy(path, *a, **k):
        hashed.append(Path(path).absolute())
        return real_file(path, *a, **k)

    def digest_spy(self):
        digested.append(Path(self.path).absolute())
        return real_digest(self)
    monkeypatch.setattr(RR.G, "sha256_file", file_spy)
    monkeypatch.setattr(RR.G.Sealed, "digest", digest_spy)
    return hashed, digested, cores


def test_the_inputs_are_hashed_only_after_the_claim_by_the_worker(staged, monkeypatch) -> None:
    approve(staged)
    hashed, digested, _ = _input_spies(monkeypatch)
    outcome = run_rr(staged)
    assert outcome.status == "completed"
    inputs = (main_in(staged), analysis_in(staged))
    assert not [p for p in digested + hashed if any(p == i or i in p.parents for i in inputs)]   # 親は入力を読まない
    claim = json.loads((staged["local"] / S3.claim_name("recheck", DIGEST)).read_text())
    assert claim["inputs"] == RR.inputs_on_main(RR.S3.Git(staged["work"]), DIGEST)                # 期待の値を札に結ぶ


def test_a_wrong_input_after_the_claim_is_invalid_and_uses_up_the_one_attempt(staged) -> None:
    approve(staged)
    shutil.copytree(analysis_in(staged), staged["tmp"] / "other")          # 形は封印だが、本番の封印ではない
    outcome = run_rr(staged, main_sealed=staged["tmp"] / "other")
    assert outcome.status == "invalid" and outcome.public["input_problems"] == ["main_sealed"]
    assert outcome.public["recheck_sha256"] is None and outcome.public["mismatches"] is None
    assert not (staged["tmp"] / "recheck" / "sealed" / RR.RECHECK_NAME).exists()
    with pytest.raises(RR.AttemptRefused):                                 # 正しい入力でも、もう走らない
        run_rr(staged, out="again")


def test_a_changed_first_claim_is_found_at_external_acceptance(staged) -> None:
    """初めの札の commit の claim.json のバイトが結末の札と違う（JSON としては同じ）とき、受理の C5 で見つける。"""
    approve(staged)
    assert run_rr(staged).status == "completed"
    work, ref = staged["work"], S3.claim_ref("recheck", DIGEST)
    claim_path = staged["local"] / S3.claim_name("recheck", DIGEST)
    attempt_path = staged["local"] / S3.attempt_name("recheck", DIGEST, "completed")
    claim, attempt = json.loads(claim_path.read_text()), json.loads(attempt_path.read_text())
    H._git(work, "fetch", "--quiet", "origin", f"+{ref}:refs/remotes/origin/recheck-claim")
    other = staged["tmp"] / "claim_other.json"
    other.write_bytes(G.Git(work).show(claim["shared_claim_commit"], "claim.json") + b"\n")
    blob = H._git(work, "hash-object", "-w", str(other))
    tree = subprocess.run(["git", "-C", str(work), "mktree"], input=f"100644 blob {blob}\tclaim.json\n",
                          capture_output=True, text=True, check=True).stdout.strip()
    first = H._git(work, "commit-tree", tree, "-p", claim["head"], "-m", "claim")
    tip = H._git(work, "commit-tree", f"{attempt['shared_attempt_commit']}^{{tree}}", "-p", first, "-m", "result")
    H._git(work, "push", "--quiet", "--force", "origin", f"{tip}:{ref}")
    for path, data in ((claim_path, claim | {"shared_claim_commit": first}),
                       (attempt_path, attempt | {"shared_attempt_commit": tip})):
        path.chmod(0o600)
        path.write_text(json.dumps(data, ensure_ascii=False))
    acc, _files = raccept(staged, commit=False)
    assert acc["outcome_class"] == "not_accepted"
    assert sorted(k for k, v in acc["checks"].items() if v is not True) == ["C5"]


def test_a_published_recheck_hash_that_does_not_match_the_sealed_file_is_not_accepted(staged, monkeypatch) -> None:
    """道具の誤りの代わり：公開の報告の検算の記録の SHA-256 だけが、封印の実のファイルと違う（記録どうしは一貫している）。"""
    approve(staged)
    real = RR.public_report

    def wrong_hash(digest, status, **kw):
        if kw.get("recheck_sha256"):
            kw["recheck_sha256"] = "f" * 64
        return real(digest, status, **kw)
    monkeypatch.setattr(RR, "public_report", wrong_hash)
    outcome = run_rr(staged)
    assert outcome.status == "completed" and outcome.public["recheck_sha256"] == "f" * 64
    acc, _files = raccept(staged, commit=False)
    assert acc["outcome_class"] == "not_accepted"
    assert sorted(k for k, v in acc["checks"].items() if v is not True) == ["C6"]


def test_the_monitor_does_not_resolve_an_aliased_input_and_does_not_start(rrepo, monkeypatch) -> None:
    t = rrepo["tmp"]
    (t / "real" / "sealed").mkdir(parents=True)
    (t / "real" / "sealed" / "x.json").write_text("{}")
    (t / "via").symlink_to(t / "real")
    (t / "ai").mkdir()
    supervised = []
    monkeypatch.setattr(RR.MON, "preflight", lambda *a: None)
    monkeypatch.setattr(RR.MON, "_supervise", lambda *a: supervised.append(a) or 0)
    record = t / "rec"
    code = RR.monitor(["--repo", str(rrepo["work"]), "--out", str(t / "out"), "--main-input", str(t / "via" / "sealed"),
                       "--analysis-input", str(t / "ai"), "--record", str(record)])
    ext = json.loads((record / "external.json").read_text())
    assert code == MON.EXIT_REFUSED and supervised == [] and ext["started"] is False
    assert "symlink" in ext["refused"] and str(t / "via" / "sealed") in ext["command"]       # 子に渡す道を置き換えない


ACCEPT_CHANGES = {   # 変える欄 → 偽になる C（ほかは真のまま）
    "monitor_stderr": ({"monitor_stderr": b"x"}, ["C1"]), "monitor_exit": ({"monitor_exit": MON.EXIT_NOT_CLEAN}, ["C1"]),
    "remnants": ({"remnants": (1, 0)}, ["C1"]), "command": ({"command": ["python3", "-I", "other.py"]}, ["C3"]),
    "runner": ({"runner_sha256": "0" * 64}, ["C3"]), "step": ({"step": "analysis"}, ["C3"]),
    "fixed_sha256": ({"fixed_sha256": "0" * 64}, ["C3"]),                       # 監督した時の固定の設計
    "limits": ({"limits": {**RR.monitor_limits(FIXED), "deadline_seconds": 7200.0}}, ["C3"]),   # 監督した時の上限
    "disk_scope": ({"disk_scope": ["/"]}, ["C3"]),                              # 監督した時のディスクの範囲
    "external": ({"external": {}}, None)}


@pytest.mark.parametrize("change", sorted(ACCEPT_CHANGES))
def test_the_external_acceptance_of_the_recheck_follows_the_fixed_rules(staged, change) -> None:
    approve(staged)
    assert run_rr(staged).status == "completed"
    kw, want_failed = ACCEPT_CHANGES[change]
    acc, files = raccept(staged, commit=False, **kw)
    want = "monitor_abnormal" if change == "external" else "not_accepted"
    assert acc["outcome_class"] == want and acc["accepted"] is False
    if want_failed is not None:
        assert sorted(k for k, v in acc["checks"].items() if v is not True) == want_failed
    assert S3.attempt_name("recheck", DIGEST, "completed") not in files
    acc, _files = raccept(staged, commit=False)
    assert acc["outcome_class"] == "accepted_completed"


def test_public_reports_have_only_the_fixed_fields() -> None:
    sha = "a" * 64
    ok = RR.public_report(DIGEST, "completed", result_sha256=sha, recheck_sha256=sha, mismatches=0)
    assert set(ok) == RR.PUBLIC_KEYS and RR.public_ok(ok, DIGEST)
    assert RR.public_report(DIGEST, "invalid", result_sha256=sha, recheck_sha256=sha, mismatches=3)["mismatches"] == 3
    assert RR.public_report(DIGEST, "invalid", result_sha256=sha, input_problems=["identity"])["recheck_sha256"] is None
    assert RR.public_report(DIGEST, "failed", category="resource_limit") == \
        {"prereg_sha256": DIGEST, "step": "recheck", "status": "failed", "category": "resource_limit"}
    bad = [dict(status="completed", mismatches=1), dict(status="invalid", mismatches=0), dict(mismatches=True),
           dict(mismatches=-1), dict(recheck_sha256=None), dict(result_sha256="0"), dict(input_problems=["other"]),
           dict(input_problems=["identity"]), dict(status="unconfirmed")]
    for change in bad:
        args = {"status": "completed", "result_sha256": sha, "recheck_sha256": sha, "mismatches": 0} | change
        with pytest.raises(ValueError):
            RR.public_report(DIGEST, args.pop("status"), **args)
    assert not RR.public_ok({**ok, "checks": 10}, DIGEST) and not RR.public_ok({**ok, "mismatches": False}, DIGEST)


def test_the_monitor_supervises_the_real_runner_and_its_refusal_is_refused_before_claim(rrepo, monkeypatch) -> None:
    """monitor の口を、一時の正本の実物の口で通す（正本でない origin なので札の前に拒む。preflight の空きの確かめだけを除く）。"""
    t = rrepo["tmp"]
    mi, ai, out, record = t / "mi", t / "ai", t / "out", t / "rec"
    mi.mkdir()
    ai.mkdir()
    monkeypatch.setattr(RR.MON, "preflight", lambda *a: None)
    code = RR.monitor(["--repo", str(rrepo["work"]), "--out", str(out), "--main-input", str(mi),
                       "--analysis-input", str(ai), "--record", str(record)])
    ext = json.loads((record / "external.json").read_text())
    assert ext["started"] is True and ext["exit_code"] == RR.EXIT_REFUSED and ext["step"] == "recheck"
    assert ext["tool_stdout_category"] == "empty" and ext["tool_stderr_category"] == "tool_refusal_line"
    assert ext["command"][1:] == RR.recheck_command(rrepo["work"], out, mi, ai, True)[1:]
    assert ext["disk_scope"] == [str(p) for p in RR._scopes(rrepo["work"], out, record, mi, ai)]
    assert ext["limits"]["deadline_seconds"] == 3600.0 and ext["runner_sha256"] == G.sha256_file(EXP / "run_recheck_0045.py")
    (t / "e").write_text("")
    assert RR.main(["accept", "--repo", str(rrepo["work"]), "--record", str(record), "--out", str(out),   # 受理の口
                    "--main-input", str(mi), "--analysis-input", str(ai), "--monitor-exit", str(code),
                    "--monitor-stdout", str(t / "e"), "--monitor-stderr", str(t / "e"), "--dest", str(t / "acc")]) == 0
    acc = json.loads((t / "acc" / "acceptance.json").read_text())
    assert acc["outcome_class"] == "refused_before_claim" and acc["canonical_state"] == "absent"
    assert set(acc) == S3.EXTERNAL_KEYS and not (t / "acc" / "records_for_main").exists()


@pytest.mark.parametrize("where,expected", [("none", "refused_before_claim"), ("first", "unconfirmed"),
                                            ("recheck", "unconfirmed")])
def test_the_recheck_acceptance_does_not_depend_on_where_a_read_error_happens(rrepo, monkeypatch, where,
                                                                               expected) -> None:
    """独立の検算の受理の回帰（③ の審査 A）：実物の口が札の前に拒んだ記録で、残りの確かめの読みの誤りが最初の stat でも
    読み直しの stat でも分類は同じ（読めない → 札の前の拒否にしない）。誤りがなく消えたときだけ refused_before_claim。"""
    t = rrepo["tmp"]
    mi, ai, out, record = t / "mi", t / "ai", t / "out", t / "rec"
    mi.mkdir()
    ai.mkdir()
    monkeypatch.setattr(RR.MON, "preflight", lambda *a: None)
    code = RR.monitor(["--repo", str(rrepo["work"]), "--out", str(out), "--main-input", str(mi),
                       "--analysis-input", str(ai), "--record", str(record)])
    (t / "e").write_text("")
    leader, remnants = H.session_with_read_error(monkeypatch, RR.MON, where)
    try:
        acc, _files = RR.acceptance(repo=rrepo["work"], record=record, out=out, main_in=mi, analysis_in=ai,
                                   monitor_exit=code, monitor_stdout=t / "e", monitor_stderr=t / "e",
                                   git=RR.S3.Git(rrepo["work"]), remnants=remnants, attempts_dir=rrepo["local"])
    finally:
        H._stop(leader)
    assert acc["outcome_class"] == expected and acc["canonical_state"] == "absent"
    assert acc["supervision"]["remnants_external_readable"] is (where == "none")


@pytest.mark.parametrize("scenario,expected", [
    ("both_missing_then_gone", "refused_before_claim"), ("initial_one_sided", "unconfirmed"),
    ("initial_both_over", "unconfirmed"), ("recheck_values_then_exit", "unconfirmed")])
def test_the_recheck_acceptance_keeps_values_read_before_the_process_ended(rrepo, monkeypatch, scenario,
                                                                            expected) -> None:
    """独立の検算の受理の回帰（③ の再審査 6406983700 の 1）：実物の口が札の前に拒んだ記録で、status の値を読んだ直後に
    プロセスが終わって comm が消えても、札の前の拒否にしない。両欄が最初からなく消えたときだけ refused_before_claim。"""
    t = rrepo["tmp"]
    mi, ai, out, record = t / "mi", t / "ai", t / "out", t / "rec"
    mi.mkdir()
    ai.mkdir()
    monkeypatch.setattr(RR.MON, "preflight", lambda *a: None)
    code = RR.monitor(["--repo", str(rrepo["work"]), "--out", str(out), "--main-input", str(mi),
                       "--analysis-input", str(ai), "--record", str(record)])
    (t / "e").write_text("")
    leader, remnants = H.session_with_proc_files(RR.MON, scenario)
    try:
        acc, _files = RR.acceptance(repo=rrepo["work"], record=record, out=out, main_in=mi, analysis_in=ai,
                                    monitor_exit=code, monitor_stdout=t / "e", monitor_stderr=t / "e",
                                    git=RR.S3.Git(rrepo["work"]), remnants=remnants, attempts_dir=rrepo["local"])
    finally:
        H._stop(leader)
    assert acc["outcome_class"] == expected and acc["canonical_state"] == "absent"


# ---- 修正 D：読む封印と書く場所を分ける（monitor の --record・--out、accept の --dest、--publish の --out） ---------------

def snapshot(*roots: Path) -> dict:
    """名前・種類・バイト（ディレクトリと symlink を含み、symlink は辿らない）。手で作った封印だけに使う。"""
    seen = {}
    for root in roots:
        seen[str(root)] = ("root", root.is_dir())
        for dirpath, dirnames, filenames in os.walk(root):
            for n in dirnames + filenames:
                q = Path(dirpath) / n
                seen[str(q)] = ("link", os.readlink(q)) if q.is_symlink() else \
                    ("dir", None) if q.is_dir() else ("file", q.read_bytes())
    return seen


def handmade_seals(t: Path) -> tuple[Path, Path]:
    mi, ai = t / "main" / "sealed", t / "analysis" / "sealed"
    for d, name in ((mi, "individual_1.json.gz"), (ai, "analysis_result.json")):
        d.mkdir(parents=True)
        (d / name).write_bytes(b"handmade " + name.encode())
    return mi, ai


MONITOR_TARGETS = {   # 場合 → (--record, --out)。t は一時の場所、mi・ai は手で作った封印
    "record_in_main": lambda t, mi, ai: (mi / "new-monitor", t / "out"),
    "record_is_analysis": lambda t, mi, ai: (ai, t / "out"),
    "record_via_symlink": lambda t, mi, ai: (_link(t / "lnk", mi) / "rec", t / "out"),
    "record_dangling_symlink": lambda t, mi, ai: (_link(t / "dang", mi / "rec"), t / "out"),
    "record_in_out": lambda t, mi, ai: (t / "out" / "rec", t / "out"),
    "out_in_analysis": lambda t, mi, ai: (t / "rec", ai / "out"),
    "out_via_symlink": lambda t, mi, ai: (t / "rec", _link(t / "lnk2", ai) / "out"),
}


def _link(path: Path, target: Path) -> Path:
    path.symlink_to(target)
    return path


@pytest.mark.parametrize("case", sorted(MONITOR_TARGETS))
def test_the_monitor_refuses_a_record_or_out_overlapping_an_input_before_writing(rrepo, monkeypatch, capsys, case) -> None:
    t = rrepo["tmp"] / "d"
    mi, ai = handmade_seals(t)
    record, out = MONITOR_TARGETS[case](t, mi, ai)
    called = []
    monkeypatch.setattr(RR.MON, "preflight", lambda *a: called.append("preflight"))
    monkeypatch.setattr(RR.MON, "_supervise", lambda *a: called.append("supervise") or 0)
    before, refs = snapshot(t), claim_refs(rrepo)
    code = RR.monitor(["--repo", str(rrepo["work"]), "--out", str(out), "--main-input", str(mi),
                       "--analysis-input", str(ai), "--record", str(record)])
    assert code == MON.EXIT_REFUSED and called == [] and capsys.readouterr().err.startswith("走らせない：")
    assert snapshot(t) == before and claim_refs(rrepo) == refs                # 名前・バイト不変、新しいものも札もない


ACCEPT_TARGETS = {   # 場合 → --dest。--out の中に検算の封印、--record に monitor の記録がある
    "in_main": lambda t, mi, ai: mi / "new-accept", "in_analysis": lambda t, mi, ai: ai / "new-accept",
    "in_recheck_seal": lambda t, mi, ai: t / "out" / "sealed" / "new-accept", "is_main": lambda t, mi, ai: mi,
    "via_symlink": lambda t, mi, ai: _link(t / "lnk", t / "out" / "sealed") / "acc",
    "dangling_symlink": lambda t, mi, ai: _link(t / "dang", ai / "acc"), "in_record": lambda t, mi, ai: t / "rec" / "acc",
}


@pytest.mark.parametrize("case", sorted(ACCEPT_TARGETS))
def test_accept_refuses_a_dest_inside_a_seal_or_its_inputs_before_writing(rrepo, capsys, case) -> None:
    t = rrepo["tmp"] / "d"
    mi, ai = handmade_seals(t)
    (t / "out" / "sealed").mkdir(parents=True)
    (t / "out" / "sealed" / RR.RECHECK_NAME).write_bytes(b"handmade recheck")
    (t / "rec").mkdir()
    (t / "rec" / "external.json").write_text("{}")
    (t / "e").write_text("")
    dest = ACCEPT_TARGETS[case](t, mi, ai)
    before, refs = snapshot(t), claim_refs(rrepo)
    code = RR.main(["accept", "--repo", str(rrepo["work"]), "--record", str(t / "rec"), "--out", str(t / "out"),
                    "--main-input", str(mi), "--analysis-input", str(ai), "--monitor-exit", "0",
                    "--monitor-stdout", str(t / "e"), "--monitor-stderr", str(t / "e"), "--dest", str(dest)])
    assert code == RR.EXIT_REFUSED and capsys.readouterr().err.startswith("受理しない：")
    assert snapshot(t) == before and claim_refs(rrepo) == refs


def test_publication_refuses_an_out_inside_the_recheck_seal_before_writing(staged) -> None:
    approve(staged)
    assert run_rr(staged).status == "completed"
    raccept(staged)
    t, sealed = staged["tmp"], staged["tmp"] / "recheck" / "sealed"
    targets = {"in_seal": sealed / "new.json", "is_seal": sealed, "existing_file": sealed / RR.RECHECK_NAME,
               "via_symlink": _link(t / "lnk", sealed) / "new.json", "dangling_symlink": _link(t / "dang", sealed / "x.json")}
    git = G.Git(staged["work"])
    for case, dest in targets.items():
        before, refs, head = snapshot(sealed, staged["local"]), claim_refs(staged), git.out("rev-parse", "HEAD")
        with pytest.raises(RR.AttemptRefused):
            RR.publish_recheck(sealed, dest, DIGEST, rctx(staged))
        assert snapshot(sealed, staged["local"]) == before, case
        assert claim_refs(staged) == refs and git.out("rev-parse", "HEAD") == head, case
    assert RR.publish_recheck(sealed, t / "outside" / "recheck.json", DIGEST, rctx(staged))["status"] == "published"


def test_ordinary_external_write_targets_are_not_refused(tmp_path) -> None:
    mi, ai = handmade_seals(tmp_path)
    assert RR.write_target_problems(tmp_path / "rec", [mi, ai, tmp_path / "out"], "--record") == []
    assert RR.write_target_problems(tmp_path / "out", [mi, ai], "--out", must_not_exist=False) == []
    assert RR.write_target_problems(tmp_path / "pub" / "r.json", [tmp_path / "recheck" / "sealed"], "--out") == []
    assert RR.write_target_problems(tmp_path / "main" / "sealed-other", [mi], "--record") == []      # 名前が似ているだけ


def test_the_runner_uses_the_fixed_limits_and_files() -> None:
    lim = RR.limits_for(FIXED)
    assert (lim.wall_seconds, lim.rss_per_process, lim.rss_total, lim.disk_bytes) == (3600.0, 2 * 1024 ** 3,
                                                                                      4 * 1024 ** 3, 10 ** 9)
    assert RR.monitor_limits(FIXED) == {**MON.limits_of(FIXED, "analysis"), "deadline_seconds": 3600.0}
    assert RR.RECHECK_FILES == ("experiments/0045_k4_forward_gate/recheck_0045.py",
                                "experiments/0045_k4_forward_gate/run_recheck_0045.py",
                                "tests/integration/test_k4_recheck_0045.py")
    assert not set(RR.RECHECK_FILES) & set(S3.TOOL_FILES)            # ③ の道具の組（凍結）は変えない
    assert RR.CLAIM_REF_FORM.match(S3.claim_ref("recheck", DIGEST))
    assert S3.step_record_pattern("recheck").match(S3.attempt_name("recheck", DIGEST, "completed"))
