"""実験 0045 ③ の独立の検算の核（固定の設計 v0.2 の go_stages の 9、resource_limits の independent_recheck。標準のライブラリだけ）。

【独立】③ の道具（study3*.py・monitor_0045.py）も、関門の道具（gate.py・k4.py）も、AS2b・AS1・0042・0043 の道具も、
anima_ll も読み込まない。読むのは、本番の封印の個体の記録（individual_<seed>.json.gz）・解析の結果の本体（analysis_result.json）・
固定の 3 つの設計のファイル（宣言・固定の設計・事前登録。SHA-256 を照らす）だけ。定義（固定の設計の judgments・
zero_and_undefined_categories・required_descriptions・reporting_order、事前登録の structural_silence・thresholds）をここに
書き起こし直して、結果の欄をすべて組み立て直し、解析の結果と欄ごとに照らす（0042・0043 の recheck.py の形を世界ごとに延ばした）。

書き起こし直しの道（解析の道具と違う道を選んだところ）
- 重み：境界の記録の W ではなく、P_E の本体の Σ（sigma_end）の接続の値から読む（K4 は 4 つの Unit の 12 本、K3 は 3 つの
  6 本を、Unit の組から作る）。境界の W と Σ の値がビット単位で同じことは、来歴の照合として別に確かめる
- s：複製の層 A の窓 26〜50 の結末を、窓の番号で数え直す（A1・A2 の数と、決まった窓の数 n_U）
- T・S・I・δ_C・Δ・δ_R：定義の式を、背景と規則の名から直接書く（腕の取り違えを避けるため、W^{W,A1} を持つ腕を「背景 ＝ A1 なら
  Wc、そうでなければ Wd」と書き下す）
- 二つの系の窓の結末の違い：窓の番号で対にする（列の位置で対にしない）
- 札：各世界の本体の出生の Σ（Σ_0）の θ・c から、λ ＝ 17／20・w_max ＝ 1／100 の有理数で E と g を計算する。同じ設計図の本体の
  出生の Σ_0 の力学が同じことは、来歴の照合として別に確かめる
- k(m)：二項の上側の確率を、分数で正確に計算し直し、事前登録の表と全ての m（10〜200）で照らす
- Clopper–Pearson の 95% 区間：正則化された不完全ベータ関数（連分数）とその逆（二分法）で計算する（解析は二項の和の二分法）。
  照らすときの許す違いは、この区間の端点だけで、絶対値 1e-9 まで。ほかの数はちょうど同じであることを求める
- 分布（最小・四分位・最大）：固定の設計の form_0042_6_1 の定義どおり、標準のライブラリの statistics.quantiles（inclusive）

順（recheck）：
1. 記録の組が本番の seed とちょうど同じか（違えば、どの記録も読まない）
2. 第一巡：全個体の記録・meta・来歴と、量に要る入力の最小の形（provenance・meta_problems）を確かめる。量は書き起こさない。
   個体のファイルのバイトの SHA-256 を持つ
3. 第二巡：第一巡が全件通ったときだけ、個体ごとに読み直し、バイトの SHA-256 が第一巡と同じことを確かめてから量を書き起こす
4. 最後：全件の量がそろったときだけ、結果を組み立て直して解析の結果と照らす
どこかで合わなければ、そこで止めて不一致に数え、照合をしない（recomputed は null）。壊れた記録（gzip・JSON・形）も例外に
せず、その個体の問題として数える。

照合（compare）：欄の組・列の長さ・葉の値まで、すべての欄で比べる。葉は型も比べる（真偽値と整数、整数と浮動小数を区別する）。
返すのは、照らした数と、合わなかった欄の道と理由（値を返さない）。走らせる口は run_recheck_0045.py（RECHECK_TOOL.md）。

記録は 1 個体ずつ読み、個体の量（小さな要約）だけを残して手放す（全記録を持ち続けない。資源の上限 2 GiB・4 GiB の中で）。
"""

import gzip
import hashlib
import json
import math
import statistics
import struct
import zlib
from collections import Counter
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP_REL = "experiments/0045_k4_forward_gate"
DESIGN_FILES = {   # 名前 → (この場所の中の名前、固定した SHA-256。gate.py・study3.py の CHECKED_FILES と同じ値を書き起こした)
    "declaration": ("gate_declaration.json", "898394b45ef09458510172b50888a0c570653dfae7325e8e0fa6135c84fc6fbe"),
    "fixed_before_gate": ("fixed_before_gate.json", "360bbf95bc6435f5baa163bd470bc1ad2f1f7058b91d587467fd6f7eee852bc1"),
    "preregistration": ("study3_preregistration.json", "9f18939ab9509fb68a80be4bd928caf30ceb26a5229bd7378fe9517e28a6f642"),
}
RESULT_NAME = "analysis_result.json"
STEP = "main"                                   # 検算が読む記録の段
LOOSE = 1e-9                                    # Clopper–Pearson の端点だけに許す違い

WORLDS = ("W_C", "W_R")
GROUP_OF_WORLD = {"W_C": "K4WC", "W_R": "K4WR"}
WEIGHT_KEYS = (("W_C", "K4WC"), ("W_R", "K4WR"), ("K3", "K3WC"))     # δ_C・重みの差の鍵 → 本体の組
RULES = ("A1", "A2")
ARMS = ("Wc", "Wd", "tr", "X1", "X2")
GROUPS = ("K4WC", "K4WR", "K3WC")
BODIES = tuple(f"B_{g}_{c}" for g in GROUPS for c in RULES)
RERUNS = tuple(f"Bp_{g}_A1" for g in GROUPS)
CLONES = tuple(f"G_{g}_{c}_{a}" for g in ("K4WC", "K4WR") for c in RULES for a in ARMS)
UNITS = {"K4": ("s1", "s2", "s3", "s4"), "K3": ("s1", "s2", "s3")}
OUTCOMES = ("A1", "A2", "tie", "none")          # 層 A の窓の結末の 4 種（決まった 2 つ・同点・なし）
SIGNS = ("+", "-", "0")
CLASSES = ("undefined", "structural_zero", "structural_identity", "both_zero", "cancellation", "plus", "minus")
S_CLASSES = ("undefined", "both_zero", "cancellation", "plus", "minus")
LAMBDA = Fraction(17, 20)
W_MAX = Fraction(1, 100)
LABEL_MARGIN = Fraction(1, 10 ** 9)
MIN_M = 10
ALPHA_PER_DIRECTION = Fraction(1, 80)
# 事前登録 structural_silence に書いた E の値（式から計算し直した値と、この桁で一致することを確かめる）
E_PRINTED = {"W_C": 0.063756835005, "W_R": 0.068422274452, "K3": 0.045027928961}

