"""実験 0045 ③（両方の世界の統合の研究）の段を走らせるコード：容量の試験・盲検の smoke・本番・解析（STUDY3_TOOL.md）。

【この PR では走らせない】③ の道具の PR（ChatGPT さんの許可 2026-12-14）。どの段も、それぞれ別の独立の GO の後に、
承認の記録（approvals/study3_<段>.json）が正本の main にあるときだけ走る。合成の seed の契約テストも別の GO。

固定の設計（fixed_before_gate.json v0.2 の execution_rules・resource_limits・validity_fail_closed）と事前登録
（study3_preregistration.json v0.2）を変えない。関門の道具 gate.py は凍結なので変えず、葉の部品（正本の照合・git・排他の
書き込み・封印・資源の見張り・上限・期限・共有の札の作成・seed の照合）を import して使う。段の名前・札の場所・記録の名前・
承認の記録の照合・worker・公開の報告に結び付いた監督の部分だけを、ここに置く（関門の run_step・_settle・_finish の形のまま）。

- 一度だけ：最初の seed（解析では最初の記録）の前に、正本に共有の札
  refs/heads/claims/0045-k4-study3/<段>/<事前登録の SHA-256> を「ないときだけ」作る。札・結末が手元・main・正本のどこかに
  あれば、出力先・計算機・事前登録の版に依らずに走らない（その段と後の段のもの）
- 前提：どの段も、関門の valid_pass（main の関門の 3 つの記録が事前登録の SHA-256 と同じで、正本の関門の札の先端が記録と同じ）を
  札の前に確かめる
- 容量の試験に限る一回限りの変更（#233 の受理版 v0.3、study3_capacity_amendment.md）：旧段 capacity は R2 があるので永久に
  走らない。新しい段 capacity2 は、変更文書 §4 の規則の一組（seeds_reserved の上端の最大の次の 8 個）を使い、本実行は
  monitor_0045.py launch が正本の起動の札を今回作ったときだけ一度走る（§7）。capacity2・smoke・本番は、走る前に旧容量の状態
  （main と作業木の R2 のちょうど 1 件・旧段の共有の札 0 件・固定の SHA-256）を照合する（§5）。変更文書の SHA-256 は照合の
  ファイルとして、札・記録の meta・承認・外部の受理・解析・検算の来歴に入る（§6）
- 段の順：smoke は capacity2、本番は capacity2 と smoke、解析は本番が、それぞれ正本で完了し、外部の監督を含めて受理された
  ことを確かめる（main の札・結末（final_check を除いたもの）・外部の受理の記録 study3-<段>-external-<SHA>.json、正本の札の
  先端・木・中身、承認の記録の prior_acceptance の審査の URL と外部の受理の記録の SHA-256。#226 と同じ形）
- OP1：承認の記録の contract_tests を、決めた組（① 既存の契約テスト（旧い技術用の合成の seed を使う）と seed を使わないテスト、
  ② ③ の合成の seed、それぞれの正本の契約の札に確定した記録、③ #222 の 54 件の再利用の同一性）として照らす。段の実行の時は
  確定した記録とファイルの同一性だけを照らし、テストの名前を集め直さない（STUDY3_TOOL.md §6）
- 測定（容量・smoke・本番）：1 個体ずつ 29 系を走らせ、記録を gzip（無損失）で封印の場所に書き、書いたバイトを読み直して技術の
  確認を当て、記録を手放す。現象の量を計算しない。全個体の後に、記録の組の欠け・重複を確かめる
- 解析：本番の封印の SHA-256 を正本の本番の結末と照らした後に、(1) 全 200 個体の技術の確認、(2) すべて通れば OP13 の算術の
  照合（非公開の中間だけ）、(3) すべて通れば量・判定・記述、の順に進む。二巡目・三巡目は、一巡目に読んだバイトの SHA-256 と
  同じことを確かめてから使う。結果の本体は封印し、正本と公開の報告には結果の SHA-256 と状態だけを書く。結果の本体の公開は、
  外部の受理が main に入った後の別の明示の処理（--publish。checkout が origin/main と同じときだけ）
- 公開：容量は資源の 4 つの量、smoke と本番は確認ごとの ok・fail、解析は確認ごとの ok と結果の SHA-256。失敗は区分だけ。
  未確定は状態だけ
"""

import argparse
import datetime
import gzip
import hashlib
import importlib.util
import json
import os
import re
import resource
import signal
import stat
import subprocess
import sys
import time
import traceback
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


G = _load("gate_for_0045_study3", HERE / "gate.py")          # 凍結した関門の道具（葉の部品だけを使う）

EXP_REL = G.EXP_REL
APPROVALS_REL, ATTEMPTS_REL = G.APPROVALS_REL, G.ATTEMPTS_REL
ATTEMPTS_DIR = ROOT / ATTEMPTS_REL
PREREG_REL = f"{EXP_REL}/study3_preregistration.json"
PREREG_SHA256 = "9f18939ab9509fb68a80be4bd928caf30ceb26a5229bd7378fe9517e28a6f642"
PREREG_ID = f"{PREREG_REL} v0.2"
# 容量の試験に限る一回限りの変更（#233 の受理版 v0.3。本人の方針決定 2026-12-19）。この文書の SHA-256 を照合のファイルに入れ、
# 札・記録の meta・承認・外部の受理・解析・検算の来歴に引き継ぐ（変更文書 §6）
AMENDMENT_REL = f"{EXP_REL}/study3_capacity_amendment.md"
AMENDMENT_SHA256 = "25c87751d5cae330797d2b0cf9816ddc53fe5cb80c3d158efd371ebe7b0a786e"
CHECKED_FILES = dict(G.CHECKED_FILES) | {"preregistration": (PREREG_REL, PREREG_SHA256),
                                         "capacity_amendment": (AMENDMENT_REL, AMENDMENT_SHA256)}
# 変更文書 §2 の原形を保つ記録（基準 commit ace58e84 の全桁の SHA-256）。旧承認 R1 と #231 の外部の受理の記録 R2
OLD_APPROVAL_REL = f"{APPROVALS_REL}/study3_capacity.json"
OLD_APPROVAL_SHA256 = "2022eb32bbf0ffd862f788459d319b934a9aebef0c887f644de747ab71c5a9ff"
OLD_EXTERNAL_SHA256 = "c01ffdfc396a695648310fc4f674a19c075ad41968f0c7b2333decbabcf6f445"
FIXED_SHAS = {"fixed_before_gate": "360bbf95bc6435f5baa163bd470bc1ad2f1f7058b91d587467fd6f7eee852bc1",
              "declaration": "898394b45ef09458510172b50888a0c570653dfae7325e8e0fa6135c84fc6fbe",
              "preregistration": PREREG_SHA256}
TOOL_FILES = (f"{EXP_REL}/study3.py", f"{EXP_REL}/study3_measure.py", f"{EXP_REL}/study3_checks.py",
              f"{EXP_REL}/study3_analysis.py", f"{EXP_REL}/monitor_0045.py", f"{EXP_REL}/run_study3_contract.py",
              f"{EXP_REL}/seed_recheck_0045.py", f"{EXP_REL}/run_contract_seeds.py",
              f"{EXP_REL}/gate.py", f"{EXP_REL}/k4.py", "experiments/0042_as2b_rule_weight_transplant/measure.py",
              "experiments/as2b_choice/as2b.py", "experiments/as1_closed_loop/as1.py",
              "tests/integration/conftest.py")         # OP1・開発テストの子の pytest の一時の場所の確かめ（§8）
MONITOR_REL = f"{EXP_REL}/monitor_0045.py"
TEMP_GUARD_REL = "tests/integration/conftest.py"
# 旧段 capacity は R2 があるので、今の拒否の規則のまま永久に走らない（変更文書 §5）。新しい段 capacity2 は一度だけ（§7）
STEPS = ("capacity", "capacity2", "smoke", "main", "analysis")
MEASURE_STEPS = ("capacity", "capacity2", "smoke", "main")
CAPACITY_STEPS = ("capacity", "capacity2")
PRIOR = {"capacity": (), "capacity2": (), "smoke": ("capacity2",), "main": ("capacity2", "smoke"), "analysis": ("main",)}
WALL_KEY = {"capacity": "capacity_test", "capacity2": "capacity_test", "smoke": "smoke", "main": "main_measurement",
            "analysis": "analysis"}
OLD_STATE_STEPS = ("capacity2", "smoke", "main")         # 走る前に旧容量の状態（§5）を照合する段
LAUNCH_STEPS = ("capacity2",)                             # 本実行の前に、起動側が正本の起動の札を取る段（§7）
CLAIM_REF_PREFIX = "refs/heads/claims/0045-k4-study3"
CLAIM_REF_FORM = re.compile(rf"^{re.escape(CLAIM_REF_PREFIX)}/({'|'.join(STEPS)}|contract|launch)/[0-9a-f]{{64}}$")
# 起動の札：GO・作業木・計算機に依らない一つだけの ref（名は変更文書の SHA-256）。共有の札（段/<事前登録の SHA-256>）とは別
LAUNCH_REF = f"{CLAIM_REF_PREFIX}/launch/{AMENDMENT_SHA256}"
LAUNCH_KEYS = {"experiment", "step", "prereg_sha256", "amendment_sha256", "approval_sha256", "monitor_sha256",
               "repo_head", "token_sha256", "created_at", "precheck_sha256", "dry_run_external_sha256", "p4",
               "git_config"}
# monitor の external.json と受理の記録に写す起動の札の欄（これだけ）。marker_sha256 は launch.json のバイトの SHA-256
LAUNCH_RECORD_KEYS = {"ref", "commit", "verified", "token_sha256", "marker_sha256"}
# 変更文書 §9.5 の P4（capacity2 の commands 2 と 3b の両時点）：実空き（--out の親の装置）と、実空き − W の残額
P4_FREE_MIN_BYTES = 1_600_000_000
P4_BUDGET_MIN_BYTES = 2_680_000_000
P4_POINTS = ("commands2", "commands3b")
P4_KEYS = {"free_bytes", "w_remaining_bytes", "budget_bytes", "measured_on"}
# 実運用の入口（study3.py・monitor_0045.py の口）で走らせる段。旧段 capacity は R2 の有無に依らず永久に走らない（§5）
RETIRED_STEPS = ("capacity",)
LAUNCH_TOKEN_ENV = "ANIMA_0045_LAUNCH_TOKEN"              # monitor が子の study3.py にだけ渡す（記録しない）
# 道具の中の git（fetch を含む）で自動の保守を起こさない（変更文書 §8）。study3.Git の命令に毎回付ける
GIT_SAFE_CONFIG = ("-c", "gc.auto=0", "-c", "maintenance.auto=false", "-c", "core.fsmonitor=false")
GIT_SAFE_VALUES = {"gc.auto": "0", "maintenance.auto": "false", "core.fsmonitor": "false"}
CAPACITY_EXCEPTION_KEYS = {"amendment_sha256", "old_approval_sha256", "old_external_sha256", "decision",
                           "amendment_acceptance", "disk_estimate"}
# 承認の記録の capacity_exception が指す、確定した記録（変更文書 L6 の本人の決定、#233 の受理の審査、§9 の見積もりの版と
# P1 の確定）。形ではなく値そのものと照らす（変更文書 §6 の 5）
DECISION_URL = "https://github.com/ushinonaruki/obsidian-vault/commit/55d4c4c80d39c4e3cbf1ebc8c099352123810b6c"
AMENDMENT_ACCEPTANCE_URL = "https://github.com/ushinonaruki/anima-ll/pull/233#pullrequestreview-6422781920"
DISK_ESTIMATE = {"document": AMENDMENT_REL, "document_sha256": AMENDMENT_SHA256, "section": "§9",
                 "p1_confirmed": "https://github.com/ushinonaruki/obsidian-vault/commit/3435c3bb2df85007ba31b195175378ec5ffeda8a"}
EXPERIMENT = "0045_study3"
CHECK_IDS = ("records",) + tuple(f"OP{i}" for i in range(1, 15))
FAILURE_CATEGORIES = G.FAILURE_CATEGORIES
RESOURCE_KEYS = ("peak_rss_bytes", "peak_rss_bytes_total", "wall_seconds", "sealed_bytes")
CONTRACT_SUITE = (                                            # OP1 の組①：既存の契約テスト（旧い技術用の seed）と seed を使わないテスト
    "tests/integration/test_as1_contract.py", "tests/integration/test_as2b_contract.py",
    "tests/integration/test_as2b_rule_dependence_0039.py", "tests/integration/test_as2b_weight_extremes_0040.py",
    "tests/integration/test_as2b_rule_weight_direction_0041.py", "tests/integration/test_as2b_rule_weight_transplant_0042.py",
    "tests/integration/test_k4_gate_0045.py", "tests/integration/test_k4_study3_0045.py",
    "tests/integration/test_k4_study3_capacity2_0045.py")
