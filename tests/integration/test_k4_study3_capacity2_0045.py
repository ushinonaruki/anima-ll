"""実験 0045 ③ の容量の試験に限る変更（#233 v0.3。capacity2）の契約テスト（seed を使わない。脳を作らない）。

- 旧段：実運用の入口（study3.py・monitor の計測・accept）で、R2 の有無に依らず永久に拒否
- §4 の seed の規則：手で作った固定の設計の値だけで、六つの範囲の上端の最大の次の 8 個を一組だけ。avoided の読み、重なりでは
  走らず次の組を探さない（実物の固定の設計から capacity2 の組を算出しない。test_k4_study3_0045.py の守りを共有する）
- §5 の旧状態の照合：R2 が main の木と作業木のそれぞれでちょうど 1 件（欠落・余分・別の版・一覧を取れない・symlink・正本の旧段の
  札・R1 と F2 の不一致は拒否）
- §6 の結び付け：capacity_exception の三つの SHA-256・本人の決定・変更文書の受理・見積もりの版を確定の値と照らす、受理の記録の
  amendment_sha256、記録する launch は決めた欄だけ
- §7 の起動の札：道具・monitor・受理の C3 が同じ照合（launch_marker_problems）を使う。起動側（monitor_0045.py launch）は、札の前に
  commands 2（道具の照合）・dry run の監督の判定・commands 3b（正本・走らせる場所・P4）を確かめ、どの前提の不成立でも push と
  monitor の起動が 0 回。既にある札・同じ commit は 6、成否不明・先端の不一致は 7、札の後の monitor の拒否は 8、同じ clone の
  二度目は 9（push しない）。札は一度だけ使え、別の token・使用済みは監督の前に拒否。旧状態と起動の札の両方の照合を有効にした、
  架空の入力による一連の成功と、不一致の拒否
- §8：道具の git の実効の値（取得の失敗を含む）、OP1 の子の pytest の一時の場所（道の判断の後だけ試す・実際の子への明示・前後の
  比べ）、seed の照合の装置番号の基準

一時の bare の git を origin にする（作業木に触れない commit で札を置く）。実物の記録は、R1・R2・F1〜F3・変更文書のバイトを
写して SHA-256 を照らすだけ（中身を表示しない）。本物の study3.py の本実行・monitor の監督は起動しない（偽の monitor と、手で作った
固定の値の run_step だけ）。
"""

from __future__ import annotations

import getpass
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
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
    return {"experiment": S3.EXPERIMENT, "step": "capacity2", "prereg_sha256": DIGEST,
            "amendment_sha256": S3.AMENDMENT_SHA256, "approval_sha256": approval_sha, "monitor_sha256": monitor_sha,
            "repo_head": head, "token_sha256": S3.token_sha256(token), "created_at": "t",
            "dry_run_external_sha256": "0" * 64, "p4": {"free_bytes": 1}, "git_config": dict(S3.GIT_SAFE_VALUES)} | change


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
    assert "amendment_sha256" in S3.EXTERNAL_KEYS
    assert "tests/integration/test_k4_study3_capacity2_0045.py" in S3.CONTRACT_SUITE


def test_the_old_step_is_refused_at_every_real_entry(tmp_path, capsys) -> None:
    """R2 の有無に依らず、study3.py・monitor の計測（dry run を含む）・accept の口で旧段を扱わない（何も読まず書かない）。"""
    assert S3.main(["--step", "capacity", "--out", str(tmp_path / "a")]) == S3.EXIT_REFUSED
    assert S3.main(["--step", "capacity", "--execute", "--out", str(tmp_path / "b")]) == S3.EXIT_REFUSED
    run_argv = ["--repo", str(tmp_path), "--step", "capacity", "--approval", f"{S3.APPROVALS_REL}/study3_capacity.json",
                "--out", str(tmp_path / "o"), "--record", str(tmp_path / "r")]
    assert MON.run(run_argv) == MON.EXIT_REFUSED and MON.run([*run_argv, "--no-execute"]) == MON.EXIT_REFUSED
    accept_argv = ["accept", "--repo", str(tmp_path), "--step", "capacity", "--record", str(tmp_path / "r"),
                   "--out", str(tmp_path / "o"), "--monitor-exit", "0", "--monitor-stdout", str(tmp_path / "x"),
                   "--monitor-stderr", str(tmp_path / "y"), "--dest", str(tmp_path / "d")]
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
    for broken in (None, launch | {"verified": False}, launch | {"commit": "0" * 40},
                   launch | {"token_sha256": "0" * 64}, launch | {"ref": f"{S3.CLAIM_REF_PREFIX}/launch/{'0' * 64}"},
                   launch | {"token": TOKEN}):                                # 決めた欄でないもの（元の値など）
        acc, _ = H._accept(repo, "capacity2", commit=False, launch=broken)
        assert acc["outcome_class"] == "not_accepted" and acc["checks"]["C3"] is False
        if isinstance(broken, dict):
            assert set(acc["external"]["launch"]) == S3.LAUNCH_RECORD_KEYS    # 写すのは決めた欄だけ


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
    ext = {"approval_sha256": approval_sha,
           "launch": {"ref": S3.LAUNCH_REF, "commit": tip, "verified": True, "token_sha256": S3.token_sha256(TOKEN)}}
    assert MON._launch_ok(S3, mini["git"], ext, mini["head"], {"monitor_sha256": MONITOR_SHA}, DIGEST) is False