# 結果の決まった文（解析の道具と同じ文を、ここに書き起こす。固定の設計・事前登録の文に基づく）
S_NOTE = ("X1・X2 は C ↔ 源の 2 組だけを端に置く。全 12 本の介入の感度も R の経路の感度も保証しない（陽性も保証しない）。"
          "S には構造の札を付けない。T の構造の札（k* なし・12 本の恒等）は自然な重みについてで、人工の X1・X2 の差 S が 0 で"
          "あることを導かない（S_classes_by_T_class は並べた記述で、原因の説明ではない）")
I_NOTE = "二つの世界は背景の状態も世界の規則も違う。I は構成の違いの記述で、単一の経路の寄与ではない。判定しない"
K3_NOTE = "同じ向きでも同じ機構の証明ではない"
SCALE_NOTES = {"return_path": {"W_C": "結果の刺激 → 手がかりの Receptor → C", "W_R": "結果の刺激 → receptor.x4 → R"},
               "updates": "本体は P_E まで自然な更新。複製は試しの区間で 12 本を FREEZE（痕跡は進める）"}
NOTES = {
    "J_T": "T^W が定まり 0 でない個体の中での条件付きの向きのそろい。過半数の主張でも、自然な効果の成立でも、大きさの判定でもない",
    "between_worlds": "二つの世界の判定の成否・向きの違いは、帰還先の効果ではない",
    "not_judged": "J_P（重みの Δ）・I・S・E_T は判定しない",
    "rows": "s_counts は seed の昇順"}


class RecheckInputError(Exception):
    """検算の入力（設計のファイル・記録の組）が、決めた形でない。"""


# ---- 設計のファイル -----------------------------------------------------------------------------------------------

def load_design(base: Path = HERE) -> dict:
    """宣言・固定の設計・事前登録を、固定の SHA-256 を照らしてから読む。"""
    out = {}
    for name, (file, sha) in DESIGN_FILES.items():
        raw = (base / file).read_bytes()
        if hashlib.sha256(raw).hexdigest() != sha:
            raise RecheckInputError(f"{file} の SHA-256 が固定の値と違う")
        out[name] = json.loads(raw.decode("utf-8"))
    return out


def plan_of(decl: dict, fixed: dict) -> dict:
    """宣言の予定と固定の設計の P_E から、窓の区間を書き下す（P_E ＝ 手がかりの直前の Pulse、e ＝ E の窓の数）。"""
    cue = decl["schedule"]["cue_pulses"]
    first, spacing, count = cue["first"], cue["spacing"], cue["count"]
    p_e = fixed["boundary"]["P_E"]
    if (p_e + 1 - first) % spacing:
        raise RecheckInputError("P_E が手がかりの直前の Pulse ではない")
    e = (p_e + 1 - first) // spacing
    offset, length, delay = decl["schedule"]["window_offset_o"], decl["schedule"]["window_length_W"], decl["world"]["delay_L"]
    end = first + spacing * (count - 1) + offset + length - 1 + delay
    if end != decl["bodies"]["pulses"]:
        raise RecheckInputError("終わりの Pulse が宣言の本体の Pulse と違う")
    return {"record": {"first": first, "spacing": spacing, "count": count, "offset": offset, "length": length,
                       "delay": delay, "e_windows": e}, "e": e, "count": count, "p_e": p_e, "end": end}


def main_seeds(fixed: dict) -> list[int]:
    sample = fixed["sample"]["main_seeds"]
    seeds = list(range(sample["first"], sample["last"] + 1))
    if len(seeds) != fixed["sample"]["individuals"] or [seeds[0], seeds[-1]] != fixed["seeds_reserved"]["main"]:
        raise RecheckInputError("本番の seed の範囲が標本の数・予約と合わない")
    return seeds


def thresholds(prereg: dict) -> dict[int, int]:
    """k(m)：P(Bin(m, 1/2) ≥ k) ≤ 0.0125 の最小の k を、分数で計算し直し、事前登録の表と全ての m で照らす。"""
    def upper(m: int, k: int) -> Fraction:
        return Fraction(sum(math.comb(m, j) for j in range(k, m + 1)), 2 ** m)

    mine = {}
    for m in range(MIN_M, 201):
        k = 0
        while k <= m and upper(m, k) > ALPHA_PER_DIRECTION:
            k += 1
        mine[m] = k
    table = {}
    for lo, hi, k in prereg["thresholds"]["table_runs"]:
        for m in range(lo, hi + 1):
            if m in table:
                raise RecheckInputError("閾値の表の m が重なる")
            table[m] = k
    if table != mine:
        raise RecheckInputError("事前登録の閾値の表が、二項の計算と同じではない")
    return mine


def silence_bounds() -> dict[str, Fraction]:
    """事前登録 structural_silence の E（S-1-K4 の W_C・W_R、K3 の S-1）。λ・w_max の有理数のまま。"""
    lam = LAMBDA
    e = {"W_C": W_MAX * ((1 + lam ** 4) / (1 - lam ** 23) + 3 / (1 - lam ** 6)),
         "W_R": W_MAX * (1 / (1 - lam ** 41) + 1 / (1 - lam ** 23) + 3 / (1 - lam ** 6)),
         "K3": W_MAX * ((1 + lam ** 4) / (1 - lam ** 23) + 2 / (1 - lam ** 7))}
    if any(abs(float(e[k]) - E_PRINTED[k]) > 5e-13 for k in e):
        raise RecheckInputError("E の値が、事前登録に書いた値と合わない")
    return e


# ---- 記録を読む ---------------------------------------------------------------------------------------------------

def record_name(seed: int) -> str:
    return f"individual_{seed}.json.gz"


def read_bytes(sealed: Path, seed: int) -> bytes:
    """1 個体の記録のファイルのバイト。通常のファイルだけ。ほかのファイル（worker のログなど）は読まない。"""
    path = sealed / record_name(seed)
    if path.is_symlink() or not path.is_file():
        raise RecheckInputError(f"{seed}：記録が通常のファイルではない")
    return path.read_bytes()


def parse_record(raw: bytes, seed: int) -> dict:
    """gzip の JSON（{"meta": 辞書, "run": 辞書}）。壊れていれば READ_ERRORS のどれか。"""
    data = json.loads(gzip.decompress(raw).decode("utf-8"))
    if not (isinstance(data, dict) and set(data) == {"meta", "run"} and isinstance(data["meta"], dict)
            and isinstance(data["run"], dict)):
        raise RecheckInputError(f"{seed}：記録の形")
    return data


def read_record(sealed: Path, seed: int) -> dict:
    return parse_record(read_bytes(sealed, seed), seed)


