"""GitHub template deployment, config commit and encrypted Actions secrets."""
from __future__ import annotations

import base64
import time
from typing import Any

import requests
import yaml
from nacl.public import PublicKey, SealedBox

API = "https://api.github.com"
TEMPLATE_OWNER = "ryan-reji"
TEMPLATE_REPO = "release-bot"
TIMEOUT = 20


class GitHubError(Exception):
    """A safe, user-facing GitHub operation error."""


def friendly_github_error(status: int, message: str = "") -> str:
    """Map common GitHub HTTP statuses to actionable plain-English messages."""
    if status == 401:
        return "GitHub didn't accept that token. Create a new token and paste it again."
    if status == 403:
        return "GitHub blocked this action. Check that your token has repo and workflow scopes, and that you haven't hit a rate limit."
    if status == 404:
        return "GitHub couldn't find the template or repository. Make sure the template repository exists and is marked as a template."
    if status == 422:
        return "That repository name is already taken, or GitHub couldn't generate the repository. Choose another name."
    if status == 429:
        return "GitHub is rate-limiting requests. Wait a minute and retry."
    return "GitHub couldn't complete that step. Please retry. " + (message[:160] if message else "")


class GitHubClient:
    """Small GitHub REST client. Never logs authorization headers or response bodies."""

    def __init__(self, token: str, session: requests.Session | None = None):
        self.token = token
        self.session = session or requests.Session()
        self.session.headers.update({
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        })

    def request(self, method: str, path: str, **kwargs: Any) -> requests.Response:
        """Call GitHub with a timeout and safe error mapping."""
        try:
            response = self.session.request(method, API + path, timeout=TIMEOUT, **kwargs)
        except requests.RequestException as exc:
            raise GitHubError("Couldn't connect to GitHub. Check your internet connection and retry.") from exc
        if response.status_code >= 400:
            raise GitHubError(friendly_github_error(response.status_code))
        return response

    def user_and_scopes(self) -> tuple[dict[str, Any], set[str]]:
        """Return authenticated user and token scopes."""
        response = self.request("GET", "/user")
        scopes = set(response.headers.get("X-OAuth-Scopes", "").replace(" ", "").split(","))
        return response.json(), scopes

    def repo_exists(self, owner: str, repo: str) -> bool:
        """Check whether the target repository already exists."""
        response = self.session.get(f"{API}/repos/{owner}/{repo}", headers=self.session.headers, timeout=TIMEOUT)
        if response.status_code == 404:
            return False
        if response.status_code >= 400:
            raise GitHubError(friendly_github_error(response.status_code))
        return True

    def generate_repo(self, owner: str, name: str, private: bool) -> dict[str, Any]:
        """Generate a repository from the configured template."""
        response = self.request("POST", f"/repos/{TEMPLATE_OWNER}/{TEMPLATE_REPO}/generate",
                                json={"owner": owner, "name": name, "private": private,
                                      "include_all_branches": False})
        return response.json()

    def wait_for_repo(self, owner: str, repo: str, timeout: int = 120) -> None:
        """Poll until the generated repository contents are readable."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            response = self.session.get(f"{API}/repos/{owner}/{repo}/contents",
                                        headers=self.session.headers, timeout=TIMEOUT)
            if response.ok:
                return
            if response.status_code not in (404, 409, 502, 503):
                raise GitHubError(friendly_github_error(response.status_code))
            time.sleep(3)
        raise GitHubError("The new repository is taking too long to appear. Retry deployment.")

    def put_config(self, owner: str, repo: str, config_text: str) -> None:
        """Create or update config.yaml in the destination repository."""
        path = f"/repos/{owner}/{repo}/contents/config.yaml"
        existing = self.session.get(API + path, headers=self.session.headers, timeout=TIMEOUT)
        body: dict[str, Any] = {
            "message": "chore: configure Release Bot",
            "content": base64.b64encode(config_text.encode()).decode(),
        }
        if existing.ok:
            body["sha"] = existing.json()["sha"]
        elif existing.status_code != 404:
            raise GitHubError(friendly_github_error(existing.status_code))
        self.request("PUT", path, json=body)

    def put_secret(self, owner: str, repo: str, name: str, value: str) -> None:
        """Encrypt a secret with the repository public key and upload it."""
        public = self.request("GET", f"/repos/{owner}/{repo}/actions/secrets/public-key").json()
        encrypted = encrypt_secret(public["key"], value)
        self.request("PUT", f"/repos/{owner}/{repo}/actions/secrets/{name}",
                     json={"encrypted_value": encrypted, "key_id": public["key_id"]})

    def enable_actions(self, owner: str, repo: str) -> None:
        """Enable GitHub Actions for the destination repository."""
        self.request("PUT", f"/repos/{owner}/{repo}/actions/permissions", json={"enabled": True})

    def dispatch_seed(self, owner: str, repo: str, workflow: str = "release-bot.yml") -> None:
        """Trigger the bot's workflow_dispatch with seed=true."""
        self.request("POST", f"/repos/{owner}/{repo}/actions/workflows/{workflow}/dispatches",
                     json={"ref": "main", "inputs": {"seed": "true"}})

    def latest_run(self, owner: str, repo: str, workflow: str = "release-bot.yml") -> dict[str, Any] | None:
        """Read the latest run for the Release Bot workflow."""
        data = self.request("GET", f"/repos/{owner}/{repo}/actions/workflows/{workflow}/runs",
                            params={"per_page": 1}).json()
        runs = data.get("workflow_runs", [])
        return runs[0] if runs else None

    def wait_for_run(self, owner: str, repo: str, after_run_id: int | None = None,
                     timeout: int = 240) -> dict[str, Any]:
        """Wait for the run created by this deployment, not an older successful run."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            run = self.latest_run(owner, repo)
            if run and (after_run_id is None or run.get("id") != after_run_id):
                if run.get("status") == "completed":
                    if run.get("conclusion") != "success":
                        jobs = self.request("GET", f"/repos/{owner}/{repo}/actions/runs/{run['id']}/jobs").json()
                        failed = []
                        for job in jobs.get("jobs", []):
                            for step in job.get("steps", []):
                                if step.get("conclusion") == "failure":
                                    failed.append(f"{job.get('name', 'Job')}: {step.get('name', 'Failed step')}")
                        detail = "; ".join(failed[:3])
                        raise GitHubError("The setup run failed" + (f" at {detail}." if detail else ".") +
                                          " Open Actions for the full log.")
                    return run
            time.sleep(5)
        raise GitHubError("The setup run is still taking time. Open Actions to check its progress.")

    def ensure_workflow_active(self, owner: str, repo: str) -> None:
        """Confirm the expected workflow exists and is active."""
        data = self.request("GET", f"/repos/{owner}/{repo}/actions/workflows/release-bot.yml").json()
        if data.get("state") != "active":
            raise GitHubError("The Release Bot workflow exists but is disabled. Enable it in the repository Actions tab.")

    def workflow_test_input(self, owner: str, repo: str) -> str | None:
        """Return a supported test input name, if the workflow declares one."""
        response = self.request("GET", f"/repos/{owner}/{repo}/contents/.github/workflows/release-bot.yml")
        raw = base64.b64decode(response.json()["content"]).decode(errors="replace")
        if "test_notify:" in raw:
            return "test_notify"
        if "force_video_id:" in raw:
            return "force_video_id"
        if "force:" in raw:
            return "force"
        return None

    def dispatch_test(self, owner: str, repo: str, input_name: str, value: str = "true") -> None:
        """Trigger a workflow test only when the workflow explicitly supports its input."""
        self.request("POST", f"/repos/{owner}/{repo}/actions/workflows/release-bot.yml/dispatches",
                     json={"ref": "main", "inputs": {input_name: value}})


def encrypt_secret(public_key_b64: str, secret: str) -> str:
    """Return a GitHub-compatible base64 sealed-box ciphertext."""
    public_key = PublicKey(base64.b64decode(public_key_b64))
    encrypted = SealedBox(public_key).encrypt(secret.encode("utf-8"))
    return base64.b64encode(encrypted).decode("ascii")


def build_config(channels: list[dict[str, Any]], voice: str, hashtags: list[str],
                 provider: str, model: str, skip_ai: bool = False,
                 banned_words: str = "") -> str:
    """Build the bot's config.yaml from validated wizard selections."""
    config: dict[str, Any] = {
        "channels": channels,
        "voice": voice,
        "max_age_hours": 48,
        "ai": {"provider": "none" if skip_ai else provider.lower(),
               "model": model, "max_tokens": 120, "temperature": 0.7},
        "hashtags": hashtags,
        "banned_phrases": [x.strip() for x in banned_words.split(",") if x.strip()],
    }
    return yaml.safe_dump(config, sort_keys=False, allow_unicode=True)


