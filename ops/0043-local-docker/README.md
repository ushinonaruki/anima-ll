# 実験 0043：ローカル Docker での解析・独立の検算のキット

実験 0043 の本番の解析は、初回に Claude の環境のメモリーの上限（cgroup v1、5.84 GiB）で止められました。このキットは、その解析と独立の検算だけを、研究責任者の個人 PC の Docker Desktop（WSL2）で一度だけ行うためのものです。

関連する記録：

- 本人の承認：[PR #202 #7244770129](https://github.com/ushinonaruki/anima-ll/pull/202#issuecomment-7244770129)
- 準備の方針：[#7244358354](https://github.com/ushinonaruki/anima-ll/pull/202#issuecomment-7244358354)
- 例外 GO の制限：[#7238900831](https://github.com/ushinonaruki/anima-ll/pull/202#issuecomment-7238900831)
- 審査：[#203 #6101714926](https://github.com/ushinonaruki/anima-ll/pull/203#pullrequestreview-6101714926)

**本番の解析（`analyze`）と検算（`recheck`）は、ChatGPT の明示の実行 GO の後だけ起動します。どちらも一度しか起動できない作りです。**

- 使うもの：固定の測定 commit `adcb44d9c86ad54d60af22aaf0e118901eeb9745`、取得済みの 200 個体の原記録、未変更の `analyze.py`・`recheck.py`
- しないこと：再測定、O1 の再実行、seed の追加、道具の変更、第三回の解析、GPU・Ollama の利用
- Compose が唯一の入口です。本人は `windows\run.ps1` から各段階を動かします。Windows に Python は入れません。
- このキットは、固定 commit の checkout の外に置きます。checkout の追跡ファイルには何も書きません。

## t-k さんの手順（PowerShell）

キットの置き場所は `C:\work\claude\anima-ll\0043\` です。連携先は `C:\work\claude\anima-ll` で、実験ごとにこの下へフォルダを作ります。Claude が、PC との連携でキット・`in\anima-0043-records.tar.gz`・空の `out\` を置きます。

- **`NG` と出たら、そこで止めてください。** 記録は `out\` に残ります。Claude が連携フォルダから直接読むので、添付は要りません。「止まった」とだけ伝えてください。
- **`out\run`・`out\capacity` の中身と、Docker のボリューム `anima-0043-work` は消さないでください。** 消して解析をやり直すことは禁止です。

### 0. 移動と照合

```powershell
cd C:\work\claude\anima-ll\0043
Get-FileHash .\in\anima-0043-records.tar.gz -Algorithm SHA256
```

表示された値が `425999863a8736c945815a472cdb369b3cc4cb5b81bfecfd524140a9b600b285` と同じかを確かめます。

### 1. Docker Desktop を起動して、今の状態を記録する

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\record.ps1 -Stage before
```

記録するのは数値と、限られた設定のキーだけです。ユーザー名やパスは残しません。

### 2. WSL のメモリーの割り当てを変える

1. ゲームなどの重いアプリを閉じ、ほかの Docker のコンテナ（Ollama など）を止めます。
2. 次を実行します。

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\set-wslconfig.ps1
   ```

3. Docker Desktop を終了し、`wsl --shutdown` を実行します。10 秒ほど待ってから、Docker Desktop を起動します。

`set-wslconfig.ps1` がすること：

- 今の `.wslconfig` を `.wslconfig.before-0043` に残します。SHA-256 は `out\windows\` に記録します。ファイルがなかった場合は、なかったことを記録します。
- 前の実行のバックアップの印（`.wslconfig.before-0043` か `-none`）が既にあるときは、何も変えずに止まります。
- 次のときは、何も変えずに止まります。
  - `[wsl2]` が 2 つ以上ある。
  - `memory`・`swap` の行が重なっている。
  - TEMP のドライブの空きが 13 GB より少ない。
- `[wsl2]` の `memory=24GB`・`swap=8GB` だけを変えます。書いた後に読み直し、合わなければ元に戻して止まります。

影響：

- `wsl --shutdown` を実行すると、WSL と Docker のコンテナがすべて止まります。
- swap のファイル（最大 8 GB）が `%Temp%\swap.vhdx` にできます。
- `memory=24GB` は上限です。その量を使えることは保証されません。使える量は手順 5 で確かめます。

### 3. 設定が効いたかを記録する

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\record.ps1 -Stage after-wsl
```

`Docker memory` が約 24 GiB と表示されれば、設定が効いています。

### 4. イメージを作る

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\build.ps1
```

このスクリプトは次のことをします。

1. Python 3.13.18 の公式イメージを取り寄せます。
2. その digest と、作ったイメージの番号を `.env` に書きます。
3. 番号を `out\docker\` に記録します。

### 5. 環境・checkout・原記録・事前の確認・容量試験

上から順に一つずつ実行します。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\run.ps1 -Step check-env
powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\run.ps1 -Step checkout
powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\run.ps1 -Step import
powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\run.ps1 -Step preflight
powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\run.ps1 -Step capacity
powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\run.ps1 -Step export-check
```

| 段階 | していること | 時間の目安 |
| --- | --- | --- |
| `check-env` | メモリー・cgroup・swap・ディスクを確かめる | すぐ |
| `checkout` | GitHub から固定 commit だけを取り寄せる（ネットワークを使うのはここだけ） | 数分 |
| `import` | 原記録を展開し、照合する（ネットワークなし） | 1 分ほど |
| `preflight` | 来歴を照合する | 数十秒 |
| `capacity` | 合成の記録だけで、全件相当の容量試験をする（ほかのアプリを閉じておく） | 20〜30 分 |
| `export-check` | 記録の一覧を作る | すぐ |

- `checkout` は、`import` の前に一度だけ実行します。原記録を入れた後のボリュームで、ネットワークを使う `checkout` をもう一度動かさないでください。

`run.ps1` は、毎回次のことをします。

1. `BASE_IMAGE`・`KIT_IMAGE_ID`・`EXECUTION_GO` という名前の環境変数がないことを確かめます（あると `.env` を上書きしてしまうため）。GO の前の段階では、`.env` の `EXECUTION_GO` が空であることも確かめます。
2. Windows 側の状態を記録し、Docker の context が `desktop-linux`（本人の PC の Docker Desktop の Linux エンジン）であることを確かめます。
3. `.env` のイメージの番号と、実際のイメージを照らします。
4. `capacity` の前には、さらに次を確かめます。
   - ほかのコンテナがないこと。
   - Docker のメモリーが 16 GiB 以上あること。
   - Windows の空きメモリーが 16 GiB 以上あること。
5. `docker compose run --rm <段階>` を実行します。失敗したら止まります。

**ここで止めて、Claude に「手順 5 が終わった」と伝えてください。Claude が `out\` を読んで報告し、ChatGPT の実行 GO を待ちます。**

### 6. GO の後だけ：解析と検算

1. Docker Desktop を終了します。`wsl --shutdown` の後に Docker Desktop を起動して、WSL を新しい状態にします。ゲームなどは閉じます。
2. Claude が、GO のコメントの番号を PR #202 と照らしてお伝えします。その番号を `.env` の `EXECUTION_GO=` の後ろに書きます。
3. 次を、上から順に一度ずつ実行します。

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\run.ps1 -Step analyze
   powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\run.ps1 -Step recheck
   powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\run.ps1 -Step export-final
   ```

   - `analyze` と `recheck` の前には、`run.ps1` が次を確かめます。
     - Windows の空きメモリーが、容量試験の求めた余裕以上あること。
     - ほかのコンテナがないこと。
     - GO の番号があること。
   - コンテナの中でも、メモリー・来歴・起動の印をもう一度確かめます。
   - `recheck` が動くのは、解析が exit 0 で終わり、valid が true だったときだけです。
4. Claude に「終わった」と伝えてください。

### 7. 後片付け（結果の PR が受理された後）

1. 次を実行します。

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\restore-wslconfig.ps1
   ```

2. Docker Desktop を終了し、`wsl --shutdown` を実行してから、Docker Desktop を起動します。

`restore-wslconfig.ps1` は、戻す前にバックアップそのものを記録した SHA-256 と照らし、戻した後にもう一度照らします。記録がない・合わない・印がそろわないときは、何も変えずに止まります。`.wslconfig` がもともとなかった場合（記録が `none`）は、新しく作ったものを消します。

- `transfer\` の 2 つの部分のファイルは、手順 5 の `import` が ok になった後なら消してかまいません。
- ボリューム `anima-0043-work` とこのフォルダは、指示があるまで消さないでください。

## Claude の手順（結果の取り込み）

1. `out\results\` の `report.json`・`analysis_log.jsonl`・`recheck-0043.json`・`data_manifest_after.json` を、連携フォルダから読みます。`out\run\` の起動の印・終了コード・完了の記録・time の記録も読みます。
2. 読んだファイルの SHA-256 を、完了の記録（`analyze.done`・`recheck.done`）と照らします。
3. Claude の側の元の出力先（測定の worktree の `data/experiments/0043/`）に、`report.json`・`analysis_log.jsonl` をバイトのまま写します。
4. その全ファイルを、`data_manifest_after.json`（PC の解析の後の全ファイル）と照らします。
5. 結果の PR では、`results/` に写し、測定の worktree で固定の `python experiments/0043_as2b_natural_difference_scaling/analyze.py --verify-copy <写し>` を実行します。
6. README §15 に記録します。記録することは次のとおりです。
   - 初回の失敗と、環境の移設。
   - 起動は 2 回、完了した解析は 1 回であること。
   - manifest が一致したこと。
   - 実機の環境の記録。

## 技術的な説明（審査用）

### 置き場所と境界

| 場所 | 中身 |
| --- | --- |
| このフォルダ（Windows） | キット、`in\`（原記録のアーカイブ）、`out\`（記録。Claude が連携で直接読む）、`transfer\`（受け渡しの部分のファイル） |
| 名前付きボリューム `anima-0043-work`（WSL2 の ext4） | `/work/repo`（固定 commit の checkout）、`/work/package`（manifest・停止のログ・環境の記録）、`/work/launch`（内側の起動の印と排他の鍵）、`/work/results`（検算の JSON。出力先の外）、`/work/capacity/<番号>`（合成の容量試験） |

- `.dockerignore` は、ビルドの文脈を `Dockerfile` と `kit/` に限る許可の一覧です。`in`・`out`・`transfer`・`tests`・`README` は、文脈に入りません。
- イメージに入っているのは次だけです。
  - `python:3.13.18-slim-trixie`（digest は `.env` で固定）
  - `git`・`time`・`procps`
  - `kit/requirements.txt` の依存（測定環境の pip freeze と同じ版、`--require-hashes`）
  - `kit/`
- anima-ll は pip で入れません。`PYTHONPATH=/work/repo/src` で checkout から読みます。
- ネットワーク：`checkout` だけが bridge で、ほかはすべて `network_mode: none` です。`in` をつなぐのは `import` だけです。
- `mem_limit` は付けません。`cgroup: host` と、読み取り専用の `/sys/fs/cgroup:/host-cgroup:ro` は、cgroup の全階層を読むためだけに使います。
  - 個人 PC の Docker Desktop は cgroup v1 で、コンテナの `/sys/fs/cgroup/memory` は自分の階層（`/docker/<id>`）を根として mount されます。そのため、祖先（根・`/docker`）は `/host-cgroup/memory` から読みます（2026-11-29 の実機の診断）。
- イメージを作るのは `check-env` の `build` だけです。ほかのサービスは、同じイメージを使います。

### 資源の確認（`kit/resources.py`）

- 読むもの：
  - `/proc/meminfo` の MemTotal・MemAvailable・SwapTotal・SwapFree
  - `/proc/self/mountinfo` の cgroup の mount と、その mount の根（どの階層を mount したか）・dev
  - `/proc/self/cgroup` の道筋の、根から自分までのすべての階層
    - v2：`memory.max`・`memory.high`・`memory.current`・`memory.swap.max`・`memory.swap.current`
    - v1：`memory.limit_in_bytes`・`memory.usage_in_bytes`・`memory.memsw.*`
  - `/work`・`/out` の空き
- 各階層は、それを含む mount（同じ dev）から読みます。どの mount からも読めない階層、欠けたファイル、読めないファイル、祖先が見えない名前空間は、「上限なし」と読まずに確認できないとし、ng で止めます。
- 自分の階層は、コンテナの mount と `/host-cgroup` の両方から読み、上限が同じことを確かめます。
- 計算のしかた：
  - 実効 RAM ＝ min(MemTotal, 各階層の有限の上限)
  - 今の余裕 ＝ min(MemAvailable, 各階層の上限 − 使用量)
  - RAM＋swap ＝ min(MemTotal＋SwapTotal, RAM＋swap の上限, v1 の memsw の上限)
- 次の目安のどれかに届かなければ、`env_report.py` は 0 でない終了コードを返します。
  - 実効 RAM が 16 GiB 以上
  - RAM＋swap が 30 GiB 以上
  - 今の余裕が段階ごとの下限以上
  - `/work` の空きが 5 GiB 以上、`/out` の空きが 1 GiB 以上
- 確かめる時と、余裕の下限：

| 確かめる時 | 余裕の下限 |
| --- | --- |
| `check-env`・`capacity` の前 | 16 GiB |
| `analyze`・`recheck` の直前 | 容量試験が求めた余裕 |

- `analyze`・`recheck` の直前には、さらに実効 RAM と RAM＋swap が容量試験のときから 0.5 GiB を超えて変わっていないことも確かめます。

### 容量試験（`kit/capacity.py`）

- 本番の出力先・本番の seed・本番の raw は使いません。
- 試験ごとに番号（時刻と乱数）を付け、記録は `out\capacity\<番号>\` に分けます。
- 二つの構成で、それぞれ合成の 99 個体（seed 36301〜36399）を、固定 commit の `run.execute`（synthetic）で作ります。
  - **zero**：契約テストの "zero" の角。複製の系を 40 すべて作る、系の数の上限側です。
  - **active**：cue・source1・source2 をすべて EASY にした、活動の多い側です。
- 各段階を、別のプロセスで `/usr/bin/time -v` を付けて走らせます。

| 段階 | していること |
| --- | --- |
| `analyze:<構成>` | `analyze.py` の main と同じ順で計算する（全 raw の読み込み → 来歴 → `analyze_runs` → report を書く） |
| `recheck:<構成>` | `recheck.recheck_directory` を当てる |
| `hold` | zero の raw を 400 個体分、同時に持つ |

- `analyze`・`recheck` では、本番に足りない 101 個体分を、別のオブジェクトとして持ち続けます。
- **保守的な見込み**は、次の三つの最大です。本番の直前に要る余裕は、その 2 倍です。
  - 各段階の最大 RSS
  - その RSS を、本番の raw の gzip の合計（69,709,842 bytes、manifest の合計だけ）と、持った合成の raw の gzip の合計の比で伸ばした値
  - 系 1 つあたりの最大 RSS × 43 系 × 200 個体
- 本番の raw の gzip の平均（約 0.33 MiB）は、合成の構成（zero 0.26 MiB、active 0.29 MiB）より大きいです。そのため、gzip の比で伸ばした値が大きく出ます。
- **合格の条件**（全部そろったときだけ合格です。判断は ChatGPT）：
  - 全件の規模であること。試験のために縮小した実行は、合格にしません。
  - 事前の資源の確認を飛ばしていないこと。
  - 七つの段階が exit 0 であること。
  - zero の 99 個体がすべて completed で、40 系を作ったこと。active の 99 個体がすべて completed であること。
  - 各 `analyze` が、99 個体と 101 個体分を持ち、記録がそろい、来歴が ok で、report が valid であること。
  - 各 `recheck` が、99 個体と 101 個体分を持って組み立て直し、不一致が設計上の O1 の欠けとちょうど一致すること。
  - `hold` で 400 個体分を持てたこと。
  - すべての最大 RSS が正の値であること。
  - イメージの番号と base image の digest が渡っていること。
  - 資源の目安がすべて ok であること。
  - 要る余裕が実効 RAM 以下であること。
- 合格の記録は、キットの版（`/kit` の全ファイルの SHA-256）・base image・イメージの番号・目安に結び付けます。`analyze`・`recheck` は、同じ組で合格した最も新しい記録だけを受け付けます。
- 合格したときは、合成の report と raw を消し、記録と要約は残します。失敗したときは、何も消しません。

### 一度だけの起動（`kit/launch.py`）

1. `/work/launch/.lock` を flock で取ります。解析と検算、同時の起動は互いに拒み、鍵は処理が終わるまで持ちます。
2. 内側（`/work/launch/<段階>.started`）と外側（`out\run\<段階>.started`）の起動の印が、どちらもないことを確かめます。片方だけでも拒みます。
3. `EXECUTION_GO` が 6 桁以上の数字であることを確かめます。**これは手作業の事故を防ぐための番号で、GO が本物かは確かめません。** Claude が PR #202 の GO のコメントと照らしてから、本人に伝えます。
4. 検算のときだけ、次をすべて確かめます。
   - 解析の印が、内外とも同じ内容で、同じ GO 番号であること。
   - 解析の exit が、内外とも 0 であること。
   - 完了の記録の report・analysis_log の SHA-256 が一致すること。
   - valid が true であること。
   - analysis_log が start・complete の 2 行で、入力の raw の SHA-256 が manifest と一致すること。
   - 検算の JSON がまだないこと。
5. 容量試験に合格していること（同じキット・イメージ・目安）と、`env_report.py`・`preflight.py` が通ることを確かめます。
6. 通ったら、内側の印 → 外側の印 → spawned の印の順に、`O_CREAT|O_EXCL` で書きます。どれかが書けなければ、起動せずに止め、書けた印は残します。
7. 固定 commit の直下で、次を、引数・環境を変えずに `/usr/bin/time -v -o out\run\<段階>.time` で包んで起動します。標準出力・標準エラーは `out\run\` にファイルで残し、パイプは使いません。
   - 解析：`python experiments/0043_as2b_natural_difference_scaling/analyze.py`
   - 検算：`python experiments/0043_as2b_natural_difference_scaling/recheck.py data/experiments/0043 --write /work/results/recheck-0043.json`
8. 終わったら、終了コードと完了の記録（出力の SHA-256）を、内外に排他的に書きます。

`preflight.py` は、毎回次を確かめます。

- Python・依存・libyaml・読み込み元
- `guard.verify_clean_commit`・tree
- protocol と関門の SHA-256、alignment
- 7 テストファイル、原 O1（`analyze.o1_check`・`recheck.o1_problems`、結果の行が `1750 passed`）
- 200 seed が completed であること、seed の集合
- manifest そのものの固定の SHA-256、601/601、run.lock
- 段階に合った出力の有無、ほかのプロセスがないこと

### Windows 側（`windows\*.ps1`）

- ASCII だけで、Windows PowerShell 5.1 の文法で書いています。
- 失敗の扱い：
  - ネイティブのコマンドは、すべて終了コードを確かめ、失敗したら 0 でない終了コードで止まります。
  - `$ErrorActionPreference = "Stop"` です。
- `record.ps1` は、数値と、`.wslconfig` の `memory`・`swap`・`processors` の値（数と単位だけ）を記録します。`swapFile` などのパスは記録しません。
- `run.ps1` は、イメージの番号・ほかのコンテナ・Docker のメモリー・Windows の空きメモリー・GO の番号を確かめてから compose を呼びます。

### 測定環境との差（`check-env` で記録する）

| 項目 | 測定環境（Claude） | このキット |
| --- | --- | --- |
| OS | Ubuntu 24.04.5 | Debian 13（trixie） |
| Python | 3.13.18 | 3.13.18（公式イメージ） |
| 依存 | — | 同じ版 |
| anima-ll の入れ方 | site-packages に別の checkout が editable で入り、PYTHONPATH が優先していた | site-packages に入れない |
| pytest | 入っていた | 入れない（O1 は実行しない） |
| cgroup | v1 | v2（Docker Desktop） |
| CPU・メモリー | 2 CPU・5.84 GiB | 記録のとおり |

### この環境で確かめたこと・確かめていないこと

**確かめたこと**（Claude の Linux 環境。Docker の daemon はありません）：

- `tests/test_kit.py`（25 件）が通りました。ダミーの解析・検算で確かめたのは次の場合です。
  - 一度だけの起動
  - 同時の起動の拒否
  - 資源が ng のときに印を書かないこと
  - GO 番号がない・形が違うときの拒否
  - 外側の印を書けないときの停止と、二度目の拒否
  - 外側の印だけがあるときの拒否
  - 検算の GO 番号が違うときの拒否
  - 解析が失敗した後・valid が false のとき・report が変わったときの検算の拒否
  - 検算が一度だけ動くこと
  - あわせて、作業用のフォルダに作った /proc・/sys で、資源の確認を確かめました（v2・v1・欠けた階層・読めないファイル・根だけの名前空間・祖先の上限・使用量・mount の根で祖先が隠れる場合・別の dev・個人 PC の実際の配置）。
- 作業用のフォルダで、ピン留めした依存の venv と PID 名前空間を使い、次を動かしました。
  - `checkout`・`import`：609 ファイル、601/601
  - `preflight`：24 項目すべて ok
  - 縮小した `capacity`：七つの段階が exit 0。要約は、縮小・資源・イメージの番号で正しく ng になりました。
  - `export check`／`final`：結果がないときに exit 1
  - 本物の確認を通した `launch`：容量試験の合格がない・解析の印がないときの拒否
- そのために作業用のフォルダに展開した原記録の写しは、試験の後に消しました。本番の解析・検算は起動していません。
- `docker compose config` で、構文と、サービスごとのネットワーク・マウントを確かめました。

**個人 PC で確かめたこと**（2026-11-29、手順 0〜4 と `checkout`）：

- アーカイブの SHA-256 が一致しました。`.wslconfig` はもともとなく、`[wsl2]` の `memory=24GB`・`swap=8GB` の 1 組だけになりました。Docker のメモリーは 23.47 GiB です。
- イメージのビルドが通り、`checkout`（HEAD・tree・clean）も ok でした。ビルドの文脈は 73.59 kB で、`in`（42 MB）などは入っていません（`.dockerignore` が効いている）。
- 最初の版の `check-env` は、祖先の階層が見えないことで ng になりました。Docker Desktop は cgroup v1 で、コンテナの memory の mount の根が `/docker/<id>` でした。
- 読むだけの診断（`out\diag\cgroup.sh`、`/sys/fs/cgroup` を読み取り専用で mount）で、根・`/docker`・`/docker/<id>` の 3 階層がすべて上限なしであることを確かめ、この版で直しました。この診断のコマンドは、ChatGPT に事前に示さずに実行しました（開示）。

- 2026-11-29 の本番の GO の後、最初の `run.ps1 -Step analyze` は、解析を起動する前に止まりました。容量試験の合格の要約（日本語のキーを含む UTF-8 の JSON）を、Windows PowerShell 5.1 の `Get-Content` が既定の ANSI で読んだため、`ConvertFrom-Json` が失敗したためです。`docker compose run` には進まず、起動の印もありません。`lib.ps1` の読み込みに `-Encoding UTF8` を付けて直しました（`windows/` だけの変更。`/kit` の版とイメージは変わらない）。

**確かめていないこと**：

- この版のイメージでの `check-env` 以降の実行
- PowerShell のスクリプト：この環境では実行できません。構文の確認のために PowerShell を取り寄せましたが、取り寄せたものを実行することは権限の決まりで止められました。
- 個人 PC で実際に使えるメモリー
