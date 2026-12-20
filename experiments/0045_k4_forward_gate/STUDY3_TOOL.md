# 実験 0045 ③ の道具（容量の試験・盲検の smoke・本番・解析）

- **位置づけ**：③（両方の世界の統合の研究）の道具と契約テスト。ChatGPT さんの許可（2026-12-14、#227 の統合の後）による
- **#228 の PR では走らせない**：脳・seed を一度も動かしていない。走らせたのは seed を使わないテストだけ（その後の版ごとの
  テストの実施状況は §11.1）
- **固定したもの**：`fixed_before_gate.json` v0.2、`gate_declaration.json` v0.2、事前登録 `study3_preregistration.json` v0.2
  （SHA-256 `9f18939a…f642`）、設計図、既存の道具（`gate.py`・`k4.py`・`run_contract_seeds.py`、0042 の `measure.py`、
  AS2b・AS1 の道具）は変えない。新しいファイルだけを足した
- **次の GO**：合成の seed の契約テスト（静的審査の後）→ 独立の検算の道具の統合 → 測定の commit の固定 → OP1 の組①（既存の
  契約テスト）→ 容量の試験 → 盲検の smoke → 本番 → 解析と独立の検算。どれも別の GO（§8 の順）
- **#228 の静的審査の A〜E（6331820300）と残る 4 群（6335261217）**：研究の設計・標本・値・判定の基準を変えず、道具の欠陥と
  実行の境界だけを直した（§10 の対応表）
- **容量の試験に限る変更（#233 v0.3、`study3_capacity_amendment.md`、SHA-256 `25c87751…786e`）**：初回の容量の試験は未確定・
  不受理のまま、旧段 `capacity` は今の拒否の規則で永久に走らない。代わりの一度きりの段 `capacity2` を足し、smoke と本番の前段を
  `capacity2` にした（§11）。研究の設計・標本・値・判定の基準・事前登録は変えない

## 1. ファイル

| ファイル | 役目 | 既存の部品の使い方 |
| --- | --- | --- |
| `study3_measure.py` | 1 個体の 29 系と S0〜S5、生の記録 | `k4.build`・`clone`・`transplant`・`declare`、0042 の `Plan`・`_Probe`・`_advance_body`・`_end_record`・`_advance_each_pulse` を import |
| `study3_checks.py` | 操作の確認 OP2〜OP14（記録から。fail-closed）と、解析の段の OP13 の算術の照合（`arithmetic_problems`） | 0042 の `_o2`〜`_o15` を 29 系・12 本・二つの世界に延ばした |
| `study3_analysis.py` | 量・J_T・E_T・必ず報告する記述・札 | 事前登録の閾値の表と札の規則を読む |
| `study3.py` | 段の監督（照合・札・封印・上限・期限・結末・公開）と、解析の結果の本体の別の公開（`--publish`） | `gate.py` の葉の部品を import。段・札・記録の名に結び付いた部分だけをここに置いた |
| `monitor_0045.py` | 共通の外部の監督（一つの版）と、外部の受理の機械的な照合（`accept`） | 関門の monitor v3 と、関門の承認の記録の procedure（completeness・outcome_classes・limits_through_exit）を一般化 |
| `run_study3_contract.py` | 契約テストの口：OP1 の組①（`--suite`。旧い技術用の seed を使う既存の契約テスト）と組②（③ の合成の seed）。どちらも一つの組の一つの GO につき一度だけ | `run_contract_seeds.py` の子の pytest・封印・junit の関数を import |
| `seed_recheck_0045.py` | 手元の seed の範囲の照合の小さな共通の口（許した根の中の、先に決めた対象だけ） | 正本の全 branch の照合は `gate.scan_seed_mentions` |
| `tests/integration/test_k4_study3_0045.py` | seed を使わないテスト（122 件） | |
| `tests/integration/test_k4_study3_0045_seeds.py` | 合成の seed のテスト（53 件。まだ走らせない） | |
| `tests/integration/test_k4_study3_capacity2_0045.py` | 容量の試験に限る変更の契約テスト（seed を使わない。§11。まだ集めていない・走らせていない） | `test_k4_study3_0045.py` の一時の正本と手で作った記録を使う |

`gate.py` は凍結なので、`run_step`・`_settle`・`_finish`・`prepare`・`check_approval`・worker の監督の部分は、段の名前・
札の場所・記録の名前・公開の報告に結び付いているため `study3.py` に同じ手順で置き直した（関数の形と順は関門のまま）。

## 2. 29 系と境界（固定の設計の systems_per_individual・boundary）

- 本体 6：`B_K4WC_A1`・`B_K4WC_A2`・`B_K4WR_A1`・`B_K4WR_A2`・`B_K3WC_A1`・`B_K3WC_A2`（P_E ＝ 1,065 まで）
- B′ 3：`Bp_K4WC_A1`・`Bp_K4WR_A1`・`Bp_K3WC_A1`（関門の本体と同じ組み立てと既定のログ。P_E の後にだけ読む）
- 複製 20：`G_<K4WC|K4WR>_<A1|A2>_<Wc|Wd|tr|X1|X2>`（Pulse 1,066〜2,072）。`Wc` は移植しない、`Wd` は同じ世界の
  もう一方の本体の 12 本、`tr` は自分の 12 本、`X1`・`X2` は固定の値（C ↔ 源の 4 本だけ端、ほか 8 本は w0）
- S0〜S5 は 0042 の形：S0 本体（k* の Σ の目印つき）と B′、S1 重みと P_E の記録、S2 複製、S3 移植（介入が空）と Σ (a)、
  S4 12 本の FREEZE（advance）と Σ (b)、S5 1 Pulse ずつ進めて各 Pulse の 12 本を実測。S1〜S4 は Pulse を進めない
- T の対応：T^{W,(A1)} ＝ s(G_W_A1_Wc) − s(G_W_A1_Wd)、T^{W,(A2)} ＝ s(G_W_A2_Wd) − s(G_W_A2_Wc)

