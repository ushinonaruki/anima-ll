"""合成の記録だけによる、全件相当の容量試験（本番の出力先・本番の seed・本番の raw は使わない）。

段階（capacity.sh が順に、それぞれ別のプロセスで、/usr/bin/time -v を付けて呼ぶ）：
  gen      合成の seed 36301〜36399 の 99 個体を、固定 commit の run.execute（mode "synthetic"）で /work/capacity/out に作る。
           構成は契約テストの "zero" の角（source1・source2 を静かにする。複製の系を 40 すべて作る、上限側の構成）
  analyze  analyze.py の main と同じ順で、99 個体の raw を読み、来歴を照らし、analyze_runs で report を作って書く。
           本番の 200 個体に足りない 101 個体分は、同じ合成の raw をもう一度ずつ読み込んで（別のオブジェクトとして）持ち続ける
  recheck  recheck.recheck_directory を合成の出力先に当てる。同じく 101 個体分を、先に読み込んで持ち続ける
  hold     合成の raw を、全件相当の hold_factor 倍（既定 2 倍 = 400 個体分）同時に持ち、実際に使えることを確かめる
  summary  各段階の終了コード・最大 RSS・時間と、実効の上限を比べた結果を /out/capacity/capacity_summary_<時刻>.json に書く
表示するのは件数・ok／ng・メモリーと時間だけ。合成の report・検算の中身は表示も返送もせず、summary の後に消す。
"""
from __future__ import annotations

import dataclasses
import gzip
import json
import os
import resource
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from common import CAPACITY, EXPECTED, OUT, REPO, now, parse_time, stamp, tools, write_json

T = tools()
AN, RC, R = T["AN"], T["RC"], T["R"]
COMMIT = EXPECTED["measurement_commit"]
CAP_OUT = CAPACITY / "out"
STATE = CAPACITY / "state"
REPORT_DIR = OUT / "capacity"
SYN = list(range(EXPECTED["synthetic_seeds"][0], EXPECTED["synthetic_seeds"][1] + 1))
SEEDS = SYN[: int(os.environ.get("CAP_SEEDS", len(SYN)))]          # 既定は 99 個体すべて（試験のときだけ減らす）
TOTAL = int(os.environ.get("CAP_TOTAL", EXPECTED["individuals"]))   # 同時に持つ raw の数（本番と同じ 200）
HOLD_FACTOR = float(os.environ.get("CAP_HOLD_FACTOR", EXPECTED["thresholds"]["hold_factor"]))
THETA_HIGH, LAMBDA = 0.55, 0.85                                     # 契約テストの THETA[1]・LAMBDA と同じ


def silent_values() -> tuple[float, float]:
    """契約テスト _silent_values と同じ：g ＝ c／(1 − λ) − θ が −E_S のすぐ下になる (θ, c)。"""
    return THETA_HIGH, (THETA_HIGH - AN.E_S - 1e-9) * (1 - LAMBDA)


def place(system, values: dict) -> None:
    """契約テスト _place と同じ置き方（Pulse 0 で Unit の θ・c と初期の activity を置く）。"""
    A = R.W.A
    roles = system.roles.as_dict()
    for role, (theta, c) in values.items():
        u = system.app.units.get(roles[role])
        u = u._inner if isinstance(u, A.CompetitionTap) else u
        u._dynamics = dataclasses.replace(u._dynamics, threshold=theta, intrinsic_drive_per_second=c)
        u.import_state(u.export_state() | {"activity": theta / 2})


def zero_corner(seed: int) -> dict:
    """run.measure と同じ計算に、契約テストの "zero" の角の値を置くだけ（別のプロセスで呼ばれる）。"""
    original = R.W.build_body
    values = {"source1": silent_values(), "source2": silent_values()}

    def build(plan_, seed_, rule_c, *, log=None):
        s = original(plan_, seed_, rule_c, log=log)
        place(s, values)
        return s
    R.W.build_body = build
    try:
        return R.W.measure_seed(R.PROTOCOL, seed)
    finally:
        R.W.build_body = original