GATE_SEED_MODULE = "tests/integration/test_k4_gate_0045_seeds.py"        # OP1 の組③：#222 の 54 件（再利用）
STUDY3_SEED_MODULE = "tests/integration/test_k4_study3_0045_seeds.py"    # OP1 の組②：③ の 53 件（別の GO）
CONTRACT_TEST_FILES = CONTRACT_SUITE + (GATE_SEED_MODULE, STUDY3_SEED_MODULE)
GATE_SEED_RUNNER = f"{EXP_REL}/run_contract_seeds.py"
CONTRACT_KEYS = {"suite", "study3_seeds", "gate_seeds"}
# OP1 の組①・②：run_study3_contract.py が GO ごとの正本の排他の札に置いた、確定した記録を参照する欄（段の実行の時は集め直さない）
RUN_GROUP_KEYS = {"go", "acceptance", "run_commit", "claim_digest", "result_commit"}
SUITE_KEYS = STUDY3_SEEDS_KEYS = RUN_GROUP_KEYS
CONTRACT_KINDS = {"suite": CONTRACT_SUITE, "study3_seeds": (STUDY3_SEED_MODULE,)}
CONTRACT_CLAIM_KEYS = {"kind", "go", "commit", "test_files", "collected_sha256", "collected_count",
                       "identity_before_sha256", "claimed_at"}
GATE_SEEDS_KEYS = {"reuse_of", "acceptance", "run_commit", "names_sha256", "count"}
GATE_SEEDS_REUSE_OF = "#222"
CONTRACT_RESULT_KEYS = {"kind", "commit", "go", "command", "test_files", "files_sha256", "complete", "all_passed",
                        "pytest_exit", "counts", "names_sha256", "tests", "names_outside_the_default", "problems",
                        "identity_unchanged", "ran_at"}
# #222 の 54 件の再利用：走らせた commit（c0f0a25）と測定の commit で同じでなければならないもの（54 件が確かめた K4 の runtime・
# テストのモジュール・照合のファイル）。gate.py は #222 の後の静的審査で直して凍結したので、ここに入れず、受理した関門の実行の
# 札（main の claim の tool_files。SHA-256 は事前登録に固定）と測定の commit の同一性で結ぶ
GATE_SEEDS_SAME_FILES = (f"{EXP_REL}/k4.py", "experiments/as2b_choice/as2b.py", "experiments/as1_closed_loop/as1.py",
                         GATE_SEED_MODULE)
EXTERNAL_KEYS = {"prereg_sha256", "amendment_sha256", "step", "outcome_class", "accepted", "tool_exit_code", "tool_status",
                 "failure_category",
                 "checks", "limits_within", "supervision", "external", "external_json_sha256", "local_records",
                 "local_record_sha256", "canonical_state", "canonical_claim_tip", "canonical_tip_tree",
                 "sealed_sha256_recomputed_matches"}
EXTERNAL_SUPERVISION = {"monitor_exit_clean", "monitor_stdout_empty", "monitor_stderr_empty", "external_record_present",
                        "remnants_external_readable", "remnants_external_zero", "monitor_verdict_clean"}
EXTERNAL_CHECKS = tuple(f"C{i}" for i in range(1, 9))
EXTERNAL_LIMITS = ("per_process", "total", "wall", "disk", "monitor")
SEED_RECHECK_SCOPES = G.SEED_RECHECK_SCOPES
EXIT_DONE, EXIT_REFUSED, EXIT_INVALID, EXIT_FAILED, EXIT_UNCONFIRMED = G.EXIT_DONE, G.EXIT_REFUSED, G.EXIT_INVALID, \
    G.EXIT_FAILED, G.EXIT_UNCONFIRMED
AttemptRefused, DeclarationMismatch, DeadlineExceeded, ResourceLimitExceeded = \
    G.AttemptRefused, G.DeclarationMismatch, G.DeadlineExceeded, G.ResourceLimitExceeded
MIN_STEP_SECONDS = G.MIN_STEP_SECONDS


# ---- 段の値（固定の設計から） --------------------------------------------------------------------------------------

def _fixed_ranges(fixed: dict) -> dict[str, tuple[int, int]]:
    """固定の設計 v0.2 の seeds_reserved の六つの範囲（関門の前に固定した入力。ここに新しい範囲を足さない）。"""
    r = fixed["seeds_reserved"]
    return {"main": tuple(r["main"]), "smoke": tuple(r["smoke_blind"]), "contract": tuple(r["contract_synthetic"]),
            "gate": tuple(r["gate_synthetic"]), "gate_capacity": tuple(r["capacity_synthetic"]["gate"]),
            "capacity": tuple(r["capacity_synthetic"]["study"])}


def avoided_ranges(fixed: dict) -> list[tuple[int, int]]:
    """固定の設計の avoided（「37000 番台…と 38000 番台…」の文）から、避ける範囲を機械的に読む。N 番台 ＝ N から、N の末尾の 0 の
    桁の大きさの手前まで（37000 番台 ＝ 37000〜37999）。読めなければ ValueError（走らない）。"""
    text = fixed["seeds_reserved"]["avoided"]
    found = []
    for m in re.finditer(r"(\d+) ?番台", str(text)):
        n = int(m.group(1))
        zeros = len(m.group(1)) - len(m.group(1).rstrip("0"))
        if n <= 0 or zeros == 0:
            raise ValueError("固定の設計の avoided を読めない")
        found.append((n, n + 10 ** zeros - 1))
    if not found:
        raise ValueError("固定の設計の avoided を読めない")
    return found


def capacity2_seeds(fixed: dict) -> range:
    """変更文書 §4 の規則：seeds_reserved の六つの範囲の上端の最大 M に対し、M＋1〜M＋8 の一組だけ。avoided に入るか、どれかの
    範囲と重なれば ValueError（走らない。次の組を探さない）。入力は固定の設計だけ（関門の結果・資源の値・初回の記録を使わない）。"""
    ranges = _fixed_ranges(fixed)
    top = max(last for _first, last in ranges.values())
    first, last = top + 1, top + 8
    if any(first <= b and a <= last for a, b in [*ranges.values(), *avoided_ranges(fixed)]):
        raise ValueError("capacity2 の組が、予約か避ける範囲と重なる（次の組を探さない）")
    return range(first, last + 1)


def step_seeds(step: str, fixed: dict) -> range:
    """段の seed（固定の設計の seeds_reserved。capacity2 は変更文書 §4 の規則）。解析は本番の seed の記録を読む。"""
    if step == "capacity2":
        return capacity2_seeds(fixed)
    r = fixed["seeds_reserved"]
    first, last = {"capacity": r["capacity_synthetic"]["study"], "smoke": r["smoke_blind"], "main": r["main"],
                   "analysis": r["main"]}[step]
    seeds = range(first, last + 1)
    if step in ("main", "analysis") and (len(seeds) != fixed["sample"]["individuals"]
                                         or [first, last] != [fixed["sample"]["main_seeds"]["first"],
                                                              fixed["sample"]["main_seeds"]["last"]]):
        raise ValueError("本番の seed の範囲が標本の数と合わない")
    return seeds


def reserved_ranges(fixed: dict) -> dict[str, tuple[int, int]]:
    """固定の設計の六つの範囲と、変更文書 §4 の capacity2 の組。旧容量（capacity）の 8 個体は、使用状況が不明なまま全段で禁止
    （どの段でも自分の範囲にならない。capacity は走らない）。"""
    seeds = capacity2_seeds(fixed)
    return _fixed_ranges(fixed) | {"capacity2": (seeds[0], seeds[-1])}


def forbidden_for(step: str, fixed: dict) -> list[tuple[int, int]]:
    """OP14：その段の seed が重なってはいけない範囲（ほかの予約と使用済み）。範囲どうしが重ならないことも確かめる。
    capacity2 にとって、旧容量の範囲は禁止（自分の範囲でない）。"""
    ranges = reserved_ranges(fixed)
    items = sorted(ranges.values())
    if any(a[1] >= b[0] for a, b in zip(items, items[1:])):
        raise ValueError("seed の予約の範囲どうしが重なる")
    own = "main" if step == "analysis" else step
    return [v for k, v in sorted(ranges.items()) if k != own]


def limits_for(step: str, fixed: dict) -> "G.Limits":
    """固定の設計の resource_limits（全プロセスの和 4 GiB・各 2 GiB・記録 1 GB・段ごとの時間）。"""
    r = fixed["resource_limits"]
    return G.Limits(rss_per_process=int(r["memory_per_process_gib"] * 1024 ** 3),
                    rss_total=int(r["memory_total_all_processes_gib"] * 1024 ** 3),
                    disk_bytes=int(r["disk_raw_and_outputs_gb"] * 1000 ** 3),
                    wall_seconds=float(r["wall_time_minutes"][WALL_KEY[step]] * 60))


def individual_name(seed: int) -> str:
    return f"individual_{seed}.json.gz"


def record_bytes(meta: dict, raw: dict) -> bytes:
    """1 個体の封印する記録（{"meta", "run"} の JSON を gzip で無損失に縮める。時刻を入れない）。"""
    text = json.dumps({"meta": meta, "run": raw}, ensure_ascii=False, separators=(",", ":"))
    return gzip.compress(text.encode("utf-8"), compresslevel=6, mtime=0)


def read_record(blob: bytes) -> dict:
    return json.loads(gzip.decompress(blob).decode("utf-8"))


def tool_file_hashes(root: Path = ROOT) -> dict[str, str]:
    return {rel: G.sha256_file(root / rel) for rel in TOOL_FILES}


def checked_hashes(checked_files: dict) -> dict[str, str]:
    return {name: digest for name, (_rel, digest) in checked_files.items()}


# ---- git（commit の名だけを ③ のものにする） --------------------------------------------------------------------

@dataclass
class Git(G.Git):
    def run(self, *args: str, input_bytes: bytes | None = None, env: dict | None = None, timeout: float = 120):
        """関門の Git.run と同じ。命令ごとに GIT_SAFE_CONFIG（自動の gc・保守・fsmonitor を止める）を前に付ける。"""
        return super().run(*GIT_SAFE_CONFIG, *args, input_bytes=input_bytes, env=env, timeout=timeout)

    def maintenance_values(self) -> dict[str, str | None]:
        """この Git の命令で見える git config の実効の値（読めない・終了の値が 0 でないものは None）。"""
        values: dict[str, str | None] = {}
        for key in GIT_SAFE_VALUES:
            try:
                res = self.run("config", "--get", key, timeout=60)
                values[key] = res.stdout.decode("utf-8").strip() if res.returncode == 0 else None
            except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
                values[key] = None
        return values

    def maintenance_problems(self) -> list[str]:
        """この Git の命令で、自動の gc と保守が実効で止まっているか。取得できない値も問題にする（失敗したら閉じる）。"""
        got = self.maintenance_values()
        return [f"git の {k} が {v} と確かめられない" for k, v in GIT_SAFE_VALUES.items() if got.get(k) != v]

    def commit_files(self, files: dict[str, bytes], parent: str, message: str, timeout: float = 120,
                     time_left: Callable[[], float] | None = None) -> str:
        """関門の Git.commit_files と同じ（作業木に触れない・命令ごとに残りの時間で打ち切る）。commit の名だけが違う。"""
        def limit() -> float:
            if time_left is None:
                return timeout
            left = time_left()
            if left < MIN_STEP_SECONDS:
                raise DeadlineExceeded("結末の commit を作る時間が残っていない")
            return min(timeout, left)

        entries = []
        for name, data in sorted(files.items()):
            blob = self.out("hash-object", "-w", "--stdin", input_bytes=data, timeout=limit())
            entries.append(f"100644 blob {blob}\t{name}\n")
        tree = self.out("mktree", input_bytes="".join(entries).encode("utf-8"), timeout=limit())
        ident = {"GIT_AUTHOR_NAME": "anima-0045-study3", "GIT_AUTHOR_EMAIL": "noreply@anthropic.com",
                 "GIT_COMMITTER_NAME": "anima-0045-study3", "GIT_COMMITTER_EMAIL": "noreply@anthropic.com"}
        return self.out("commit-tree", tree, "-p", parent, "-m", message, env=ident, timeout=limit())


def claim_ref(step: str, digest: str) -> str:
    return f"{CLAIM_REF_PREFIX}/{step}/{digest}"


def claim_name(step: str, digest: str) -> str:
    return f"study3-{step}-claim-{digest}.json"


def attempt_name(step: str, digest: str, status: str) -> str:
    return f"study3-{step}-attempt-{digest}.{status}.json"


def step_record_pattern(step: str) -> re.Pattern:
    """その段の札と結末の記録の名前（事前登録の SHA-256 に依らない）。"""
    return re.compile(rf"^study3-{step}-(claim|attempt|external|result)-[0-9a-f]{{64}}")


ATTEMPT_STATUSES = ("completed", "invalid", "failed", "unconfirmed")
ATTEMPT_RECORD_KEYS = {"prereg_id", "prereg_sha256", "step", "status", "recorded_at", "public", "sealed_sha256",
                       "shared_attempt_commit", "final_check"}
FINAL_CHECK_KEYS = set(RESOURCE_KEYS) | {"measured_at"}
LOCAL_ONLY_KEYS = ("shared_attempt_commit", "final_check")


def external_name(step: str, digest: str) -> str:
    return f"study3-{step}-external-{digest}.json"


