# check=skip=InvalidDefaultArgInFrom
# 実験 0043 の解析・独立の検算を、個人 PC のローカル Docker で動かすためのイメージ（固定 commit の checkout の外に置く）
#
#   BASE_IMAGE は .env で digest 付きの名前を渡す（windows\build.ps1 が docker pull の後に書く）
#   中に入れるのは、Python 3.13.18（公式イメージ）、git・GNU time・procps、測定環境と同じ版の依存（--require-hashes）、
#   この道具（/kit）だけ。ビルドの文脈は .dockerignore で Dockerfile と kit/ に限る（原記録・記録は入らない）
#   リポジトリと原記録はイメージに入れず、名前付きボリューム /work に置く
#   anima-ll 自体は pip で入れない（checkout の src から PYTHONPATH で読む。測定と同じ読み込み元）
ARG BASE_IMAGE
FROM ${BASE_IMAGE}
ARG BASE_IMAGE
ENV BASE_IMAGE=${BASE_IMAGE} \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends git time procps ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY kit/ /kit/
# Windows で取り出したときに改行が CRLF になっていても、Linux の中では LF にそろえる（キットの版の SHA-256 もこの形で計る）
RUN sed -i 's/\r$//' /kit/*.sh /kit/*.py /kit/*.json /kit/*.txt \
    && chmod 755 /kit/*.sh \
    && pip install --no-deps --require-hashes -r /kit/requirements.txt

WORKDIR /work
