"""実験 0045 ③ の容量の試験に限る変更（#233 v0.3。capacity2）の契約テスト（seed を使わない。脳を作らない）。

- 旧段：実運用の入口（study3.py・monitor の計測・precheck・launch・accept）で、R2 の有無に依らず永久に拒否
- §4 の seed の規則：手で作った固定の設計の値だけで、六つの範囲の上端の最大の次の 8 個を一組だけ。avoided の読み、重なりでは
  走らず次の組を探さない（実物の固定の設計から capacity2 の組を算出しない。test_k4_study3_0045.py の守りを共有する）
- §5 の旧状態の照合：R2 が main の木と作業木のそれぞれでちょうど 1 件（欠落・余分・別の版・一覧を取れない・symlink・正本の旧段の
  札・R1 と F2 の不一致は拒否）
- §6 の結び付け：capacity_exception を確定の値と照らす、受理の記録の amendment_sha256、記録する launch は決めた欄だけ（辞書で
  ないものは写さない）
- §7 の起動の札：道具・monitor・受理の C3 が同じ照合（launch_marker_problems）を使う。commit は全桁が必須、札のほかの欄（時刻・
  SHA-256・P4 の両時点・git の値）の形も照らす。手順は commands 2（precheck の記録）→ dry run（直後に SHA-256 を保存）→ launch
  （commands 3b と札）。どの前提の不成立でも push と monitor の起動が 0 回。札を取れない 6、成否不明 7、monitor は起動したが子の
  study3.py の前に拒否した 8、同じ clone の再試行 9。札は一度だけ使え、別の token・別の札のバイト・使用済みは監督の前に拒否。
  旧状態と起動の札の両方の照合を有効にした、架空の入力による一連の成功と、不一致の拒否
- §8：道具の git の実効の値、OP1 の子の pytest の一時の場所（道の判断の後だけ試す・--out と両向きに包含しない・実際の子への明示・
  子の開始時の確かめ（tests/integration/conftest.py）の成否・基底の未使用・前後の比べ）、seed の照合の装置番号の基準

一時の bare の git を origin にする（作業木に触れない commit で札を置く）。実物の記録は、R1・R2・F1〜F3・変更文書のバイトを
写して SHA-256 を照らすだけ（中身を表示しない）。本物の study3.py の本実行・monitor の監督は起動しない（偽の monitor と、手で作った
固定の値の run_step だけ）。
"""

from __future__ import annotations

import datetime
import getpass
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments" / "0045_k4_forward_gate"


def _shared(name: str, path: Path):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


H = _shared("test_k4_study3_0045_for_capacity2", ROOT / "tests" / "integration" / "test_k4_study3_0045.py")
S3, G, MON, RC, SR = H.S3, H.G, H.MON, H.RC, H.SR
GUARD = _shared("conftest_temp_guard_0045_test", ROOT / S3.TEMP_GUARD_REL)
DIGEST = S3.PREREG_SHA256
R2_REL = f"{S3.ATTEMPTS_REL}/{S3.external_name('capacity', DIGEST)}"
OLD_FILES = [R2_REL, S3.OLD_APPROVAL_REL] + [S3.CHECKED_FILES[n][0] for n in S3.FIXED_SHAS]
APPROVAL_REL = f"{S3.APPROVALS_REL}/study3_capacity2.json"
TOKEN = "cd" * 32                         # 手で置いた起動の札の token の元の値（テストの版）
MONITOR_SHA = hashlib.sha256(Path(MON.__file__).read_bytes()).hexdigest()
repo = H.repo                             # test_k4_study3_0045.py と同じ一時の正本（段の監督のテスト）
no_real_capacity2_computation = H.no_real_capacity2_computation   # 実物の固定の設計から組を算出しない（自動）


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---- 手で作る小さな正本（旧状態・起動の札の道具の側・monitor の起動の前） ---------------------------------------------

@pytest.fixture
def mini(tmp_path) -> dict:
    """R1・R2・F1〜F3 と、仮の承認の記録（monitor の SHA-256 だけ）と固定の設計だけを持つ一時の正本。"""
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    H._git(tmp_path, "init", "--quiet", "--bare", "-b", "main", str(origin))
    H._git(tmp_path, "init", "--quiet", "-b", "main", str(work))
    for rel in OLD_FILES + [MON.FIXED]:
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, work / rel)
    (work / APPROVAL_REL).parent.mkdir(parents=True, exist_ok=True)
    (work / APPROVAL_REL).write_text(json.dumps({"step": "capacity2", "monitor_sha256": MONITOR_SHA}) + "\n",
                                     encoding="utf-8")
    H._git(work, "add", "-A")
    H._git(work, "commit", "--quiet", "-m", "base")
    H._git(work, "remote", "add", "origin", str(origin))
    H._git(work, "push", "--quiet", "origin", "main")
    H._git(work, "branch", "--quiet", "--set-upstream-to=origin/main")
    return {"origin": origin, "work": work, "tmp": tmp_path, "head": H._git(work, "rev-parse", "HEAD"),
            "git": S3.Git(work)}


def _payload(head: str, approval_sha: str, *, token: str = TOKEN, monitor_sha: str = MONITOR_SHA, **change) -> dict:
    return H.marker_payload(head, approval_sha, monitor_sha, token=token, **change)


def _marker(m: dict, *, token: str = TOKEN, parent: str | None = None, extra: dict | None = None,
            drop: str | None = None, **change) -> str:
    """起動の札を、作業木に触れずに正本に作る（launch と同じ形。欄を変えて壊せる）。commit を返す。"""
    git, head = m["git"], m["head"]
    payload = _payload(head, _sha(m["work"] / APPROVAL_REL), token=token, **change)
    if drop:
        payload.pop(drop)
    files = {"launch.json": G._json_bytes(payload)} | (extra or {})
    commit = git.commit_files(files, parent or head, "launch (test)")
    assert git.push_create(commit, S3.LAUNCH_REF) == "created"
    return commit


def _marker_bytes(git, commit: str) -> bytes:
    return git.out_bytes("cat-file", "blob", f"{commit}:launch.json")


def _record(git, commit: str, token: str = TOKEN, **change) -> dict:
    """external.json の launch（決めた五つの欄）。"""
    return {"ref": S3.LAUNCH_REF, "commit": commit, "verified": True, "token_sha256": S3.token_sha256(token),
            "marker_sha256": hashlib.sha256(_marker_bytes(git, commit)).hexdigest()} | change


def _tip(git) -> str | None:
    return G._remote_tip(git, S3.LAUNCH_REF)


# ---- 固定の値・旧段の恒久の拒否 --------------------------------------------------------------------------------------

def test_the_amendment_and_the_old_records_have_the_fixed_hashes() -> None:
    assert _sha(ROOT / S3.AMENDMENT_REL) == S3.AMENDMENT_SHA256 == S3.CHECKED_FILES["capacity_amendment"][1]
    assert _sha(ROOT / S3.OLD_APPROVAL_REL) == S3.OLD_APPROVAL_SHA256
    assert _sha(ROOT / R2_REL) == S3.OLD_EXTERNAL_SHA256
    for name, want in S3.FIXED_SHAS.items():
        assert _sha(ROOT / S3.CHECKED_FILES[name][0]) == want == S3.CHECKED_FILES[name][1]
    assert S3.DISK_ESTIMATE["document_sha256"] == S3.AMENDMENT_SHA256 and S3.DISK_ESTIMATE["section"] == "§9"
    assert S3.DECISION_URL.endswith("55d4c4c80d39c4e3cbf1ebc8c099352123810b6c")         # 変更文書 L6 の本人の決定
    assert S3.AMENDMENT_ACCEPTANCE_URL.endswith("/pull/233#pullrequestreview-6422781920")   # #233 の受理


def test_capacity2_is_its_own_step_and_the_old_step_names_do_not_overlap() -> None:
    assert S3.STEPS == MON.STEPS == ("capacity", "capacity2", "smoke", "main", "analysis")
    assert S3.PRIOR["capacity2"] == () and S3.PRIOR["smoke"] == ("capacity2",)
    assert S3.PRIOR["main"] == ("capacity2", "smoke")
    assert S3.OLD_STATE_STEPS == ("capacity2", "smoke", "main") and S3.LAUNCH_STEPS == MON.LAUNCH_STEPS == ("capacity2",)
    assert S3.RETIRED_STEPS == MON.RETIRED_STEPS == ("capacity",)
    assert S3.WALL_KEY["capacity2"] == S3.WALL_KEY["capacity"]
    old = S3.step_record_pattern("capacity")
    for name in (S3.claim_name("capacity2", DIGEST), S3.attempt_name("capacity2", DIGEST, "completed"),
                 S3.external_name("capacity2", DIGEST)):
        assert not old.match(name) and S3.step_record_pattern("capacity2").match(name)
    assert old.match(S3.external_name("capacity", DIGEST))
    assert S3.CLAIM_REF_FORM.match(S3.LAUNCH_REF) and S3.LAUNCH_REF.endswith(S3.AMENDMENT_SHA256)
    assert "amendment_sha256" in S3.EXTERNAL_KEYS and S3.TEMP_GUARD_REL in S3.TOOL_FILES
    assert "tests/integration/test_k4_study3_capacity2_0045.py" in S3.CONTRACT_SUITE
    assert (MON.EXIT_REFUSED, MON.EXIT_LAUNCH_NOT_TAKEN, MON.EXIT_LAUNCH_UNKNOWN, MON.EXIT_LAUNCH_CONSUMED,
            MON.EXIT_LAUNCH_ATTEMPTED) == (2, 6, 7, 8, 9)


def test_the_old_step_is_refused_at_every_real_entry(tmp_path, capsys) -> None:
    """R2 の有無に依らず、study3.py・monitor の計測（dry run を含む）・precheck・launch・accept の口で旧段を扱わない。"""
    assert S3.main(["--step", "capacity", "--out", str(tmp_path / "a")]) == S3.EXIT_REFUSED
    assert S3.main(["--step", "capacity", "--execute", "--out", str(tmp_path / "b")]) == S3.EXIT_REFUSED
    approval = f"{S3.APPROVALS_REL}/study3_capacity.json"
    run_argv = ["--repo", str(tmp_path), "--step", "capacity", "--approval", approval,
                "--out", str(tmp_path / "o"), "--record", str(tmp_path / "r")]
    assert MON.run(run_argv) == MON.EXIT_REFUSED and MON.run([*run_argv, "--no-execute"]) == MON.EXIT_REFUSED
    assert MON.main(["precheck", *run_argv, "--w-remaining", "0"]) == MON.EXIT_REFUSED
    launch_argv = [*run_argv, "--precheck-record", str(tmp_path / "p"), "--dry-run-record", str(tmp_path / "d"),
                   "--dry-run-monitor-exit", "0", "--dry-run-sha256", "0" * 64, "--w-remaining", "0"]
    assert MON.main(["launch", *launch_argv]) == MON.EXIT_REFUSED
    accept_argv = ["accept", "--repo", str(tmp_path), "--step", "capacity", "--record", str(tmp_path / "r"),
                   "--out", str(tmp_path / "o"), "--monitor-exit", "0", "--monitor-stdout", str(tmp_path / "x"),
                   "--monitor-stderr", str(tmp_path / "y"), "--dest", str(tmp_path / "e")]
    assert MON.main(accept_argv) == MON.EXIT_REFUSED
    assert sorted(p.name for p in tmp_path.iterdir()) == []
    capsys.readouterr()


