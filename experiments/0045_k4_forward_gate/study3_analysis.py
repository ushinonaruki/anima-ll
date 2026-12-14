"""実験 0045 ③ の量・判定・必ず報告する記述（fixed_before_gate.json v0.2 の judgments・zero_and_undefined_categories・
required_descriptions、study3_preregistration.json v0.2 の structural_silence・thresholds）。

保存した生の記録（study3_measure.py の 1 個体の記録）だけから、分数で正確に計算する。判定は J_T^{W_R}・J_T^{W_C} の二つだけで、
ほかはどれも記述（検定しない）。I・S・E_T・重みの量は判定しない。量は、操作の確認（study3_checks.py）が全個体で通った後にだけ
計算する（study3.py の解析の段。無効なら呼ばない）。
"""

import importlib.util
import json
import math
import statistics
import struct
import sys
from collections import Counter
from collections.abc import Mapping
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent


def shared_module(name: str, path: Path):
    """同じ道具のファイルを、一つのプロセスで一度だけ読む（測定・確認・解析が同じ部品を共有する）。"""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        del sys.modules[name]
        raise
    return module


M = shared_module("study3_measure_0045", HERE / "study3_measure.py")
BODIES, RERUNS, CLONES, GROUPS, RULES, WORLD_GROUP = M.BODIES, M.RERUNS, M.CLONES, M.GROUPS, M.RULES, M.WORLD_GROUP
PREREG_PATH = HERE / "study3_preregistration.json"
WORLDS = ("W_C", "W_R")
SIGNS = ("+", "-", "0")
CLASSES = ("undefined", "structural_zero", "structural_identity", "both_zero", "cancellation", "plus", "minus")
J_OUTCOMES = ("undeterminable", "plus", "minus", "not_established")
LAMBDA = Fraction(17, 20)              # 力学の λ（設計図の decay 0.85。札の E と g の計算だけに使う）
W_MAX = Fraction(1, 100)               # w_max ＝ α ＝ 0.01
LABEL_MARGIN = Fraction(1, 10 ** 9)    # labeling_rule の余裕
MIN_M = 10                             # m≠ ＜ 10 は判定不能
ALPHA_PER_DIRECTION = Fraction(1, 80)  # 0.0125（ボンフェローニで各 両側 0.025）


# ---- 閾値 k(m)（事前登録の thresholds） ------------------------------------------------------------------------

def binom_upper_tail(m: int, k: int) -> Fraction:
    return Fraction(sum(math.comb(m, j) for j in range(k, m + 1)), 2 ** m)


def k_of_m(m: int) -> int:
    """P(Bin(m, 1/2) ≥ k) ≤ 0.0125 の最小の k（分数で厳密に）。"""
    return next(k for k in range(m + 2) if k > m or binom_upper_tail(m, k) <= ALPHA_PER_DIRECTION)


def k_table(prereg: Mapping) -> dict[int, int]:
    """事前登録の表（[m の下端, m の上端, k]）を m → k に展開し、10〜200 のすべてで二項の計算と同じことを確かめる。"""
    table = {}
    for lo, hi, k in prereg["thresholds"]["table_runs"]:
        for m in range(lo, hi + 1):
            if m in table:
                raise ValueError(f"閾値の表の m ＝ {m} が重なる")
            table[m] = k
    if sorted(table) != list(range(MIN_M, 201)) or any(table[m] != k_of_m(m) for m in table):
        raise ValueError("閾値の表が、10〜200 のすべてで二項の計算と同じではない")
    return table


def load_prereg() -> dict:
    return json.loads(PREREG_PATH.read_text(encoding="utf-8"))


# ---- 命題 S-1・S-1-K4 の札（事前登録の structural_silence） -----------------------------------------------------

def silence_bounds() -> dict[str, Fraction]:
    """E^{W_C}・E^{W_R}（S-1-K4）と K3 の E_S（S-1）を、λ ＝ 17/20、w_max ＝ 1/100 の有理数のまま計算する。"""
    lam = LAMBDA
    return {
        "W_C": W_MAX * ((1 + lam ** 4) / (1 - lam ** 23) + 3 / (1 - lam ** 6)),
        "W_R": W_MAX * (1 / (1 - lam ** 41) + 1 / (1 - lam ** 23) + 3 / (1 - lam ** 6)),
        "K3": W_MAX * ((1 + lam ** 4) / (1 - lam ** 23) + 2 / (1 - lam ** 7)),
    }


