"""合成の記録だけによる、全件相当の容量試験（本番の出力先・本番の seed・本番の raw は使わない）。

使い方：python /kit/capacity.py run（compose の capacity サービス）。試験ごとに番号（時刻と乱数）を付け、記録を混ぜない：
  /out/capacity/<番号>/      各段階の終了コード・time -v の出力・標準出力／標準エラー・結果の要約、最後に capacity_summary.json
  /work/capacity/<番号>/     合成の記録（返送しない。合格したときだけ合成の report・raw を消す。失敗したときは何も消さない）

二つの構成（固定 commit の run.execute、mode "synthetic"、seed 36301〜36399 の 99 個体）：
  zero    契約テストの "zero" の角（source1・source2 を静かにする）。複製の系を 40 すべて作る、系の数の上限側
  active  cue・source1・source2 をすべて EASY（最も発火しやすい角）。活動の多い側
段階（それぞれ別のプロセスで、/usr/bin/time -v を付ける）：
  gen:<構成>      合成の 99 個体を作る
  analyze:<構成>  analyze.py の main と同じ順の計算（全 raw の読み込み → 来歴 → analyze_runs → report を書く）。
                  本番の 200 個体に足りない 101 個体分は、同じ構成の合成の raw を、別のオブジェクトとして読み込んで持ち続ける
  recheck:<構成>  recheck.recheck_directory。同じく 101 個体分を先に読み込んで持ち続ける
  hold            zero の raw を、全件相当の 2 倍（400 個体分）同時に持つ
保守的な見込み（本番の raw は使わない）：各段階の最大 RSS、それを本番の raw の gzip の合計（expected.json）と持った合成の raw の
gzip の合計の比で伸ばした値、系 1 つあたりの最大 RSS × 43 系 × 200 個体、の最大。本番の直前に要る余裕 ＝ その 2 倍。
表示・返送するのは件数・ok／ng・メモリーと時間だけ。
"""
from __future__ import annotations

import dataclasses
import gzip
import json
import os
import re
import resource
import secrets
import shutil
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from common import CAPACITY, EXPECTED, GiB, OUT_CAP, REPO, identity, now, parse_time, stamp, tools, write_json

T = tools()
AN, RC, R = T["AN"], T["RC"], T["R"]
COMMIT = EXPECTED["measurement_commit"]
TH = EXPECTED["thresholds"]
SYN = list(range(EXPECTED["synthetic_seeds"][0], EXPECTED["synthetic_seeds"][1] + 1))
FULL = {"seeds": len(SYN), "total": EXPECTED["individuals"], "hold_factor": float(TH["hold_factor"])}
SEEDS = SYN[: int(os.environ.get("CAP_SEEDS", FULL["seeds"]))]         # 縮小は試験のときだけ（縮小した試験は合格にならない）
TOTAL = int(os.environ.get("CAP_TOTAL", FULL["total"]))
HOLD_FACTOR = float(os.environ.get("CAP_HOLD_FACTOR", FULL["hold_factor"]))
REDUCED = (len(SEEDS), TOTAL, HOLD_FACTOR) != (FULL["seeds"], FULL["total"], FULL["hold_factor"])
THETA_HIGH, LAMBDA, EASY = 0.55, 0.85, (0.45, 0.088)                  # 契約テストの THETA[1]・LAMBDA・EASY と同じ
STAGES = ("gen:zero", "gen:active", "analyze:zero", "analyze:active", "recheck:zero", "recheck:active", "hold")


def silent_values() -> tuple[float, float]:
    """契約テスト _silent_values と同じ：g ＝ c／(1 − λ) − θ が −E_S のすぐ下になる (θ, c)。"""
    return THETA_HIGH, (THETA_HIGH - AN.E_S - 1e-9) * (1 - LAMBDA)


def construct_values(name: str) -> dict:
    if name == "zero":
        return {"source1": silent_values(), "source2": silent_values()}
    if name == "active":
        return {"cue": EASY, "source1": EASY, "source2": EASY}
    raise ValueError(name)


def place(system, values: dict) -> None:
    """契約テスト _place と同じ置き方（Pulse 0 で Unit の θ・c と初期の activity を置く）。"""
    A = R.W.A
    roles = system.roles.as_dict()
    for role, (theta, c) in values.items():
        u = system.app.units.get(roles[role])
        u = u._inner if isinstance(u, A.CompetitionTap) else u
        u._dynamics = dataclasses.replace(u._dynamics, threshold=theta, intrinsic_drive_per_second=c)
        u.import_state(u.export_state() | {"activity": theta / 2})


