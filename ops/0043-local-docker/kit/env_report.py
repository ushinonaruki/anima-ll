"""コンテナの中の環境の記録：Python・依存の版・OS・CPU・メモリー・cgroup の全階層の上限・swap・ディスク・ほかのプロセス。

使い方：python /kit/env_report.py <段階の名前> [今の RAM の余裕の下限 GiB]
記録は /out/env/env_<段階>_<時刻>.json。メモリー・swap・ディスクの確認（resources.assess）に ng か確認できないものがあれば、
0 でない終了コードで止める。
"""
from __future__ import annotations

import importlib.metadata
import os
import platform
import subprocess
import sys
from pathlib import Path

from common import DISKS, EXPECTED, OUT, identity, now, other_processes, stamp, write_json
import resources


def _read(p: Path) -> str | None:
    try:
        return p.read_text().strip()
    except OSError:
        return None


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


def collect(stage: str, need_available_gib: float | None = None) -> dict:
    """環境の記録と、メモリー・swap・ディスクの確認（resources.assess）。need_available_gib は今の RAM の余裕の下限。"""
    th = EXPECTED["thresholds"]
    need = th["available_gib_min_capacity"] if need_available_gib is None else need_available_gib
    res = resources.assess(th, need, DISKS)
    try:
        import yaml
        yaml_info = {"version": yaml.__version__, "with_libyaml": yaml.__with_libyaml__}
    except ImportError:
        yaml_info = None
    return {
        "stage": stage, "at": now(), "identity": identity(),
        "python": {"version": platform.python_version(), "implementation": platform.python_implementation(),
                   "executable": sys.executable, "build": list(platform.python_build()), "compiler": platform.python_compiler()},
        "packages": sorted((d.metadata["Name"], d.version) for d in importlib.metadata.distributions()),
        "yaml": yaml_info,
        "os": {"pretty_name": os_release(), "kernel": platform.release(), "machine": platform.machine(),
               "libc": list(platform.libc_ver())},
        "git": run(["git", "--version"]), "gnu_time": run(["/usr/bin/time", "--version"]),
        "cpu": {"count": os.cpu_count(), "affinity": len(os.sched_getaffinity(0))},
        "resources": res,
        "other_processes": other_processes(),
        "env": {k: os.environ.get(k) for k in ("PYTHONPATH", "PYTHONDONTWRITEBYTECODE", "PYTHONHASHSEED", "TZ", "LANG")},
    }


def main() -> int:
    """記録を書き、メモリー・swap・ディスクの確認に ng か確認できないものがあれば、0 でない終了コードで止める。"""
    stage = sys.argv[1] if len(sys.argv) > 1 else "check"
    need = float(sys.argv[2]) if len(sys.argv) > 2 else None
    info = collect(stage, need)
    path = write_json(OUT / "env" / f"env_{stage}_{stamp()}.json", info)
    res = info["resources"]
    if "unknown" in res:
        print(f"NG  確認できない：{res['unknown']}")
    else:
        e = res["effective"]
        print(f"Python {info['python']['version']}、CPU {info['cpu']['affinity']}、実効 RAM {e['ram_gib']} GiB、"
              f"swap {e['swap_gib']} GiB、RAM＋swap {e['ram_plus_swap_gib']} GiB、今の余裕 {e['available_gib']} GiB、"
              f"swap の空き {e['swap_free_gib']} GiB、ほかのプロセス {len(info['other_processes'])} 個")
        for k, v in res["checks"].items():
            print(f"{'OK' if v else 'NG'}  {k}")
    print(("すべて ok" if res["passed"] else "ng があります。ここで止めます") + f"（記録：{path.name}）")
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