# ---- §4 の seed の規則（手で作った固定の設計の値だけ） ---------------------------------------------------------------

def _fixed(avoided: str = "37000 番台と 38000 番台は使わない", **ranges) -> dict:
    r = {"main": [1001, 1060], "smoke_blind": [1061, 1064], "contract_synthetic": [101, 199],
         "gate_synthetic": [201, 240], "capacity_synthetic": {"gate": [251, 252], "study": [1065, 1072]},
         "avoided": avoided}
    r |= ranges
    return {"seeds_reserved": r}


def test_the_capacity2_seeds_are_the_eight_after_the_largest_reserved_upper_bound() -> None:
    f = _fixed()
    assert S3.capacity2_seeds(f) == range(1073, 1081)
    assert S3.step_seeds("capacity2", f) == range(1073, 1081)
    assert S3.reserved_ranges(f)["capacity2"] == (1073, 1080)
    assert set(S3.reserved_ranges(f)) == {"main", "smoke", "contract", "gate", "gate_capacity", "capacity", "capacity2"}
    assert S3.capacity2_seeds(_fixed(contract_synthetic=[2001, 2999])) == range(3000, 3008)


def test_the_avoided_text_is_read_mechanically_and_an_overlap_stops_without_a_next_set() -> None:
    assert S3.avoided_ranges(_fixed()) == [(37000, 37999), (38000, 38999)]
    assert S3.avoided_ranges(_fixed("370 番台")) == [(370, 379)]
    for bad in ("使わない範囲なし", "37001 番台"):
        with pytest.raises(ValueError):
            S3.avoided_ranges(_fixed(bad))
        with pytest.raises(ValueError):
            S3.capacity2_seeds(_fixed(bad))
    with pytest.raises(ValueError):
        S3.capacity2_seeds(_fixed("1000 番台", main=[1, 2], smoke_blind=[3, 4],
                                  capacity_synthetic={"gate": [251, 252], "study": [1000, 1005]}))


# ---- §6：capacity_exception と受理の来歴 ----------------------------------------------------------------------------

def test_the_capacity_exception_is_bound_to_the_confirmed_records() -> None:
    good = dict(H.EXCEPTION)
    assert S3.capacity_exception_problems({"capacity_exception": good}) == []
    assert S3.capacity_exception_problems({}) and S3.capacity_exception_problems({"capacity_exception": {}})
    other_commit = "https://github.com/ushinonaruki/obsidian-vault/commit/" + "a" * 40   # 形は正しいが別の決定
    other_review = "https://github.com/ushinonaruki/anima-ll/pull/233#pullrequestreview-6421615280"   # 別の審査
    for key, value in (("amendment_sha256", "0" * 64), ("old_approval_sha256", "0" * 64),
                       ("old_external_sha256", "0" * 64), ("decision", other_commit),
                       ("amendment_acceptance", other_review), ("disk_estimate", None), ("disk_estimate", "§9"),
                       ("disk_estimate", {}), ("disk_estimate", S3.DISK_ESTIMATE | {"p1_confirmed": other_commit})):
        assert S3.capacity_exception_problems({"capacity_exception": good | {key: value}}), (key, value)
    assert S3.capacity_exception_problems({"capacity_exception": good | {"note": "x"}})


def test_capacity2_completes_and_its_acceptance_carries_the_amendment_and_the_launch(repo) -> None:
    H._through(repo, "capacity2")
    ext = json.loads((repo["work"] / S3.ATTEMPTS_REL / S3.external_name("capacity2", DIGEST)).read_text(encoding="utf-8"))
    assert ext["amendment_sha256"] == S3.AMENDMENT_SHA256 and ext["accepted"] is True
    assert set(ext["external"]["launch"]) == S3.LAUNCH_RECORD_KEYS and ext["external"]["launch"]["verified"] is True
    assert set(H._approval(repo, "smoke")["prior_acceptance"]) == {"capacity2"}


def test_the_acceptance_of_capacity2_needs_the_one_launch_marker(repo) -> None:
    H._commit_approval(repo, "capacity2", H._approval(repo, "capacity2"))
    assert H._run(repo, "capacity2").status == "completed"
    acc, _ = H._accept(repo, "capacity2", commit=False)
    assert acc["outcome_class"] == "accepted_completed"
    launch = acc["external"]["launch"]
    for broken in (None, launch | {"verified": False}, launch | {"commit": "0" * 40}, launch | {"commit": None},
                   launch | {"commit": launch["commit"][:12]}, launch | {"token_sha256": "0" * 64},
                   launch | {"marker_sha256": "0" * 64}, launch | {"marker_sha256": None},
                   launch | {"ref": f"{S3.CLAIM_REF_PREFIX}/launch/{'0' * 64}"},
                   launch | {"token": TOKEN}, "not a dict", [launch]):
        acc, _ = H._accept(repo, "capacity2", commit=False, launch=broken)
        assert acc["outcome_class"] == "not_accepted" and acc["checks"]["C3"] is False, broken
        written = acc["external"]["launch"]
        if isinstance(broken, dict):
            assert set(written) == S3.LAUNCH_RECORD_KEYS                       # 写すのは決めた欄だけ
        elif broken is not None:
            assert written == "invalid_form"                                    # 辞書でないものは写さない


def test_a_step_other_than_capacity2_is_not_accepted_with_a_launch_field(repo) -> None:
    H._commit_approval(repo, "capacity", H._approval(repo, "capacity"))
    assert H._run(repo, "capacity").status == "completed"
    acc, _ = H._accept(repo, "capacity", commit=False, launch={"ref": S3.LAUNCH_REF})
    assert acc["outcome_class"] == "not_accepted" and acc["checks"]["C3"] is False


def test_capacity2_does_not_run_without_the_launch_marker_or_the_old_state(repo) -> None:
    H._commit_approval(repo, "capacity2", H._approval(repo, "capacity2"))
    for kw in ({"launch_check": S3.launch_problems}, {"old_capacity": S3.old_capacity_problems}):
        with pytest.raises(S3.AttemptRefused):
            H._run(repo, "capacity2", **kw)
    refs = G.Git(repo["work"]).remote_refs(S3.CLAIM_REF_PREFIX)
    assert not any(r.startswith(f"{S3.CLAIM_REF_PREFIX}/capacity2/") for r in refs)


def test_the_tool_refuses_a_git_whose_maintenance_is_not_stopped(repo) -> None:
    class Plain(G.Git):                    # 関門の Git：自動の保守を止める指定がない
        pass

    H._commit_approval(repo, "capacity2", H._approval(repo, "capacity2"))
    ctx = H._ctx(repo["work"], local=repo["local"])
    ctx.git = Plain(repo["work"])
    with pytest.raises(S3.AttemptRefused):
        S3.run_step("capacity2", H.DECL, H.make_test_fixed(), DIGEST, repo["tmp"] / "capacity2", ctx)


# ---- §5 の旧状態の照合 ----------------------------------------------------------------------------------------------

def test_the_old_state_is_exactly_r2_on_main_and_in_the_worktree(mini) -> None:
    git, work = mini["git"], mini["work"]
    attempts = work / S3.ATTEMPTS_REL
    assert S3.old_capacity_problems(git, attempts) == []
    tmp = mini["tmp"]
    empty = tmp / "empty"
    empty.mkdir()
    extra = tmp / "extra"
    shutil.copytree(attempts, extra)
    (extra / S3.claim_name("capacity", DIGEST)).write_text("{}\n", encoding="utf-8")
    other = tmp / "other"
    other.mkdir()
    (other / Path(R2_REL).name).write_bytes((attempts / Path(R2_REL).name).read_bytes() + b" ")
    link = tmp / "link"
    link.symlink_to(attempts)
    swapped = tmp / "swapped"
    swapped.mkdir()
    (swapped / Path(R2_REL).name).symlink_to(attempts / Path(R2_REL).name)
    for bad in (empty, extra, other, link, swapped, tmp / "missing"):
        assert S3.old_capacity_problems(git, bad), bad.name


def test_the_old_state_on_main_and_on_the_canonical_refs_is_checked(mini) -> None:
    git, work = mini["git"], mini["work"]
    commit = git.commit_files({"claim.json": b"{}\n"}, mini["head"], "old claim (test)")
    assert git.push_create(commit, S3.claim_ref("capacity", DIGEST)) == "created"
    assert S3.old_capacity_problems(git, work / S3.ATTEMPTS_REL) == ["正本に旧段 capacity の共有の札がある"]


@pytest.mark.parametrize("change", ["r2_extra", "r2_removed", "r2_edited", "r1_edited", "f2_edited"])
def test_a_changed_main_fails_the_old_state(mini, change) -> None:
    work = mini["work"]
    local = mini["tmp"] / "local"
    shutil.copytree(work / S3.ATTEMPTS_REL, local)
    r2 = Path(R2_REL).name
    if change == "r2_extra":
        H._commit(work, {f"{S3.ATTEMPTS_REL}/{S3.claim_name('capacity', DIGEST)}": "{}\n"}, "extra")
    elif change == "r2_removed":
        H._git(work, "rm", "--quiet", R2_REL)
        H._git(work, "commit", "--quiet", "-m", "remove")
    elif change == "r2_edited":
        H._commit(work, {R2_REL: (local / r2).read_bytes() + b" "}, "edit")
    elif change == "r1_edited":
        H._commit(work, {S3.OLD_APPROVAL_REL: (ROOT / S3.OLD_APPROVAL_REL).read_bytes() + b" "}, "edit")
    else:
        rel = S3.CHECKED_FILES["declaration"][0]
        H._commit(work, {rel: (ROOT / rel).read_bytes() + b" "}, "edit")
    assert S3.old_capacity_problems(mini["git"], local)