**記録**：1 個体 1 ファイル `individual_<seed>.json.gz`（`{"meta", "run"}` の JSON を gzip で無損失に縮める。時刻を入れない）。
各 Pulse の 12 本の重み（20 本 × 1,007 Pulse）と Σ の値の全体（約 100 個）をそのまま持つ。量・札は入れない。記録を省かない。
展開は 1 個体ずつメモリの中だけで行い、一時のファイルを作らない（測定の worker は書いたバイトを読み直して確かめ、解析は
1 個体ずつ読む）。そのため展開の分は、見張っている RSS（各プロセス 2 GiB・和 4 GiB）の中に入り、ディスクの上限（1 GB）は
封印の大きさで測る。上限は引き上げない。容量の試験で、展開と確認を含めた最大 RSS・時間・記録の大きさを測る

## 3. 操作の確認

| 確認 | どこで | 内容（要点） |
| --- | --- | --- |
| records | 各段 | 記録の形・系の組・欄、seed・段の札、封印の個体の組の欠け・重複・余分、解析では本番の封印の SHA-256 |
| OP1 | 札の前 | 承認の記録の `contract_tests` の三つの組（§6.1）：① `suite`、② `study3_seeds`、③ `gate_seeds` |
| OP2 | 各段 | 事前登録を含む六つの SHA-256、役、可塑の辺、全系の世界の規則・窓・手がかり・終わりの Pulse・出口、本体の介入の履歴が空、Pulse 0 の絶対の条件、配線と脳の値、W_C と W_R の Σ_0 の違いは行き先だけ、K4 と K3 の s1〜s3 の出生、走らせている間の同一性 |
| OP3 | 各段 | CT-E10 を層 A・層 B・来歴の意図から計算し直す。本体は窓 1〜25、複製は 1〜50、持ち越しなし |
| OP4 | 各段 | SE-T2（世界ごとと K3）。k* は B_A1 の層 A から |
| OP5 | 各段 | SE-T3。行き先・一対一・数、源の Receptor と W_C の x4 に出来事なし、残る予約、複製の E は元と同じ |
| OP6 | 各段 | S0〜S5 の記録の順と値、(a)・(b) の差の目録、FREEZE の値と履歴 |
| OP7 | 各段 | 20 本 × 全 Pulse の 12 本が宣言の値 |
| OP8 | 各段 | tr ＝ Wc、W^{A1} ＝ W^{A2} なら Wd ＝ Wc |
| OP9 | 各段 | SE-T5（Wc と Wd・X1・X2 の 12 対） |
| OP10 | 各段 | SE-T8（[0, w_max]、各組の和のずれ ≤ 1e-12、X の値） |
| OP11 | 各段 | SE-T1（9 本の P_E） |
| OP12 | 各段 | SE-T12（B′ 3 本） |
| OP13 | 各段 | 技術：層 A の数え直しと層 B・Σ の SHA-256（量を計算しない）。**算術（解析の二巡目だけ）**：`arithmetic_problems` が、層 A から数え直した s からの T・S・I を書き下しと解析の関数の二つの道で、P_E の Σ の接続から書き下した δ_C（三つ）・Δ・δ_R を境界の W からの解析の値と照らし、構造の前提（k* なし・12 本がビット単位で一致なら T ＝ 0 か NA で区分が合う。S に構造の札がない）を確かめる。返すのは合わなかった理由だけ |
| OP14 | 各段 | seed がその段の範囲の中で、ほかの予約と重ならない（走らせる前の全 branch の照合は承認の記録と `scan_seed_mentions`） |

**盲検**：容量・smoke・本番の測定の段と、解析の一巡目（技術の確認）では、現象の量（s・T・S・I・δ・Δ）を計算しない。
OP4 の k*（窓の番号）だけは SE-T2 の確かめに使い、表示も保存もしない。SE-T9・SE-T11 は契約テストで確かめる。

**解析の順**（審査 6331820300 の A）：
1. 全 200 個体の技術の確認（記録の形・meta・OP2〜OP12・OP13 の技術・OP14）、記録の組、本番の封印の SHA-256、道具の同一性。
   一つでも合わなければ無効（量を計算しない。`stage: technical`）
2. すべて通ったときだけ、OP13 の算術の照合（非公開の中間だけ。値を残さない）。一つでも合わなければ無効（`stage: arithmetic`）
3. すべて通ったときだけ、量・判定・記述を計算し、結果の本体を封印に書く（`stage: done`）
二巡目・三巡目は、一巡目に読んだ各個体のバイトの SHA-256 と同じことを確かめてから使う。違えば無効で、量を残さない。各巡の後に
本番の封印の SHA-256 と道具の同一性を確かめ直す。

**記述**（審査の E。新しい検定・判定を足さない）：E_T の p_nz・p_any は、定まる個体の分母と、全 200 個体の分母
（`all_individuals`）の両方を出す。S の記述に、T ≠ 0 で S が 0（両方 0・打ち消し）か NA の個体の内訳と、T の区分ごとの S の区分、
S が NA の系の名ごとの数を足した。W の恒等と δ_C の 0 の内訳は binary64 のビット列で比べる（0.0 と −0.0 は違う）。S には構造の
札を付けない（T の構造の札は S ＝ 0 を導かない）。

## 4. 段

| 段 | seed | 前の段の条件 | 公開の出力 | 時間 |
| --- | --- | --- | --- | --- |
| `capacity` | 39453〜39460 | なし（**永久に走らない**：R2 があるので今の拒否の規則に当たる。8 個体は全段で禁止） | — | — |
| `capacity2` | 変更文書 §4 の規則（固定の設計の六つの範囲の上端の最大 M の M＋1〜M＋8。数は承認の記録で固定） | なし（§5 の旧状態・§7 の起動の札） | 完了：最大 RSS（各・和）・時間・記録の大きさ。無効：状態だけ | 15 分（`capacity_test`） |
| `smoke` | 39201〜39206 | `capacity2` の完了と §5 の旧状態 | 確認ごとの ok・fail | 15 分 |
| `main` | 39001〜39200 | `capacity2` の完了と smoke の完了（全 ok）と §5 の旧状態 | 確認ごとの ok・fail | 90 分 |
| `analysis` | 本番の記録 | 本番の完了（全 ok） | 完了：全確認 ok と、封印した結果の SHA-256 だけ。無効：確認ごとの ok・fail（量を計算しない） | 60 分 |