def silence_label(unit_state: Mapping, bound: Fraction) -> bool:
    """labeling_rule：出生の θ・c（記録の binary64 の値そのものの有理数）で g ＝ c／(1 − λ) − θ を計算し、
    g ＜ −E − 10⁻⁹ のときだけ札を付ける。力学の値が設計図の形でなければ（θ・c を正確に得られない）札を付けない。"""
    d = unit_state.get("dynamics") if isinstance(unit_state, Mapping) else None
    if not isinstance(d, Mapping) or d.get("decay_per_second") != 0.85 or d.get("refractory_pulses") != 0:
        return False
    theta, c = d.get("threshold"), d.get("intrinsic_drive_per_second")
    if not all(isinstance(v, float) and math.isfinite(v) for v in (theta, c)):
        return False
    g = Fraction(c) / (1 - LAMBDA) - Fraction(theta)
    return g < -bound - LABEL_MARGIN


# ---- 1 個体の量 ------------------------------------------------------------------------------------------------

def sign(x) -> str:
    return "+" if x > 0 else ("-" if x < 0 else "0")


def counts(layer_a: list, lo: int, hi: int) -> dict[str, int]:
    outs = Counter(r["outcome"] for r in layer_a if lo <= r["window"] <= hi)
    return {"windows": sum(outs.values()), "A1": outs["A1"], "A2": outs["A2"], "decided": outs["A1"] + outs["A2"],
            "tie": outs["tie"], "none": outs["none"]}


def share(c: Mapping) -> Fraction | None:
    """s ＝ #A1／n_U（n_U ＝ 決まった窓の数）。n_U ＝ 0 なら定まらない（0 にしない）。"""
    return Fraction(c["A1"], c["decided"]) if c["decided"] else None


def k_star(layer_a: list, e: int) -> int | None:
    """E の最初の決まった窓（窓 1〜e の中。なければ None）。"""
    return next((r["window"] for r in layer_a if r["window"] <= e and r["outcome"] in RULES), None)


def _sub(a, b):
    return None if a is None or b is None else a - b


def _add(a, b):
    return None if a is None or b is None else a + b


def arm_for_weights(c: str, weights_rule: str) -> str:
    """背景 c の複製で、W^{W,weights_rule} を持つ腕（自分の規則なら Wc、もう一方なら Wd）。"""
    return "Wc" if weights_rule == c else "Wd"


def quantities(s: Mapping[str, Fraction | None]) -> dict:
    """固定の設計の T_definition・I_definition・S（required_descriptions）。s は複製の系の名 → 窓 26〜50 の s。

    T^{W,(c)} ＝ s(G^{W,c}[W^{W,A1}]) − s(G^{W,c}[W^{W,A2}])、T^W ＝ T^{W,(A1)} ＋ T^{W,(A2)}（四つの s がすべて定まるときだけ）。
    S^{W,(c)} ＝ s(G^{W,c}[X1]) − s(G^{W,c}[X2])。I ＝ T^{W_R} − T^{W_C}、I^{(c)} ＝ T^{W_R,(c)} − T^{W_C,(c)}。
    """
    out: dict = {"T": {}, "S": {}}
    for w in WORLDS:
        g = WORLD_GROUP[w]
        t = {c: _sub(s[f"G_{g}_{c}_{arm_for_weights(c, 'A1')}"], s[f"G_{g}_{c}_{arm_for_weights(c, 'A2')}"]) for c in RULES}
        x = {c: _sub(s[f"G_{g}_{c}_X1"], s[f"G_{g}_{c}_X2"]) for c in RULES}
        out["T"][w] = t | {"sum": _add(t["A1"], t["A2"])}
        out["S"][w] = x | {"sum": _add(x["A1"], x["A2"])}
    out["I"] = {k: _sub(out["T"]["W_R"][k], out["T"]["W_C"][k]) for k in ("sum", "A1", "A2")}
    return out


def classify(total, parts: Mapping, k: int | None, identity: bool) -> str:
    """T の区分（固定の設計の inherit の順）：NA → 構造的な 0（k* なし）→ 構造上の恒等（12 本がビット単位で一致）→ ほかの 0
    （両方 0・打ち消し）→ ＋・−。構造的な区分は、T が 0 のときだけ付く（0 でなければ前提の不一致で、OP13 が全体を無効にする）。"""
    if total is None:
        return "undefined"
    if total == 0 and k is None:
        return "structural_zero"
    if total == 0 and identity:
        return "structural_identity"
    return classify_s(total, parts)


def classify_s(total, parts: Mapping) -> str:
    """S の区分：NA → 0（両方 0・打ち消し）→ ＋・−。S には構造の札を付けない（X1・X2 は人工の端なので、自然な重みの恒等や
    k* なしは、S が 0 であることを導かない）。"""
    if total is None:
        return "undefined"
    if total == 0:
        return "both_zero" if all(parts[c] == 0 for c in RULES) else "cancellation"
    return "plus" if total > 0 else "minus"


def bitwise_equal(a: Mapping[str, float], b: Mapping[str, float]) -> bool:
    """二つの重みの組が、同じ辺の組で、各値の binary64 のビット列（struct の '<d'）がすべて同じ（数の等しさではない。
    0.0 と −0.0 は違う。NaN は数でないので一致としない）。"""
    if set(a) != set(b):
        return False
    for k in a:
        x, y = a[k], b[k]
        if not (isinstance(x, float) and isinstance(y, float)) or math.isnan(x) or math.isnan(y):
            return False
        if struct.pack("<d", x) != struct.pack("<d", y):
            return False
    return True


