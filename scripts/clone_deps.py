#!/usr/bin/env python3
"""Clone missing source repositories declared in sources.yaml.

Each source whose path points outside this repo (`../<repo>/...`) needs a
sibling checkout. This tool clones any that are missing so `make sync`,
`make image`, and `make push-registry` work from a fresh clone.

- Repo reference: a per-source `repo: owner/name` field wins; otherwise
  `<owner>/<dir>` with owner `lindblombr` (override via LAB4T_GH_OWNER).
- Cloning uses `gh repo clone` when gh is available, else `git clone`
  (ssh). Existing checkouts are never modified.
- `optional: true` sources that fail to clone are warned and skipped
  (sync.py then warns and skips them per LW-3); required sources are
  hard errors.

Usage: python3 scripts/clone_deps.py [sources.yaml]
"""

import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sync import load_manifest  # stdlib YAML-subset parser, house style


def fail(msg: str) -> None:
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def main() -> None:
    manifest_path = sys.argv[1] if len(sys.argv) > 1 else "sources.yaml"
    manifest_dir = os.path.dirname(os.path.abspath(manifest_path))
    data = load_manifest(manifest_path) or {}
    owner = os.environ.get("LAB4T_GH_OWNER", "lindblombr")

    if not shutil.which("gh") and not shutil.which("git"):
        fail("neither gh nor git found; cannot clone missing sources")

    cloned = present = skipped = 0
    for entry in data.get("sources", []) or []:
        path = str(entry.get("path", ""))
        if not path.startswith(".."):
            continue  # in-repo or absolute path: nothing to auto-clone
        parts = path.split("/")
        if len(parts) < 2 or not parts[1]:
            fail(f"cannot derive repo from path {path!r}")
        repo_dir = parts[1]
        dest = os.path.normpath(os.path.join(manifest_dir, "..", repo_dir))
        if os.path.isdir(dest):
            present += 1
            continue
        repo = str(entry.get("repo") or f"{owner}/{repo_dir}")
        optional = bool(entry.get("optional"))
        if shutil.which("gh"):
            cmd = ["gh", "repo", "clone", repo, dest]
        else:
            cmd = ["git", "clone", f"git@github.com:{repo}.git", dest]
        print(f"cloning {repo} -> {dest}")
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            detail = (r.stderr or r.stdout or "").strip()[:200]
            if optional:
                print(f"warning: could not clone {repo} (optional source): {detail}")
                skipped += 1
                continue
            fail(f"could not clone {repo} for source "
                 f"{entry.get('name')!r}: {detail}")
        cloned += 1

    print(f"clone-deps: {cloned} cloned, {present} present, "
          f"{skipped} skipped (optional)")


if __name__ == "__main__":
    main()