- 失敗は区分（`resource_limit`・`exception`）だけ、未確定は状態だけ。例外の本文・進捗・件数・時間は封印した技術の記録にだけ書く
- 共有の札：`refs/heads/claims/0045-k4-study3/<段>/<事前登録の SHA-256>`。手元の記録：`attempts/study3-<段>-claim-<SHA>.json`・
  `attempts/study3-<段>-attempt-<SHA>.<結末>.json`。その段と後の段の札・結末が、手元・main・正本のどこかにあれば走らない
- 承認の記録：`approvals/study3_<段>.json`。欄は関門の v2 の形に、`prereg_id`・`prereg_sha256`・`monitor_sha256`・
  `contract_tests`（OP1）・`prior_acceptance`（前の段ごとの、結果の独立の受理の審査の URL と、main の外部の受理の記録の SHA-256）
  を足したもの。`seed_recheck` は測定の段だけ
- **前提（どの段も、札の前）**：関門の valid_pass（#226）の同一性。main の関門の 3 つの記録の SHA-256 が事前登録の
  `records_on_main_sha256` と同じ、公開の報告が事前登録の前提と同じ、外部の受理が `accepted_completed`、正本の関門の札の先端が
  記録・事前登録・外部の受理と同じで、その結末の中身が main の記録と同じ（`verify_gate_pass`）
- **前の段の完了**（#226 と同じ形）：main に、札（バイトのまま）・結末（`final_check` を除いた形）・外部の受理の記録
  `attempts/study3-<段>-external-<SHA>.json`（`accepted_completed`、C1〜C8・上限・監督がすべて真）があり、外部の受理の記録の
  SHA-256 が承認の記録の `prior_acceptance` と同じ、正本の札の先端・親子・木・中身が手元の記録と同じ。資源の生の値（`final_check`）
  は main に置かず、外部の受理の上限の真偽と、手元の原本の SHA-256 で結ぶ。容量の試験に新しい数の基準は置かず、次の段の承認には
  容量の試験の独立の受理を要る
- 解析：`--input` に本番の封印の場所を渡す。その SHA-256（`Sealed.digest`）が正本の本番の結末と同じときだけ走る（§3 の解析の順）
- **結果の本体の公開**：解析の段は、正本の結末と公開の報告に結果の SHA-256 と状態だけを書き、結果の本体は封印に置く。外部の受理が
  main に統合された後に、別の明示の処理 `study3.py --publish --input <解析の封印> --out <作業木の外のないファイル>` が、checkout が
  origin/main と同じ（`check_checkout`。外部の受理の記録を置いた未統合の branch からは出さない）こと、その main の解析の札・結末・
  外部の受理・正本の先端・封印の SHA-256・結果の SHA-256 を確かめ、書く直前に main を取り直して HEAD と外部の受理の記録が
  変わっていないことを確かめてから、結果のバイトをそのまま書き出す
- **手元の書き込みの失敗**：正本に結末を書いた後に、手元の結末の記録か公開の報告を書けなければ未確定（成功にしない）
- 資源：各プロセス 2 GiB、全プロセスの和 4 GiB、記録 1 GB（1,000,000,000 バイト）。見張りと止め方は関門と同じ。worker の群れに
  残ったプロセスは止め、止めた数と、止めた後にも残った数を分けて記録し、どちらかがあれば失敗にする
- **記録 1 GB の範囲**（固定の設計の raw と出力。monitor と受理で同じ範囲）：`--out`（封印と公開の報告）、monitor の記録の場所
  （道具の stdout・stderr と external.json）、走らせる clone の `attempts/`（手元の札と結末）、解析の `--input`（本番の封印）、
  monitor の stdout・stderr を受けたファイル、受理の出力。計り終えた後に書く external.json と受理の出力は、予約（各 1,000,000
  バイト）を上限から先に引き、書く前に実際の大きさが予約の中と確かめる（§5）。新しい容量の判定の基準は足さない

## 5. 共通の monitor（`monitor_0045.py`）

```
python -I experiments/0045_k4_forward_gate/monitor_0045.py --repo <clone> --step <段> \
  --approval experiments/0045_k4_forward_gate/approvals/study3_<段>.json --out <空の場所> --record <ない場所> [--input <本番の封印>] \
  > <monitor の stdout> 2> <monitor の stderr>
python -I experiments/0045_k4_forward_gate/monitor_0045.py accept --repo <clone> --step <段> --record <記録の場所> \
  --out <同じ --out> [--input <同じ --input>] --monitor-exit <monitor の終了の値> \
  --monitor-stdout <monitor の stdout> --monitor-stderr <monitor の stderr> --dest <ない場所>
```

関門の v3 から足したもの（審査 6331820300 の D を含む）：
- **実効の cgroup**：`/proc/self/mountinfo` と `/proc/self/cgroup` から、v1 の memory 階層と、memory を制御する cgroup2（根の
  `cgroup.controllers` に memory がある階層）を探し、自分と祖先のすべての階の上限・使用を読む。実効の上限（最小）と余裕の最小を
  記録する。memory の階層が見えない、自分の階が読めない、**途中の階のファイルがない・読めない**（ないのを許すのは本当の v2 の根の
  `memory.max` だけ）、**取り付けの根が "/" でない（祖先が見えない。`hidden_ancestors` として記録する）**、余裕が 4 GiB より
  小さい、のどれかなら起動しない
- **容量が分からないときに止める**：/proc の status で **VmRSS・VmHWM がない生きたプロセス**（消えた・ゾンビは数えない）、
  **記録の大きさの範囲（`--out`・`--record`・`attempts/`・解析の `--input` の和）**のどれかの stat・一覧の失敗、**あるはずの場所の
  消失**、起動の前のメモリ・ディスクの空きの読めないことを、0 と扱わずに止める。0 バイトにするのは、起動の前に作られていない
  `--out`（と封印の場所）だけで、一度あれば、その後はあるはず（ディスクは上限 ＋ 500 MB の空きを起動の前に要る）。見張りの上限の
  照合は、和 ＋ external.json の予約で行う
