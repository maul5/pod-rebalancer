"""Run on .211 shortly before the rebalancer. Publish capacity only."""
import json
import os
import subprocess
import time
from pathlib import Path


def cleanup():
    # Only user-owned pip HTTP cache entries. Never follow links or remove environments.
    cache = Path.home() / ".cache"
    base = cache / "pip/http-v2"
    if base.resolve() != base or (cache / "uv").resolve() != cache / "uv":
        return "skipped"
    cutoff = time.time() - 30 * 86400
    for root, _, files in os.walk(base):
        for name in files:
            path = Path(root) / name
            if path.is_symlink() or not path.is_file():
                continue
            info = path.stat()
            if info.st_uid == os.getuid() and max(info.st_atime, info.st_mtime) < cutoff:
                path.unlink(missing_ok=True)
    subprocess.run([Path.home() / ".local/bin/uv", "cache", "prune", "--offline",
                    "--cache-dir", cache / "uv"], check=True, timeout=40)
    return "done"


def snapshot():
    now = int(time.time())
    fs = os.statvfs("/")
    report = {"stamp": now, "build": [fs.f_bavail * fs.f_frsize, fs.f_blocks * fs.f_frsize]}
    try:
        harbor = json.loads(Path("/run/jeong-ci-harbor/capacity.json").read_text())
        if 0 <= now - harbor["stamp"] <= 150:
            volume, = harbor["storage"]
            report["harbor"] = [int(volume["free"]), int(volume["total"])]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return report


if __name__ == "__main__":
    before = snapshot()["build"][0]
    try:
        status = cleanup()
    except (OSError, subprocess.SubprocessError):
        status = "error"
    data = snapshot()
    data.update(cleanup=status, delta=data["build"][0] - before)
    print(json.dumps(data))
    manifest = {
        "apiVersion": "v1", "kind": "ConfigMap",
        "metadata": {"namespace": "default", "name": "pod-rebalancer-disk"},
        "data": {"DISK_SNAPSHOT": json.dumps(data)},
    }
    subprocess.run(["kubectl", "-n", "default", "apply", "-f", "-"],
                   input=json.dumps(manifest), text=True, check=True, timeout=30)
