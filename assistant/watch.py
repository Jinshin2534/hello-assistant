"""見張り役: ヘッドホンがつながっている間だけ、アシスタントを動かす。

launchd から常駐させる（autostart.sh install）。数秒ごとに Bluetooth の接続を見て、
つながったら assistant.sh を起動し、外れたら止める。標準ライブラリだけで動く。
"""
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEADPHONES = os.environ.get("ASSISTANT_HEADPHONES", "WH-1000XM6")
POLL_SEC = 3
STABLE = 2  # この回数つづけて同じなら信じる（つながりかけ・切れかけで行ったり来たりしない）
RESTART_GAP = 30  # 落ちたときに起動し直す間隔（秒）


def connected_names() -> list[str]:
    out = subprocess.run(
        ["system_profiler", "SPBluetoothDataType", "-json"], capture_output=True, text=True, timeout=20,
    ).stdout
    info = json.loads(out)["SPBluetoothDataType"][0]
    return [name for d in info.get("device_connected", []) for name in d]


def is_connected(names, target=HEADPHONES) -> bool:
    return any(target.lower() in n.lower() for n in names)


def settled(history, n=STABLE):
    """直近 n 回がそろっていればその値、そろっていなければ None（様子見）。"""
    if len(history) < n:
        return None
    last = history[-n:]
    return last[0] if all(x == last[0] for x in last) else None


def log(msg):
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)


class Runner:
    def __init__(self):
        self.proc = None
        self.started = 0.0
        self.logfile = None

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self):
        if time.time() - self.started < RESTART_GAP:
            return
        data = ROOT / "data"
        data.mkdir(exist_ok=True)
        self.logfile = open(data / "assistant.log", "a")
        self.proc = subprocess.Popen(
            [str(ROOT / "assistant.sh"), "--ready-chime"],
            stdout=self.logfile, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            start_new_session=True,  # 声のプロセスもまとめて止められるように
        )
        self.started = time.time()
        log(f"起動 (pid {self.proc.pid})")

    def stop(self):
        if not self.running():
            return
        pg = os.getpgid(self.proc.pid)
        os.killpg(pg, signal.SIGINT)
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(pg, signal.SIGKILL)
            self.proc.wait()
        log("停止")
        self.proc = None
        self.started = 0.0


def main():
    runner = Runner()
    history = []

    def bye(*_):
        runner.stop()
        sys.exit(0)

    signal.signal(signal.SIGTERM, bye)
    signal.signal(signal.SIGINT, bye)
    log(f"見張り開始: {HEADPHONES}")
    while True:
        try:
            history = (history + [is_connected(connected_names())])[-STABLE:]
        except Exception as e:  # 読めなかった回は飛ばす
            log(f"接続を読めなかった: {e}")
        want = settled(history)
        if want and not runner.running():
            if runner.proc is not None:
                log(f"止まっていた (終了コード {runner.proc.returncode})")
                runner.proc = None
            runner.start()
        elif want is False and runner.running():
            runner.stop()
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    main()