- **このセッションだけ・止めた数と残った数**：止めるのは、起動した子のセッションで、子より後に生まれたプロセスだけ。
  **直接の子は、起動の直後に開いた pidfd で止める**（まだ wait していない自分の子なので同一性が保たれる）。群れのほかのプロセスは、
  **子の生まれた時刻が読めない（born が None）なら止めない**（`identity_unknown`）。止める直前に **pidfd で押さえ、セッション番号と
  生まれた時刻を読み直し、その pidfd が生きていることを確かめてから、その pidfd にだけ** SIGKILL を送る。送った数と、送った後に
  残った数を分けて記録する。正常な終了の後に残っていたものも同じ形で数える
- **止められないときに待ち続けない**：止めた後、直接の子の終わりを `STOP_WAIT_SECONDS`（10 秒）だけ待つ。終わりを確かめられ
  なければ `child_stopped: false`・終了の値 null を記録して clean にせず（終了の値 3）、受理では `unconfirmed`（次の段に進めない）
- **monitor の判定**：終わりに `monitor_verdict`（`clean` と問題の区分）を書く。終わりの値が null、子の cgroup が monitor と違う・
  分からない、OOM の停止の数が増えた・分からない、プロセスが残った、直接の子の終わりを確かめられない、上限を越えた、monitor が
  止めた、external.json が予約を越える、のどれかなら clean でなく、終了の値は 3（clean のときだけ 0。起動の前の拒否は 2、monitor
  自体の異常は 4）
- OOM の停止の数（前後）、子の cgroup が monitor と同じか（起動の直後に読む）、個体の記録 1・2 個目の時点の RSS

**外部の受理（`accept`。決めた規則だけ。実装の表 `OUTCOME_CLASSES`・`ACCEPT_CHECKS`・`LIMIT_RULES`・`RECORDS_FOR_MAIN` を
契約テストが study3.py の `EXTERNAL_CHECKS`・`EXTERNAL_LIMITS`・`EXTERNAL_KEYS` と照らす）**：
- 分類：monitor の記録がない・monitor の終了の値が 0・2・3 のどれでもない → `monitor_abnormal`。起動していない → `not_started`。
  **正本の札を取得できない（`canonical_state: unknown`。取得できないことを「ない」にしない）→ `unconfirmed`**。道具の終了の値 2 で、
  正本の札がない（`absent`）・手元の札・結末もない・残りのプロセスの確認が成立 → `refused_before_claim`。道具が完了（終了の値 0、
  stdout が `json_status_completed`）→ C1〜C8 がすべて真なら `accepted_completed`、ほかは `not_accepted`。無効・失敗（終了の値
  3・4）で、正本の札の先端の木が `[attempt.<状態>.json, claim.json]`、先端が手元の結末と同じ、monitor が止めていない、直接の子の
  終わりを確かめた、残りのプロセスの確認が成立、monitor の stdout・stderr が空 → `invalid`・`failed`。ほかは `unconfirmed`
- C1 監督、C2 出力の区分、C3 同一性、C4 公開の報告、C5 手元の記録と正本の札、C6 封印（道具と同じ方法で計算し直す）、C7 数の形と
  整合、C8 上限（per_process・total・wall・disk・monitor）。式は関門の `limits_through_exit` と同じ。disk は、monitor の終わりの
  和 ＋ external.json の予約と、受理の時に同じ範囲を計り直した和（あるはずの場所が消えていれば偽）＋ monitor の stdout・stderr の
  大きさ ＋ 受理の出力の予約の両方が上限の中。受理の出力の実際の大きさが予約を越えれば C8 を偽にして受理しない
- 監督の真偽：monitor の終了の値が 0、monitor の stdout・stderr が空（大きさだけを見る）、external.json がある、受理の時の対象の
  セッションの残りのプロセスの確認（**読めなかったもの 0 → `remnants_external_readable`、そのうえで残り 0 →
  `remnants_external_zero`**。残り 0 でも読めなかったものがあれば確認不能、残りがあれば不成立で、どちらも受理しない）、monitor の
  判定が clean
- 書くもの：`acceptance.json`（`EXTERNAL_KEYS` の欄だけ。数は起動の前・固定の技術メタと終了の値・プロセスの数だけ）と
  `records_for_main/`（分類ごと。完了・無効は札（バイトのまま）・結末から `final_check` を除いたもの・外部の受理、失敗は札・
  結末（書いたまま）・外部の受理、受理しない完了・未確定・monitor の異常は札と外部の受理だけ、起動しない・札の前の拒否はなし）

## 6. 契約テスト

### 6.1 OP1（承認の記録の `contract_tests` の三つの組）

| 組 | 何を | 確かめ（study3.py の `contract_problems`） |
| --- | --- | --- |
| ① `suite` | 既存の AS1・AS2b・0039〜0042 の契約テスト（**旧い技術用の合成の seed を使い、脳を作って走らせる**）と、関門と ③ の seed を使わないテスト。**旧い組①は 8 ファイル**（#228 で決めた `CONTRACT_SUITE`。旧い組①の実行はこの 8 つ）。§11 で `test_k4_study3_capacity2_0045.py` を足し、**今の `CONTRACT_SUITE` は 9 ファイル**（`study3.py` の `CONTRACT_SUITE`） | ②と同じ形（下）。対象は今の 9 ファイル、名前は走らせる前に集めた集合 |
| ② `study3_seeds` | ③ の合成の seed 53 件 | GO の URL と結果の受理の審査の URL（形だけ。真正は審査の側が確かめる）。正本の契約の札（組と GO の URL の SHA-256）の先端が記録の結果の commit、結果の木が `[claim.json, result.json]`・札の木が `[claim.json]`・札の blob が両方で同じ、札の親が走らせた commit（main の祖先）。札の欄（組・GO・commit・対象・走らせる前に集めた名前の SHA-256 と数）。結果が決めた命令・対象と SHA-256・完全・全件 passed・終了の値 0・問題なし・前後の同一性。名前ごとの結末に重複・余分がなく、すべて passed、数と SHA-256 が札の集めた名前と同じ（②は既定の 53 件とも同じ）。走らせた commit と測定の commit で、③ の道具・対象のテスト・`src` の木が同じ |

**段の実行の時は、OP1 の①・②の確定した記録とファイルの同一性だけを照らし、テストの名前を集め直さない**（集める子のプロセスは
`start_new_session` で外の monitor のセッションから離れるため、段の監督の中で起こさない。審査 6335261217 の 1）。

