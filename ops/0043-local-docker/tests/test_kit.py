"""キットの起動の制御と資源の確認の試験（ダミーの解析・検算と、作業用のフォルダに作った /proc・/sys だけを使う）。

本番の原記録・本番の解析・検算には触れない。イメージには入れない（.dockerignore）。
  python -m pytest ops/0043-local-docker/tests -q
"""
from __future__ import annotations

import fcntl
import hashlib
import importlib
import json
import os
import sys
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parents[1] / "kit"
sys.path.insert(0, str(KIT))
GO = "7251693779"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


DUMMY_ANALYZE = '''import json, os, sys
from pathlib import Path
Path(os.environ["DUMMY_COUNT"]).open("a").write("analyze\\n")
code = int(os.environ.get("DUMMY_EXIT", "0"))
data = Path("data/experiments/0043")
man = json.loads(Path(os.environ["DUMMY_MANIFEST"]).read_text())
inputs = {f["path"].split("/")[1]: f["sha256"] for f in man["files"] if f["path"].endswith("/raw.json.gz")}
if code == 0:
    (data / "report.json").write_text(json.dumps({"valid": os.environ.get("DUMMY_VALID", "1") == "1"}))
    with open(data / "analysis_log.jsonl", "a") as f:
        for ev in ("start", "complete"):
            f.write(json.dumps({"event": ev, "at": "t", "inputs": inputs}) + "\\n")
print("report: dummy")
sys.exit(code)
'''
DUMMY_RECHECK = '''import json, os, sys
from pathlib import Path
Path(os.environ["DUMMY_COUNT"]).open("a").write("recheck\\n")
out = Path(sys.argv[sys.argv.index("--write") + 1])
out.write_text(json.dumps({"mismatches": []}))
print(json.dumps({"individuals": 2, "checks": 1, "mismatches": 0}))
'''


@pytest.fixture
def kit(tmp_path, monkeypatch):
    work, out = tmp_path / "work", tmp_path / "out"
    repo = work / "repo"
    exp = repo / "experiments" / "0043_as2b_natural_difference_scaling"
    exp.mkdir(parents=True)
    (exp / "analyze.py").write_text(DUMMY_ANALYZE)
    (exp / "recheck.py").write_text(DUMMY_RECHECK)
    data = repo / "data" / "experiments" / "0043"
    files = []
    for s in ("36001", "36002"):
        d = data / "seeds" / s
        d.mkdir(parents=True)
        (d / "raw.json.gz").write_bytes(s.encode())
        files.append({"path": f"seeds/{s}/raw.json.gz", "sha256": sha(d / "raw.json.gz"), "bytes": 5})
    (work / "package").mkdir(parents=True)
    man = work / "package" / "manifest_601.json"
    man.write_text(json.dumps({"files": files, "also_preserved": []}))
    monkeypatch.setenv("KIT_WORK", str(work))
    monkeypatch.setenv("KIT_OUT", str(out))
    monkeypatch.setenv("DUMMY_MANIFEST", str(man))
    monkeypatch.setenv("DUMMY_COUNT", str(tmp_path / "count.txt"))
    monkeypatch.setenv("EXECUTION_GO", GO)
    import common
    importlib.reload(common)
    import launch
    importlib.reload(launch)
    monkeypatch.setitem(launch.GATES, "capacity", lambda: {"run_id": "test", "required_available_gib": 1})
    monkeypatch.setitem(launch.GATES, "resources", lambda step, summary: None)
    monkeypatch.setitem(launch.GATES, "preflight", lambda step: None)
    launch.count = lambda: (tmp_path / "count.txt").read_text().split() if (tmp_path / "count.txt").exists() else []
    return launch


def test_analyze_runs_once_and_writes_both_markers(kit):
    assert kit.launch("analyze") == 0
    for p in (kit.LAUNCH / "analyze.started", kit.OUT_RUN / "analyze.started", kit.LAUNCH / "analyze.spawned",
              kit.LAUNCH / "analyze.exit", kit.OUT_RUN / "analyze.exit", kit.LAUNCH / "analyze.done", kit.OUT_RUN / "analyze.done"):
        assert p.is_file(), p
    assert (kit.OUT_RUN / "analyze.time").read_text().count("Exit status: 0") == 1
    assert kit.launch("analyze") == 2
    assert kit.count() == ["analyze"]