def deploy(client: GitHubClient, owner: str, repo: str, private: bool,
           config_text: str, secrets: dict[str, str],
           progress: Any = None) -> dict[str, str]:
    """Run the idempotent deployment sequence and return repository URLs."""
    def mark(message: str) -> None:
        if progress:
            progress(message)
    mark("Creating your repository from the template…")
    if not client.repo_exists(owner, repo):
        client.generate_repo(owner, repo, private)
    mark("Waiting for GitHub to prepare your repository…")
    client.wait_for_repo(owner, repo)
    mark("Adding your bot configuration…")
    client.put_config(owner, repo, config_text)
    mark("Saving credentials in GitHub encrypted secrets…")
    for name, value in secrets.items():
        if value:
            client.put_secret(owner, repo, name, value)
    mark("Enabling GitHub Actions…")
    client.enable_actions(owner, repo)
    mark("Checking that the Release Bot workflow is active…")
    client.ensure_workflow_active(owner, repo)
    previous = client.latest_run(owner, repo)
    previous_id = previous.get("id") if previous else None
    mark("Starting the first setup run…")
    client.dispatch_seed(owner, repo)
    mark("Waiting for the setup run to finish…")
    client.wait_for_run(owner, repo, after_run_id=previous_id)
    return {
        "repo": f"https://github.com/{owner}/{repo}",
        "actions": f"https://github.com/{owner}/{repo}/actions",
    }