**組①が使う旧い技術用の seed**（それぞれの事前登録で、道具の確認の専用に決めた合成の範囲。研究の seed・旧い raw・封印・39000 番台の
予約は使わない）：AS1 9001〜9006、AS2b 9101〜9106、0039 32301〜32399、0040 33301〜33399、0041 34301〜34399、0042 35301〜35399
の中の決めた番号。seed を使わないテスト（#228 の版で走らせたもの）とは区別し、組①は別の明示の GO の後にだけ走らせる。
| ③ `gate_seeds` | #222 の 54 件（走らせ直さない） | 受理の審査の URL、既定の名前と数、走らせた commit（`c0f0a25`）が main の祖先、54 件が確かめた K4 の runtime（`k4.py`・`as2b.py`・`as1.py`）・seed のテスト・照合のファイルが測定の commit と同じ（`GATE_SEEDS_SAME_FILES`）、測定の commit の関門の道具が、受理した関門の実行の札（main の claim の `tool_files`）と同じ |

`gate.py` と `run_contract_seeds.py` は #222 の後の静的審査（6345c64・c09d13e）で直して凍結したので、③ の組では #222 の実行との
同一性を求めず、受理した関門の実行の札（SHA-256 は事前登録に固定）との同一性で結ぶ。

### 6.2 口（`run_study3_contract.py`）

- `--suite --approved-commit <測定の commit> --go <組①の GO> --out <空の場所>`：OP1 の組①。既定（`--suite` なし）：組②
- どちらも**一つの組の一つの GO につき一度だけ**。走らせる前に、同じ決めた環境の子で名前だけを集め（走らせない）、正本に排他の札
  `refs/heads/claims/0045-k4-study3/contract/<SHA-256(組 "\n" GO の URL)>` を「ないときだけ」作る（木は `claim.json`：
  `CONTRACT_CLAIM_KEYS`）。札があれば（rejected）、`--out` や計算機を変えても走らない。**札を作る push の成否が分からない（打ち切り・
  通信の途絶。凍結の `gate._create_shared_claim` の unknown）ときは、遠隔に札ができた可能性を否定できないので未確定（終了の値 4）**
  として、組・GO・候補の commit・札の名を手元の `claim_unconfirmed.json` に書き、走らせない。同じ GO を使い直さない（新しい独立の
  判断が要る）
- 走らせた後に結果（`CONTRACT_RESULT_KEYS`）を、札の commit を親にした commit で札に進める（`claim.json` は同じバイト）。技術の
  失敗・完全でない・予期しない例外でも結果を書き、札と結果を消さない。正本に書けなかった・確かめられなかった・手元に書けなかった
  ときは未確定（終了の値 4）で、成功にしない。GO の URL は形だけを確かめ、形は GO の真正を示さない

### 6.3 テスト

- **seed を使わない**（`test_k4_study3_0045.py`、#228 の版で 122 件を走らせた。組①の旧い契約テストとは別。版ごとの実施状況は §11.1）：固定の値、閾値の表と札の E・規則、量の定義と書き下し、
  区分の順、SE-T11 の代数、J_T の境、0042 と同じ区間と五数、手で作った最小の記録からの個体の量と結果の形、記述（全個体の分母・
  S の内訳・ビット単位・S に構造の札なし）、確認の部品、盲検、OP13 の算術の照合（δ_C・Δ・δ_R の独立の書き下し、構造の前提）、
  解析の順（実物の `analysis_worker` を fork せずに：後ろの記録の無効・同じ個体の前の不成立・算術の不一致・二巡目の改変で算術・量に
  進まない、実物の `check_individual` が手で作った記録を止める）、段の監督（偽の測定と一時の bare の git：OP1 の三つの組・関門の
  valid_pass・前の段の外部の受理・結果の別の公開・手元の書き込みの失敗）、関門の valid_pass の照合（main の実物の記録と手で置いた
  git の口）、monitor（偽の /proc と /sys、実の sleep のプロセス、実の子を起動する `_supervise`：残ったプロセス・止めて刈り取る・
  止められない子を待ち続けない）、外部の受理の分類（残りの確認不能・不成立、正本の取得不能、受理の時のディスクと出力の予約）、
  未統合の branch からの公開の拒否、契約テストの口（組ごと・一つの GO につき一度・失敗の後の結果・札の push の成否不明は未確定・
  明確な拒否）、OP1 の反例（失敗の結末・組の取り違え・余分な木・札の中身の変化・名前の不足）、手元の seed の照合の口（入力の判断が
  一つでも不正なら何も読まない）
- **合成の seed**（`test_k4_study3_0045_seeds.py`、53 件。**まだ走らせない**。別の GO の後に `run_study3_contract.py` だけで走らせる）。
  確認の道は解析の段と同じ順（技術の確認がすべて通ったときだけ算術の照合）

| seed | 用途 |
| --- | --- |
| 39331〜39333 | 短い予定（`Plan(30, 80, 14, 2, 60, 2, 7)`）の個体：記録の道が本体に触れない（両方の規則、3 組）、全確認、壊した記録 15 種、SE-T9、SE-T11、補題 L1-K4・L2-K4、札の取り下げ |
| 39334 | 宣言の予定（P_E ＝ 1,065、終わり 2,072）の 29 系の 1 個体で全確認 |
| 39335 | 範囲の角（一方の源を g ＜ −E^{W_R} − 10⁻⁶、もう一方と C を最も発火しやすい角）、宣言の予定：S-1-K4・S-1・札の規則・補題・結果があること |
| 39336 | 両方の源を札の角（短い予定）：どの系でも源が発火せず、T・S は NA |

関門の契約テストが使った 39301〜39330・39399 は使わない。番号だけで選び、結果を見て選ばない。

## 7. 封印の保全とディスク（必要最小限）

- 封印は作業木の外に 0o700／0o400 で置き、上書き・削除をしない。全ファイルの SHA-256 の列の SHA-256 を正本の結末に書くので、
  あとの改変・欠けは検出できる。解析はこの値と同じ写しからだけ走る