def test_a_concurrent_launch_is_refused(kit):
    kit.LAUNCH.mkdir(parents=True, exist_ok=True)
    fd = os.open(kit.LAUNCH / ".lock", os.O_CREAT | os.O_RDWR)
    fcntl.flock(fd, fcntl.LOCK_EX)
    try:
        assert kit.launch("analyze") == 2
        assert kit.launch("recheck") == 2
    finally:
        os.close(fd)
    assert not (kit.LAUNCH / "analyze.started").exists() and kit.count() == []


def test_resource_ng_writes_no_marker(kit, monkeypatch):
    def ng(step, summary):
        raise kit.Refuse("資源が足りない（試験）")
    monkeypatch.setitem(kit.GATES, "resources", ng)
    assert kit.launch("analyze") == 2
    assert not (kit.LAUNCH / "analyze.started").exists() and not (kit.OUT_RUN / "analyze.started").exists()
    assert kit.count() == []


@pytest.mark.parametrize("go", ["", "abc", "123", "12345x"])
def test_a_missing_or_malformed_go_is_refused(kit, monkeypatch, go):
    monkeypatch.setenv("EXECUTION_GO", go)
    assert kit.launch("analyze") == 2
    assert kit.count() == []


def test_a_failed_outer_marker_stops_and_blocks_a_second_try(kit):
    kit.OUT_RUN.parent.mkdir(parents=True, exist_ok=True)
    kit.OUT_RUN.write_text("not a folder")                           # 外側の印を書けない
    assert kit.launch("analyze") == 3
    assert (kit.LAUNCH / "analyze.started").exists() and kit.count() == []
    assert kit.launch("analyze") == 2                                 # 内側の印が残るので、二度目は起動しない
    assert kit.count() == []


def test_an_outer_marker_alone_also_blocks(kit):
    kit.OUT_RUN.mkdir(parents=True)
    (kit.OUT_RUN / "analyze.started").write_text("{}")
    assert kit.launch("analyze") == 2 and kit.count() == []


def test_recheck_needs_the_same_go(kit, monkeypatch):
    assert kit.launch("analyze") == 0
    monkeypatch.setenv("EXECUTION_GO", "1111111111")
    assert kit.launch("recheck") == 2
    assert kit.count() == ["analyze"]


def test_recheck_is_refused_after_a_failed_analysis(kit, monkeypatch):
    monkeypatch.setenv("DUMMY_EXIT", "3")
    assert kit.launch("analyze") == 3
    assert (kit.OUT_RUN / "analyze.exit").read_text().strip() == "3"
    assert kit.launch("recheck") == 2
    assert kit.count() == ["analyze"]


def test_recheck_is_refused_when_report_is_not_valid(kit, monkeypatch):
    monkeypatch.setenv("DUMMY_VALID", "0")
    assert kit.launch("analyze") == 0
    assert kit.launch("recheck") == 2
    assert kit.count() == ["analyze"]


def test_recheck_is_refused_when_the_report_changed_after_analysis(kit):
    assert kit.launch("analyze") == 0
    (kit.DATA / "report.json").write_text(json.dumps({"valid": True, "x": 1}))
    assert kit.launch("recheck") == 2


def test_recheck_runs_once_after_a_valid_analysis(kit):
    assert kit.launch("analyze") == 0
    assert kit.launch("recheck") == 0
    assert (kit.RESULTS / "recheck-0043.json").is_file()
    assert json.loads((kit.OUT_RUN / "recheck.done").read_text())["recheck_sha256"] == sha(kit.RESULTS / "recheck-0043.json")
    assert kit.launch("recheck") == 2
    assert kit.count() == ["analyze", "recheck"]


# ---- 資源の確認（作業用のフォルダに作った /proc・/sys）---------------------------------------------------------

G = 1024 ** 3
TH = {"effective_ram_gib_min": 16, "ram_plus_swap_gib_min": 30, "disk_free_gib_min_work": 0, "disk_free_gib_min_out": 0}


