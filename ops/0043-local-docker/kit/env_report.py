"""コンテナの中の環境の記録：Python・依存の版・OS・CPU・メモリー・cgroup の全階層の上限・swap・ディスク・ほかのプロセス。

使い方：python /kit/env_report.py <段階の名前>
記録は /out/env/env_<段階>_<時刻>.json。メモリーの判定の目安（実効 RAM 16 GiB 以上、RAM＋swap 30 GiB 以上）も記録する。
"""
from __future__ import annotations

import importlib.metadata
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from common import EXPECTED, GiB, OUT, WORK, now, other_processes, stamp, write_json

UNLIMITED = 2 ** 60          # これより大きい上限は「上限なし」と読む（cgroup v1 の既定値 9223372036854771712 など）


def meminfo() -> dict:
    out = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, _, rest = line.partition(":")
        if key in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
            out[key] = int(rest.split()[0]) * 1024
    return out


def _read(p: Path) -> str | None:
    try:
        return p.read_text().strip()
    except OSError:
        return None


def _limit(v: str | None) -> int | None:
    if v is None or v == "max":
        return None
    try:
        n = int(v)
    except ValueError:
        return None
    return None if n >= UNLIMITED else n


def cgroups() -> dict:
    """/proc/self/cgroup の道筋を根から順にたどり、各階層のメモリーの上限を読む（v1・v2 の両方）。"""
    levels, kind = [], None
    for line in Path("/proc/self/cgroup").read_text().splitlines():
        _, controllers, path = line.split(":", 2)
        if controllers == "" and Path("/sys/fs/cgroup/cgroup.controllers").exists():
            kind, base = "v2", Path("/sys/fs/cgroup")
            names = ("memory.max", "memory.swap.max", "memory.high", "memory.current", "memory.peak")
        elif "memory" in controllers.split(","):
            kind, base = "v1", Path("/sys/fs/cgroup/memory")
            names = ("memory.limit_in_bytes", "memory.memsw.limit_in_bytes", "memory.usage_in_bytes",
                     "memory.max_usage_in_bytes")
        else:
            continue
        parts = [x for x in path.split("/") if x]
        for i in range(len(parts) + 1):
            d = base.joinpath(*parts[:i])
            levels.append({"path": "/" + "/".join(parts[:i]), "exists": d.is_dir(),
                           **{n: _read(d / n) for n in names}})
        break
    ram_limits = [_limit(x.get("memory.max", x.get("memory.limit_in_bytes"))) for x in levels]
    swap_limits = [_limit(x.get("memory.swap.max")) for x in levels if kind == "v2"]
    return {"kind": kind, "levels": levels,
            "ram_limit_bytes": min([x for x in ram_limits if x is not None], default=None),
            "swap_limit_bytes": min([x for x in swap_limits if x is not None], default=None),
            "namespace_root_only": len(levels) <= 1}


def run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout.strip()
    except (OSError, subprocess.SubprocessError) as e:
        return f"（実行できない：{type(e).__name__}）"


def os_release() -> str | None:
    text = _read(Path("/etc/os-release")) or ""
    for line in text.splitlines():
        if line.startswith("PRETTY_NAME="):
            return line.split("=", 1)[1].strip('"')
    return None


def collect(stage: str) -> dict:
    mem, cg = meminfo(), cgroups()
    ram = min(x for x in (mem.get("MemTotal"), cg["ram_limit_bytes"]) if x is not None)
    swap = mem.get("SwapTotal", 0) if cg["swap_limit_bytes"] is None else min(mem.get("SwapTotal", 0), cg["swap_limit_bytes"])
    t = EXPECTED["thresholds"]
    try:
        import yaml
        yaml_info = {"version": yaml.__version__, "with_libyaml": yaml.__with_libyaml__}
    except ImportError:
        yaml_info = None
    disks = {}
    for p in (WORK, OUT):
        try:
            u = shutil.disk_usage(p)
            disks[str(p)] = {"total_gib": round(u.total / GiB, 2), "free_gib": round(u.free / GiB, 2)}
        except OSError:
            disks[str(p)] = None
    return {
        "stage": stage, "at": now(),
        "python": {"version": platform.python_version(), "implementation": platform.python_implementation(),
                   "executable": sys.executable, "build": list(platform.python_build()), "compiler": platform.python_compiler()},
        "packages": sorted((d.metadata["Name"], d.version) for d in importlib.metadata.distributions()),
        "yaml": yaml_info,
        "os": {"pretty_name": os_release(), "kernel": platform.release(), "machine": platform.machine(),
               "libc": list(platform.libc_ver())},
        "git": run(["git", "--version"]), "gnu_time": run(["/usr/bin/time", "--version"]),
        "base_image": os.environ.get("BASE_IMAGE"),
        "cpu": {"count": os.cpu_count(), "affinity": len(os.sched_getaffinity(0))},
        "meminfo_bytes": mem, "cgroup": cg, "disk": disks,
        "effective": {"ram_gib": round(ram / GiB, 2), "swap_gib": round(swap / GiB, 2),
                      "ram_plus_swap_gib": round((ram + swap) / GiB, 2),
                      "available_now_gib": round(mem.get("MemAvailable", 0) / GiB, 2),
                      "meets_ram_min": ram >= t["effective_ram_gib_min"] * GiB,
                      "meets_ram_plus_swap": ram + swap >= t["ram_plus_swap_gib_min"] * GiB},
        "other_processes": other_processes(),
        "env": {k: os.environ.get(k) for k in ("PYTHONPATH", "PYTHONDONTWRITEBYTECODE", "PYTHONHASHSEED", "TZ", "LANG")},
    }


def main() -> int:
    stage = sys.argv[1] if len(sys.argv) > 1 else "check"
    info = collect(stage)
    path = write_json(OUT / "env" / f"env_{stage}_{stamp()}.json", info)
    e = info["effective"]
    print(f"Python {info['python']['version']}、CPU {info['cpu']['affinity']}、"
          f"実効 RAM {e['ram_gib']} GiB、swap {e['swap_gib']} GiB、RAM＋swap {e['ram_plus_swap_gib']} GiB、"
          f"今の空き {e['available_now_gib']} GiB、ほかのプロセス {len(info['other_processes'])} 個")
    print(f"{'OK' if e['meets_ram_min'] else 'NG'}  実効 RAM が {EXPECTED['thresholds']['effective_ram_gib_min']} GiB 以上")
    print(f"{'OK' if e['meets_ram_plus_swap'] else 'NG'}  RAM＋swap が {EXPECTED['thresholds']['ram_plus_swap_gib_min']} GiB 以上")
    print(f"記録：{path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
