import os
import re
import json
import subprocess

# Paths
# Sibling checkout of the yads repo used to derive release history from its
# git log / tags. If YADS_REPO_PATH is unset, probes standard sibling paths.
OUTPUT_JSON = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "releases.json")


def get_yads_repo() -> str:
    env_path = os.getenv("YADS_REPO_PATH", "").strip()
    if env_path and os.path.isdir(os.path.join(env_path, ".git")):
        return env_path

    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = [
        os.path.join(base_dir, "..", "yads-project", "yads"),
        os.path.join(base_dir, "..", "yads"),
        os.path.join(base_dir, "yads"),
    ]
    for cand in candidates:
        norm = os.path.abspath(cand)
        if os.path.isdir(os.path.join(norm, ".git")):
            return norm
    return env_path


def _parse_git_tags(repo_path: str) -> list:
    cmd = [
        "git", "for-each-ref",
        "--sort=-creatordate",
        "--format=%(creatordate:short)|%(refname:short)|%(contents:subject)",
        "refs/tags",
    ]
    res = subprocess.run(cmd, cwd=repo_path, capture_output=True, text=True)
    entries = []
    if res.returncode == 0:
        for line in res.stdout.splitlines():
            if not line.strip() or "|" not in line:
                continue
            parts = line.split("|", 2)
            date = parts[0].strip()
            tag = parts[1].strip()
            subject = parts[2].strip() if len(parts) > 2 else ""
            if not date or not tag:
                continue
            version = tag if tag.startswith("v") else f"v{tag}"
            title = subject if subject and subject != tag else f"Release {version}"
            title = re.sub(r"^Release\s+v?[\d.]+:\s*", "", title, flags=re.IGNORECASE).strip()
            if not title:
                title = f"Release {version}"
            entries.append({"date": date, "version": version, "title": title})
    return entries


def _parse_release_commits(repo_path: str) -> list:
    """
    Parses releases from git tags, commit logs, and preserves existing release history.
    """
    seen = {}

    # 1. Parse git tags (primary mechanism for versioned releases)
    for entry in _parse_git_tags(repo_path):
        seen[entry["version"]] = entry

    # 2. Parse commits matching "Release v..."
    try:
        log = subprocess.run(
            ["git", "log", "-n", "300", "--format=%ad|%s", "--date=short"],
            cwd=repo_path, capture_output=True, text=True,
        ).stdout
        for line in log.splitlines():
            if "|" not in line:
                continue
            date, msg = line.split("|", 1)
            m = re.match(r"Release v([\d.]+):\s*(.*)", msg, flags=re.IGNORECASE)
            if m:
                version = f"v{m.group(1)}"
                title = m.group(2).strip()
                if version not in seen:
                    seen[version] = {"date": date, "version": version, "title": title or f"Release {version}"}
    except Exception:
        pass

    # 3. Follow releases/version.json if it exists in history
    try:
        log = subprocess.run(
            ["git", "log", "--follow", "--format=%ad|%s", "--date=short", "--", "releases/version.json"],
            cwd=repo_path, capture_output=True, text=True,
        ).stdout
        for line in log.splitlines():
            if "|" not in line:
                continue
            date, msg = line.split("|", 1)
            m = re.match(r"Release v([\d.]+):\s*(.*)", msg, flags=re.IGNORECASE)
            if m:
                version = f"v{m.group(1)}"
                title = m.group(2).strip()
            else:
                m2 = re.search(r"\(v([\d.]+)\)", msg)
                m3 = re.search(r"v([\d.]+)", msg)
                if m2:
                    version = f"v{m2.group(1)}"
                    title = re.sub(r"\s*\(v[\d.]+\)", "", msg).strip()
                elif m3:
                    version = f"v{m3.group(1)}"
                    title = msg.strip()
                else:
                    continue
            if version not in seen:
                seen[version] = {"date": date, "version": version, "title": title}
    except Exception:
        pass

    # 4. Merge with existing OUTPUT_JSON so historical releases are retained
    if os.path.exists(OUTPUT_JSON):
        try:
            with open(OUTPUT_JSON, "r") as f:
                existing_data = json.load(f)
            for _, history in existing_data.items():
                if isinstance(history, list):
                    for item in history:
                        ver = item.get("version")
                        if ver and ver not in seen:
                            seen[ver] = item
        except Exception:
            pass

    def parse_semver(v: str):
        nums = re.findall(r"\d+", v)
        return tuple(int(n) for n in nums) if nums else (0,)

    entries = list(seen.values())
    entries.sort(key=lambda e: parse_semver(e["version"]), reverse=True)
    return entries


def track_releases():
    yads_repo = get_yads_repo()
    if not yads_repo or not os.path.isdir(os.path.join(yads_repo, ".git")):
        print(f"Error: YADS_REPO_PATH is not set to a valid git repo (got: {yads_repo!r}).")
        return

    releases_history = _parse_release_commits(yads_repo)

    # yads-security.de and .com are the same product (DE/EN of the same site) —
    # the app's "combined" domain view assumes both lists are identical.
    output = {
        "yads-security.de": releases_history,
        "yads-security.com": releases_history,
    }

    os.makedirs(os.path.dirname(OUTPUT_JSON), exist_ok=True)
    with open(OUTPUT_JSON, "w") as f:
        json.dump(output, f, indent=4, ensure_ascii=False)

    print(f"Successfully updated {OUTPUT_JSON} with {len(releases_history)} releases.")


if __name__ == "__main__":
    track_releases()