- **永続の非公開の保全の可能性**：作業環境は一定の時間の後に回収されうる。本番と解析が別の GO なので、そのあいだに封印が失われると
  走らせ直せない。可能な手段は、(1) 本番の直後に解析の GO を受けて同じ作業環境で続ける、(2) 封印の場所を、中身を読まずに
  バイトのまま利用者の計算機などの非公開の場所に写し、SHA-256 で照らす。どちらにするかは、容量の試験か本番の承認の記録で決める。
  上限：本番の封印は 1 GB 以下（容量の試験で見込みを測る）。道具は写しを作らない
- 手元の seed の照合：`seed_recheck_0045.py --first … --last … --allowed-root <公開の記録・技術の要約・既知の文書の場所> …
  --target <先に決めた対象> … --exclude-root <実行・封印の場所> … --known <既知の出現> --record <記録>`。対象は許した根の中だけ。
  **走査の前に**、許した根（実のディレクトリ・symlink なし・除外の外）と対象（許した根の中・対象と祖先に symlink なし・除外の外・
  ある）の判断をすべて確かめ、一つでも不正なら、ほかの正当な対象も含めて何も読まずに止める。読むのは対象の中の
  通常のファイルだけで、symlink をたどらず、名前で除く場所（sealed・.git・資格情報など）と除外の根に入らない。開く前にファイル
  ごとに、祖先の symlink がないこと・実の道が除外の中でも許した根の外でもないこと・ハードリンクの数が 1・対象と同じ装置を確かめ、
  O_NOFOLLOW で開いて装置と inode が同じことを確かめる。別名の疑いは読まずに数えて「止めた」にする。判断できないもの（読めない・
  通常のファイルでない）があれば「止めた」。出すのは一致した道と数だけ。各段の承認の記録の手元の範囲に、この記録を使う
- ディスク：作業環境の空きは約 2.44 GB（2026-12-14）。monitor は記録の上限 ＋ 500 MB の空きを起動の前に要る。新しい clone を
  作るときの片付けの手順は、容量の試験の承認の記録で決める（事前登録の reuse_plan.known_constraint）

## 8. 独立の検算と工程の順

解析の段の後の独立の検算の道具（0042・0043 の `recheck.py` の形を世界ごとに延ばしたもの）は別の PR で出す。測定の commit の後は
記録のほかの変更を認めず、全段が同じ測定の commit で走る（`check_approval`）ので、**検算の道具は容量の試験の測定の commit を
固定する前に main に統合する**。順は次のとおりで、後から同一性の条件を緩めない：

1. #228（この PR）の受理と統合 → 2. 組②（③ の合成の seed）の GO と実行・受理（#228 の head で走らせ、測定の commit と ③ の道具・
seed のテスト・`src` が同じことで結ぶ）→ 3. 検算の道具の PR の受理と統合（③ の `TOOL_FILES` と対象のテストを変えない。変えるなら
組②を新しい GO で走らせ直す）→ 4. 測定の commit の固定 → 5. 組①（既存の契約テスト）の GO と実行・受理（測定の commit で）→
6. 容量の試験 → 7. smoke → 8. 本番 → 9. 解析 → 10. 独立の検算

## 9. 限界

- 合成の seed の契約テストはまだ走らせていない。実物の runtime を通した確かめ（全確認が通る記録での算術の照合を含む）は、
  その GO の後に行う。seed を使わないテストの解析の順の確かめは、偽の確認の部品と、実物の確認が止める手で作った記録で行った
- monitor の見張りは 0.05 秒ごとの標本で、関門と同じ限界を持つ（終わりに kernel の実測の最大と合わせて確かめる）
- seed の照合は正本の全 branch と承認の記録の範囲で、ほかの場所の記録の不在を保証しない
- 手元の seed の照合の別名の確かめは、symlink・ハードリンク・装置の違いまで。bind mount の同じ装置の中の別名は検出しない。許した根を
  既知の公開の記録・技術の文書だけにし、実の環境でそこに bind mount がないことを確かめる運用で扱う（汎用のファイルシステムの監査は
  置かない）
- 組①の名前は、組①を走らせる前に一度だけ集めて札に固定する。段の実行の時に集め直さないので、測定の commit の後のテストの
  ファイルの変化は、ファイルの SHA-256 と `src` の木の同一性で止める

## 10. 審査 6331820300（A〜E）への対応

| 指摘 | 対応 |
| --- | --- |
| A 解析の順と盲検 | 三巡（§3 の解析の順）。OP13 を技術（`_op13`）と算術（`arithmetic_problems`）に分け、算術は全個体の技術の確認と封印の照合の後だけ。二巡目・三巡目は一巡目のバイトの SHA-256 で同一性を確かめる。δ_C・Δ・δ_R を P_E の Σ から独立に書き下して照らす。実物の `analysis_worker` で順を確かめるテスト |
| B OP1・meta・前の段の受理 | OP1 の三つの組（§6.1）。meta の `tool_files`・`measurement_commit` を期待の値と照らす（OP2）。前の段は外部の受理（`prior_acceptance` と main の外部の受理の記録）を要る。main の結末は `final_check` を除く。容量に新しい数の基準を置かない。関門の valid_pass の同一性を札の前に確かめる |
| C 公開と一回性 | 解析は結果の SHA-256 だけを正本と公開の報告に置き、本体は封印。`--publish` を別の明示の処理にした。手元の書き込みの失敗は未確定。契約の口は GO ごとの排他の札と結果（失敗でも残す）。GO の URL は形だけ |
| D monitor と seed の照合 | §5 と §7 のとおり。受理の規則を実装の表にし、テストで study3.py の欄と照らす |
| E 記述 | §3 の記述。新しい検定・判定を足さない |

### 審査 6335261217（残る 4 群）への対応