def fake_root(tmp_path, *, version="v2", path="/docker/abc", levels=None, mem_total=24 * G, avail=22 * G, swap=8 * G):
    root = tmp_path / "root"
    (root / "proc/self").mkdir(parents=True)
    (root / "proc/meminfo").write_text(f"MemTotal: {mem_total // 1024} kB\nMemAvailable: {avail // 1024} kB\n"
                                       f"SwapTotal: {swap // 1024} kB\nSwapFree: {swap // 1024} kB\n")
    if version == "v2":
        (root / "proc/self/mountinfo").write_text("30 25 0:26 / /sys/fs/cgroup rw - cgroup2 cgroup2 rw\n")
        (root / "proc/self/cgroup").write_text(f"0::{path}\n")
        base = root / "sys/fs/cgroup"
        base.mkdir(parents=True)
        (base / "cgroup.controllers").write_text("memory")
        default = {"memory.max": "max", "memory.high": "max", "memory.current": str(1 * G),
                   "memory.swap.max": "max", "memory.swap.current": "0"}
    else:
        (root / "proc/self/mountinfo").write_text("30 25 0:26 / /sys/fs/cgroup/memory rw - cgroup cgroup rw,memory\n")
        (root / "proc/self/cgroup").write_text(f"4:memory:{path}\n")
        base = root / "sys/fs/cgroup/memory"
        base.mkdir(parents=True)
        default = {"memory.limit_in_bytes": "9223372036854771712", "memory.usage_in_bytes": str(1 * G),
                   "memory.memsw.limit_in_bytes": "9223372036854771712", "memory.memsw.usage_in_bytes": str(1 * G)}
    parts = [x for x in path.split("/") if x]
    for i in range(1, len(parts) + 1):
        d = base.joinpath(*parts[:i])
        d.mkdir(parents=True, exist_ok=True)
        values = dict(default) | ((levels or {}).get(i, {}))
        for k, v in values.items():
            if v is not None:
                (d / k).write_text(v + "\n")
    return root


def assess(root, need=1):
    import resources
    return resources.assess(TH, need, {"work": root, "out": root}, root=root)


def test_resources_v2_unlimited_levels_use_meminfo(tmp_path):
    r = assess(fake_root(tmp_path))
    assert r["passed"] and r["effective"]["ram_gib"] == 24 and r["effective"]["ram_plus_swap_gib"] == 32


def test_resources_v2_limit_on_an_ancestor_is_found(tmp_path):
    r = assess(fake_root(tmp_path, levels={1: {"memory.max": str(8 * G)}}))
    assert not r["passed"] and r["effective"]["ram_gib"] == 8


def test_resources_v2_headroom_uses_current_usage(tmp_path):
    r = assess(fake_root(tmp_path, levels={2: {"memory.max": str(20 * G), "memory.current": str(15 * G)}}), need=10)
    assert r["effective"]["available_gib"] == 5 and not r["passed"]


def test_resources_missing_file_is_unknown_not_unlimited(tmp_path):
    r = assess(fake_root(tmp_path, levels={2: {"memory.swap.max": None}}))
    assert not r["passed"] and "unknown" in r


def test_resources_missing_level_is_unknown(tmp_path):
    root = fake_root(tmp_path)
    (root / "proc/self/cgroup").write_text("0::/docker/abc/missing\n")
    r = assess(root)
    assert not r["passed"] and "unknown" in r


def test_resources_root_only_namespace_is_unknown(tmp_path):
    r = assess(fake_root(tmp_path, path="/"))
    assert not r["passed"] and "unknown" in r


def test_resources_v1_memsw_limits_ram_plus_swap(tmp_path):
    r = assess(fake_root(tmp_path, version="v1", path="/a/b",
                         levels={2: {"memory.limit_in_bytes": str(20 * G), "memory.memsw.limit_in_bytes": str(26 * G)}}))
    assert r["effective"]["ram_gib"] == 20 and r["effective"]["ram_plus_swap_gib"] == 26 and not r["passed"]


def test_resources_missing_meminfo_key_is_unknown(tmp_path):
    root = fake_root(tmp_path)
    (root / "proc/meminfo").write_text("MemTotal: 1 kB\n")
    assert "unknown" in assess(root)
