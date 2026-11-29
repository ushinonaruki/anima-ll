#!/bin/bash
# 互換のための入口。起動の制御はすべて launch.py が行う（排他の鍵・内外の起動の印・GO 番号・資源・来歴の確認）。
exec python "${KIT_DIR:-/kit}/launch.py" recheck
