#!/usr/bin/env python3
"""Clone external source repositories into a fresh temporary directory.

`make sync` must always build from the latest content, so this tool no
longer reuses (or skips) sibling checkouts: every run wipes and re-clones
each external source (`../<repo>/...`) into a temporary deps directory,
checks out `main`, and fast-forwards so the content is current. Existing
sibling checkouts are never read or modified.

- Repo reference: a per-source `repo: owner/name` field wins; otherwise
  `<owner>/<dir>` with owner `lindblombr` (override via LAB4T_GH_OWNER).
- Cloning uses `gh repo clone` when gh is available, else `git clone`
  (ssh). `git` is required to check out main and fast-forward.
- A resolved manifest (JSON) is written with each external source's `path`
  pointing into the temp clones; `sync.py` consumes it, so the full original
  manifest (including `site:` metadata) is preserved.
- `optional: true` sources that fail to clone are warned and skipped
  (sync.py then warns and skips the missing path per LW-3); required
  sources are hard errors.

Usage: python3 scripts/clone_deps.py [sources.yaml] [--resolved PATH]
       [--deps-dir DIR]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sync import load_manifest  # stdlib YAML-subset parser, house style


def fail(msg: str) -> None:
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], capture_output=True, text=True)


def ensure_main_latest(dest: str) -> None:
    """Check out main and fast-forward. A fresh clone is already current,
    so failures here are warnings, not hard errors."""
    r = git("-C", dest, "checkout", "main")
    if r.returncode != 0:
        print(f"warning: {dest}: no 'main' branch; staying on the cloned "
              f"default branch (fresh clone is current)")
        return
    r = git("-C", dest, "pull", "--ff-only", "origin", "main")
    if r.returncode != 0:
        detail = (r.stderr or r.stdout or "").strip()[:200]
        print(f"warning: {dest}: git pull --ff-only origin main failed: {detail}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest", nargs="?", default="sources.yaml")
    ap.add_argument("--resolved", default=None,
                    help="where to write the resolved JSON manifest")
    ap.add_argument("--deps-dir", default=None,
                    help="temporary clone directory (default: "
                         "$TMPDIR/lab4t-web-deps or LAB4T_DEPS_DIR)")
    args = ap.parse_args()

    manifest_path = args.manifest
    manifest_dir = os.path.dirname(os.path.abspath(manifest_path))
    data = load_manifest(manifest_path) or {}
    owner = os.environ.get("LAB4T_GH_OWNER", "lindblombr")

    if not shutil.which("git"):
        fail("git not found; required to clone and check out main/latest")
    use_gh = bool(shutil.which("gh"))

    deps_dir = args.deps_dir or os.environ.get("LAB4T_DEPS_DIR") or os.path.join(
        tempfile.gettempdir(), "lab4t-web-deps")
    resolved_path = args.resolved or os.path.join(
        manifest_dir, "build", "sources.resolved.json")
    if not os.path.isabs(resolved_path):
        resolved_path = os.path.join(manifest_dir, resolved_path)

    # Fresh temp clones every run: wipe our own deps dir, never touch
    # existing sibling checkouts.
    if os.path.isdir(deps_dir):
        shutil.rmtree(deps_dir)
    os.makedirs(deps_dir)

    cloned = skipped = 0
    resolved_sources = []
    for entry in data.get("sources", []) or []:
        entry = dict(entry)
        path = str(entry.get("path", ""))
        if path.startswith(".."):
            parts = path.split("/")
            if len(parts) < 2 or not parts[1]:
                fail(f"cannot derive repo from path {path!r}")
            repo_dir = parts[1]
            subpath = "/".join(parts[2:])
            repo = str(entry.get("repo") or f"{owner}/{repo_dir}")
            dest = os.path.join(deps_dir, repo_dir)
            optional = bool(entry.get("optional"))
            if not os.path.isdir(dest):  # clone once per repo
                if use_gh:
                    cmd = ["gh", "repo", "clone", repo, dest]
                else:
                    cmd = ["git", "clone", f"git@github.com:{repo}.git", dest]
                print(f"cloning {repo} -> {dest}")
                r = subprocess.run(cmd, capture_output=True, text=True)
                if r.returncode != 0:
                    detail = (r.stderr or r.stdout or "").strip()[:200]
                    if optional:
                        print(f"warning: could not clone {repo} (optional "
                              f"source): {detail}")
                        skipped += 1
                        entry["path"] = (os.path.join(dest, subpath)
                                         if subpath else dest)
                        resolved_sources.append(entry)
                        continue
                    fail(f"could not clone {repo} for source "
                         f"{entry.get('name')!r}: {detail}")
                ensure_main_latest(dest)
                cloned += 1
            entry["path"] = os.path.join(dest, subpath) if subpath else dest
        resolved_sources.append(entry)

    resolved = dict(data)
    resolved["sources"] = resolved_sources
    os.makedirs(os.path.dirname(resolved_path), exist_ok=True)
    with open(resolved_path, "w") as f:
        json.dump(resolved, f, indent=2)
    print(f"clone-deps: {cloned} cloned into {deps_dir}, "
          f"{skipped} skipped (optional); resolved manifest: {resolved_path}")


if __name__ == "__main__":
    main()
