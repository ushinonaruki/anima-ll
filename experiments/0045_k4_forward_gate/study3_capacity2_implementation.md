# 実験 0045 ③ 容量の試験に限る変更の実装（capacity2）と、開発時のテストの計画

- **位置づけ**：#233 で受理した変更文書 `study3_capacity_amendment.md` v0.3（SHA-256
  `25c87751d5cae330797d2b0cf9816ddc53fe5cb80c3d158efd371ebe7b0a786e`）の §4〜§8 を、道具に入れる実装。ChatGPT さんの承認
  （2026-12-19 23:58。vault の 議論履歴、956eb02）と、初回審査 [#6424642994](https://github.com/ushinonaruki/anima-ll/pull/234#pullrequestreview-6424642994)
  （vault 3435c3b）・第 2 回審査 [#6424825220](https://github.com/ushinonaruki/anima-ll/pull/234#pullrequestreview-6424825220)
  （vault 4d101bf）の修正の依頼の範囲：同じ PR での修正、テストの作成、静的確認、実行計画の更新と再提出。第 3 回審査
  [#6428624930](https://github.com/ushinonaruki/anima-ll/pull/234#pullrequestreview-6428624930)（vault 38ef200）の残件と、
  開発テストの判定 [#7882566785](https://github.com/ushinonaruki/anima-ll/pull/234#issuecomment-7882566785)（vault 4a77fdd）の
  範囲：残件①②の修正と回帰テスト、開発テストと OP1 の容量の見積もりと計画の更新、手引きの組①の表記とテストの実施状況の更新、
  静的確認と再提出。第 4 回審査 [#6429016440](https://github.com/ushinonaruki/anima-ll/pull/234#pullrequestreview-6429016440)
  （vault f6be9fc）の範囲：作業木の外にある git の管理の場所の分離の修正、架空の入力による回帰テスト、手引き・見積もり・開発
  テストの計画の更新、静的確認と再提出
- **この版でしていないこと**：テストを集めることも走らせることもしていない（新しい版での開発テストは再審査で判断）。`b5cb5db`
  でも走らせていない。前の版 `23370e1` で、許可された開発テストを 1 回だけ行った（§4.8）。脳・seed を動かしていない。実物の固定の設計から `capacity2` の組を
  計算していない（テストは手で作った固定の設計の値だけを使い、実物の予約が算出の関数に届けばテストが失敗する守りを置いた）。開発
  テスト用の場所の作成・削除、追加の計量、予約・OP14 の照合、承認の記録・測定の commit・OP1・dry run・起動の札・monitor の起動・
  実験の段のどれもしていない。作業木（保全物・割り当て）、`/tmp/pytest-of-root` に触れていない
- **確かめたこと（静的だけ）**：変えた Python のファイルを `python3 -I -B` の `compile()` で読み込まずに構文を確かめた（`__pycache__`
  を書かない）。リポジトリの `pyproject.toml` による ruff（`--no-cache`）の指摘は、変える前の版 `23370e1` と同じ指摘だけで、テストの
  ファイルの指摘はない（`b5cb5db` とも同じ）。開発テストの一覧は AST から作り直し、同じ作り方で `23370e1`・`b5cb5db` の一覧を
  バイトまで再現できることを確かめた（§4.1）
- **研究の設計・標本・値・判定の基準・事前登録・固定の設計・変更文書・旧記録・関門の道具（`gate.py`・`run_contract_seeds.py`）は
  変えない**

## 1. 変更文書と実装の対応

| 変更文書 | 実装 | ファイル |
| --- | --- | --- |
| C3 段の識別 | 新しい段 `capacity2`。記録の名前の digest は F3 のまま。旧段の名前の型は `capacity2` に当たらない | `study3.py`、`monitor_0045.py` |
| C5 前段 | `PRIOR`：smoke ← `capacity2`、本番 ← `capacity2`・smoke | `study3.py` |
| §4 seed の規則 | `capacity2_seeds`（M＋1〜M＋8、重なり・読めない avoided は `ValueError`）、`avoided_ranges`、`reserved_ranges` に `capacity2` | `study3.py` |
| §5 旧段の拒否と R2 | 実運用の入口での恒久の拒否（`RETIRED_STEPS`）。`old_capacity_problems` を capacity2・smoke・本番の札の前に | `study3.py`（`main`・`prepare`）、`monitor_0045.py`（`run`・`launch`・`accept`） |
| §6 SHA の結び付け | `CHECKED_FILES` に変更文書。`capacity_exception` を確定の値（`DECISION_URL`・`AMENDMENT_ACCEPTANCE_URL`・`DISK_ESTIMATE`）と照らす。受理の記録の `amendment_sha256` | `study3.py`、`monitor_0045.py`、`run_recheck_0045.py` |
| §7 (a) 起動の順 | `precheck`（commands 2 の記録。記録の場所は clone・--out と重ならない。直後に SHA-256 を保存）→ dry run（直後に SHA-256 を保存）→ `launch`：この clone の試みの印（最初に見る。あれば 9）→ 札の前の確かめ（3b の再照合・記録と出力の場所と守る根（作業木・作業木固有と共通の git の管理の場所）の重なり・P4・両記録とその保存した SHA-256・P4 の計った場所・資源）→ 試みの印を作る → 作成だけの札 → 今回作ったときだけ monitor を一度 | `monitor_0045.py`（`precheck`・`launch`・`precheck_problems`・`dry_run_problems`・`launch_path_problems`・`run_dir_problems`） |
| §7 (b) 迂回の防止 | 共通の照合 `launch_marker_problems`（全桁の commit・全欄の形・札のバイト。道具・監督の前・受理の C3）。一度だけ使える `Ticket`（札のバイトを含む）。コマンドの口からの直接の本実行を拒否 | `study3.py`（`launch_marker_problems`・`marker_field_problems`・`p4_problems`）、`monitor_0045.py`（`run`・`Ticket`・`_launch_ok`） |
| §7 (c) 札の前後 | 2 この呼び出しは札の取得に進まなかった（先の消費・不明を覆さない）、6 取れない（勝った側に影響しない）、7 成否不明（案Ⅰ）、8 monitor は起動済み・子の study3.py の前に拒否（消費済み）、9 同じ clone の再試行の拒否（ほかのどの確かめよりも先） | `monitor_0045.py` |
| §7 (d) dry run の分離 | dry run は札を読み書きしない。札を dry run に渡すと拒否 | `monitor_0045.py`（`run`） |
| §8 seed の照合 | 対象を含むいちばん深い許した根の `st_dev` を基準に | `seed_recheck_0045.py` |
| §8 git の保守 | `study3.Git` が命令ごとに止める指定を付ける。最初の fetch の前に実効の値を確かめ（終了の値も）、札に記録 | `study3.py`（`Git`・`git_config_of`・`prepare`）、`run_recheck_0045.py`、`run_study3_contract.py`、`monitor_0045.py`（`launch`） |
| §8 TMPDIR | OP1 の実際の子に一時の場所を明示（`--basetemp` を含む）。道の判断を先に終え（`--out`・作業木と両向きに包含しない）、合ったときだけ試す。子の開始時の確かめ（`conftest.py`）の成否と基底の未使用を求める | `run_study3_contract.py`、`tests/integration/conftest.py`、`test_k4_study3_0045.py`・`test_k4_gate_0045.py` の名前を集めるテスト |

## 2. 初回審査 #6424642994 の A〜E への対応

### A　開発テストで実物の組が算出される

- `test_the_step_seeds_and_ranges_are_disjoint`（実物の `FIXED` で `STEPS` を回し、`forbidden_for` を呼んでいた）を三つに分けた。
  - 実物の固定の設計：六つの範囲と、capacity2 を除く段の seed だけを読む（`_fixed_ranges` と `step_seeds`。算出の関数に届かない）
  - 架空の固定値（`make_test_fixed`）：capacity2 の組（253〜260）、段ごとの禁止の範囲（七つから自分を除いた六つ。前の期待値 5 を
    直した）、旧容量の範囲を今の段（capacity2・smoke・本番・解析）のすべてで禁止すること（集合で確かめる）
  - 守りのテスト：実物の予約を `capacity2_seeds`・`step_seeds("capacity2")`・`reserved_ranges`・`forbidden_for` に渡すと、算出の
    前に止まる
- 守り：`test_k4_study3_0045.py` は、読み込んだ `study3` の `capacity2_seeds` の入口に、実物の予約なら算出の前に止める守りを置く
  （step_seeds・reserved_ranges・forbidden_for も、この名を通る）。止めた回数を記録し、自動の fixture が、どのテストでも 0 回で
  あることを確かめる（道具の拒否として飲み込まれても、そのテストを失敗にする）。この file を別の名で読み込む検算と capacity2 の
  テストも、同じ守りと fixture を使う
- 実運用の入口での旧段の恒久の拒否：`study3.py --step capacity`（`--execute` の有無に依らない）、monitor の計測の口（dry run を
  含む）・`launch`・`accept`。R2 の有無に依らない
- 他の入口の静的な確認（PR の head の `git grep`）：`capacity2_seeds` に届くのは `step_seeds("capacity2")`・`reserved_ranges`・
  `forbidden_for` だけ。呼ぶのは `study3.prepare`（その段の seed）と、測定と解析の worker の `make_expected`（その段の禁止の範囲）、
  `monitor_0045.py launch`（`prepare` の `for_launch`）だけ。`run_recheck_0045.py` は `step_seeds("analysis")` だけ、
  `run_study3_contract.py`・`seed_recheck_0045.py`・`study3_checks.py`・`recheck_0045.py`・合成の seed のテストは呼ばない。
  テストで実物の固定の設計が渡りうる `study3.main` の経路は、`run_step` を手で作った固定値に差し替えている（守りが確かめる）

### B　3 ファイルの実行計画と子の一時の場所

- 開発テストで走らせるテストを、関数の名前まで明示した（`study3_capacity2_devtest_nodes.txt`。第 2 回の修正の後は 182、第 3 回審査の残件の修正の後は 184、第 4 回審査の修正の後は 186 の関数。§4）。子の pytest で
  合成の seed のテストの名前を集めるテスト、合成の seed のテストを読み込むテスト、リポジトリ全体を `git grep` するテストの三つは
  開発テストから除き、OP1 で全体のリポジトリに対して走らせる（既存の検証は弱めない）
- テストの中で子の pytest を起動する二つのテスト（`test_k4_study3_0045.py`・`test_k4_gate_0045.py` の名前を集めるテスト）は、
  子に `TMPDIR`・`PYTEST_DEBUG_TEMPROOT`・`--basetemp` を、テスト自身の一時の場所の中に明示する
- 書き出しに、固定の照合と作業用の複製に要る 0012・0038 を足した（§4.2）
- `run_study3_contract.py`：道の判断を先にすべて終え、不正な場所・ない場所では一時のファイルを試さない。実際の子（集める・走らせる）
  に `TMPDIR`・`PYTEST_DEBUG_TEMPROOT`・`PYTEST_ADDOPTS=--basetemp=…` を明示し（凍結の口の env_extra。口は変えない）、既定の候補の
  名前の一覧と TMPDIR の同一性を、集める前後・走らせる前後に比べる。`--basetemp` を与えた pytest は既定の候補の
  `pytest-of-<利用者>` を計算も片づけもしないので、古い番号の場所の自動の片づけは起きない（前後の比べは、起きたことを見つけるための
  もので、防ぐのは `--basetemp` の明示）
- 限界：子の pytest の中で、その子が実際に使った一時の場所を、子の出力（封印）を読まずに直接に確かめる手段はない。子の環境とオプション
  への明示、前後の同一性と名前の一覧の比べ、結果の `command` の形と手元の記録で担保する

### C　一度限りの札を作る前の条件

- `launch` は、札の前に、commands 2（`study3.prepare` の `for_launch`。正本の取得先と送り先・GitHub の main・HEAD と origin/main・
  作業木・承認の記録・GO・道具・環境・`capacity_exception`・関門の valid_pass・旧状態・seed の照合・`--out`・札と結末・追跡されない
  ファイル）、dry run（§2 の D の監督の判定を含む）、commands 3b（正本と HEAD の再照合、正本に起動の札がない、走らせる場所、P4）、
  起動の前の資源を確かめる。`--out`・`--record`・dry run の記録は、resolve の前の綴りで別名を含まないこと、四つの場所が重ならない
  ことを確かめる。子（study3.py）の中の照合は残す
- dry run の照合：同じ clone の道具を `--execute` なしで、本実行と別の `--out` で起動したこと、道具の終了の値 0 と stderr が空、
  **監督の判定が clean で problems が空**（道具が 0 でも監督が 3 になる場合を通さない）、止めた・残った・読めないプロセス 0、子の
  終わり、同一性の不明なし、同じ HEAD・承認の記録・monitor・固定の設計、札に触れていない。dry run の monitor の終了の値は手順で受け、
  `--dry-run-monitor-exit` で渡す（0 だけ）。dry run の external.json の SHA-256 を札に書く
- P4（変更文書 §9.5）：`--out` の親の装置の実空き ≥ 1,600,000,000、かつ 実空き − W の残額 ≥ 2,680,000,000。W の残額は手順で
  決めた値を `--w-remaining` で渡し、両方の値を札に書く。研究の合否の基準は変えない
- 前提の不成立の各テストで、push と monitor の呼び出しがともに 0 回、正本に札がない、試みの印がないことを確かめる（23 の場合）

### D　起動の一回性と受理の同一性

- 監督の口（`run`）は、監督の前に札を一度だけ使い（`Ticket.consume`。二度目は偽）、共通の照合（先端・木・親・欄・実験・段・
  事前登録・変更文書・承認の記録・monitor・HEAD・token の SHA-256）を通したときだけ study3.py を起動する。別の token・使用済み・
  別の ref・別の先端は、study3.py を起動せずに記録して拒否する
- 照合は `launch_marker_problems` に一つにまとめ、道具（承認の記録の monitor と結ぶ）と受理の C3（承認の記録の monitor・実験・
  事前登録・木の余分なファイルを含む）が同じものを使う。受理の記録に写す `launch` は決めた四つの欄だけ
- 札の前の拒否（2）と、札の後に monitor が拒否した場合（8。消費済み）を分けた。取り合いに負けた・既にある（6）と、取得の成否不明
  （7）を分けた。同じ clone の次の呼び出しは、git の管理の場所の試みの印で push せずに 9 で止まる（テストで確かめる）。別の clone は、
  札が正本に見えれば push せずに 6。取得不明で正本に札が見えないときの扱いは §3
- 一連の成功：一時の正本・架空の入力・偽の worker で、旧状態と起動の札の両方の照合を有効にし、`launch` → 偽の monitor（札を一度
  使う）→ `run_step` → 受理まで通す。不一致の拒否：別の token、札の後に HEAD が動いた、R2 の欠け

### E　承認の来歴・保守の停止

- `capacity_exception` の本人の決定・変更文書の受理・見積もりの版は、道具に固定した確定の値そのものと照らす（`DECISION_URL`＝
  変更文書 L6 の vault 55d4c4c、`AMENDMENT_ACCEPTANCE_URL`＝#233 の審査 6422781920、`DISK_ESTIMATE`＝変更文書の §9 と SHA-256 と、
  P1 の確定の vault 3435c3b）。null・空・別の決定・別の審査は通らない
- git の設定の確かめは終了の値も見て、取得の失敗を拒否する。study3・検算・OP1・launch は、最初の fetch（と札の作成）の前に確かめ、
  段の札・検算の札・起動の札・OP1 の手元の記録に実効の値を書く。前の段の照合と受理の C5 は、札の値を確かめる
- dry run の記載を実際の CLI（計測の口に `--no-execute`。サブコマンドはない）に合わせた

## 2.1 第 2 回審査 #6424825220 の①〜④への対応

### ① 開発テストの対象の固定と、正本違いのケース

- 開発テストは、一覧を一度だけ読み、PR の head の blob と同じ SHA-256・件数・重複なし・決めた形・書き出したファイルにその関数が
  あることを確かめた配列だけを pytest に渡す（§4.3 の起動の手順）。一覧が読めない・空・合わないなら pytest を起動しない
- 一覧（第 2 回の修正の時）：`study3_capacity2_devtest_nodes.txt`（182 の関数。SHA-256 `db102460c09dbbd172d34ae27e59dcef3dc17bafa4d939149b91d59c03be6ccb`。今の一覧は §4.1）
- `test_k4_study3_0045.py` の `_ctx` は `canonical` を `kw.setdefault` で置く（差し替えると二重の引数にならない）。正本違いの拒否例は、
  launch の道具の照合で正本の照合まで届き、その理由で止まり、push・monitor とも 0 回であることを確かめる

### ② 一時の場所と記録の保全、実際の子での確かめ

- `TMPDIR` と `--out`・作業木は、等しい場合とどちら向きの包含も、試しの前に拒む（`--out=<TMPDIR>/basetemp-run` の例を含む）
- 集める子・走らせる子の基底（`<TMPDIR>/basetemp-<区分>`）と成否の file が、使う直前にまだないことを求める
- **実際の子での確かめ**：`tests/integration/conftest.py`（環境変数 `ANIMA_0045_TEMP_GUARD` があるときだけ働く）。その子の
  pytest_configure（テストを集める前）で、環境の TMPDIR・PYTEST_DEBUG_TEMPROOT、その process の tempfile の一時の場所（空にして
  求め直し、固定する）、その子の `--basetemp` が決めた値で、専用の場所の中にあり、まだないことを確かめ、成否だけ（`{"ok": 真偽,
  "phase": 区分}`）を書く。合わなければ集める前に終了の値 97 で止まる。口は成否の file だけを読む（封印した出力は読まない）
- 凍結の口（`run_contract_seeds.py`）は変えない。conftest は `tests/integration` の下のすべての pytest の起動で読まれるので、
  入れ子の収集（テストの中で子の pytest を起動する二つのテスト）にも同じ指定を渡し、その成否を確かめる。`conftest.py` は
  `TOOL_FILES` に入れ、承認の記録と OP1 の組の同一性に結ぶ
- 開発テストも同じ確かめを使う（§4.3）

### ③ 札の前に、今回の事前照合と dry run の証拠を結び付ける

| 時点 | どこで確かめるか | 記録 | 欠けたとき |
| --- | --- | --- | --- |
| commands 2（dry run の前） | `precheck`：道具の照合（`prepare` の `for_launch`）、承認の記録・monitor、P4（実空きと W の残額） | `precheck.json`（HEAD・承認の記録・monitor・固定の設計・--out・git の値・P4・時刻） | `precheck` が 2 で何も書かない。launch は記録がない・形が違う・P4 が合わないなら 2 |
| commands 3（dry run） | 計測の口の `--no-execute`。直後に external.json の SHA-256 を保存（手順） | external.json と、保存した SHA-256（運用の記録） | launch は、一度読んだバイトの判定と SHA-256 が保存した値と違えば 2 |
| commands 3b（札の直前） | `launch`：道具の照合の再実行、P4（この時点）、二つの記録（同じ HEAD・承認の記録・monitor・固定の設計・--out、commands 2 が dry run より前）、正本・札・走らせる場所・資源 | 札の launch.json（両記録の SHA-256・P4 の両時点・git の値） | 2（push も monitor の起動もしない） |

- 手順で担保する部分：vault の読み直しと、W の残額の決め方（変更文書 §9.5）、dry run の直後の SHA-256 の保存と monitor の終了の値の
  記録は手順で行い、運用の記録（vault）に残す。launch はその値を引数で受け、記録と照らす
- `prepare` の seed の照合（`scan_seed_mentions`）は、正本の branch の先端の決めた拡張子の照合で、§4 の全範囲の OP14 の照合や
  commands 2・3・3b の手順の完了の証明ではない。OP14 の照合は承認の記録の `seed_recheck`（別の段階）で、launch はその欄が承認の
  記録にあることを `check_approval` で確かめるだけ（照合し直さない）
- dry run の記録と commands 2 の記録は、`O_NOFOLLOW` で一度だけ読み、判定と SHA-256 を同じバイトから作る。読めない・変わった・不明
  なら、push と monitor をともに 0 回にする

### ④ 札の同一性と、消費の後の扱い

- 共通の照合は、全桁の commit を必須にした（`null` や短い commit で先端の照合を飛ばさない）。道具の側は、先端を自分で正本から
  引いて渡す。札の時刻・SHA-256・P4・git の値の形も照らす（存在だけにしない）。手元で照合した値との対応は、monitor が札のバイトの
  SHA-256（`marker_sha256`）を、launch から渡された札のバイトと照らし、受理の C3 も同じ値を照らすことで保つ
- 受理の記録に写す `launch` は、辞書なら決めた欄だけ、辞書でなければ `invalid_form`
- 終了の値と文言を、変更文書 §7 と報告の区分に合わせた（§3）

## 2.2 第 3 回審査 #6428624930 の残件①②への対応

### ① commands 2 の原記録との一致・P4 の計った場所・記録の場所の分離

- 手順：commands 2（`precheck`）が 0 で終わった直後に、その `precheck.json` の SHA-256 を保存し（運用の記録）、`launch` の必須の
  引数 `--precheck-sha256` で渡す。`launch` は記録を一度だけ読み、判定とその SHA-256 を同じバイトから作り、保存した値とちょうど
  同じでなければ 2 で止める。引数の欠落（argparse）・違う値・基準を満たしたままの書き換えは、どれも push・monitor とも 0 回
- P4 の計った場所：commands 2 の記録の `p4.measured_on` が `str(--out の親)` とちょうど同じこと（`precheck_problems`）。札の欄の
  照合（`marker_field_problems`）でも、両時点の計った場所が同じことを確かめる（monitor の監督の前と受理の C3 も同じ照合を使う）
- 記録の場所：`precheck` は、書く前（作る前）に、`--record` が clone（作業木）とも本実行の `--out` とも等しくなく、どちら向きにも
  包含しないことを、綴りと実の道の両方で確かめる（`_overlaps`）。当たれば 2 で何も作らない。launch の側の五つの場所の重なりの
  確かめ（`launch_path_problems`）は前のまま。**作業木の外にある git の管理の場所は、この版では比べていなかった**（第 4 回審査の
  指摘。§2.3 で直した）
- テスト：札の前の拒否に 4 件（基準内の書き換え、計った場所だけが違う（比べる SHA-256 も書き換えた後の値にして、計った場所の
  確かめだけで止まることを見る）、比較値の欠落、違う比較値）を足し、それぞれその理由で止まり、push・monitor・札・試みの印がすべて
  0 であることを確かめる。記録の場所の 6 件（--out と等しい・--out の中・--out を含む・作業木の中・git の管理の場所の中・作業木への
  symlink を通る）で、2 で何も作らず、作業木・git の管理の場所・走らせる場所が変わらないこと。札の欄の照合に、両時点の計った場所の
  違い 1 件

### ② 同じ引数での再呼び出しの分類

- `launch` は、`--repo` が別名を含まず安全に確かめられるとき、ほかのどの確かめよりも先に、この clone の試みの印を見る。印が
  あれば 9（push も monitor の起動もしない）。先の monitor が作った `--record` と、子が `--out` に残した出力があり、引数がちょうど
  同じでも、2 にならない
- 2 は「この呼び出しは札の取得に進まなかった」ことだけを表し、先の呼び出しの消費・成否不明を覆さない（§3）。変更文書 §7 の
  中断・不明・不受理の時の案Ⅰは変えない
- 印を先に見るため、道の確かめより前に、その clone の道具を読み込み、`git rev-parse --absolute-git-dir`（読むだけ。保守を止める
  指定つき）を一度行う。前の版でも、道の確かめが通った後に同じことをしていた
- テスト：先の呼び出しが 0（monitor が記録の場所を作り、--out に出力が残る）・8・札の後の途切れ・7 の 4 件で、ちょうど同じ引数の
  再呼び出しが 9 で、push と monitor の回数と試みの印のバイトが変わらないこと。印がなければ、残った記録と出力だけで道の確かめが
  2 になることも確かめる（9 が先に来ることの対照）。偽の monitor は、本物と同じく記録の場所を作れるようにした（`record_made`）

## 2.3 第 4 回審査 #6429016440 への対応（作業木の外にある git の管理の場所）

- **守る根**（`git_roots`）：作業木、作業木固有の git の管理の場所（`rev-parse --absolute-git-dir`）、共通の git の管理の場所
  （`rev-parse --path-format=absolute --git-common-dir`）。リンクされた作業木では、後の二つは作業木の外（主の `.git/worktrees/<id>` と
  主の `.git`）にある。問うのは保守を止める指定つきの道具の Git で、終了の値が 0 でない・出力が一行の絶対の道でない・実の
  ディレクトリでない（symlink を含む）なら、確かめられないとして止める
- **重なりの判定**（`git_root_problems`）：記録の場所・出力の場所のそれぞれと、根のそれぞれを比べる（等しい・どちら向きの包含も
  拒む。綴りと実の道の両方）。通常の clone では根どうしが重なる（作業木が `.git` を含む）ので、根どうしは比べない
  - `precheck`：`--record` と本実行の `--out` を、`--record` を作る前に比べる（`--record` と `--out` どうしの重なりも前のまま拒む）
  - `launch`：`--out`・`--record`・`--dry-run-record`・`--precheck-record` を、道具の照合（commands 3b）の直後、記録を読む前に
    比べる。試みの印の作成と push より前で、当たれば 2（push・monitor とも 0 回）
  - 先行する試みの印を安全に確かめられたときの 9 は、前のとおり、これらより先
- これで、記録の場所を試みの印と同じ道にしても、precheck がそこにディレクトリを作ることはなく、まだ試みていない launch が 9 に
  ならない
- **テスト**（テスト用の一時の正本の clone に `git worktree add --detach` でリンクされた作業木を足す。実際の割当先や主の clone は
  使わない）
  - commands 2 の 8 件：記録の場所が作業木固有の管理の場所の中・共通の管理の場所の中・試みの印と同じ道、`--out` が共通の管理の
    場所の中、作業木固有・共通の管理の場所が解決できない、共通の管理の場所の答えが相対の道、外の普通の記録の場所（通る）。拒否の
    ときは記録の場所も `--out` も試みの印もできず、push は 0 回
  - launch の 7 件：`--record` が作業木固有の管理の場所の中・試みの印と同じ道、`--out`・commands 2 の記録が共通の管理の場所の中、
    dry run の記録が作業木固有の管理の場所の中、共通の管理の場所が解決できない（どれも 2、試みの印・札なし、push・monitor 0 回）、
    通る場合（試みの印は作業木固有の管理の場所にでき、主の作業木の管理の場所にはない。同じ clone の主の作業木からの呼び出しは
    9 ではなく、正本の札を見て 6 で push しない）
- **9 の範囲と運用の区別**：試みの印は作業木固有の git の管理の場所に置くので、9 が機械的に止めるのは同じ作業木からの再呼び出し
  だけ。別の作業木・別の clone・別の計算機からも再挑戦しないことは運用で守る（§3）。正本に札が見えれば、どこからでも 6
  （push しない）。固定の正本の ref（`LAUNCH_REF`）と変更文書 §7 は変えない

## 3. 札の前後の終了の値と運用（再挑戦しない）

| 終了の値 | 意味 | 扱い |
| --- | --- | --- |
| 2 | この呼び出しは札の取得に進まなかった（札の前の拒否）。push も monitor の起動もしていない | この呼び出しは消費していない。先の呼び出しの消費・成否不明は覆さない。続けるかは新しい判断 |
| 6 | 札を取れなかった（既にある・変化なし・拒まれた・取り合いに負けた）。この呼び出しは起動しない | 勝った側の受理に影響しない。再挑戦しない |
| 7 | 札の取得の成否か、今回作ったことを確かめられない | 起動したものとして扱い、再挑戦せず案Ⅰで終える（正本に札が見えなくても） |
| 8 | 札を今回取り、本実行用の monitor（計測の口）を起動した後に、monitor が子の study3.py を起動する前に拒否した | 消費済み（monitor は起動済み、study3.py は起動していない）。monitor の external.json の決めた欄で事実を記録する。再挑戦しない |
| 9 | この作業木で札の取得を既に試みた（作業木固有の git の管理の場所に試みの印がある）。ほかのどの確かめよりも先に見るので、先の monitor の記録や出力が残っていて引数が同じでも 9 | 同じ作業木の再試行を機械的に拒む（push も monitor の起動もしない）。別の作業木・clone・計算機の印は見えない |
| 例外 | 札の後に途切れた | 起動したものとして扱い、再挑戦しない |

- 6・7・8・9・例外のどれでも、その場で止め、終了の値（と、あれば monitor の external.json の決めた欄）だけを報告する。どの作業木・
  どの clone・どの計算機・どの GO でも、もう一度 `launch` を呼ばない。続けるかは新しい独立の判断で決める（7 は案Ⅰで終える）
- 機械的な止めと運用の区別：9 は同じ作業木だけ。正本に札が見えれば 6 はどこからでも働くが、7（成否不明で正本に札が見えない）の
  後に別の作業木などから呼ぶことを止めるのは運用（この表）だけ

## 4. 開発時のテストの計画（別の承認の後にだけ行う）

この版では行わない。承認を受けたら、次の範囲と手順だけで一度行い、結果を報告する。事前の確かめで FAIL や不明が出た時点で止め、
確かめの方法に問題があっても、判断を受けるまでやり直さない。前の版（`23370e1`）で行った 1 回の記録は §4.8。

### 4.1 範囲

- 走らせる：`study3_capacity2_devtest_nodes.txt` に書いた 186 の関数だけ（`test_k4_study3_0045.py` 96、`test_k4_recheck_0045.py`
  45、`test_k4_study3_capacity2_0045.py` 45。AST から静的に作った一覧。パラメータを持つ関数は、その全部の場合。パラメータの定義から
  の静的な見込みは 160 ＋ 135 ＋ 148 ＝ 443 件で、集めた数ではない）
- 一覧の SHA-256：`41b71b691dd8d66f6931a874e37b178478fd8e5ff9366af035414b1137fcffc9`（PR の head の blob と同じであることを、走らせる
  前に確かめる）
- 作り方：三つのファイルの最上位の `test_` の関数を AST の順に並べ、除く 3 関数を外す。同じ作り方で `23370e1` の三つのファイルから
  作ると、前の一覧（SHA-256 `db102460c09dbbd172d34ae27e59dcef3dc17bafa4d939149b91d59c03be6ccb`、182 関数、160 ＋ 135 ＋ 118 ＝ 413 件）
  とバイトまで同じになる（その版の 1 回は 413 passed で、見込みと合った）。`b5cb5db` の一覧（SHA-256 `55ad301b…4231`、184 関数、
  428 件）も同じ作り方で再現する
- **前の一覧（`b5cb5db`）との差**：`test_k4_study3_capacity2_0045.py` に、第 4 回審査の回帰テストとして関数を 2 つ足した
  （`test_commands_2_in_a_linked_worktree_keeps_off_its_outside_git_dirs` 8 件、
  `test_the_launcher_in_a_linked_worktree_keeps_off_its_outside_git_dirs` 7 件）。184 → 186 関数、428 → 443 件（＋15 件、＋3.5％）。
  ほかの関数の名前と件数は変わらない
- **前の版の 1 回（`23370e1`）の一覧との差**（合わせて 182 → 186 関数、413 → 443 件。＋30 件、＋7.3％）
  - `test_k4_study3_0045.py`・`test_k4_recheck_0045.py`：`23370e1` と同じバイト。関数・件数とも変わらない
  - `test_k4_study3_capacity2_0045.py`：残件①②の回帰テストとして、関数を 2 つ足した
    （`test_commands_2_refuses_a_record_place_overlapping_the_tree_or_the_out` 6 件、
    `test_the_same_arguments_after_an_attempt_end_with_9_before_the_left_record_and_out` 4 件）。既存の 2 関数に場合を足した
    （`test_a_refusal_before_the_marker_pushes_nothing_and_starts_nothing` に 4 件、
    `test_every_marker_field_is_checked_not_only_its_presence` に 1 件）。第 4 回審査の 2 関数（上）。41 → 45 関数、118 → 148 件
  - 消した・名前を変えた関数はない
- 除く（OP1 で全体に対して走らせる）：`test_k4_study3_0045.py` の
  `test_the_contract_runner_expects_the_names_of_the_seed_module`（子の pytest で合成の seed のテストの名前を集める）、
  `test_the_seed_module_uses_only_unused_contract_numbers`（合成の seed のテストを読み込む）、
  `test_every_mention_of_the_contract_range_is_a_known_path`（リポジトリ全体の `git grep`）
- 走らせない：合成の seed のテスト、OP1 の組①・②、`test_k4_gate_0045.py`、ほかのテスト、全体のテスト

### 4.2 場所と書き出し

- 事前の確かめ：`df -B1 --output=avail /home/claude` の空きが **3,000,000,000 以上**（§4.4 の一時の見込み 1.5 GB の 2 倍）。
  `/tmp/pytest-of-root` の名前の一覧（中身を読まない）を記録する
- 専用の場所：`mktemp -d /home/claude/cap2-devtest.XXXXXX`（0700）。作った直後に、実の道・所有・0700・装置番号・inode を記録し、
  `/home/claude` と同じ装置であることを確かめる。中に `export/`・`tmp/`（0700。中に何もない）・`log/` を作る。pytest の基底は
  `<専用>/tmp/basetemp-dev`（まだない場所）
- 書き出し：PR の head の commit から、まず `git -c gc.auto=0 -c maintenance.auto=false -c core.fsmonitor=false archive -o
  <専用>/export.tar <commit> -- src pyproject.toml tests/anima_test_support.py tests/integration experiments/0045_k4_forward_gate
  experiments/0042_as2b_rule_weight_transplant experiments/as1_closed_loop experiments/as2b_choice experiments/0012_passive_world
  experiments/0038_as2b_forward_gate` の終了の値が 0、次に `tar -xf <専用>/export.tar -C <専用>/export` の終了の値が 0 であることを、
  それぞれ確かめる（どちらかが 0 でなければ止める）。作業木を作らない・切り替えない。主の clone の index と作業木に触れない。
  前の版の書き出しは、通常のファイルの大きさの和で 36,578,165 B
- 書き出しは git の管理の情報を持たないので、リポジトリ全体の検証には使わない（§4.1 の除いた三つ）

### 4.3 環境と命令

- 環境は `env -i` で作り、決めた値だけを置く：`PATH`・`HOME`・`LC_ALL=C.UTF-8`・`TMPDIR=<専用>/tmp`・
  `PYTEST_DEBUG_TEMPROOT=<専用>/tmp`・`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`・`PYTHONDONTWRITEBYTECODE=1`・`PYTHONNOUSERSITE=1`・
  `GIT_CONFIG_COUNT=3`（`gc.auto=0`・`maintenance.auto=false`・`core.fsmonitor=false`。キーと値まで明示）・
  `ANIMA_0045_TEMP_GUARD={"tmpdir": "<専用>/tmp", "basetemp": "<専用>/tmp/basetemp-dev", "status":
  "<専用>/tmp/temp-guard-dev.json", "phase": "dev"}`。`PYTEST_ADDOPTS`・`PYTHONPATH`・`PYTHONOPTIMIZE` は置かない
- **`-B` の明示**：`-I`（隔離のモード）の下では `PYTHON*` の環境変数は読まれない。前の版では `PYTHONDONTWRITEBYTECODE` が効かず、
  書き出しの中に `__pycache__` が 20 ディレクトリ、2,871,944 B できた。そこで、隔離のモードは保ったまま、起動の手順と exec の後の
  pytest の両方に `-B` を明示し、起動の手順の中で `sys.flags` の両方を確かめる。環境の `PYTHONDONTWRITEBYTECODE`・
  `PYTHONNOUSERSITE` は、`-I` なしで起動される孫の python のために残す。凍結した口（`run_contract_seeds.py`）は変えない
- 子の確かめ（走らせる前）：同じ環境の `python3 -I -B -c 'import tempfile; print(tempfile.gettempdir())'` が `<専用>/tmp` と同じで、
  その後 `<専用>/tmp` が空。違えば止める
- 起動（`<専用>/export` で、同じ環境）：次の小さな起動の手順を `python3 -I -B` で実行し、一覧を一度だけ読んで確かめた配列だけを
  pytest に渡す。どれかが合わなければ、pytest を起動せずに終了の値 3 で止める

```python
import ast, hashlib, os, re, sys
WANT_SHA = "41b71b691dd8d66f6931a874e37b178478fd8e5ff9366af035414b1137fcffc9"
FILES = ("test_k4_study3_0045.py", "test_k4_recheck_0045.py", "test_k4_study3_capacity2_0045.py")
path = "experiments/0045_k4_forward_gate/study3_capacity2_devtest_nodes.txt"
try:
    assert sys.flags.isolated and sys.flags.dont_write_bytecode   # 起動側の -I と -B
    raw = open(path, "rb").read()                       # 一度だけ読む
    nodes = raw.decode("utf-8").split("\n")
    assert hashlib.sha256(raw).hexdigest() == WANT_SHA and nodes[-1] == ""
    nodes = nodes[:-1]
    assert len(nodes) == 186 and len(set(nodes)) == 186
    form = re.compile(r"^tests/integration/(" + "|".join(re.escape(f) for f in FILES) + r")::(test_[A-Za-z0-9_]+)$")
    defined = {f: {n.name for n in ast.parse(open("tests/integration/" + f, encoding="utf-8").read()).body
                   if isinstance(n, ast.FunctionDef)} for f in FILES}
    for node in nodes:
        m = form.match(node)
        assert m and m.group(2) in defined[m.group(1)]
except Exception:
    sys.exit(3)                                         # pytest を起動しない
os.execv(sys.executable, [sys.executable, "-I", "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts=",
                          "--rootdir", os.getcwd(), "-c", os.path.join(os.getcwd(), "pyproject.toml"),
                          "--basetemp=" + os.environ["TMPDIR"] + "/basetemp-dev", *nodes])
```

  出力は `<専用>/log/pytest.txt` に向ける。`--basetemp` を与えるので、pytest は `/tmp/pytest-of-root` を計算も片づけもしない
- 走らせた後：`<専用>/tmp/temp-guard-dev.json` がちょうど `{"ok": true, "phase": "dev"}`（子の開始時の確かめが通った）、
  `/tmp/pytest-of-root` の名前の一覧が前と同じ。どちらかが違えば報告して止める（片づけにも進まない）

### 4.4 ディスクの見込み

| 項目 | 前の版の計画 | この版の計画 |
| --- | --- | --- |
| 一時の最大の見込み | 600 MB（測っていない。撤回） | **1.5 GB**（観測した空きの減りに約 42％の余裕） |
| 事前の空きの条件 | 1,200,000,000 以上（撤回） | **3,000,000,000 以上**（見込みの 2 倍） |
| 片付けの後の復帰 | 事前から 1 MiB 以内 | 同じ。超えたら再試行せず、止めて報告する |

- 根拠：`23370e1` の 1 回で、事前から片付けの直前までに空きが 1,053,323,264 B 減った（書き出しと `__pycache__` を含む。実行中の
  最大は測っていない）。1.5 GB はその約 1.424 倍で、従来の「事前は見込みの 2 倍」を当てて 3.0 GB とする（判定 #7882566785 の目安）
- 前の版の 1 回との対象の差：件数が 7.3％増える（§4.1。足した 30 件は、一時の正本・作業木を作るテスト）。`-B` で `__pycache__`
  （約 2.9 MB）はできない。どちらも余裕の中と見るが、実行中の最大を測っていないので、見込みは仮定のまま
- W：16:14:17 JST の W の残額は 79,200,512（判定 #7882566785。P1 から事前までの 11,599,872 と、前回の復帰差 1,253,376 を一度だけ
  計上）。実空き − W の残額 ＝ 3,805,175,552、P1 の比較の 3,450,000,000（組①の一時物 420 MB と転用 6 件の未発生分を含む）に対し ＋355,175,552
- 一時の最大のあいだは、この余裕を下回る（実空きが 1.5 GB 減れば、実空き − W の残額は約 2.3 GB）。片付けの後に戻すので、容量の
  試験の時の余裕には残らない。戻らない分は、1 MiB 以内でも、判定の側で変更文書 §9.5 に従って W に計上する
- 参考：16:14:17 の実空き 3,884,376,064 は事前の条件を満たすが、走らせる直前に計り直す

### 4.5 片付け

- 片付けの直前に：専用の場所の実の道・所有・0700・装置番号・inode が作った時の記録と同じこと、`/proc/self/mountinfo` にその場所と
  その中の取り付けがないこと、自分のプロセスに、その場所の中を作業の場所にしたものが残っていないこと（`/proc/<pid>/cwd`）、
  主の clone の `git worktree list` にその場所の中のものがないことを確かめる。一つでも合わない・確かめられないなら止めて報告する
- 消すのは、作った時に記録した一つの場所だけ（接頭辞では決めない）。ほかの一時のファイル・`/tmp/pytest-of-root`・保全物・作業木には
  触れない
- `df -B1 --output=avail /home/claude` を片付けの直前と直後に取り、直後の空きが、走らせる前の空きから 1 MiB 以内に戻ることを
  確かめる。戻らなければ報告して止める

### 4.6 補助の記録（置き場と取る値）

- 置き場：専用の場所の外の `/home/claude/cap_prep/devtest-<head の先頭 12 字>/`（片付けで消えない）。事前の `df` を取る前に、空の
  ディレクトリとして作る。中のファイルは 3 つまで（`before.txt`・`identity.txt`・`after.txt`。追記で書く）。テストの出力・封印・
  seed の値・環境の全体は書かない
- 取る値
  - `before.txt`（事前）：head・main・一覧の SHA-256、`df` の空き（時刻つき）、`/tmp/pytest-of-root` の直下の名前、主の clone の
    `git worktree list`、正本の claims の数
  - `identity.txt`（作った直後と、片付けの直前）：専用の場所の実の道・所有・モード・装置番号・inode
  - `after.txt`（走らせた後・片付けの直前・直後）：終了の値、pytest の最後の要約の 1 行、ガードの成否の file の中身、
    `/tmp/pytest-of-root` の直下の名前、片付けの直前・直後の `df`（時刻つき）、下の大きさ
- 大きさ（走らせた後、片付けの前）：**まず専用の場所の同一性（実の道・所有・0700・装置番号・inode が作った時と同じ）と、その場所と
  その中に取り付けがないことを確かめてから**、その内側だけを数える（`find -P`・`du -x -P`。symlink をたどらず、装置をまたがない）。
  確かめが合わなければ数えずに止めて報告する。見かけの大きさ ＝ 通常のファイルの `st_size` の和
  （`find -P <場所> -type f -printf '%s\n'` の和。ディレクトリの項目とブロックの割り当てを含まない）と、割り当て ＝
  `du -sB1 -x -P <場所>`。対象は `export.tar`・`export/`・`tmp/`・`log/` と専用の場所の全体、`export/` の中の `__pycache__` の数と
  和。どれも実行中の最大ではない
- 照合の記録と一時物の区別：専用の場所の中で照合の記録に当たるのは、子の開始時の確かめの成否の file
  （`<専用>/tmp/temp-guard-dev.json`）だけ。その中身を、片付けの前に `after.txt` に写す。ほかは一時物で、片付けで専用の場所ごと消す
- 補助の記録の 3 つのファイルは事前の `df` の後に書くので、復帰差に含まれる（割り当てが各 4 KiB なら合わせて 12 KiB で、1 MiB に
  比べて小さい）。結果の報告の下書きは、片付けの直後の `df` の後に書く

### 4.7 承認が要るもの

§4.1 の 186 の関数の collect と実行、専用の場所の作成と削除、補助の記録の場所の作成と §4.6 の値の取得、その前後の `df` と
`/tmp/pytest-of-root` の名前の一覧。通らないテストがあれば、通らなかった名前と、seed を使わないテストの出力から分かる原因だけを
報告し、直す PR の版と再実行は別の判断を受ける。

### 4.8 前の版（`23370e1`）で行った 1 回の記録

- 許可は第 3 回審査 #6428624930、報告は [#7882460909](https://github.com/ushinonaruki/anima-ll/pull/234#issuecomment-7882460909)、
  判定は #7882566785
- 結果：1 回の起動、終了の値 0、413 passed（392.33 秒）、失敗・エラー・skip・xfail なし。子のガード `{"ok": true, "phase":
  "dev"}`。旧 `/tmp/pytest-of-root` の直下の名前は変わらない。専用の場所の 1 件だけを片付けた
- 空き：事前 3,885,629,440 → 片付けの直前 2,832,306,176 → 直後 3,884,376,064。復帰差 −1,253,376 B（1 MiB を 204,800 B 超過）。
  原因は不明（調べていない）
- 小さな記録 4 件（専用の場所の外。私の作業用の場所 `/home/claude/cap_prep/` の直下）

| ファイル | 用途 | 大きさ | 書いた時刻（JST） |
| --- | --- | ---: | --- |
| `devtest_pre_worktrees.txt` | 事前の、主の clone の worktree の一覧（21 件の道だけ） | 679 B | 16:06:29 |
| `devtest_dir.txt` | 作った専用の場所の道 | 33 B | 16:06:29 |
| `devtest_identity.txt` | 作った直後の同一性（実の道・uid・モード・装置番号・inode・種類） | 90 B | 16:06:29 |
| `devtest_identity_now.txt` | 片付けの直前の同一性（同じ欄） | 90 B | 16:13:55 |

  - 大きさと時刻は、`b5cb5db` の提出のために、既存の自作の記録のメタデータを `ls -l` で改めて読んだ値（中身は私が書いた記録だけ。
    新しい計量ではない）。各 4 KiB の割り当ては仮定
  - 4 件とも、事前の `df`（16:06:18）の後、片付けの直後の `df`（16:14:17）の前に書いた。割り当てが 1 件 4 KiB なら合わせて
    16,384 B で、復帰差の約 1.3％にとどまる（割り当ての単位は確かめていない）。残りの差の原因は不明のまま
  - ほかに作業用の場所に書いた結果の報告の下書きは 16:15:12 で、片付けの直後の `df` より後。pytest は、このセッションの道具の
    背景の実行で起こした。その実行の出力のファイルは道具の側の場所にあり、場所と大きさは手元の記録にない（不明）
- 補足の大きさ（走らせた後、片付けの前に取った見かけの値。どれも専用の場所の中）：全体 662,382,362、`export.tar` 37,335,040、
  `export/` 39,450,109（走らせる前は 36,578,165）、`tmp/` 585,594,592
  - 取り方：手元に残る記録に、正確な命令の列はない（不明）。値の関係からは、通常のファイルの `st_size` の和（ディレクトリの
    項目とブロックの割り当てを含まない）と判断できる。走らせる前の `export/` が、書き出し元のファイルの大きさの和（第 3 回審査の
    36,578,165 B）とちょうど同じで、全体は三つの和より 2,621 B 大きいだけ（その内訳は記録にない）
  - `export/` の増え 2,871,944 B は、`__pycache__` の 20 ディレクトリの中のファイルの和と同じ
  - 空きの減り 1,053,323,264 と見かけの和 662,382,362 の差は、ブロックの割り当てなどと見られるが、測っていない。この差から、
    専用の場所の残りや、専用の場所だけの使用量は決まらない

## 5. OP1 の組①の見通し（計画だけ。判定 #7882566785 の 3、第 4 回審査）

- **対象**：今の `CONTRACT_SUITE` の 9 ファイル（`study3.py` L139–144）。旧い組①は 8 ファイル（base の main と同じ。手引き §6.1）で、
  手引き §11 で `test_k4_study3_capacity2_0045.py` を足した。開発テストの 3 ファイルとの共通は 2 つ（`test_k4_study3_0045.py`・
  `test_k4_study3_capacity2_0045.py`）。`test_k4_recheck_0045.py` は組①に入らず、組①のほかの 7 ファイルは開発テストに入らない
- **開発テストの空きの減りを、そのまま組①に充てない。** 分かっている値は二つだけ：旧い組①（8 ファイル）の一時の場所の報告値
  約 420,000,000（R1 L471。見かけの大きさで、ブロックの割り当ては不明）と、開発テスト（3 ファイル。書き出しを含む）の空きの減り
  1,053,323,264
- **見込み T1（検討用の仮定）＝ 1.5 GB**：二つの和 1,473,323,264 を切り上げた値。共通の 2 ファイルの重なり・検算のテスト・書き出しを
  含む点で多めに、旧い 420 MB のブロックの割り当ての差と、旧い組①の後に変わったテストの増えを含まない点で少なめになりうる。
  実測ではない
- **共通の前提**：16:14:17 の W の残額 79,200,512、実空き − W の残額 ＝ 3,805,175,552。従来の他の仮定（K ＋ S ＋ Rm ＋ 1.6 GB ＝
  2,680,000,000、O1・O2 各 25,000,000、転用 6 件の未発生分 6 × 50,000,000）は固定

**比較（二つの仮定を混ぜない）**

| 筋書き | 組①の一時物の仮定 | P2 の比較額（実空き − W の残額） | 3,805,175,552 との差 |
| --- | --- | ---: | ---: |
| 参考：旧い見積もり（P1 の比較） | 420,000,000 を残す | 3,450,000,000 | ＋355,175,552 |
| A 組①の一時物を残す | T1 ＝ 1,500,000,000 を残す | 4,530,000,000 | **−724,824,448** |
| B 受理の後に全額戻せる（変更文書 §9.4） | 残す量に入れない | 3,030,000,000 | **＋775,175,552** |

- 比較額の内訳：A ＝ 2,680,000,000 ＋ 50,000,000 ＋ 1,500,000,000 ＋ 300,000,000。B ＝ 2,680,000,000 ＋ 50,000,000 ＋ 300,000,000。
  旧い見積もりの行は 420,000,000 での比較で、A・B の行と混ぜない
- A は T1 のもとで比較額に 724,824,448 足りないので、P2 で OP1 をしない見込み。成り立たせるには、その分の R の追加が要る
- **B を次の計画の第一候補とする**（第 4 回審査）。運用の確かめとして、OP1 の直前の実空き ≥ 2 × T1 ＝ 3,000,000,000 を提案上の目安に
  置く（16:14:17 の実空き 3,884,376,064 は満たすが、直前に計り直す）

**B の前提：残す照合の記録と、受理の後に整理できる一時物の区別（変更文書 §9.4）**

組①の口（`run_study3_contract.py`）は、子ごとに TMPDIR の直下へ次を作る（`guard_paths`）。一時の場所の全体を一括で消せる前提には
しない。

| TMPDIR の中のもの | 区分 | 扱い |
| --- | --- | --- |
| TMPDIR そのもの（回ごとの新しい場所。0700） | 照合の記録の置き場 | 残す |
| `temp-guard-collect.json`・`temp-guard-run.json`（子の開始時の確かめの成否） | **照合の記録** | 残す（数 KiB） |
| `basetemp-collect/`・`basetemp-run/`（子の pytest の基底。入れ子の子の一時物もこの中） | **記録でない新規の一時物** | OP1 の承認の記録で、この二つを名前で前もって指定した場合だけ、組①の受理の後に §9.4 の確かめを経て整理できる |
| 上のどれでもないもの（見込んでいない） | 不明 | 整理しない。残す量に入れる |

- 戻った量は整理の直前・直後の `df` で記録し、戻らない分（指定した一時物の未回収分）を、残す量に一度だけ含める
- 組①の出力（`--out`）・console・封印・札・結果は、どれも TMPDIR の外にあり、整理の対象にしない
- P1 の成立の履歴は維持する。P2 は未判定。OP1 の組①の実行、R の確保、組①の一時物の整理は、どれも承認されていない（計画だけ）
- 組①は凍結の口（`run_contract_seeds.py` の子の pytest）で走るので、開発テストの `-B` は組①には及ばない。組①の後に作業木に
  残るのは `__pycache__` などの生成物（S2 の仮割当の見込み）

## 6. 組②の範囲の照合の修正（組①の受理 #6512890654 の「組②を止める根拠」への対応）

### 6.1 問題と、直したこと

- **問題**：組②の口は、集める前に正本の全 branch の先端を読み、契約の範囲の数が決めた道のほかに出れば走らせない。契約の札も
  branch なので、受理した旧い組②の結果（札 `f65ddc50…` の `result.json`）が必ず当たる。命令に 2 か所、テスト名に 33 か所ある。
  凍結の照合は branch の名を落として道と数だけを返すので、口の側では、旧い記録とほかの同名のファイルを区別できない
- **公開記録での確かめ**（2026-12-26。読むだけ）：正本の 229 本の branch の先端で、決めた道のほかに範囲の数が出るのは、この 1 件
  だけだった。今回の組①の結果と、ほかの 3 枚の札（組③・関門・旧い組①）には出ない
- **直したこと**：`run_study3_contract.py` の組②の照合だけを、branch と commit を落とさない形にした（手引き §6.2）。区別するのは
  `REVIEWED_RECORDS` の 1 件だけで、札の名・先端の commit・道・blob・中身の SHA-256 がすべて同じ出現に限る。最初の版（`838a651`）は
  検索の失敗と途中の変化を見逃す場合があり、第 1 回審査を受けて直した（§6.5）
- **採らなかった案**：`result.json` を決めた道に足す、claims を読む対象から外す、旧い札を動かす・消す、道と数にまとめた後に差し引く。
  口を変えずに `TOOL_FILES` の外の別の口から呼ぶ案も採らない（組①の作り直しは避けられるが、照合の動きが道具の同一性の外に出る）

### 6.2 影響表

| 対象 | この変更の後 | 根拠 |
| --- | --- | --- |
| `980d96f` の固定と、組①の受理 | **その版の結果として残る。** 新しい版には充てない | `run_group_problems` は、走らせた commit と測定の commit で `TOOL_FILES`・対象のテスト・`src` が同じことを求める。口と `test_k4_study3_0045.py` が変わる |
| 測定の commit | 統合の後に固定し直す | `check_approval` は、測定の commit から HEAD までの変更を記録の JSON だけに限る |
| 組② | 新しい GO で 53 件を一度 | 旧い組②の版（`a706823d`）とも、道具が違う |
| 組① | 新しい GO で 9 ファイル全部を一度。件数の静的な見込みは 1,753 ＋ 40 ＝ 1,793（足した 10 関数） | 部分だけを走らせて、旧い結果と合わせることはできない |
| 組③（#222 の 54 件） | 走らせ直さない。新しい測定の commit で同一性を照らす | `gate.py`・`run_contract_seeds.py`・K4 の runtime・seed のテスト・宣言を変えていない |
| 凍結の道具・`src`・事前登録・変更文書・固定の設計・F1〜F3・R1・R2・OP1〜OP14 の判定 | 変えない | 差分は口・テスト・手引き・この文書の 4 ファイルだけ |
| 段の承認の記録（`tool_files` など） | まだないので、直すものはない。作るときは新しい版の値を使う | — |

**順**（第 1 回審査で採用）：この PR の修正・再審査・統合 → 測定の commit の固定 → **組② → 組①** → 組③の同一性の照合。組②が札の後で不成立になり、口をまた変えることになっても、
組①の実行が無駄にならない。どの実行も、別の明示の GO の後だけ。

### 6.3 記録の置き場所と、残ること

- **審査済みの記録の表は、口の中に固定する**（第 1 回審査で採用）。main の記録の JSON に移す案は採らない。表が道具の同一性の外に出て、
  何を区別したかが、測定の版と結び付かなくなるため
- 新しい組②の結果も、合否にかかわらず範囲の数を含む公開の記録になる。自動では区別しない。その後にもう一度組②を走らせるなら、独立の
  審査を経て表に足し、測定の commit の固定と組①をやり直すことになる。**ここに書いたことは、走らせ直してよいという意味ではない**

### 6.4 確かめたこと（静的だけ）と、していないこと

- 変えた Python の 2 ファイルの構文（`ast.parse`）と ruff（`--no-cache`）。指摘は、変える前と同じ 3 件だけ（どれもテストの、この
  変更の前からの行）
- テストは 99 → 109 関数（足した 10 関数、静的な見込み 40 件）。main `980d96f` にあったテストの関数は一つも変えていない。最初の版で
  足した 7 関数（21 件）は、この版で書き直した。架空の小さな正本と架空の範囲だけを使い、テストの名前に契約の範囲の数を入れない
  （組①の公開の結果に出て、組②の照合に当たるのを避ける）
- テストを集めていない・走らせていない。口を起動していない。脳・seed を動かしていない。番号の算出・予約・照合、計量、測定の
  commit の固定、承認の記録、札の作成・変更・削除、既にある作業木の変更をしていない

### 6.5 第 1 回審査（#6514154822）の 2 点と、直し

| 指摘 | 最初の版（`838a651`）で起きること | 直し |
| --- | --- | --- |
| 1 検索の失敗を見逃す | `git grep` が終了の値 1・両方の出力が空、または 0 のまま行が欠けても、出現がないとみて通る。五つの欄の違いは、出現があるときだけ効く | 五つの欄のどれかが違えば、出現の有無によらず拒む。旧い結果の中身から直に読んだ数（35 か所）と、検索の結果の同じ札・commit・道の数を、まとめる前に重ねて比べ、同じでなければ拒む |
| 2 途中の変化を見逃す | 取り直した時にだけ現れて消えた branch は、範囲の数がなければ通る | 取り直した後の追跡の ref が、「前に読んだ正本の一覧 ＋ 前から手元に残る、正本にない ref」とちょうど同じことを求める。検索の後にも、正本と追跡の両方を読み直す。残る ref は消さず、中身も読む |
| 2 読み取りの警告を見逃す | 標準エラーを見るのは `git grep` だけ。ほかの命令は凍結の `out`・`remote_refs` を通り、終了の値が 0 なら標準エラーを捨てる | 照合に使う 6 種の命令（`ls-remote`・`fetch`・`for-each-ref`・`grep`・`rev-parse`・`cat-file`）を、終了の値と標準エラーの両方を見る一つの関数に通す。凍結の `gate.py`・`run_contract_seeds.py` は変えない |

足したテスト（10 関数、静的な見込み 40 件）

| 関数 | 件 | 確かめること |
| --- | ---: | --- |
| `test_the_scan_keeps_every_mention_of_the_frozen_scan_and_tells_only_the_reviewed_result_apart` | 1 | 凍結の照合と同じ出現を読む。正常なら通る |
| `test_a_mention_outside_the_reviewed_claim_stays_unknown` | 5 | 同じ中身・同じ commit・似た中身・別のファイル・`/HEAD` で終わる名は未知のまま |
| `test_a_reviewed_record_that_differs_in_any_field_is_refused` | 5 | 動いた・消えた・blob・SHA-256・道の違いは、どれも拒む |
| `test_a_search_that_does_not_show_the_reviewed_result_is_refused` | 4 | 検索が空、旧い結果の全部が欠けて決めた道だけ、1 か所だけの欠け、欠けと中身の違いの組み合わせ |
| `test_a_change_of_the_branches_seen_during_the_scan_is_refused` | 3 | 途中だけの追加、途中だけの移動、検索の後の追加（どれも範囲の数はない） |
| `test_a_tracked_ref_left_from_before_is_kept_and_read` | 2 | 前から残る ref は、数がなければ通り、あれば未知。消さない |
| `test_every_git_read_of_the_scan_must_succeed_without_a_word_on_stderr` | 12 | 6 種の命令 × 失敗・終了の値 0 の警告 |
| `test_the_reviewed_records_name_one_exact_claim_file` | 1 | 表が 1 件で、形が正しい |
| `test_a_scan_that_cannot_be_trusted_ends_with_2_and_nothing_collected_run_or_pushed` | 6 | 口の入口から。正常 1 件は集める 1・走らせる 1・push 2、異常 5 件は終了の値 2・0・0・0 と、拒んだ理由 |
| `test_an_unknown_mention_refuses_the_seed_group_and_the_command_line_uses_the_scan` | 1 | 未知があれば終了の値 2・0・0・0。差し替えなしなら、この照合が使われる |

- push は、札の一覧を前後で比べるのでなく、その呼び出しで git に渡した `push` の回数を数える
- **確かめていないこと**：実物の旧い結果で、直に読んだ数と検索の数が同じになること。数え方は同じ形の式で、前後の字がどれも ASCII なので
  同じになる見込み（前の提出と第 1 回審査のどちらの数え方でも 35 か所）だが、この版では実物に当てていない。違えば、口は走らせずに
  止まる

### 6.6 足したテストだけの開発確認の案（別の承認の後にだけ、一度行う）

§4 の計画（186 関数）はそのままでは使わない。対象・環境・容量が違うので、次に置き換える。

- **対象**：この PR の head の commit（提出の報告に書く）と、§6.5 の表の 10 関数だけ。2 ファイルの SHA-256 は、口が
  `e76f90ef69d991238a855eb52349e32f66b7944960da9be084dcf8c581c7bbe0`、テストが
  `468c83c7cdc4586fb7505044f6d112801c2d43880c3ac57896a130dec8d44326`。期待は 40 件。ほかのテスト、合成の seed のテスト、`test_every_mention_of_the_contract_range_is_a_known_path`
  （リポジトリ全体の検索）は走らせない
- **架空の正本だけ**：どのテストも `tmp_path` の中の bare の git だけを正本とする。環境に `GIT_ALLOW_PROTOCOL=file` を置き、手元の道の
  ほかへの取得・送信を git に拒ませる。GitHub の API の照合は差し替えてあり、認証の値は環境に渡さない
- **場所**：`mktemp -d /home/claude/pr235-devtest.XXXXXX`（0700）の中に `export/`・`tmp/`・`log/`。書き出しは §4.2 と同じ道の一覧の
  `git archive`。作業木を作らない。S2・組①の出力・ほかの保全物を読み書きしない
- **環境**：`env -i` に、`PATH`・`HOME`（アプリの git の保護と署名を変えないため、今の値のまま）・`LC_ALL=C.UTF-8`・`TMPDIR`・
  `PYTEST_DEBUG_TEMPROOT`（どちらも `<専用>/tmp`）・`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`・`PYTHONDONTWRITEBYTECODE=1`・
  `PYTHONNOUSERSITE=1`・`GIT_ALLOW_PROTOCOL=file`・§4.3 の `GIT_CONFIG_*` の三つ・`ANIMA_0045_TEMP_GUARD`（区分 `dev`。子のガード）
  だけ。Python は組①で使った専用の環境（`/home/claude/0045-deps-980d96f/venv/bin/python3`）を読むだけで使い、導入・更新をしない。
  前後で、そのファイルの名・大きさ・更新の時刻の一覧が同じことを確かめる
- **起動**（`<専用>/export` で一度だけ。`timeout -k 30 900` を付ける）：次を `python3 -I -B` で実行する。合わなければ pytest を起動せずに
  終了の値 3

```python
import ast, hashlib, os, sys
SHA = {"experiments/0045_k4_forward_gate/run_study3_contract.py": "e76f90ef69d991238a855eb52349e32f66b7944960da9be084dcf8c581c7bbe0",
       "tests/integration/test_k4_study3_0045.py": "468c83c7cdc4586fb7505044f6d112801c2d43880c3ac57896a130dec8d44326"}
TEST = "tests/integration/test_k4_study3_0045.py"
NAMES = """
test_the_scan_keeps_every_mention_of_the_frozen_scan_and_tells_only_the_reviewed_result_apart
test_a_mention_outside_the_reviewed_claim_stays_unknown
test_a_reviewed_record_that_differs_in_any_field_is_refused
test_a_search_that_does_not_show_the_reviewed_result_is_refused
test_a_change_of_the_branches_seen_during_the_scan_is_refused
test_a_tracked_ref_left_from_before_is_kept_and_read
test_every_git_read_of_the_scan_must_succeed_without_a_word_on_stderr
test_the_reviewed_records_name_one_exact_claim_file
test_a_scan_that_cannot_be_trusted_ends_with_2_and_nothing_collected_run_or_pushed
test_an_unknown_mention_refuses_the_seed_group_and_the_command_line_uses_the_scan
""".split()
try:
    assert sys.flags.isolated and sys.flags.dont_write_bytecode
    data = {f: open(f, "rb").read() for f in SHA}
    assert all(hashlib.sha256(data[f]).hexdigest() == h for f, h in SHA.items())
    defined = {n.name for n in ast.parse(data[TEST]).body if isinstance(n, ast.FunctionDef)}
    assert len(NAMES) == len(set(NAMES)) == 10 and set(NAMES) <= defined
except Exception:
    sys.exit(3)
os.execv(sys.executable, [sys.executable, "-I", "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts=",
                          "--rootdir", os.getcwd(), "-c", os.path.join(os.getcwd(), "pyproject.toml"),
                          "--basetemp=" + os.environ["TMPDIR"] + "/basetemp-dev", *(f"{TEST}::{n}" for n in NAMES)])
```

- **合格の形**：終了の値 0、要約がちょうど 40 passed（失敗・エラー・skip・xfail なし）、`<専用>/tmp/temp-guard-dev.json` が
  `{"ok": true, "phase": "dev"}`、`/tmp/pytest-of-root` の名前の一覧と専用の環境が前と同じ。組①には充てない
- **容量（見込み。測っていない）**：書き出し 約 37 MB と tar 約 38 MB、`__pycache__` 約 3 MB、小さな正本 32 件 × 1 MB 以下、道具一式を写す
  正本 7 件 × 5 MB 以下で、約 150 MB。余裕を見て **300 MB** と置き、直前の空き 600,000,000 B 以上を条件にする
- **止める条件**：commit・SHA-256・環境・保全物・空きのどれかが合わない・読めない（起動しない）。900 秒を超えた、合格の形でない
  （結果を報告し、走らせ直さない・直さない・片付けない）。通らないテストは、名前と、seed を使わない出力から分かる原因だけを報告する
- **片付け**：合格の形のときだけ、§4.5 の確かめの後に、作った場所一つだけを消す。空きが 1 MiB 以内に戻らなければ、止めて報告する
- **承認が要るもの**：上の 10 関数を集めて走らせること、専用の場所の作成と削除、前後の空きと名前の一覧の読み取り

### 6.7 次の P2 で、二重に数えないための区別（試算。P2 は未判定）

第 1 回審査の試算は 9,865,129,856 ＋ 942,374,912 ＋ 100,000,000 ＝ 10,907,504,768 B、組②の一時物も別に見れば ＋1,630,982,400 で
12,538,487,168 B。値の成り立ちは次のとおりで、P2 の直前に見直す。

| 費用 | 扱い |
| --- | --- |
| 旧い測定の版の作業木（S2）と専用の環境 | 支払い済み。実空きに反映されているので、足さない |
| 旧い組①の出力と一時物 | 残しているので、実空きに反映済み。足さない |
| 旧い組②の出力 | 今の環境の空きには関係しない（元の場所の存否は未確定のまま） |
| 段の計画に入っている O1・O2（各 25,000,000） | 9,865,129,856 の中に入っている。新しい版で走らせ直す分と、旧い版で使った分のどちらに当たるかを、P2 の前に決めて一度だけ数える |
| 新しい測定の版の作業木 | 942,374,912 を足す（S2 を動かさずに新しく作る場合） |
| 依存 | 版が同じで今の専用の環境を読むだけなら 0。取り直すなら、その分を足す（試算に入っていない） |
| 組①の一時物 1,630,982,400 | 9,865,129,856 の中に入っている。新しい組①の分として一度だけ数える |
| 組②の一時物 | 試算では組①と同じ額を別に置く（53 件なので多めの仮定） |