def test_the_acceptance_check_uses_the_same_marker_check(mini) -> None:
    tip = _marker(mini)
    approval_sha = _sha(mini["work"] / APPROVAL_REL)
    launch = {"ref": S3.LAUNCH_REF, "commit": tip, "verified": True, "token_sha256": S3.token_sha256(TOKEN)}
    ok = {"approval_sha256": approval_sha, "launch": launch}
    approval = {"monitor_sha256": MONITOR_SHA}
    assert MON._launch_ok(S3, mini["git"], ok, mini["head"], approval, DIGEST) is True
    for ext, appr in (({**ok, "launch": launch | {"extra": 1}}, approval),
                      ({**ok, "launch": launch | {"token_sha256": S3.token_sha256("ab" * 32)}}, approval),
                      ({**ok, "approval_sha256": "0" * 64}, approval), (ok, {"monitor_sha256": "0" * 64})):
        assert MON._launch_ok(S3, mini["git"], ext, mini["head"], appr, DIGEST) is False


# ---- §7：monitor の起動の前（一度だけ使える札・別の token） ------------------------------------------------------------

def _run_argv(m: dict, record: str, *extra: str) -> list[str]:
    return ["--repo", str(m["work"]), "--step", "capacity2", "--approval", APPROVAL_REL, "--out", str(m["tmp"] / "out"),
            "--record", str(m["tmp"] / record), *extra]


def test_the_monitor_does_not_start_capacity2_directly_or_a_dry_run_with_a_ticket(mini) -> None:
    assert MON.run(_run_argv(mini, "r1"), tool=S3, git=mini["git"]) == MON.EXIT_REFUSED
    ticket = MON.Ticket(S3.LAUNCH_REF, "0" * 40, TOKEN)
    assert MON.run(_run_argv(mini, "r2", "--no-execute"), ticket=ticket, tool=S3, git=mini["git"]) == MON.EXIT_REFUSED
    assert not (mini["tmp"] / "r1").exists() and not (mini["tmp"] / "r2").exists() and _tip(mini["git"]) is None


@pytest.mark.parametrize("case", ["other_commit", "other_token", "used_ticket", "other_ref"])
def test_the_monitor_checks_the_ticket_before_supervising(mini, case) -> None:
    """札の先端・token・使用済み・ref のどれかが合わなければ、監督（study3.py の起動）の前に拒否し、記録に残す。"""
    tip = _marker(mini)
    ticket = MON.Ticket(S3.LAUNCH_REF, tip, TOKEN)
    if case == "other_commit":
        ticket = MON.Ticket(S3.LAUNCH_REF, "0" * 40, TOKEN)
    elif case == "other_token":
        ticket = MON.Ticket(S3.LAUNCH_REF, tip, "ab" * 32)
    elif case == "used_ticket":
        assert ticket.consume() is True and ticket.consume() is False
    else:
        ticket = MON.Ticket(f"{S3.CLAIM_REF_PREFIX}/launch/{'0' * 64}", tip, TOKEN)
    assert MON.run(_run_argv(mini, "r"), ticket=ticket, tool=S3, git=mini["git"]) == MON.EXIT_REFUSED
    ext = json.loads((mini["tmp"] / "r" / "external.json").read_text(encoding="utf-8"))
    assert ext["started"] is False and ext["refused"] == "launch_ticket_unverified"
    assert set(ext["launch"]) == S3.LAUNCH_RECORD_KEYS and ext["launch"]["verified"] is False
    assert TOKEN not in json.dumps(ext) and "ab" * 32 not in json.dumps(ext)


