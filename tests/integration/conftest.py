"""実験 0045 ③：子の pytest の一時の場所の確かめ（容量の試験に限る変更 #233 v0.3 §8）。

環境変数 ANIMA_0045_TEMP_GUARD があるときだけ働く（ないときは何もしない。ほかのテストの振る舞いを変えない）。値は JSON で、
{"tmpdir": 専用の一時の場所, "basetemp": この子の pytest の基底, "status": 成否を書く file, "phase": 区分}。

この子の pytest の開始時（pytest_configure。テストを集める前）に、次をすべて確かめる：
- 環境の TMPDIR と PYTEST_DEBUG_TEMPROOT が専用の一時の場所とちょうど同じ
- この process の tempfile の一時の場所を、その場所に固定して（tempfile.tempdir を空にして求め直す）、ちょうど同じになる
- この子の --basetemp が、決めた基底とちょうど同じで、その基底がまだない（pytest は既にある基底を消して作り直すので、使う前に
  未使用であることを確かめる）。基底は専用の一時の場所の中
成否だけ（{"ok": 真偽, "phase": 区分}）を status に、ないときだけ書く。合わなければ、集める前に終了の値 97 で止める。
テストの名前・値・出力は書かない（呼んだ側は、封印した出力を読まずに、この成否と終了の値だけを見る）。
"""

from __future__ import annotations

import json
import os
import tempfile

import pytest

GUARD_ENV = "ANIMA_0045_TEMP_GUARD"
GUARD_EXIT = 97


def _inside(child: str, parent: str) -> bool:
    return os.path.commonpath([child, parent]) == parent and child != parent


def pytest_configure(config) -> None:
    spec_text = os.environ.get(GUARD_ENV)
    if not spec_text:
        return
    ok, spec = False, None
    try:
        spec = json.loads(spec_text)
        tmp, base = spec["tmpdir"], spec["basetemp"]
        given = config.getoption("basetemp")
        tempfile.tempdir = None                              # この process の一時の場所を、今の環境から求め直して固定する
        ok = (os.path.isabs(tmp) and os.path.realpath(tmp) == tmp and os.path.isdir(tmp)
              and os.environ.get("TMPDIR") == tmp and os.environ.get("PYTEST_DEBUG_TEMPROOT") == tmp
              and tempfile.gettempdir() == tmp and given is not None and os.path.abspath(str(given)) == base
              and _inside(base, tmp) and not os.path.lexists(base))
    except Exception:                                        # noqa: BLE001 — 確かめられない：止める
        ok = False
    try:
        fd = os.open(spec["status"], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"ok": ok, "phase": spec.get("phase")}, f)
    except Exception:                                        # noqa: BLE001 — 成否を書けない：止める（呼んだ側は不在で止まる）
        ok = False
    if not ok:
        pytest.exit("0045：子の pytest の一時の場所を確かめられない（集める前に止める）", returncode=GUARD_EXIT)