def result_name(digest: str) -> str:
    return f"study3-analysis-result-{digest}.json"


def load_approval(git: Git, step: str, rev: str = "HEAD") -> tuple[dict, str]:
    raw = git.show(rev, f"{APPROVALS_REL}/study3_{step}.json")
    if raw is None:
        raise AttemptRefused(f"承認の記録 {APPROVALS_REL}/study3_{step}.json が HEAD にない（独立の GO の後に正本の main に置く）")
    return json.loads(raw.decode("utf-8")), hashlib.sha256(raw).hexdigest()


def fetch_claims(git: Git) -> None:
    """正本の札（関門と ③）の commit を手元に取る（札の中身・親子・木を照らす前に）。"""
    git.out("fetch", "--quiet", git.remote, "+refs/heads/claims/*:refs/remotes/claims-0045/*", timeout=300)


def _sha_of_regular_file(path: Path) -> str | None:
    """symlink をたどらず、通常のファイルだけを読んで SHA-256 を返す（読めない・通常でなければ None）。"""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)      # FIFO などで止まらない
    except OSError:
        return None
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            return None
        return hashlib.sha256(f.read()).hexdigest()


def old_capacity_problems(git: Git, attempts_dir: Path, digest: str = PREREG_SHA256) -> list[str]:
    """変更文書 §5：旧容量の状態を、道具の定数と実物のバイトで照合する（承認の記録の自己申告で済ませない。失敗したら閉じる）。

    - main の HEAD の木の attempts：段 capacity に当たる記録が、名前も中身も既知の R2 のちょうど 1 件
    - 走らせる作業木の attempts：一覧を取れ（実のディレクトリ）、段 capacity に当たる記録が同じ R2 のちょうど 1 件（中身も一致）
    - 正本：札の一覧を取れ、旧段 capacity の共有の札が 0 件
    - R1（旧承認）と F1〜F3 の HEAD のバイトが、全桁の固定の SHA-256 と一致
    欠落・余分・別の版・一覧を取れない・照合できないは、どれも問題として返す（呼ぶ側が拒否する）。
    """
    problems = []
    pattern = step_record_pattern("capacity")
    r2 = external_name("capacity", digest)
    res = git.run("ls-tree", "--name-only", "HEAD", f"{ATTEMPTS_REL}/")
    if res.returncode != 0:
        return ["main の HEAD の attempts を一覧にできない"]
    in_head = sorted(n for n in (Path(p).name for p in res.stdout.decode("utf-8").splitlines()) if pattern.match(n))
    if in_head != [r2]:
        problems.append("main の HEAD の旧段 capacity の記録が、既知の R2 のちょうど 1 件ではない")
    raw = git.show("HEAD", f"{ATTEMPTS_REL}/{r2}")
    if raw is None or hashlib.sha256(raw).hexdigest() != OLD_EXTERNAL_SHA256:
        problems.append("main の HEAD の R2 の SHA-256 が、固定の値と違う")
    try:
        if attempts_dir.is_symlink() or not attempts_dir.is_dir():
            raise OSError("not a real directory")
        local = sorted(p.name for p in attempts_dir.iterdir() if pattern.match(p.name))
    except OSError:
        local = None
    if local is None:
        problems.append("走らせる作業木の attempts を一覧にできない（ないものとして扱わない）")
    elif local != [r2] or _sha_of_regular_file(attempts_dir / r2) != OLD_EXTERNAL_SHA256:
        problems.append("走らせる作業木の旧段 capacity の記録が、既知の R2 のちょうど 1 件ではない")
    try:
        refs = git.remote_refs(CLAIM_REF_PREFIX)
        if any(r.startswith(f"{CLAIM_REF_PREFIX}/capacity/") for r in refs):
            problems.append("正本に旧段 capacity の共有の札がある")
    except AttemptRefused:
        problems.append("正本の札の一覧を読めない")
    raw = git.show("HEAD", OLD_APPROVAL_REL)
    if raw is None or hashlib.sha256(raw).hexdigest() != OLD_APPROVAL_SHA256:
        problems.append("main の HEAD の旧承認 R1 の SHA-256 が、固定の値と違う")
    for name, want in FIXED_SHAS.items():
        raw = git.show("HEAD", CHECKED_FILES[name][0])
        if raw is None or hashlib.sha256(raw).hexdigest() != want:
            problems.append(f"main の HEAD の {name} の SHA-256 が、固定の値と違う")
    return problems


