"""実験 0043 のローカル Docker での解析・検算の道具の共通部分（標準ライブラリだけ）。

この道具は、固定 commit の checkout の外に置く。checkout の追跡ファイルには何も書かない。
表示・保存するのは、環境・照合の結果（ok／ng・件数）・メモリーと時間の集計だけで、現象の値は表示しない。
"""
from __future__ import annotations

import datetime
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent
EXPECTED = json.loads((KIT / "expected.json").read_text(encoding="utf-8"))

# コンテナの中の置き場所（試験のときだけ環境変数で差し替える）
WORK = Path(os.environ.get("KIT_WORK", "/work"))          # 名前付きボリューム：checkout・原記録・合成の記録
IN = Path(os.environ.get("KIT_IN", "/in"))                # 受け渡しのアーカイブ（読み取り専用）
OUT = Path(os.environ.get("KIT_OUT", "/out"))             # Windows のフォルダ：記録と返送のパッケージ
REPO = WORK / "repo"
DATA = REPO / EXPECTED["data_root"]                         # data/experiments/0043（checkout の直下からの相対パスは本番と同じ）
PACKAGE = WORK / "package"                                  # 展開したアーカイブのうち、原記録以外（manifest・ログ・環境の記録）
LAUNCH = WORK / "launch"                                    # 解析・検算を起動した印（二度目を起動しない）
RESULTS = WORK / "results"                                  # 検算の JSON（出力先の外）
CAPACITY = WORK / "capacity"                                # 合成の容量試験の記録（返送しない）
EXP_DIR = Path("experiments") / EXPECTED["experiment_dir"]
OUT_RUN = OUT / "run"                                       # 起動の印（外側）・終了コード・time の記録・標準出力／標準エラー
OUT_CAP = OUT / "capacity"                                  # 容量試験の記録（試験ごとのフォルダ）
DISKS = {"work": WORK, "out": OUT}
GiB = 1024 ** 3


def kit_sha256() -> str:
    """このキットの版：/kit の全ファイル（__pycache__ を除く）の相対パスと SHA-256 の一覧の SHA-256。"""
    lines = [f"{p.relative_to(KIT).as_posix()} {sha256_file(p)}" for p in sorted(KIT.rglob("*"))
             if p.is_file() and "__pycache__" not in p.parts]
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def identity() -> dict:
    """容量試験の合格と本番の起動を結び付ける、キット・イメージ・設定の識別。"""
    return {"kit_sha256": kit_sha256(), "base_image": os.environ.get("BASE_IMAGE"),
            "kit_image_id": os.environ.get("KIT_IMAGE_ID"), "thresholds": EXPECTED["thresholds"]}


def create_exclusive(path: Path, text: str) -> None:
    """ファイルを排他的に作る（既にあれば FileExistsError）。書けなければ例外のまま上げる。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    try:
        os.write(fd, text.encode("utf-8"))
        os.fsync(fd)
    finally:
        os.close(fd)


def now() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def stamp() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: Path, obj) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return path


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module                   # 別のプロセスへ関数を渡す（pickle）ときに、名前で引けるように
    spec.loader.exec_module(module)
    return module


def tools():
    """固定 commit の道具を、checkout の中から読み込む（解析・検算と同じ読み込み方）。"""
    e = REPO / EXP_DIR
    return {"AN": load_module("analyze_0043_kit", e / "analyze.py"),
            "RC": load_module("recheck_0043_kit", e / "recheck.py"),
            "R": load_module("run_0043_kit", e / "run.py")}


def other_processes() -> list[str]:
    """このコンテナの中で動いている、自分と自分の祖先以外のプロセスの名前。"""
    mine, pid = set(), os.getpid()
    while pid > 0:
        mine.add(pid)
        try:
            stat = Path(f"/proc/{pid}/stat").read_text()
            pid = int(stat.rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
    found = []
    for p in Path("/proc").iterdir():
        if p.name.isdigit() and int(p.name) not in mine:
            try:
                found.append(p.joinpath("comm").read_text().strip())
            except OSError:
                continue
    return sorted(found)


def verify_manifest(root: Path, manifest: dict) -> dict:
    """root（data/experiments/0043 に当たるフォルダ）を manifest と照らす。返すのは件数と問題の文（値は含めない）。"""
    problems, ok = [], 0
    listed = {f["path"]: f for f in manifest["files"]}
    extra_allowed = {x["path"]: x for x in manifest.get("also_preserved", [])}
    for rel, f in sorted(listed.items()):
        p = root / rel
        if not p.is_file():
            problems.append(f"{rel} がない")
        elif p.stat().st_size != f["bytes"] or sha256_file(p) != f["sha256"]:
            problems.append(f"{rel} の SHA-256・bytes が manifest と違う")
        else:
            ok += 1
    for rel, f in sorted(extra_allowed.items()):
        p = root / rel
        if not p.is_file() or p.stat().st_size != f["bytes"] or sha256_file(p) != f["sha256"]:
            problems.append(f"{rel}（別に保全したファイル）が manifest の記録と違う")
    present = {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()}
    unexpected = sorted(present - set(listed) - set(extra_allowed))
    return {"listed": len(listed), "matched": ok, "unexpected_files": unexpected, "problems": problems}


def finish(name: str, checks: dict[str, bool], record: dict, out_dir: Path) -> int:
    """照合の結果を表示して記録する。すべて ok なら 0、ひとつでも ng なら 1。"""
    for k, v in checks.items():
        print(f"{'OK' if v else 'NG'}  {k}")
    passed = all(checks.values())
    path = write_json(out_dir / f"{name}_{stamp()}.json", record | {"checks": checks, "passed": passed, "at": now()})
    print(("すべて ok" if passed else "ng があります。ここで止めて、Claude に記録を送ってください") + f"（記録：{path.name}）")
    return 0 if passed else 1


def parse_time(path: Path) -> dict:
    """GNU time -v の出力から、最大 RSS・経過時間・終了状態だけを取り出す。"""
    out = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        k, _, v = line.strip().partition(": ")
        if k == "Maximum resident set size (kbytes)":
            out["max_rss_gib"] = round(int(v) / 2 ** 20, 3)
        elif k.startswith("Elapsed (wall clock) time"):
            out["elapsed"] = v
        elif k == "Exit status":
            out["exit_status"] = int(v)
        elif k.startswith("Command terminated by signal"):
            out["signal"] = k
    return out


if __name__ == "__main__":
    sys.exit("このファイルは部品です")