def role_names(roles_k4: Mapping) -> dict[str, str]:
    return {roles_k4["cue"]: "C", roles_k4["source1"]: "S1", roles_k4["source2"]: "S2", roles_k4.get("result") or "s4": "R"}


def cid_of(a: str, b: str) -> str:
    return f"{a}.main->{b}"


def _ends(connection_id: str) -> tuple[str, str]:
    a, b = connection_id.split(".main->")
    return a, b


def weights_by_role(weights: Mapping[str, float], roles: Mapping) -> dict[str, Fraction]:
    """接続の ID → 値を、役の名（"C->S1" など。K3 では R がない）→ 正確な分数にする。"""
    names = role_names(roles)
    return {f"{names[a]}->{names[b]}": Fraction(v) for a, b, v in ((*_ends(k), v) for k, v in weights.items())}


def delta_c(w_a1: Mapping[str, Fraction], w_a2: Mapping[str, Fraction]) -> dict:
    """δ_C ＝ q_1 − q_2、q_j ＝ a_j^{A1} − a_j^{A2}（a_j は C → 源 j の重み）。"""
    q1 = w_a1["C->S1"] - w_a2["C->S1"]
    q2 = w_a1["C->S2"] - w_a2["C->S2"]
    return {"q1": q1, "q2": q2, "delta": q1 - q2}


def delta_r(w_a1: Mapping[str, Fraction], w_a2: Mapping[str, Fraction]) -> dict:
    """δ_R ＝ r_1 − r_2、r_j ＝ b_j^{A1} − b_j^{A2}（b_j は R → 源 j の重み。δ_C と同じ形）。"""
    r1 = w_a1["R->S1"] - w_a2["R->S1"]
    r2 = w_a1["R->S2"] - w_a2["R->S2"]
    return {"r1": r1, "r2": r2, "delta": r1 - r2}


def delta_zero_kind(d: Mapping, k: int | None, c_edges_bitwise: bool) -> str | None:
    """δ_C の 0 の内訳：構造的な 0（k* なし）、ビット単位の一致（k* あり、C → 源の 2 本が A1 と A2 でビット単位で同じ）、
    数としての一致（q_1 ＝ q_2 ＝ 0 だがビット列が違う。0.0 と −0.0 など）、成分の打ち消し（q_1 ＝ q_2 ≠ 0）。"""
    if d["delta"] != 0:
        return None
    if k is None:
        return "structural_zero"
    if c_edges_bitwise:
        return "bitwise_equal"
    return "numerically_equal" if d["q1"] == 0 and d["q2"] == 0 else "cancellation"


def _fired(activity: list, unit: str, hi: int | None = None) -> int:
    return sum(1 for p, u in activity if u == unit and (hi is None or p <= hi))


def _consequences(world_end: Mapping, lo: int, hi: int) -> int:
    return sum(1 for r in world_end["reserved"] if r[1] == "consequence" and lo <= r[3] <= hi)


def scale(weights: Mapping[str, Fraction], units: list[str]) -> dict:
    """規模の量（設計図から：p・q・欠けた対・d_i・U_i の上限、実際：P_E の各 Unit の内部の入力の和・出力の和・総重み M）。"""
    edges = {_ends(k) for k in weights}
    pairs = {frozenset(e) for e in edges}
    p = sum(1 for pr in pairs if all((a, b) in edges for a in pr for b in pr if a != b))
    d = {u: len({b for a, b in edges if a == u} | {a for a, b in edges if b == u}) for u in units}
    return {
        "p_mutual_pairs": p, "q_one_way_edges": len(pairs) - p,
        "missing_pairs": len(units) * (len(units) - 1) // 2 - len(pairs),
        "degree": d, "input_bound": {u: sum(1 for a, b in edges if b == u) * W_MAX for u in units},
        "input_sum": {u: sum(v for k, v in weights.items() if _ends(k)[1] == u) for u in units},
        "output_sum": {u: sum(v for k, v in weights.items() if _ends(k)[0] == u) for u in units},
        "M": sum(weights.values()), "M_ideal": p * W_MAX,
    }