def _is_int(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def p4_problems(p4) -> list[str]:
    """P4 の一時点の値（P4_KEYS）：整数・非負・budget ＝ free − W・両基準を満たす。満たさない点の名前を返す。"""
    if not isinstance(p4, dict) or set(p4) != P4_KEYS:
        return ["P4 の欄"]
    free, w, budget = p4["free_bytes"], p4["w_remaining_bytes"], p4["budget_bytes"]
    if not (_is_int(free) and _is_int(w) and _is_int(budget)) or free < 0 or w < 0 or budget != free - w:
        return ["P4 の値の形（整数・非負・実空き − W の残額）"]
    if not (isinstance(p4["measured_on"], str) and p4["measured_on"]):
        return ["P4 を計った場所"]
    if free < P4_FREE_MIN_BYTES or budget < P4_BUDGET_MIN_BYTES:
        return ["P4 の基準（実空き 1,600,000,000 以上、実空き − W の残額 2,680,000,000 以上）を満たさない"]
    return []


def _aware_time(value) -> bool:
    try:
        return isinstance(value, str) and datetime.datetime.fromisoformat(value).tzinfo is not None
    except ValueError:
        return False


def marker_field_problems(marker: dict) -> list[str]:
    """起動の札の、照合の相手のない欄の形：作った時刻（時差つきの ISO 8601）、事前照合と dry run の記録の SHA-256（64 桁）、
    P4 の両時点（commands 2・3b。p4_problems。両時点の計った場所が同じ）、git の実効の値（GIT_SAFE_VALUES とちょうど同じ）。"""
    problems = []
    if not _aware_time(marker.get("created_at")):
        problems.append("起動の札の作った時刻の形")
    if not all(isinstance(marker.get(k), str) and re.fullmatch(r"[0-9a-f]{64}", marker[k])
               for k in ("precheck_sha256", "dry_run_external_sha256", "token_sha256")):
        problems.append("起動の札の SHA-256 の形")
    p4 = marker.get("p4")
    if not isinstance(p4, dict) or set(p4) != set(P4_POINTS):
        problems.append("起動の札の P4 の時点")
    else:
        problems += [f"起動の札の {point} の {x}" for point in P4_POINTS for x in p4_problems(p4[point])]
        if all(isinstance(p4[point], dict) for point in P4_POINTS) \
                and len({str(p4[point].get("measured_on")) for point in P4_POINTS}) != 1:
            problems.append("起動の札の P4 の両時点の計った場所が違う")
    if marker.get("git_config") != GIT_SAFE_VALUES:
        problems.append("起動の札の git の実効の値")
    return problems


def launch_marker_problems(git: Git, *, commit, head: str, approval_sha256: str, monitor_sha256: str, digest: str,
                           token_sha256: str, marker_sha256: str | None = None) -> list[str]:
    """変更文書 §7：正本の起動の札（LAUNCH_REF）の照合。道具の側（launch_problems）・monitor の起動の前（run）・受理の C3 が
    この一つの関数を使う。commit は全桁（40 字）が必須で、正本の札の先端がそれとちょうど同じこと（道具の側は、自分で正本から
    引いた先端を渡す）。木がちょうど [launch.json]、親がちょうど [head]、欄がちょうど LAUNCH_KEYS、実験・段・事前登録・変更文書・
    承認の記録・monitor の SHA-256・HEAD・token の SHA-256 が今回のもの、ほかの欄の形（marker_field_problems）。marker_sha256 を
    渡したときは、launch.json のバイトの SHA-256 がそれと同じこと（中身を読んだ同じバイトで計る）。確かめられないものは問題と
    して返す（失敗したら閉じる）。"""
    if not (isinstance(commit, str) and re.fullmatch(r"[0-9a-f]{40}", commit)):
        return ["起動の札の commit が全桁で渡されていない"]
    try:
        tip = git.remote_refs(CLAIM_REF_PREFIX).get(LAUNCH_REF)
    except (AttemptRefused, OSError, subprocess.SubprocessError):
        return ["正本の札の一覧を読めない"]
    if tip is None:
        return ["正本に起動の札がない"]
    if tip != commit:
        return ["正本の起動の札の先端が、渡された札の commit と違う"]
    try:
        tree, parents = _tree(git, tip), _parents(git, tip)
        res = git.run("cat-file", "blob", f"{tip}:launch.json")
        raw = res.stdout if res.returncode == 0 else None
        marker = json.loads(raw) if raw is not None else None
    except (AttemptRefused, OSError, subprocess.SubprocessError, ValueError):
        return ["起動の札の木・親・中身を読めない"]
    if tree != ["launch.json"] or parents != [head] or not isinstance(marker, dict) or set(marker) != LAUNCH_KEYS:
        return ["起動の札の木・親・欄が決めた形でない"]
    if marker_sha256 is not None and hashlib.sha256(raw).hexdigest() != marker_sha256:
        return ["起動の札のバイトが、照合した札と違う"]
    want = {"experiment": EXPERIMENT, "step": "capacity2", "prereg_sha256": digest, "amendment_sha256": AMENDMENT_SHA256,
            "approval_sha256": approval_sha256, "monitor_sha256": monitor_sha256, "repo_head": head,
            "token_sha256": token_sha256}
    if not all(marker.get(k) == v for k, v in want.items()):
        return ["起動の札の中身が、今回の起動と合わない"]
    return marker_field_problems(marker)


def token_sha256(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def launch_problems(git: Git, head: str, approval_sha256: str, monitor_sha256: str, digest: str,
                    token: str | None) -> list[str]:
    """変更文書 §7：capacity2 の本実行は、起動側が今回作った正本の起動の札の下でだけ走る（直接の起動・既存の札の流用を拒む）。
    monitor から渡された token（記録しない）の形を確かめ、その SHA-256 で launch_marker_problems を照らす。monitor_sha256 は
    承認の記録の monitor の SHA-256。札を読む前に fetch_claims で正本の札を手元に取っていること（prepare の順）。"""
    if not (isinstance(token, str) and re.fullmatch(r"[0-9a-f]{64}", token)):
        return ["起動の札の値が渡されていない（起動側を通さない直接の起動は走らない）"]
    try:
        tip = git.remote_refs(CLAIM_REF_PREFIX).get(LAUNCH_REF)      # 道具の側は、先端を自分で正本から引く
    except (AttemptRefused, OSError, subprocess.SubprocessError):
        return ["正本の札の一覧を読めない"]
    if tip is None:
        return ["正本に起動の札がない"]
    return launch_marker_problems(git, commit=tip, head=head, approval_sha256=approval_sha256,
                                  monitor_sha256=monitor_sha256, digest=digest, token_sha256=token_sha256(token))


def capacity_exception_problems(approval: dict) -> list[str]:
    """capacity2 の承認の記録の capacity_exception（変更文書 §6 の 5）。三つの SHA-256・本人の決定・変更文書の受理・見積もりの版を、
    形ではなく、道具に固定した確定の値そのものと照らす（別の決定・別の PR の URL や、null・空の見積もりは通らない）。"""
    exc = approval.get("capacity_exception")
    if not isinstance(exc, dict) or set(exc) != CAPACITY_EXCEPTION_KEYS:
        return ["capacity_exception の欄"]
    problems = []
    if exc["amendment_sha256"] != AMENDMENT_SHA256 or exc["old_approval_sha256"] != OLD_APPROVAL_SHA256 \
            or exc["old_external_sha256"] != OLD_EXTERNAL_SHA256:
        problems.append("capacity_exception の SHA-256（変更文書・R1・R2）が固定の値と違う")
    if exc["decision"] != DECISION_URL or exc["amendment_acceptance"] != AMENDMENT_ACCEPTANCE_URL:
        problems.append("capacity_exception の本人の決定・変更文書の受理が、確定した記録と違う")
    if exc["disk_estimate"] != DISK_ESTIMATE:
        problems.append("capacity_exception の見積もりの版が、§9 と P1 の確定の記録と違う")
    return problems


def names_digest(names) -> str:
    """テストの名前の集合の SHA-256（並べて改行で結んだ UTF-8）。"""
    return hashlib.sha256("\n".join(sorted(names)).encode("utf-8")).hexdigest()


def contract_claim_digest(kind: str, go: str) -> str:
    """契約テストの札の名：組の名と GO の URL の文字列の SHA-256（同じ組の同じ GO は一度だけ）。"""
    if kind not in CONTRACT_KINDS:
        raise ValueError(kind)
    return hashlib.sha256(f"{kind}\n{go}".encode("utf-8")).hexdigest()


def contract_ref(kind: str, go: str) -> str:
    return f"{CLAIM_REF_PREFIX}/contract/{contract_claim_digest(kind, go)}"


def _sha_at(git: Git, commit: str, rel: str) -> str | None:
    raw = git.show(commit, rel)
    return None if raw is None else hashlib.sha256(raw).hexdigest()


def _same_files(git: Git, a: str, b: str, files) -> bool:
    return all(_sha_at(git, a, f) is not None and _sha_at(git, a, f) == _sha_at(git, b, f) for f in files)


def _commit_ok(git: Git, commit, head: str) -> bool:
    return isinstance(commit, str) and bool(re.fullmatch(r"[0-9a-f]{40}", commit)) and git.is_ancestor(commit, head)


def _blob_json(git: Git, commit: str, name: str):
    res = git.run("cat-file", "blob", f"{commit}:{name}")
    return None if res.returncode != 0 else json.loads(res.stdout)


def _parents(git: Git, commit: str) -> list[str]:
    return git.out("rev-list", "--parents", "-n", "1", commit).split()[1:]


def _tree(git: Git, commit: str) -> list[str] | None:
    res = git.run("ls-tree", "--name-only", commit)
    return res.stdout.decode("utf-8").split() if res.returncode == 0 else None


def _src_tree(git: Git, commit: str) -> str | None:
    res = git.run("rev-parse", f"{commit}:src")
    return res.stdout.decode("utf-8").strip() if res.returncode == 0 else None


def run_group_problems(kind: str, group: dict, git: Git, head: str, commit: str) -> list[str]:
    """OP1 の組①（suite）・②（study3_seeds）：正本の契約の札に確定した記録だけを照らす（走らせない・集め直さない）。

    札の名（組と GO の SHA-256）、先端 ＝ 記録の結果の commit、結果の木 [claim.json, result.json] と札の木 [claim.json]、札の
    blob が結果の commit でも同じ、札の親 ＝ 走らせた commit（main の祖先）、札の欄（組・GO・commit・対象・走らせる前に集めた
    名前の SHA-256 と数）、結果の欄（組・commit・GO・決めた命令・対象と SHA-256・完全・全件 passed・終了の値 0・問題なし・前後の
    同一性）、名前ごとの結末（重複・余分なし、すべて passed、数・SHA-256 が札の集めた名前と同じ。② は既定の 53 件とも同じ）、
    走らせた commit と測定の commit で、③ の道具・対象のファイル・src の木が同じ。GO と受理の URL は形だけを確かめる
    （真正は審査の側が確かめる）。
    """
    label = f"OP1 {kind}"
    if not isinstance(group, dict) or set(group) != RUN_GROUP_KEYS:
        return [f"{label} の欄"]
    rc = _load(f"run_study3_contract_for_{kind}", HERE / "run_study3_contract.py")
    files = list(CONTRACT_KINDS[kind])
    problems = []
    go, run_commit = str(group["go"]), group["run_commit"]
    if not (G.GO_URL.match(go) and G.GO_URL.match(str(group["acceptance"]))):
        problems.append(f"{label} の GO・受理の審査の URL の形")
    if group["claim_digest"] != contract_claim_digest(kind, go):
        problems.append(f"{label} の札の名が組と GO に結び付いていない")
    if not _commit_ok(git, run_commit, head):
        return problems + [f"{label} を走らせた commit が main の祖先でない"]
    if not _same_files(git, run_commit, commit, (*TOOL_FILES, *files)) or _src_tree(git, run_commit) is None \
            or _src_tree(git, run_commit) != _src_tree(git, commit):
        problems.append(f"{label} を走らせた commit と測定の commit で、③ の道具・対象のテスト・src が違う")
    tip = git.remote_refs(f"{CLAIM_REF_PREFIX}/contract").get(f"{CLAIM_REF_PREFIX}/contract/{group['claim_digest']}")
    if tip is None or tip != group["result_commit"]:
        return problems + [f"{label} の正本の契約の札の先端が、記録の結果の commit と違う"]
    parents = _parents(git, tip)
    claim_c = parents[0] if len(parents) == 1 else None
    claim = _blob_json(git, claim_c, "claim.json") if claim_c else None
    if not (claim_c and _tree(git, tip) == ["claim.json", "result.json"] and _tree(git, claim_c) == ["claim.json"]
            and git.show(tip, "claim.json") == git.show(claim_c, "claim.json") and _parents(git, claim_c) == [run_commit]
            and isinstance(claim, dict) and set(claim) == CONTRACT_CLAIM_KEYS and claim["kind"] == kind
            and claim["go"] == go and claim["commit"] == run_commit and claim["test_files"] == files):
        return problems + [f"{label} の正本の札の木・中身・親子"]
    result = _blob_json(git, tip, "result.json")
    if not (isinstance(result, dict) and set(result) == CONTRACT_RESULT_KEYS and result["kind"] == kind
            and result["commit"] == run_commit and result["go"] == go
            and result["command"] == rc.command_form(files, seeds=kind == "study3_seeds")
            and result["test_files"] == files and result["files_sha256"] == {f: _sha_at(git, run_commit, f) for f in files}
            and result["complete"] is True and result["all_passed"] is True and result["pytest_exit"] == 0
            and result["problems"] == [] and result["names_outside_the_default"] == 0
            and result["identity_unchanged"] is True):
        return problems + [f"{label} の正本の結果が、決めた命令・対象・完全・全件 passed・前後の同一性ではない"]
    tests = result["tests"]
    names = [t[0] for t in tests] if all(isinstance(t, list) and len(t) == 2 for t in tests) else None
    n = 0 if names is None else len(names)
    if not (names and len(set(names)) == n and all(o == "passed" for _x, o in tests)
            and result["counts"] == {"passed": n, "failed": 0, "skipped": 0, "error": 0}
            and result["names_sha256"] == names_digest(names) == claim["collected_sha256"]
            and claim["collected_count"] == n
            and (kind != "study3_seeds" or (set(names) == rc.EXPECTED_NAMES and n == rc.EXPECTED_COUNT))):
        problems.append(f"{label} の名前ごとの結末が、走らせる前に集めた名前と同じ数・同じ集合の全件 passed ではない")
    return problems


def contract_problems(approval: dict, git: Git, head: str) -> list[str]:
    """OP1：承認の記録の contract_tests を、決めた三つの組として照らす（#228 の審査 6331820300 の B・6335261217 の 1・2）。

    ① suite（既存の AS1・AS2b・0039〜0042 の契約テスト。旧い技術用の合成の seed を使う ＋ 関門と ③ の seed を使わないテスト）と
    ② study3_seeds（③ の合成の seed 53 件）：それぞれ別の明示の GO の後に run_study3_contract.py で一度だけ走らせ、正本の札に
       確定した記録を、独立の受理の審査の後に承認の記録から参照する（run_group_problems）。段の実行の時は、確定した記録と
       ファイルの同一性だけを照らし、テストの名前を集め直さない（集める子のプロセスを段の監督の外に出さない）
    ③ gate_seeds（#222 の 54 件）：走らせ直さず、受理の審査の URL と走らせた commit を示し、54 件が確かめた K4 の runtime・
       seed のテスト・照合のファイルが測定の commit と同じこと（GATE_SEEDS_SAME_FILES）と、測定の commit の関門の道具が、受理
       した関門の実行の札の道具と同じことで再利用する（既定の名前・数）
    """
    rec = approval.get("contract_tests")
    if not isinstance(rec, dict) or set(rec) != CONTRACT_KEYS:
        return ["contract_tests（OP1）の組"]
    problems = []
    commit = str(approval.get("measurement_commit"))
    gs = rec["gate_seeds"]
    try:
        problems += run_group_problems("suite", rec["suite"], git, head, commit)
        problems += run_group_problems("study3_seeds", rec["study3_seeds"], git, head, commit)
        if not isinstance(gs, dict) or set(gs) != GATE_SEEDS_KEYS:
            problems.append("OP1 gate_seeds の欄")
        else:
            rg = _load("run_contract_seeds_for_op1", HERE / "run_contract_seeds.py")
            if gs["reuse_of"] != GATE_SEEDS_REUSE_OF or not G.GO_URL.match(str(gs["acceptance"])):
                problems.append("OP1 gate_seeds の再利用の元・受理の審査の URL")
            if gs["names_sha256"] != names_digest(rg.EXPECTED_NAMES) or gs["count"] != len(rg.EXPECTED_NAMES):
                problems.append("OP1 gate_seeds の名前・数が既定の 54 件と違う")
            if not _commit_ok(git, gs["run_commit"], head):
                problems.append("OP1 gate_seeds を走らせた commit が main の祖先でない")
            elif not _same_files(git, gs["run_commit"], commit,
                                 (*GATE_SEEDS_SAME_FILES, *(r for r, _d in G.CHECKED_FILES.values()))):
                problems.append("OP1 gate_seeds を走らせた commit と測定の commit で、K4 の runtime・seed のテスト・宣言が違う")
            gate_claim = git.show("HEAD", f"{ATTEMPTS_REL}/{G.claim_name('gate', G.CHECKED_FILES['declaration'][1])}")
            if gate_claim is None or json.loads(gate_claim).get("tool_files") != \
                    {rel: _sha_at(git, commit, rel) for rel in G.TOOL_FILES}:
                problems.append("OP1 gate_seeds：測定の commit の関門の道具が、受理した関門の実行の札の道具と違う")
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, AttemptRefused):
        problems.append("OP1 の記録の形")
    return problems


def check_approval(approval: dict, *, step: str, digest: str, files: dict[str, str], tools: dict[str, str],
                   environment: dict[str, str], seeds: range, git: Git, head: str) -> list[str]:
    """承認の記録を照合し、合わない欄の名前を返す（関門の check_approval の形に、事前登録・monitor・OP1・先行段の受理を足した）。"""
    problems = []
    if approval.get("step") != step:
        problems.append("step")
    if approval.get("prereg_id") != PREREG_ID or approval.get("prereg_sha256") != digest:
        problems.append("prereg")
    if not G.GO_URL.match(str(approval.get("go", ""))):
        problems.append("go")
    if approval.get("checked_files") != files:
        problems.append("checked_files")
    if approval.get("tool_files") != tools:
        problems.append("tool_files")
    if approval.get("monitor_sha256") != tools.get(MONITOR_REL):
        problems.append("monitor_sha256")
    commit = str(approval.get("measurement_commit", ""))
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or not git.is_ancestor(commit, head):
        problems.append("measurement_commit")
    else:
        if any(not G.RECORD_PATH.match(p) for p in git.changed_paths(commit, head)):
            problems.append("measurement_commit から HEAD までに、記録のほかの変更がある")
        if {rel: _sha_at(git, commit, rel) for rel in TOOL_FILES} != tools:
            problems.append("measurement_commit の道具のファイル")
    if approval.get("environment") != environment or environment.get("system") != "Linux":
        problems.append("environment")
    if approval.get("seeds") != [seeds[0], seeds[-1]]:
        problems.append("seeds")
    if step == "capacity2":
        problems += capacity_exception_problems(approval)
    if step in MEASURE_STEPS:
        recheck = approval.get("seed_recheck") or {}
        scopes = recheck.get("scopes") if isinstance(recheck.get("scopes"), dict) else {}
        if (recheck.get("use") != step or recheck.get("range") != [seeds[0], seeds[-1]]
                or recheck.get("result") != "no_overlap" or not isinstance(recheck.get("known_non_seed_mentions"), list)
                or not recheck.get("checked_at_commit") or any(not str(scopes.get(s, "")).strip()
                                                               for s in SEED_RECHECK_SCOPES)):
            problems.append("seed_recheck")
    acc = approval.get("prior_acceptance")
    if not isinstance(acc, dict) or set(acc) != set(PRIOR[step]) or any(
            not isinstance(v, dict) or set(v) != {"review", "external_sha256"} or not G.GO_URL.match(str(v["review"]))
            for v in acc.values()):
        problems.append("prior_acceptance（前の段の結果の独立の受理の審査と外部の受理の記録）")
    problems += contract_problems(approval, git, head)
    return problems


MAIN_RECORD_KEYS = ATTEMPT_RECORD_KEYS - {"final_check"}        # main に置く結末の記録（final_check は手元だけ。#226 と同じ）


def external_problems(ext, *, step: str, digest: str, claim_bytes: bytes, record: dict, tip: str | None) -> list[str]:
    """main の外部の受理の記録が、受理した完了（accepted_completed）で、手元の札・正本の札の先端と結び付くこと。"""
    if not isinstance(ext, dict) or set(ext) != EXTERNAL_KEYS:
        return [f"{step} の外部の受理の記録の欄"]
    problems = []
    names = sorted([claim_name(step, digest), attempt_name(step, digest, "completed")])
    if not (ext["prereg_sha256"] == digest and ext["amendment_sha256"] == AMENDMENT_SHA256 and ext["step"] == step
            and ext["outcome_class"] == "accepted_completed" and ext["accepted"] is True and ext["tool_exit_code"] == EXIT_DONE and ext["tool_status"] == "completed"
            and ext["failure_category"] is None):
        problems.append(f"{step} の外部の受理が、受理した完了ではない")
    if not (isinstance(ext["checks"], dict) and set(ext["checks"]) == set(EXTERNAL_CHECKS)
            and all(v is True for v in ext["checks"].values())
            and isinstance(ext["limits_within"], dict) and set(ext["limits_within"]) == set(EXTERNAL_LIMITS)
            and all(v is True for v in ext["limits_within"].values())
            and isinstance(ext["supervision"], dict) and set(ext["supervision"]) == EXTERNAL_SUPERVISION
            and all(v is True for v in ext["supervision"].values())
            and ext["sealed_sha256_recomputed_matches"] is True):
        problems.append(f"{step} の外部の受理の確認・上限・監督の真偽が、すべて真ではない")
    if not (ext["local_records"] == names and isinstance(ext["local_record_sha256"], dict)
            and set(ext["local_record_sha256"]) == set(names)
            and ext["local_record_sha256"][claim_name(step, digest)] == hashlib.sha256(claim_bytes).hexdigest()):
        problems.append(f"{step} の外部の受理の手元の記録の名前・札の SHA-256")
    if tip is None or ext["canonical_state"] != "present" or ext["canonical_claim_tip"] != tip \
            or tip != record.get("shared_attempt_commit") \
            or ext["canonical_tip_tree"] != ["attempt.completed.json", "claim.json"]:
        problems.append(f"{step} の外部の受理の正本の札の先端・木")
    if not (isinstance(ext["external_json_sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", ext["external_json_sha256"])):
        problems.append(f"{step} の外部の受理の external.json の SHA-256")
    return problems


def verify_prior(git: Git, digest: str, prior: str, approval: dict, fixed: dict) -> tuple[list[str], dict | None]:
    """前の段の完了と外部の受理（verify_completed）に、この段の承認の記録の prior_acceptance（前の段の結果の独立の受理の審査の
    URL と、main の外部の受理の記録の SHA-256）を結ぶ。"""
    problems, record, raw_ext = verify_completed(git, digest, prior, approval, fixed)
    acc = (approval.get("prior_acceptance") or {}).get(prior) or {}
    if raw_ext is None or acc.get("external_sha256") != hashlib.sha256(raw_ext).hexdigest():
        problems.append(f"{prior} の外部の受理の記録の SHA-256 が、承認の記録の prior_acceptance と違う")
    return problems, record


def verify_completed(git: Git, digest: str, prior: str, approval: dict,
                     fixed: dict) -> tuple[list[str], dict | None, bytes | None]:
    """段が正本で完了し、外部の監督を含めて受理されたことを確かめる（#226 の形。ファイルの有無だけで通さない）。

    main の札（バイト）・結末（final_check を除いた形）・外部の受理の記録、承認の記録の prior_acceptance（受理の審査の URL と外部の
    受理の記録の SHA-256）、正本の札の先端・親子・木・中身、札の中身（段・状態・事前登録・承認・GO・測定の commit・環境・ファイル・
    道具）、公開の報告（容量は資源が固定の上限の中の形、smoke と本番は全確認 ok）。資源の生の値（final_check）は main に置かず、
    外部の受理の上限の真偽と、手元の原本の SHA-256 で結ぶ。
    """
    problems = []
    limits = limits_for(prior, fixed)
    try:
        prior_approval, prior_sha = load_approval(git, prior)
    except AttemptRefused:
        return [f"{prior} の承認の記録がない"], None, None
    for key in ("measurement_commit", "environment", "prereg_id", "prereg_sha256", "checked_files", "tool_files",
                "monitor_sha256", "contract_tests"):
        if prior_approval.get(key) != approval.get(key):
            problems.append(f"{prior} とこの段の承認の {key} が違う")
    if any(git.show("HEAD", f"{ATTEMPTS_REL}/{attempt_name(prior, digest, s)}") is not None
           for s in ATTEMPT_STATUSES if s != "completed"):
        problems.append(f"{prior} に完了のほかの結末がある")
    raw = git.show("HEAD", f"{ATTEMPTS_REL}/{attempt_name(prior, digest, 'completed')}")
    raw_claim = git.show("HEAD", f"{ATTEMPTS_REL}/{claim_name(prior, digest)}")
    raw_ext = git.show("HEAD", f"{ATTEMPTS_REL}/{external_name(prior, digest)}")
    if raw is None or raw_claim is None or raw_ext is None:
        return problems + [f"{prior} の完了の記録・札の記録・外部の受理の記録が HEAD にそろっていない"], None, raw_ext
    record = None
    try:
        record = json.loads(raw.decode("utf-8"))
        local_claim = json.loads(raw_claim.decode("utf-8"))
        ext = json.loads(raw_ext.decode("utf-8"))
        public = record["public"]
        shared, claim_commit = record["shared_attempt_commit"], local_claim["shared_claim_commit"]
        if not (set(record) == MAIN_RECORD_KEYS and record["step"] == prior and record["status"] == "completed"
                and record["prereg_sha256"] == digest and record["prereg_id"] == PREREG_ID
                and isinstance(record["sealed_sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", record["sealed_sha256"])
                and _public_ok(prior, public, digest, limits)):
            problems.append(f"{prior} の main の完了の記録の中身（final_check を除いた形）")
        claim_payload = {k: v for k, v in local_claim.items() if k != "shared_claim_commit"}
        want_claim = {"prereg_id": PREREG_ID, "prereg_sha256": digest, "step": prior, "status": "started",
                      "measurement_commit": approval.get("measurement_commit"), "approval_sha256": prior_sha,
                      "go": prior_approval.get("go"), "checked_files": approval.get("checked_files"),
                      "tool_files": approval.get("tool_files"), "environment": approval.get("environment"),
                      "git_config": GIT_SAFE_VALUES}
        if any(claim_payload.get(k) != v for k, v in want_claim.items()) or \
                set(claim_payload) != set(want_claim) | {"started_at", "head"}:
            problems.append(f"{prior} の札の中身（段・状態・事前登録・承認・GO・測定の commit・環境・ファイル・道具・git の保守）")
        approval_then = git.show(str(claim_payload.get("head")), f"{APPROVALS_REL}/study3_{prior}.json")
        if approval_then is None or hashlib.sha256(approval_then).hexdigest() != prior_sha:
            problems.append(f"{prior} を走らせた時の承認の記録が、今の承認の記録と違う")
        tip = git.remote_refs(CLAIM_REF_PREFIX).get(claim_ref(prior, digest))
        problems += external_problems(ext, step=prior, digest=digest, claim_bytes=raw_claim, record=record, tip=tip)
        if tip != shared:
            problems.append(f"{prior} の正本の札の先端が、記録の結末と違う")
        else:
            if _parents(git, shared) != [claim_commit] or _parents(git, claim_commit) != [str(claim_payload.get("head"))]:
                problems.append(f"{prior} の札と結末の commit の親子")
            if git.out("ls-tree", "--name-only", shared).split() != ["attempt.completed.json", "claim.json"] or \
                    git.out("ls-tree", "--name-only", claim_commit).split() != ["claim.json"]:
                problems.append(f"{prior} の札と結末の commit の木")
            blob = _blob_json(git, shared, "attempt.completed.json")
            claim_then = git.run("cat-file", "blob", f"{claim_commit}:claim.json")
            claim_now = git.run("cat-file", "blob", f"{shared}:claim.json")
            if blob != {k: v for k, v in record.items() if k != "shared_attempt_commit"}:
                problems.append(f"{prior} の正本の結末の中身")
            if claim_then.returncode != 0 or claim_now.stdout != claim_then.stdout or \
                    json.loads(claim_then.stdout) != claim_payload:
                problems.append(f"{prior} の正本の札の中身")
    except (KeyError, TypeError, ValueError, AttributeError, AttemptRefused):
        problems.append(f"{prior} の完了の記録の形")
    return problems, record, raw_ext


def verify_gate_pass(git: Git, prereg: dict) -> list[str]:
    """③ の前提：関門が有効に通過したこと（#226 の valid_pass）を、main の関門の 3 つの記録の SHA-256（事前登録に固定）、公開の
    報告、外部の受理、正本の関門の札の先端と結末の中身から、札の前に確かめる（事前登録の参照だけで済ませない）。"""
    pre = prereg["precondition_gate"]
    decl = G.CHECKED_FILES["declaration"][1]
    names = {"claim": G.claim_name("gate", decl), "attempt_completed_without_final_check":
             G.attempt_name("gate", decl, "completed"), "gate_external": f"gate-external-{decl}.json"}
    problems = []
    raws = {k: git.show("HEAD", f"{ATTEMPTS_REL}/{n}") for k, n in names.items()}
    if any(v is None for v in raws.values()):
        return ["関門の記録が main にそろっていない"]
    if {k: hashlib.sha256(v).hexdigest() for k, v in raws.items()} != pre["records_on_main_sha256"]:
        problems.append("main の関門の記録の SHA-256 が、事前登録に固定した値と違う")
    try:
        rec = json.loads(raws["attempt_completed_without_final_check"])
        ext = json.loads(raws["gate_external"])
        pub, want = rec["public"], pre["public_report"]
        if not (rec["status"] == "completed" and pub["pass"] is True and pub["pass"] == want["pass"]
                and pub["feasible_individuals"] == want["feasible_individuals"]
                and pub["short_counts"] == want["short_counts"]):
            problems.append("関門の公開の報告が、事前登録の前提（valid_pass）と違う")
        if not (ext["outcome_class"] == "accepted_completed" and ext["accepted"] is True):
            problems.append("関門の外部の受理が、受理した完了ではない")
        tip = git.remote_refs(G.CLAIM_REF_PREFIX).get(G.claim_ref("gate", decl))
        if tip is None or tip != rec["shared_attempt_commit"] or tip != pre["canonical_claim_tip"] \
                or ext["canonical_claim_tip"] != tip:
            problems.append("正本の関門の札の先端が、記録・事前登録と違う")
        elif _blob_json(git, tip, "attempt.completed.json") != {k: v for k, v in rec.items()
                                                                if k != "shared_attempt_commit"}:
            problems.append("正本の関門の結末の中身が、main の記録と違う")
    except (KeyError, TypeError, ValueError, AttributeError, AttemptRefused):
        problems.append("関門の記録の形")
    return problems


def _resources_ok(public: dict, limits: "G.Limits") -> bool:
    return (G._finite_in(public.get("peak_rss_bytes"), limits.rss_per_process)
            and G._finite_in(public.get("peak_rss_bytes_total"), limits.rss_total)
            and public["peak_rss_bytes"] <= public["peak_rss_bytes_total"]
            and G._finite_in(public.get("wall_seconds"), limits.wall_seconds)
            and G._finite_in(public.get("sealed_bytes"), limits.disk_bytes))


def _public_ok(prior: str, public: dict, digest: str, limits: "G.Limits") -> bool:
    """前の段の公開の報告の形（容量は固定の上限の中の資源の 4 つの量。新しい数の基準を置かない。smoke と本番は全確認 ok）。"""
    base = public.get("prereg_sha256") == digest and public.get("step") == prior and public.get("status") == "completed"
    if prior in CAPACITY_STEPS:
        return base and set(public) == {"prereg_sha256", "step", "status", *RESOURCE_KEYS} and _resources_ok(public, limits)
    if prior in ("smoke", "main"):
        return base and set(public) == {"prereg_sha256", "step", "status", "checks"} and \
            public["checks"] == {c: "ok" for c in CHECK_IDS}
    if prior == "analysis":
        return base and set(public) == {"prereg_sha256", "step", "status", "checks", "result_sha256"} and \
            public["checks"] == {c: "ok" for c in CHECK_IDS} and isinstance(public["result_sha256"], str) and \
            bool(re.fullmatch(r"[0-9a-f]{64}", public["result_sha256"]))
    return False


# ---- worker（fork した子のプロセス） -------------------------------------------------------------------------------

def load_tools(root: Path):
    """③ の測定・確認・解析の部品を読む。Core（anima_ll）は、その作業木の src から読まれていなければならない（OP2 で照合）。"""
    src = str(root / "src")
    if sys.path[:1] != [src]:
        sys.path.insert(0, src)
    name = "study3_checks_0045"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, root / EXP_REL / "study3_checks.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    checks = sys.modules[name]
    return SimpleNamespace(checks=checks, analysis=checks.AN, measure=checks.M)


def measure_seed(tools, seed: int, plan) -> dict:
    return tools.measure.measure_individual(seed, plan)


def current_identity(root: Path, checked_files: dict) -> dict:
    return {"checked_files": {n: G.sha256_file(root / rel) for n, (rel, _d) in checked_files.items()},
            "tool_files": tool_file_hashes(root), "environment": G.current_environment(), "src": G.src_digest(root)}


def _record_meta(step: str, seed: int, prep_meta: dict) -> dict:
    return {"experiment": EXPERIMENT, "step": step, "seed": seed, "prereg_sha256": prep_meta["prereg_sha256"],
            "checked_files": prep_meta["checked_files"], "tool_files": prep_meta["tool_files"],
            "measurement_commit": prep_meta["measurement_commit"]}


def _children() -> dict:
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    return {"maxrss_kib": children.ru_maxrss, "cpu_seconds": children.ru_utime + children.ru_stime}


def _finish_worker(sealed, failed: dict, extra: dict | None = None) -> None:
    names = [c for c in CHECK_IDS if failed.get(c)]
    sealed.write("worker_result.json", {"status": "invalid" if names else "valid", "failed_checks": names,
                                         "details": {k: failed[k] for k in names}, **(extra or {}),
                                         "children_rusage": _children()})


def measure_worker(step: str, decl: dict, fixed: dict, seeds, sealed, ctx: "Context", prep_meta: dict) -> None:
    """測定の段：1 個体ずつ走らせて封印し、書いたバイトを読み直して確認し、記録を手放す。子のプロセスは作らない。"""
    tools = ctx.load_tools(ctx.root)
    failed: dict[str, list[str]] = defaultdict(list)
    if not G.core_location_ok(ctx.root):
        failed["OP2"].append("Core（anima_ll）がこの作業木の src から読まれていない")
    plan = tools.measure.plan_from(decl, fixed)
    exp = tools.checks.make_expected(plan, step, seeds, forbidden_for(step, fixed), PREREG_SHA256,
                                     checked_hashes(ctx.checked_files), prep_meta["tool_files"],
                                     prep_meta["measurement_commit"])
    for seed in seeds:
        raw = ctx.measure(tools, seed, plan)
        blob = record_bytes(_record_meta(step, seed, prep_meta), raw)
        del raw
        sealed.write(individual_name(seed), blob)
        del blob
        saved = read_record((sealed.path / individual_name(seed)).read_bytes())     # 書いたバイトから確かめる
        for name, why in tools.checks.check_individual(saved, seed, exp).items():
            failed[name] += [f"{seed}：{w}" for w in why]
        del saved                                          # 記録は個体ごとに手放す（全記録を持ち続けない）
    written = sorted(p.name for p in sealed.path.iterdir() if p.name.startswith("individual_"))
    if written != sorted(individual_name(s) for s in seeds):
        failed["records"].append("封印の個体の記録の組が、段の seed とちょうど同じではない（欠け・重複・余分）")
    if current_identity(ctx.root, ctx.checked_files) != prep_meta["identity"]:
        failed["OP2"].append("走らせている間に、照合したファイル・道具・環境・src が変わった")
    _finish_worker(sealed, failed)


class InputChanged(Exception):
    """解析の二巡目・三巡目に読み直した記録のバイトが、一巡目と違う。"""


def analysis_worker(step: str, decl: dict, fixed: dict, seeds, sealed, ctx: "Context", prep_meta: dict) -> None:
    """解析の段（#228 の審査 6331820300 の A の順）：

    1. 全 200 個体の技術の確認（記録の形・meta・OP2〜OP12・OP13 の数え直し・OP14）と、記録の組・本番の封印の SHA-256・道具の
       同一性。現象の量の関数を一切呼ばない。一つでも合わなければ無効で、ここで終える
    2. すべて通ったときだけ、OP13 の算術の照合（非公開の中間だけ。値を残さない）。一つでも合わなければ無効で、ここで終える
    3. すべて通ったときだけ、量・判定・記述を計算し、結果の本体を封印に書く（公開しない。公開の報告には SHA-256 だけ）
    二巡目・三巡目は、一巡目に読んだバイトの SHA-256 と同じことを確かめてから使う（違えば無効。量を残さない）。
    """
    tools = ctx.load_tools(ctx.root)
    source = Path(prep_meta["analysis_input"])
    failed: dict[str, list[str]] = defaultdict(list)
    if not G.core_location_ok(ctx.root):
        failed["OP2"].append("Core（anima_ll）がこの作業木の src から読まれていない")
    plan = tools.measure.plan_from(decl, fixed)
    exp = tools.checks.make_expected(plan, "main", seeds, forbidden_for("main", fixed), PREREG_SHA256,
                                     checked_hashes(ctx.checked_files), prep_meta["tool_files"],
                                     prep_meta["measurement_commit"])
    first_sha: dict[int, str] = {}

    def read(seed: int) -> dict:
        path = source / individual_name(seed)
        if path.is_symlink() or not path.is_file():
            raise ValueError("本番の個体の記録が通常のファイルではない")
        blob = path.read_bytes()
        sha = hashlib.sha256(blob).hexdigest()
        if seed in first_sha and first_sha[seed] != sha:
            raise InputChanged(f"{seed}")
        first_sha.setdefault(seed, sha)
        return read_record(blob)

    def sealed_and_identity_ok() -> bool:
        ok = True
        if G.Sealed(source, 0).digest() != prep_meta["main_sealed_sha256"]:
            failed["records"].append("本番の封印の SHA-256 が、正本の本番の結末と違う（読んでいる間に変わった）")
            ok = False
        if current_identity(ctx.root, ctx.checked_files) != prep_meta["identity"]:
            failed["OP2"].append("走らせている間に、照合したファイル・道具・環境・src が変わった")
            ok = False
        return ok

    for seed in seeds:                                     # 一巡目：技術の確認だけ（量の関数を呼ばない）
        try:
            data = read(seed)
        except (OSError, ValueError, EOFError):
            failed["records"].append(f"{seed}：本番の記録を読めない")
            continue
        for name, why in tools.checks.check_individual(data, seed, exp).items():
            failed[name] += [f"{seed}：{w}" for w in why]
        del data
    names = sorted(p.name for p in source.iterdir() if p.name.startswith("individual_"))
    if names != sorted(individual_name(s) for s in seeds):
        failed["records"].append("本番の個体の記録の組が、本番の seed とちょうど同じではない")
    if not sealed_and_identity_ok() or any(failed.values()):
        _finish_worker(sealed, failed, {"stage": "technical"})          # 無効：量を計算しない
        return
    try:
        for seed in seeds:                                 # 二巡目：OP13 の算術の照合（非公開の中間だけ）
            why = tools.checks.arithmetic_problems(read(seed)["run"], exp)
            if why:
                failed["OP13"] += [f"{seed}：{w}" for w in why]
    except (InputChanged, OSError, ValueError, EOFError):
        failed["records"].append("二巡目に読み直した本番の記録が、一巡目と違うか読めない")
    if not sealed_and_identity_ok() or any(failed.values()):
        _finish_worker(sealed, failed, {"stage": "arithmetic"})         # 無効：部分の量を残さない
        return
    try:
        individuals = {seed: tools.analysis.individual(read(seed)["run"]) for seed in seeds}   # 三巡目：量
    except (InputChanged, OSError, ValueError, EOFError):
        failed["records"].append("三巡目に読み直した本番の記録が、一巡目と違うか読めない")
        _finish_worker(sealed, failed, {"stage": "quantities"})
        return
    if not sealed_and_identity_ok():
        _finish_worker(sealed, failed, {"stage": "quantities"})
        return
    result = tools.analysis.aggregate(individuals, tools.analysis.load_prereg())
    del individuals
    sealed.write("analysis_result.json", result)
    _finish_worker(sealed, failed, {"stage": "done", "result_sha256": sealed.written["analysis_result.json"]})


WORKERS = {"capacity": measure_worker, "capacity2": measure_worker, "smoke": measure_worker, "main": measure_worker,
           "analysis": analysis_worker}


def _worker_child(step, decl, fixed, seeds, sealed, ctx, prep_meta, log_path: Path) -> None:
    """fork した子の入口（関門と同じ）。標準出力・標準エラーを封印の場所のログに向け、OS の上限を置き、os._exit で抜ける。"""
    code = 4
    try:
        os.setpgid(0, 0)
        sys.dont_write_bytecode = True
        fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.dup2(fd, 1)
        os.dup2(fd, 2)
        os.close(fd)
        sys.stdout = os.fdopen(1, "w", closefd=False)
        sys.stderr = os.fdopen(2, "w", closefd=False)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (sealed.research_limit, sealed.research_limit))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        ctx.workers[step](step, decl, fixed, seeds, sealed, ctx, prep_meta)
        code = 0
    except BaseException as exc:          # noqa: BLE001 — 子の中の例外は、封印した技術の記録にだけ書く
        category = "resource_limit" if isinstance(exc, (ResourceLimitExceeded, MemoryError)) or \
            getattr(exc, "errno", None) == 27 else "exception"
        code = 3 if category == "resource_limit" else 4
        sealed.write_small("worker_failure.json", {"category": category, "error": repr(exc),
                                                    "traceback": traceback.format_exc(limit=12)})
    finally:
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        finally:
            os._exit(code)


@dataclass
class Monitored(G.Monitored):
    remaining_after_kill: int = 0     # 止めた後にも群れに残っていたプロセスの数（止めた数 remnants とは別に数える）


def _stop_group(ctx: "Context", pgid: int) -> int:
    """群れを SIGKILL で止め、少し待って、なお残るプロセスの数を返す（止めた数と、実際に残った数を分ける）。"""
    G._kill_group(pgid)
    for _ in range(50):
        if not ctx.group_pids(pgid):
            return 0
        time.sleep(0.02)
    return len(ctx.group_pids(pgid))


def run_worker_monitored(step, decl, fixed, seeds, sealed, ctx: "Context", prep_meta: dict, limits: "G.Limits",
                         deadline: float) -> Monitored:
    """関門の run_worker_monitored と同じ見張り（群れの RSS の最大と和・封印の大きさ・時間）。上限を超えたら群れを止める。"""
    sys.stdout.flush()
    sys.stderr.flush()
    log_path = sealed.path / "worker_output.log"
    pid = os.fork()
    if pid == 0:
        _worker_child(step, decl, fixed, seeds, sealed, ctx, prep_meta, log_path)
    peak_seen, total_seen, foreign = 0, 0, set()
    try:
        while True:
            done, status, usage = os.wait4(pid, os.WNOHANG)
            if done == pid:
                remnants = ctx.group_pids(pid)
                remaining = _stop_group(ctx, pid) if remnants else 0
                worker_peak = max(usage.ru_maxrss * 1024, peak_seen)
                if os.WIFSIGNALED(status):
                    return Monitored("died", None, os.WTERMSIG(status), worker_peak, total_seen, len(foreign),
                                     len(remnants), remaining_after_kill=remaining)
                return Monitored("finished", os.WEXITSTATUS(status), None, worker_peak, total_seen, len(foreign),
                                 len(remnants), remaining_after_kill=remaining)
            pids, peak, total = ctx.group_memory(pid)
            foreign |= {p for p in pids if p != pid}
            total_now = total + ctx.self_rss()
            peak_seen, total_seen = max(peak_seen, peak), max(total_seen, total_now)
            if ctx.poll_hook is not None:
                ctx.poll_hook()
            reason = ""
            if peak > limits.rss_per_process or ctx.self_peak() > limits.rss_per_process:
                reason = "プロセスの RSS"
            elif total_now > limits.rss_total:
                reason = "全プロセスの RSS の和"
            elif G.dir_bytes(sealed.path) > limits.disk_bytes:
                reason = "封印の記録の大きさ"
            elif ctx.clock() > deadline:
                reason = "時間"
            if reason:
                G._kill_group(pid)
                _, status, usage = os.wait4(pid, 0)
                remaining = _stop_group(ctx, pid)
                return Monitored("killed_limit", None, signal.SIGKILL, max(usage.ru_maxrss * 1024, peak_seen),
                                 total_seen, len(foreign), 0, reason, remaining_after_kill=remaining)
            time.sleep(ctx.poll_seconds)
    except BaseException:
        G._kill_group(pid)
        try:
            os.wait4(pid, 0)
        except ChildProcessError:
            pass
        raise


# ---- 走らせる段（supervisor） -----------------------------------------------------------------------------------

@dataclass
class Context:
    """走らせる段の部品。契約テストは、ここを差し替えて、seed に触れずに論理を確かめる（コマンドの口からは差し替えられない）。"""

    git: Git
    root: Path = ROOT
    attempts_dir: Path = ATTEMPTS_DIR
    checked_files: dict = field(default_factory=lambda: dict(CHECKED_FILES))
    canonical: Callable[[Git], None] = G.canonical_check
    seed_scan: Callable[[Git, int, int], list] = G.scan_seed_mentions
    load_tools: Callable = load_tools
    measure: Callable = measure_seed
    workers: dict = field(default_factory=lambda: dict(WORKERS))
    fetch: Callable[[Git], None] = fetch_claims
    gate_pass: Callable[[Git, dict], list[str]] = verify_gate_pass
    old_capacity: Callable[[Git, Path], list[str]] = old_capacity_problems
    launch_check: Callable[[Git, str, str, str, str, str | None], list[str]] = launch_problems
    launch_token: str | None = None
    analysis_input: Path | None = None
    clock: Callable[[], float] = time.monotonic
    poll_seconds: float = G.POLL_SECONDS
    poll_hook: Callable[[], None] | None = None
    group_memory: Callable[[int], tuple[list[int], int, int]] = G.group_memory
    group_pids: Callable[[int], list[int]] = G._proc_group
    self_rss: Callable[[], int] = G.self_rss_bytes
    self_peak: Callable[[], int] = G.self_peak_bytes
    children_peak: Callable[[], int] = G.children_peak_bytes


@dataclass
class Outcome:
    status: str
    public: dict | None
    exit_code: int


def public_report(step: str, digest: str, status: str, *, failed_checks: list[str] | None = None,
                  category: str | None = None, resources: dict | None = None, result_sha256: str | None = None) -> dict:
    """公開する出力だけを組み立てる（固定の設計の execution_rules）。ほかの欄を入れる口はない。

    - 容量：完了なら最大 RSS・時間・記録の大きさだけ（無効は状態だけ）。smoke と本番：確認ごとの ok・fail だけ（現象の量なし）
    - 解析：完了なら確認の ok と、封印した結果の SHA-256 だけ（結果の本体は、外部の受理の後の --publish で別に出す）。無効なら
      確認ごとの ok・fail だけ（量を計算しない）
    - 失敗：区分だけ
    """
    out = {"prereg_sha256": digest, "step": step, "status": status}
    if status == "failed":
        if category not in FAILURE_CATEGORIES:
            raise ValueError("失敗の区分")
        return out | {"category": category}
    if status not in ("completed", "invalid"):
        raise ValueError("状態")
    if step in CAPACITY_STEPS:
        return out | ({k: resources[k] for k in RESOURCE_KEYS} if status == "completed" else {})
    checks = {c: ("fail" if c in (failed_checks or []) else "ok") for c in CHECK_IDS}
    if status == "completed" and any(v == "fail" for v in checks.values()):
        raise ValueError("完了なのに不成立の確認がある")
    out["checks"] = checks
    if step == "analysis" and status == "completed":
        if not (isinstance(result_sha256, str) and re.fullmatch(r"[0-9a-f]{64}", result_sha256)):
            raise ValueError("解析の結果の SHA-256")
        out["result_sha256"] = result_sha256
    return out


@dataclass
class Prepared:
    seeds: range
    files: dict
    tools: dict
    environment: dict
    head: str
    approval: dict
    approval_sha256: str
    limits: "G.Limits"
    meta: dict
    git_config: dict | None = None


def git_config_of(git) -> dict | None:
    """道具の git の自動の保守の実効の値（§8）。決めた値とちょうど同じときだけ返し、ほかは None（呼ぶ側が拒否する）。"""
    values = getattr(git, "maintenance_values", None)
    got = values() if callable(values) else None
    return dict(got) if got == GIT_SAFE_VALUES else None


def prepare(step: str, fixed: dict, digest: str, out_dir: Path, ctx: Context, *, for_launch: bool = False) -> Prepared:
    """札の前のすべての照合。どれかに当たれば AttemptRefused（seed に触れない・札を作らない）。

    最初に、道具の git で自動の保守が実効で止まっていることを確かめる（最初の fetch の前。§8）。for_launch は、起動側
    （monitor_0045.py launch）が起動の札を取る前に同じ照合を行うときだけ真にする（起動の札そのものの照合だけを除く）。
    """
    git_config = git_config_of(ctx.git)
    if git_config is None:
        raise AttemptRefused("道具の git で自動の gc・保守・fsmonitor が止まっていると確かめられない（最初の fetch の前）")
    seeds = step_seeds(step, fixed)
    files = G.check_files(ctx.root, ctx.checked_files)
    if files["preregistration"] != digest:
        raise DeclarationMismatch("渡された事前登録のハッシュが、照合したファイルと違う")
    ctx.canonical(ctx.git)
    head = ctx.git.check_checkout()
    ctx.fetch(ctx.git)
    tools = tool_file_hashes(ctx.root)
    environment = G.current_environment()
    approval, approval_sha = load_approval(ctx.git, step)
    prereg = json.loads((ctx.root / PREREG_REL).read_text(encoding="utf-8"))
    problems = ctx.gate_pass(ctx.git, prereg)
    problems += check_approval(approval, step=step, digest=digest, files=files, tools=tools, environment=environment,
                               seeds=seeds, git=ctx.git, head=head)
    if step in OLD_STATE_STEPS:
        problems += ctx.old_capacity(ctx.git, ctx.attempts_dir)        # 旧容量の状態（§5）
    if step in LAUNCH_STEPS and not for_launch:                        # 起動の札（§7）。承認の記録の monitor と結ぶ
        problems += ctx.launch_check(ctx.git, head, approval_sha, approval.get("monitor_sha256"), digest,
                                     ctx.launch_token)
    main_record = None
    for prior in PRIOR[step]:
        found, record = verify_prior(ctx.git, digest, prior, approval, fixed)
        problems += found
        if prior == "main":
            main_record = record
    if problems:
        raise AttemptRefused(f"承認の記録・正本の記録が合わない：{problems}")
    if step in MEASURE_STEPS:
        unknown = G.check_seed_mentions(ctx.seed_scan(ctx.git, seeds[0], seeds[-1]), approval["seed_recheck"])
        if unknown:
            raise AttemptRefused(f"seed の範囲の照合で、承認にない出現がある：{sorted({p for p, _n in unknown})}")
    root, out = ctx.root.resolve(), out_dir.resolve()
    if out == root or root in out.parents:
        raise AttemptRefused("--out は作業木の外に置く")
    if out.exists() and any(out.iterdir()):
        raise AttemptRefused("--out に前のファイルがある")
    analysis_input = None
    if step == "analysis":
        src = ctx.analysis_input
        if src is None or src.is_symlink() or not src.is_dir():
            raise AttemptRefused("--input（本番の封印の場所。実のディレクトリ）がない")
        analysis_input = src.resolve()
        if out == analysis_input or analysis_input in out.parents or out in analysis_input.parents:
            raise AttemptRefused("--out と --input を重ねない")
        if any(p.is_symlink() or not p.is_file() for p in analysis_input.iterdir()):
            raise AttemptRefused("--input に通常のファイルでないものがある")
        if G.Sealed(analysis_input, 0).digest() != main_record["sealed_sha256"]:
            raise AttemptRefused("--input の封印の SHA-256 が、正本の本番の結末と違う")
    blocked = STEPS[STEPS.index(step):]                  # その段と後の段の札・結末があれば走らない
    in_head = ctx.git.out("ls-tree", "--name-only", "HEAD", f"{ATTEMPTS_REL}/").splitlines()
    local = [p.name for p in ctx.attempts_dir.iterdir()] if ctx.attempts_dir.is_dir() else []
    if any(step_record_pattern(s).match(Path(n).name) for s in blocked for n in in_head + local):
        raise AttemptRefused("この段か後の段の札・結末が、手元か main にもうある（事前登録の版に依らない）")
    refs = [r for r in ctx.git.remote_refs("refs/heads/claims") if len(r.split("/")) > 3 and "0045" in r.split("/")[3]]
    if any(not (CLAIM_REF_FORM.match(r) or G.CLAIM_REF_FORM.match(r)) for r in refs):
        raise AttemptRefused("正本に、関門と ③ の道具の形でない 0045 の札がある（独立審査が扱う）")
    if any(r.startswith(f"{CLAIM_REF_PREFIX}/{s}/") for r in refs for s in blocked):
        raise AttemptRefused("この段か後の段の共有の札が正本にもうある（事前登録の版・別の計算機・別の checkout に依らない）")
    stray = ctx.git.stray_files("src", *sorted({str(Path(t).parent) for t in TOOL_FILES}))
    if stray:
        raise AttemptRefused("src か道具の場所に、追跡されないファイルがある（ignored を含む。__pycache__ を除く）")
    ctx.canonical(ctx.git)                               # 札の直前に、正本と main をもう一度照らす
    if ctx.git.check_checkout() != head:
        raise AttemptRefused("照合のあいだに正本の main が動いた")
    identity = {"checked_files": files, "tool_files": tools, "environment": environment, "src": G.src_digest(ctx.root)}
    meta = {"prereg_sha256": digest, "checked_files": files, "tool_files": tools,
            "measurement_commit": approval["measurement_commit"], "identity": identity,
            "analysis_input": None if analysis_input is None else str(analysis_input),
            "main_sealed_sha256": None if main_record is None else main_record["sealed_sha256"]}
    return Prepared(seeds, files, tools, environment, head, approval, approval_sha, limits_for(step, fixed), meta,
                    git_config)


def run_step(step: str, decl: dict, fixed: dict, digest: str, out_dir: Path, ctx: Context) -> Outcome:
    """照合 → 共有の札 → 手元の札 → worker（見張り）→ 資源の再確認 → 封印と最終の資源 → 正本への結末 → 手元の記録と公開。"""
    prep = prepare(step, fixed, digest, out_dir, ctx)
    limits = prep.limits
    payload = {"prereg_id": PREREG_ID, "prereg_sha256": digest, "step": step, "status": "started",
               "started_at": G._now(), "measurement_commit": prep.approval["measurement_commit"], "head": prep.head,
               "approval_sha256": prep.approval_sha256, "go": prep.approval["go"], "checked_files": prep.files,
               "tool_files": prep.tools, "environment": prep.environment, "git_config": prep.git_config}
    ref = claim_ref(step, digest)
    claim_commit = ctx.git.commit_files({"claim.json": G._json_bytes(payload)}, prep.head,
                                        f"claim 0045 study3 {step} {digest}")
    state = G._create_shared_claim(ctx, claim_commit, ref)
    if state == "rejected":
        raise AttemptRefused("共有の札を正本に作れなかった（既にあるか、拒まれた）。走らせない")
    if state == "unknown":
        _write_unconfirmed(step, digest, ctx, None, "共有の札の push の成否が分からない。独立審査が正本を照合する。"
                                                    "走らせ直さない", {"claim_commit": claim_commit})
        return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)
    times = sealed = None
    try:                                                   # ここから先は一度だけの試み。結末を一つだけ残す
        times = G.Deadlines.start(ctx.clock(), limits)
        sealed = G.Sealed(out_dir / "sealed", limits.disk_bytes)
        G.write_exclusive(ctx.attempts_dir / claim_name(step, digest), {**payload, "shared_claim_commit": claim_commit})
        sealed.open()
        mon = run_worker_monitored(step, decl, fixed, prep.seeds, sealed, ctx, prep.meta, limits, times.worker)
        log = sealed.path / "worker_output.log"
        if log.exists():
            os.chmod(log, 0o400)
        at_worker_end = G.measured_resources(mon, sealed, ctx, ctx.clock() - times.t0)
        sealed.write_small("supervisor_resources.json", {"monitor": mon.__dict__, "at_worker_end": at_worker_end})
        if mon.status == "killed_limit" or (mon.status == "finished" and mon.exit_code == 3) or \
                G.over_limits(at_worker_end, limits) or ctx.clock() > times.worker:
            return _finish_failed(step, digest, "resource_limit", sealed, ctx, claim_commit, ref, times,
                                  {"monitor": mon.__dict__, "at_worker_end": at_worker_end})
        if mon.status != "finished" or mon.exit_code != 0:
            return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref, times,
                                  {"monitor": mon.__dict__})
        result = json.loads((sealed.path / "worker_result.json").read_text(encoding="utf-8"))
        children = result.get("children_rusage") or {}
        if mon.foreign_pids_seen or mon.remnants or mon.remaining_after_kill or children.get("maxrss_kib", 1) != 0:
            return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref, times,
                                  {"monitor": mon.__dict__, "reason": "研究の本体が想定外の子のプロセスを作った"})
        status = "completed" if result["status"] == "valid" else "invalid"
        return _settle(step, digest, status, result, mon, sealed, ctx, claim_commit, ref, times, limits, at_worker_end)
    except BaseException as exc:          # noqa: BLE001 — 札の後の例外（中断を含む）は失敗として結末を残す
        times = times or G.Deadlines.start(ctx.clock(), limits)
        sealed = sealed or G.Sealed(out_dir / "sealed", limits.disk_bytes)
        return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref, times,
                              {"supervisor_error": repr(exc), "traceback": traceback.format_exc(limit=12)})