def windows_ok(layer, wanted: range, *, only_below: int | None = None) -> bool:
    """層 A の窓の最小の形：各窓が番号（整数）と 4 種の結末を持ち、使う区間の窓の番号の組がちょうど wanted（欠け・重複・
    余分なし）。only_below があれば、その番号までの窓だけを区間とする（本体の E の窓）。"""
    if not isinstance(layer, list) or not all(
            isinstance(r, dict) and type(r.get("window")) is int and r.get("outcome") in OUTCOMES for r in layer):
        return False
    used = [r["window"] for r in layer if only_below is None or r["window"] <= only_below]
    return sorted(used) == list(wanted)


def roles_ok(roles) -> bool:
    """役の最小の形：K4 の手がかり・源 1・源 2・結果が 4 つの Unit を一つずつ、K3 の手がかり・源 1・源 2 が 3 つの Unit を一つずつ。"""
    if not isinstance(roles, dict) or not isinstance(roles.get("K4"), dict) or not isinstance(roles.get("K3"), dict):
        return False
    r4, r3 = roles["K4"], roles["K3"]
    return sorted(str(r4.get(k)) for k in ("cue", "source1", "source2", "result")) == list(UNITS["K4"]) and \
        sorted(str(r3.get(k)) for k in ("cue", "source1", "source2")) == list(UNITS["K3"])


def provenance(data: dict, seed: int, plan: dict, prereg_sha256: str) -> list[str]:
    """来歴と、量に要る入力の最小の形の照合（第一巡。量に使う前に）：段・seed・事前登録・予定・29 系の組・役・層 A の窓の組と
    結末の 4 種（複製の試しの区間と、本体の E の窓）・重みが有限の binary64 で境界の W と Σ がビット単位で同じ・出生の Σ_0 の
    θ と c が有限の binary64 で、同じ設計図の本体で力学が同じ。操作の確認（OP2〜OP14）は繰り返さない。"""
    out = []
    meta, run = data["meta"], data["run"]
    if meta.get("step") != STEP or meta.get("seed") != seed or run.get("seed") != seed:
        out.append(f"{seed}：meta の段・seed と run の seed")
    if meta.get("prereg_sha256") != prereg_sha256:
        out.append(f"{seed}：meta の事前登録の SHA-256")
    if run.get("plan") != plan["record"]:
        out.append(f"{seed}：記録の予定が、宣言と固定の設計から書き下した予定と違う")
    if not isinstance(run.get("bodies"), dict) or not isinstance(run.get("clones"), dict) or \
            set(run["bodies"]) != set(BODIES) | set(RERUNS) or set(run["clones"]) != set(CLONES):
        out.append(f"{seed}：29 系の組")
        return out
    if not roles_ok(run.get("roles")):
        out.append(f"{seed}：役の形")
    e, count = plan["e"], plan["count"]
    for n in CLONES:
        if not windows_ok([r for r in run["clones"][n]["layer_a"] if not isinstance(r, dict) or
                           type(r.get("window")) is not int or r["window"] > e], range(e + 1, count + 1)):
            out.append(f"{seed}：{n} の試しの区間の窓の組か結末（欠け・重複・余分・4 種のほかの結末）")
    for g in GROUPS:
        if not windows_ok(run["bodies"][f"B_{g}_A1"]["layer_a"], range(1, e + 1), only_below=e):
            out.append(f"{seed}：B_{g}_A1 の E の窓の組か結末")
    for n in BODIES:
        sig = sigma_weights(run, n)
        bw = run["boundary"]["W"].get(n)
        if not isinstance(bw, dict) or set(bw) != set(sig) or \
                any(bits(sig[k]) is None or bits(bw[k]) != bits(sig[k]) for k in sig):
            out.append(f"{seed}：{n} の重みが有限の binary64 でないか、境界の W が P_E の Σ の接続の値とビット単位で同じではない")
        units = run["bodies"][n]["sigma_0"]["units"]
        if any(not (finite(units[u]["dynamics"]["threshold"]) and finite(units[u]["dynamics"]["intrinsic_drive_per_second"]))
               for u in UNITS[config_of(n)]):
            out.append(f"{seed}：{n} の出生の θ・c が有限の binary64 でない")
    for cfg, names in (("K4", [n for n in BODIES if "_K4" in n]), ("K3", [n for n in BODIES if "_K3" in n])):
        births = {json.dumps({u: run["bodies"][n]["sigma_0"]["units"][u]["dynamics"] for u in UNITS[cfg]},
                             sort_keys=True) for n in names}
        if len(births) != 1:
            out.append(f"{seed}：{cfg} の本体の出生の Σ_0 の力学が本体によって違う")
    return out


# ---- 1 個体の量（書き起こし直し） ------------------------------------------------------------------------------------

def finite(x) -> bool:
    """有限の binary64（JSON の浮動小数）。整数・真偽値・文字列・無限・NaN は違う。"""
    return type(x) is float and math.isfinite(x)


def bits(x) -> bytes | None:
    """有限の binary64 のビット列（そうでなければ None。None どうしを同じとして扱わないこと）。"""
    return struct.pack("<d", x) if finite(x) else None


def edge(a: str, b: str) -> str:
    return f"{a}.main->{b}"


def config_of(name: str) -> str:
    return "K3" if "_K3" in name else "K4"


def sigma_weights(run: dict, body: str) -> dict[str, float]:
    """P_E の本体の Σ の接続から、Unit どうしの全ての向きの辺（K4 は 12、K3 は 6）の値を読む（境界の W を使わない）。"""
    units = UNITS[config_of(body)]
    conns = run["bodies"][body]["sigma_end"]["connections"]
    return {edge(a, b): conns[edge(a, b)]["weight"] for a in units for b in units if a != b}


def tally(layer: list, lo: int, hi: int) -> dict[str, int]:
    """窓 lo〜hi の結末を、窓の番号で数える。区間の窓がちょうど一つずつで、結末が 4 種のどれかでなければ止める（第一巡で
    確かめた形を、ここでも前提にしない）。"""
    seen, a1, a2 = set(), 0, 0
    for r in layer:
        w = r["window"]
        if lo <= w <= hi:
            if w in seen or r["outcome"] not in OUTCOMES:
                raise RecheckInputError("区間の窓が重なるか、結末が 4 種のほかのもの")
            seen.add(w)
            a1 += r["outcome"] == "A1"
            a2 += r["outcome"] == "A2"
    if seen != set(range(lo, hi + 1)):
        raise RecheckInputError("区間の窓が欠けている")
    return {"A1": a1, "n_U": a1 + a2}