def _measure(seed: int, name: str) -> dict:
    """run.measure と同じ計算に、構成の値を置くだけ（別のプロセスで呼ばれる）。"""
    original = R.W.build_body
    values = construct_values(name)

    def build(plan_, seed_, rule_c, *, log=None):
        s = original(plan_, seed_, rule_c, log=log)
        place(s, values)
        return s
    R.W.build_body = build
    try:
        return R.W.measure_seed(R.PROTOCOL, seed)
    finally:
        R.W.build_body = original


def zero_runner(seed: int) -> dict:
    return _measure(seed, "zero")


def active_runner(seed: int) -> dict:
    return _measure(seed, "active")


RUNNERS = {"zero": zero_runner, "active": active_runner}


def peak_mib() -> float:
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


class Stage:
    def __init__(self, run_id: str, construct: str = "zero"):
        self.work = CAPACITY / run_id
        self.out_dir = self.work / construct / "out"
        self.construct = construct

    def raw(self, seed: int) -> Path:
        return AN.G.seed_dir(self.out_dir, seed) / AN.G.RAW

    def ballast_seeds(self, n: int) -> list[int]:
        return [SEEDS[i % len(SEEDS)] for i in range(n)]

    def held_measures(self, seeds: list[int]) -> dict:
        gz = sum(self.raw(s).stat().st_size for s in seeds)
        systems = 0
        for s in sorted(set(seeds)):
            n = 3 + len(AN.read_raw(self.raw(s))["run"]["clones"])
            systems += n * seeds.count(s)
        return {"held_gzip_bytes": gz, "held_systems": systems}

    def gen(self) -> dict:
        self.out_dir.parent.mkdir(parents=True, exist_ok=False)
        log = open(self.work / f"gen-{self.construct}.log", "w", encoding="utf-8")   # seed ごとの進み具合（返送しない）
        stdout, sys.stdout = sys.stdout, log
        try:
            done = R.execute("synthetic", SEEDS, self.out_dir, REPO, COMMIT, runner=RUNNERS[self.construct],
                             executor_factory=lambda n: ProcessPoolExecutor(max_workers=n))
        finally:
            sys.stdout = stdout
            log.close()
        built = [len(AN.read_raw(self.raw(s))["run"]["clones"]) for s in done["completed"]]
        return {"individuals": len(done["completed"]), "failed": len(done["failed"]), "not_started": len(done["not_started"]),
                "all_completed": done["completed"] == SEEDS and not done["failed"] and not done["not_started"],
                "clones_built_min": min(built, default=None), "clones_built_max": max(built, default=None),
                "gzip_bytes": sum(self.raw(s).stat().st_size for s in done["completed"])}

    def analyze(self) -> dict:
        """analyze.py の main（L1690〜1725）と同じ順。O1 の記録は合成の出力先にないので、o1 を空として渡す（容量だけを測る）。"""
        AN.G.verify_clean_commit(REPO, COMMIT)
        records = AN.verify_records(self.out_dir, "synthetic", SEEDS)
        shas, runs = {}, {}
        for s in SEEDS:
            shas[str(s)] = AN.G.sha256_file(self.raw(s))
            runs[s] = AN.read_raw(self.raw(s))
        extra_seeds = self.ballast_seeds(TOTAL - len(SEEDS))
        extra = [AN.read_raw(self.raw(s)) for s in extra_seeds]
        provenance = AN.provenance_problems(self.out_dir, runs, "synthetic")
        report = AN.analyze_runs(runs, "synthetic", o1=[])
        AN.G.verify_clean_commit(REPO, COMMIT)
        report["measurement_commit"] = records["measurement_commit"]
        text = json.dumps(report, ensure_ascii=False, indent=1).encode("utf-8")
        AN.G.write_once(self.out_dir / AN.REPORT, text)
        return {"individuals": len(runs), "ballast": len(extra), "held_raws": len(runs) + len(extra),
                "records_complete": records["state"] == "complete", "provenance_ok": provenance == [],
                "valid": report.get("valid") is True, "report_bytes": len(text), "peak_mib_self": peak_mib(),
                **self.held_measures(SEEDS + extra_seeds)}

    def recheck(self) -> dict:
        extra = [json.loads(gzip.decompress(self.raw(s).read_bytes()).decode("utf-8"))   # recheck.read_directory と同じ読み方
                 for s in self.ballast_seeds(TOTAL - len(SEEDS))]
        result = RC.recheck_directory(self.out_dir)
        expected = RC.o1_problems(self.out_dir, COMMIT, REPO) + RC.seed_set_problems("synthetic", SEEDS)
        return {"individuals": result["individuals"], "ballast": len(extra), "held_raws": result["individuals"] + len(extra),
                "checks": result["checks"], "recomputed": result["recomputed"] is not None,
                "mismatches_are_exactly_the_expected_ones": sorted(result["mismatches"]) == sorted(expected),
                "mismatches_total": len(result["mismatches"]), "mismatches_expected_by_design": len(expected),
                "peak_mib_self": peak_mib()}

    def hold(self) -> dict:
        seeds = self.ballast_seeds(int(round(TOTAL * HOLD_FACTOR)))
        held = [AN.read_raw(self.raw(s)) for s in seeds]
        avail = None
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                avail = round(int(line.split()[1]) / 2 ** 20, 2)
        return {"held_raws": len(held), "hold_factor": HOLD_FACTOR, "available_gib_while_holding": avail,
                "peak_mib_self": peak_mib(), **self.held_measures(seeds)}