def _settle(step, digest, status, result, mon, sealed, ctx, claim_commit, ref, times, limits, at_worker_end) -> Outcome:
    """完了・無効の前の、封印の SHA-256 と資源の最終の確かめ（関門の _settle と同じ）。"""
    try:
        seal = sealed.digest()
    except BaseException as exc:          # noqa: BLE001
        return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref, times,
                              {"reason": "封印の SHA-256 を計算できなかった", "error": repr(exc)})
    resources = G.merge_peaks(at_worker_end, G.measured_resources(mon, sealed, ctx, ctx.clock() - times.t0))
    exceeded = G.over_limits(resources, limits)
    if exceeded or times.end - ctx.clock() < MIN_STEP_SECONDS:
        return _finish_failed(step, digest, "resource_limit", sealed, ctx, claim_commit, ref, times,
                              {"reason": f"封印の後の資源の確かめ（{exceeded or '時間'}）", "before_commit": resources})
    result_sha = None
    if step == "analysis" and status == "completed":           # 結果の本体は読まない（封印のまま）。SHA-256 だけを結ぶ
        result_sha = G.sha256_file(sealed.path / "analysis_result.json")
        if result_sha != result.get("result_sha256"):
            return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref, times,
                                  {"reason": "解析の結果の SHA-256 が worker の記録と違う"})
    public = public_report(step, digest, status, failed_checks=result["failed_checks"], resources=resources,
                           result_sha256=result_sha)

    def final() -> dict:
        now = G.merge_peaks(resources, G.measured_resources(mon, sealed, ctx, ctx.clock() - times.t0))
        return {**now, "measured_at": "after_push"}

    return _finish(step, digest, status, public, sealed, ctx, claim_commit, ref, times, seal=seal, final=final,
                   limits=limits)