def test_unreadable_canonical_refs_fail_the_old_state(mini) -> None:
    class NoRemote(S3.Git):
        def remote_refs(self, prefix):
            raise S3.AttemptRefused("正本の札を読めない")

    assert S3.old_capacity_problems(NoRemote(mini["work"]), mini["work"] / S3.ATTEMPTS_REL) == ["正本の札の一覧を読めない"]


# ---- §7 の起動の札：道具・monitor・受理の共通の照合 --------------------------------------------------------------------

def test_the_tool_runs_only_under_the_marker_made_for_this_launch(mini) -> None:
    git, head = mini["git"], mini["head"]
    approval_sha = _sha(mini["work"] / APPROVAL_REL)
    assert S3.launch_problems(git, head, approval_sha, MONITOR_SHA, DIGEST, TOKEN)            # まだ札がない
    _marker(mini)
    assert S3.launch_problems(git, head, approval_sha, MONITOR_SHA, DIGEST, TOKEN) == []
    for token in (None, "", "x" * 64, TOKEN.upper(), "ab" * 32):
        assert S3.launch_problems(git, head, approval_sha, MONITOR_SHA, DIGEST, token), token
    assert S3.launch_problems(git, head, "0" * 64, MONITOR_SHA, DIGEST, TOKEN)                 # 承認の記録
    assert S3.launch_problems(git, head, approval_sha, "0" * 64, DIGEST, TOKEN)                # 承認の記録の monitor
    assert S3.launch_problems(git, head, approval_sha, MONITOR_SHA, "0" * 64, TOKEN)           # 事前登録
    H._commit(mini["work"], {"note.txt": "x\n"}, "later")                                     # HEAD が進んだ
    assert S3.launch_problems(git, H._git(mini["work"], "rev-parse", "HEAD"), approval_sha, MONITOR_SHA, DIGEST, TOKEN)


@pytest.mark.parametrize("broken", ["extra_file", "missing_key", "other_step", "other_amendment", "other_parent",
                                    "other_experiment", "other_prereg", "other_monitor"])
def test_a_marker_of_another_form_does_not_let_the_tool_run(mini, broken) -> None:
    kw = {"extra_file": {"extra": {"x.json": b"{}\n"}}, "missing_key": {"drop": "created_at"},
          "other_step": {"step": "smoke"}, "other_amendment": {"amendment_sha256": "0" * 64},
          "other_experiment": {"experiment": "0045_other"}, "other_prereg": {"prereg_sha256": "0" * 64},
          "other_monitor": {"monitor_sha256": "0" * 64}}.get(broken, {})
    if broken == "other_parent":
        before = H._git(mini["work"], "rev-parse", "HEAD")
        H._commit(mini["work"], {"note.txt": "x\n"}, "later")
        mini["head"] = H._git(mini["work"], "rev-parse", "HEAD")
        kw = {"parent": before}
    tip = _marker(mini, **kw)
    approval_sha = _sha(mini["work"] / APPROVAL_REL)
    assert S3.launch_problems(mini["git"], mini["head"], approval_sha, MONITOR_SHA, DIGEST, TOKEN)
    ext = {"approval_sha256": approval_sha, "launch": _record(mini["git"], tip)}
    assert MON._launch_ok(S3, mini["git"], ext, mini["head"], {"monitor_sha256": MONITOR_SHA}, DIGEST) is False


P4_OK = dict(H.TEST_P4)
FIELD_BREAKS = {
    "created_at_free_text": {"created_at": "t"},
    "created_at_naive": {"created_at": "2026-01-01T00:00:00"},
    "precheck_sha_short": {"precheck_sha256": "1" * 63},
    "dry_sha_upper": {"dry_run_external_sha256": "A" * 64},
    "p4_one_point": {"p4": {"commands3b": P4_OK}},
    "p4_free_one_byte": {"p4": {"commands2": P4_OK | {"free_bytes": 1, "budget_bytes": 1}, "commands3b": P4_OK}},
    "p4_negative_w": {"p4": {"commands2": P4_OK, "commands3b": P4_OK | {"w_remaining_bytes": -1,
                                                                        "budget_bytes": 3 * 10 ** 9 + 1}}},
    "p4_budget_not_difference": {"p4": {"commands2": P4_OK | {"budget_bytes": 2_999_999_999}, "commands3b": P4_OK}},
    "p4_budget_below": {"p4": {"commands2": P4_OK, "commands3b": P4_OK | {"w_remaining_bytes": 400_000_000,
                                                                           "budget_bytes": 2_600_000_000}}},
    "p4_bool": {"p4": {"commands2": P4_OK | {"w_remaining_bytes": False}, "commands3b": P4_OK}},
    "p4_extra_key": {"p4": {"commands2": P4_OK | {"x": 1}, "commands3b": P4_OK}},
    "git_config": {"git_config": {"gc.auto": "1", "maintenance.auto": "false", "core.fsmonitor": "false"}},
    "p4_points_measured_on_other_places": {"p4": {"commands2": P4_OK | {"measured_on": "別の場所"}, "commands3b": P4_OK}},
}


@pytest.mark.parametrize("broken", sorted(FIELD_BREAKS))
def test_every_marker_field_is_checked_not_only_its_presence(mini, broken) -> None:
    tip = _marker(mini, **FIELD_BREAKS[broken])
    approval_sha = _sha(mini["work"] / APPROVAL_REL)
    assert S3.launch_problems(mini["git"], mini["head"], approval_sha, MONITOR_SHA, DIGEST, TOKEN)
    ext = {"approval_sha256": approval_sha, "launch": _record(mini["git"], tip)}
    assert MON._launch_ok(S3, mini["git"], ext, mini["head"], {"monitor_sha256": MONITOR_SHA}, DIGEST) is False


def test_the_acceptance_check_uses_the_same_marker_check_with_a_full_commit(mini) -> None:
    tip = _marker(mini)
    approval_sha = _sha(mini["work"] / APPROVAL_REL)
    launch = _record(mini["git"], tip)
    ok = {"approval_sha256": approval_sha, "launch": launch}
    approval = {"monitor_sha256": MONITOR_SHA}
    assert MON._launch_ok(S3, mini["git"], ok, mini["head"], approval, DIGEST) is True
    for ext, appr in (({**ok, "launch": launch | {"extra": 1}}, approval),
                      ({**ok, "launch": launch | {"commit": None}}, approval),            # 先端との照合を飛ばさない
                      ({**ok, "launch": launch | {"commit": tip[:7]}}, approval),
                      ({**ok, "launch": launch | {"marker_sha256": "0" * 64}}, approval),
                      ({**ok, "launch": launch | {"token_sha256": S3.token_sha256("ab" * 32)}}, approval),
                      ({**ok, "approval_sha256": "0" * 64}, approval), (ok, {"monitor_sha256": "0" * 64})):
        assert MON._launch_ok(S3, mini["git"], ext, mini["head"], appr, DIGEST) is False
    kw = {"head": mini["head"], "approval_sha256": approval_sha, "monitor_sha256": MONITOR_SHA, "digest": DIGEST,
          "token_sha256": S3.token_sha256(TOKEN)}
    assert S3.launch_marker_problems(mini["git"], commit=None, **kw)                   # commit は必須
    assert S3.launch_marker_problems(mini["git"], commit=tip, **kw) == []


# ---- §7：monitor の起動の前（一度だけ使える札・別の token・別の札のバイト） ------------------------------------------

def _run_argv(m: dict, record: str, *extra: str) -> list[str]:
    return ["--repo", str(m["work"]), "--step", "capacity2", "--approval", APPROVAL_REL, "--out", str(m["tmp"] / "out"),
            "--record", str(m["tmp"] / record), *extra]


def test_the_monitor_does_not_start_capacity2_directly_or_a_dry_run_with_a_ticket(mini) -> None:
    assert MON.run(_run_argv(mini, "r1"), tool=S3, git=mini["git"]) == MON.EXIT_REFUSED
    ticket = MON.Ticket(S3.LAUNCH_REF, "0" * 40, TOKEN, b"{}")
    assert MON.run(_run_argv(mini, "r2", "--no-execute"), ticket=ticket, tool=S3, git=mini["git"]) == MON.EXIT_REFUSED
    assert not (mini["tmp"] / "r1").exists() and not (mini["tmp"] / "r2").exists() and _tip(mini["git"]) is None


@pytest.mark.parametrize("case", ["other_commit", "other_token", "used_ticket", "other_ref", "other_marker_bytes",
                                  "no_marker_bytes"])
def test_the_monitor_checks_the_ticket_before_supervising(mini, case) -> None:
    """札の先端・token・札のバイト・使用済み・ref のどれかが合わなければ、監督（study3.py の起動）の前に拒否し、記録に残す。"""
    tip = _marker(mini)
    raw = _marker_bytes(mini["git"], tip)
    ticket = {"other_commit": MON.Ticket(S3.LAUNCH_REF, "0" * 40, TOKEN, raw),
              "other_token": MON.Ticket(S3.LAUNCH_REF, tip, "ab" * 32, raw),
              "other_ref": MON.Ticket(f"{S3.CLAIM_REF_PREFIX}/launch/{'0' * 64}", tip, TOKEN, raw),
              "other_marker_bytes": MON.Ticket(S3.LAUNCH_REF, tip, TOKEN, raw + b"\n"),
              "no_marker_bytes": MON.Ticket(S3.LAUNCH_REF, tip, TOKEN, b"")}.get(case)
    if case == "used_ticket":
        ticket = MON.Ticket(S3.LAUNCH_REF, tip, TOKEN, raw)
        assert ticket.consume() is True and ticket.consume() is False
    assert MON.run(_run_argv(mini, "r"), ticket=ticket, tool=S3, git=mini["git"]) == MON.EXIT_REFUSED
    ext = json.loads((mini["tmp"] / "r" / "external.json").read_text(encoding="utf-8"))
    assert ext["started"] is False and ext["refused"] == "launch_ticket_unverified"
    assert set(ext["launch"]) == S3.LAUNCH_RECORD_KEYS and ext["launch"]["verified"] is False
    assert TOKEN not in json.dumps(ext) and "ab" * 32 not in json.dumps(ext)


def test_a_ticket_can_be_used_only_once() -> None:
    ticket = MON.Ticket(S3.LAUNCH_REF, "0" * 40, TOKEN, b"{}")
    assert [ticket.consume(), ticket.consume(), ticket.consume()] == [True, False, False]


# ---- §7：commands 2（precheck）・dry run・launch（commands 3b と札） ---------------------------------------------------