def test_a_ticket_can_be_used_only_once() -> None:
    ticket = MON.Ticket(S3.LAUNCH_REF, "0" * 40, TOKEN)
    assert [ticket.consume(), ticket.consume(), ticket.consume()] == [True, False, False]


# ---- §7：起動側（monitor_0045.py launch）。札の前の確かめと、札の後 ---------------------------------------------------

class Counting(S3.Git):
    """push の回数を数える git（札の前の拒否で push が 0 回であることを確かめる）。"""

    def push_create(self, commit, ref):
        self.pushes = [*getattr(self, "pushes", []), ref]
        return super().push_create(commit, ref)


def _dry(env: dict, name: str = "dry", *, monitor_exit_clean: bool = True, **change) -> Path:
    """直前の dry run の monitor の記録（external.json の決めた欄だけを手で置いたもの）。"""
    work, d = env["work"], env["run"] / name
    d.mkdir()
    dry_out = env["run"] / f"{name}_out"
    ext = {"step": "capacity2", "command": MON.tool_command(work, "capacity2", dry_out, None, False),
           "started": True, "refused": None, "exit_code": 0, "tool_stderr_category": "empty",
           "monitor_verdict": {"clean": monitor_exit_clean, "problems": [] if monitor_exit_clean else ["limit_wall"]},
           "stopped_by_monitor": None, "leftover_after_exit": 0, "remaining_after_stop": 0,
           "remaining_after_leftover_stop": 0, "unreadable_at_stop": 0, "child_stopped": True, "identity_unknown": False,
           "repo_head": H._git(work, "rev-parse", "HEAD"), "approval_sha256": _sha(work / APPROVAL_REL),
           "monitor_sha256": MONITOR_SHA, "fixed_sha256": _sha(work / MON.FIXED), "launch": None} | change
    (d / "external.json").write_text(json.dumps(ext, ensure_ascii=False), encoding="utf-8")
    return d


@pytest.fixture
def launch_env(repo) -> dict:
    """capacity2 の承認の記録を置いた一時の正本と、0700 の走らせる場所（--out・--record・dry run の記録の親）。"""
    H._commit_approval(repo, "capacity2", H._approval(repo, "capacity2"))
    run = repo["tmp"] / "run"
    run.mkdir(mode=0o700)
    os.chmod(run, 0o700)
    return {"repo": repo, "work": repo["work"], "run": run, "calls": []}


def _launch(env: dict, dry: Path | None, *, git=None, ctx=None, record: str = "rec", out: Path | None = None,
            step: str = "capacity2", monitor=None, check=None, free: int = 3_000_000_000, w: int = 0,
            dry_exit: int = 0, work: Path | None = None) -> int:
    work = work or env["work"]
    git = git or env.setdefault("git", Counting(work))

    def run_monitor(argv, *, ticket, tool, git):
        env["calls"].append({"argv": argv, "ticket": ticket})
        return 0 if monitor is None else monitor(ticket)

    argv = ["--repo", str(work), "--step", step, "--approval", f"{S3.APPROVALS_REL}/study3_{step}.json",
            "--out", str(out or env["run"] / "out"), "--record", str(env["run"] / record),
            "--dry-run-record", str(dry or env["run"] / "no-dry"), "--dry-run-monitor-exit", str(dry_exit),
            "--w-remaining", str(w)]
    return MON.launch(argv, tool=S3, git=git, cgroup={}, run_monitor=run_monitor,
                      check=check or (lambda limits, out_, record_, cgroup: None),
                      context=ctx or H._ctx(work, local=env["repo"]["local"]), free_bytes=lambda path: free,
                      fixed=H.make_test_fixed())


def _intent(work: Path) -> Path:
    return work / ".git" / MON.LAUNCH_INTENT_NAME