def _finish_failed(step, digest, category, sealed, ctx, claim_commit, ref, times, technical) -> Outcome:
    sealed.write_small("supervisor_failure.json", {"category": category, **technical})
    return _finish(step, digest, "failed", public_report(step, digest, "failed", category=category), sealed, ctx,
                   claim_commit, ref, times)


def _write_unconfirmed(step, digest, ctx, seal, note, extra: dict | None = None) -> None:
    try:
        G.write_exclusive(ctx.attempts_dir / attempt_name(step, digest, "unconfirmed"),
                          {"prereg_id": PREREG_ID, "prereg_sha256": digest, "step": step, "status": "unconfirmed",
                           "recorded_at": G._now(), "sealed_sha256": seal, "note": note, **(extra or {})})
    except BaseException:                 # noqa: BLE001
        pass


def _finish(step, digest, status, public, sealed, ctx, claim_commit, ref, times, *, seal=None,
            final: Callable[[], dict] | None = None, limits=None) -> Outcome:
    """結末を正本の札に、札の commit からの比較と交換で書く（関門の _finish と同じ手順・同じ期限の扱い）。"""
    if status == "failed":
        try:
            seal = sealed.digest() if sealed.path.exists() else None
        except BaseException:             # noqa: BLE001
            seal = None
    elif not (isinstance(seal, str) and final is not None and limits is not None):
        return _finish_failed(step, digest, "exception", sealed, ctx, claim_commit, ref, times,
                              {"reason": "封印の SHA-256 か最終の確かめがないまま、完了・無効を書こうとした"})
    record = {"prereg_id": PREREG_ID, "prereg_sha256": digest, "step": step, "status": status,
              "recorded_at": G._now(), "public": public, "sealed_sha256": seal}
    deadline = times.fail if status == "failed" else times.end

    def left() -> float:
        return deadline - ctx.clock()

    def out_of_time(reason: str) -> Outcome:
        if status != "failed":
            return _finish_failed(step, digest, "resource_limit", sealed, ctx, claim_commit, ref, times,
                                  {"reason": reason})
        _write_unconfirmed(step, digest, ctx, seal, "失敗の結末を書く余裕の時間も過ぎた。走らせ直さない")
        return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)

    if left() < MIN_STEP_SECONDS:
        return out_of_time("結末の確定の期限を過ぎた")
    try:
        claim_blob = ctx.git.out_bytes("cat-file", "blob", f"{claim_commit}:claim.json", timeout=left())
        candidate = ctx.git.commit_files({"claim.json": claim_blob, f"attempt.{status}.json": G._json_bytes(record)},
                                         claim_commit, f"attempt 0045 study3 {step} {digest} {status}", time_left=left)
    except DeadlineExceeded:
        return out_of_time("結末の commit を期限の中で作れなかった")
    except BaseException:                 # noqa: BLE001
        if left() < MIN_STEP_SECONDS:
            return out_of_time("結末の commit を期限の中で作れなかった")
        _write_unconfirmed(step, digest, ctx, seal, "結末の commit を作れなかった。走らせ直さない")
        return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)
    if left() < MIN_STEP_SECONDS:
        return out_of_time("結末の確定の期限を過ぎた")
    try:
        pushed = ctx.git.push_update(candidate, ref, claim_commit, timeout=left())
    except BaseException:                 # noqa: BLE001
        pushed = False
    tip = candidate if pushed else None
    if pushed and left() < 0:
        pushed = False
    elif not pushed:
        try:
            tip = G._remote_tip(ctx.git, ref, timeout=min(G.REMOTE_TIP_TIMEOUT, times.fail - ctx.clock()))
        except BaseException:             # noqa: BLE001
            tip = "unknown"
        if tip == candidate and left() >= 0:
            pushed = True
    if not pushed:
        if tip == claim_commit and status != "failed" and left() < MIN_STEP_SECONDS:
            return out_of_time("結末の確定の期限の中で正本に書けなかった")
        note = (G.UNCONFIRMED_AFTER_PUSH if tip == candidate else
                "正本に結末を書けたか確かめられなかった。独立審査が封印した結果と正本を照合する。走らせ直さない")
        _write_unconfirmed(step, digest, ctx, seal, note, {"shared_attempt_commit": candidate})
        return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)
    local = {**record, "shared_attempt_commit": candidate}
    if status != "failed":
        try:
            check = final()
            exceeded = G.over_limits(check, limits) or ("wall_seconds" if left() < 0 else "")
        except BaseException:             # noqa: BLE001
            check, exceeded = None, "final_check"
        if exceeded:
            _write_unconfirmed(step, digest, ctx, seal, G.UNCONFIRMED_AFTER_PUSH,
                               {"shared_attempt_commit": candidate, "final_check": check, "exceeded": exceeded})
            return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)
        local["final_check"] = check
    try:
        if status != "failed" and left() < 0:
            raise DeadlineExceeded("手元の記録の前に期限を過ぎた")
        G.write_exclusive(ctx.attempts_dir / attempt_name(step, digest, status), local)
        if status != "failed":
            G.write_exclusive(sealed.path.parent / "public_report.json", public)
    except DeadlineExceeded:
        _write_unconfirmed(step, digest, ctx, seal, G.UNCONFIRMED_AFTER_PUSH,
                           {"shared_attempt_commit": candidate, "final_check": local.get("final_check")})
        return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)
    except BaseException:                 # noqa: BLE001 — 手元の結末・公開の報告を書けなければ、成功を返さない
        _write_unconfirmed(step, digest, ctx, seal, "正本に結末を書いた後、手元の結末の記録か公開の報告を書けなかった。"
                                                    "走らせ直さない", {"shared_attempt_commit": candidate})
        return Outcome("unconfirmed", None, EXIT_UNCONFIRMED)
    code = {"completed": EXIT_DONE, "invalid": EXIT_INVALID, "failed": EXIT_FAILED}[status]
    return Outcome(status, public, code)


