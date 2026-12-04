# Release Bot Setup Wizard

A beginner-friendly Streamlit app that creates a personal copy of the Release Bot GitHub template.
It validates YouTube, Discord/Telegram, AI and GitHub details, then deploys the bot to the user's GitHub account.

## Quickstart

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run setup_wizard.py
```

Open the local address Streamlit prints (usually http://localhost:8501) and follow the six steps.

## Screenshots

- [Screenshot placeholder — Channel step]
- [Screenshot placeholder — Brand voice preview]
- [Screenshot placeholder — Deployment success]

## What it does

```text
YouTube channel + destinations + AI + brand voice + GitHub token
                              |
                              v
                    Streamlit Setup Wizard
                              |
             validate each integration and input
                              |
                              v
                   GitHub REST API deployment
                 /          |             \
           generate repo  config.yaml   encrypted secrets
                 \          |             /
                              v
                    GitHub Actions workflow
                      (seed=true first run)
                              |
                              v
                  Bot checks every 15 minutes
```

## Before you start

The GitHub template must be available at `YOUR_USERNAME/release-bot` and must be marked as a **Template repository** in GitHub Settings → General. Update `TEMPLATE_OWNER` in `wizard/github_deploy.py` to the real template owner's GitHub username before distributing this wizard.

The template workflow must support `workflow_dispatch` with a boolean `seed` input. The bot should read the Actions secrets named `DISCORD_WEBHOOK_URL`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `OPENAI_API_KEY` and `GEMINI_API_KEY`.

## How credentials are handled

- Secret inputs use password fields.
- The wizard does not write credentials to files or use Streamlit caching.
- Credentials are held temporarily in the Streamlit session while the wizard is open.
- GitHub secrets are encrypted client-side using the repository Actions public key and PyNaCl SealedBox before upload.
- The GitHub personal access token is used for API calls and removed from session state after successful deployment.
- The bot's actual credentials are stored only as GitHub Actions encrypted secrets.
- Do not run this app on a shared or untrusted computer. Close the browser session when finished.

## GitHub token

Create a classic personal access token at https://github.com/settings/tokens/new. Select the `repo` and `workflow` scopes. A short expiry (such as seven days) is recommended. You can revoke the token after deployment.

## Troubleshooting

### GitHub says the token is missing scopes
Create a new classic token and tick both `repo` and `workflow`. Fine-grained tokens are not supported by this first version because scope discovery uses `X-OAuth-Scopes`.

### Discord test fails
Make sure you copied the full webhook URL and that the webhook has not been deleted. You need permission to manage webhooks in the server.

### Telegram cannot find a chat
Add the bot to the target group or channel as an administrator, send a message after adding it, then choose Find my chat ID. Telegram may not return old updates if another client has already consumed them.

### GitHub says the template cannot be found
Confirm the template repository exists, is public or accessible to the token, and is marked as a Template repository. Set `TEMPLATE_OWNER` in `wizard/github_deploy.py` correctly.

### Deployment times out while waiting for Actions
Open the new repository's Actions tab. GitHub may need a little time to provision a newly generated repository. You can retry deployment; repository creation and config updates are designed to be repeatable.

### No videos are announced after setup
The first run uses `seed=true`, which marks existing uploads as seen. Upload a new video or wait for the next upload. RSS updates and GitHub's cron schedule can both be delayed.

## Run tests

```bash
pytest -q
```

## Important limitations

- The wizard runs locally; it does not host or run the bot.
- GitHub Actions runs the bot after deployment.
- YouTube RSS can lag by a few minutes, and GitHub scheduled workflows are not exact timers.
- The current workflow template must expose `workflow_dispatch` and the `seed` input.
- The wizard uses classic GitHub token scope discovery; GitHub OAuth device-flow login is not included yet.
- A “test announcement now” requires the bot workflow to explicitly support a `test_notify` or `force` input. The standard template may only support seeding, so use the Actions page for manual workflow runs unless that input is added. The wizard asks for a fresh GitHub token for this optional action because the deployment token is cleared after setup.

## What I'd add next

- GitHub OAuth device-flow login instead of pasting a token.
- Packaged Windows `.exe` and macOS `.app`.
- Multi-studio dashboard for managing multiple bot repositories.
- Better workflow run diagnostics and optional test-notify support in the bot template.
- Per-channel brand voice overrides and richer onboarding screenshots.
