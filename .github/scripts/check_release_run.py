"""Before the apps of an earlier run are published (build.yml, inputs run_id and tag): that
run, the tag and the package version must belong together. Without this check, a wrong
number published the apps of another version under the tag.

    RUN_ID=51763326993 TAG=v0.2.34 GITHUB_REPOSITORY=owner/name python check_release_run.py

Reads GitHub only (the gh command); exits 1 and says what does not match.
"""
import json
import os
import re
import subprocess
import sys

WORKFLOW = ".github/workflows/build.yml"


def bad_inputs(run_id, tag):
    found = []
    if not re.fullmatch(r"[0-9]+", run_id):
        found.append(f"run_id must be the number of a run, not {run_id!r}")
    if not re.fullmatch(r"v[0-9]+(\.[0-9]+)+[A-Za-z0-9.]*", tag):
        found.append(f"tag must be a version tag such as v0.2.34, not {tag!r}")
    return found


def package_version(source):
    """The version pyfigures/version.py (its text) gives."""
    parts = {name: re.search(rf"^__{name}__\s*=\s*(\d+)", source, re.M) for name in ("MAJOR", "MINOR", "MICRO")}
    release = re.search(r"^__RELEASE__\s*=\s*['\"]([^'\"]*)['\"]", source, re.M)
    if not all(parts.values()):
        return ""
    return ".".join(m.group(1) for m in parts.values()) + (release.group(1) if release else "")


def problems(run, jobs, tag, tag_commit, version):
    """What does not match, one line each ([]: publish)."""
    found = []
    if run.get("path", "").split("@")[0] != WORKFLOW:
        found.append(f"the run is not one of {WORKFLOW} but of {run.get('path')}")
    if run.get("head_sha") != tag_commit:
        found.append(f"the run built commit {run.get('head_sha')}, but {tag} is commit {tag_commit}")
    if version != tag[1:]:
        found.append(f"the package version at {tag} is {version or 'unknown'}")
    builds = [j for j in jobs if j["name"].split(" ")[0] == "build"]
    failed = [j["name"] for j in builds if j.get("conclusion") != "success"]
    if failed:
        found.append("these apps were not built: " + "; ".join(failed))
    elif not builds:
        found.append("the run built no app")
    return found


def _get(path, raw=False):
    accept = "application/vnd.github.raw+json" if raw else "application/vnd.github+json"
    out = subprocess.run(["gh", "api", "-H", f"Accept: {accept}", path], capture_output=True, text=True,
                         encoding="utf-8")
    if out.returncode:
        sys.exit(f"Not published: GitHub has no {path} ({out.stderr.strip()})")
    return out.stdout if raw else json.loads(out.stdout)


def main():
    run_id, tag = os.environ.get("RUN_ID", "").strip(), os.environ.get("TAG", "").strip()
    found = bad_inputs(run_id, tag)
    if not found:
        repo = "repos/" + os.environ["GITHUB_REPOSITORY"]
        found = problems(
            _get(f"{repo}/actions/runs/{run_id}"),
            _get(f"{repo}/actions/runs/{run_id}/jobs?per_page=100")["jobs"],     # of its last attempt
            tag, _get(f"{repo}/commits/refs/tags/{tag}")["sha"],
            package_version(_get(f"{repo}/contents/pyfigures/version.py?ref=refs/tags/{tag}", raw=True)))
    if found:
        sys.exit("Not published:\n  " + "\n  ".join(found))
    print(f"Run {run_id} built {tag}: publishing its apps")


if __name__ == "__main__":
    main()