| 指摘 | 対応 |
| --- | --- |
| 1 OP1 の suite と監督 | 組①を「旧い技術用の合成の seed を使う」と明記し、seed を使わないテストと区別（§6.1）。組①も②と同じ一回性の口（GO ごとの排他の札・確定した記録）にし、段の実行の時は確定した記録とファイル・`src` の同一性だけを照らす（`collect_suite_names` と `Context.collect` を除いた）。検算の道具を測定の commit の固定の前に統合する順を §8 に書いた |
| 2 公開と契約の札 | `--publish` は `check_checkout`（origin/main と同じ）と、書く直前の取り直しで HEAD と外部の受理の記録が変わっていないことを確かめる。札の push の成否不明は未確定（4）で、候補を手元に書き、走らせない。OP1 の照合に、名前ごとの結末（重複・余分なし、すべて passed）・両方の木・札の blob の不変を入れた |
| 3 停止不能・残存不明 | 直接の子を起動の直後の pidfd で止め、終わりを有限の時間だけ待つ（`child_stopped`）。受理の残りの確認を、読めなかったもの 0 と残り 0 に分けた。正本の札の取得不能を `canonical_state: unknown` として `unconfirmed` にした |
| 4 ディスクと検索範囲 | あるはずの場所の消失は 0 でなく読めない。範囲に `attempts/`・monitor の stdout・stderr を入れ、external.json と受理の出力に予約を置いて実測で照らす。seed の照合は、入力の判断が一つでも不正なら走査の前に止める |

## 11. 容量の試験に限る変更（`capacity2`。#233 v0.3）

変更文書 `study3_capacity_amendment.md`（SHA-256 `25c87751d5cae330797d2b0cf9816ddc53fe5cb80c3d158efd371ebe7b0a786e`）の
§4〜§8 を、道具に次のとおり入れた。変更の対応・審査（#6424642994・#6424825220・#6428624930）への対応・札の後の運用・開発時の
テストの計画・OP1 の組①の見通しは `study3_capacity2_implementation.md` に書いた。

- **段**：`STEPS = (capacity, capacity2, smoke, main, analysis)`。`PRIOR`：`capacity2` はなし、smoke は `capacity2`、本番は
  `capacity2` と smoke。`capacity2` の時間の上限は `capacity_test`。記録の名前の digest は F3 の SHA のまま。旧段の記録の名前の型
  `^study3-capacity-` は `capacity2` の名前に当たらない
- **旧段の恒久の拒否**：`RETIRED_STEPS = (capacity,)`。実運用の入口（`study3.py --step capacity`（dry run を含む）、monitor の計測の
  口・`precheck`・`launch`・`accept`）で、R2 の有無に依らず拒否する。R2 があることによる今の拒否の規則も残る
- **seed（§4）**：`capacity2_seeds(fixed)` は固定の設計の六つの範囲の上端の最大 M に対し M＋1〜M＋8 の一組だけ。`avoided` を
  機械的に読み、読めない・重なるなら `ValueError` で走らない（次の組を探さない）。禁止の範囲は七つから自分を除いた六つで、旧容量の
  範囲は今の段のすべてで禁止。**テストは実物の固定の設計から組を算出しない**（`test_k4_study3_0045.py` の守り）
- **承認の記録（§6）**：`capacity2` は `capacity_exception` を要り、三つの SHA-256、本人の決定（vault 55d4c4c）、変更文書の受理
  （#233 の審査 6422781920）、見積もりの版（変更文書の §9 と SHA-256、P1 の確定の vault 3435c3b）を、値そのものと照らす
- **旧状態（§5。capacity2・smoke・本番の札の前）**：`old_capacity_problems`。main の HEAD の木と走らせる作業木の `attempts/` の
  それぞれで R2 がちょうど 1 件、正本の旧段の札 0 件、R1 と F1〜F3 が全桁の固定の SHA-256
- **起動の札（§7・§9.5）**：
  - 照合は `launch_marker_problems` 一つで、道具（`launch_problems`。先端を自分で正本から引いて渡す）・monitor の監督の前・受理の
    C3 が同じものを使う。**commit は全桁（40 字）が必須**で、正本の先端とちょうど同じ。木がちょうど `launch.json`、親がちょうど
    HEAD、欄がちょうど `LAUNCH_KEYS`、実験・段・事前登録・変更文書・承認の記録・monitor（承認の記録の `monitor_sha256`）・HEAD・
    token の SHA-256。照合の相手のない欄も形を照らす（`marker_field_problems`）：作った時刻（時差つきの ISO 8601）、commands 2 と
    dry run の記録の SHA-256（64 桁）、P4 の両時点（`commands2`・`commands3b`。各々ちょうど四つの欄・整数・非負・budget ＝ free − W・
    実空き ≥ 1,600,000,000・実空き − W ≥ 2,680,000,000。両時点の計った場所が同じ）、git の実効の値。monitor と受理は、launch.json のバイトの SHA-256
    （`marker_sha256`）も照らす
  - 手順（サブコマンドは `precheck`・`launch`・`accept` だけ）：
    1. **commands 2**：`monitor_0045.py precheck --repo … --step capacity2 --approval … --out <本実行の --out> --w-remaining <W>
       --record <commands 2 の記録>`。道具の照合（`study3.prepare` の `for_launch`）と P4（この時点）が通ったときだけ、
       `precheck.json`（`PRECHECK_KEYS`）を「ないときだけ」書く。`--record` は書く前に、clone（作業木）とも本実行の `--out` とも
       等しくなく、どちら向きにも包含しないことを確かめる（綴りと実の道の両方）。札・正本に触れない。**直後に、その
       `precheck.json` の SHA-256 を手順で保存する**（運用の記録に残す）
    2. **commands 3（dry run）**：`monitor_0045.py --repo … --step capacity2 --approval … --out <別の場所> --record <dry run の記録>
       --no-execute`。直後に、その external.json の SHA-256 を手順で保存する（運用の記録に残す）
    3. **commands 3b と札**：`monitor_0045.py launch … --record <本実行の記録> --precheck-record …
       --precheck-sha256 <commands 2 の直後に保存した値> --dry-run-record … --dry-run-monitor-exit <dry run の monitor の終了の値>
       --dry-run-sha256 <dry run の直後に保存した値> --w-remaining <W>`
  - `launch` は、**最初にこの clone の試みの印を見る**（`--repo` が別名を含まず、安全に確かめられるとき）。印があれば、先の
    monitor が作った `--record` や `--out` の中身が残っていて引数が同じでも、ほかの確かめより先に 9 で止める（push も monitor の
    起動もしない）
  - 印がなければ、札の前に次を確かめ、どれかが欠ければ push も monitor の起動もしない（2）：段と承認の記録の道、
    五つの場所（clone・--out・--record・dry run の記録・commands 2 の記録）の綴り（別名なし）と重なり（等しい・どちら向きの包含も
    拒む）、道具の git の保守の停止（最初の fetch の前）、**commands 3b** の道具の照合の再実行と承認の
    記録・monitor、**P4（3b の時点）**、**commands 2 の記録**（一度読んだバイトで判定と SHA-256、**その SHA-256 が
    `--precheck-sha256` と同じ**（欠けた・違う比較値は 2。基準を満たしたままの書き換えも通さない）、同じ HEAD・承認の記録・monitor・
    固定の設計・--out、P4（2 の時点。**計った場所が `--out` の親と同じ**）、dry run より前の時刻）、**dry run の記録**（一度読んだバイトで判定と SHA-256、その SHA-256 が
    `--dry-run-sha256` と同じ、道具の終了の値 0・stdout の区分 `not_json`・stderr が空、監督の判定が clean で problems が空、止めた・
    残った・読めないプロセス 0、同じ HEAD・承認の記録・monitor・固定の設計、札に触れていない、dry run の monitor の終了の値 0）、
    正本と HEAD の再照合、正本に起動の札がない、走らせる場所（実の道・所有・0700・取り付けの場所でない）、起動の前の資源
  - そのうえで clone の git の管理の場所に試みの印を「ないときだけ」作り、正本に札を作成だけで作る。札には上の欄（token の元の値は
    書かない）
  - 終了の値：2 札の前の拒否（**この呼び出しは札の取得に進まなかった**ことだけを表す。先の呼び出しの消費・成否不明を覆さない）、
    6 札を取れなかった（この呼び出しは起動しない。勝った側の受理に影響しない）、7 取得の成否
    不明（再挑戦せず案Ⅰで終える）、8 **本実行用の monitor は起動したが、子の study3.py を起動する前に拒否した**（消費済み。monitor が
    external.json に記録）、9 同じ clone の再試行の拒否（push しない）
  - 監督の口（`run`）は、一度だけ使える札（`Ticket.consume`。launch.json のバイトを含む）を監督の前に使い、共通の照合を通したとき
    だけ、token を子の `study3.py` にだけ環境で渡す。コマンドの口からは札を渡せない（直接の本実行は拒む）。dry run は札を読み書き
    しない（`launch` は null）
  - 受理は `capacity2` の C3 に共通の照合を足し、ほかの段で `launch` があれば偽。受理の記録に写す `launch` は
    `LAUNCH_RECORD_KEYS`（ref・commit・verified・token_sha256・marker_sha256）だけで、辞書でないものは `invalid_form` と書く
