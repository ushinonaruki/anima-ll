"""Claude が連携フォルダから直接読む記録をまとめる（本人の手での添付は要らない）。

  check  GO の前：out の下の環境・setup・事前の確認・容量試験・Windows 側の記録の一覧と SHA-256 を
         out/return/check-<時刻>/SUMMARY.json に書く（中身は写さない。現象の値は含まない）
  final  解析・検算の後：report.json・analysis_log.jsonl・検算の JSON を out/results/ にバイトのまま写し（上書きしない）、
         写しの SHA-256 を元と照らす。解析の後の data/experiments/0043 の全ファイルの一覧（相対パス・SHA-256・bytes）を
         out/results/data_manifest_after.json に書き、原記録 601/601 と run.lock が manifest のままであることを照らす。
         どれかが合わなければ 0 でない終了コード（記録は消さない）
原記録の raw は写さない（Claude の側に保全した写しがある）。
"""
from __future__ import annotations

import json
import shutil
import sys

from common import (DATA, EXPECTED, OUT, PACKAGE, RESULTS, create_exclusive, now, sha256_file, stamp, verify_manifest,
                    write_json)

LISTED = ("env", "setup", "preflight", "capacity", "windows", "docker", "run")


def listing() -> list[dict]:
    out = []
    for sub in LISTED:
        root = OUT / sub
        if root.is_dir():
            for p in sorted(root.rglob("*")):
                if p.is_file():
                    out.append({"path": p.relative_to(OUT).as_posix(), "sha256": sha256_file(p), "bytes": p.stat().st_size})
    return out


def main() -> int:
    stage = sys.argv[1] if len(sys.argv) > 1 else "check"
    if stage not in ("check", "final"):
        raise SystemExit("段階は check か final")
    summary = {"stage": stage, "at": now(), "measurement_commit": EXPECTED["measurement_commit"], "files": listing()}
    problems = []
    if stage == "final":
        dest = OUT / "results"
        dest.mkdir(parents=True, exist_ok=True)
        copies = {}
        for src in (DATA / "report.json", DATA / "analysis_log.jsonl", RESULTS / EXPECTED["recheck_json"]):
            if not src.is_file():
                problems.append(f"{src.name} がない")
                continue
            dst = dest / src.name
            if dst.exists():
                problems.append(f"out/results/{src.name} が既にある（上書きしない）")
                continue
            shutil.copyfile(src, dst)
            same = sha256_file(src) == sha256_file(dst) and src.stat().st_size == dst.stat().st_size
            copies[src.name] = {"sha256": sha256_file(dst), "bytes": dst.stat().st_size, "same_as_source": same}
            if not same:
                problems.append(f"out/results/{src.name} の写しが元と違う")
        manifest = json.loads((PACKAGE / "manifest_601.json").read_text(encoding="utf-8"))
        m = verify_manifest(DATA, manifest)
        unchanged = (m["matched"] == m["listed"] == EXPECTED["record_count"] and not m["problems"]
                     and set(m["unexpected_files"]) <= {"report.json", "analysis_log.jsonl"})
        if not unchanged:
            problems.append("原記録 601/601・run.lock が manifest のままではない")
        after = [{"path": p.relative_to(DATA).as_posix(), "sha256": sha256_file(p), "bytes": p.stat().st_size}
                 for p in sorted(DATA.rglob("*")) if p.is_file()]
        try:
            create_exclusive(dest / "data_manifest_after.json",
                             json.dumps({"root": EXPECTED["data_root"], "count": len(after), "files": after},
                                        ensure_ascii=False, indent=1) + "\n")
        except FileExistsError:
            problems.append("out/results/data_manifest_after.json が既にある（上書きしない）")
        summary |= {"copies": copies, "records_unchanged_601": unchanged, "data_files_after": len(after)}
    summary["problems"] = problems
    summary["passed"] = not problems
    path = write_json(OUT / "return" / f"{stage}-{stamp()}" / "SUMMARY.json", summary)
    for p in problems:
        print(f"NG  {p}")
    print(("ok" if not problems else "ng があります（記録は消さずに残します）") + f"：{path.relative_to(OUT).as_posix()}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
