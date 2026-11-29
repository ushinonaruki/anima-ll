"""固定 commit の clean checkout（checkout）と、原記録のアーカイブの展開・照合（import）。二つは別のサービスで動かす。

  checkout（ネットワークあり。/in はつながない）
    /work/repo に固定 commit（expected.json の measurement_commit）だけを取り寄せ、HEAD・tree・未追跡を含めた clean を確かめる
  import（ネットワークなし。/in を読み取り専用でつなぐ）
    1. checkout の HEAD・tree・clean を確かめ直す
    2. /in のアーカイブの SHA-256 を expected.json と照らし、/work/staging に展開する（通常のファイル・フォルダ以外は拒む）
    3. 同梱の一覧（PACKAGE.json）の全ファイルと、manifest（SHA-256 を expected.json と照合）の 601 件・run.lock を照らす
    4. 原記録を checkout の直下の data/experiments/0043 に移し、もう一度 601/601 を照らす。ほかは /work/package に置く
やり直したときは、照合だけを行う。アーカイブそのもの（/in）には手を付けない。現象の値は表示しない。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tarfile

from common import DATA, EXPECTED, IN, OUT, PACKAGE, REPO, WORK, finish, sha256_file, verify_manifest

STAGING = WORK / "staging"
TOP = EXPECTED["archive_top"]


def git(*args: str, cwd=REPO) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def checkout(checks: dict) -> None:
    commit = EXPECTED["measurement_commit"]
    if not (REPO / ".git").exists():
        REPO.mkdir(parents=True, exist_ok=False)
        git("init", "-q")
        git("remote", "add", "origin", EXPECTED["repo_url"])
        git("fetch", "-q", "--depth", "1", "origin", commit)
        git("-c", "advice.detachedHead=false", "checkout", "-q", "--detach", commit)
    checks["checkout: HEAD が固定 commit"] = git("rev-parse", "HEAD") == commit
    checks["checkout: tree が固定 commit の tree"] = git("rev-parse", "HEAD^{tree}") == EXPECTED["tree"]
    checks["checkout: 作業ツリーが clean（未追跡を含む）"] = git("status", "--porcelain", "--untracked-files=all") == ""


def safe_members(tar: tarfile.TarFile) -> list[tarfile.TarInfo]:
    members = tar.getmembers()
    for m in members:
        parts = m.name.split("/")
        if not (m.isfile() or m.isdir()) or m.name.startswith("/") or ".." in parts or parts[0] != TOP:
            raise SystemExit(f"アーカイブに想定外のもの（{m.name}）。展開しない")
    return members


def import_records(checks: dict, record: dict) -> None:
    archive = IN / EXPECTED["archive_name"]
    checks["アーカイブがある"] = archive.is_file()
    if not archive.is_file():
        return
    checks["アーカイブの SHA-256 が expected.json と一致"] = sha256_file(archive) == EXPECTED["archive_sha256"]
    if DATA.exists():
        record["import"] = "既に展開済み（照合だけを行う）"
    else:
        if not checks["アーカイブの SHA-256 が expected.json と一致"]:
            return
        if STAGING.exists() or PACKAGE.exists():
            raise SystemExit(f"{STAGING} か {PACKAGE} が既にある（途中で止まった跡）。消さずに Claude に連絡する")
        STAGING.mkdir(parents=True)
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(STAGING, members=safe_members(tar), filter="data")
        top = STAGING / TOP
        listing = json.loads((top / "PACKAGE.json").read_text(encoding="utf-8"))
        bad = [f["path"] for f in listing["files"]
               if not (top / f["path"]).is_file() or (top / f["path"]).stat().st_size != f["bytes"]
               or sha256_file(top / f["path"]) != f["sha256"]]
        present = {str(p.relative_to(top)) for p in top.rglob("*") if p.is_file()} - {"PACKAGE.json"}
        checks["同梱の一覧の全ファイルの SHA-256・bytes が一致"] = not bad and present == {f["path"] for f in listing["files"]}
        man_path = top / "manifest_601.json"
        checks["manifest の SHA-256 が expected.json と一致"] = sha256_file(man_path) == EXPECTED["manifest_sha256"]
        manifest = json.loads(man_path.read_text(encoding="utf-8"))
        staged = verify_manifest(top / EXPECTED["data_root"], manifest)
        checks["展開した原記録が manifest と 601/601 一致（run.lock を含む）"] = (
            staged["matched"] == staged["listed"] == EXPECTED["record_count"] and not staged["problems"]
            and not staged["unexpected_files"])
        if not all(checks.values()):
            return
        DATA.parent.mkdir(parents=True, exist_ok=True)
        os.rename(top / EXPECTED["data_root"], DATA)                 # 同じボリュームの中の移動（写し直さない）
        for d in (top / "data/experiments", top / "data"):
            d.rmdir()
        os.rename(top, PACKAGE)
        STAGING.rmdir()
        record["import"] = "展開した"
    manifest = json.loads((PACKAGE / "manifest_601.json").read_text(encoding="utf-8"))
    final = verify_manifest(DATA, manifest)
    checks["checkout の data/experiments/0043 が manifest と 601/601 一致（run.lock を含む）"] = (
        final["matched"] == final["listed"] == EXPECTED["record_count"] and not final["problems"]
        and not final["unexpected_files"])
    checks["解析・検算の出力がまだない"] = not any(
        (DATA / n).exists() for n in ("report.json", "analysis_log.jsonl")) and not (WORK / "results").exists()
    record["manifest_check"] = {k: (len(v) if isinstance(v, list) else v) for k, v in final.items()}


def main() -> int:
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step not in ("checkout", "import"):
        raise SystemExit("使い方：setup.py checkout か setup.py import")
    checks, record = {}, {"step": step, "expected": {k: EXPECTED[k] for k in ("measurement_commit", "tree", "archive_sha256",
                                                                               "manifest_sha256")}}
    if step == "checkout":
        checkout(checks)
    else:
        if not (REPO / ".git").exists():
            raise SystemExit("checkout がまだない（先に checkout のサービスを動かす）")
        checkout(checks)                                             # 取り寄せ済みなので、ここでは照合だけ（ネットワークなし）
        if all(checks.values()):
            import_records(checks, record)
            checks["展開の後も作業ツリーが clean（data は Git の管理外）"] = git("status", "--porcelain", "--untracked-files=all") == ""
    return finish(f"setup_{step}", checks, record, OUT / "setup")


if __name__ == "__main__":
    sys.exit(main())
