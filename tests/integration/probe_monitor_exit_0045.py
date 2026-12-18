"""seed を使わない手作りの確かめ（pytest には集めない）：短命の子を作り続けるセッションを、monitor_0045 の session_processes で
実物と同じ 0.05 秒ごとに見て、「読めない」が出た標本の数を数える。旧い版と新しい版の monitor を、同じ手順で比べるためのもの。

使い方：python3 -I -B tests/integration/probe_monitor_exit_0045.py <monitor_0045.py の道> <繰り返し> [<間隔の秒>]
子は「git -C <このリポジトリ> rev-parse HEAD」と「python3 -I -c pass」を繰り返すだけ（脳・seed・記録に触れない）。
リポジトリの道と回数はシェルの文に埋め込まず引数で渡し、途中の命令が失敗したら子は止まり、valid が偽になる（その結果は
使わない）。出すのは、子の終了の値・標本の数・読めないが出た標本の数・読み直しで解けた数（新しい版だけ）・時間。発生の率の
見積もりには使わない。
"""
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def main() -> None:
    path, loops = Path(sys.argv[1]), int(sys.argv[2])
    interval = float(sys.argv[3]) if len(sys.argv) > 3 else 0.05
    spec = importlib.util.spec_from_file_location("monitor_probe", path)
    mon = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mon)
    script = 'set -e; repo=$1; n=$2; for i in $(seq 1 "$n"); do git -C "$repo" rev-parse HEAD >/dev/null; ' \
             'python3 -I -c pass; done'
    proc = subprocess.Popen(["bash", "-c", script, "probe", str(REPO), str(loops)], start_new_session=True)
    sid, born = proc.pid, mon.start_time(proc.pid)
    samples = hits = 0
    settled: dict = {}
    takes_settled = "settled" in mon.session_processes.__code__.co_varnames
    t0 = time.monotonic()
    while proc.poll() is None:
        if takes_settled:
            _procs, unreadable = mon.session_processes(sid, born, settled)
        else:
            _procs, unreadable = mon.session_processes(sid, born)
        samples += 1
        hits += unreadable > 0
        time.sleep(interval)
    code = proc.wait()
    print(json.dumps({"monitor": str(path), "loops": loops, "interval": interval, "child_exit": code,
                      "valid": code == 0, "samples": samples,
                      "samples_with_unreadable": hits, "settled": settled if takes_settled else None,
                      "seconds": round(time.monotonic() - t0, 1)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
