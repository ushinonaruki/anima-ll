#!/bin/bash
# 独立の検算（一度だけ）。解析が exit 0 で、report の valid が true のときだけ起動する。
# 検算の JSON は出力先の外の ${WORK}/results に新しく書く。time の記録・標準出力・終了コードは ${OUT}/run に残す。
set -u
KIT="${KIT_DIR:-/kit}"; WORK="${KIT_WORK:-/work}"; OUT="${KIT_OUT:-/out}"      # 試験のときだけ環境変数で差し替える
GO="${EXECUTION_GO:-}"
if ! [[ "${GO}" =~ ^[0-9]+$ ]]; then
    echo "NG: .env に EXECUTION_GO がない。検算を起動しない"; exit 2
fi
mkdir -p ${WORK}/launch ${OUT}/run
if [ -e ${WORK}/launch/recheck.started ] || [ -e ${OUT}/run/recheck.started ]; then
    echo "NG: この環境では検算を既に起動した。二度目は起動しない"; exit 2
fi
if [ "$(cat ${OUT}/run/analyze.exit 2>/dev/null)" != "0" ]; then
    echo "NG: 解析が exit 0 で終わっていない。検算を起動しない"; exit 2
fi
cd ${WORK}/repo || exit 2
valid=$(python -c 'import json; r = json.load(open("data/experiments/0043/report.json", encoding="utf-8")); print("true" if r.get("valid") is True else "false")') || exit 2
echo "report の valid：${valid}"
if [ "${valid}" != "true" ]; then
    echo "valid が true ではないので、検算を起動しない（GO の決まり）"; exit 2
fi
python ${KIT}/preflight.py pre-recheck || { echo "事前の確認が通らないので、検算を起動しない"; exit 2; }
mkdir -p ${WORK}/results
printf '{"execution_go": "%s", "started_at": "%s"}\n' "${GO}" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > ${WORK}/launch/recheck.started
cp ${WORK}/launch/recheck.started ${OUT}/run/recheck.started
/usr/bin/time -v -o ${OUT}/run/recheck.time \
    python experiments/0043_as2b_natural_difference_scaling/recheck.py data/experiments/0043 \
    --write ${WORK}/results/recheck-0043.json \
    > ${OUT}/run/recheck.stdout 2> ${OUT}/run/recheck.stderr
code=$?
echo "${code}" > ${OUT}/run/recheck.exit
echo "検算の終了コード ${code}"
exit "${code}"
