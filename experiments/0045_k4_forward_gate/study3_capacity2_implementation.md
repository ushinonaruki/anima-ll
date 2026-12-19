# 実験 0045 ③ 容量の試験に限る変更の実装（capacity2）と、開発時のテストの計画

- **位置づけ**：#233 で受理した変更文書 `study3_capacity_amendment.md` v0.3（SHA-256
  `25c87751d5cae330797d2b0cf9816ddc53fe5cb80c3d158efd371ebe7b0a786e`）の §4〜§8 を、道具に入れる実装。ChatGPT さんの承認
  （2026-12-19 23:58。vault の 議論履歴、956eb02）の範囲：`capacity2` の道具の実装、一回性の起動の仕組み、旧状態・固定の SHA・
  前段の照合、seed の照合の装置番号の修正、解析と独立の検算への来歴の引き継ぎ、seed を使わない契約テストの作成、静的確認、PR の提出
- **この PR でしていないこと**：テストを集めることも走らせることもしていない（pytest の collect・実行は未承認）。脳・seed を動かして
  いない。実物の固定の設計から `capacity2` の組を計算していない（テストは手で作った固定の設計の値だけを使う）。予約・OP14 の再照合・
  新しい承認の記録・測定の commit・OP1・dry run・起動の札・monitor の起動・実験の段のどれもしていない。作業木（保全物・割り当て）、
  一時のファイル、`/tmp/pytest-of-root` に触れていない
- **確かめたこと（静的だけ）**：変えた Python のファイルの `py_compile` と、リポジトリの `pyproject.toml` による ruff。ruff の指摘は、
  変える前の版にもあった同じ指摘だけ（`study3.py`：RUF007・UP012・S110、`monitor_0045.py`：UP017・S110、`run_recheck_0045.py`：
  S110、`test_k4_study3_0045.py`：PIE807 ×2・PLW1510）。新しいファイルの指摘はない
- **研究の設計・標本・値・判定の基準・事前登録・固定の設計・関門の道具（`gate.py`・`run_contract_seeds.py`）は変えない**

## 1. 変更文書と実装の対応

| 変更文書 | 実装 | ファイル |
| --- | --- | --- |
| C3 段の識別 | 新しい段 `capacity2`。記録の名前の digest は F3 のまま。旧段の名前の型は `capacity2` に当たらない | `study3.py`（`STEPS`・`MEASURE_STEPS`・`CAPACITY_STEPS`・`WALL_KEY`・`WORKERS`）、`monitor_0045.py`（`STEPS`・`WALL_KEY`） |
| C5 前段 | `PRIOR`：smoke ← `capacity2`、本番 ← `capacity2`・smoke | `study3.py` |
| §4 seed の規則 | `capacity2_seeds`（M＋1〜M＋8、重なり・読めない avoided は `ValueError`）、`avoided_ranges`、`reserved_ranges` に `capacity2` | `study3.py` |
| §5 旧段の拒否と R2 | 旧段は今の拒否の規則のまま（R2 があるので走らない）。`old_capacity_problems`（main の木と作業木で R2 ちょうど 1 件・正本の旧段の札 0 件・R1 と F1〜F3）を capacity2・smoke・本番の札の前に | `study3.py`（`OLD_STATE_STEPS`・`prepare`） |
| §6 SHA の結び付け | `CHECKED_FILES` に変更文書。`capacity_exception` の欄と三つの SHA-256・決定と受理の URL の形。受理の記録の `amendment_sha256` | `study3.py`（`capacity_exception_problems`・`EXTERNAL_KEYS`・`external_problems`）、`monitor_0045.py`（受理）、`run_recheck_0045.py`（受理） |
| §7 (a) 起動の順 | `monitor_0045.py launch`：札の前の確かめ（段・道・記録・`--out`・dry run・資源）→ 作成だけの札 → 今回作ったと確かめたときだけ monitor を同じプロセスで一度 | `monitor_0045.py`（`launch`・`dry_run_problems`・`Ticket`） |
| §7 (b) 迂回の防止 | monitor の口から `capacity2` の本実行を拒否（札はコマンドの口から渡せない）。monitor が札の先端を確かめ直し、token を子の study3.py にだけ環境で渡す。study3.py は `launch_problems` で札の木・親・欄・中身と token の SHA-256 を照らす | `monitor_0045.py`（`run`）、`study3.py`（`launch_problems`・`LAUNCH_REF`・`LAUNCH_KEYS`・`main`） |
| §7 (c) 札の前後 | 札の前の拒否は 2（一回性を消費しない）。既にある・変化なし・拒まれたは 6、成否不明・先端の不一致は 7。札の後はどの終わり方でも再挑戦しない | `monitor_0045.py`（`EXIT_LAUNCH_NOT_TAKEN`・`EXIT_LAUNCH_UNKNOWN`） |
| §7 (d) dry run の分離 | dry run は札を読み書きしない（`launch` は null）。札を dry run に渡すと拒否。受理は `capacity2` の C3 に札の同一性を足し、ほかの段で `launch` があれば C3 を偽 | `monitor_0045.py`（`run`・`_launch_ok`・`_completed_checks`） |
| §8 seed の照合 | 対象を含むいちばん深い許した根の `st_dev` を基準に、走査の前に対象を確かめ、ファイルごとも同じ基準 | `seed_recheck_0045.py`（`_root_of`・`scan`） |
| §8 git の保守 | `study3.Git` が命令ごとに `-c gc.auto=0 -c maintenance.auto=false -c core.fsmonitor=false`。札の前に実効の値を確かめ、確かめられない口は拒否 | `study3.py`（`GIT_SAFE_CONFIG`・`Git.run`・`maintenance_problems`）、`run_study3_contract.py`（`S3.Git`） |
| §8 TMPDIR | OP1 の子の pytest の一時の場所を、回ごとの専用の場所に限り、子の実効の値を確かめる。既定の候補の `pytest-of-<利用者>` の名前の一覧を前後で比べる | `run_study3_contract.py`（`temp_isolation_problems`・`default_pytest_areas`） |
| 契約テスト | 新しいテストの file を `CONTRACT_SUITE` に。既存のテストを `capacity2` に合わせた | `tests/integration/test_k4_study3_capacity2_0045.py`（新）、`tests/integration/test_k4_study3_0045.py`、`study3.py`（`CONTRACT_SUITE`） |

