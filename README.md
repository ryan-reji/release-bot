# Release Bot

Release Bot watches configured YouTube channels and announces new uploads in Discord and/or Telegram.
An LLM writes each announcement in your studio's voice, with a plain-text fallback if AI is unavailable.

![Release Bot demo](docs/demo.gif)

## How it works

```text
GitHub Actions (every 15 minutes / manual run)
                  |
                  v
       YouTube public channel RSS
                  |
                  v
     Parse -> age filter -> Shorts check
                  |
                  v
        JSON state / deduplication
                  |
                  v
       LLM announcement (fallback)
                  |
          +-------+-------+
          |               |
          v               v
       Discord         Telegram
          |               |
          +-------+-------+
                  |
                  v
      Update state.json and git push
```

## 5-minute setup

1. **Fork this repository** to your GitHub account. Keep it public only if you are comfortable with the source being public; secrets remain in GitHub Actions Secrets.
2. **Add repository secrets** under Settings → Secrets and variables → Actions:
   - `DISCORD_WEBHOOK_URL` (if using Discord)
   - `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` (if using Telegram)
   - `OPENAI_API_KEY` or `GEMINI_API_KEY`, matching `ai.provider` in `config.yaml`
3. **Edit `config.yaml`**: replace `YOUR_YOUTUBE_CHANNEL_ID`, choose destinations, set the studio voice and hashtags. Remove any destination you do not use.
4. **Seed the state**: in the repository, open Actions → Release Bot → Run workflow, set the `seed` input to `true`, and run it once. This records current uploads without announcing them. For local setup, run `python src/main.py --seed` and commit `state.json`.
5. **Enable Actions** if GitHub prompts you to, then run the workflow manually once. The scheduled run checks every 15 minutes.

> Important: the default `config.yaml` is a placeholder. Replace the channel ID and configure at least one working notifier before expecting announcements.

## Finding a YouTube channel ID

Open the channel's YouTube page and inspect its About/share details or page source for an ID beginning with `UC`. A channel ID is not the same as a handle such as `@studio`. The RSS URL format is:

```text
https://www.youtube.com/feeds/videos.xml?channel_id=UCxxxxxxxxxxxxxxxxxxxxxx
```

You can also use a reputable channel-ID lookup tool, then verify the resulting RSS URL returns that channel's uploads.

## Creating a Discord webhook

In your Discord server, open the target text channel → Edit Channel → Integrations → Webhooks → New Webhook. Copy the webhook URL and save it as the GitHub secret `DISCORD_WEBHOOK_URL`. Treat the URL like a password.

## Creating a Telegram bot

1. Open Telegram and message **@BotFather**.
2. Run `/newbot`, follow the prompts, and copy the bot token into `TELEGRAM_BOT_TOKEN`.
3. Add the bot to the destination group/channel (grant permission to post). For a channel, make it an administrator with posting permission.
4. Set `TELEGRAM_CHAT_ID` to the destination chat ID. For a group it is commonly a negative number; verify it rather than guessing. The bot must have access to the chat.

## Configuration reference

| Key | Meaning | Default |
|---|---|---|
| `channels` | YouTube channels to watch | required |
| `channels[].name` | Display name used in announcements | required |
| `channels[].channel_id` | YouTube channel ID (`UC...`) | required |
| `channels[].notify` | `discord`, `telegram`, or both | `[]` |
| `channels[].post_shorts` | Whether Shorts are announced | `false` |
| `voice` | Studio tone, style rules, examples, banned phrases | generic voice |
| `max_age_hours` | Ignore older uploads | `48` |
| `ai.provider` | `openai` or `gemini` | `openai` |
| `ai.model` | Provider model name | `gpt-4o-mini` |
| `ai.max_tokens` | Maximum generation tokens | `120` |
| `ai.temperature` | Generation temperature | `0.7` |
| `hashtags` | Default hashtags appended when model omits them | `[]` |
| `brand_color` | Discord embed color as decimal integer | `5814783` |

State is stored in `state.json`, grouped by channel ID and video ID. Each video record tracks successful destinations, so a destination that already received a post is not sent a duplicate if another destination failed. The most recent 200 video IDs per channel are retained.

## Running locally

Requires Python 3.14.

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` and export the values in your shell (the app intentionally does not load `.env` automatically):

```bash
# PowerShell example
$env:DISCORD_WEBHOOK_URL="https://discord.com/api/webhooks/..."
$env:OPENAI_API_KEY="..."
python src/main.py --dry-run --verbose
```

Run tests:

```bash
PYTHONPATH=src pytest -q
```

### CLI options

```bash
python src/main.py --dry-run       # preview; no notifications or state writes
python src/main.py --seed          # mark current feed entries as seen
python src/main.py --force VIDEO_ID # force one matching feed entry through age/state/Shorts filters
python src/main.py --test-notify   # test each configured destination
python src/main.py --verbose       # debug logging
```

`--force` only works for a video currently present in the channel RSS feed. It bypasses age, seen, and Shorts filters and deliberately sends to every configured destination, even if that video was previously delivered; use it carefully to avoid intentional duplicates.

### Don't want to touch code? Use the setup wizard
cd setup-wizard
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run setup_wizard.py

## Operational notes and limitations

- YouTube RSS can lag an upload by a few minutes.
- GitHub Actions cron schedules are not exact; GitHub may delay scheduled runs during load.
- GitHub disables scheduled workflows in repositories with no activity for 60 days. The workflow's state commits help keep repository activity present, but do not guarantee scheduled-workflow availability; manually run or otherwise maintain the repository if scheduling is paused.
- YouTube may rate-limit or change RSS/Shorts behavior. Shorts detection is best-effort; if its check fails, the video is treated as a normal upload.
- The first run should be seeded to avoid announcing existing uploads. `max_age_hours` is an additional guard, not a substitute for seeding.
- GitHub-hosted runners are ephemeral. The committed JSON file is the persistence layer; keep the workflow's `contents: write` permission enabled.
- A notifier can accept a message while the runner loses its connection before recording success. In that rare ambiguous case, a retry may duplicate the announcement; exactly-once delivery cannot be guaranteed by webhook APIs without destination-side idempotency.
- Do not print or commit secrets. GitHub Actions masks configured secrets in logs, but avoid adding credentials to config files or command-line arguments.

## What I'd add next

- A `/docs` static status page showing the last run and latest announcements.
- Per-channel voice overrides and hashtag sets.
- Premiere and live-stream detection.
- A configurable retry queue/dead-letter report for persistent destination failures.
- Integration tests against disposable Discord/Telegram destinations.
