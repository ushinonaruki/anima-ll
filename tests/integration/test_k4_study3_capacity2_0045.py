"""実験 0045 ③ の容量の試験に限る変更（#233 v0.3。capacity2）の契約テスト（seed を使わない。脳を作らない）。

- §4 の seed の規則：手で作った固定の設計の値だけで、六つの範囲の上端の最大の次の 8 個を一組だけ。avoided の読み、重なりでは
  走らず次の組を探さない（実物の固定の設計から capacity2 の組を計算しない）
- §5 の旧状態の照合：R2 が main の木と作業木のそれぞれでちょうど 1 件（欠落・余分・別の版・一覧を取れない・symlink・正本の旧段の
  札・R1 と F2 の不一致は拒否）
- §6 の結び付け：capacity_exception の欄と SHA-256、受理の記録の amendment_sha256、旧段の記録の名前と capacity2 の名前が重ならない
- §7 の起動の札：起動側（monitor_0045.py launch）が monitor の前に作成だけの札を取る。札の前の拒否は札を残さない、既にある・
  同じ commit・競争の負けは 6、成否不明・先端の不一致は 7（どれも起動しない）、起動の後に途切れたら二度目はない、monitor と道具は
  札の値なしでは走らない、dry run は札に触れない、受理は札の同一性を求める
- §8：道具の git で自動の保守が止まっていること、OP1 の子の pytest の一時の場所の隔離、seed の照合の装置番号の基準

一時の bare の git を origin にする（作業木に触れない commit で札を置く）。実物の記録は、R1・R2・F1〜F3・変更文書のバイトを
写して SHA-256 を照らすだけ（中身を表示しない）。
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
repo = H.repo                             # test_k4_study3_0045.py と同じ一時の正本（段の監督のテスト）


# ---- 手で作る小さな正本（旧状態・起動の札のテスト） ------------------------------------------------------------------

@pytest.fixture
def mini(tmp_path) -> dict:
    """R1・R2・F1〜F3 と、仮の承認の記録と固定の設計だけを持つ一時の正本（作業木と bare の origin）。"""
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    H._git(tmp_path, "init", "--quiet", "--bare", "-b", "main", str(origin))
    H._git(tmp_path, "init", "--quiet", "-b", "main", str(work))
    for rel in OLD_FILES + [MON.FIXED]:
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, work / rel)
    (work / APPROVAL_REL).parent.mkdir(parents=True, exist_ok=True)
    (work / APPROVAL_REL).write_text('{"step": "capacity2"}\n', encoding="utf-8")       # launch は中身を読まない
    H._git(work, "add", "-A")
    H._git(work, "commit", "--quiet", "-m", "base")
    H._git(work, "remote", "add", "origin", str(origin))
    H._git(work, "push", "--quiet", "origin", "main")
    H._git(work, "branch", "--quiet", "--set-upstream-to=origin/main")
    return {"origin": origin, "work": work, "tmp": tmp_path, "head": H._git(work, "rev-parse", "HEAD"),
            "git": S3.Git(work)}


def _marker(m: dict, *, token: str = TOKEN, parent: str | None = None, extra: dict | None = None,
            drop: str | None = None, **change) -> str:
    """起動の札を、作業木に触れずに正本に作る（launch と同じ形。欄を変えて壊せる）。commit を返す。"""
    git, head = m["git"], m["head"]
    payload = {"experiment": S3.EXPERIMENT, "step": "capacity2", "prereg_sha256": DIGEST,
               "amendment_sha256": S3.AMENDMENT_SHA256, "approval_sha256": _sha(m["work"] / APPROVAL_REL),
               "monitor_sha256": _sha(Path(MON.__file__)), "repo_head": head,
               "token_sha256": hashlib.sha256(token.encode("ascii")).hexdigest(), "created_at": "t"} | change
    if drop:
        payload.pop(drop)
    files = {"launch.json": G._json_bytes(payload)} | (extra or {})
    commit = git.commit_files(files, parent or head, "launch (test)")
    assert git.push_create(commit, S3.LAUNCH_REF) == "created"
    return commit


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tip(m: dict) -> str | None:
    return G._remote_tip(m["git"], S3.LAUNCH_REF)


# ---- 固定の値（全桁の SHA-256。実物のバイトと照らすだけ） -----------------------------------------------------------

def test_the_amendment_and_the_old_records_have_the_fixed_hashes() -> None:
    assert _sha(ROOT / S3.AMENDMENT_REL) == S3.AMENDMENT_SHA256 == S3.CHECKED_FILES["capacity_amendment"][1]
    assert _sha(ROOT / S3.OLD_APPROVAL_REL) == S3.OLD_APPROVAL_SHA256
    assert _sha(ROOT / R2_REL) == S3.OLD_EXTERNAL_SHA256
    for name, want in S3.FIXED_SHAS.items():
        assert _sha(ROOT / S3.CHECKED_FILES[name][0]) == want == S3.CHECKED_FILES[name][1]


def test_capacity2_is_its_own_step_and_the_old_step_names_do_not_overlap() -> None:
    assert S3.STEPS == ("capacity", "capacity2", "smoke", "main", "analysis")
    assert S3.PRIOR["capacity2"] == () and S3.PRIOR["smoke"] == ("capacity2",)
    assert S3.PRIOR["main"] == ("capacity2", "smoke")
    assert S3.OLD_STATE_STEPS == ("capacity2", "smoke", "main") and S3.LAUNCH_STEPS == MON.LAUNCH_STEPS == ("capacity2",)
    assert S3.WALL_KEY["capacity2"] == S3.WALL_KEY["capacity"]
    old = S3.step_record_pattern("capacity")
    for name in (S3.claim_name("capacity2", DIGEST), S3.attempt_name("capacity2", DIGEST, "completed"),
                 S3.external_name("capacity2", DIGEST)):
        assert not old.match(name) and S3.step_record_pattern("capacity2").match(name)
    assert old.match(S3.external_name("capacity", DIGEST))         # 旧段は R2 があるので、今の拒否の規則のまま走らない
    assert S3.CLAIM_REF_FORM.match(S3.LAUNCH_REF) and S3.LAUNCH_REF.endswith(S3.AMENDMENT_SHA256)
    assert "amendment_sha256" in S3.EXTERNAL_KEYS
    assert "tests/integration/test_k4_study3_capacity2_0045.py" in S3.CONTRACT_SUITE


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
    assert S3.capacity2_seeds(_fixed(contract_synthetic=[2001, 2999])) == range(3000, 3008)   # 最大の上端がどの範囲でも同じ規則


def test_the_avoided_text_is_read_mechanically_and_an_overlap_stops_without_a_next_set() -> None:
    assert S3.avoided_ranges(_fixed()) == [(37000, 37999), (38000, 38999)]
    assert S3.avoided_ranges(_fixed("370 番台")) == [(370, 379)]
    for bad in ("使わない範囲なし", "37001 番台"):                  # 読めない：走らない
        with pytest.raises(ValueError):
            S3.avoided_ranges(_fixed(bad))
        with pytest.raises(ValueError):
            S3.capacity2_seeds(_fixed(bad))
    with pytest.raises(ValueError):                                # 次の 8 個が避ける範囲に入る：次の組を探さない
        S3.capacity2_seeds(_fixed("1000 番台", main=[1, 2], smoke_blind=[3, 4],
                                  capacity_synthetic={"gate": [251, 252], "study": [1000, 1005]}))


# ---- §6：capacity_exception と受理の来歴 ----------------------------------------------------------------------------

def test_the_capacity_exception_is_bound_to_the_fixed_hashes_and_the_decision() -> None:
    good = dict(H.EXCEPTION)
    assert S3.capacity_exception_problems({"capacity_exception": good}) == []
    assert S3.capacity_exception_problems({}) and S3.capacity_exception_problems({"capacity_exception": {}})
    for key, value in (("amendment_sha256", "0" * 64), ("old_approval_sha256", "0" * 64),
                       ("old_external_sha256", "0" * 64), ("decision", "https://example.com/x"),
                       ("amendment_acceptance", "https://github.com/x"), ("disk_estimate", " ")):
        assert S3.capacity_exception_problems({"capacity_exception": good | {key: value}}), key
    extra = good | {"note": "x"}
    assert S3.capacity_exception_problems({"capacity_exception": extra})


def test_capacity2_completes_and_its_acceptance_carries_the_amendment_and_the_launch(repo) -> None:
    H._through(repo, "capacity2")
    ext = json.loads((repo["work"] / S3.ATTEMPTS_REL / S3.external_name("capacity2", DIGEST)).read_text(encoding="utf-8"))
    assert ext["amendment_sha256"] == S3.AMENDMENT_SHA256 and ext["accepted"] is True
    assert ext["external"]["launch"]["verified"] is True and ext["external"]["launch"]["ref"] == S3.LAUNCH_REF
    smoke = H._approval(repo, "smoke")
    assert set(smoke["prior_acceptance"]) == {"capacity2"}


def test_the_acceptance_of_capacity2_needs_the_one_launch_marker(repo) -> None:
    H._commit_approval(repo, "capacity2", H._approval(repo, "capacity2"))
    assert H._run(repo, "capacity2").status == "completed"
    acc, _ = H._accept(repo, "capacity2", commit=False)
    assert acc["outcome_class"] == "accepted_completed"
    launch = acc["external"]["launch"]
    for broken in (None, launch | {"verified": False}, launch | {"commit": "0" * 40},
                   launch | {"token_sha256": "0" * 64}, launch | {"ref": f"{S3.CLAIM_REF_PREFIX}/launch/{'0' * 64}"}):
        acc, _ = H._accept(repo, "capacity2", commit=False, launch=broken)
        assert acc["outcome_class"] == "not_accepted" and acc["checks"]["C3"] is False


def test_a_step_other_than_capacity2_is_not_accepted_with_a_launch_field(repo) -> None:
    H._commit_approval(repo, "capacity", H._approval(repo, "capacity"))
    assert H._run(repo, "capacity").status == "completed"
    acc, _ = H._accept(repo, "capacity", commit=False, launch={"ref": S3.LAUNCH_REF})
    assert acc["outcome_class"] == "not_accepted" and acc["checks"]["C3"] is False


def test_capacity2_does_not_run_without_the_launch_marker_or_the_old_state(repo) -> None:
    H._commit_approval(repo, "capacity2", H._approval(repo, "capacity2"))
    for kw in ({"launch_check": S3.launch_problems},                       # 起動側を通さない：札の値がない
               {"old_capacity": S3.old_capacity_problems}):               # この一時の正本に R2 がない
        with pytest.raises(S3.AttemptRefused):
            H._run(repo, "capacity2", **kw)
    refs = G.Git(repo["work"]).remote_refs(S3.CLAIM_REF_PREFIX)
    assert not any(r.startswith(f"{S3.CLAIM_REF_PREFIX}/capacity2/") for r in refs)    # 札を作らない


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
    attempts = work / S3.ATTEMPTS_REL
    commit = git.commit_files({"claim.json": b"{}\n"}, mini["head"], "old claim (test)")
    assert git.push_create(commit, S3.claim_ref("capacity", DIGEST)) == "created"
    assert S3.old_capacity_problems(git, attempts) == ["正本に旧段 capacity の共有の札がある"]


@pytest.mark.parametrize("change", ["r2_extra", "r2_removed", "r2_edited", "r1_edited", "f2_edited"])
def test_a_changed_main_fails_the_old_state(mini, change) -> None:
    work = mini["work"]
    attempts = work / S3.ATTEMPTS_REL
    local = mini["tmp"] / "local"
    shutil.copytree(attempts, local)                          # 作業木の側は、そのままの R2 だけ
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


# ---- §7 の起動の札：道具の側（study3.launch_problems） -------------------------------------------------------------

def test_the_tool_runs_only_under_the_marker_made_for_this_launch(mini) -> None:
    git, head = mini["git"], mini["head"]
    approval_sha = _sha(mini["work"] / APPROVAL_REL)
    assert S3.launch_problems(git, head, approval_sha, DIGEST, TOKEN)              # まだ札がない
    _marker(mini)
    assert S3.launch_problems(git, head, approval_sha, DIGEST, TOKEN) == []
    for token in (None, "", "x" * 64, TOKEN.upper(), "ab" * 32):                    # 値がない・形が違う・別の値
        assert S3.launch_problems(git, head, approval_sha, DIGEST, token), token
    assert S3.launch_problems(git, head, "0" * 64, DIGEST, TOKEN)                   # 承認の記録が違う
    assert S3.launch_problems(git, head, approval_sha, "0" * 64, TOKEN)             # 事前登録が違う
    H._commit(mini["work"], {"note.txt": "x\n"}, "later")                         # HEAD が進んだ：札の親と違う
    assert S3.launch_problems(git, H._git(mini["work"], "rev-parse", "HEAD"), approval_sha, DIGEST, TOKEN)


@pytest.mark.parametrize("broken", ["extra_file", "missing_key", "other_step", "other_amendment", "other_parent"])
def test_a_marker_of_another_form_does_not_let_the_tool_run(mini, broken) -> None:
    kw = {"extra_file": {"extra": {"x.json": b"{}\n"}}, "missing_key": {"drop": "created_at"},
          "other_step": {"step": "smoke"}, "other_amendment": {"amendment_sha256": "0" * 64}}.get(broken, {})
    if broken == "other_parent":
        before = H._git(mini["work"], "rev-parse", "HEAD")
        H._commit(mini["work"], {"note.txt": "x\n"}, "later")
        mini["head"] = H._git(mini["work"], "rev-parse", "HEAD")
        kw = {"parent": before}
    _marker(mini, **kw)
    assert S3.launch_problems(mini["git"], mini["head"], _sha(mini["work"] / APPROVAL_REL), DIGEST, TOKEN)


# ---- §7 の起動の札：起動側（monitor_0045.py launch）と monitor ----------------------------------------------------

def _dry(m: dict, name: str = "dry", **change) -> Path:
    """直前の dry run の記録（monitor の external.json の決めた欄だけを手で置いたもの）。"""
    d = m["tmp"] / name
    d.mkdir()
    ext = {"step": "capacity2", "command": MON.tool_command(m["work"], "capacity2", m["tmp"] / "out", None, False),
           "started": True, "exit_code": 0, "repo_head": m["head"], "approval_sha256": _sha(m["work"] / APPROVAL_REL),
           "monitor_sha256": _sha(Path(MON.__file__)), "launch": None} | change
    (d / "external.json").write_text(json.dumps(ext, ensure_ascii=False), encoding="utf-8")
    return d


def _launch(m: dict, dry: Path | None, *, record: str = "rec", step: str = "capacity2", git=None, calls=None,
            check=None, monitor=None) -> int:
    calls = [] if calls is None else calls

    def run_monitor(argv, *, ticket, tool, git):
        calls.append({"argv": argv, "ticket": ticket})
        return 0 if monitor is None else monitor()

    argv = ["--repo", str(m["work"]), "--step", step, "--approval", f"{S3.APPROVALS_REL}/study3_{step}.json",
            "--out", str(m["tmp"] / "out"), "--record", str(m["tmp"] / record),
            "--dry-run-record", str(dry or m["tmp"] / "no-dry")]
    return MON.launch(argv, tool=S3, git=git or m["git"], cgroup={}, run_monitor=run_monitor,
                      check=check or (lambda limits, out, record, cgroup: None))


def test_the_launcher_takes_the_marker_first_and_starts_the_monitor_once_with_its_value(mini) -> None:
    calls = []
    assert _launch(mini, _dry(mini), calls=calls) == 0
    assert len(calls) == 1
    ticket = calls[0]["ticket"]
    assert ticket.ref == S3.LAUNCH_REF and ticket.commit == _tip(mini)
    assert "--no-execute" not in calls[0]["argv"]
    assert S3.launch_problems(mini["git"], mini["head"], _sha(mini["work"] / APPROVAL_REL), DIGEST, ticket.token) == []
    marker = S3._blob_json(mini["git"], ticket.commit, "launch.json")
    assert ticket.token not in json.dumps(marker)                       # 元の値は札に書かない（SHA-256 だけ）
    assert _launch(mini, _dry(mini, "dry2"), record="rec2", calls=calls) == MON.EXIT_LAUNCH_NOT_TAKEN   # 二度目はない
    assert len(calls) == 1


@pytest.mark.parametrize("why", ["no_dry_run", "dry_with_execute", "dry_touched_marker", "dry_other_head",
                                 "dry_not_zero", "record_exists", "out_not_empty", "other_step", "preflight"])
def test_a_refusal_before_the_marker_leaves_no_marker_and_starts_nothing(mini, why) -> None:
    calls = []
    dry = None if why == "no_dry_run" else _dry(mini, **{
        "dry_with_execute": {"command": MON.tool_command(mini["work"], "capacity2", mini["tmp"] / "out", None, True)},
        "dry_touched_marker": {"launch": {"ref": S3.LAUNCH_REF}}, "dry_other_head": {"repo_head": "0" * 40},
        "dry_not_zero": {"exit_code": 2}}.get(why, {}))
    if why == "record_exists":
        (mini["tmp"] / "rec").mkdir()
    if why == "out_not_empty":
        (mini["tmp"] / "out").mkdir()
        (mini["tmp"] / "out" / "x").write_text("x")
    check = (lambda limits, out, record, cgroup: "memory_below_total_limit") if why == "preflight" else None
    code = _launch(mini, dry, step="smoke" if why == "other_step" else "capacity2", calls=calls, check=check)
    assert code == MON.EXIT_REFUSED and calls == [] and _tip(mini) is None


def test_an_existing_marker_or_the_same_commit_is_rejected_and_starts_nothing(mini) -> None:
    _marker(mini)                                             # 先に誰かが取った（競争の負け・残った札）
    calls = []
    assert _launch(mini, _dry(mini), calls=calls) == MON.EXIT_LAUNCH_NOT_TAKEN and calls == []


def test_an_up_to_date_push_is_rejected(mini) -> None:
    class SameCommit(S3.Git):              # 札を作る直前に、同じ commit が正本にもうある（変化なし）
        def commit_files(self, files, parent, message, **kw):
            commit = super().commit_files(files, parent, message, **kw)
            assert S3.Git.push_create(self, commit, S3.LAUNCH_REF) == "created"
            return commit

    calls = []
    assert _launch(mini, _dry(mini), git=SameCommit(mini["work"]), calls=calls) == MON.EXIT_LAUNCH_NOT_TAKEN
    assert calls == []


def test_an_unknown_push_or_a_different_tip_starts_nothing_and_is_not_retried(mini) -> None:
    class Lost(S3.Git):                    # 打ち切り・通信の途絶：成否が分からない
        def push_create(self, commit, ref):
            raise subprocess.TimeoutExpired(["git", "push"], 1)

    class Phantom(S3.Git):                 # created と言うが、正本の先端は今回の commit でない
        def push_create(self, commit, ref):
            return "created"

    calls = []
    assert _launch(mini, _dry(mini), git=Lost(mini["work"]), calls=calls) == MON.EXIT_LAUNCH_UNKNOWN
    assert _launch(mini, _dry(mini, "dry2"), record="rec2", git=Phantom(mini["work"]), calls=calls) == \
        MON.EXIT_LAUNCH_UNKNOWN
    assert calls == []


def test_a_break_after_the_marker_leaves_no_second_launch(mini) -> None:
    def crash():
        raise RuntimeError("途切れた")

    calls = []
    with pytest.raises(RuntimeError):
        _launch(mini, _dry(mini), calls=calls, monitor=crash)
    assert len(calls) == 1 and _tip(mini) == calls[0]["ticket"].commit
    assert _launch(mini, _dry(mini, "dry2"), record="rec2", calls=calls) == MON.EXIT_LAUNCH_NOT_TAKEN
    assert len(calls) == 1


def _run_argv(m: dict, record: str, *extra: str) -> list[str]:
    return ["--repo", str(m["work"]), "--step", "capacity2", "--approval", APPROVAL_REL, "--out", str(m["tmp"] / "out"),
            "--record", str(m["tmp"] / record), *extra]


def test_the_monitor_does_not_start_capacity2_directly_or_a_dry_run_with_a_ticket(mini) -> None:
    assert MON.run(_run_argv(mini, "r1"), tool=S3, git=mini["git"]) == MON.EXIT_REFUSED
    ticket = MON.Ticket(S3.LAUNCH_REF, "0" * 40, TOKEN)
    assert MON.run(_run_argv(mini, "r2", "--no-execute"), ticket=ticket, tool=S3, git=mini["git"]) == MON.EXIT_REFUSED
    assert not (mini["tmp"] / "r1").exists() and not (mini["tmp"] / "r2").exists() and _tip(mini) is None


def test_the_monitor_refuses_a_ticket_that_is_not_the_canonical_marker(mini) -> None:
    _marker(mini)
    ticket = MON.Ticket(S3.LAUNCH_REF, "0" * 40, TOKEN)                 # 正本の先端と違う commit
    assert MON.run(_run_argv(mini, "r"), ticket=ticket, tool=S3, git=mini["git"]) == MON.EXIT_REFUSED
    ext = json.loads((mini["tmp"] / "r" / "external.json").read_text(encoding="utf-8"))
    assert ext["started"] is False and ext["refused"] == "launch_ticket_unverified"
    assert ext["launch"]["verified"] is False and TOKEN not in json.dumps(ext)


def test_the_dry_run_check_names_only_the_failed_points(mini) -> None:
    kw = {"step": "capacity2", "head": mini["head"], "approval_sha256": _sha(mini["work"] / APPROVAL_REL),
          "monitor_sha256": _sha(Path(MON.__file__))}
    assert MON.dry_run_problems(_dry(mini), **kw) == []
    assert MON.dry_run_problems(mini["tmp"] / "none", **kw) == ["dry run の external.json がない"]
    assert MON.dry_run_problems(_dry(mini, "d2", launch={"x": 1}), **kw) == ["dry run が起動の札に触れている"]
    assert MON.dry_run_problems(_dry(mini, "d3", monitor_sha256="0" * 64), **kw) == \
        ["dry run の HEAD・承認の記録・monitor が今と違う"]


# ---- §8：道具の git・OP1 の一時の場所・seed の照合の装置番号 -------------------------------------------------------

def test_the_tool_git_stops_automatic_maintenance(mini) -> None:
    assert mini["git"].maintenance_problems() == []
    for key, want in (("gc.auto", "0"), ("maintenance.auto", "false"), ("core.fsmonitor", "false")):
        res = mini["git"].run("config", "--get", key)
        assert res.returncode == 0 and res.stdout.decode().strip() == want
    assert list(S3.GIT_SAFE_CONFIG) == ["-c", "gc.auto=0", "-c", "maintenance.auto=false", "-c", "core.fsmonitor=false"]

    class Other(S3.Git):                   # 実効の値が決めたものでない（手で置いた答え）
        def run(self, *args, **kw):
            return SimpleNamespace(returncode=0, stdout=b"1\n", stderr=b"")

    assert len(Other(mini["work"]).maintenance_problems()) == 3


def test_the_contract_runner_isolates_the_pytest_temp_area(tmp_path, monkeypatch) -> None:
    fake_root = tmp_path / "fake_tmp"
    fake_root.mkdir()
    roots = (str(fake_root),)
    work, out = tmp_path / "work", tmp_path / "out"
    work.mkdir()
    tmp = tmp_path / "t"
    tmp.mkdir(mode=0o700)
    os.chmod(tmp, 0o700)
    monkeypatch.setenv("TMPDIR", str(tmp))
    assert RC.temp_isolation_problems(out, work, roots) == []
    (tmp / "x").write_text("x")
    assert RC.temp_isolation_problems(out, work, roots)                 # 空でない
    (tmp / "x").unlink()
    os.chmod(tmp, 0o755)
    assert RC.temp_isolation_problems(out, work, roots)                 # 0700 でない
    os.chmod(tmp, 0o700)
    inside = fake_root / "pytest-of-x" / "t"
    inside.mkdir(parents=True, mode=0o700)
    os.chmod(inside, 0o700)
    for bad in (str(fake_root), str(inside), "relative/path", str(work / "t"), str(tmp_path / "missing")):
        if bad == str(work / "t"):
            (work / "t").mkdir(mode=0o700)
            os.chmod(work / "t", 0o700)
        monkeypatch.setenv("TMPDIR", bad)
        assert RC.temp_isolation_problems(out, work, roots), bad
    link = tmp_path / "link"
    link.symlink_to(tmp)
    monkeypatch.setenv("TMPDIR", str(link))
    assert RC.temp_isolation_problems(out, work, roots)                 # symlink
    monkeypatch.delenv("TMPDIR")
    assert RC.temp_isolation_problems(out, work, roots) == ["TMPDIR が絶対の道で置かれていない"]


def test_the_default_pytest_areas_are_listed_by_name(tmp_path) -> None:
    base = tmp_path / "base"
    base.mkdir()
    roots = (str(base), str(tmp_path / "none"))
    first = RC.default_pytest_areas(roots)
    assert first == {str(base / f"pytest-of-{getpass.getuser()}"): None,
                     str(tmp_path / "none" / f"pytest-of-{getpass.getuser()}"): None}
    (base / f"pytest-of-{getpass.getuser()}" / "pytest-0").mkdir(parents=True)
    assert RC.default_pytest_areas(roots) != first


def test_the_contract_runner_stops_if_the_default_temp_area_changes(repo) -> None:
    states = iter([{"a": ["pytest-0"]}, {"a": ["pytest-0", "pytest-1"]}])
    kw = H._rc_kw(repo) | {"default_areas": lambda: next(states)}
    out = repo["tmp"] / "c-area"
    assert RC.main(H._rc_args(repo, out), **kw) == RC.EXIT_REFUSED             # 集めた後に変わった：札を作らない
    refs = G.Git(repo["work"]).remote_refs(f"{S3.CLAIM_REF_PREFIX}/contract")
    assert S3.contract_ref("study3_seeds", H.RUN_GO) not in refs
    kw = H._rc_kw(repo) | {"temp_check": lambda out, root: ["TMPDIR が絶対の道で置かれていない"]}
    assert RC.main(H._rc_args(repo, repo["tmp"] / "c-tmp"), **kw) == RC.EXIT_REFUSED


def test_the_contract_runner_marks_the_run_incomplete_if_the_default_temp_area_changes(repo) -> None:
    states = iter([{"a": []}, {"a": []}, {"a": ["pytest-9"]}])
    kw = H._rc_kw(repo) | {"default_areas": lambda: next(states)}
    assert RC.main(H._rc_args(repo, repo["tmp"] / "c-run"), **kw) == RC.EXIT_INCOMPLETE


def test_the_seed_recheck_compares_devices_with_the_containing_allowed_root(tmp_path, monkeypatch) -> None:
    docs = tmp_path / "docs"
    (docs / "sub").mkdir(parents=True)
    (docs / "sub" / "a.md").write_text("39203\n")
    assert SR._root_of(docs / "sub", [tmp_path, docs]) == docs                    # いちばん深い許した根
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
    rec = SR.scan(39201, 39206, [docs / "sub"], [], [], [docs])       # 対象の装置が許した根と違う：何も読まない
    assert rec["result"] == "stopped" and rec["counts"]["files_read"] == 0