def test_the_launcher_takes_the_marker_after_every_check_and_starts_the_monitor_once(launch_env) -> None:
    env = launch_env
    assert _launch(env, _dry(env)) == 0
    git = env["git"]
    assert len(env["calls"]) == 1 and git.pushes == [S3.LAUNCH_REF]
    ticket = env["calls"][0]["ticket"]
    assert ticket.ref == S3.LAUNCH_REF and ticket.commit == _tip(git)
    assert "--no-execute" not in env["calls"][0]["argv"]
    head = H._git(env["work"], "rev-parse", "HEAD")
    approval_sha = _sha(env["work"] / APPROVAL_REL)
    assert S3.launch_problems(git, head, approval_sha, MONITOR_SHA, DIGEST, ticket.token) == []
    marker = S3._blob_json(git, ticket.commit, "launch.json")
    assert ticket.token not in json.dumps(marker)                    # 元の値は札に書かない
    assert marker["dry_run_external_sha256"] == _sha(env["run"] / "dry" / "external.json")
    assert marker["p4"]["free_bytes"] == 3_000_000_000 and marker["p4"]["budget_bytes"] == 3_000_000_000
    assert marker["git_config"] == S3.GIT_SAFE_VALUES and _intent(env["work"]).exists()
    assert _launch(env, _dry(env, "dry2"), record="rec2") == MON.EXIT_LAUNCH_ATTEMPTED    # 同じ clone の二度目
    assert len(env["calls"]) == 1 and git.pushes == [S3.LAUNCH_REF]                       # push もしない


REFUSALS = ["no_dry_run", "dry_with_execute", "dry_touched_marker", "dry_other_head", "dry_tool_failed",
            "dry_monitor_not_clean", "dry_leftover", "dry_monitor_exit", "dry_same_out", "record_exists",
            "out_not_empty", "other_step", "preflight", "p4_free", "p4_budget", "run_dir_mode", "out_via_symlink",
            "overlap", "approval_invalid", "canonical", "head_not_published", "git_config", "old_state"]


@pytest.mark.parametrize("why", REFUSALS)
def test_a_refusal_before_the_marker_pushes_nothing_and_starts_nothing(launch_env, why) -> None:
    env, kw = launch_env, {}
    work, run = env["work"], env["run"]
    dry_change = {"dry_with_execute": {"command": MON.tool_command(work, "capacity2", run / "x", None, True)},
                  "dry_touched_marker": {"launch": {"ref": S3.LAUNCH_REF}}, "dry_other_head": {"repo_head": "0" * 40},
                  "dry_tool_failed": {"exit_code": 3}, "dry_leftover": {"leftover_after_exit": 1},
                  "dry_same_out": {"command": MON.tool_command(work, "capacity2", run / "out", None, False)}}
    dry = None if why == "no_dry_run" else _dry(env, monitor_exit_clean=why != "dry_monitor_not_clean",
                                                **dry_change.get(why, {}))
    if why == "dry_monitor_exit":
        kw["dry_exit"] = 3                                  # 道具は 0 でも監督は 3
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
        def wrong_origin(git):
            raise S3.AttemptRefused("origin の取得先か送り先が正本でない")
        kw["ctx"] = H._ctx(work, local=env["repo"]["local"], canonical=wrong_origin)
    elif why == "head_not_published":
        H._git(work, "commit", "--quiet", "--allow-empty", "-m", "local only")
        dry = _dry(env, "dry_c")
    elif why == "git_config":
        class Unsafe(Counting):
            def maintenance_values(self):
                return {"gc.auto": None, "maintenance.auto": "false", "core.fsmonitor": "false"}
        kw["git"] = Unsafe(work)
    elif why == "old_state":
        kw["ctx"] = H._ctx(work, local=env["repo"]["local"], old_capacity=S3.old_capacity_problems)   # R2 がない
    git = kw.get("git") or env.setdefault("git", Counting(work))
    kw["git"] = git
    assert _launch(env, dry, **kw) == MON.EXIT_REFUSED
    assert getattr(git, "pushes", []) == [] and env["calls"] == [] and _tip(git) is None
    assert not _intent(work).exists()                                  # 一回性を消費しない