def individual(run: Mapping) -> dict:
    """1 個体の量（生の記録だけから）。"""
    plan = run["plan"]
    e, k_all = plan["e_windows"], plan["count"]
    p_e = plan["first"] + plan["spacing"] * e - 1
    end = plan["first"] + plan["spacing"] * (k_all - 1) + plan["offset"] + plan["length"] - 1 + plan["delay"]
    bodies, clones, roles = run["bodies"], run["clones"], run["roles"]
    k4, k3 = roles["K4"], roles["K3"]
    cnt = {n: counts(clones[n]["layer_a"], e + 1, k_all) for n in CLONES}
    s = {n: share(cnt[n]) for n in CLONES}
    q = quantities(s)
    ks = {g: k_star(bodies[f"B_{g}_A1"]["layer_a"], e) for g in GROUPS}
    w = run["boundary"]["W"]
    w_equal = {g: bitwise_equal(w[f"B_{g}_A1"], w[f"B_{g}_A2"]) for g in GROUPS}
    wr = {n: weights_by_role(w[n], k4 if n.startswith("B_K4") else k3) for n in BODIES}

    out: dict = {"k_star": ks, "W_equal": w_equal, "counts_U": cnt, "s": s, "T": q["T"], "S": q["S"], "I": q["I"],
                 "class_T": {}, "class_S": {}, "undefined_T": {}, "undefined_S": {}}
    for world in WORLDS:
        g = WORLD_GROUP[world]
        ident = ks[g] is not None and w_equal[g]
        t, x = q["T"][world], q["S"][world]
        out["class_T"][world] = classify(t["sum"], t, ks[g], ident)
        out["class_S"][world] = classify_s(x["sum"], x)
        out["undefined_T"][world] = [f"G_{g}_{c}_{a}" for c in RULES for a in ("Wc", "Wd") if s[f"G_{g}_{c}_{a}"] is None]
        out["undefined_S"][world] = [f"G_{g}_{c}_{a}" for c in RULES for a in ("X1", "X2") if s[f"G_{g}_{c}_{a}"] is None]
    i = q["I"]["sum"]
    out["class_I"] = ("undefined" if i is None else "plus" if i > 0 else "minus" if i < 0 else
                      "both_zero" if q["T"]["W_C"]["sum"] == 0 else "equal_nonzero")

    # 重み（P_E。正確な分数）
    dc = {"W_C": delta_c(wr["B_K4WC_A1"], wr["B_K4WC_A2"]), "W_R": delta_c(wr["B_K4WR_A1"], wr["B_K4WR_A2"]),
          "K3": delta_c(wr["B_K3WC_A1"], wr["B_K3WC_A2"])}
    out["delta_C"] = dc
    def c_bitwise(g: str) -> bool:
        r = k4 if g.startswith("K4") else k3
        edges = [cid_of(r["cue"], r[src]) for src in ("source1", "source2")]
        return bitwise_equal({e: w[f"B_{g}_A1"][e] for e in edges}, {e: w[f"B_{g}_A2"][e] for e in edges})
    out["delta_C_zero"] = {key: delta_zero_kind(dc[key], ks[g], c_bitwise(g))
                           for key, g in (("W_C", "K4WC"), ("W_R", "K4WR"), ("K3", "K3WC"))}
    big = dc["W_R"]["delta"] - dc["W_C"]["delta"]
    out["Delta"] = big
    out["Delta_zero"] = None if big != 0 else ("both_zero" if dc["W_C"]["delta"] == 0 else "equal_nonzero")
    den = dc["W_C"]["delta"]
    out["ratio"] = ({"kind": "defined", "value": abs(big) / abs(den)} if den != 0 else
                    {"kind": "0/0" if big == 0 else "nonzero/0", "value": None})
    out["delta_R"] = {world: delta_r(wr[f"B_{WORLD_GROUP[world]}_A1"], wr[f"B_{WORLD_GROUP[world]}_A2"]) for world in WORLDS}
    diffs = {world: {k: wr[f"B_{WORLD_GROUP[world]}_A1"][k] - wr[f"B_{WORLD_GROUP[world]}_A2"][k]
                     for k in sorted(wr[f"B_{WORLD_GROUP[world]}_A1"])} for world in WORLDS}
    diffs["K3"] = {k: wr["B_K3WC_A1"][k] - wr["B_K3WC_A2"][k] for k in sorted(wr["B_K3WC_A1"])}
    out["edge_diff"] = diffs
    out["f1_complement"] = {key: max(abs(d[f"{a}->{b}"] + d[f"{b}->{a}"]) for a, b in
                                     (k.split("->") for k in d)) for key, d in diffs.items()}

    # 複製の試しの区間で、二つの系（Wc・Wd）の結末が違う窓の数
    out["windows_differ"] = {}
    for world in WORLDS:
        g = WORLD_GROUP[world]
        out["windows_differ"][world] = {
            c: sum(1 for a, b in zip(clones[f"G_{g}_{c}_Wc"]["layer_a"], clones[f"G_{g}_{c}_Wd"]["layer_a"])
                   if a["window"] > e and a["outcome"] != b["outcome"]) for c in RULES}

    # 結果の刺激と発火の数
    names_k4 = role_names(k4)
    out["consequences"] = {n: _consequences(bodies[n]["world_end"], 1, p_e) for n in BODIES}
    out["consequences"] |= {n: _consequences(clones[n]["world_end"], p_e + 1, end) for n in CLONES}
    out["firing"] = {n: {names_k4[u]: _fired(bodies[n]["activity"], u, p_e)
                         for u in (("s1", "s2", "s3", "s4") if n.startswith("B_K4") else ("s1", "s2", "s3"))}
                     for n in BODIES}
    out["scale"] = {n: scale({k: Fraction(v) for k, v in w[n].items()},
                             ["s1", "s2", "s3", "s4"] if n.startswith("B_K4") else ["s1", "s2", "s3"]) for n in BODIES}

    # 札（出生の θ・c から。世界ごと・源ごと）と、それに反する発火（その世界のどの系でも）
    bounds = silence_bounds()
    units0 = {"K4": bodies["B_K4WC_A1"]["sigma_0"]["units"], "K3": bodies["B_K3WC_A1"]["sigma_0"]["units"]}
    labels = {world: {src: silence_label(units0["K4"][k4[src]], bounds[world]) for src in ("source1", "source2")}
              for world in WORLDS}
    labels["K3"] = {src: silence_label(units0["K3"][k3[src]], bounds["K3"]) for src in ("source1", "source2")}
    systems_of = {"W_C": [n for n in (*BODIES, *RERUNS, *CLONES) if "_K4WC_" in n],
                  "W_R": [n for n in (*BODIES, *RERUNS, *CLONES) if "_K4WR_" in n],
                  "K3": [n for n in (*BODIES, *RERUNS) if "_K3WC_" in n]}
    violations = {}
    for key, systems in systems_of.items():
        r = k4 if key != "K3" else k3
        fired = {u for n in systems for _p, u in (bodies.get(n) or clones.get(n))["activity"]}
        violations[key] = sorted(src for src in ("source1", "source2") if labels[key][src] and r[src] in fired)
    out["silence"] = {"labels": labels, "violations": violations}
    return out


