"""実験 0045：seed の範囲の照合のうち、手元の対象（先に決めた公開の記録・技術の要約・既知の文書）の小さな共通の口。

承認の記録の seed_recheck の手元の範囲（local_runs など）を、どの段でも同じ手順で行うためのもの。正本の全 branch の先端の照合は
gate.py の scan_seed_mentions（study3.py が札の前に行う）。ChatGPT さんの判断（2026-12-14、Gemini さんの外部監査への返答・
#227 の再審査 6323981983）に従う。

守ること
- 読むのは、許した根（--allowed-root：公開の記録・技術の要約・既知の文書の場所）の中の、先に決めた対象（--target）の中の
  通常のファイルだけ。走査の前に、許した根と対象の判断をすべて確かめ、許した根が実のディレクトリでない・symlink を含む・除外の
  場所の中、対象が許した根の外・対象か祖先のどれかが symlink（実の道と絶対の道が違う）・除外の場所の中・ない、のどれか一つでも
  あれば、ほかの正当な対象も含めて何も読まずに止める
- symlink はたどらない（ファイルもディレクトリも、symlink なら読まずに数える）。名前で除く場所（封印 sealed・.git・
  __pycache__・資格情報の場所）と、--exclude-root の場所（実行の場所・封印を持つ出力の場所など。実の道でも照らす）には入らない
- 開く前に、ファイルごとに、祖先を含めて symlink がないこと（実の道 ＝ 絶対の道）、実の道が除外の中でないこと、別名がないこと
  （ハードリンクの数が 1、その対象を含む許した根と同じ装置）を確かめ、O_NOFOLLOW で開いて、開いたものが確かめたもの（装置・
  inode）と同じことを確かめる。別名の疑い（ハードリンク・別の装置）は、読まずに数え、照合を「止めた」にする
- 装置の基準は、対象自身ではなく、その対象を含む許した根の装置番号（承認の記録 study3_capacity.json の pre_open_checks）。
  走査の前に、対象の装置が許した根と同じことを確かめ、読めない・違うなら何も読まずに止める
- 通常のファイルでも symlink でもないもの、読めないものは、読まずに数え、照合を「止めた」にする（除外を判断できない）
- 出すのは、一致したファイルの道と数だけ（中身を出さない。grep -I と同じく、NUL を含むファイルは読まない扱いで数える）
- 既知の出現（道・数・理由）と照らし、未知があれば「未知あり」。どちらでも、範囲・対象・除外・数・未知の有無を記録に書く
- これは手元の対象の照合で、ほかの場所の記録の不在や使用の不在を保証しない
"""

import argparse
import json
import os
import re
import stat
import sys
from pathlib import Path

EXCLUDED_NAMES = frozenset({"sealed", ".git", "__pycache__", ".ssh", ".gnupg", ".aws", ".netrc", ".git-credentials",
                            ".docker", ".kube", "credentials", ".pytest_cache"})
BINARY_PROBE = 8192


def pattern_for(first: int, last: int) -> re.Pattern:
    if not (0 < first <= last) or last - first > 10_000:
        raise ValueError("範囲")
    return re.compile(r"(?<![0-9A-Za-z_])(" + "|".join(str(n) for n in range(first, last + 1)) + r")(?![0-9A-Za-z_])")


def _inside(path: Path, roots: list[Path]) -> bool:
    return any(path == r or r in path.parents for r in roots)


def _real(path: Path) -> Path:
    return Path(os.path.realpath(path))


def _root_of(target: Path, roots: list[Path]) -> Path | None:
    """対象を含む許した根のうち、いちばん深いもの（なければ None）。"""
    inside = [r for r in roots if target == r or r in target.parents]
    return max(inside, key=lambda r: len(r.parts)) if inside else None