def first_decided(layer: list, e: int) -> int | None:
    found = [r["window"] for r in layer if r["window"] <= e and r["outcome"] in RULES]
    return min(found) if found else None


def minus(a, b):
    return None if a is None or b is None else a - b


def plus_(a, b):
    return None if a is None or b is None else a + b


def own_or_moved(background: str, weights_rule: str) -> str:
    """背景 background の複製のうち、W^{W,weights_rule} を持つ腕：自分の規則の重みなら Wc（移植しない）、もう一方なら Wd。"""
    return "Wc" if background == weights_rule else "Wd"


def zero_kind_T(total, parts: dict, k, identical: bool) -> str:
    if total is None:
        return "undefined"
    if total != 0:
        return "plus" if total > 0 else "minus"
    if k is None:
        return "structural_zero"
    if identical:
        return "structural_identity"
    return "both_zero" if all(parts[c] == 0 for c in RULES) else "cancellation"


def zero_kind_S(total, parts: dict) -> str:
    if total is None:
        return "undefined"
    if total != 0:
        return "plus" if total > 0 else "minus"
    return "both_zero" if all(parts[c] == 0 for c in RULES) else "cancellation"


def labelled(unit_state: dict, bound: Fraction) -> bool:
    """labeling_rule：出生の θ・c（binary64 の値そのものの有理数）で g ＝ c／(1 − λ) − θ、g ＜ −E − 10⁻⁹ のときだけ札。"""
    d = unit_state.get("dynamics") if isinstance(unit_state, dict) else None
    if not isinstance(d, dict) or d.get("decay_per_second") != 0.85 or d.get("refractory_pulses") != 0:
        return False
    theta, c = d.get("threshold"), d.get("intrinsic_drive_per_second")
    if not (isinstance(theta, float) and isinstance(c, float) and math.isfinite(theta) and math.isfinite(c)):
        return False
    return Fraction(c) / (1 - LAMBDA) - Fraction(theta) < -bound - LABEL_MARGIN


def individual(run: dict, plan: dict, bounds: dict) -> dict:
    """1 個体の要約（集計に要る量だけ。分数で正確に）。"""
    e, count, p_e, end = plan["e"], plan["count"], plan["p_e"], plan["end"]
    roles = run["roles"]
    tallies = {n: tally(run["clones"][n]["layer_a"], e + 1, count) for n in CLONES}
    s = {n: (Fraction(t["A1"], t["n_U"]) if t["n_U"] else None) for n, t in tallies.items()}
    k_star = {g: first_decided(run["bodies"][f"B_{g}_A1"]["layer_a"], e) for g in GROUPS}
    w = {n: sigma_weights(run, n) for n in BODIES}
    same = {g: all(bits(w[f"B_{g}_A1"][k]) is not None and bits(w[f"B_{g}_A1"][k]) == bits(w[f"B_{g}_A2"][k])
                   for k in w[f"B_{g}_A1"]) for g in GROUPS}
    out = {"tallies": tallies, "k_star": k_star, "T": {}, "S": {}, "class_T": {}, "class_S": {}, "undefined_T": {},
           "undefined_S": {}, "windows_differ": {}}
    for world in WORLDS:
        g = GROUP_OF_WORLD[world]
        t = {c: minus(s[f"G_{g}_{c}_{own_or_moved(c, 'A1')}"], s[f"G_{g}_{c}_{own_or_moved(c, 'A2')}"]) for c in RULES}
        x = {c: minus(s[f"G_{g}_{c}_X1"], s[f"G_{g}_{c}_X2"]) for c in RULES}
        out["T"][world] = {**t, "sum": plus_(t["A1"], t["A2"])}
        out["S"][world] = {**x, "sum": plus_(x["A1"], x["A2"])}
        out["class_T"][world] = zero_kind_T(out["T"][world]["sum"], t, k_star[g], k_star[g] is not None and same[g])
        out["class_S"][world] = zero_kind_S(out["S"][world]["sum"], x)
        out["undefined_T"][world] = [f"G_{g}_{c}_{a}" for c in RULES for a in ("Wc", "Wd") if s[f"G_{g}_{c}_{a}"] is None]
        out["undefined_S"][world] = [f"G_{g}_{c}_{a}" for c in RULES for a in ("X1", "X2") if s[f"G_{g}_{c}_{a}"] is None]
        out["windows_differ"][world] = {}
        for c in RULES:
            oc = {r["window"]: r["outcome"] for r in run["clones"][f"G_{g}_{c}_Wc"]["layer_a"] if r["window"] > e}
            od = {r["window"]: r["outcome"] for r in run["clones"][f"G_{g}_{c}_Wd"]["layer_a"] if r["window"] > e}
            if set(oc) != set(od):
                raise RecheckInputError("二つの系の試しの区間の窓の組が違う")
            out["windows_differ"][world][c] = sum(1 for k in oc if oc[k] != od[k])
    out["I"] = {k: minus(out["T"]["W_R"][k], out["T"]["W_C"][k]) for k in ("sum", "A1", "A2")}
    i = out["I"]["sum"]
    out["class_I"] = ("undefined" if i is None else "plus" if i > 0 else "minus" if i < 0 else
                      "both_zero" if out["T"]["W_C"]["sum"] == 0 else "equal_nonzero")

    # 重み：δ_C（三つ）・Δ・比・δ_R・全ての辺の差・F1 の相補（P_E の Σ の値の有理数）
    def value(body: str, a: str, b: str) -> Fraction:
        return Fraction(w[body][edge(a, b)])

    out["delta_C"], out["delta_C_zero"], out["edge_diff"], out["f1"] = {}, {}, {}, {}
    for key, g in WEIGHT_KEYS:
        r = roles[config_of(f"B_{g}_A1")]
        cue, s1, s2 = r["cue"], r["source1"], r["source2"]
        q1 = value(f"B_{g}_A1", cue, s1) - value(f"B_{g}_A2", cue, s1)
        q2 = value(f"B_{g}_A1", cue, s2) - value(f"B_{g}_A2", cue, s2)
        out["delta_C"][key] = {"q1": q1, "q2": q2, "delta": q1 - q2}
        if q1 - q2 != 0:
            kind = None
        elif k_star[g] is None:
            kind = "structural_zero"
        elif all(bits(w[f"B_{g}_A1"][edge(cue, t)]) == bits(w[f"B_{g}_A2"][edge(cue, t)]) is not None for t in (s1, s2)):
            kind = "bitwise_equal"
        elif q1 == 0 and q2 == 0:
            kind = "numerically_equal"
        else:
            kind = "cancellation"
        out["delta_C_zero"][key] = kind
        name = {cue: "C", s1: "S1", s2: "S2"}
        if config_of(f"B_{g}_A1") == "K4":
            name[r["result"]] = "R"
        units = UNITS[config_of(f"B_{g}_A1")]
        diff = {f"{name[a]}->{name[b]}": value(f"B_{g}_A1", a, b) - value(f"B_{g}_A2", a, b)
                for a in units for b in units if a != b}
        out["edge_diff"][key] = diff
        out["f1"][key] = max(abs(diff[k] + diff["->".join(reversed(k.split("->")))]) for k in diff)
    dc = out["delta_C"]
    big = dc["W_R"]["delta"] - dc["W_C"]["delta"]
    out["Delta"] = big
    out["Delta_zero"] = None if big != 0 else ("both_zero" if dc["W_C"]["delta"] == 0 else "equal_nonzero")
    den = dc["W_C"]["delta"]
    out["ratio"] = (("defined", abs(big) / abs(den)) if den != 0 else ("0/0" if big == 0 else "nonzero/0", None))
    out["delta_R"] = {}
    for world in WORLDS:
        g, r = GROUP_OF_WORLD[world], roles["K4"]
        rr = r["result"]
        r1 = value(f"B_{g}_A1", rr, r["source1"]) - value(f"B_{g}_A2", rr, r["source1"])
        r2 = value(f"B_{g}_A1", rr, r["source2"]) - value(f"B_{g}_A2", rr, r["source2"])
        out["delta_R"][world] = r1 - r2

    # 結果の刺激・発火・規模
    def consequence_count(system: dict, lo: int, hi: int) -> int:
        return sum(1 for item in system["world_end"]["reserved"] if item[1] == "consequence" and lo <= item[3] <= hi)

    out["consequences"] = {n: consequence_count(run["bodies"][n], 1, p_e) for n in BODIES}
    out["consequences"] |= {n: consequence_count(run["clones"][n], p_e + 1, end) for n in CLONES}
    out["firing"], out["scale"] = {}, {}
    for n in BODIES:
        r = roles[config_of(n)]
        name = {r["cue"]: "C", r["source1"]: "S1", r["source2"]: "S2"}
        if config_of(n) == "K4":
            name[r["result"]] = "R"
        fired = Counter(u for p, u in run["bodies"][n]["activity"] if p <= p_e)
        out["firing"][n] = {name[u]: fired[u] for u in UNITS[config_of(n)]}
        out["scale"][n] = scale_of(w[n], UNITS[config_of(n)])

    # 札と、札に反する発火（その世界・橋渡しのどの系でも）
    labels = {}
    for key, g in WEIGHT_KEYS:
        r = roles[config_of(f"B_{g}_A1")]
        birth = run["bodies"][f"B_{g}_A1"]["sigma_0"]["units"]
        labels[key] = {src: labelled(birth[r[src]], bounds[key]) for src in ("source1", "source2")}
    violations = {}
    for key, g in WEIGHT_KEYS:
        r = roles[config_of(f"B_{g}_A1")]
        systems = [n for n in BODIES + RERUNS if n.split("_")[1] == g] + [n for n in CLONES if n.split("_")[1] == g]
        fired = set()
        for n in systems:
            src = run["bodies"].get(n) or run["clones"][n]
            fired |= {u for _p, u in src["activity"]}
        violations[key] = sorted(src for src in ("source1", "source2") if labels[key][src] and r[src] in fired)
    out["labels"], out["violations"] = labels, violations
    return out


