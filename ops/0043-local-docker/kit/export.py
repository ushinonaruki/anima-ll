"""Claude に返すパッケージを作る：/out/return/return-0043-<段階>-<時刻>.tar.gz と、その SHA-256。

  check  GO の前：環境の記録・setup・事前の確認・容量試験の要約・Windows 側の記録（現象の値を含まない）
  final  解析・検算の後：上に加えて report.json・analysis_log.jsonl・検算の JSON と、/out/run の起動の印・終了コード・
         標準出力／標準エラー・time の要約（最大 RSS・経過時間・終了状態だけ）。原記録 601/601 が変わっていないことも照らす
原記録（raw）は入れない（Claude の側に保全した写しがある）。
"""
from __future__ import annotations

import io
import json
import sys
import tarfile
from pathlib import Path

from common import DATA, EXPECTED, OUT, PACKAGE, RESULTS, now, parse_time, sha256_file, stamp, verify_manifest, write_json


def add_tree(tar: tarfile.TarFile, root: Path, arc: str, pattern: str = "*") -> list[str]:
    names = []
    if root.is_dir():
        for p in sorted(root.glob(pattern)):
            if p.is_file():
                tar.add(p, arcname=f"{arc}/{p.name}")
                names.append(f"{arc}/{p.name}")
    return names


def add_bytes(tar: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    tar.addfile(info, io.BytesIO(data))


def main() -> int:
    stage = sys.argv[1] if len(sys.argv) > 1 else "check"
    if stage not in ("check", "final"):
        raise SystemExit("段階は check か final")
    dest = OUT / "return" / f"return-0043-{stage}-{stamp()}.tar.gz"
    dest.parent.mkdir(parents=True, exist_ok=True)
    summary = {"stage": stage, "at": now(), "measurement_commit": EXPECTED["measurement_commit"]}
    with tarfile.open(dest, "w:gz") as tar:
        names = []
        for sub, pattern in (("env", "*.json"), ("setup", "*.json"), ("preflight", "*.json"), ("capacity", "*.json"),
                             ("capacity", "*.exit"), ("capacity", "*.stderr"), ("windows", "*.json"), ("docker", "*.txt")):
            names += add_tree(tar, OUT / sub, sub, pattern)
        cap_times = {p.stem: parse_time(p) for p in sorted((OUT / "capacity").glob("*.time"))}
        add_bytes(tar, "capacity/time_summary.json", json.dumps(cap_times, ensure_ascii=False, indent=1).encode("utf-8"))
        if stage == "final":
            run = OUT / "run"
            for n in ("analyze.started", "analyze.exit", "analyze.stdout", "analyze.stderr",
                      "recheck.started", "recheck.exit", "recheck.stdout", "recheck.stderr"):
                if (run / n).is_file():
                    tar.add(run / n, arcname=f"run/{n}")
                    names.append(f"run/{n}")
            times = {n: parse_time(run / f"{n}.time") for n in ("analyze", "recheck")}
            add_bytes(tar, "run/time_summary.json", json.dumps(times, ensure_ascii=False, indent=1).encode("utf-8"))
            for p, arc in ((DATA / "report.json", "results/report.json"),
                           (DATA / "analysis_log.jsonl", "results/analysis_log.jsonl"),
                           (RESULTS / EXPECTED["recheck_json"], f"results/{EXPECTED['recheck_json']}")):
                if p.is_file():
                    tar.add(p, arcname=arc)
                    names.append(arc)
                    summary[f"sha256:{arc}"] = sha256_file(p)
            manifest = json.loads((PACKAGE / "manifest_601.json").read_text(encoding="utf-8"))
            m = verify_manifest(DATA, manifest)
            summary["records_unchanged_601"] = (m["matched"] == m["listed"] == EXPECTED["record_count"]
                                                and not m["problems"]
                                                and set(m["unexpected_files"]) <= {"report.json", "analysis_log.jsonl"})
        summary["files"] = names
        add_bytes(tar, "SUMMARY.json", json.dumps(summary, ensure_ascii=False, indent=1).encode("utf-8"))
    digest = sha256_file(dest)
    (dest.parent / (dest.name + ".sha256")).write_text(f"{digest}  {dest.name}\n", encoding="ascii")
    write_json(OUT / "return" / f"{dest.name}.summary.json", summary | {"archive_sha256": digest})
    if stage == "final":
        print(f"{'OK' if summary['records_unchanged_601'] else 'NG'}  原記録 601/601 が変わっていない")
    print(f"返送のパッケージ：out\\return\\{dest.name}")
    print(f"SHA-256：{digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