`tests/integration/test_k4_recheck_0045.py` は `test_k4_study3_0045.py` の補助（一時の正本・承認の記録・受理）を使うので、
変えていない（補助の変更で `capacity2` を通る）。

### 1.1 新しい契約テスト（`test_k4_study3_capacity2_0045.py`）

静的に数えて 31 の関数、パラメータを展開して 47 件（集めていないので、集めた数ではない）。seed を使わず、脳を作らない。手で作った
固定の設計の値（範囲の上端の最大 1072 → 1073〜1080 など）と、一時の bare の git だけを使う。実物の R1・R2・F1〜F3・変更文書は、
バイトを写して SHA-256 を照らすだけ。

- 固定の値：変更文書・R1・R2・F1〜F3 の全桁の SHA-256、段・前段・名前の型・札の ref の形・`EXTERNAL_KEYS`・`CONTRACT_SUITE`
- §4：規則の計算、avoided の読み（幅・読めない形）、重なりで止まり次の組を探さない
- §6：`capacity_exception` の各欄の不一致、`capacity2` の完了と受理の記録の `amendment_sha256` と `launch`、smoke の前段が `capacity2`、
  札がない・別の commit・別の token・verified でない・別の ref の受理は不受理、ほかの段の `launch` は不受理
- §5：R2 ちょうど 1 件（作業木の側の欠落・余分・別の版・symlink の一覧・symlink の R2・ない場所、main の側の余分・削除・改変、R1・
  F2 の改変、正本の旧段の札、正本の一覧を読めない）
- §7：道具の側（札がない・値がない・形が違う・別の値・承認の記録や事前登録が違う・HEAD が進んだ・余分なファイル・欄の欠け・別の段・
  別の変更文書・別の親）、起動側（札を取って一度だけ起動・token は札に書かない・二度目は 6、札の前の拒否 9 種は札を残さず起動しない、
  先にある札は 6、同じ commit は 6、成否不明と先端の不一致は 7、起動の後に途切れたら二度目はない）、monitor（直接の起動・札つきの
  dry run を拒否、正本の先端でない札で起動しない）、dry run の確かめ