def publish_result(analysis_sealed: Path, dest: Path, fixed: dict, digest: str, ctx: Context) -> dict:
    """解析の結果の本体の公開（#228 の審査 6331820300 の C・6335261217 の 2。走らせる段とは別の明示の処理。seed・脳を使わない）。

    この checkout が正本の main と同じ（check_checkout：origin/main を取り直して HEAD と同じ、変更なし。未統合の branch からは
    出さない）で、その main に解析の札・結末（final_check を除いた形）・外部の受理（accepted_completed）があり、正本の札の先端と
    結び付くことを確かめる。外部の受理の記録が main にあることは、独立の結果の受理の後に統合されたことを意味する（Claude は
    統合しない）。封印の SHA-256 と結果の本体の SHA-256 が記録と同じときだけ、書く直前に main を取り直して HEAD と外部の受理の
    記録が変わっていないことを確かめてから、結果のバイトをそのまま --out（作業木の外の、まだないファイル）に書く。
    """
    files = G.check_files(ctx.root, ctx.checked_files)
    if files["preregistration"] != digest:
        raise DeclarationMismatch("事前登録のハッシュが、照合したファイルと違う")
    ctx.canonical(ctx.git)
    head = ctx.git.check_checkout()
    ctx.fetch(ctx.git)
    approval, _sha = load_approval(ctx.git, "analysis")
    problems, record, raw_ext = verify_completed(ctx.git, digest, "analysis", approval, fixed)
    if problems:
        raise AttemptRefused(f"解析の完了・外部の受理が main で確かめられない：{problems}")
    src = analysis_sealed
    root, out = ctx.root.resolve(), dest.resolve()
    if src.is_symlink() or not src.is_dir() or any(p.is_symlink() or not p.is_file() for p in src.iterdir()):
        raise AttemptRefused("--input（解析の封印の場所）が実のディレクトリと通常のファイルではない")
    if out.exists() or out == root or root in out.parents:
        raise AttemptRefused("--out は作業木の外の、まだないファイルにする")
    if G.Sealed(src, 0).digest() != record["sealed_sha256"]:
        raise AttemptRefused("解析の封印の SHA-256 が、正本の解析の結末と違う")
    blob = (src / "analysis_result.json").read_bytes()
    sha = hashlib.sha256(blob).hexdigest()
    if sha != record["public"]["result_sha256"]:
        raise AttemptRefused("結果の本体の SHA-256 が、正本の解析の結末と違う")
    if ctx.git.check_checkout() != head or \
            ctx.git.show("HEAD", f"{ATTEMPTS_REL}/{external_name('analysis', digest)}") != raw_ext:
        raise AttemptRefused("書く直前に、正本の main か外部の受理の記録が変わった")
    G.write_exclusive(out, blob)
    return {"prereg_sha256": digest, "status": "published", "result_sha256": sha}


