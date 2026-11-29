"""コンテナの中から見た、メモリー・swap・ディスクの上限と今の余裕の確認。不足・確認できないときは、ng として止める。

- /proc/meminfo の MemTotal・MemAvailable・SwapTotal・SwapFree（どれか欠ければ確認できない）
- cgroup：/proc/self/mountinfo で cgroup の mount を確かめ、/proc/self/cgroup の道筋を根から自分まで、すべての階層で読む。
  根より下の階層の欠け・読めないファイルは「上限なし」と読まず、確認できないとする。名前空間で祖先が見えないときも同じ。
  v2：memory.max・memory.high・memory.current・memory.swap.max・memory.swap.current
  v1：memory.limit_in_bytes・memory.usage_in_bytes・memory.memsw.limit_in_bytes・memory.memsw.usage_in_bytes
- 実効 RAM ＝ min(MemTotal, 各階層の有限の上限)、今の RAM の余裕 ＝ min(MemAvailable, 各階層の上限 − 使用量)
- swap ＝ min(SwapTotal, 各階層の swap の上限)、今の swap の余裕 ＝ min(SwapFree, 各階層の swap の上限 − 使用量)
- /work・/out の空きディスク
root を渡すのは試験のときだけ（/proc・/sys を作業用のフォルダに置いて確かめる）。
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

GiB = 1024 ** 3
UNLIMITED = 2 ** 60          # これ以上の値は上限なし（v1 の既定値 9223372036854771712 など）
V2_FILES = ("memory.max", "memory.high", "memory.current", "memory.swap.max", "memory.swap.current")
V1_FILES = ("memory.limit_in_bytes", "memory.usage_in_bytes", "memory.memsw.limit_in_bytes", "memory.memsw.usage_in_bytes")


class Unknown(Exception):
    """確認できない（上限なしとは読まない）。"""


def _num(text: str | None, name: str) -> int | None:
    """None は上限なし。読めない・数でないときは Unknown。"""
    if text is None:
        raise Unknown(f"{name} を読めない")
    t = text.strip()
    if t == "max":
        return None
    try:
        n = int(t)
    except ValueError as e:
        raise Unknown(f"{name} が数ではない") from e
    return None if n >= UNLIMITED else n


def _read(p: Path) -> str | None:
    try:
        return p.read_text()
    except OSError:
        return None


def meminfo(root: Path) -> dict[str, int]:
    text = _read(root / "proc/meminfo")
    if text is None:
        raise Unknown("/proc/meminfo を読めない")
    out = {}
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        if key in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
            out[key] = int(rest.split()[0]) * 1024
    missing = {"MemTotal", "MemAvailable", "SwapTotal", "SwapFree"} - set(out)
    if missing:
        raise Unknown(f"/proc/meminfo に {sorted(missing)} がない")
    return out


def _mounts(root: Path) -> list[tuple[str, str, str]]:
    """(mount point, fstype, super options) の一覧。"""
    text = _read(root / "proc/self/mountinfo")
    if text is None:
        raise Unknown("/proc/self/mountinfo を読めない")
    out = []
    for line in text.splitlines():
        left, _, right = line.partition(" - ")
        fields, rfields = left.split(), right.split()
        if len(fields) >= 5 and len(rfields) >= 3:
            out.append((fields[4], rfields[0], rfields[2]))
    return out


def cgroup(root: Path) -> dict:
    text = _read(root / "proc/self/cgroup")
    if text is None:
        raise Unknown("/proc/self/cgroup を読めない")
    lines = [ln.split(":", 2) for ln in text.splitlines() if ln.strip()]
    mounts = _mounts(root)
    v2 = [p for (p, fs, _) in mounts if fs == "cgroup2"]
    v1 = [p for (p, fs, opts) in mounts if fs == "cgroup" and "memory" in opts.split(",")]
    mem_v1 = [ln for ln in lines if len(ln) == 3 and "memory" in ln[1].split(",")]
    unified = [ln for ln in lines if len(ln) == 3 and ln[0] == "0" and ln[1] == ""]
    if mem_v1 and v1:
        kind, base, path, names = "v1", root / v1[0].lstrip("/"), mem_v1[0][2], V1_FILES
    elif unified and v2:
        kind, base, path, names = "v2", root / v2[0].lstrip("/"), unified[0][2], V2_FILES
    else:
        raise Unknown("メモリーの cgroup の mount と道筋が見つからない")
    parts = [x for x in path.split("/") if x]
    if not parts:
        raise Unknown("cgroup の道筋が根だけ（名前空間で祖先が見えない。compose の cgroup: host を確かめる）")
    levels = []
    for i in range(len(parts) + 1):
        d = base.joinpath(*parts[:i])
        level = {"path": "/" + "/".join(parts[:i]), "exists": d.is_dir()}
        if i == 0:
            levels.append(level)                        # 根の階層は上限のファイルを持たない（v2）。持つなら読む
            for n in names:
                if (d / n).exists():
                    level[n] = _read(d / n)
            continue
        if not d.is_dir():
            raise Unknown(f"cgroup の階層 {level['path']} がない")
        for n in names:
            level[n] = _read(d / n)
            if level[n] is None:
                raise Unknown(f"cgroup の階層 {level['path']} の {n} を読めない")
        levels.append(level)
    ram_limits, ram_room, swap_limits, swap_room, both_limits, both_room = [], [], [], [], [], []
    for lv in levels[1:] + ([levels[0]] if any(n in levels[0] for n in names) else []):
        if kind == "v2":
            cur = _num(lv.get("memory.current"), "memory.current")
            for n in ("memory.max", "memory.high"):
                lim = _num(lv.get(n), n)
                if lim is not None:
                    ram_limits.append(lim)
                    ram_room.append(lim - (cur or 0))
            smx, scur = _num(lv.get("memory.swap.max"), "memory.swap.max"), _num(lv.get("memory.swap.current"), "memory.swap.current")
            if smx is not None:
                swap_limits.append(smx)
                swap_room.append(smx - (scur or 0))
        else:
            mx, cur = _num(lv.get("memory.limit_in_bytes"), "memory.limit_in_bytes"), _num(lv.get("memory.usage_in_bytes"), "memory.usage_in_bytes")
            sw, swcur = _num(lv.get("memory.memsw.limit_in_bytes"), "memory.memsw.limit_in_bytes"), _num(lv.get("memory.memsw.usage_in_bytes"), "memory.memsw.usage_in_bytes")
            if mx is not None:
                ram_limits.append(mx)
                ram_room.append(mx - (cur or 0))
            if sw is not None:                           # v1 の memsw は RAM と swap の合計の上限
                both_limits.append(sw)
                both_room.append(sw - (swcur or 0))
    pick = lambda xs: min(xs) if xs else None
    return {"kind": kind, "path": path, "levels": levels,
            "ram_limit": pick(ram_limits), "ram_room": pick(ram_room),
            "swap_limit": pick(swap_limits), "swap_room": pick(swap_room),
            "ram_plus_swap_limit": pick(both_limits), "ram_plus_swap_room": pick(both_room)}


def disk(paths: dict[str, Path]) -> dict[str, float]:
    out = {}
    for name, p in paths.items():
        try:
            out[name] = round(shutil.disk_usage(p).free / GiB, 2)
        except OSError as e:
            raise Unknown(f"{p} の空きディスクを読めない") from e
    return out


def assess(thresholds: dict, need_available_gib: float, disks: dict[str, Path], root: Path = Path("/")) -> dict:
    """上限と今の余裕を読み、目安と比べる。返す値の checks がすべて True なら ok。確認できないときは unknown に理由。"""
    try:
        mem, cg, free = meminfo(root), cgroup(root), disk(disks)
    except Unknown as e:
        return {"unknown": str(e), "checks": {"メモリー・cgroup・ディスクを確認できた": False}, "passed": False}
    ram = min(x for x in (mem["MemTotal"], cg["ram_limit"]) if x is not None)
    room = min(x for x in (mem["MemAvailable"], cg["ram_room"]) if x is not None)
    both = min(x for x in (mem["MemTotal"] + mem["SwapTotal"],
                           ram + min(x for x in (mem["SwapTotal"], cg["swap_limit"]) if x is not None),
                           cg["ram_plus_swap_limit"]) if x is not None)
    swap = max(0, both - ram)
    swap_room = min(x for x in (mem["SwapFree"], cg["swap_room"],
                                None if cg["ram_plus_swap_room"] is None else max(0, cg["ram_plus_swap_room"] - room)) if x is not None)
    t = thresholds
    eff = {"ram_gib": round(ram / GiB, 2), "swap_gib": round(swap / GiB, 2), "ram_plus_swap_gib": round(both / GiB, 2),
           "available_gib": round(room / GiB, 2), "swap_free_gib": round(swap_room / GiB, 2), "disk_free_gib": free,
           "need_available_gib": round(need_available_gib, 2)}
    checks = {
        "メモリー・cgroup・ディスクを確認できた": True,
        f"実効 RAM が {t['effective_ram_gib_min']} GiB 以上": ram >= t["effective_ram_gib_min"] * GiB,
        f"RAM＋swap が {t['ram_plus_swap_gib_min']} GiB 以上": both >= t["ram_plus_swap_gib_min"] * GiB,
        f"今の RAM の余裕が {eff['need_available_gib']} GiB 以上": room >= need_available_gib * GiB,
        f"/work の空きが {t['disk_free_gib_min_work']} GiB 以上": free.get("work", 0) >= t["disk_free_gib_min_work"],
        f"/out の空きが {t['disk_free_gib_min_out']} GiB 以上": free.get("out", 0) >= t["disk_free_gib_min_out"],
    }
    return {"meminfo_bytes": mem, "cgroup": cg, "effective": eff, "checks": checks, "passed": all(checks.values())}


if __name__ == "__main__":
    raise SystemExit("このファイルは部品です（env_report.py・capacity.py・launch.py から使う）")
