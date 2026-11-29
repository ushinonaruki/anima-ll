"""コンテナの中から見た、メモリー・swap・ディスクの上限と今の余裕の確認。不足・確認できないときは、ng として止める。

- /proc/meminfo の MemTotal・MemAvailable・SwapTotal・SwapFree（どれか欠ければ確認できない）
- cgroup：/proc/self/mountinfo で cgroup の mount と、その mount の根（どの階層を mount したか）を確かめ、
  /proc/self/cgroup の道筋を根から自分まで、すべての階層を、それを含む mount から読む。Docker の cgroup v1 では、
  コンテナの /sys/fs/cgroup/memory は自分の階層を根として mount されるので、祖先は compose の
  /sys/fs/cgroup:/host-cgroup:ro（根が "/"、同じ dev）から読む。どの mount からも読めない階層・欠けたファイル・
  読めないファイルは「上限なし」と読まず、確認できないとする。名前空間で祖先が見えないときも同じ。
  v2：memory.max・memory.high・memory.current・memory.swap.max・memory.swap.current
  v1：memory.limit_in_bytes・memory.usage_in_bytes・memory.memsw.limit_in_bytes・memory.memsw.usage_in_bytes
- 実効 RAM ＝ min(MemTotal, 各階層の有限の上限)、今の RAM の余裕 ＝ min(MemAvailable, 各階層の上限 − 使用量,
  v1 の各階層の memsw の上限 − memsw の使用量)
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


def _mounts(root: Path) -> list[dict]:
    """mountinfo の各行：dev（major:minor）・root（mount した階層）・mount point・fstype・super options。"""
    text = _read(root / "proc/self/mountinfo")
    if text is None:
        raise Unknown("/proc/self/mountinfo を読めない")
    out = []
    for line in text.splitlines():
        left, _, right = line.partition(" - ")
        fields, rfields = left.split(), right.split()
        if len(fields) >= 5 and len(rfields) >= 3:
            out.append({"dev": fields[2], "root": fields[3], "mount_point": fields[4], "fstype": rfields[0],
                        "options": rfields[2]})
    return out


def _covers(mount_root: str, level: str) -> bool:
    return mount_root == "/" or level == mount_root or level.startswith(mount_root.rstrip("/") + "/")


def cgroup(root: Path) -> dict:
    """mountinfo の mount の根（4 番目の欄）を使い、cgroup の道筋の根から自分までの各階層を、それを含む mount から読む。
    コンテナの中の /sys/fs/cgroup は、自分の階層を根として mount されることがある（Docker の cgroup v1）。そのときは
    祖先を読める mount（compose の /sys/fs/cgroup:/host-cgroup:ro、根が "/"）が要る。同じ階層の mount（同じ dev）だけを使う。"""
    text = _read(root / "proc/self/cgroup")
    if text is None:
        raise Unknown("/proc/self/cgroup を読めない")
    lines = [ln.split(":", 2) for ln in text.splitlines() if ln.strip()]
    mounts = _mounts(root)
    v1 = [m for m in mounts if m["fstype"] == "cgroup" and "memory" in m["options"].split(",")]
    v2 = [m for m in mounts if m["fstype"] == "cgroup2"]
    mem_v1 = [ln for ln in lines if len(ln) == 3 and "memory" in ln[1].split(",")]
    unified = [ln for ln in lines if len(ln) == 3 and ln[0] == "0" and ln[1] == ""]
    if mem_v1 and v1:
        kind, cands, path, names = "v1", v1, mem_v1[0][2], V1_FILES
    elif unified and v2:
        kind, cands, path, names = "v2", v2, unified[0][2], V2_FILES
    else:
        raise Unknown("メモリーの cgroup の mount と道筋が見つからない")
    if len({m["dev"] for m in cands}) != 1:
        raise Unknown("メモリーの cgroup として、異なる階層（dev）が mount されている")
    parts = [x for x in path.split("/") if x]
    if not parts:
        raise Unknown("cgroup の道筋が根だけ（名前空間で祖先が見えない。compose の cgroup: host を確かめる）")
    levels = []
    for i in range(len(parts) + 1):
        lpath = "/" + "/".join(parts[:i])
        covering = sorted((m for m in cands if _covers(m["root"], lpath)), key=lambda m: len(m["root"]))
        if not covering:
            raise Unknown(f"cgroup の階層 {lpath} を読める mount がない（祖先が見えない。compose の /sys/fs/cgroup の"
                          "読み取り専用の mount を確かめる）")
        m = covering[0]
        rel = lpath[len(m["root"].rstrip("/")):].strip("/") if m["root"] != "/" else lpath.strip("/")
        d = root / m["mount_point"].lstrip("/") / rel if rel else root / m["mount_point"].lstrip("/")
        level = {"path": lpath, "via": m["mount_point"], "mount_root": m["root"]}
        if not d.is_dir():
            raise Unknown(f"cgroup の階層 {lpath} がない（{m['mount_point']} の下）")
        if i == 0 and kind == "v2":
            for n in names:                                  # v2 の根は上限のファイルを持たない。持つなら読む
                if (d / n).exists():
                    level[n] = _read(d / n)
            levels.append(level)
            continue
        for n in names:
            level[n] = _read(d / n)
            if level[n] is None:
                raise Unknown(f"cgroup の階層 {lpath} の {n} を読めない")
        levels.append(level)
    own = [m for m in cands if m["root"] == path]
    for m in own:                                            # 自分の階層を二つの見え方で読み、上限が同じことを確かめる
        lim = "memory.limit_in_bytes" if kind == "v1" else "memory.max"
        other = _read(root / m["mount_point"].lstrip("/") / lim)
        if other is None or other.strip() != (levels[-1].get(lim) or "").strip():
            raise Unknown(f"自分の階層の {lim} が、mount の見え方によって違う")
    ram_limits, ram_room, swap_limits, swap_room, both_limits, both_room = [], [], [], [], [], []
    for lv in levels:
        if not any(n in lv for n in names):                  # v2 の根（上限のファイルがない）
            continue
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
            "mounts": [{k: m[k] for k in ("dev", "root", "mount_point")} for m in cands],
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
    room = min(x for x in (mem["MemAvailable"], cg["ram_room"], cg["ram_plus_swap_room"]) if x is not None)   # v1 の memsw の余裕も RAM の余裕を縛る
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
