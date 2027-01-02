"""Run inside the CI job with only the release artifact in ./release."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path


def cli(*args):
    exe = shutil.which("vercel")
    if not exe:
        raise RuntimeError("Install the Vercel CLI")
    proc = subprocess.run([exe, *args], cwd="release", capture_output=True,
                          text=True, timeout=600)
    if proc.returncode:
        raise RuntimeError(f"Vercel {args[0]} failed with exit code {proc.returncode}")
    return proc.stdout.strip()


def deployment_url(text):
    if text.startswith("{"):
        record = json.loads(text)["deployment"]
        if record.get("readyState") != "READY":
            raise RuntimeError("Build is not ready")
        text = record["url"]
    if not re.fullmatch(r"https://[a-z0-9-]+[.]vercel[.]app", text):
        raise ValueError("Unexpected deployment URL")
    return text


def call(url, path, body=None):
    flags = ["--silent", "--fail", "--max-time", "80"]
    if body is not None:
        flags.extend(["-X", "POST", "-H", "Origin: " + url, "-H",
                      "Content-Type: application/json", "-d", json.dumps(body)])
    return json.loads(cli("curl", path, "--deployment", url, "--token", os.environ["VERCEL_TOKEN"], "--", *flags))


def check(url):
    health = call(url, "/api/health")
    if not health:
        raise RuntimeError("Empty health response")
    body = dict(job="Python SQL", summary="Python", experience="Python", skills="Python")
    score = call(url, "/api/score", body)
    if score != {"score": 50, "found": ["python"], "missing": ["sql"]}:
        raise RuntimeError("Unexpected scoring result")


def main():
    for key in ("VERCEL_PROJECT_ID", "VERCEL_ORG_ID", "VERCEL_TOKEN"):
        if not os.environ.get(key):
            raise RuntimeError(f"Missing {key}")
    if not Path("release/main.py").is_file():
        raise RuntimeError("Incomplete release")
    auth = ["--yes", "--token", os.environ["VERCEL_TOKEN"]]
    preview = deployment_url(cli("deploy", *auth))
    check(preview)
    if os.getenv("PROMOTE") != "true":
        print("Verified preview", preview)
        return
    candidate = deployment_url(cli("deploy", "--prod", "--skip-domain", *auth))
    if not call(candidate, "/api/health"):
        raise RuntimeError("Staged production failed")
    cli("promote", candidate, *auth)
    print("Promoted", candidate)


if __name__ == "__main__":
    main()