def scale_of(weights: dict[str, float], units: tuple[str, ...]) -> dict:
    """規模の量：p（両向きの組）・q（片向きの辺）・欠けた対・d_i・U_i の上限・入力と出力の和・総重み M・M の理想。"""
    present = {(a, b) for a in units for b in units if a != b and edge(a, b) in weights}
    mutual = sum(1 for i, a in enumerate(units) for b in units[i + 1:] if (a, b) in present and (b, a) in present)
    one_way = sum(1 for i, a in enumerate(units) for b in units[i + 1:] if ((a, b) in present) != ((b, a) in present))
    pairs = mutual + one_way
    val = {k: Fraction(v) for k, v in weights.items()}
    return {"p": mutual, "q": one_way, "missing": len(units) * (len(units) - 1) // 2 - pairs,
            "degree": {u: sum(1 for v in units if v != u and ((u, v) in present or (v, u) in present)) for u in units},
            "input_bound": {u: sum(1 for v in units if (v, u) in present) * W_MAX for u in units},
            "input_sum": {u: sum((val[edge(v, u)] for v in units if (v, u) in present), Fraction(0)) for u in units},
            "output_sum": {u: sum((val[edge(u, v)] for v in units if (u, v) in present), Fraction(0)) for u in units},
            "M": sum(val.values(), Fraction(0)), "M_ideal": mutual * W_MAX}


# ---- 集計の道具（書き起こし直し） ------------------------------------------------------------------------------------

def sign(x) -> str:
    return "+" if x > 0 else ("-" if x < 0 else "0")


def _betacf(a: float, b: float, x: float) -> float:
    """正則化された不完全ベータ関数の連分数（修正 Lentz 法）。"""
    tiny, qab, qap, qam = 1e-300, a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 1000):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-16:
            break
    return h


def beta_cdf(x: float, a: float, b: float) -> float:
    """I_x(a, b)。"""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lead = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return lead * _betacf(a, b, x) / a
    return 1.0 - lead * _betacf(b, a, 1.0 - x) / b


def beta_quantile(q: float, a: float, b: float) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if beta_cdf(mid, a, b) < q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def interval(x: int, n: int) -> list[float]:
    """Clopper–Pearson の 95% 区間を、ベータ分布の分位点として（下端 B(0.025; x, n − x ＋ 1)、上端 B(0.975; x ＋ 1, n − x)）。"""
    lower = 0.0 if x == 0 else beta_quantile(0.025, x, n - x + 1)
    upper = 1.0 if x == n else beta_quantile(0.975, x + 1, n - x)
    return [lower, upper]


def share_of(x: int, n: int, denominator_name: str) -> dict:
    return {"count": x, "denominator": n, "denominator_name": denominator_name, "proportion": x / n if n else None,
            "interval_95": interval(x, n) if n else None}


def summary(values: list) -> dict | None:
    """最小・四分位・最大（form_0042_6_1：statistics.quantiles の inclusive。1 つならすべてその値、0 なら null）。"""
    xs = sorted(float(v) for v in values)
    if not xs:
        return None
    q = statistics.quantiles(xs, n=4, method="inclusive") if len(xs) > 1 else [xs[0], xs[0], xs[0]]
    return {"count": len(xs), "min": xs[0], "q1": q[0], "median": q[1], "q3": q[2], "max": xs[-1]}