def peak_mib() -> float:
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


def raw_path(seed: int) -> Path:
    return AN.G.seed_dir(CAP_OUT, seed) / AN.G.RAW


def ballast(n: int) -> list:
    """本番の個体数に足りない分：合成の raw を、analyze.read_raw と同じ読み方で、別のオブジェクトとして読み込む。"""
    return [AN.read_raw(raw_path(SEEDS[i % len(SEEDS)])) for i in range(n)]


def stage_gen() -> dict:
    if CAPACITY.exists():
        raise SystemExit(f"{CAPACITY} が既にある。前の容量試験の跡を消してからにする（中身は合成の記録だけ）")
    CAPACITY.mkdir(parents=True)
    log = open(CAPACITY / "gen.log", "w", encoding="utf-8")         # seed ごとの進み具合（返送しない）
    stdout, sys.stdout = sys.stdout, log
    try:
        done = R.execute("synthetic", SEEDS, CAP_OUT, REPO, COMMIT, runner=zero_corner,
                         executor_factory=lambda n: ProcessPoolExecutor(max_workers=n))
    finally:
        sys.stdout = stdout
        log.close()
    built = {len(AN.read_raw(raw_path(s))["run"]["clones"]) for s in done["completed"]}
    return {"individuals": len(done["completed"]), "failed": len(done["failed"]),
            "all_completed": done["completed"] == SEEDS and not done["failed"] and not done["not_started"],
            "clones_built_all_40": built == {40}}


def stage_analyze() -> dict:
    """analyze.py の main（L1690〜1725）と同じ順。O1 の記録は合成の出力先にないので、o1 を空として渡す（容量だけを測る）。"""
    AN.G.verify_clean_commit(REPO, COMMIT)
    records = AN.verify_records(CAP_OUT, "synthetic", SEEDS)
    shas, runs = {}, {}
    for s in SEEDS:
        shas[str(s)] = AN.G.sha256_file(raw_path(s))
        runs[s] = AN.read_raw(raw_path(s))
    extra = ballast(TOTAL - len(SEEDS))
    provenance = AN.provenance_problems(CAP_OUT, runs, "synthetic")
    report = AN.analyze_runs(runs, "synthetic", o1=[])
    AN.G.verify_clean_commit(REPO, COMMIT)
    report["measurement_commit"] = records["measurement_commit"]
    text = json.dumps(report, ensure_ascii=False, indent=1).encode("utf-8")
    AN.G.write_once(CAP_OUT / AN.REPORT, text)
    return {"individuals": len(runs), "ballast": len(extra), "held_raws": len(runs) + len(extra),
            "records_complete": records["state"] == "complete", "provenance_ok": provenance == [],
            "valid": report.get("valid") is True, "report_mib": round(len(text) / 2 ** 20, 2), "peak_mib_self": peak_mib()}


def stage_recheck() -> dict:
    extra = [json.loads(gzip.decompress(raw_path(SEEDS[i % len(SEEDS)]).read_bytes()).decode("utf-8"))
             for i in range(TOTAL - len(SEEDS))]                     # recheck.read_directory と同じ読み方
    result = RC.recheck_directory(CAP_OUT)
    expected = RC.o1_problems(CAP_OUT, COMMIT, REPO) + RC.seed_set_problems("synthetic", SEEDS)
    unexpected = [m for m in result["mismatches"] if m not in expected]
    return {"individuals": result["individuals"], "ballast": len(extra), "held_raws": result["individuals"] + len(extra),
            "checks": result["checks"], "expected_mismatches_only": not unexpected and result["recomputed"] is not None,
            "mismatches_total": len(result["mismatches"]), "mismatches_expected_by_design": len(expected),
            "peak_mib_self": peak_mib()}