def run_stage(run_id: str, name: str) -> int:
    kind, _, construct = name.partition(":")
    st = Stage(run_id, construct or "zero")
    result = getattr(st, kind)()
    write_json(OUT_CAP / run_id / f"{name.replace(':', '-')}.json", result)
    return 0


def summarize(run_id: str, gate: dict, stages_run: list[str]) -> dict:
    from env_report import collect
    d = OUT_CAP / run_id
    st = {}
    for name in STAGES:
        f = name.replace(":", "-")
        res = d / f"{f}.json"
        st[name] = {"time": parse_time(d / f"{f}.time"),
                    "exit": (d / f"{f}.exit").read_text().strip() if (d / f"{f}.exit").exists() else None,
                    "result": json.loads(res.read_text(encoding="utf-8")) if res.exists() else None}
    r = {n: (st[n]["result"] or {}) for n in STAGES}
    rss = {n: st[n]["time"].get("max_rss_gib", 0) for n in STAGES}
    n_seeds, total, hold_n = len(SEEDS), TOTAL, int(round(TOTAL * HOLD_FACTOR))
    estimates = {}
    for c in ("zero", "active"):
        held_gz = r[f"analyze:{c}"].get("held_gzip_bytes") or 0
        systems = r[f"analyze:{c}"].get("held_systems") or 0
        for kind in ("analyze", "recheck"):
            p = rss[f"{kind}:{c}"]
            estimates[f"{kind}:{c}:measured"] = p
            estimates[f"{kind}:{c}:scaled_by_formal_gzip"] = round(p * EXPECTED["formal_raw_gzip_total_bytes"] / held_gz, 3) if held_gz else None
            estimates[f"{kind}:{c}:per_system_bound"] = (round(p / systems * TH["structural_systems_max"] * EXPECTED["individuals"], 3)
                                                         if systems else None)
    known = [v for v in estimates.values() if v]
    conservative = max(known) if len(known) == len(estimates) else None
    need = round(TH["margin_factor"] * conservative, 2) if conservative else None
    env = collect("capacity-summary", need if need else TH["available_gib_min_capacity"])
    res = env["resources"]
    eff = res.get("effective", {})
    checks = {
        "全件の規模（合成 99 個体・同時に 200 個体分・2 倍の保持。縮小した試験は合格にしない）": not REDUCED,
        "事前の資源の確認を飛ばしていない": not gate.get("resource_gate_ignored", False),
        "七つの段階をすべて走らせ、すべて exit 0": stages_run == list(STAGES) and all(st[n]["exit"] == "0" for n in STAGES),
        f"zero：合成 {n_seeds} 個体がすべて completed、複製の系 40 をすべて作った":
            r["gen:zero"].get("individuals") == n_seeds and r["gen:zero"].get("all_completed") is True
            and r["gen:zero"].get("clones_built_min") == r["gen:zero"].get("clones_built_max") == 40,
        f"active：合成 {n_seeds} 個体がすべて completed":
            r["gen:active"].get("individuals") == n_seeds and r["gen:active"].get("all_completed") is True,
    }
    for c in ("zero", "active"):
        a, b = r[f"analyze:{c}"], r[f"recheck:{c}"]
        checks[f"analyze:{c}：{n_seeds} 個体＋{total - n_seeds} 個体分を持ち、記録がそろい、来歴 ok、report が valid"] = (
            a.get("individuals") == n_seeds and a.get("ballast") == total - n_seeds and a.get("held_raws") == total
            and a.get("records_complete") is True and a.get("provenance_ok") is True and a.get("valid") is True)
        checks[f"recheck:{c}：{n_seeds} 個体＋{total - n_seeds} 個体分を持ち、組み立て直し、不一致は設計上の O1 の欠けだけ"] = (
            b.get("individuals") == n_seeds and b.get("ballast") == total - n_seeds and b.get("held_raws") == total
            and b.get("recomputed") is True and b.get("mismatches_are_exactly_the_expected_ones") is True)
    checks[f"hold：{hold_n} 個体分を同時に持てた"] = r["hold"].get("held_raws") == hold_n
    checks["すべての段階の最大 RSS が正の値"] = all(rss[n] > 0 for n in STAGES)
    checks["イメージの番号（KIT_IMAGE_ID）と base image の digest が渡っている"] = (
        bool(re.fullmatch(r"sha256:[0-9a-f]{64}", identity()["kit_image_id"] or ""))
        and bool(re.fullmatch(r"python:3\.13\.18-slim-trixie@sha256:[0-9a-f]{64}", identity()["base_image"] or "")))
    checks["保守的な見込みを計算できた"] = conservative is not None
    checks.update(res["checks"])
    checks[f"本番の直前に要る余裕（保守的な見込みの {TH['margin_factor']} 倍）が実効 RAM 以下"] = (
        need is not None and "ram_gib" in eff and need <= eff["ram_gib"])
    return {"run_id": run_id, "at": now(), "identity": identity(), "effective": eff, "gate": gate, "stages": st,
            "estimates_gib": estimates, "conservative_gib": conservative, "required_available_gib": need,
            "checks": checks, "passed": all(checks.values()),
            "design": {"seeds": [SEEDS[0], SEEDS[-1], n_seeds], "held_total": total, "hold": hold_n,
                       "constructs": ["zero", "active"],
                       "note": "合成の構成と本番の gzip の合計による保守的な推定。本番の raw の大きさの保証ではない"}}


