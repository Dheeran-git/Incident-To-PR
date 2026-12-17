#!/usr/bin/env python3
"""One real repair on the kind lab, driven end to end (docs/PLAN.md, M1 task 4).

    uv run python scripts/tasks.py smoke -- --name smoke-1

The script plays the people around the application, never the application itself:

1. the engineer who ships a bad change: commits `replicas: 0` for a service to the fork;
2. the reviewer: approves the proposal the application produced and asks it to open the PR;
3. the maintainer: merges that PR on GitHub with `gh` (the application never merges).

Detection, diagnosis, the patch, the policy verdict and verification are the application's own
work. The whole incident, with timings, is saved under `docs/evidence/M1/<name>.json` whether
the run succeeds or not. Needs the API from `tasks.py dev` and a lab at baseline (`tasks.py reset`).
"""
from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import time
from datetime import UTC, datetime

import httpx
from reset import ROOT, env_file

REVIEWER = "harness"
FAILED = {"escalated", "policy_denied", "failed", "rejected"}


def inject_scale_to_zero(github: httpx.Client, repository: str, branch: str, service: str) -> str:
    """Commit `replicas: 0` for the service's Deployment. Returns the fault commit."""
    path = f"/repos/{repository}/contents/deploy/online-boutique/{service}.yaml"
    current = github.get(path, params={"ref": branch}).raise_for_status().json()
    manifest = base64.b64decode(current["content"]).decode()
    if "replicas: 1" not in manifest:
        raise SystemExit(f"{service}.yaml does not say 'replicas: 1'; reset the lab first")
    faulty = manifest.replace("replicas: 1", "replicas: 0", 1)
    result = github.put(path, json={"message": f"{service}: scale down during maintenance", "branch": branch,
                                    "sha": current["sha"], "content": base64.b64encode(faulty.encode()).decode()})
    return result.raise_for_status().json()["commit"]["sha"]


class Run:
    """The record of one run: marks with seconds since the fault commit, and the final incident."""

    def __init__(self, api: httpx.Client, service: str) -> None:
        self.api, self.service = api, service
        self.started = time.monotonic()
        self.started_at = datetime.now(UTC).isoformat()
        self.marks: dict[str, float] = {}

    def mark(self, name: str) -> None:
        self.marks[name] = round(time.monotonic() - self.started, 1)
        print(f"{self.marks[name]:7.1f} s  {name}", flush=True)

    def incident(self, incident_id: str) -> dict:
        return self.api.get(f"/api/v1/incidents/{incident_id}").raise_for_status().json()

    def wait(self, incident_id: str, wanted: set[str], timeout: int, poke: str | None = None) -> dict:
        """Poll until the incident reaches a wanted status; stop early on a failed one."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if poke:
                self.api.post(f"/api/v1/incidents/{incident_id}/{poke}")
            incident = self.incident(incident_id)
            if incident["status"] in wanted | FAILED:
                return incident
            time.sleep(15)
        return self.incident(incident_id)

    def detect(self, timeout: int) -> str:
        """Wait for the monitor to open an incident for the service after the fault commit."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for incident in self.api.get("/api/v1/incidents").raise_for_status().json():
                if incident["service"] == self.service and incident["created_at"] > self.started_at:
                    return incident["id"]
            time.sleep(5)
        raise SystemExit(f"The monitor opened no incident for {self.service} within {timeout} s")


def ci_passed(repository: str, number: int) -> bool:
    """Wait, as a maintainer would, for the pull request's checks. False when none run or one fails."""
    checks = ["gh", "pr", "checks", str(number), "--repo", repository]
    for _ in range(24):
        if "no checks reported" not in subprocess.run(checks, capture_output=True, text=True, check=False).stderr:
            return subprocess.run([*checks, "--watch", "--fail-fast"], check=False).returncode == 0
        time.sleep(5)
    return False


def repair(run: Run, repository: str, window_minutes: int) -> dict:
    """Drive one incident from detection to its final status. Returns the incident."""
    incident_id = run.detect(600)
    run.mark("detected")
    if run.incident(incident_id)["status"] == "open":
        run.api.post(f"/api/v1/incidents/{incident_id}/analyze").raise_for_status()
    incident = run.wait(incident_id, {"awaiting_review"}, 300)
    run.mark(f"analysis finished: {incident['status']}")
    if incident["status"] != "awaiting_review":
        return incident
    review = {"decision": "approve_pr", "reviewer": REVIEWER, "comment": "M1 smoke run"}
    run.api.post(f"/api/v1/incidents/{incident_id}/review", json=review).raise_for_status()
    number = run.api.post(f"/api/v1/incidents/{incident_id}/open-pr").raise_for_status().json()["pull_request"]["number"]
    run.mark(f"pull request #{number} opened by the application")
    if not ci_passed(repository, number):
        run.mark("the pull request's CI did not pass; not merged")
        return run.incident(incident_id)
    run.mark("CI passed on the pull request")
    subprocess.run(["gh", "pr", "merge", str(number), "--repo", repository, "--merge"], check=True)
    run.mark("pull request merged by the harness")
    incident = run.wait(incident_id, {"deployed_verifying"}, 600, poke="refresh")
    run.mark(f"after merge: {incident['status']}")
    if incident["status"] != "deployed_verifying":
        return incident
    incident = run.wait(incident_id, {"verified"}, (window_minutes + 5) * 60, poke="verify")
    run.mark(f"final: {incident['status']}")
    return incident


def main() -> int:
    parser = argparse.ArgumentParser(description="One real repair on the kind lab.")
    parser.add_argument("--name", default="smoke", help="evidence file name, without extension")
    parser.add_argument("--service", default="currencyservice")
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    options = parser.parse_args()
    settings = env_file()
    repository, branch = settings["GITHUB_GITOPS_REPOSITORY"], settings.get("GITHUB_BASE_BRANCH", "main")
    headers = {"Authorization": f"Bearer {settings['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"}
    with httpx.Client(base_url=options.api, timeout=60, headers={"Connection": "close"}) as api:
        configuration = api.get("/api/v1/configuration").raise_for_status().json()
        run = Run(api, options.service)
        with httpx.Client(base_url="https://api.github.com", headers=headers, timeout=30) as github:
            fault = inject_scale_to_zero(github, repository, branch, options.service)
        print(f"Fault commit {fault[:7]} on {repository}@{branch}", flush=True)
        incident = repair(run, repository, int(configuration.get("verification_window_minutes", 15)))
    record = {"run": options.name, "service": options.service, "fault_commit": fault, "started_at": run.started_at,
              "model": configuration.get("model"), "seconds_since_fault": run.marks,
              "real": {"cluster": "kind", "gitops": "Argo CD", "github": repository, "model": True},
              "final_status": incident["status"], "incident": incident}
    target = ROOT / "docs" / "evidence" / "M1" / f"{options.name}.json"
    target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {target.relative_to(ROOT)}: {incident['status']}")
    return 0 if incident["status"] == "verified" else 1


if __name__ == "__main__":
    sys.exit(main())