def exact(x: Fraction | None) -> dict | None:
    return None if x is None else {"num": x.numerator, "den": x.denominator, "value": float(x)}


def table_of(values: list, n_all: int, classes: list | None = None) -> dict:
    """form_0042_6_1 の表。"""
    defined = [v for v in values if v is not None]
    cnt = {sg: sum(1 for v in defined if sign(v) == sg) for sg in SIGNS}
    out = {"defined": len(defined), "undefined": len(values) - len(defined), "counts": cnt,
           "proportion_of_all": {sg: share_of(cnt[sg], n_all, "all_individuals") for sg in SIGNS},
           "proportion_of_defined": {sg: share_of(cnt[sg], len(defined), "defined") for sg in SIGNS},
           "plus_among_nonzero": share_of(cnt["+"], cnt["+"] + cnt["-"], "nonzero"),
           "distribution": summary(defined), "abs_distribution": summary([abs(v) for v in defined]),
           "abs_distribution_nonzero": summary([abs(v) for v in defined if v != 0])}
    if classes is not None:
        out["classes"] = {k: sum(1 for c in classes if c == k) for k in CLASSES}
    return out


def nine(pairs: list[tuple]) -> dict:
    both = [(a, b) for a, b in pairs if a is not None and b is not None]
    return {"in_both": len(both),
            "only_first": sum(1 for a, b in pairs if a is not None and b is None),
            "only_second": sum(1 for a, b in pairs if a is None and b is not None),
            "neither": sum(1 for a, b in pairs if a is None and b is None),
            "cells": {x + y: sum(1 for a, b in both if (sign(a), sign(b)) == (x, y)) for x in SIGNS for y in SIGNS}}


def judgment(classes: list[str], k_table: dict[int, int]) -> dict:
    """J_T^W（固定の設計の judgments.test）。"""
    p, m_ = classes.count("plus"), classes.count("minus")
    m = p + m_
    base = {"m_nonzero": m, "m_def": len(classes) - classes.count("undefined"), "plus": p, "minus": m_,
            "zero": sum(1 for c in classes if c not in ("undefined", "plus", "minus")),
            "undefined": classes.count("undefined")}
    if m < MIN_M:
        return {**base, "outcome": "undeterminable", "k": None, "tail_probability_at_k": None}
    k = k_table[m]
    tail = Fraction(sum(math.comb(m, j) for j in range(k, m + 1)), 2 ** m)
    outcome = "plus" if p >= k else ("minus" if m_ >= k else "not_established")
    return {**base, "outcome": outcome, "k": k, "tail_probability_at_k": float(tail)}


def spread(rows: list[dict], world: str, n_all: int) -> dict:
    """E_T（0042 §4.4。判定しない）。p_nz・p_any は、定まる個体と全個体の両方の分母で。"""
    defined = [r for r in rows if r["class_T"][world] != "undefined"]
    nd = len(defined)
    p = sum(1 for r in defined if r["class_T"][world] == "plus")
    m_ = sum(1 for r in defined if r["class_T"][world] == "minus")
    anyc = sum(1 for r in defined if r["T"][world]["A1"] != 0 or r["T"][world]["A2"] != 0)
    abs_t = [abs(r["T"][world]["sum"]) for r in defined]
    return {"m_def": nd, "m_nonzero": p + m_, "n_all": n_all,
            "p_nz": share_of(p + m_, nd, "defined"), "p_nz_of_all": share_of(p + m_, n_all, "all_individuals"),
            "p_any": share_of(anyc, nd, "defined"), "p_any_of_all": share_of(anyc, n_all, "all_individuals"),
            "p_plus": share_of(p, nd, "defined"), "p_minus": share_of(m_, nd, "defined"),
            "p_dir": share_of(p, p + m_, "nonzero"),
            "cancellations": sum(1 for r in defined if r["class_T"][world] == "cancellation"),
            "abs_T": {"defined": summary(abs_t), "nonzero": summary([v for v in abs_t if v != 0])}}


def undefined_table(rows: list[dict], world: str, key: str) -> dict:
    lists = [r[key][world] for r in rows if r[key][world]]
    names = Counter(n for lst in lists for n in lst)
    return {"count": len(lists), "by_system": {n: names[n] for n in sorted(names)},
            "by_number_of_undefined_systems": {str(k): sum(1 for lst in lists if len(lst) == k) for k in (1, 2, 3, 4)},
            "by_background": {c: sum(1 for lst in lists if any(n.split("_")[2] == c for n in lst)) for c in RULES}}


# ---- 結果の全体（reporting_order） ---------------------------------------------------------------------------------

