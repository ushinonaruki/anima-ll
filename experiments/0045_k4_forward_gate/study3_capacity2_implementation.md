# 実験 0045 ③ 容量の試験に限る変更の実装（capacity2）と、開発時のテストの計画

- **位置づけ**：#233 で受理した変更文書 `study3_capacity_amendment.md` v0.3（SHA-256
  `25c87751d5cae330797d2b0cf9816ddc53fe5cb80c3d158efd371ebe7b0a786e`）の §4〜§8 を、道具に入れる実装。ChatGPT さんの承認
  （2026-12-19 23:58。vault の 議論履歴、956eb02）と、初回審査 [#6424642994](https://github.com/ushinonaruki/anima-ll/pull/234#pullrequestreview-6424642994)
  （vault 3435c3b）・第 2 回審査 [#6424825220](https://github.com/ushinonaruki/anima-ll/pull/234#pullrequestreview-6424825220)
  （vault 4d101bf）の修正の依頼の範囲：同じ PR での修正、テストの作成、静的確認、実行計画の更新と再提出
- **この PR でしていないこと**：テストを集めることも走らせることもしていない（pytest の collect・実行は未承認）。脳・seed を動かして
  いない。実物の固定の設計から `capacity2` の組を計算していない（テストは手で作った固定の設計の値だけを使い、実物の予約が算出の関数に
  届けばテストが失敗する守りを置いた）。開発テスト用の場所の作成・削除、予約・OP14 の照合、承認の記録・測定の commit・OP1・
  dry run・起動の札・monitor の起動・実験の段のどれもしていない。作業木（保全物・割り当て）、一時のファイル、`/tmp/pytest-of-root`
  に触れていない
- **確かめたこと（静的だけ）**：変えた Python のファイルの `py_compile` と、リポジトリの `pyproject.toml` による ruff。ruff の
  指摘は、変える前の版にもあった同じ指摘だけ。新しいテストのファイルの指摘はない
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
| §7 (a) 起動の順 | `precheck`（commands 2 の記録）→ dry run（直後に SHA-256 を保存）→ `launch`：札の前の確かめ（3b の再照合・P4・両記録・資源）→ 試みの印 → 作成だけの札 → 今回作ったときだけ monitor を一度 | `monitor_0045.py`（`precheck`・`launch`・`precheck_problems`・`dry_run_problems`・`launch_path_problems`・`run_dir_problems`） |
| §7 (b) 迂回の防止 | 共通の照合 `launch_marker_problems`（全桁の commit・全欄の形・札のバイト。道具・監督の前・受理の C3）。一度だけ使える `Ticket`（札のバイトを含む）。コマンドの口からの直接の本実行を拒否 | `study3.py`（`launch_marker_problems`・`marker_field_problems`・`p4_problems`）、`monitor_0045.py`（`run`・`Ticket`・`_launch_ok`） |
| §7 (c) 札の前後 | 2 札の前の拒否（未消費）、6 取れない（勝った側に影響しない）、7 成否不明（案Ⅰ）、8 monitor は起動済み・子の study3.py の前に拒否（消費済み）、9 同じ clone の再試行の拒否 | `monitor_0045.py` |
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

- 開発テストで走らせるテストを、関数の名前まで明示した（`study3_capacity2_devtest_nodes.txt`。第 2 回の修正の後は 182 の関数。§4）。子の pytest で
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
- 一覧：`study3_capacity2_devtest_nodes.txt`（182 の関数。SHA-256 `db102460c09dbbd172d34ae27e59dcef3dc17bafa4d939149b91d59c03be6ccb`）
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

## 3. 札の前後の終了の値と運用（再挑戦しない）

| 終了の値 | 意味 | 扱い |
| --- | --- | --- |
| 2 | 札の前の拒否。push も monitor の起動もしていない | 未消費。続けるかは新しい判断 |
| 6 | 札を取れなかった（既にある・変化なし・拒まれた・取り合いに負けた）。この呼び出しは起動しない | 勝った側の受理に影響しない。再挑戦しない |
| 7 | 札の取得の成否か、今回作ったことを確かめられない | 起動したものとして扱い、再挑戦せず案Ⅰで終える（正本に札が見えなくても） |
| 8 | 札を今回取り、本実行用の monitor（計測の口）を起動した後に、monitor が子の study3.py を起動する前に拒否した | 消費済み（monitor は起動済み、study3.py は起動していない）。monitor の external.json の決めた欄で事実を記録する。再挑戦しない |
| 9 | この clone で札の取得を既に試みた（試みの印がある） | 同じ clone の再試行を拒む（push しない） |
| 例外 | 札の後に途切れた | 起動したものとして扱い、再挑戦しない |

- 6・7・8・9・例外のどれでも、その場で止め、終了の値（と、あれば monitor の external.json の決めた欄）だけを報告する。どの clone・
  どの計算機・どの GO でも、もう一度 `launch` を呼ばない。続けるかは新しい独立の判断で決める（7 は案Ⅰで終える）

## 4. 開発時のテストの計画（別の承認の後にだけ行う）

この PR では行わない。承認を受けたら、次の範囲と手順だけで一度行い、結果（件数・通らなかったテストの名前）を報告する。事前の
確かめで FAIL や不明が出た時点で止め、確かめの方法に問題があっても、判断を受けるまでやり直さない。

### 4.1 範囲

- 走らせる：`study3_capacity2_devtest_nodes.txt` に書いた 182 の関数だけ（`test_k4_study3_0045.py` 96、`test_k4_recheck_0045.py`
  45、`test_k4_study3_capacity2_0045.py` 41。AST から静的に作った一覧。パラメータを持つ関数は、その全部の場合。パラメータの定義から
  の静的な見込みは 160 ＋ 135 ＋ 118 ＝ 413 件で、集めた数ではない）
- 一覧の SHA-256：`db102460c09dbbd172d34ae27e59dcef3dc17bafa4d939149b91d59c03be6ccb`（PR の head の blob と同じであることを、走らせる
  前に確かめる）
- 除く（OP1 で全体に対して走らせる）：`test_k4_study3_0045.py` の
  `test_the_contract_runner_expects_the_names_of_the_seed_module`（子の pytest で合成の seed のテストの名前を集める）、
  `test_the_seed_module_uses_only_unused_contract_numbers`（合成の seed のテストを読み込む）、
  `test_every_mention_of_the_contract_range_is_a_known_path`（リポジトリ全体の `git grep`）
- 走らせない：合成の seed のテスト、OP1 の組①・②、ほかのテスト、全体のテスト

### 4.2 場所と書き出し

- 事前の確かめ：`df -B1 /home/claude` の空きが 1,200,000,000 以上（一時の最大の見込みの 2 倍）。`/tmp/pytest-of-root` の名前の一覧
  （中身を読まない）を記録する
- 専用の場所：`mktemp -d /home/claude/cap2-devtest.XXXXXX`（0700）。作った直後に、実の道・所有・0700・装置番号・inode を記録し、
  `/home/claude` と同じ装置であることを確かめる。中に `export/`・`tmp/`（0700。中に何もない）・`log/` を作る。pytest の基底は
  `<専用>/tmp/basetemp-dev`（まだない場所）
- 書き出し：PR の head の commit から、まず `git archive -o <専用>/export.tar <commit> -- src pyproject.toml tests/anima_test_support.py
  tests/integration experiments/0045_k4_forward_gate experiments/0042_as2b_rule_weight_transplant experiments/as1_closed_loop
  experiments/as2b_choice experiments/0012_passive_world experiments/0038_as2b_forward_gate` の終了の値が 0、次に
  `tar -xf <専用>/export.tar -C <専用>/export` の終了の値が 0 であることを、それぞれ確かめる（どちらかが 0 でなければ止める）。
  作業木を作らない・切り替えない。主の clone の index と作業木に触れない。追跡されたファイルの大きさの和は約 37 MB
- 書き出しは git の管理の情報を持たないので、リポジトリ全体の検証には使わない（§4.1 の除いた三つ）

### 4.3 環境と命令

- 環境は `env -i` で作り、決めた値だけを置く：`PATH`・`HOME`・`LC_ALL=C.UTF-8`・`TMPDIR=<専用>/tmp`・
  `PYTEST_DEBUG_TEMPROOT=<専用>/tmp`・`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`・`PYTHONDONTWRITEBYTECODE=1`・`PYTHONNOUSERSITE=1`・
  `GIT_CONFIG_COUNT=3`（`gc.auto=0`・`maintenance.auto=false`・`core.fsmonitor=false`）・`ANIMA_0045_TEMP_GUARD={"tmpdir":
  "<専用>/tmp", "basetemp": "<専用>/tmp/basetemp-dev", "status": "<専用>/tmp/temp-guard-dev.json", "phase": "dev"}`。
  `PYTEST_ADDOPTS`・`PYTHONPATH` は置かない
- 子の確かめ（走らせる前）：同じ環境の `python3 -I -c 'import tempfile; print(tempfile.gettempdir())'` が `<専用>/tmp` と同じで、
  その後 `<専用>/tmp` が空。違えば止める
- 起動（`<専用>/export` で、同じ環境）：次の小さな起動の手順を `python3 -I` で実行し、一覧を一度だけ読んで確かめた配列だけを
  pytest に渡す。どれかが合わなければ、pytest を起動せずに終了の値 3 で止める

```python
import ast, hashlib, os, re, sys
WANT_SHA = "db102460c09dbbd172d34ae27e59dcef3dc17bafa4d939149b91d59c03be6ccb"
FILES = ("test_k4_study3_0045.py", "test_k4_recheck_0045.py", "test_k4_study3_capacity2_0045.py")
path = "experiments/0045_k4_forward_gate/study3_capacity2_devtest_nodes.txt"
try:
    raw = open(path, "rb").read()                       # 一度だけ読む
    nodes = raw.decode("utf-8").split("\n")
    assert hashlib.sha256(raw).hexdigest() == WANT_SHA and nodes[-1] == ""
    nodes = nodes[:-1]
    assert len(nodes) == 182 and len(set(nodes)) == 182
    form = re.compile(r"^tests/integration/(" + "|".join(re.escape(f) for f in FILES) + r")::(test_[A-Za-z0-9_]+)$")
    defined = {f: {n.name for n in ast.parse(open("tests/integration/" + f, encoding="utf-8").read()).body
                   if isinstance(n, ast.FunctionDef)} for f in FILES}
    for node in nodes:
        m = form.match(node)
        assert m and m.group(2) in defined[m.group(1)]
except Exception:
    sys.exit(3)                                         # pytest を起動しない
os.execv(sys.executable, [sys.executable, "-I", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts=",
                          "--rootdir", os.getcwd(), "-c", os.path.join(os.getcwd(), "pyproject.toml"),
                          "--basetemp=" + os.environ["TMPDIR"] + "/basetemp-dev", *nodes])
```

  出力は `<専用>/log/pytest.txt` に向ける。`--basetemp` を与えるので、pytest は `/tmp/pytest-of-root` を計算も片づけもしない
- 走らせた後：`<専用>/tmp/temp-guard-dev.json` がちょうど `{"ok": true, "phase": "dev"}`（子の開始時の確かめが通った）、
  `/tmp/pytest-of-root` の名前の一覧が前と同じ。どちらかが違えば報告して止める（片づけにも進まない）

### 4.4 ディスクの見込み

- P1 の確定の空き：3,897,229,312 バイト（2026-12-19 23:02:24 JST）。W の残り 92,053,760。容量の試験の 3.45 GB に対する余裕は
  355,175,552
- 一時の最大：600 MB 以下と見込む（見積もりで、測っていない。前回の開発時のテストの残り約 420 MB、書き出し約 37 MB、新しいテストの
  一時の正本）。一時の最大のあいだは余裕を下回るが、片付けの後に戻すので、容量の試験の時の余裕には残らない
- 残り：片付けの後は 0 を目標とする。420 MB が残ると 64,824,448 バイト不足するので、片付けは必須

### 4.5 片付け

- 片付けの直前に：専用の場所の実の道・所有・0700・装置番号・inode が作った時の記録と同じこと、`/proc/self/mountinfo` にその場所と
  その中の取り付けがないこと、自分のプロセスに、その場所の中を作業の場所にしたものが残っていないこと（`/proc/<pid>/cwd`）、
  主の clone の `git worktree list` にその場所の中のものがないことを確かめる。一つでも合わない・確かめられないなら止めて報告する
- 消すのは、作った時に記録した一つの場所だけ（接頭辞では決めない）。ほかの一時のファイル・`/tmp/pytest-of-root`・保全物・作業木には
  触れない
- `df -B1 /home/claude` を片付けの直前と直後に取り、直後の空きが、走らせる前の空きから 1 MiB 以内に戻ることを確かめる。戻らなければ
  報告して止める

### 4.6 承認が要るもの

§4.1 の 182 の関数の collect と実行、専用の場所の作成と削除、その前後の `df` と `/tmp/pytest-of-root` の名前の一覧。通らないテストが
あれば、通らなかった名前と、seed を使わないテストの出力から分かる原因だけを報告し、直す PR の版と再実行は別の判断を受ける。