def test_an_existing_marker_is_not_taken_and_nothing_is_pushed(launch_env) -> None:
    env = launch_env
    other = S3.Git(env["work"])                                        # 先に誰かが取った（取り合いに負けた・残った札）
    head = H._git(env["work"], "rev-parse", "HEAD")
    c = other.commit_files({"launch.json": G._json_bytes(_payload(head, _sha(env["work"] / APPROVAL_REL)))}, head, "x")
    assert other.push_create(c, S3.LAUNCH_REF) == "created"
    assert _launch(env, _dry(env)) == MON.EXIT_LAUNCH_NOT_TAKEN
    assert getattr(env["git"], "pushes", []) == [] and env["calls"] == []   # 札があるのを見て push しない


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
    """札の取得の成否不明・先端の不一致は 7、起動の後の途切れは例外、monitor の拒否は 8。どれも同じ clone の次の呼び出しは
    push せずに 9 で止まり、別の clone は正本の札を見て 6（取得不明で札が見えないときは、運用で再挑戦しない）。"""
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
    pushes, calls = list(git.pushes), len(env["calls"])
    assert _launch(env, _dry(env, "dry2"), git=git, record="rec2") == MON.EXIT_LAUNCH_ATTEMPTED
    assert git.pushes == pushes and len(env["calls"]) == calls
    if fault in ("crash", "monitor_refused"):                          # 別の clone：正本の札を見て取らない
        work2 = env["repo"]["tmp"] / "work2"
        H._git(env["repo"]["tmp"], "clone", "--quiet", str(env["repo"]["origin"]), str(work2))
        local2 = env["repo"]["tmp"] / "local2"
        local2.mkdir()
        other = Counting(work2)
        code = _launch(env, _dry({**env, "work": work2}, "dry3"), git=other, record="rec3", work=work2,
                       ctx=H._ctx(work2, local=local2))
        assert code == MON.EXIT_LAUNCH_NOT_TAKEN and getattr(other, "pushes", []) == [] and len(env["calls"]) == calls


# ---- §7：旧状態と起動の札の両方の照合を有効にした、架空の入力による一連の成功と拒否 --------------------------------------

def _with_old_state(env: dict) -> None:
    """一時の正本の main と手元の attempts に、R1 と R2 を既知のバイトのまま置く（§5 の実際の照合を通すため）。"""
    repo = env["repo"]
    H._commit(env["work"], {S3.OLD_APPROVAL_REL: (ROOT / S3.OLD_APPROVAL_REL).read_bytes(),
                            R2_REL: (ROOT / R2_REL).read_bytes()}, "old records (test)")
    repo["local"].mkdir(exist_ok=True)
    shutil.copyfile(ROOT / R2_REL, repo["local"] / Path(R2_REL).name)      # 承認の記録の後の記録の変更（許される道）


def _real_ctx(env: dict, **kw):
    return H._ctx(env["work"], local=env["repo"]["local"], old_capacity=S3.old_capacity_problems,
                  launch_check=S3.launch_problems, **kw)


def test_a_whole_capacity2_run_passes_both_real_checks_and_is_accepted(launch_env) -> None:
    env = launch_env
    _with_old_state(env)
    outcomes = []

    def monitor(ticket):                   # 偽の monitor：札を一度だけ使い、手で作った固定の値で道具の段を走らせる
        assert ticket.consume()
        outcomes.append(S3.run_step("capacity2", H.DECL, H.make_test_fixed(), DIGEST, env["run"] / "out",
                                    _real_ctx(env, launch_token=ticket.token)))
        return 0

    assert _launch(env, _dry(env), ctx=_real_ctx(env), monitor=monitor) == 0
    assert [o.status for o in outcomes] == ["completed"]
    acc, _ = H._accept(env["repo"], "capacity2", out="run/out", commit=False)
    assert acc["outcome_class"] == "accepted_completed" and acc["checks"]["C3"] is True
    assert acc["external"]["launch"]["commit"] == _tip(env["git"]) and acc["amendment_sha256"] == S3.AMENDMENT_SHA256