- **来歴**：外部の受理の記録と独立の検算の受理に `amendment_sha256`。段の札と検算の札に `git_config`
- **git の自動の保守（§8）**：`study3.Git` は git の命令ごとに `-c gc.auto=0 -c maintenance.auto=false -c core.fsmonitor=false`
  を付ける。study3・検算・OP1・precheck・launch は、最初の fetch の前に実効の値（終了の値 0 で、決めた値と同じ）を確かめる
- **OP1 の子の pytest の一時の場所（§8）**：`run_study3_contract.py` は、親の `TMPDIR` の道の判断（絶対の実の道・空・0700・所有・
  `--out` と同じ装置・既定の候補とその中の `pytest-of-*` の外・作業木と `--out` と等しくなく、どちら向きにも包含しない）を先に
  すべて終え、合ったときだけ子で `tempfile.gettempdir()` を試す。実際の子（集める・走らせる）には `TMPDIR`・
  `PYTEST_DEBUG_TEMPROOT`・`PYTEST_ADDOPTS=--basetemp=<TMPDIR>/basetemp-<collect|run>`・`ANIMA_0045_TEMP_GUARD` を明示する（凍結の
  口の env_extra）。**子の開始時の確かめ**（`tests/integration/conftest.py`。この環境変数があるときだけ働く）は、その子の
  pytest_configure（集める前）で、環境の TMPDIR・PYTEST_DEBUG_TEMPROOT、tempfile の一時の場所（求め直して固定）、`--basetemp` が
  決めた値で未使用であることを確かめ、成否だけを `<TMPDIR>/temp-guard-<区分>.json` に書き、合わなければ終了の値 97 で止まる。
  口は、使う直前に基底と成否の file がないこと、子の後に成否が真であることを求める（集める段は札の前に止め、走らせる段は完全で
  ない）。テストの中で子の pytest を起動する二つのテストも同じ指定を子に渡す（入れ子）。`conftest.py` は `TOOL_FILES` に入れた
- **seed の照合の装置番号（§8）**：対象を含むいちばん深い許した根の装置番号を基準にし、走査の前に対象を確かめる
- **契約テスト**：`tests/integration/test_k4_study3_capacity2_0045.py`（seed を使わない）を `CONTRACT_SUITE` に足した（旧い
  8 ファイル → 今の 9 ファイル。§6.1）。OP1 の組①はまだ走らせていない（別の GO）

### 11.1 テストの実施状況（版ごと）

| 版 | 集めた・走らせたもの | 結果 | 根拠 |
| --- | --- | --- | --- |
| #228 の PR の版 | `test_k4_study3_0045.py` の seed を使わないテスト 122 件 | §6.3 の記載のとおり | #228 の記録 |
| 旧い組①・組②（それぞれの GO） | 組①：旧い 8 ファイル（その時の `CONTRACT_SUITE`）。組②：③ の合成の seed 53 件 | 正本の確定した記録のとおり（この文書では述べ直さない） | 各組の GO と受理 |
| PR #234 の `23370e1` | 開発テスト 1 回：3 ファイルの 182 関数（96＋45＋41）。除いた 3 関数、`test_k4_gate_0045.py`、組①・②は走らせていない | 1 回の起動で終了の値 0、413 passed（失敗・エラー・skip・xfail なし）、子のガード成功 | 第 3 回審査 #6428624930 の許可、判定 #7882566785 |
| PR #234 の今の head（第 3 回審査の残件の修正） | どれも集めていない・走らせていない | — | 新しい版での開発テストは再審査で判断（計画は実装文書 §4） |

- 開発テストは道具の確かめで、OP1 の組①の結果には充てない。今の 9 ファイルの組①は、どの版でもまだ走らせていない