def expected_result(rows_by_seed: dict[int, dict], prereg: dict, k_table: dict[int, int], bounds: dict) -> dict:
    seeds = sorted(rows_by_seed)
    rows = [rows_by_seed[s] for s in seeds]
    n = len(rows)
    out = {"gate": prereg["precondition_gate"]["public_report"], "study3_invalid": False, "individuals": n,
           "J_T": {w: judgment([r["class_T"][w] for r in rows], k_table) for w in ("W_R", "W_C")},
           "breakdown": {w: {k: sum(1 for r in rows if r["class_T"][w] == k) for k in CLASSES} for w in WORLDS},
           "two_by_two": {}}
    for a in ("defined", "undefined"):
        for b in ("defined", "undefined"):
            out["two_by_two"][f"W_C_{a}|W_R_{b}"] = sum(
                1 for r in rows if ((r["T"]["W_C"]["sum"] is None) == (a == "undefined"))
                and ((r["T"]["W_R"]["sum"] is None) == (b == "undefined")))
    d = {}
    for w in WORLDS:
        g = GROUP_OF_WORLD[w]
        d[f"T_{w}"] = {**table_of([r["T"][w]["sum"] for r in rows], n, [r["class_T"][w] for r in rows]),
                       "undefined_breakdown": undefined_table(rows, w, "undefined_T")}
        d[f"E_T_{w}"] = spread(rows, w, n)
        d[f"s_counts_{w}"] = {name: {"A1": [r["tallies"][name]["A1"] for r in rows],
                                     "n_U": [r["tallies"][name]["n_U"] for r in rows]}
                              for name in CLONES if name.split("_")[1] == g}
        d[f"T_by_background_{w}"] = {**{c: table_of([r["T"][w][c] for r in rows], n) for c in RULES},
                                     "signs_A1_A2": nine([(r["T"][w]["A1"], r["T"][w]["A2"]) for r in rows])}
        having_k = [r for r in rows if r["k_star"][g] is not None]
        d[f"E_T_with_k_star_{w}"] = spread(having_k, w, len(having_k))
        moved = [r for r in rows if r["class_T"][w] in ("plus", "minus")]
        d[f"one_window_differences_{w}"] = {
            "T_nonzero": len(moved),
            "both_backgrounds_at_most_one_window": sum(1 for r in moved
                                                       if max(r["windows_differ"][w][c] for c in RULES) <= 1),
            "differing_windows": {c: summary([r["windows_differ"][w][c] for r in moved]) for c in RULES}}
        d[f"S_{w}"] = {**table_of([r["S"][w]["sum"] for r in rows], n, [r["class_S"][w] for r in rows]),
                       "undefined_breakdown": undefined_table(rows, w, "undefined_S"),
                       "by_background": {c: table_of([r["S"][w][c] for r in rows], n) for c in RULES},
                       "signs_S_T": nine([(r["S"][w]["sum"], r["T"][w]["sum"]) for r in rows]),
                       "T_nonzero_with_S_zero_or_undefined": {
                           k: sum(1 for r in moved if r["class_S"][w] == k) for k in ("undefined", "both_zero", "cancellation")},
                       "S_classes_by_T_class": {t: {k: sum(1 for r in rows if r["class_T"][w] == t and r["class_S"][w] == k)
                                                    for k in S_CLASSES} for t in CLASSES},
                       "note": S_NOTE}
        zero_kinds = Counter(r["delta_C_zero"][w] for r in rows if r["delta_C_zero"][w] is not None)
        d[f"delta_C_{w}"] = {**table_of([r["delta_C"][w]["delta"] for r in rows], n),
                             "zero_breakdown": dict(zero_kinds),
                             "per_individual": {str(s): {k: exact(rows_by_seed[s]["delta_C"][w][k]) for k in ("q1", "q2", "delta")}
                                                for s in seeds}}
        d[f"edge_diff_{w}"] = {k: summary([r["edge_diff"][w][k] for r in rows]) for k in sorted(rows[0]["edge_diff"][w])} \
            if rows else {}
        d[f"delta_R_{w}"] = table_of([r["delta_R"][w] for r in rows], n)
    d["I"] = {**table_of([r["I"]["sum"] for r in rows], n),
              "m_I": sum(1 for r in rows if r["I"]["sum"] is not None),
              "zero_breakdown": {k: sum(1 for r in rows if r["class_I"] == k) for k in ("both_zero", "equal_nonzero")},
              "by_background": {c: table_of([r["I"][c] for r in rows], n) for c in RULES},
              "signs_T_W_C_T_W_R": nine([(r["T"]["W_C"]["sum"], r["T"]["W_R"]["sum"]) for r in rows]),
              "note": I_NOTE}
    d["Delta"] = {**table_of([r["Delta"] for r in rows], n),
                  "zero_breakdown": {k: sum(1 for r in rows if r["Delta_zero"] == k) for k in ("both_zero", "equal_nonzero")},
                  "ratio_abs_Delta_over_abs_delta_C_W_C": summary([r["ratio"][1] for r in rows if r["ratio"][0] == "defined"]),
                  "ratio_excluded": {k: sum(1 for r in rows if r["ratio"][0] == k) for k in ("0/0", "nonzero/0")}}
    d["edge_diff_K3"] = {k: summary([r["edge_diff"]["K3"][k] for r in rows]) for k in sorted(rows[0]["edge_diff"]["K3"])} \
        if rows else {}
    d["f1_complement_max"] = {k: float(max((r["f1"][k] for r in rows), default=0)) for k in ("W_C", "W_R", "K3")}
    d["K3_bridge"] = {"signs_K3_K4_W_C": nine([(r["delta_C"]["K3"]["delta"], r["delta_C"]["W_C"]["delta"]) for r in rows]),
                      "difference_K4_minus_K3": summary([r["delta_C"]["W_C"]["delta"] - r["delta_C"]["K3"]["delta"]
                                                         for r in rows]),
                      "delta_C_K3": table_of([r["delta_C"]["K3"]["delta"] for r in rows], n),
                      "note": K3_NOTE}
    d["counts"] = {"consequences": {name: summary([r["consequences"][name] for r in rows]) for name in BODIES + CLONES},
                   "firing_to_P_E": ({name: {role: summary([r["firing"][name][role] for r in rows])
                                             for role in rows[0]["firing"][name]} for name in BODIES} if rows else {})}
    d["scale"] = {}
    for name in (BODIES if rows else ()):
        first = rows[0]["scale"][name]
        d["scale"][name] = {
            "design": {"p_mutual_pairs": first["p"], "q_one_way_edges": first["q"], "missing_pairs": first["missing"],
                       "degree": first["degree"], "input_bound": {u: float(v) for u, v in first["input_bound"].items()}},
            "M_ideal": float(first["M_ideal"]),
            "M": summary([r["scale"][name]["M"] for r in rows]),
            "abs_M_minus_ideal_max": float(max(abs(r["scale"][name]["M"] - r["scale"][name]["M_ideal"]) for r in rows)),
            "input_sum": {u: summary([r["scale"][name]["input_sum"][u] for r in rows]) for u in first["input_sum"]},
            "output_sum": {u: summary([r["scale"][name]["output_sum"][u] for r in rows]) for u in first["output_sum"]}}
    d["scale_notes"] = SCALE_NOTES
    withdrawn = {k: any(r["violations"][k] for r in rows) for k in ("W_C", "W_R", "K3")}
    d["zero_table"] = {}
    for s in seeds:
        r = rows_by_seed[s]
        if any(r["class_T"][w] not in ("plus", "minus") or r["class_S"][w] not in ("plus", "minus") for w in WORLDS) \
                or any(any(r["labels"][k].values()) for k in withdrawn):
            d["zero_table"][str(s)] = {
                "class_T": r["class_T"], "undefined_T": r["undefined_T"], "class_S": r["class_S"],
                "undefined_S": r["undefined_S"], "k_star": r["k_star"],
                "silent_source": {k: None if withdrawn[k] else sorted(src for src in ("source1", "source2")
                                                                      if r["labels"][k][src]) for k in withdrawn}}
    d["silence"] = {"E": {k: exact(v) for k, v in bounds.items()},
                    "violations": {k: sum(len(r["violations"][k]) for r in rows) for k in withdrawn},
                    "labels_withdrawn": withdrawn,
                    "individuals_with_label": {k: None if withdrawn[k] else sum(1 for r in rows if any(r["labels"][k].values()))
                                               for k in withdrawn}}
    out["descriptions"] = d
    out["notes"] = NOTES
    out["seeds"] = seeds
    return json.loads(json.dumps(out, ensure_ascii=False))       # JSON に通した形（キーは文字列、組は列）