@pytest.mark.parametrize("mismatch", ["other_token", "other_head", "missing_r2"])
def test_a_whole_run_with_a_mismatch_is_refused(launch_env, mismatch) -> None:
    env = launch_env
    _with_old_state(env)
    if mismatch == "missing_r2":                                       # 札の前：旧状態が合わない
        (env["repo"]["local"] / Path(R2_REL).name).unlink()
        assert _launch(env, _dry(env), ctx=_real_ctx(env)) == MON.EXIT_REFUSED
        assert getattr(env["git"], "pushes", []) == [] and env["calls"] == []
        return
    refused = []

    def monitor(ticket):                   # 札の後：道具の側の照合で走らない（消費済み）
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

    assert _launch(env, _dry(env), ctx=_real_ctx(env), monitor=monitor) == MON.EXIT_LAUNCH_CONSUMED
    assert refused == [mismatch]
    refs = G.Git(env["work"]).remote_refs(S3.CLAIM_REF_PREFIX)
    assert not any(r.startswith(f"{S3.CLAIM_REF_PREFIX}/capacity2/") for r in refs)


def test_the_dry_run_check_names_only_the_failed_points(mini) -> None:
    env = {"work": mini["work"], "run": mini["tmp"]}
    kw = {"repo": mini["work"], "step": "capacity2", "head": mini["head"],
          "approval_sha256": _sha(mini["work"] / APPROVAL_REL), "monitor_sha256": MONITOR_SHA,
          "fixed_sha256": _sha(mini["work"] / MON.FIXED), "monitor_exit": 0, "launch_out": mini["tmp"] / "out"}
    assert MON.dry_run_problems(_dry(env), **kw) == []
    assert MON.dry_run_problems(mini["tmp"] / "none", **kw) == \
        ["dry run の記録の場所か external.json が、実のディレクトリと通常のファイルでない"]
    assert MON.dry_run_problems(_dry(env, "d2", launch={"x": 1}), **kw) == ["dry run が起動の札に触れている"]
    assert MON.dry_run_problems(_dry(env, "d3", monitor_sha256="0" * 64), **kw) == \
        ["dry run の HEAD・承認の記録・monitor・固定の設計が今と違う"]
    not_clean = ["dry run の監督の判定が clean でない（監督の終了の値 0・残り 0 でない）"]
    assert MON.dry_run_problems(_dry(env, "d4", monitor_exit_clean=False), **kw) == not_clean
    assert MON.dry_run_problems(_dry(env, "d5"), **(kw | {"monitor_exit": 3})) == not_clean


# ---- §8：道具の git・OP1 の一時の場所・seed の照合の装置番号 -------------------------------------------------------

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


def test_the_actual_children_get_the_temp_area_explicitly(repo) -> None:
    seen = {}

    def collector(root, paths, env, sealed):
        seen["collect"] = env
        return sorted(RC.EXPECTED_NAMES)

    def runner(root, paths, env, sealed):
        seen["run"] = env
        return {"returncode": 0, "junit_problem": None, "results": [[n, "passed"] for n in sorted(RC.EXPECTED_NAMES)]}

    kw = H._rc_kw(repo, runner=runner, collector=collector)
    assert RC.main(H._rc_args(repo, repo["tmp"] / "c"), **kw) == RC.EXIT_ALL_PASSED
    tmp = H._rc_tmp(repo)
    for phase in ("collect", "run"):
        env = seen[phase]
        assert env[RC.ENV_NAME] == RC.ENV_VALUE and env["TMPDIR"] == env["PYTEST_DEBUG_TEMPROOT"] == str(tmp)
        assert env["PYTEST_ADDOPTS"] == f"--basetemp={tmp / ('basetemp-' + phase)}"
    summary = json.loads((repo["tmp"] / "c" / "public_summary.json").read_text(encoding="utf-8"))
    assert summary["git_config"] == S3.GIT_SAFE_VALUES and summary["child_temp"]["tmpdir"] == str(tmp)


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
    tmp = H._rc_tmp(repo)
    ran = []
    states = iter([{"a": []}, {"a": ["pytest-1"] if when == "area_after_collect" else []},
                   {"a": []}, {"a": ["pytest-9"] if when == "area_after_run" else []}])

    def collector(root, paths, env, sealed):
        if when == "tmpdir_after_collect":
            os.chmod(tmp, 0o755)
        return sorted(RC.EXPECTED_NAMES)

    def runner(root, paths, env, sealed):
        ran.append(1)
        if when == "tmpdir_after_run":
            os.chmod(tmp, 0o755)
        return {"returncode": 0, "junit_problem": None, "results": [[n, "passed"] for n in sorted(RC.EXPECTED_NAMES)]}

    kw = H._rc_kw(repo, runner=runner, collector=collector) | {"default_areas": lambda: next(states)}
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
