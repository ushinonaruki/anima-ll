#!/bin/bash
# 合成の記録だけによる、全件相当の容量試験。各段階を別のプロセスで、/usr/bin/time -v を付けて順に走らせる。
# 記録：${OUT}/capacity（段階ごとの終了コード・time の出力・件数の要約、最後に capacity_summary_<時刻>.json）
# 本番の出力先・本番の seed は使わない。合成の report・検算の中身は、最後に消す。
set -u
KIT="${KIT_DIR:-/kit}"; WORK="${KIT_WORK:-/work}"; OUT="${KIT_OUT:-/out}"      # 試験のときだけ環境変数で差し替える
cd ${WORK}/repo || exit 2
mkdir -p ${OUT}/capacity ${WORK}/capacity_logs
python ${KIT}/env_report.py capacity-before || exit 2
python ${KIT}/preflight.py capacity || { echo "事前の確認が通らないので、容量試験を始めない"; exit 2; }
for stage in gen analyze recheck hold; do
    echo "段階 ${stage} を始める（$(date -u +%H:%M:%S) UTC）"
    /usr/bin/time -v -o "${OUT}/capacity/${stage}.time" python ${KIT}/capacity.py "${stage}" \
        > "${WORK}/capacity_logs/${stage}.stdout" 2> "${WORK}/capacity_logs/${stage}.stderr"
    code=$?
    echo "${code}" > "${OUT}/capacity/${stage}.exit"
    echo "段階 ${stage} の終了コード ${code}"
    if [ "${code}" -ne 0 ]; then
        echo "段階 ${stage} が失敗した。ここで止める（${WORK}/capacity_logs の stderr を Claude に送る）"
        cp "${WORK}/capacity_logs/${stage}.stderr" "${OUT}/capacity/${stage}.stderr"
        break
    fi
done
python ${KIT}/capacity.py summary