# ---- 照合 ----------------------------------------------------------------------------------------------------------

def compare(mine, theirs, path: str = "result") -> tuple[int, list[str]]:
    """欄の組・列の長さ・葉の値と型まで比べる。許す違いは Clopper–Pearson の端点（interval_95 の要素）の 1e-9 だけ。"""
    if isinstance(mine, dict):
        if not isinstance(theirs, dict):
            return 1, [f"{path}：辞書でない"]
        checks, found = 1, []
        if set(mine) != set(theirs):
            found.append(f"{path}：欄の組が違う（足りない {sorted(set(mine) - set(theirs))}、余分 {sorted(set(theirs) - set(mine))}）")
        for k in sorted(set(mine) & set(theirs)):
            c, f = compare(mine[k], theirs[k], f"{path}.{k}")
            checks, found = checks + c, found + f
        return checks, found
    if isinstance(mine, list):
        if not isinstance(theirs, list) or len(mine) != len(theirs):
            return 1, [f"{path}：列の長さが違う"]
        checks, found = 1, []
        for i, (a, b) in enumerate(zip(mine, theirs)):
            c, f = compare(a, b, f"{path}[{i}]")
            checks, found = checks + c, found + f
        return checks, found
    if type(mine) is not type(theirs):
        return 1, [f"{path}：型が違う"]
    if isinstance(mine, float) and path.endswith(("interval_95[0]", "interval_95[1]")):
        return 1, ([] if abs(mine - theirs) <= LOOSE else [f"{path}：区間の端点が {LOOSE} より違う"])
    return 1, ([] if mine == theirs else [f"{path}：値が違う"])


META_BASE_KEYS = {"experiment", "step", "seed", "prereg_sha256"}
FORM_ERRORS = (KeyError, TypeError, ValueError, IndexError, AttributeError, ArithmeticError, RecursionError,
               RecheckInputError)
READ_ERRORS = (OSError, EOFError, ValueError, zlib.error, RecursionError, RecheckInputError)   # gzip・UTF-8・JSON・形


def meta_problems(meta: dict, seed: int, expected_meta: dict | None) -> list[str]:
    """記録の meta の欄の組と、渡された値（測定の commit・照合のファイル・道具のファイルなど）との一致。照合のファイルのうち
    設計の 3 つは、この道具が書き起こした固定の SHA-256 とも照らす（渡された値だけに頼らない）。"""
    if expected_meta is None:
        return []
    out = []
    if set(meta) != META_BASE_KEYS | set(expected_meta) or meta.get("experiment") != "0045_study3":
        out.append(f"{seed}：meta の欄の組")
    if any(meta.get(k) != v for k, v in expected_meta.items()):
        out.append(f"{seed}：meta の値が、承認の記録の測定の commit・照合のファイル・道具と違う")
    files = meta.get("checked_files")
    if "checked_files" in expected_meta and (not isinstance(files, dict) or any(
            files.get(name) != sha for name, (_file, sha) in DESIGN_FILES.items())):
        out.append(f"{seed}：meta の設計のファイルの SHA-256 が固定の値と違う")
    return out


def recheck(sealed: Path, result: dict, *, base: Path = HERE, seeds: list[int] | None = None,
            expected_meta: dict | None = None) -> dict:
    """本番の封印の記録から結果を組み立て直し、解析の結果と照らす。返すのは照らした数・不一致（道と理由）・来歴の問題と、
    判定の組み立て直しの要約（値は封印の中だけで使う）。

    expected_meta：記録の meta に求める値（走らせる口が、承認の記録から渡す：experiment・step・seed・prereg_sha256 のほかの欄の
    すべて）。渡されなければ、meta は段・seed・事前登録と、個体の間の測定の commit の一致だけを照らす。
    記録の形が崩れていても例外にせず、その個体の来歴の問題として数える。
    """
    design = load_design(base)
    plan = plan_of(design["declaration"], design["fixed_before_gate"])
    seeds = main_seeds(design["fixed_before_gate"]) if seeds is None else seeds
    k_table = thresholds(design["preregistration"])
    bounds = silence_bounds()
    prereg_sha = DESIGN_FILES["preregistration"][1]
    def stopped(problems: list[str]) -> dict:
        return {"checks": len(seeds), "mismatches": problems, "recomputed": None}

    present = sorted(p.name for p in sealed.iterdir() if p.name.startswith("individual_"))
    if present != sorted(record_name(s) for s in seeds):          # 組が違えば、どの記録も読まない
        return stopped(["本番の個体の記録の組が、本番の seed とちょうど同じではない（欠け・重複・余分）"])

    # 第一巡：全個体の記録・meta・来歴・入力の最小の形（量は書き起こさない）。個体のバイトの SHA-256 を持つ
    problems: list[str] = []
    digests, commits = {}, set()
    for s in seeds:
        try:
            raw = read_bytes(sealed, s)
            digests[s] = hashlib.sha256(raw).hexdigest()
            data = parse_record(raw, s)
        except READ_ERRORS as exc:
            problems.append(f"{s}：記録を読めない（{type(exc).__name__}）")
            continue
        finally:
            raw = None
        try:
            commits.add(json.dumps(data["meta"].get("measurement_commit")))
            problems += provenance(data, s, plan, prereg_sha) + meta_problems(data["meta"], s, expected_meta)
        except FORM_ERRORS as exc:
            problems.append(f"{s}：記録の形（{type(exc).__name__}）")
        data = None
    if len(commits) > 1:
        problems.append("個体によって測定の commit が違う")
    if problems:
        return stopped(problems)

    # 第二巡：全件が通った後だけ、個体ごとに読み直して量を書き起こす（バイトが第一巡と同じことを確かめてから）
    rows = {}
    for s in seeds:
        try:
            raw = read_bytes(sealed, s)
            if hashlib.sha256(raw).hexdigest() != digests[s]:
                return stopped([f"{s}：記録が第一巡の後に変わった"])
            rows[s] = individual(parse_record(raw, s)["run"], plan, bounds)
        except READ_ERRORS + FORM_ERRORS as exc:
            return stopped([f"{s}：量を書き起こせない（{type(exc).__name__}）"])
        finally:
            raw = None

    # 最後：組み立て直した結果と、解析の結果の照合
    mine = expected_result(rows, design["preregistration"], k_table, bounds)
    n, found = compare(mine, result)
    return {"checks": n + len(seeds), "mismatches": found,
            "recomputed": {w: {k: mine["J_T"][w][k] for k in ("outcome", "m_nonzero", "m_def", "plus", "minus", "k")}
                           for w in ("W_R", "W_C")}}