def run() -> int:
    run_id = f"{stamp()}-{secrets.token_hex(3)}"
    d = OUT_CAP / run_id
    d.mkdir(parents=True, exist_ok=False)
    (CAPACITY / run_id).mkdir(parents=True, exist_ok=False)
    print(f"容量試験の番号：{run_id}")
    gate = {"resource_gate_ignored": False}
    env = subprocess.run([sys.executable, str(Path(__file__).with_name("env_report.py")), f"capacity-before-{run_id}"])
    if env.returncode != 0:
        if REDUCED and os.environ.get("CAP_IGNORE_RESOURCE_GATE") == "1":
            gate["resource_gate_ignored"] = True                       # 縮小した試験だけ（合格にはならない）
        else:
            print("メモリー・swap・ディスクの確認が通らないので、容量試験を始めない")
            return 2
    pre = subprocess.run([sys.executable, str(Path(__file__).with_name("preflight.py")), "capacity"])
    if pre.returncode != 0:
        print("事前の確認が通らないので、容量試験を始めない")
        return 2
    stages_run = []
    for name in STAGES:
        f = name.replace(":", "-")
        print(f"段階 {name} を始める（{now()}）", flush=True)
        with open(d / f"{f}.stdout", "wb") as so, open(d / f"{f}.stderr", "wb") as se:
            p = subprocess.run(["/usr/bin/time", "-v", "-o", str(d / f"{f}.time"), sys.executable, __file__, "stage", run_id, name],
                               stdout=so, stderr=se, cwd=REPO)
        (d / f"{f}.exit").write_text(f"{p.returncode}\n")
        stages_run.append(name)
        print(f"段階 {name} の終了コード {p.returncode}", flush=True)
        if p.returncode != 0:
            print(f"段階 {name} が失敗した。ここで止める（記録は out/capacity/{run_id}）")
            break
    summary = summarize(run_id, gate, stages_run)
    write_json(d / "capacity_summary.json", summary)
    for k, v in summary["checks"].items():
        print(f"{'OK' if v else 'NG'}  {k}")
    print(f"保守的な見込み {summary['conservative_gib']} GiB／本番の直前に要る余裕 {summary['required_available_gib']} GiB／"
          f"実効 RAM {summary['effective'].get('ram_gib')} GiB")
    if summary["passed"]:
        for c in ("zero", "active"):                                  # 合成の report・raw は残さない（記録と要約は残す）
            shutil.rmtree(CAPACITY / run_id / c / "out", ignore_errors=False)
        print(f"容量試験はすべて ok（記録：out/capacity/{run_id}/capacity_summary.json）")
        return 0
    print(f"ng があります。合成の記録も消さずに残します（out/capacity/{run_id}、/work/capacity/{run_id}）")
    return 1


def main() -> int:
    if len(sys.argv) >= 2 and sys.argv[1] == "run":
        return run()
    if len(sys.argv) == 4 and sys.argv[1] == "stage" and sys.argv[3] in STAGES:
        return run_stage(sys.argv[2], sys.argv[3])
    raise SystemExit("使い方：capacity.py run")


if __name__ == "__main__":
    sys.exit(main())
