"""Windows-only collector. Never persist raw account responses."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time


def read_limits():
    root = Path(os.environ["LOCALAPPDATA"]) / "OpenAI/Codex/bin"
    exe = max(root.glob("*/codex.exe"), key=lambda p: p.stat().st_mtime)
    with subprocess.Popen([str(exe), "app-server", "--listen", "stdio://"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, encoding="utf-8",
                          creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        timeout = threading.Timer(45, proc.kill)
        timeout.start()
        try:
            def send(payload):
                proc.stdin.write(json.dumps(payload) + "\n")
                proc.stdin.flush()

            def receive(number):
                for line in proc.stdout:
                    reply = json.loads(line)
                    if reply.get("id") == number and "method" not in reply:
                        return reply["result"]
                raise RuntimeError("no response")

            send(dict(id=1, method="initialize", params={
                "clientInfo": {"name": "prb_usage", "title": "Usage", "version": "1.0"},
                "capabilities": {"experimentalApi": True}}))
            receive(1)
            send(dict(method="initialized"))
            send(dict(id=2, method="account/rateLimits/read", params={}))
            return receive(2)
        finally:
            timeout.cancel()
            proc.stdin.close()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


def summarize(result, now):
    limits = (result.get("rateLimitsByLimitId") or {}).get("codex") or result["rateLimits"]
    if limits.get("limitId") not in (None, "codex"):
        raise ValueError
    windows = []
    for key in ("primary", "secondary"):
        item = limits.get(key)
        if not item:
            continue
        minutes, used, reset = (item[k] for k in ("windowDurationMins", "usedPercent", "resetsAt"))
        if (type(minutes) is int and 0 < minutes <= 525600 and
                type(used) in (int, float) and 0 <= used <= 100 and
                type(reset) is int and now < reset <= now + minutes * 60 + 300):
            windows.append([minutes, used, reset])
    if not windows:
        raise ValueError
    data = dict(stamp=now, windows=windows)
    count = (result.get("rateLimitResetCredits") or {}).get("availableCount")
    if type(count) is int and 0 <= count <= 1000:
        data["credits"] = count
    return data


def main():
    data = summarize(read_limits(), int(time.time()))
    if len(sys.argv) == 3 and sys.argv[1] == "--publish":
        payload = {"data": {"CODEX_SNAPSHOT": json.dumps(data, separators=(",", ":"))}}
        subprocess.run([sys.argv[2], "--context=default",
                        "--server=https://192.168.219.240:6443", "-n", "default",
                        "patch", "configmap", "pod-rebalancer-codex",
                        "--type=merge", "-p", json.dumps(payload)],
                       timeout=20, check=True, capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    elif len(sys.argv) == 1:
        print(json.dumps(data))
    else:
        raise ValueError


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("Usage snapshot failed:", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
