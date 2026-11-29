#!/bin/bash
# 互換のための入口。容量試験はすべて capacity.py が行う（試験の番号・段階ごとの time -v・厳格な合格の条件）。
exec python "${KIT_DIR:-/kit}/capacity.py" run