class Counting(S3.Git):
    """push の回数を数える git（札の前の拒否で push が 0 回であることを確かめる）。"""

    def push_create(self, commit, ref):
        self.pushes = [*getattr(self, "pushes", []), ref]
        return super().push_create(commit, ref)


@pytest.fixture
def launch_env(repo) -> dict:
    """capacity2 の承認の記録を置いた一時の正本と、0700 の走らせる場所（--out・--record・各記録の親）。"""
    H._commit_approval(repo, "capacity2", H._approval(repo, "capacity2"))
    run = repo["tmp"] / "run"
    run.mkdir(mode=0o700)
    os.chmod(run, 0o700)
    return {"repo": repo, "work": repo["work"], "run": run, "calls": [], "n": 0}


def _ctx(env: dict, work: Path | None = None, **kw):
    return H._ctx(work or env["work"], local=env["repo"]["local"], **kw)


def _precheck(env: dict, *, name: str | None = None, out: Path | None = None, free: int = 3_000_000_000, w: int = 0,
              ctx=None, git=None, step: str = "capacity2", work: Path | None = None,
              record: Path | None = None) -> tuple[int, Path]:
    """commands 2 を実際の precheck の口で行う（手で作った固定の設計の値・偽の正本の照合）。(終了の値, 記録の場所)。書いたときは、
    手順と同じく直後に precheck.json の SHA-256 を保存する（env["pre_shas"]。launch の --precheck-sha256 の既定）。"""
    env["n"] += 1
    work = work or env["work"]
    record = record or env["run"] / (name or f"pre{env['n']}")
    argv = ["--repo", str(work), "--step", step, "--approval", f"{S3.APPROVALS_REL}/study3_{step}.json",
            "--out", str(out or env["run"] / "out"), "--w-remaining", str(w), "--record", str(record)]
    code = MON.precheck(argv, tool=S3, git=git or S3.Git(work), context=ctx or _ctx(env, work),
                        free_bytes=lambda path: free, fixed=H.make_test_fixed())
    if code == 0:
        env.setdefault("pre_shas", {})[record] = _sha(record / "precheck.json")
    return code, record


def _dry(env: dict, name: str = "dry", *, monitor_exit_clean: bool = True, precheck: bool = True, ctx=None,
         work: Path | None = None, **change) -> Path:
    """直前の dry run の monitor の記録（external.json の決めた欄だけを手で置いたもの）。precheck が真なら、その前に今の HEAD で
    commands 2 を行い、env["pre"] に記録の場所を置く。"""
    work = work or env["work"]
    if precheck:
        env["pre"] = _precheck(env, ctx=ctx, work=work)[1]
    d = env["run"] / name
    d.mkdir()
    dry_out = env["run"] / f"{name}_out"
    ext = {"step": "capacity2", "command": MON.tool_command(work, "capacity2", dry_out, None, False),
           "started": True, "refused": None, "exit_code": 0, "tool_stdout_category": "not_json",
           "tool_stderr_category": "empty",
           "monitor_verdict": {"clean": monitor_exit_clean, "problems": [] if monitor_exit_clean else ["limit_wall"]},
           "stopped_by_monitor": None, "stopped_processes": 0, "leftover_after_exit": 0, "remaining_after_stop": 0,
           "remaining_after_leftover_stop": 0, "unreadable_at_stop": 0, "child_stopped": True, "identity_unknown": False,
           "repo_head": H._git(work, "rev-parse", "HEAD"), "approval_sha256": _sha(work / APPROVAL_REL),
           "monitor_sha256": MONITOR_SHA, "fixed_sha256": _sha(work / MON.FIXED), "launch": None,
           "started_at": datetime.datetime.now(datetime.UTC).isoformat()} | change
    (d / "external.json").write_text(json.dumps(ext, ensure_ascii=False), encoding="utf-8")
    return d


OMIT = object()                            # 引数そのものを渡さない（比較値の欠落）


def _launch(env: dict, dry: Path | None, *, git=None, ctx=None, record: str = "rec", out: Path | None = None,
            step: str = "capacity2", monitor=None, check=None, free: int = 3_000_000_000, w: int = 0,
            dry_exit: int = 0, work: Path | None = None, pre: Path | None = None, dry_sha: str | None = None,
            pre_sha=None, record_made: bool = False) -> int:
    """record_made が真なら、偽の monitor は本物と同じく --record の場所を作って記録を書き、子の出力が --out に残った状態に
    してから返る（同じ引数での再呼び出しの確かめのため）。"""
    work = work or env["work"]
    git = git or env.setdefault("git", Counting(work))

    def run_monitor(argv, *, ticket, tool, git):
        env["calls"].append({"argv": argv, "ticket": ticket})
        if record_made:
            made = Path(argv[argv.index("--record") + 1])
            made.mkdir(mode=0o700)
            (made / "external.json").write_text("{}\n", encoding="utf-8")
            out_dir = Path(argv[argv.index("--out") + 1])
            out_dir.mkdir(exist_ok=True)
            (out_dir / "written_by_the_child.json").write_text("{}\n", encoding="utf-8")
        return 0 if monitor is None else monitor(ticket)

    dry = dry or env["run"] / "no-dry"
    if dry_sha is None:
        dry_sha = _sha(dry / "external.json") if (dry / "external.json").exists() else "0" * 64
    pre = pre or env.get("pre") or env["run"] / "no-pre"
    if pre_sha is None:                    # commands 2 の直後に保存した値（なければ、どれとも合わない値）
        pre_sha = env.get("pre_shas", {}).get(pre, "0" * 64)
    argv = ["--repo", str(work), "--step", step, "--approval", f"{S3.APPROVALS_REL}/study3_{step}.json",
            "--out", str(out or env["run"] / "out"), "--record", str(env["run"] / record),
            "--precheck-record", str(pre), *([] if pre_sha is OMIT else ["--precheck-sha256", pre_sha]),
            "--dry-run-record", str(dry), "--dry-run-monitor-exit", str(dry_exit), "--dry-run-sha256", dry_sha,
            "--w-remaining", str(w)]
    return MON.launch(argv, tool=S3, git=git, cgroup={}, run_monitor=run_monitor,
                      check=check or (lambda limits, out_, record_, cgroup: None),
                      context=ctx or _ctx(env, work), free_bytes=lambda path: free, fixed=H.make_test_fixed())


def _intent(work: Path) -> Path:
    return work / ".git" / MON.LAUNCH_INTENT_NAME


def test_commands_2_writes_its_record_only_when_every_check_passes(launch_env) -> None:
    env = launch_env
    git = Counting(env["work"])
    code, record = _precheck(env, git=git)
    rec = json.loads((record / "precheck.json").read_text(encoding="utf-8"))
    assert code == 0 and set(rec) == MON.PRECHECK_KEYS and rec["ok"] is True
    assert rec["repo_head"] == H._git(env["work"], "rev-parse", "HEAD") and rec["out"] == str(env["run"] / "out")
    assert rec["p4"] == {"free_bytes": 3_000_000_000, "w_remaining_bytes": 0, "budget_bytes": 3_000_000_000,
                         "measured_on": str(env["run"])} and rec["git_config"] == S3.GIT_SAFE_VALUES
    for kw in ({"free": 1_500_000_000}, {"w": 1_000_000_000}, {"step": "smoke"}, {"name": record.name},
               {"ctx": _ctx(env, old_capacity=S3.old_capacity_problems)}):
        before = sorted(p.name for p in env["run"].iterdir())
        code, other = _precheck(env, git=git, **kw)
        assert code == MON.EXIT_REFUSED
        assert kw.get("name") or not other.exists()                    # 通らなければ何も書かない
        assert sorted(p.name for p in env["run"].iterdir()) == before
    assert getattr(git, "pushes", []) == [] and _tip(git) is None and not _intent(env["work"]).exists()


RECORD_PLACES = ["equal_to_the_out", "inside_the_out", "containing_the_out", "inside_the_tree", "inside_the_git_dir",
                 "through_a_symlink_into_the_tree"]


@pytest.mark.parametrize("place", RECORD_PLACES)
def test_commands_2_refuses_a_record_place_overlapping_the_tree_or_the_out(launch_env, place, capsys) -> None:
    """commands 2 の記録の場所は、書く前に、clone（作業木）とも本実行の --out とも等しくなく、どちら向きにも包含しないことを
    確かめる。当たれば 2 で何も書かない（記録の場所はできず、作業木の状態・--out・走らせる場所も変わらない。道具の照合の
    fetch が git の管理の場所に書くものは比べない）。"""
    env = launch_env
    work, run = env["work"], env["run"]
    out = run / "out"
    if place == "equal_to_the_out":
        record = out
    elif place == "inside_the_out":
        out.mkdir(mode=0o700)                                          # --out は空の場所なら既にあってよい
        record = out / "pre"
    elif place == "containing_the_out":
        record, out = run / "pre_around", run / "pre_around" / "out"
    elif place == "inside_the_tree":
        record = work / "pre_in_the_tree"
    elif place == "inside_the_git_dir":
        record = work / ".git" / "pre_in_the_git_dir"
    else:
        (run / "to_the_tree").symlink_to(work)
        record = run / "to_the_tree" / "pre"
    before_run = sorted(p.name for p in run.iterdir())
    before_status = H._git(work, "status", "--porcelain", "--ignored")
    git = Counting(work)
    capsys.readouterr()
    code, _ = _precheck(env, git=git, out=out, record=record)
    assert code == MON.EXIT_REFUSED and not os.path.lexists(record)
    want = "--record が既にあるか、親が別名を含む" if place == "through_a_symlink_into_the_tree" else \
        "と等しいか、どちら向きにでも包含する"
    assert want in capsys.readouterr().err                             # 記録の場所の確かめで止まった
    assert sorted(p.name for p in run.iterdir()) == before_run
    assert H._git(work, "status", "--porcelain", "--ignored") == before_status
    assert not (out.is_dir() and any(out.iterdir()))
    assert getattr(git, "pushes", []) == [] and _tip(git) is None and not _intent(work).exists()