# ---- 集計の道具 ------------------------------------------------------------------------------------------------

def clopper_pearson(x: int, n: int, level: float = 0.95) -> tuple[float, float]:
    """Clopper–Pearson の 95% 区間（二項の和の二分法。0036〜0043 と同じ計算。契約テストで 0042 の関数と照らす）。"""
    a = 1 - level

    def cdf(k: int, p: float) -> float:
        return sum(math.comb(n, j) * p ** j * (1 - p) ** (n - j) for j in range(k + 1))

    def solve(f, lo=0.0, hi=1.0) -> float:
        for _ in range(200):
            mid = (lo + hi) / 2
            if f(mid):
                hi = mid
            else:
                lo = mid
        return (lo + hi) / 2

    lower = 0.0 if x == 0 else solve(lambda p: 1 - cdf(x - 1, p) >= a / 2)
    upper = 1.0 if x == n else solve(lambda p: cdf(x, p) <= a / 2)
    return lower, upper


def part(x: int, n: int, denominator: str) -> dict:
    """割合と区間。分母の名を付ける。分母が 0 なら計算しない。"""
    out = {"count": x, "denominator": n, "denominator_name": denominator, "proportion": x / n if n else None}
    out["interval_95"] = list(clopper_pearson(x, n)) if n else None
    return out


def five_numbers(values: list) -> dict | None:
    """最小・四分位・最大（statistics.quantiles の inclusive。値が 1 つならすべてその値、0 なら null。0036〜0043 と同じ）。"""
    if not values:
        return None
    xs = sorted(float(v) for v in values)
    qs = statistics.quantiles(xs, n=4, method="inclusive") if len(xs) >= 2 else [xs[0]] * 3
    return {"count": len(xs), "min": xs[0], "q1": qs[0], "median": qs[1], "q3": qs[2], "max": xs[-1]}


def frac(x: Fraction | None) -> dict | None:
    return None if x is None else {"num": x.numerator, "den": x.denominator, "value": float(x)}


def quantity_table(values: list, n_all: int, classes: list[str] | None = None) -> dict:
    """固定の設計の form_0042_6_1：定まる数、＋・−・0 の数、向きごとの割合（全個体・定まる個体を分母に）と区間、0 でない中の＋の
    割合と区間、分布（値と絶対値）、定まらない数。classes を渡せば区分ごとの数も並べる。"""
    defined = [v for v in values if v is not None]
    c = {sg: sum(1 for v in defined if sign(v) == sg) for sg in SIGNS}
    nz = c["+"] + c["-"]
    out = {"defined": len(defined), "undefined": len(values) - len(defined), "counts": c,
           "proportion_of_all": {sg: part(c[sg], n_all, "all_individuals") for sg in SIGNS},
           "proportion_of_defined": {sg: part(c[sg], len(defined), "defined") for sg in SIGNS},
           "plus_among_nonzero": part(c["+"], nz, "nonzero"),
           "distribution": five_numbers(defined), "abs_distribution": five_numbers([abs(v) for v in defined]),
           "abs_distribution_nonzero": five_numbers([abs(v) for v in defined if v != 0])}
    if classes is not None:
        out["classes"] = {k: classes.count(k) for k in CLASSES}
    return out


