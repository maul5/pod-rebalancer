"""Pod Rebalancer: bounded local build-host maintenance. Dry run by default."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

MIN_AGE = 30 * 60
THRESHOLD = 70
DOCKER = ("/usr/bin/docker", "--host", "unix:///var/run/docker.sock")
ROOT = "/var/lib/docker"
DEV_AGE = 24 * 3600
DEV_KEEP = 3
DEV_BATCH = 12
DEV_REPO = re.compile(r"harbor\.local/(projectpartner|jeongsoftware-homepage|health|jeong-starter)/[a-z0-9-]+")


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


def container_images():
    containers = run(*DOCKER, "ps", "--all", "--quiet", "--no-trunc").split()
    used = set()
    if containers:
        used.update(run(*DOCKER, "container", "inspect", "--format", "{{.Image}}",
                        *containers).split())
    return used


def inventory(cutoff):
    ids = set(run(*DOCKER, "image", "ls", "--no-trunc", "--quiet",
                  "--filter", "dangling=true").split())
    if not ids:
        return set()
    used = container_images()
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


def dev_candidates(now):
    fmt = "{{.Repository}} {{.Tag}} {{.Digest}} {{.ID}} {{.CreatedAt}}"
    lines = run(*DOCKER, "image", "ls", "--no-trunc", "--digests", "--format", fmt)
    groups = {}
    for line in lines.splitlines():
        repo, tag, digest, image, date, clock, zone, *_ = line.split()
        if not DEV_REPO.fullmatch(repo) or not re.fullmatch(r"dev-[a-zA-Z0-9.-]+", tag):
            continue
        created = dt.datetime.strptime(f"{date} {clock} {zone}", "%Y-%m-%d %H:%M:%S %z")
        groups.setdefault(repo, {})[image] = (created.timestamp(), repo + ":" + tag, digest, image)
    if not groups:
        return []
    used = container_images()
    candidates = []
    for entries in groups.values():
        rows = sorted(entries.values(), reverse=True)
        if len(rows) <= DEV_KEEP:
            continue
        # Keep all ties at the retention boundary, including unverified builds.
        boundary = rows[DEV_KEEP-1][0]
        for row in rows[DEV_KEEP:]:
            stamp, _, digest, image = row
            if (stamp < boundary and now - stamp >= DEV_AGE and image not in used
                    and re.fullmatch(r"sha256:[0-9a-f]{64}", digest)):
                candidates.append(row)
    return sorted(candidates)


def verified_copy(tag, digest, image):
    try:
        remote = json.loads(run(*DOCKER, "manifest", "inspect", "--verbose", tag))
        if not isinstance(remote, dict) or remote["Descriptor"]["digest"] != digest:
            return False
        fmt = "{{.Id}} {{json .RepoTags}} {{json .RepoDigests}}"
        identity, tags, digests = run(*DOCKER, "image", "inspect", "--format", fmt, tag).split()
        return (identity == image and json.loads(tags) == [tag] and
                json.loads(digests) == [tag.split(":")[0] + "@" + digest])
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError):
        return False


def dev_cleanup(now, apply):
    candidates = dev_candidates(now)
    stats = dict(dev_candidates=len(candidates), dev_verified=0, dev_removed=0,
                 dev_unverified=0, dev_deferred=0)
    # Rotate bounded batches so missing registry copies cannot starve newer candidates.
    if len(candidates) > DEV_BATCH:
        start = (now // 3600 * DEV_BATCH) % len(candidates)
        candidates = (candidates + candidates)[start:start+DEV_BATCH]
    for index, row in enumerate(candidates):
        _, tag, digest, image = row
        if busy():
            stats["dev_deferred"] += len(candidates) - index
            break
        if not verified_copy(tag, digest, image):
            stats["dev_unverified"] += 1
            continue
        stats["dev_verified"] += 1
        if not apply:
            continue
        if row not in dev_candidates(now) or busy():
            stats["dev_deferred"] += 1
            continue
        # Remove only this local tag, never the registry artifact or parent layers.
        run(*DOCKER, "image", "rm", "--no-prune", tag, timeout=60)
        stats["dev_removed"] += 1
    return stats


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
    if eligible and apply:
        if busy() or inventory(cutoff) != eligible:
            return dict(result, status="deferred")
        run(*DOCKER, "image", "prune", "--force", "--filter", f"until={cutoff}", timeout=300)
        remaining = set(run(*DOCKER, "image", "ls", "--quiet", "--no-trunc").split())
        result["removed"] = len(eligible - remaining)
    result.update(dev_cleanup(result["stamp"], apply))
    if not apply:
        return dict(result, status="preview")
    if not result["removed"] and not result["dev_removed"]:
        return dict(result, status="deferred" if result["dev_deferred"] else "nothing_to_do")
    after_pct, after = usage()
    return dict(result, status="done",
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
