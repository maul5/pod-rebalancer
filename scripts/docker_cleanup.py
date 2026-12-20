"""Pod Rebalancer: bounded local build-host maintenance. Dry run by default."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

MIN_AGE = 30 * 60
THRESHOLD = 70
DOCKER = ("/usr/bin/docker", "--host", "unix:///var/run/docker.sock")
ROOT = "/var/lib/docker"


def run(*args, timeout=15):
    return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL,
                                   env={"PATH": "/usr/bin:/bin", "HOME": "/home/jt",
                                        "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}", "LC_ALL": "C"}, timeout=timeout).strip()


def check_host():
    addresses = run("/usr/sbin/ip", "-o", "-4", "addr", "show").split()
    if (not any(ip.startswith("192.168.219.211/") for ip in addresses)
            or Path.home() != Path("/home/jt")
            or run(*DOCKER, "info", "--format", "{{.DockerRootDir}}") != ROOT):
        raise RuntimeError("wrong host")


def usage():
    _, used, free = shutil.disk_usage("/")
    return used * 100 / (used + free), free


def busy():
    # Check the CI controllers too, including the gap between build and push.
    names = run("/usr/bin/systemctl", "list-units", "--plain", "--no-legend",
                "--state=activating,running", "--type=service", "jeong-ci-*")
    idle = {"jeong-ci-ui.service", "jeong-ci-disk.service",
            "jeong-ci-approvals.service", "jeong-ci-harbor.service"}
    if any(line.split()[0] not in idle for line in names.splitlines() if line.strip()):
        return True
    if run("/usr/bin/systemctl", "--user", "list-units", "--plain", "--no-legend",
           "--state=activating,running", "--type=service", "*worker*", "*starter*", "*partner*"):
        return True
    processes = set(run("/usr/bin/ps", "-eo", "comm=").split())
    return bool(processes & {"docker", "docker-buildx", "buildctl", "kaniko", "buildah",
                             "mvn", "npm", "pnpm", "podman"})


def inventory(cutoff):
    ids = set(run(*DOCKER, "image", "ls", "--no-trunc", "--quiet",
                  "--filter", "dangling=true").split())
    if not ids:
        return set()
    containers = run(*DOCKER, "ps", "--all", "--quiet", "--no-trunc").split()
    used = set()
    if containers:
        used.update(run(*DOCKER, "container", "inspect", "--format", "{{.Image}}",
                        *containers).split())
    fmt = "{{.Id}} {{.Created}} {{len .RepoTags}} {{len .RepoDigests}}"
    entries = run(*DOCKER, "image", "inspect", "--format", fmt, *sorted(ids))
    eligible = set()
    for line in entries.splitlines():
        image, created, tags, digests = line.split()
        # Docker emits UTC with nanoseconds, unsupported by Python 3.10 fromisoformat.
        if not created.endswith("Z"):
            raise ValueError("unexpected time zone")
        utc = created[:-1].split(".", 1)[0]
        stamp = dt.datetime.strptime(utc, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc).timestamp()
        if image in used or stamp >= cutoff:
            continue
        if tags != "0" or digests != "0":
            raise RuntimeError("unexpected registry reference")
        eligible.add(image)
    return eligible


def maintain(apply=False):
    check_host()
    pct, free = usage()
    result = dict(stamp=int(time.time()), used_pct=round(pct, 2), free_before=free,
                  status="below_threshold", removed=0)
    if pct < THRESHOLD:
        return result
    if busy():
        return dict(result, status="busy")
    cutoff = result["stamp"] - MIN_AGE
    eligible = inventory(cutoff)
    result["eligible"] = len(eligible)
    if not eligible or not apply:
        return dict(result, status="preview" if not apply else "nothing_to_do")
    if busy() or inventory(cutoff) != eligible:
        return dict(result, status="deferred")
    # Docker rechecks container references. Never use -a, container or volume prune.
    run(*DOCKER, "image", "prune", "--force", "--filter", f"until={cutoff}", timeout=300)
    remaining = set(run(*DOCKER, "image", "ls", "--quiet", "--no-trunc").split())
    after_pct, after = usage()
    return dict(result, status="done", removed=len(eligible - remaining),
                free_after=after, delta=after-free, used_after_pct=round(after_pct, 2))


def scheduled():
    # Short CI polls also look busy. Recheck from scratch, never override a lock.
    for attempt in range(4):
        if attempt:
            time.sleep(17)
        result = maintain(True)
        if result["status"] not in {"busy", "deferred"}:
            break
    return dict(result, attempts=attempt + 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(scheduled() if args.apply else maintain()))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(json.dumps(dict(status="error", reason=type(exc).__name__)))
        raise SystemExit(1)