def cross(pairs: list[tuple]) -> dict:
    """二つの量の両方が定まる個体の、符号の 9 つの組と、片方だけ定まる数。"""
    both = [(a, b) for a, b in pairs if a is not None and b is not None]
    return {"in_both": len(both), "only_first": sum(1 for a, b in pairs if a is not None and b is None),
            "only_second": sum(1 for a, b in pairs if a is None and b is not None), "neither": sum(1 for a, b in pairs
                                                                                               if a is None and b is None),
            "cells": {f"{x}{y}": sum(1 for a, b in both if sign(a) == x and sign(b) == y) for x in SIGNS for y in SIGNS}}


# ---- 判定（J_T）と E_T ----------------------------------------------------------------------------------------

def judge(classes: list[str], table: Mapping[int, int]) -> dict:
    """J_T^W：T^W ≠ 0 の個体（m≠）の中での＋と−の数の二項の上側。m≠ ＜ 10 は判定不能。数は成否に依らず出す。"""
    plus, minus = classes.count("plus"), classes.count("minus")
    m = plus + minus
    base = {"m_nonzero": m, "m_def": sum(1 for x in classes if x != "undefined"), "plus": plus, "minus": minus,
            "zero": sum(1 for x in classes if x not in ("undefined", "plus", "minus")),
            "undefined": classes.count("undefined")}
    if m < MIN_M:
        return base | {"outcome": "undeterminable", "k": None, "tail_probability_at_k": None}
    k = table[m]
    if k != k_of_m(m):
        raise ValueError(f"事前登録の k({m}) が二項の計算と違う")
    outcome = "plus" if plus >= k else ("minus" if minus >= k else "not_established")
    return base | {"outcome": outcome, "k": k, "tail_probability_at_k": float(binom_upper_tail(m, k))}


def e_t(rows: list[dict], world: str, n_all: int) -> dict:
    """E_T（0042 §4.4 の形。判定ではない。閾値を置かない）。p_nz・p_any は、定まる個体の分母と、全個体（n_all）の分母の両方を、
    分母の名を付けて出す（固定の設計の decision_inputs）。"""
    defined = [r for r in rows if r["class_T"][world] != "undefined"]
    plus = sum(1 for r in defined if r["class_T"][world] == "plus")
    minus = sum(1 for r in defined if r["class_T"][world] == "minus")
    m = plus + minus
    anyc = sum(1 for r in defined if any(r["T"][world][c] != 0 for c in RULES))
    abs_t = [abs(r["T"][world]["sum"]) for r in defined]
    return {"m_def": len(defined), "m_nonzero": m, "n_all": n_all, "p_nz": part(m, len(defined), "defined"),
            "p_nz_of_all": part(m, n_all, "all_individuals"), "p_any": part(anyc, len(defined), "defined"),
            "p_any_of_all": part(anyc, n_all, "all_individuals"), "p_plus": part(plus, len(defined), "defined"),
            "p_minus": part(minus, len(defined), "defined"), "p_dir": part(plus, m, "nonzero"),
            "cancellations": sum(1 for r in defined if r["class_T"][world] == "cancellation"),
            "abs_T": {"defined": five_numbers(abs_t), "nonzero": five_numbers([x for x in abs_t if x != 0])}}


def _undefined_breakdown(rows: list[dict], world: str, key: str = "undefined_T") -> dict:
    und = [r[key][world] for r in rows if r[key][world]]
    return {"count": len(und),
            "by_system": dict(sorted(Counter(name for u in und for name in u).items())),
            "by_number_of_undefined_systems": {str(k): sum(1 for u in und if len(u) == k) for k in range(1, 5)},
            "by_background": {c: sum(1 for u in und if any(f"_{c}_" in n for n in u)) for c in RULES}}


# ---- 全体 ------------------------------------------------------------------------------------------------------