- §8：道具の git の実効の値、OP1 の一時の場所の確かめ（空・0700・既定の候補とその中の pytest-of-・作業木の中・ない・symlink・
  TMPDIR なし）、既定の場所の名前の一覧、集めた後の変化で札を作らない、走らせた後の変化で完全でない、seed の照合の装置番号の基準

## 2. 開発時のテストの計画（別の承認の後にだけ行う）

この PR では行わない。承認を受けたら、次の範囲と手順だけで一度行い、結果（件数・通らなかったテストの名前）を報告する。事前の
確かめで FAIL や不明が出た時点で止め、確かめの方法に問題があっても、判断を受けるまでやり直さない。

### 2.1 範囲

- 集めて走らせる：`tests/integration/test_k4_study3_capacity2_0045.py`・`tests/integration/test_k4_study3_0045.py`・
  `tests/integration/test_k4_recheck_0045.py` の三つだけ（どれも seed を使わない）
- 走らせない：合成の seed のテスト（`*_seeds.py`）、OP1 の組①・②（`run_study3_contract.py`）、ほかのテスト、全体のテスト

### 2.2 場所と隔離

- 専用の場所：`mktemp -d /home/claude/cap2-devtest.XXXXXX`（0700。作業木・保全物・割り当ての作業木・`/tmp` の外）。中に
  `export/`（書き出し）、`tmp/`（TMPDIR、0700）、`bt/`（`--basetemp`）、`log/`（出力）を作る
- 書き出し：PR の head の commit から、必要な道だけを `git archive <commit> -- src experiments/0045_k4_forward_gate
  experiments/0042_as2b_rule_weight_transplant experiments/as1_closed_loop experiments/as2b_choice tests/integration pyproject.toml`
  で `export/` に展開する（作業木を作らない・切り替えない。主の clone の index と作業木に触れない）。追跡されたファイルの大きさの和は
  約 35 MB（ace58e84 の `git ls-tree -l` から）
- 環境：`TMPDIR=<専用>/tmp`、`PYTHONDONTWRITEBYTECODE=1`、`GIT_CONFIG_COUNT=3`（`gc.auto=0`・`maintenance.auto=false`・
  `core.fsmonitor=false`。テストが一時の正本で走らせる git にも自動の保守をさせない）
- 子の確かめ（走らせる前）：同じ環境の `python -I -c 'import tempfile; print(tempfile.gettempdir())'` が `<専用>/tmp` と同じ。
  違えば止める
- 既定の場所の確かめ：走らせる前と後に `/tmp/pytest-of-root` の名前の一覧（中身を読まない）を取り、同じであること。違えば報告して止める
- 命令（`export/` で）：`python -I -m pytest -q -p no:cacheprovider --basetemp=<専用>/bt --rootdir <専用>/export
  -c <専用>/export/pyproject.toml <三つのテストの道> > <専用>/log/pytest.txt 2>&1`

### 2.3 ディスクの見込み

- 現在の空き（P1 の後）：3,897,229,312 バイト（2026-12-19 23:02:24 JST）。W の残り 92,053,760。容量の試験の 3.45 GB に対する
  余裕は 355,175,552
- 開発時のテストの一時の最大：600 MB 以下と見込む（参考値：前回の開発時のテストの残り約 420 MB、書き出し約 35 MB、新しいテストの
  一時の正本 約 100 MB 以下）。一時の最大のあいだは余裕を下回るが、片付けの後に戻すので、容量の試験の時の余裕には残らない
- 残り：片付けの後は 0 を目標とする。420 MB が残ると 64,824,448 バイト不足するので、片付けは必須

### 2.4 片付け

- 消すのは、この回に作った専用の場所だけ（`/home/claude/cap2-devtest.` で始まり、symlink でない実のディレクトリであることを確かめて
  から）。ほかの一時のファイル・`/tmp/pytest-of-root`・保全物・作業木には触れない
- 片付けの前と後に `df -B1 /home/claude` を一度ずつ取り、後の空きが、走らせる前の空きから 1 MiB 以内に戻ることを確かめる。戻らなければ
  報告して止める

### 2.5 承認が要るもの

三つのテストの collect と実行、専用の場所の作成と削除、その前後の `df` と `/tmp/pytest-of-root` の名前の一覧。通らないテストがあれば、
通らなかった名前と、seed を使わないテストの出力から分かる原因だけを報告し、直す PR の版と再実行は別の判断を受ける。
