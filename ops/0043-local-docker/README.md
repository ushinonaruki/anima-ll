# 実験 0043：ローカル Docker での解析・独立の検算のキット

実験 0043 の本番の解析は、初回に Claude の環境のメモリーの上限（cgroup v1、5.84 GiB）で止められました。このキットは、その解析と独立の検算だけを、研究責任者の個人 PC の Docker Desktop（WSL2）で一度だけ行うためのものです。

- 本人の承認：[PR #202 #7244770129](https://github.com/ushinonaruki/anima-ll/pull/202#issuecomment-7244770129)
- 準備の方針：[#7244358354](https://github.com/ushinonaruki/anima-ll/pull/202#issuecomment-7244358354)
- 例外 GO の制限：[#7238900831](https://github.com/ushinonaruki/anima-ll/pull/202#issuecomment-7238900831)

**本番の解析（`analyze`）と検算（`recheck`）は、ChatGPT の明示の実行 GO の後だけ起動します。** GO の番号が `.env` にないと起動しません。それぞれ一度しか起動できない作りです。

- 使うもの：固定の測定 commit `adcb44d9c86ad54d60af22aaf0e118901eeb9745`、取得済みの 200 個体の原記録、未変更の `analyze.py`・`recheck.py`。
- しないこと：再測定、O1 の再実行、seed の追加、道具の変更、第三回の解析、GPU・Ollama の利用。
- Compose が唯一の入口です。Windows に Python を入れる必要はありません。
- このキットは固定 commit の checkout の外に置きます。checkout の追跡ファイルには何も書きません。

## t-k さんの手順（PowerShell）

**どこかで `NG` が出たら、そこで止めてください。** `out` フォルダの中身を Claude に送ってください。同じ手順を何度も繰り返す必要はありません。

### 0. フォルダの準備

1. Claude が、PC との連携で `C:\work\claude\anima-ll\0043\` に次を置きます。
   - このキット
   - `in\anima-0043-records.tar.gz`（原記録のアーカイブ）
   - 空の `out\`
   - 連携の先は `C:\work\claude\anima-ll`（実験ごとに、その下にフォルダを作る）。OneDrive などで同期されない場所です。
2. PowerShell でこのフォルダに移ります。

   ```powershell
   cd C:\work\claude\anima-ll\0043
   ```

3. 次を実行し、表示された値が `425999863a8736c945815a472cdb369b3cc4cb5b81bfecfd524140a9b600b285` と同じかを確かめます。

   ```powershell
   Get-FileHash .\in\anima-0043-records.tar.gz -Algorithm SHA256
   ```

### 1. 今の状態を記録する

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\record.ps1 -Stage before
```

記録するのは数値だけです（ユーザー名やパスは残しません）。

### 2. WSL のメモリーの割り当てを変える

1. ゲームなどの重いアプリを閉じます。ほかに動いている Docker のコンテナ（Ollama など）も止めます。
2. 次を実行します。

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\set-wslconfig.ps1
   ```

   このスクリプトは次のことをします。
   - 今の `.wslconfig` を一度だけ `.wslconfig.before-0043` に残します。ファイルがなかった場合は、なかったことを記録します。
   - `[wsl2]` に `memory=24GB` と `swap=8GB` を書きます。ほかの行はそのまま残します。
3. Docker Desktop を終了します。
4. `wsl --shutdown` を実行します。
5. 10 秒ほど待ってから、Docker Desktop を起動します。

影響：

- `wsl --shutdown` を実行すると、WSL と Docker のコンテナがすべて止まります。
- swap のファイル（最大 8 GB）が `%Temp%\swap.vhdx` にできます。C ドライブに 15 GB 以上の空きがあることを確かめてください。
- `memory=24GB` は上限を決めるだけで、その量を使えることは保証しません。実際に使える量は、手順 5 と 8 で確かめます。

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
2. その digest を `.env` に書きます。
3. `docker compose build` でイメージを作ります。
4. イメージの番号を `out\docker\` に記録します。

### 5〜8. 環境の確認・checkout・原記録の展開・事前の確認・容量試験

```powershell
docker compose run --rm check-env
docker compose run --rm setup
docker compose run --rm preflight
docker compose run --rm capacity
```

各コマンドの内容と、かかる時間の目安です。

| コマンド | していること | 時間の目安 |
| --- | --- | --- |
| `check-env` | メモリー・cgroup・swap・ディスクを記録する | すぐ |
| `setup` | GitHub から固定 commit だけを取り寄せる。原記録を展開し、601/601 を照らす | 数分 |
| `preflight` | 来歴を照合する | 数十秒 |
| `capacity` | 合成の記録だけで、全件相当の容量試験をする | 10〜20 分 |

### 9. 記録を Claude に返す

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\record.ps1 -Stage after-capacity
docker compose run --rm export-check
```

`out\return\return-0043-check-<時刻>.tar.gz` ができます。このファイルを、Claude とのチャットに添付してください。現象の値は含まれていません。

**ここで止めます。ChatGPT の実行 GO を待ってください。**

### 10. GO の後だけ：解析と検算

1. ゲームなどを閉じます。
2. 状態を記録します。

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\record.ps1 -Stage before-analyze
   ```

3. `.env` の `EXECUTION_GO=` の後ろに、GO のコメントの番号を書きます。
4. 解析・検算・返送のパッケージ作りを、この順に一度ずつ実行します。

   ```powershell
   docker compose run --rm analyze
   docker compose run --rm recheck
   docker compose run --rm export-final
   ```

   - `recheck` は、解析が exit 0 で終わり、valid が true だったときだけ動きます。
5. `out\return\return-0043-final-<時刻>.tar.gz` を、チャットに添付してください。

### 11. 後片付け（結果の PR が受理された後）

1. 次を実行します。

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\windows\restore-wslconfig.ps1
   ```

2. Docker Desktop を終了します。
3. `wsl --shutdown` を実行します。
4. Docker Desktop を起動します。

Docker のボリューム `anima-0043-work` と、このフォルダは、指示があるまで消さないでください。

## 技術的な説明（審査用）

### 置き場所

| 場所 | 中身 |
| --- | --- |
| このフォルダ（Windows） | キット、`in\`（受け渡しのアーカイブ。コンテナには読み取り専用でつなぐ）、`out\`（記録と返送のパッケージ） |
| 名前付きボリューム `anima-0043-work`（WSL2 の ext4） | `/work/repo`（固定 commit の checkout）、`/work/package`（manifest・停止のログ・環境の記録）、`/work/launch`（起動の印）、`/work/results`（検算の JSON。出力先の外）、`/work/capacity`（合成の容量試験。最後に消す） |

- checkout をボリュームに置くのは、Windows の NTFS と改行・権限の違いで `git status` が汚れるのを避けるためです。
- イメージに入っているのは、`python:3.13.18-slim-trixie`（digest を `.env` で固定）、`git`・`time`・`procps`、`requirements.txt` の依存、このキットの `kit/` だけです。
- anima-ll は pip で入れません。測定のときと同じく、`PYTHONPATH=/work/repo/src` で checkout から読み込みます。
- 依存は、測定環境の `pip freeze` と同じ版にし、`--require-hashes` で固定しました。対象は、PyYAML 6.0.3・httpx 0.28.1 とその依存、httpx が任意で読む click・Pygments です。
- すべてのサービスは `network_mode: none` です。`setup` だけが、GitHub から固定 commit を取り寄せるためにネットワークを使います。
- `mem_limit` は付けません。WSL2 の VM の上限が効きます。
- `cgroup: host` は、cgroup の全階層の上限を記録するためだけのものです。

### 照合する項目

- **setup**
  - HEAD・tree（`1f5ea966…`）・未追跡を含めた clean。
  - アーカイブの SHA-256。
  - 同梱の一覧（PACKAGE.json）の全 609 ファイルの SHA-256・bytes。
  - manifest の SHA-256（`1f9b21e4…2211`）。
  - 原記録 601/601 と run.lock。展開した直後と、checkout の直下に移した後の 2 回照らします。
  - 解析・検算の出力がまだないこと。
- **preflight**
  - Python 3.13.18。
  - 依存の版と libyaml。
  - anima-ll が site-packages にないこと。
  - 実際の読み込み元。anima_ll・analyze・recheck・run・measure が checkout の中から読まれていること。
  - `guard.verify_clean_commit`。
  - protocol（ファイル・正規化した JSON）・関門の SHA-256 を、analyze・recheck の定数と expected.json の両方で照らします。
  - alignment。
  - 固定 7 テストファイル。原 O1 の記録を、`analyze.o1_check` と `recheck.o1_problems` の両方で照らします。
  - 200 seed の終了の記録（`analyze.verify_records`）と seed の集合。
  - 601/601 の一致。
  - 段階に合った出力の有無。
  - ほかのプロセスがないこと。
- 表示するのは ok／ng だけです。記録の中身と現象の値は表示しません。

### 容量試験（`capacity`）

- 本番の出力先・本番の seed・本番の raw は使いません。
- 合成の seed 36301〜36399 の 99 個体を、固定 commit の `run.execute`（mode `"synthetic"`）で作ります。構成は、契約テストの "zero" の角（複製の系 40 をすべて作る、上限側の構成）です。
- 次の段階を、それぞれ別のプロセスで、`/usr/bin/time -v` を付けて測ります。

| 段階 | していること |
| --- | --- |
| analyze | `analyze.py` の main と同じ順で計算する（全 raw の読み込み → 来歴 → `analyze_runs` → report を書く） |
| recheck | `recheck.recheck_directory` を当てる |
| hold | 全件相当の 2 倍（400 個体分）を同時に持つ |

- 本番の 200 個体に足りない 101 個体分は、合成の raw を別のオブジェクトとしてもう一度ずつ読み込み、計算のあいだ持ち続けます。
- 合格の目安（判断は ChatGPT）：
  - 四つの段階がすべて exit 0。
  - report が valid。
  - 検算に、設計上の O1 の記録の欠け以外の不一致がない。
  - 実効 RAM が 16 GiB 以上。
  - RAM と swap の合計が 30 GiB 以上。
  - 解析・検算の最大 RSS の 2 倍が、実効 RAM 以下。
  - 2 倍の量を同時に持てた。
- 合成の report と検算の中身は、表示も返送もしません。最後に消します。
- これは合成の構成による推定です。本番の raw の大きさを保証するものではありません（本番の raw の gzip の平均は、合成の構成より大きい）。

### 一度だけの起動

- `analyze_once.sh` が起動するのは、次の三つがそろったときだけです。
  - `.env` の `EXECUTION_GO` が数字である。
  - 起動の印（`/work/launch/analyze.started` と `out\run\analyze.started`）がない。
  - `env_report` と `preflight pre-analyze` が通った。
- 起動する前に印を書きます。そのあと、固定 commit の直下で `python experiments/0043_as2b_natural_difference_scaling/analyze.py` を、引数・環境を変えずに起動します。
- `/usr/bin/time -v -o /out/run/analyze.time` で包みます。パイプは使わず、終了コードを `out\run\analyze.exit` に残します。
- `recheck_once.sh` は、次がすべてそろったときだけ起動します。起動するコマンドは `recheck.py data/experiments/0043 --write /work/results/recheck-0043.json` です。
  - 解析が exit 0 で終わった。
  - report の valid が true（valid だけを読みます）。
  - 起動の印がない。
  - `preflight pre-recheck` が通った。
- 返送のパッケージに入れるのは、time の要約（最大 RSS・経過時間・終了状態）だけです。原記録の raw は入れません。

### 測定環境との差（事前に記録するもの）

| 項目 | 測定環境（Claude） | このキット |
| --- | --- | --- |
| OS | Ubuntu 24.04.5 | Debian 13（trixie） |
| Python | 3.13.18 | 3.13.18（公式イメージ） |
| 依存 | — | 上の版と同じ |
| anima-ll の入れ方 | site-packages に別の checkout が editable で入り、PYTHONPATH が優先していた | site-packages に入れない |
| pytest | 入っていた | 入れない（O1 は実行しない） |
| cgroup | v1 | v2（Docker Desktop） |
| CPU・メモリー | 2 CPU、5.84 GiB | 上の記録のとおり |

- git・glibc の版は `check-env` で記録します。

### この環境で確かめたこと・確かめていないこと

- **確かめたこと**（Claude の Linux 環境。Docker の daemon はない）。キットの Python・bash の部分を、作業用のフォルダで動かしました。
  - compose.yaml：`docker compose config`（Compose v5.7.1）で構文と変数の展開を確かめました。BASE_IMAGE がないときは止まります。
  - 依存：`requirements.txt` を venv に `--require-hashes` で入れ、版がそろうことを確かめました。
  - setup：GitHub からの固定 commit の取り寄せ、アーカイブの展開、609 ファイルと 601/601 の照合。
  - preflight：site-packages の 1 項目を除き、すべて ok。この環境には anima-ll が入っているためで、想定どおりです。
  - 容量試験：小さい規模（合成 3 個体、同時に持つのは 6 個体分）で、四つの段階と要約。
  - 起動の印と GO の番号による拒否。
  - time と終了コードの記録：ダミーのスクリプトで exit 3 と SIGKILL（137）を確かめました。
  - 本番の解析・検算は起動していません。照合のために作った原記録の写しは、試験の後に消しました。
- **確かめていないこと**：
  - Dockerfile のビルドと、コンテナの中での実行（この環境には Docker の daemon がなく、Docker Hub にも届かない）。
  - PowerShell のスクリプト（この環境で実行できない）。
  - 個人 PC での実効メモリー。
