#!/bin/bash
# 本番の解析の追加の起動（一度だけ）。ChatGPT の明示の実行 GO の番号が .env の EXECUTION_GO にないときは起動しない。
# 起動の前に環境の記録と事前の確認を行い、通ったときだけ、起動の印を書いてから、固定 commit の analyze.py を
# 引数・環境を変えずに起動する（/usr/bin/time -v の記録は出力先の外の ${OUT}/run に書く。パイプを使わず、終了コードを残す）。
set -u
KIT="${KIT_DIR:-/kit}"; WORK="${KIT_WORK:-/work}"; OUT="${KIT_OUT:-/out}"      # 試験のときだけ環境変数で差し替える
GO="${EXECUTION_GO:-}"
if ! [[ "${GO}" =~ ^[0-9]+$ ]]; then
    echo "NG: .env に EXECUTION_GO（ChatGPT の実行 GO のコメントの番号）がない。解析を起動しない"; exit 2
fi
mkdir -p ${WORK}/launch ${OUT}/run
if [ -e ${WORK}/launch/analyze.started ] || [ -e ${OUT}/run/analyze.started ]; then
    echo "NG: この環境では解析を既に起動した。二度目は起動しない"; exit 2
fi
cd ${WORK}/repo || exit 2
python ${KIT}/env_report.py pre-analyze || exit 2
python ${KIT}/preflight.py pre-analyze || { echo "事前の確認が通らないので、解析を起動しない"; exit 2; }
printf '{"execution_go": "%s", "started_at": "%s"}\n' "${GO}" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > ${WORK}/launch/analyze.started
cp ${WORK}/launch/analyze.started ${OUT}/run/analyze.started
/usr/bin/time -v -o ${OUT}/run/analyze.time \
    python experiments/0043_as2b_natural_difference_scaling/analyze.py \
    > ${OUT}/run/analyze.stdout 2> ${OUT}/run/analyze.stderr
code=$?
echo "${code}" > ${OUT}/run/analyze.exit
python ${KIT}/env_report.py post-analyze
echo "解析の終了コード ${code}"
exit "${code}"