def scan(first: int, last: int, targets: list[Path], exclude_roots: list[Path], known: list[dict],
         allowed_roots: list[Path] | None = None) -> dict:
    """対象を照合し、記録（公開してよい欄だけ）を返す。対象の道は呼んだ側の綴りのまま、絶対の道で書く。
    allowed_roots が None のときは、対象そのものを許した根とする（契約テストと、対象を一つずつ決めた呼び出しのため）。"""
    pat = pattern_for(first, last)
    excluded = [Path(os.path.abspath(r)) for r in exclude_roots]
    excluded_real = excluded + [_real(r) for r in excluded]
    allowed = [Path(os.path.abspath(r)) for r in (allowed_roots if allowed_roots is not None else targets)]
    counts = {"files_read": 0, "symlinks_skipped": 0, "binary_skipped": 0, "unreadable": 0, "other": 0,
              "excluded_dirs": 0, "aliased": 0}
    matches: dict[str, set[int]] = {}
    stopped = []
    # 走査の前に、許した根・対象の判断をすべて確かめる。一つでも不正なら、ほかの正当な対象も読まずに止める
    for a in allowed:
        if _real(a) != a or any(part in EXCLUDED_NAMES for part in a.parts) or _inside(a, excluded_real) \
                or not (a.is_dir() or (allowed_roots is None and a.is_file())):
            stopped.append(f"許した根が実のディレクトリでないか、symlink を含むか、除外の場所の中：{a}")
    valid = []
    for t in targets:
        target = Path(os.path.abspath(t))
        if not _inside(target, allowed):
            stopped.append(f"対象が許した根の外：{target}")
        elif target.is_symlink() or _real(target) != target or _inside(target, excluded_real) \
                or any(p in EXCLUDED_NAMES for p in target.parts):
            stopped.append(f"対象か祖先が symlink、または除外の場所の中：{target}")
        elif not target.exists():
            stopped.append(f"対象がない：{target}")
        else:
            root = _root_of(target, allowed)
            try:
                device = os.lstat(root).st_dev
                same = os.lstat(target).st_dev == device
            except (OSError, TypeError):
                device, same = None, False
            if not same:
                stopped.append(f"対象の装置が、対象を含む許した根の装置と同じと確かめられない：{target}")
            else:
                valid.append((target, device))
    for target, device in ([] if stopped else valid):
        walker = [(str(target.parent), [], [target.name])] if target.is_file() else \
            os.walk(target, followlinks=False, onerror=lambda e: stopped.append(f"一覧を読めない：{e.filename}"))
        for root, dirs, files in walker:
            keep = []
            for d in dirs:
                p = Path(root, d)
                if d in EXCLUDED_NAMES or _inside(p, excluded_real):
                    counts["excluded_dirs"] += 1
                elif p.is_symlink():
                    counts["symlinks_skipped"] += 1
                else:
                    keep.append(d)
            dirs[:] = keep
            for name in files:
                p = Path(root, name)
                if name in EXCLUDED_NAMES or _inside(p, excluded_real):
                    continue
                try:
                    st = os.lstat(p)
                except OSError:
                    counts["unreadable"] += 1
                    continue
                if stat.S_ISLNK(st.st_mode):
                    counts["symlinks_skipped"] += 1
                    continue
                if not stat.S_ISREG(st.st_mode):
                    counts["other"] += 1
                    continue
                real = _real(p)
                if real != p or _inside(real, excluded_real) or not _inside(real, allowed):
                    counts["aliased"] += 1                  # 祖先の symlink・除外の実体：読まない
                    continue
                if st.st_nlink != 1 or st.st_dev != device:
                    counts["aliased"] += 1                  # ハードリンク・別の装置（別名の疑い）：読まない
                    continue
                try:
                    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW)
                except OSError:
                    counts["unreadable"] += 1
                    continue
                with os.fdopen(fd, "rb") as f:
                    opened = os.fstat(f.fileno())
                    if (opened.st_dev, opened.st_ino) != (st.st_dev, st.st_ino):
                        counts["aliased"] += 1              # 確かめた後に入れ替わった：読まない
                        continue
                    data = f.read()
                if b"\0" in data[:BINARY_PROBE]:
                    counts["binary_skipped"] += 1
                    continue
                counts["files_read"] += 1
                found = {int(m) for m in pat.findall(data.decode("utf-8", "replace"))}
                if found:
                    matches[str(p)] = found
    known_pairs = {(k["path"], n) for k in known if k.get("reason") for n in k.get("numbers", [])}
    unknown = [{"path": p, "numbers": sorted(n for n in ns if (p, n) not in known_pairs)}
               for p, ns in sorted(matches.items())]
    unknown = [u for u in unknown if u["numbers"]]
    if counts["unreadable"] or counts["other"]:
        stopped.append("読めないもの・通常のファイルでないものがある（除外を判断できない）")
    if counts["aliased"]:
        stopped.append("別名の疑い（祖先の symlink・ハードリンク・別の装置・入れ替わり）がある（読まずに止めた）")
    result = "stopped" if stopped else ("unknown_found" if unknown else "no_unknown")
    return {"range": [first, last], "targets": [str(Path(os.path.abspath(t))) for t in targets],
            "allowed_roots": [str(a) for a in allowed],
            "exclude_names": sorted(EXCLUDED_NAMES), "exclude_roots": [str(r) for r in excluded],
            "pattern": "数の前後が英数字・下線でない一致（語の境界）", "counts": counts,
            "matches": [{"path": p, "numbers": sorted(ns)} for p, ns in sorted(matches.items())],
            "unknown": unknown, "stopped": stopped, "result": result,
            "note": "手元の対象の照合だけで、ほかの場所の記録の不在や使用の不在を保証しない"}


def main(argv: list[str] | None = None) -> int:
    """終了の値：0 ＝ 未知なし、1 ＝ 未知あり、2 ＝ 止めた（対象・除外を判断できない）。"""
    parser = argparse.ArgumentParser(description="0045 の seed の範囲の手元の照合（先に決めた対象だけ）")
    parser.add_argument("--first", type=int, required=True)
    parser.add_argument("--last", type=int, required=True)
    parser.add_argument("--allowed-root", type=Path, action="append", required=True,
                        help="許した根（公開の記録・技術の要約・既知の文書の場所）。対象はこの中だけ")
    parser.add_argument("--target", type=Path, action="append", required=True)
    parser.add_argument("--exclude-root", type=Path, action="append", default=[])
    parser.add_argument("--known", type=Path, help="既知の出現の JSON（[{path, numbers, reason}]）")
    parser.add_argument("--record", type=Path, required=True, help="記録を書く道（まだないファイル）")
    args = parser.parse_args(argv)
    known = json.loads(args.known.read_text(encoding="utf-8")) if args.known else []
    rec = scan(args.first, args.last, args.target, args.exclude_root, known, args.allowed_root)
    with open(args.record, "x", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(json.dumps({"result": rec["result"], "counts": rec["counts"], "unknown_paths": len(rec["unknown"])},
                     ensure_ascii=False))
    return {"no_unknown": 0, "unknown_found": 1, "stopped": 2}[rec["result"]]


if __name__ == "__main__":
    sys.exit(main())