def _linked(env: dict) -> tuple[Path, Path, Path]:
    """テスト用の一時の正本の clone に、リンクされた作業木を一つ足す（`git worktree add --detach`。実際の割当先や主の clone は
    使わない）。作業木の直下の `.git` はファイルで、作業木固有の管理の場所（clone の `.git/worktrees/<id>`）と共通の管理の場所
    （clone の `.git`）は作業木の外にある。(作業木, 作業木固有の管理の場所, 共通の管理の場所)。"""
    linked = env["repo"]["tmp"] / "linked"
    H._git(env["work"], "worktree", "add", "--quiet", "--detach", str(linked), "HEAD")
    own = Path(H._git(linked, "rev-parse", "--absolute-git-dir"))
    common = Path(H._git(linked, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    assert (linked / ".git").is_file() and os.path.realpath(common) == os.path.realpath(env["work"] / ".git")
    assert own.parent == common / "worktrees" and linked not in own.parents and linked not in common.parents
    return linked, own, common


class AnswerGit(Counting):
    """rev-parse の一つの問いにだけ、手で置いた答えを返す git（answer が None なら終了の値 128、ほかは終了の値 0 でその出力）。"""

    def __init__(self, repo, flag: str, answer: bytes | None):
        super().__init__(repo)
        self.flag, self.answer = flag, answer

    def run(self, *args, **kw):
        if args[:1] == ("rev-parse",) and self.flag in args:
            return SimpleNamespace(returncode=128 if self.answer is None else 0, stdout=self.answer or b"", stderr=b"")
        return super().run(*args, **kw)


LINKED_PRECHECK = ["record_in_the_own_git_dir", "record_in_the_common_git_dir", "record_at_the_intent_path",
                   "out_in_the_common_git_dir", "own_git_dir_unresolvable", "common_git_dir_unresolvable",
                   "common_git_dir_relative", "an_outside_record_passes"]


@pytest.mark.parametrize("case", LINKED_PRECHECK)
def test_commands_2_in_a_linked_worktree_keeps_off_its_outside_git_dirs(launch_env, case, capsys) -> None:
    """リンクされた作業木では、git の管理の場所（作業木固有・共通）が作業木の外にある。commands 2 は、記録の場所と本実行の
    --out が、そのどちらとも重ならないことを作る前に確かめ、解決できない・絶対の道でないなら止める。試みの印と同じ道の記録の
    場所も拒む（作られた場所で、まだ試みていない launch が 9 にならない）。外の普通の記録の場所は通る。"""
    env = launch_env
    linked, own, common = _linked(env)
    run, intent = env["run"], own / MON.LAUNCH_INTENT_NAME
    record, out, git = run / "pre_linked", run / "out", Counting(linked)
    if case == "record_in_the_own_git_dir":
        record = own / "pre"
    elif case == "record_in_the_common_git_dir":
        record = common / "pre"
    elif case == "record_at_the_intent_path":
        record = intent
    elif case == "out_in_the_common_git_dir":
        out = common / "out_in_git"
    elif case != "an_outside_record_passes":
        flag = "--absolute-git-dir" if case.startswith("own") else "--git-common-dir"
        git = AnswerGit(linked, flag, b".git\n" if case.endswith("relative") else None)
    capsys.readouterr()
    code, _ = _precheck(env, git=git, out=out, record=record, work=linked)
    if case == "an_outside_record_passes":
        rec = json.loads((record / "precheck.json").read_text(encoding="utf-8"))
        assert code == 0 and rec["p4"]["measured_on"] == str(run) and env["pre_shas"][record]
    else:
        want = "確かめられない" if case.endswith(("unresolvable", "relative")) else "と等しいか、どちら向きにでも包含する"
        assert code == MON.EXIT_REFUSED and want in capsys.readouterr().err
        assert not os.path.lexists(record) and not os.path.lexists(out)          # 記録の場所も --out も作らない
    assert not os.path.lexists(intent) and getattr(git, "pushes", []) == [] and _tip(git) is None


LINKED_LAUNCH = ["record_in_the_own_git_dir", "record_at_the_intent_path", "out_in_the_common_git_dir",
                 "precheck_record_in_the_common_git_dir", "dry_record_in_the_own_git_dir", "common_git_dir_unresolvable",
                 "passes_and_marks_only_this_worktree"]


@pytest.mark.parametrize("case", LINKED_LAUNCH)
def test_the_launcher_in_a_linked_worktree_keeps_off_its_outside_git_dirs(launch_env, case, capsys) -> None:
    """launch は、--out・--record・dry run と commands 2 の記録が、作業木の外の git の管理の場所（作業木固有・共通）と重なれば、
    試みの印も札も作らずに 2（push・monitor とも 0 回）。解決できなければ 2。通る場合の試みの印は作業木固有の管理の場所に
    できるので、同じ clone の別の作業木からの呼び出しは 9 ではなく、正本の札を見て 6（push しない。再挑戦しないのは運用）。"""
    env = launch_env
    linked, own, common = _linked(env)
    ctx = _ctx(env, linked)
    dry = _dry(env, work=linked, ctx=ctx)                              # commands 2 と dry run（作業木の外の走らせる場所）
    git = AnswerGit(linked, "--git-common-dir", None) if case == "common_git_dir_unresolvable" else Counting(linked)
    kw, intent = {"git": git, "work": linked, "ctx": ctx}, own / MON.LAUNCH_INTENT_NAME
    if case == "record_in_the_own_git_dir":
        kw["record"] = str(own / "rec")
    elif case == "record_at_the_intent_path":
        kw["record"] = str(intent)
    elif case == "out_in_the_common_git_dir":
        kw["out"] = common / "out_in_git"
    elif case == "precheck_record_in_the_common_git_dir":
        kw["pre"] = common / "pre_in_git"
    elif case == "dry_record_in_the_own_git_dir":
        dry = own / "dry_in_git"
    capsys.readouterr()
    code = _launch(env, dry, **kw)
    if case == "passes_and_marks_only_this_worktree":
        assert code == 0 and len(env["calls"]) == 1 and git.pushes == [S3.LAUNCH_REF]
        assert intent.is_file() and not _intent(env["work"]).exists()   # 印は作業木固有（主の作業木の管理の場所にはない）
        other = Counting(env["work"])
        assert _launch(env, _dry(env, "dry_main"), git=other, record="rec_main") == MON.EXIT_LAUNCH_NOT_TAKEN
        assert getattr(other, "pushes", []) == [] and len(env["calls"]) == 1
        return
    want = "確かめられない" if case == "common_git_dir_unresolvable" else "と等しいか、どちら向きにでも包含する"
    assert code == MON.EXIT_REFUSED and want in capsys.readouterr().err
    assert getattr(git, "pushes", []) == [] and env["calls"] == [] and _tip(git) is None
    assert not any(os.path.lexists(p) for p in (intent, own / "rec", common / "out_in_git"))


def test_the_launcher_takes_the_marker_after_every_check_and_starts_the_monitor_once(launch_env) -> None:
    env = launch_env
    dry = _dry(env)
    assert _launch(env, dry) == 0
    git = env["git"]
    assert len(env["calls"]) == 1 and git.pushes == [S3.LAUNCH_REF]
    ticket = env["calls"][0]["ticket"]
    assert ticket.ref == S3.LAUNCH_REF and ticket.commit == _tip(git)
    assert ticket.marker == _marker_bytes(git, ticket.commit)          # 札のバイトを monitor に渡す
    assert "--no-execute" not in env["calls"][0]["argv"]
    head = H._git(env["work"], "rev-parse", "HEAD")
    approval_sha = _sha(env["work"] / APPROVAL_REL)
    assert S3.launch_problems(git, head, approval_sha, MONITOR_SHA, DIGEST, ticket.token) == []
    marker = json.loads(ticket.marker)
    assert ticket.token not in json.dumps(marker)                      # 元の値は札に書かない
    assert marker["dry_run_external_sha256"] == _sha(dry / "external.json")
    assert marker["precheck_sha256"] == _sha(env["pre"] / "precheck.json")
    assert set(marker["p4"]) == {"commands2", "commands3b"} and marker["p4"]["commands3b"]["budget_bytes"] == 3 * 10 ** 9
    assert marker["git_config"] == S3.GIT_SAFE_VALUES and _intent(env["work"]).exists()
    assert _launch(env, _dry(env, "dry2"), record="rec2") == MON.EXIT_LAUNCH_ATTEMPTED    # 同じ clone の再試行
    assert len(env["calls"]) == 1 and git.pushes == [S3.LAUNCH_REF]                       # push もしない


REFUSALS = ["no_precheck", "precheck_other_out", "precheck_after_dry", "precheck_tampered_p4", "precheck_other_head",
            "precheck_changed_within_limits", "precheck_other_measured_on", "precheck_sha_missing",
            "precheck_sha_mismatch", "no_dry_run", "dry_with_execute", "dry_touched_marker", "dry_other_head", "dry_tool_failed",
            "dry_stdout_category", "dry_stopped_processes", "dry_no_started_at", "dry_monitor_not_clean",
            "dry_leftover", "dry_monitor_exit", "dry_same_out", "dry_sha_mismatch", "record_exists", "out_not_empty",
            "other_step", "preflight", "p4_free", "p4_budget", "run_dir_mode", "out_via_symlink", "overlap",
            "approval_invalid", "canonical", "head_not_published", "git_config", "old_state"]


PRECHECK_REASONS = {"precheck_changed_within_limits": "commands 2 の記録の SHA-256 が、作成の直後に保存した値と違う",
                    "precheck_other_measured_on": "commands 2 の P4 を計った場所が、--out の親と違う",
                    "precheck_sha_missing": "：引数",
                    "precheck_sha_mismatch": "commands 2 の記録の SHA-256 が、作成の直後に保存した値と違う"}


def _rewrite_precheck(env: dict, **p4_change) -> dict:
    """保存した commands 2 の記録の P4 だけを書き換える（記録の後の変更）。書き換えた後の P4 を返す。"""
    path = env["pre"] / "precheck.json"
    rec = json.loads(path.read_text(encoding="utf-8"))
    rec["p4"] = rec["p4"] | p4_change
    path.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    return rec["p4"]


@pytest.mark.parametrize("why", REFUSALS)
def test_a_refusal_before_the_marker_pushes_nothing_and_starts_nothing(launch_env, why, capsys) -> None:
    env, kw = launch_env, {}
    work, run = env["work"], env["run"]
    dry_change = {"dry_with_execute": {"command": MON.tool_command(work, "capacity2", run / "x", None, True)},
                  "dry_touched_marker": {"launch": {"ref": S3.LAUNCH_REF}}, "dry_other_head": {"repo_head": "0" * 40},
                  "dry_tool_failed": {"exit_code": 3}, "dry_stdout_category": {"tool_stdout_category": "empty"},
                  "dry_stopped_processes": {"stopped_processes": 1}, "dry_no_started_at": {"started_at": None},
                  "dry_leftover": {"leftover_after_exit": 1},
                  "dry_same_out": {"command": MON.tool_command(work, "capacity2", run / "out", None, False)}}
    dry = None
    if why not in ("no_dry_run", "precheck_after_dry"):
        dry = _dry(env, monitor_exit_clean=why != "dry_monitor_not_clean", precheck=why != "no_precheck",
                   **dry_change.get(why, {}))
    if why == "precheck_after_dry":                                     # commands 2 が dry run より後
        dry = _dry(env, precheck=False)
        env["pre"] = _precheck(env)[1]
    elif why == "precheck_other_out":
        env["pre"] = _precheck(env, out=run / "other_out")[1]
    elif why == "precheck_tampered_p4":
        path = env["pre"] / "precheck.json"
        rec = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps(rec | {"p4": rec["p4"] | {"free_bytes": 1, "budget_bytes": 1}}), encoding="utf-8")
    elif why == "precheck_other_head":                                  # commands 2 の後に main が進んだ（記録の commit）
        H._commit(work, {f"{S3.ATTEMPTS_REL}/note.json": "{}\n"}, "record after commands 2")
        dry = _dry(env, "dry_h", precheck=False)
    elif why == "precheck_changed_within_limits":                       # 基準を満たしたままの書き換え（保存した値は作成の直後）
        assert S3.p4_problems(_rewrite_precheck(env, free_bytes=3_100_000_000, budget_bytes=3_100_000_000)) == []
    elif why == "precheck_other_measured_on":                           # 計った場所だけが違う（比べる SHA-256 も書き換え後）
        assert S3.p4_problems(_rewrite_precheck(env, measured_on=str(env["repo"]["tmp"]))) == []
        env["pre_shas"][env["pre"]] = _sha(env["pre"] / "precheck.json")
    elif why == "precheck_sha_missing":
        kw["pre_sha"] = OMIT                                            # 比較値の欠落
    elif why == "precheck_sha_mismatch":
        kw["pre_sha"] = "0" * 64
    elif why == "dry_monitor_exit":
        kw["dry_exit"] = 3                                  # 道具は 0 でも監督は 3
    elif why == "dry_sha_mismatch":
        kw["dry_sha"] = "0" * 64                            # 直後に保存した値と違う（差し替え）
    elif why == "record_exists":
        (run / "rec").mkdir()
    elif why == "out_not_empty":
        (run / "out").mkdir()
        (run / "out" / "x").write_text("x")
    elif why == "other_step":
        kw["step"] = "smoke"
    elif why == "preflight":
        kw["check"] = lambda limits, out, record, cgroup: "memory_below_total_limit"
    elif why == "p4_free":
        kw["free"] = 1_500_000_000
    elif why == "p4_budget":
        kw["w"] = 1_000_000_000                              # 3,000,000,000 − 1,000,000,000 ＜ 2,680,000,000
    elif why == "run_dir_mode":
        os.chmod(run, 0o755)
    elif why == "out_via_symlink":
        (env["repo"]["tmp"] / "runlink").symlink_to(run)
        kw["out"] = env["repo"]["tmp"] / "runlink" / "out"
    elif why == "overlap":
        kw["out"] = dry / "o"
    elif why == "approval_invalid":
        bad = H.EXCEPTION | {"decision": "https://github.com/ushinonaruki/obsidian-vault/commit/" + "b" * 40}
        H._commit_approval(env["repo"], "capacity2", H._approval(env["repo"], "capacity2") | {"capacity_exception": bad})
        dry = _dry(env, "dry_b")
    elif why == "canonical":
        calls_to_canonical = []

        def wrong_origin(git):
            calls_to_canonical.append(1)
            raise S3.AttemptRefused("origin の取得先か送り先が正本でない")
        kw["ctx"] = _ctx(env, canonical=wrong_origin)
    elif why == "head_not_published":
        H._git(work, "commit", "--quiet", "--allow-empty", "-m", "local only")
        dry = _dry(env, "dry_c")
    elif why == "git_config":
        class Unsafe(Counting):
            def maintenance_values(self):
                return {"gc.auto": None, "maintenance.auto": "false", "core.fsmonitor": "false"}
        kw["git"] = Unsafe(work)
    elif why == "old_state":
        kw["ctx"] = _ctx(env, old_capacity=S3.old_capacity_problems)    # この一時の正本に R2 がない
    git = kw.get("git") or env.setdefault("git", Counting(work))
    kw["git"] = git
    capsys.readouterr()
    assert _launch(env, dry, **kw) == MON.EXIT_REFUSED
    assert getattr(git, "pushes", []) == [] and env["calls"] == [] and _tip(git) is None
    assert not _intent(work).exists()                                  # 一回性を消費しない
    if why == "canonical":
        assert calls_to_canonical == [1]                               # 正本の照合まで届いて、その理由で止まった
    if why in PRECHECK_REASONS:                                        # その理由で止まった
        assert PRECHECK_REASONS[why] in capsys.readouterr().err


def test_an_existing_marker_is_not_taken_and_nothing_is_pushed(launch_env) -> None:
    env = launch_env
    dry = _dry(env)
    other = S3.Git(env["work"])                                        # 先に誰かが取った（取り合いに負けた・残った札）
    head = H._git(env["work"], "rev-parse", "HEAD")
    c = other.commit_files({"launch.json": G._json_bytes(_payload(head, _sha(env["work"] / APPROVAL_REL)))}, head, "x")
    assert other.push_create(c, S3.LAUNCH_REF) == "created"
    assert _launch(env, dry) == MON.EXIT_LAUNCH_NOT_TAKEN
    assert getattr(env["git"], "pushes", []) == [] and env["calls"] == []   # 札があるのを見て push しない
    assert _tip(other) == c                                            # 勝った側の札は変わらない


def test_an_up_to_date_push_is_not_taken_as_created(launch_env) -> None:
    class SameCommit(Counting):            # 札を作る直前に、同じ commit が正本にもうある（変化なし）
        def commit_files(self, files, parent, message, **kw):
            commit = super().commit_files(files, parent, message, **kw)
            assert S3.Git.push_create(self, commit, S3.LAUNCH_REF) == "created"
            return commit

    env = launch_env
    assert _launch(env, _dry(env), git=SameCommit(env["work"])) == MON.EXIT_LAUNCH_NOT_TAKEN
    assert env["calls"] == []


@pytest.mark.parametrize("fault", ["lost", "phantom", "crash", "monitor_refused"])
def test_after_the_marker_nothing_is_retried(launch_env, fault) -> None:
    """札の取得の成否不明・先端の不一致は 7（案Ⅰで終える）、起動の後の途切れは例外、monitor は起動したが子の study3.py の前に
    拒否したら 8。どれも同じ clone の次の呼び出しは push せずに 9、別の clone は正本の札を見て 6。"""
    class Lost(Counting):
        def push_create(self, commit, ref):
            self.pushes = [*getattr(self, "pushes", []), ref]
            raise subprocess.TimeoutExpired(["git", "push"], 1)

    class Phantom(Counting):
        def push_create(self, commit, ref):
            self.pushes = [*getattr(self, "pushes", []), ref]
            return "created"

    env = launch_env
    git = {"lost": Lost, "phantom": Phantom}.get(fault, Counting)(env["work"])
    if fault in ("lost", "phantom"):
        assert _launch(env, _dry(env), git=git) == MON.EXIT_LAUNCH_UNKNOWN and env["calls"] == []
    elif fault == "crash":
        def crash(ticket):
            raise RuntimeError("途切れた")
        with pytest.raises(RuntimeError):
            _launch(env, _dry(env), git=git, monitor=crash)
    else:
        assert _launch(env, _dry(env), git=git, monitor=lambda ticket: MON.EXIT_REFUSED) == MON.EXIT_LAUNCH_CONSUMED
        assert len(env["calls"]) == 1                                  # monitor は起動済み（子の study3.py の前に拒否）
    pushes, calls = list(git.pushes), len(env["calls"])
    assert _launch(env, _dry(env, "dry2"), git=git, record="rec2") == MON.EXIT_LAUNCH_ATTEMPTED
    assert git.pushes == pushes and len(env["calls"]) == calls
    if fault in ("crash", "monitor_refused"):                          # 別の clone：正本の札を見て取らない
        work2 = env["repo"]["tmp"] / "work2"
        H._git(env["repo"]["tmp"], "clone", "--quiet", str(env["repo"]["origin"]), str(work2))
        local2 = env["repo"]["tmp"] / "local2"
        local2.mkdir()
        other = Counting(work2)
        ctx2 = H._ctx(work2, local=local2)
        dry3 = _dry(env, "dry3", work=work2, ctx=ctx2)
        code = _launch(env, dry3, git=other, record="rec3", work=work2, ctx=ctx2)
        assert code == MON.EXIT_LAUNCH_NOT_TAKEN and getattr(other, "pushes", []) == [] and len(env["calls"]) == calls


@pytest.mark.parametrize("first", ["started", "monitor_refused", "crash", "unknown"])
def test_the_same_arguments_after_an_attempt_end_with_9_before_the_left_record_and_out(launch_env, first,
                                                                                       capsys) -> None:
    """同じ clone で試みの印があれば、先の monitor が作った --record と、子が --out に残した出力があっても、ちょうど同じ引数の
    再呼び出しは 2 ではなく 9。push も monitor の起動も増えず、試みの印は変わらない。"""
    class Phantom(Counting):               # 札の作成の成否が確かめられない（7）：monitor は起動しない
        def push_create(self, commit, ref):
            self.pushes = [*getattr(self, "pushes", []), ref]
            return "created"

    def crash(ticket):
        raise RuntimeError("途切れた")

    env = launch_env
    git = (Phantom if first == "unknown" else Counting)(env["work"])
    monitor = {"monitor_refused": lambda ticket: MON.EXIT_REFUSED, "crash": crash}.get(first)
    dry = _dry(env)
    args = {"git": git, "monitor": monitor}
    if first == "crash":
        with pytest.raises(RuntimeError):
            _launch(env, dry, record_made=True, **args)
    else:
        want = {"started": 0, "monitor_refused": MON.EXIT_LAUNCH_CONSUMED, "unknown": MON.EXIT_LAUNCH_UNKNOWN}[first]
        assert _launch(env, dry, record_made=True, **args) == want
    intent, pushes, calls = _intent(env["work"]).read_bytes(), list(git.pushes), len(env["calls"])
    assert pushes == [S3.LAUNCH_REF]
    record, out = env["run"] / "rec", env["run"] / "out"
    if first != "unknown":                 # monitor が記録の場所を作り、--out に出力が残った：印がなければ、道の確かめだけで 2
        assert calls == 1 and record.is_dir() and any(out.iterdir())
        assert MON.launch_path_problems(env["work"], out, record, dry, env["pre"]) != []
    capsys.readouterr()
    assert _launch(env, dry, **args) == MON.EXIT_LAUNCH_ATTEMPTED                         # ちょうど同じ引数
    assert "既に試みた" in capsys.readouterr().err
    assert git.pushes == pushes and len(env["calls"]) == calls and _intent(env["work"]).read_bytes() == intent


# ---- §7：旧状態と起動の札の両方の照合を有効にした、架空の入力による一連の成功と拒否 --------------------------------------

def _with_old_state(env: dict) -> None:
    """一時の正本の main と手元の attempts に、R1 と R2 を既知のバイトのまま置く（§5 の実際の照合を通すため）。"""
    repo = env["repo"]
    H._commit(env["work"], {S3.OLD_APPROVAL_REL: (ROOT / S3.OLD_APPROVAL_REL).read_bytes(),
                            R2_REL: (ROOT / R2_REL).read_bytes()}, "old records (test)")
    repo["local"].mkdir(exist_ok=True)
    shutil.copyfile(ROOT / R2_REL, repo["local"] / Path(R2_REL).name)      # 承認の記録の後の記録の変更（許される道）


def _real_ctx(env: dict, **kw):
    return _ctx(env, old_capacity=S3.old_capacity_problems, launch_check=S3.launch_problems, **kw)


def test_a_whole_capacity2_run_passes_both_real_checks_and_is_accepted(launch_env) -> None:
    env = launch_env
    _with_old_state(env)
    outcomes = []

    def monitor(ticket):                   # 偽の monitor：札を一度だけ使い、手で作った固定の値で道具の段を走らせる
        assert ticket.consume()
        outcomes.append(S3.run_step("capacity2", H.DECL, H.make_test_fixed(), DIGEST, env["run"] / "out",
                                    _real_ctx(env, launch_token=ticket.token)))
        return 0

    assert _launch(env, _dry(env, ctx=_real_ctx(env)), ctx=_real_ctx(env), monitor=monitor) == 0
    assert [o.status for o in outcomes] == ["completed"]
    acc, _ = H._accept(env["repo"], "capacity2", out="run/out", commit=False)
    assert acc["outcome_class"] == "accepted_completed" and acc["checks"]["C3"] is True
    assert acc["external"]["launch"]["commit"] == _tip(env["git"]) and acc["amendment_sha256"] == S3.AMENDMENT_SHA256


@pytest.mark.parametrize("mismatch", ["other_token", "other_head", "missing_r2"])
def test_a_whole_run_with_a_mismatch_is_refused(launch_env, mismatch) -> None:
    env = launch_env
    _with_old_state(env)
    if mismatch == "missing_r2":                                       # 札の前：旧状態が合わない
        dry = _dry(env, ctx=_real_ctx(env))
        (env["repo"]["local"] / Path(R2_REL).name).unlink()
        assert _launch(env, dry, ctx=_real_ctx(env)) == MON.EXIT_REFUSED
        assert getattr(env["git"], "pushes", []) == [] and env["calls"] == []
        return
    refused = []

    def monitor(ticket):                   # 札の後：道具の側の照合で走らない（消費済み。monitor は起動済み）
        ticket.consume()
        token = "ab" * 32 if mismatch == "other_token" else ticket.token
        if mismatch == "other_head":
            H._commit(env["work"], {"note.txt": "x\n"}, "after the marker")
        try:
            S3.run_step("capacity2", H.DECL, H.make_test_fixed(), DIGEST, env["run"] / "out",
                        _real_ctx(env, launch_token=token))
        except S3.AttemptRefused:
            refused.append(mismatch)
            return MON.EXIT_REFUSED
        return 0

    assert _launch(env, _dry(env, ctx=_real_ctx(env)), ctx=_real_ctx(env), monitor=monitor) == MON.EXIT_LAUNCH_CONSUMED
    assert refused == [mismatch]
    refs = G.Git(env["work"]).remote_refs(S3.CLAIM_REF_PREFIX)
    assert not any(r.startswith(f"{S3.CLAIM_REF_PREFIX}/capacity2/") for r in refs)


def test_the_dry_run_check_judges_and_hashes_the_same_bytes(mini) -> None:
    env = {"work": mini["work"], "run": mini["tmp"], "n": 0}
    kw = {"repo": mini["work"], "step": "capacity2", "head": mini["head"],
          "approval_sha256": _sha(mini["work"] / APPROVAL_REL), "monitor_sha256": MONITOR_SHA,
          "fixed_sha256": _sha(mini["work"] / MON.FIXED), "monitor_exit": 0, "launch_out": mini["tmp"] / "out"}

    def check(d: Path, **change) -> list[str]:
        problems, sha, _ext = MON.dry_run_problems(d, **(kw | {"expected_sha256": _sha(d / "external.json")} | change))
        assert sha is None or sha == _sha(d / "external.json")
        return problems

    assert check(_dry(env, precheck=False)) == []
    assert MON.dry_run_problems(mini["tmp"] / "none", **kw, expected_sha256="0" * 64)[0] == \
        ["dry run の記録の場所か external.json が、実のディレクトリと通常のファイルでない・読めない"]
    d = _dry(env, "d1", precheck=False)
    assert check(d, expected_sha256="0" * 64) == ["dry run の記録の SHA-256 が、直後に保存した値と違う"]
    assert check(_dry(env, "d2", precheck=False, launch={"x": 1})) == ["dry run が起動の札に触れている"]
    assert check(_dry(env, "d3", precheck=False, monitor_sha256="0" * 64)) == \
        ["dry run の HEAD・承認の記録・monitor・固定の設計が今と違う"]
    not_clean = ["dry run の監督の判定が clean でない（監督の終了の値 0・残り 0 でない）"]
    assert check(_dry(env, "d4", precheck=False, monitor_exit_clean=False)) == not_clean
    assert check(_dry(env, "d5", precheck=False), monitor_exit=3) == not_clean
    assert check(_dry(env, "d6", precheck=False, stopped_processes=1)) == not_clean
    assert check(_dry(env, "d7", precheck=False, tool_stdout_category="json_status_completed")) == \
        ["dry run の道具が起動して終了の値 0・決めた出力の区分で終わっていない"]
    link = mini["tmp"] / "d8"
    link.mkdir()
    (link / "external.json").symlink_to(d / "external.json")          # 読む file は symlink でない通常のファイル
    assert MON.dry_run_problems(link, **kw, expected_sha256=_sha(d / "external.json"))[1] is None


# ---- §8：道具の git・OP1 の一時の場所・子の開始時の確かめ・seed の照合の装置番号 -------------------------------------

def test_the_tool_git_stops_automatic_maintenance(mini) -> None:
    assert mini["git"].maintenance_problems() == [] and S3.git_config_of(mini["git"]) == S3.GIT_SAFE_VALUES
    for key, want in S3.GIT_SAFE_VALUES.items():
        res = mini["git"].run("config", "--get", key)
        assert res.returncode == 0 and res.stdout.decode().strip() == want
    assert list(S3.GIT_SAFE_CONFIG) == ["-c", "gc.auto=0", "-c", "maintenance.auto=false", "-c", "core.fsmonitor=false"]

    class Other(S3.Git):                   # 実効の値が決めたものでない（手で置いた答え）
        def run(self, *args, **kw):
            return SimpleNamespace(returncode=0, stdout=b"1\n", stderr=b"")

    class Failing(S3.Git):                 # 取得に失敗した（終了の値が 0 でない）：出力が決めた値でも通さない
        def run(self, *args, **kw):
            return SimpleNamespace(returncode=1, stdout=b"0\n", stderr=b"")

    for git in (Other(mini["work"]), Failing(mini["work"])):
        assert len(git.maintenance_problems()) == 3 and S3.git_config_of(git) is None
    assert S3.git_config_of(G.Git(mini["work"])) is None                # 確かめる口がない git


def _temp_dirs(tmp_path) -> tuple[tuple[str, ...], Path, Path, Path]:
    fake_root = tmp_path / "fake_tmp"
    fake_root.mkdir()
    work, out = tmp_path / "work", tmp_path / "out"
    work.mkdir()
    tmp = tmp_path / "t"
    tmp.mkdir(mode=0o700)
    os.chmod(tmp, 0o700)
    return (str(fake_root),), work, out, tmp


def test_the_contract_runner_checks_paths_before_any_probe(tmp_path, monkeypatch) -> None:
    roots, work, out, tmp = _temp_dirs(tmp_path)
    monkeypatch.setenv("TMPDIR", str(tmp))
    assert RC.temp_isolation_problems(out, work, roots) == ([], tmp)              # 道が合い、子の実効の値も同じ
    assert os.listdir(tmp) == []
    probes = []
    monkeypatch.setattr(RC.subprocess, "run", lambda *a, **k: probes.append(a) or SimpleNamespace(stdout=b""))
    for o in (tmp / "basetemp-run", tmp, tmp / "x" / "y"):                       # --out が一時の場所と同じか、その中
        problems, chosen = RC.temp_isolation_problems(o, work, roots)
        assert any("--out" in p for p in problems) and chosen is None, o
    assert RC.temp_isolation_problems(out, tmp / "repo", roots)[1] is None       # 作業木が一時の場所の中
    inside = Path(roots[0]) / "pytest-of-x" / "t"
    inside.mkdir(parents=True, mode=0o700)
    os.chmod(inside, 0o700)
    (work / "t").mkdir(mode=0o700)
    os.chmod(work / "t", 0o700)
    link = tmp_path / "link"
    link.symlink_to(tmp)
    for value in (roots[0], str(inside), "relative/path", str(work / "t"), str(tmp_path / "missing"), str(link)):
        monkeypatch.setenv("TMPDIR", value)
        problems, chosen = RC.temp_isolation_problems(out, work, roots)
        assert problems and chosen is None, value
    monkeypatch.setenv("TMPDIR", str(tmp))
    (tmp / "x").write_text("x")
    assert RC.temp_isolation_problems(out, work, roots)[0]                       # 空でない
    (tmp / "x").unlink()
    os.chmod(tmp, 0o755)
    assert RC.temp_isolation_problems(out, work, roots)[0]                       # 0700 でない
    monkeypatch.delenv("TMPDIR")
    assert RC.temp_isolation_problems(out, work, roots) == (["TMPDIR が絶対の道で置かれていない"], None)
    assert probes == []                                                          # 不正な場所では一度も試さない


def test_the_contract_runner_refuses_an_out_inside_the_temp_area(repo, monkeypatch) -> None:
    """--out が一時の場所の中（基底と同じ名）なら、試し・集める・札の前に止める（基底の初期化で記録を消さない）。"""
    tmp = repo["tmp"] / "op1_tmp"
    tmp.mkdir(mode=0o700)
    os.chmod(tmp, 0o700)
    monkeypatch.setenv("TMPDIR", str(tmp))
    collected = []
    kw = H._rc_kw(repo, collector=lambda root, paths, env, sealed: collected.append(1) or [])
    kw.pop("temp_check")                                                         # 本物の道の判断
    assert RC.main(H._rc_args(repo, tmp / "basetemp-run"), **kw) == RC.EXIT_REFUSED
    assert collected == [] and os.listdir(tmp) == []
    assert S3.contract_ref("study3_seeds", H.RUN_GO) not in G.Git(repo["work"]).remote_refs(S3.CLAIM_REF_PREFIX)


def test_the_actual_children_get_the_temp_area_and_the_guard_explicitly(repo) -> None:
    seen = {}

    def collector(root, paths, env, sealed):
        seen["collect"] = env
        return H._fake_collect(sorted(RC.EXPECTED_NAMES))(root, paths, env, sealed)

    def runner(root, paths, env, sealed):
        seen["run"] = env
        return H._fake_run(sorted(RC.EXPECTED_NAMES))(root, paths, env, sealed)

    kw = H._rc_kw(repo, runner=runner, collector=collector)
    tmp = repo["rc_tmp"]
    assert RC.main(H._rc_args(repo, repo["tmp"] / "c"), **kw) == RC.EXIT_ALL_PASSED
    for phase in ("collect", "run"):
        env = seen[phase]
        base, status = RC.guard_paths(tmp, phase)
        assert env[RC.ENV_NAME] == RC.ENV_VALUE and env["TMPDIR"] == env["PYTEST_DEBUG_TEMPROOT"] == str(tmp)
        assert env["PYTEST_ADDOPTS"] == f"--basetemp={base}"
        assert json.loads(env[RC.GUARD_ENV]) == {"tmpdir": str(tmp), "basetemp": str(base), "status": str(status),
                                                 "phase": phase}
    summary = json.loads((repo["tmp"] / "c" / "public_summary.json").read_text(encoding="utf-8"))
    assert summary["git_config"] == S3.GIT_SAFE_VALUES and summary["child_temp"]["tmpdir"] == str(tmp)


@pytest.mark.parametrize("when", ["collect_guard_missing", "collect_guard_failed", "collect_base_used",
                                  "run_guard_missing", "run_base_used"])
def test_the_contract_runner_needs_the_guard_of_each_actual_child(repo, when) -> None:
    """実際の子の開始時の確かめの成否がない・偽、または基底が使う前からあるなら、集める段では札の前に止め、走らせる段では完全で
    ない（封印した出力は読まない）。"""
    names = sorted(RC.EXPECTED_NAMES)
    ran = []

    def collector(root, paths, env, sealed):
        spec = json.loads(env[RC.GUARD_ENV])
        if when == "collect_guard_failed":
            Path(spec["status"]).write_text(json.dumps({"ok": False, "phase": "collect"}), encoding="utf-8")
        elif when != "collect_guard_missing":
            H._guard_ok(env)
        if when == "run_base_used":
            Path(spec["tmpdir"], "basetemp-run").mkdir()
        return list(names)

    def runner(root, paths, env, sealed):
        ran.append(1)
        if when != "run_guard_missing":
            H._guard_ok(env)
        return {"returncode": 0, "junit_problem": None, "results": [[n, "passed"] for n in names]}

    kw = H._rc_kw(repo, runner=runner, collector=collector)
    if when == "collect_base_used":
        (repo["rc_tmp"] / "basetemp-collect").mkdir()
    code = RC.main(H._rc_args(repo, repo["tmp"] / f"c-{when}"), **kw)
    refs = G.Git(repo["work"]).remote_refs(f"{S3.CLAIM_REF_PREFIX}/contract")
    if when.startswith("collect"):
        assert code == RC.EXIT_REFUSED and ran == [] and S3.contract_ref("study3_seeds", H.RUN_GO) not in refs
    else:
        assert code == RC.EXIT_INCOMPLETE and ran == ([] if when == "run_base_used" else [1])


def test_the_default_pytest_areas_are_listed_by_name(tmp_path) -> None:
    base = tmp_path / "base"
    base.mkdir()
    roots = (str(base), str(tmp_path / "none"))
    user = getpass.getuser()
    first = RC.default_pytest_areas(roots)
    assert first == {str(base / f"pytest-of-{user}"): None, str(tmp_path / "none" / f"pytest-of-{user}"): None}
    (base / f"pytest-of-{user}" / "pytest-0").mkdir(parents=True)
    assert RC.default_pytest_areas(roots) != first


@pytest.mark.parametrize("when", ["area_after_collect", "tmpdir_after_collect", "area_after_run", "tmpdir_after_run"])
def test_the_contract_runner_stops_or_marks_incomplete_when_the_temp_area_changes(repo, when) -> None:
    ran = []
    states = iter([{"a": []}, {"a": ["pytest-1"] if when == "area_after_collect" else []},
                   {"a": []}, {"a": ["pytest-9"] if when == "area_after_run" else []}])

    def collector(root, paths, env, sealed):
        H._guard_ok(env)
        if when == "tmpdir_after_collect":
            os.chmod(env["TMPDIR"], 0o755)
        return sorted(RC.EXPECTED_NAMES)

    def runner(root, paths, env, sealed):
        ran.append(1)
        H._guard_ok(env)
        if when == "tmpdir_after_run":
            os.chmod(env["TMPDIR"], 0o755)
        return {"returncode": 0, "junit_problem": None, "results": [[n, "passed"] for n in sorted(RC.EXPECTED_NAMES)]}

    kw = H._rc_kw(repo, runner=runner, collector=collector) | {"default_areas": lambda: next(states)}
    tmp = repo["rc_tmp"]
    code = RC.main(H._rc_args(repo, repo["tmp"] / f"c-{when}"), **kw)
    refs = G.Git(repo["work"]).remote_refs(f"{S3.CLAIM_REF_PREFIX}/contract")
    os.chmod(tmp, 0o700)
    if when.endswith("after_collect"):                                # 札を作らずに止める
        assert code == RC.EXIT_REFUSED and ran == [] and S3.contract_ref("study3_seeds", H.RUN_GO) not in refs
    else:                                                             # 走らせた後：完全でない
        assert code == RC.EXIT_INCOMPLETE and ran == [1]


def test_the_contract_runner_refuses_a_git_without_stopped_maintenance(repo) -> None:
    class Unsafe(S3.Git):
        def maintenance_values(self):
            return {"gc.auto": "1", "maintenance.auto": "false", "core.fsmonitor": "false"}

    kw = H._rc_kw(repo, git=Unsafe(repo["work"]))
    assert RC.main(H._rc_args(repo, repo["tmp"] / "c-git"), **kw) == RC.EXIT_REFUSED
    assert not (repo["tmp"] / "c-git").exists()                                  # 最初の fetch の前に止まる


@pytest.mark.parametrize("case", ["ok", "no_guard", "tmpdir_differs", "base_exists", "base_outside", "base_differs",
                                  "debug_root_differs", "status_exists"])
def test_the_child_guard_checks_its_own_temp_area_before_collecting(tmp_path, monkeypatch, case) -> None:
    """子の開始時の確かめ（tests/integration/conftest.py）を、子と同じ関数で呼ぶ。成否だけを書き、合わなければ 97 で止まる。"""
    tmp = tmp_path / "t"
    tmp.mkdir(mode=0o700)
    base, status = tmp / "basetemp-run", tmp / "temp-guard-run.json"
    spec = {"tmpdir": str(tmp), "basetemp": str(base), "status": str(status), "phase": "run"}
    given = str(base)
    monkeypatch.setattr(tempfile, "tempdir", None)                     # この process の一時の場所は、終わりに戻る
    monkeypatch.setenv("TMPDIR", str(tmp))
    monkeypatch.setenv("PYTEST_DEBUG_TEMPROOT", str(tmp))
    monkeypatch.setenv(GUARD.GUARD_ENV, json.dumps(spec))
    if case == "no_guard":
        monkeypatch.delenv(GUARD.GUARD_ENV)
    elif case == "tmpdir_differs":
        other = tmp_path / "other"
        other.mkdir()
        monkeypatch.setenv("TMPDIR", str(other))
    elif case == "base_exists":
        base.mkdir()
    elif case == "base_outside":
        given = str(tmp_path / "elsewhere")
        monkeypatch.setenv(GUARD.GUARD_ENV, json.dumps(spec | {"basetemp": given}))
    elif case == "base_differs":
        given = str(tmp / "basetemp-other")
    elif case == "debug_root_differs":
        monkeypatch.setenv("PYTEST_DEBUG_TEMPROOT", str(tmp_path))
    elif case == "status_exists":
        status.write_text(json.dumps({"ok": True, "phase": "run"}), encoding="utf-8")
    config = SimpleNamespace(getoption=lambda name: given if name == "basetemp" else None)
    if case in ("ok", "no_guard"):
        assert GUARD.pytest_configure(config) is None
        assert (json.loads(status.read_text(encoding="utf-8")) == {"ok": True, "phase": "run"}) if case == "ok" \
            else not status.exists()
        return
    with pytest.raises(pytest.exit.Exception) as stopped:
        GUARD.pytest_configure(config)
    assert stopped.value.returncode == GUARD.GUARD_EXIT == 97
    if case != "status_exists":
        assert json.loads(status.read_text(encoding="utf-8")) == {"ok": False, "phase": "run"}


def test_the_seed_recheck_compares_devices_with_the_containing_allowed_root(tmp_path, monkeypatch) -> None:
    docs = tmp_path / "docs"
    (docs / "sub").mkdir(parents=True)
    (docs / "sub" / "a.md").write_text("39203\n")
    assert SR._root_of(docs / "sub", [tmp_path, docs]) == docs
    assert SR._root_of(tmp_path / "x", [docs]) is None
    ok = SR.scan(39201, 39206, [docs / "sub"], [], [], [docs])
    assert ok["counts"]["files_read"] == 1
    real_lstat = os.lstat

    def other_device(path, *a, **kw):
        st = real_lstat(path, *a, **kw)
        if Path(path) == docs / "sub":
            return os.stat_result((st.st_mode, st.st_ino, st.st_dev + 1, st.st_nlink, st.st_uid, st.st_gid,
                                   st.st_size, int(st.st_atime), int(st.st_mtime), int(st.st_ctime)))
        return st

    monkeypatch.setattr(SR.os, "lstat", other_device)
    rec = SR.scan(39201, 39206, [docs / "sub"], [], [], [docs])
    assert rec["result"] == "stopped" and rec["counts"]["files_read"] == 0