def load_prereg(path: Path = ROOT / PREREG_REL, expected_sha256: str | None = PREREG_SHA256) -> tuple[dict, str]:
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        raise DeclarationMismatch(f"事前登録のハッシュ {digest} が、固定した {expected_sha256} と違う")
    return json.loads(raw.decode("utf-8")), digest


def main(argv: list[str] | None = None, *, ctx: Context | None = None) -> int:
    """終了の値：0 ＝ 有効に完走（--publish では書き出した）、2 ＝ 走らせない（札の前）、3 ＝ 無効、4 ＝ 失敗、5 ＝ 未確定。

    標準出力に出すのは、正本で確定した公開の報告だけ。失敗は区分だけ、未確定は状態だけ。例外の本文・進捗・件数・時間を出さない。
    --publish は、走らせる段とは別の、解析の結果の本体の明示の公開（publish_result）。
    キーワードの引数は契約テストのためだけ（コマンドの口からは差し替えられない）。
    """
    parser = argparse.ArgumentParser(description="実験 0045 ③ の段（STUDY3_TOOL.md を読むこと）")
    parser.add_argument("--step", choices=STEPS)
    parser.add_argument("--publish", action="store_true", help="外部の受理の後に、解析の結果の本体を --out に書き出す")
    parser.add_argument("--execute", action="store_true", help="その段の独立の GO と承認の記録の後にだけ付ける")
    parser.add_argument("--out", type=Path, required=True, help="作業木の外の、空の場所（--publish ではまだないファイル）")
    parser.add_argument("--input", type=Path, help="解析の段：本番の封印の場所。--publish：解析の封印の場所")
    args = parser.parse_args(argv)
    try:
        if args.publish == (args.step is not None) or (args.publish and args.execute):
            raise AttemptRefused("--step と --publish のどちらか一つだけを付ける（--publish に --execute は付けない）")
        if args.step in RETIRED_STEPS:
            raise AttemptRefused("旧段 capacity は永久に走らない（変更文書 §5。R2 の有無に依らない。代わりは capacity2）")
        root = ROOT if ctx is None else ctx.root
        checked = CHECKED_FILES if ctx is None else ctx.checked_files
        _prereg, digest = load_prereg(root / PREREG_REL, checked["preregistration"][1])
        decl, _ = G.load_declaration(root / G.CHECKED_FILES["declaration"][0], checked["declaration"][1])
        G.check_supported(decl)
        if (args.input is not None) != (args.step == "analysis" or args.publish):
            raise AttemptRefused("--input は解析の段と --publish にだけ、必ず付ける")
        fixed = json.loads((root / G.CHECKED_FILES["fixed_before_gate"][0]).read_text(encoding="utf-8"))
        if args.publish:
            ctx = ctx if ctx is not None else Context(git=Git(ROOT))
            print(json.dumps(publish_result(args.input, args.out, fixed, digest, ctx), ensure_ascii=False))
            return EXIT_DONE
        if not args.execute:
            G.check_files(root, checked)
            print(f"事前登録と照合の対象を確かめた（事前登録の SHA-256 {digest}）。--execute がないので走らせない")
            return EXIT_DONE
        token = os.environ.pop(LAUNCH_TOKEN_ENV, None)       # monitor が capacity2 の本実行にだけ渡す値（記録しない）
        ctx = ctx if ctx is not None else Context(git=Git(ROOT), launch_token=token)
        if args.input is not None:
            ctx.analysis_input = args.input
        outcome = run_step(args.step, decl, fixed, digest, args.out, ctx)
    except (AttemptRefused, DeclarationMismatch, ValueError) as exc:
        print(f"走らせない：{exc}", file=sys.stderr)
        return EXIT_REFUSED
    except BaseException as exc:          # noqa: BLE001 — 札の前の予期しない例外・中断。中身を出さない
        print(f"走らせない（予期しない例外 {type(exc).__name__}）", file=sys.stderr)
        return EXIT_REFUSED
    if outcome.status == "unconfirmed":
        print(json.dumps({"status": "unconfirmed"}, ensure_ascii=False))
    elif outcome.status == "failed":
        print(json.dumps({"status": "failed", "category": outcome.public["category"]}, ensure_ascii=False))
    else:
        print(json.dumps(outcome.public, ensure_ascii=False))
    return outcome.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