def stage_hold() -> dict:
    n = int(round(TOTAL * HOLD_FACTOR))
    held = ballast(n)
    avail = None
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            avail = round(int(line.split()[1]) / 2 ** 20, 2)
    return {"held_raws": len(held), "hold_factor": HOLD_FACTOR, "available_gib_while_holding": avail,
            "peak_mib_self": peak_mib()}


def stage_summary() -> dict:
    from env_report import collect
    env = collect("capacity-summary")["effective"]
    stages = {}
    for name in ("gen", "analyze", "recheck", "hold"):
        res = STATE / f"{name}.json"
        stages[name] = {"time": parse_time(REPORT_DIR / f"{name}.time"),
                        "exit": (REPORT_DIR / f"{name}.exit").read_text().strip() if (REPORT_DIR / f"{name}.exit").exists() else None,
                        "result": json.loads(res.read_text(encoding="utf-8")) if res.exists() else None}
    peak = max((stages[n]["time"].get("max_rss_gib", 0) for n in ("analyze", "recheck")), default=0)
    t = EXPECTED["thresholds"]
    ok = {
        "四つの段階が exit 0": all(stages[n]["exit"] == "0" for n in stages),
        f"合成 {len(SEEDS)} 個体がすべて completed、複製の系 40 をすべて作った": bool(stages["gen"]["result"]) and stages["gen"]["result"]["all_completed"] and stages["gen"]["result"]["clones_built_all_40"],
        "解析と同じ順の計算で report が valid、来歴 ok": bool(stages["analyze"]["result"]) and stages["analyze"]["result"]["valid"] and stages["analyze"]["result"]["provenance_ok"],
        "検算と同じ計算で、設計上の O1 の記録の欠け以外に不一致なし": bool(stages["recheck"]["result"]) and stages["recheck"]["result"]["expected_mismatches_only"],
        f"実効 RAM が {t['effective_ram_gib_min']} GiB 以上": env["meets_ram_min"],
        f"RAM＋swap が {t['ram_plus_swap_gib_min']} GiB 以上": env["meets_ram_plus_swap"],
        f"解析・検算の最大 RSS の {t['margin_factor']} 倍が実効 RAM 以下": peak > 0 and peak * t["margin_factor"] <= env["ram_gib"],
        f"全件相当の {HOLD_FACTOR:g} 倍を同時に持てた": stages["hold"]["exit"] == "0",
    }
    return {"at": now(), "effective": env, "stages": stages, "peak_rss_gib_analyze_recheck": peak, "checks": ok,
            "passed": all(ok.values()),
            "design": {"seeds": [SEEDS[0], SEEDS[-1], len(SEEDS)], "held_total": TOTAL, "construct": "zero corner (40 clones)",
                       "note": "合成の上限側の構成による推定。本番の raw の大きさの保証ではない"}}


def main() -> int:
    stage = sys.argv[1]
    fn = {"gen": stage_gen, "analyze": stage_analyze, "recheck": stage_recheck, "hold": stage_hold,
          "summary": stage_summary}[stage]
    result = fn()
    if stage == "summary":
        path = write_json(REPORT_DIR / f"capacity_summary_{stamp()}.json", result)
        for k, v in result["checks"].items():
            print(f"{'OK' if v else 'NG'}  {k}")
        e = result["effective"]
        print(f"解析・検算の最大 RSS {result['peak_rss_gib_analyze_recheck']} GiB／実効 RAM {e['ram_gib']} GiB／"
              f"swap {e['swap_gib']} GiB")
        print(("容量試験はすべて ok" if result["passed"] else "ng があります") + f"（記録：{path.name}）")
        if CAPACITY.exists():
            shutil.rmtree(CAPACITY)                                       # 合成の report・検算の中身を残さない
        return 0 if result["passed"] else 1
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / f"{stage}.json").write_text(json.dumps(result, ensure_ascii=False) + "\n", encoding="utf-8")
    write_json(REPORT_DIR / f"{stage}.json", result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