def aggregate(individuals: Mapping[int, dict], prereg: Mapping) -> dict:
    """固定の設計の reporting_order の順の結果（無効でないときだけ呼ぶ）。"""
    table = k_table(prereg)
    seeds = sorted(individuals)
    rows = [individuals[s] for s in seeds]
    n = len(rows)
    out: dict = {"gate": prereg["precondition_gate"]["public_report"], "study3_invalid": False, "individuals": n}
    out["J_T"] = {w: judge([r["class_T"][w] for r in rows], table) for w in ("W_R", "W_C")}
    out["breakdown"] = {w: {k: sum(1 for r in rows if r["class_T"][w] == k) for k in CLASSES} for w in WORLDS}
    out["two_by_two"] = {f"W_C_{a}|W_R_{b}": sum(1 for r in rows
                                                 if (r["T"]["W_C"]["sum"] is not None) == (a == "defined")
                                                 and (r["T"]["W_R"]["sum"] is not None) == (b == "defined"))
                         for a in ("defined", "undefined") for b in ("defined", "undefined")}
    d: dict = {}
    for w in WORLDS:
        g = WORLD_GROUP[w]
        d[f"T_{w}"] = quantity_table([r["T"][w]["sum"] for r in rows], n, [r["class_T"][w] for r in rows]) | {
            "undefined_breakdown": _undefined_breakdown(rows, w)}
        d[f"E_T_{w}"] = e_t(rows, w, n)
        d[f"s_counts_{w}"] = {name: {"A1": [r["counts_U"][name]["A1"] for r in rows],
                                     "n_U": [r["counts_U"][name]["decided"] for r in rows]}
                              for name in CLONES if name.startswith(f"G_{g}_")}
        d[f"T_by_background_{w}"] = {c: quantity_table([r["T"][w][c] for r in rows], n) for c in RULES} | {
            "signs_A1_A2": cross([(r["T"][w]["A1"], r["T"][w]["A2"]) for r in rows])}
        with_k = [r for r in rows if r["k_star"][g] is not None]
        d[f"E_T_with_k_star_{w}"] = e_t(with_k, w, len(with_k))
        nz = [r for r in rows if r["class_T"][w] in ("plus", "minus")]
        d[f"one_window_differences_{w}"] = {
            "T_nonzero": len(nz),
            "both_backgrounds_at_most_one_window": sum(1 for r in nz if all(r["windows_differ"][w][c] <= 1 for c in RULES)),
            "differing_windows": {c: five_numbers([r["windows_differ"][w][c] for r in nz]) for c in RULES}}
        d[f"S_{w}"] = quantity_table([r["S"][w]["sum"] for r in rows], n, [r["class_S"][w] for r in rows]) | {
            "undefined_breakdown": _undefined_breakdown(rows, w, "undefined_S"),
            "by_background": {c: quantity_table([r["S"][w][c] for r in rows], n) for c in RULES},
            "signs_S_T": cross([(r["S"][w]["sum"], r["T"][w]["sum"]) for r in rows]),
            "T_nonzero_with_S_zero_or_undefined": {k: sum(1 for r in rows if r["class_T"][w] in ("plus", "minus")
                                                          and r["class_S"][w] == k)
                                                   for k in ("undefined", "both_zero", "cancellation")},
            "S_classes_by_T_class": {t: {k: sum(1 for r in rows if r["class_T"][w] == t and r["class_S"][w] == k)
                                         for k in ("undefined", "both_zero", "cancellation", "plus", "minus")}
                                     for t in CLASSES},
            "note": "X1・X2 は C ↔ 源の 2 組だけを端に置く。全 12 本の介入の感度も R の経路の感度も保証しない（陽性も保証しない）。"
                    "S には構造の札を付けない。T の構造の札（k* なし・12 本の恒等）は自然な重みについてで、人工の X1・X2 の差 S が 0 で"
                    "あることを導かない（S_classes_by_T_class は並べた記述で、原因の説明ではない）"}
        d[f"delta_C_{w}"] = quantity_table([r["delta_C"][w]["delta"] for r in rows], n) | {
            "zero_breakdown": dict(Counter(r["delta_C_zero"][w] for r in rows if r["delta_C_zero"][w])),
            "per_individual": {str(s): {k: frac(individuals[s]["delta_C"][w][k]) for k in ("q1", "q2", "delta")}
                               for s in seeds}}
        d[f"edge_diff_{w}"] = {k: five_numbers([r["edge_diff"][w][k] for r in rows]) for k in rows[0]["edge_diff"][w]} \
            if rows else {}
        d[f"delta_R_{w}"] = quantity_table([r["delta_R"][w]["delta"] for r in rows], n)
    d["I"] = quantity_table([r["I"]["sum"] for r in rows], n) | {
        "m_I": sum(1 for r in rows if r["I"]["sum"] is not None),
        "zero_breakdown": {k: sum(1 for r in rows if r["class_I"] == k) for k in ("both_zero", "equal_nonzero")},
        "by_background": {c: quantity_table([r["I"][c] for r in rows], n) for c in RULES},
        "signs_T_W_C_T_W_R": cross([(r["T"]["W_C"]["sum"], r["T"]["W_R"]["sum"]) for r in rows]),
        "note": "二つの世界は背景の状態も世界の規則も違う。I は構成の違いの記述で、単一の経路の寄与ではない。判定しない"}
    d["Delta"] = quantity_table([r["Delta"] for r in rows], n) | {
        "zero_breakdown": {k: sum(1 for r in rows if r["Delta_zero"] == k) for k in ("both_zero", "equal_nonzero")},
        "ratio_abs_Delta_over_abs_delta_C_W_C": five_numbers([r["ratio"]["value"] for r in rows
                                                              if r["ratio"]["kind"] == "defined"]),
        "ratio_excluded": {k: sum(1 for r in rows if r["ratio"]["kind"] == k) for k in ("0/0", "nonzero/0")}}
    d["edge_diff_K3"] = {k: five_numbers([r["edge_diff"]["K3"][k] for r in rows]) for k in rows[0]["edge_diff"]["K3"]} \
        if rows else {}
    d["f1_complement_max"] = {k: float(max((r["f1_complement"][k] for r in rows), default=0)) for k in
                              ("W_C", "W_R", "K3")}
    d["K3_bridge"] = {"signs_K3_K4_W_C": cross([(r["delta_C"]["K3"]["delta"], r["delta_C"]["W_C"]["delta"])
                                                for r in rows]),
                      "difference_K4_minus_K3": five_numbers([r["delta_C"]["W_C"]["delta"] - r["delta_C"]["K3"]["delta"]
                                                              for r in rows]),
                      "delta_C_K3": quantity_table([r["delta_C"]["K3"]["delta"] for r in rows], n),
                      "note": "同じ向きでも同じ機構の証明ではない"}
    d["counts"] = {"consequences": {name: five_numbers([r["consequences"][name] for r in rows])
                                    for name in (*BODIES, *CLONES)},
                   "firing_to_P_E": {name: {role: five_numbers([r["firing"][name][role] for r in rows])
                                            for role in rows[0]["firing"][name]} for name in BODIES} if rows else {}}
    d["scale"] = {name: {"design": {k: (rows[0]["scale"][name][k] if k in ("p_mutual_pairs", "q_one_way_edges",
                                                                         "missing_pairs", "degree") else
                                        {u: float(v) for u, v in rows[0]["scale"][name][k].items()})
                                    for k in ("p_mutual_pairs", "q_one_way_edges", "missing_pairs", "degree",
                                              "input_bound")},
                         "M_ideal": float(rows[0]["scale"][name]["M_ideal"]),
                         "M": five_numbers([r["scale"][name]["M"] for r in rows]),
                         "abs_M_minus_ideal_max": float(max(abs(r["scale"][name]["M"] - r["scale"][name]["M_ideal"])
                                                            for r in rows)),
                         "input_sum": {u: five_numbers([r["scale"][name]["input_sum"][u] for r in rows])
                                       for u in rows[0]["scale"][name]["input_sum"]},
                         "output_sum": {u: five_numbers([r["scale"][name]["output_sum"][u] for r in rows])
                                        for u in rows[0]["scale"][name]["output_sum"]}}
                  for name in BODIES} if rows else {}
    d["scale_notes"] = {"return_path": {"W_C": "結果の刺激 → 手がかりの Receptor → C", "W_R": "結果の刺激 → receptor.x4 → R"},
                        "updates": "本体は P_E まで自然な更新。複製は試しの区間で 12 本を FREEZE（痕跡は進める）"}
    withdrawn = {k: any(r["silence"]["violations"][k] for r in rows) for k in ("W_C", "W_R", "K3")}
    d["zero_table"] = {str(s): {
        "class_T": individuals[s]["class_T"], "undefined_T": individuals[s]["undefined_T"],
        "class_S": individuals[s]["class_S"], "undefined_S": individuals[s]["undefined_S"],
        "k_star": individuals[s]["k_star"],
        "silent_source": {k: (None if withdrawn[k] else
                              sorted(src for src, v in individuals[s]["silence"]["labels"][k].items() if v))
                          for k in ("W_C", "W_R", "K3")}}
        for s in seeds if any(individuals[s]["class_T"][w] not in ("plus", "minus") for w in WORLDS)
        or any(individuals[s]["class_S"][w] not in ("plus", "minus") for w in WORLDS)
        or any(any(individuals[s]["silence"]["labels"][k].values()) for k in ("W_C", "W_R", "K3"))}
    d["silence"] = {"E": {k: frac(v) for k, v in silence_bounds().items()},
                    "violations": {k: sum(len(r["silence"]["violations"][k]) for r in rows) for k in withdrawn},
                    "labels_withdrawn": withdrawn,
                    "individuals_with_label": {k: (None if withdrawn[k] else
                                                   sum(1 for r in rows if any(r["silence"]["labels"][k].values())))
                                               for k in withdrawn}}
    out["descriptions"] = d
    out["notes"] = {
        "J_T": "T^W が定まり 0 でない個体の中での条件付きの向きのそろい。過半数の主張でも、自然な効果の成立でも、大きさの判定でもない",
        "between_worlds": "二つの世界の判定の成否・向きの違いは、帰還先の効果ではない",
        "not_judged": "J_P（重みの Δ）・I・S・E_T は判定しない",
        "rows": "s_counts は seed の昇順"}
    out["seeds"] = seeds
    return out
