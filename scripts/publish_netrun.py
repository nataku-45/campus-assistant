"""Publish the private archive through Netrun's user API without changing the tariff."""

import argparse
import os
from pathlib import Path
import re
import time
from urllib.parse import urlparse

import httpx

API = "https://api.netrun.io/v1"
ROOT = Path(__file__).resolve().parents[1]


def deploy(client, args, key):
    def call(method, path, **kwargs):
        response = client.request(method, API + path, **kwargs)
        if not response.is_success:
            raise ValueError(f"Netrun {method} {path}: HTTP {response.status_code}")
        return response.json()

    token = call("POST", "/api-keys/exchange", headers={"Authorization": f"Bearer {key}"})
    client.headers["Authorization"] = "Bearer " + token["access_token"]
    tariff = call("GET", "/billing/tariff")["slug"]
    projects = call("GET", "/projects")
    if args.check:
        print(f"Netrun access OK; plan: {tariff}; projects: {len(projects)}")
        return
    if tariff != "free":
        raise ValueError(f"Not creating a project on non-Free plan: {tariff}")

    existing = next((p for p in projects if p["name"] == args.name or p["slug"] == args.name), None)
    if existing is not None:
        project_id = existing["id"]
        print(f"Project {project_id} already exists; checking only", flush=True)
    else:
        if projects:
            raise ValueError("Free slot already in use; no other project will be changed")
        if not call("POST", "/projects/check-name", json={"name": args.name})["available"]:
            raise ValueError("Project name unavailable; select another with --name")
        with args.archive.open("rb") as archive:
            preflight = call("POST", "/projects/preflight", data={"source_kind": "archive"},
                             files={"files": ("project.zip", archive, "application/zip")})
        required = set(preflight.get("missing_env_files", [])) - set(preflight.get("optional_env_files", []))
        if required:
            raise ValueError(f"Preflight requires configuration files: {', '.join(sorted(required))}")
        fields = {"name": args.name, "source_kind": "archive", "preflight_id": preflight["preflight_id"]}
        project_id = call("POST", "/projects", files={k: (None, v) for k, v in fields.items()})["id"]
        print(f"Created Netrun project {project_id}; waiting for build", flush=True)

    deadline = time.monotonic() + args.wait
    requested_link = False
    while time.monotonic() < deadline:
        project = call("GET", f"/projects/{project_id}")
        status = project["status"]
        url = project.get("host_url")
        if status in {"failed", "blocked"} or project.get("is_blocked"):
            raise ValueError(f"Project {project_id} state {status}; see https://netrun.io/projects")
        if status in {"running", "sleeping"} and url:
            break
        if status in {"running", "stopped", "sleeping"} and not url and not requested_link:
            call("PUT", f"/projects/{project_id}/app-kind", json={"app_kind": "web"})
            requested_link = True
        time.sleep(4)
    else:
        raise ValueError(f"Project {project_id} has not published a URL yet (status {status})")

    parsed = urlparse(url)
    if parsed.scheme != "https" or not (parsed.hostname or "").endswith(".netrun.io"):
        raise ValueError(f"Project {project_id} returned an unexpected public host")
    with httpx.Client(trust_env=False, timeout=25.0) as public:
        health = public.get(url.rstrip("/") + "/api/health")
        health.raise_for_status()
        data = health.json()
        if data.get("status") != "ok" or data.get("database") != "ok":
            raise ValueError(f"Project {project_id}: database health check failed")
        calendar = public.get(url.rstrip("/") + "/calendar?group=261-338")
        calendar.raise_for_status()
        asset = re.search(r'src="(/assets/[^" ]+\.js)"', calendar.text)
        if not asset:
            raise ValueError(f"Project {project_id}: frontend asset missing")
        public.get(url.rstrip("/") + asset[1]).raise_for_status()
        if public.get(url.rstrip("/") + "/api/admin/me").status_code != 401:
            raise ValueError(f"Project {project_id}: anonymous admin check did not return 401")
    print(f"Verified Netrun project {project_id}: {calendar.url}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default="vneuchebkamp")
    parser.add_argument("--archive", type=Path, default=ROOT / "logs" / "campus-assistant-netrun.private.zip")
    parser.add_argument("--check", action="store_true", help="Check account without uploading anything")
    parser.add_argument("--wait", type=int, default=360)
    args = parser.parse_args()
    if args.wait < 10 or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", args.name):
        parser.error("Invalid --name or --wait (must be at least 10 seconds)")
    key = os.environ.get("NETRUN_API_KEY", "").strip()
    if not key.startswith("nru_"):
        parser.exit(2, "NETRUN_API_KEY is missing or not a Netrun access key\n")
    try:
        with httpx.Client(trust_env=False, timeout=45.0, headers={"X-Netrun-Client": "campus-assistant"}) as client:
            deploy(client, args, key)
    except (OSError, httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Publication not verified: {exc}\n")
