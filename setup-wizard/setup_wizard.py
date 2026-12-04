"""Streamlit Setup Wizard for deploying a personal Release Bot."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
from wizard.help_text import FIELD_HELP, HELP, PRESETS
from wizard.youtube_lookup import resolve_channel_id, fetch_channel_feed, YouTubeLookupError
from wizard.validators import (
    ValidationError, test_discord_webhook, send_discord_test,
    telegram_get_me, telegram_updates, telegram_send_test, test_llm,
    OPENAI_MODELS, GEMINI_MODELS,
)
from wizard.github_deploy import (
    GitHubClient, GitHubError, build_config, deploy, TEMPLATE_OWNER, TEMPLATE_REPO,
)

st.set_page_config(page_title="Release Bot Setup", page_icon="🎬", layout="centered")

STEPS = ["Channel", "Where to post", "AI writer", "Brand voice", "Connect GitHub", "Deploy"]
if "step" not in st.session_state:
    st.session_state.step = 0
if "channels" not in st.session_state:
    st.session_state.channels = []
if "notify" not in st.session_state:
    st.session_state.notify = ["discord"]
if "deployed" not in st.session_state:
    st.session_state.deployed = False
if "debug_messages" not in st.session_state:
    st.session_state.debug_messages = []

# Streamlit deletes the value of any widget that is not drawn on the current step.
# Re-assigning each key at the top of every run keeps values from earlier steps alive.
KEEP_KEYS = ("ai_key", "banned_words", "channel_input", "discord_url", "github_token",
             "hashtags", "model", "post_shorts", "provider", "repo_name", "repo_private",
             "skip_ai", "telegram_chat_id", "telegram_token", "voice")
for _k in KEEP_KEYS:
    if _k in st.session_state:
        st.session_state[_k] = st.session_state[_k]


def debug(message: str) -> None:
    """Keep non-secret diagnostic messages in memory for an optional debug panel."""
    st.session_state.debug_messages.append(message)


def help_popover(key: str, title: str = "Where do I find this?") -> None:
    """Render centralized beginner instructions for a field."""
    with st.popover(title):
        st.markdown(HELP[key])


def add_error(message: str) -> None:
    """Show a safe, plain-English error message."""
    st.error(message)


def go_next(valid: bool) -> None:
    """Advance only when the current step has validated."""
    if valid:
        st.session_state.step = min(st.session_state.step + 1, len(STEPS) - 1)


def go_back() -> None:
    """Return to the previous wizard step."""
    st.session_state.step = max(0, st.session_state.step - 1)


def nav(valid: bool = True) -> None:
    """Render Back and Next controls."""
    left, right = st.columns(2)
    with left:
        if st.session_state.step > 0:
            st.button("← Back", on_click=go_back, use_container_width=True)
    with right:
        if st.session_state.step < len(STEPS) - 1:
            st.button("Next →", on_click=lambda: go_next(valid),
                      disabled=not valid, type="primary", use_container_width=True)


def mask(value: str) -> str:
    """Mask a credential before displaying it in a summary."""
    return "****" + value[-4:] if value else "Not provided"


st.title("🎬 Release Bot Setup")
st.caption("Your own automatic YouTube announcements. No server to manage.")
st.info("🔐 **How your keys are handled:** Your keys go straight to your own GitHub account's encrypted secrets. This app doesn't save them.")
st.progress((st.session_state.step + 1) / len(STEPS))
st.caption(f"Step {st.session_state.step + 1} of {len(STEPS)} · {STEPS[st.session_state.step]}")

# Step 1 — YouTube
if st.session_state.step == 0:
    st.header("1. Your YouTube channel")
    channel_input = st.text_input("Your YouTube channel", key="channel_input",
                                  help=FIELD_HELP["channel"], placeholder="https://youtube.com/@yourchannel")
    help_popover("channel")
    post_shorts = st.checkbox("Also announce YouTube Shorts", value=False, key="post_shorts",
                              help=FIELD_HELP["shorts"])
    if st.button("Find channel", type="primary", disabled=not channel_input.strip()):
        try:
            cid = resolve_channel_id(channel_input)
            info = fetch_channel_feed(cid)
            st.session_state.pending_channel = {
                "name": info["name"], "channel_id": cid, "post_shorts": post_shorts,
                "notify": st.session_state.notify,
            }
            latest = info["latest"]
            st.success(f"Found: {info['name']}")
            if latest:
                st.write(f"Latest video: **{latest['title']}**")
                if latest.get("thumbnail"):
                    st.image(latest["thumbnail"], width=240)
                st.session_state.pending_channel["latest"] = latest
            else:
                st.warning("Channel found, but its public feed has no videos yet.")
            st.session_state.channel_lookup_ok = True
        except YouTubeLookupError as exc:
            st.session_state.channel_lookup_ok = False
            add_error(str(exc))
    if st.session_state.get("channel_lookup_ok"):
        if st.button("Add this channel"):
            pending = st.session_state.pending_channel.copy()
            pending.pop("latest", None)
            if not any(c["channel_id"] == pending["channel_id"] for c in st.session_state.channels):
                st.session_state.channels.append(pending)
            st.success("Channel added.")
    st.markdown("**Added channels**")
    for idx, channel in enumerate(st.session_state.channels):
        c1, c2 = st.columns([4, 1])
        c1.write(f"{channel['name']} · `{channel['channel_id']}`")
        if c2.button("Remove", key=f"remove_channel_{idx}"):
            st.session_state.channels.pop(idx)
            st.rerun()
    st.caption("You can add more channels by finding another channel and selecting Add this channel.")
    nav(bool(st.session_state.channels))

# Step 2 — Destinations
elif st.session_state.step == 1:
    st.header("2. Where should announcements go?")
    st.session_state.notify = st.multiselect("Choose at least one destination",
        ["discord", "telegram"], default=st.session_state.notify,
        format_func=lambda x: "Discord" if x == "discord" else "Telegram")
    discord_url = st.text_input("Discord webhook URL", type="password",
                                key="discord_url", help=FIELD_HELP["discord"])
    help_popover("discord")
    if "discord" in st.session_state.notify:
        if st.button("Validate Discord webhook", disabled=not discord_url):
            try:
                result = test_discord_webhook(discord_url)
                st.session_state.discord_valid = True
                st.success(f"Webhook found: {result.get('channel', {}).get('name', 'Discord channel')}")
            except ValidationError as exc:
                st.session_state.discord_valid = False
                add_error(str(exc))
        if st.button("Send Discord test message", disabled=not st.session_state.get("discord_valid", False)):
            try:
                send_discord_test(discord_url)
                st.success("Test sent! Check your Discord channel.")
            except ValidationError as exc:
                add_error(str(exc))
    telegram_token = st.text_input("Telegram bot token", type="password",
                                   key="telegram_token", help=FIELD_HELP["telegram_token"])
    help_popover("telegram_token")
    if "telegram" in st.session_state.notify:
        if st.button("Validate Telegram bot", disabled=not telegram_token):
            try:
                bot = telegram_get_me(telegram_token)
                st.session_state.telegram_valid = True
                st.success(f"Connected to @{bot.get('username', 'your bot')}")
            except ValidationError as exc:
                st.session_state.telegram_valid = False
                add_error(str(exc))
    if "telegram_chat_pending" in st.session_state:
        st.session_state["telegram_chat_id"] = st.session_state.pop("telegram_chat_pending")
    chat_id = st.text_input("Telegram chat ID", key="telegram_chat_id",
                            help=FIELD_HELP["telegram_chat"])
    help_popover("telegram_chat")
    if "telegram" in st.session_state.notify:
        if st.button("Find my chat ID", disabled=not telegram_token):
            try:
                updates = telegram_updates(telegram_token)
                found = {}
                for update in updates:
                    chat = (update.get("message") or update.get("channel_post") or {}).get("chat")
                    if chat and "id" in chat:
                        found[str(chat["id"])] = f"{chat.get('title') or chat.get('username') or chat.get('first_name') or 'Telegram chat'} ({chat['id']})"
                if found:
                    st.session_state.telegram_chats = found
                    st.success("Choose the chat below.")
                else:
                    st.warning("No chats found yet. Add the bot to your chat and send a message there first.")
            except ValidationError as exc:
                add_error(str(exc))
        if st.session_state.get("telegram_chats"):
            selected = st.selectbox("Chats found", list(st.session_state.telegram_chats),
                                    format_func=lambda x: st.session_state.telegram_chats[x])
            if st.button("Use this chat"):
                st.session_state.telegram_chat_pending = selected
                st.rerun()
        if st.button("Send Telegram test message",
                     disabled=not (telegram_token and chat_id and st.session_state.get("telegram_valid", False))):
            try:
                telegram_send_test(telegram_token, chat_id)
                st.success("Test sent! Check your Telegram chat.")
            except ValidationError as exc:
                add_error(str(exc))
    dest_ok = bool(st.session_state.notify) and (
        ("discord" not in st.session_state.notify or st.session_state.get("discord_valid", False)) and
        ("telegram" not in st.session_state.notify or (
            st.session_state.get("telegram_valid", False) and bool(chat_id.strip())
        ))
    )
    nav(dest_ok)

# Step 3 — AI
elif st.session_state.step == 2:
    st.header("3. AI announcement writer")
    st.checkbox("Skip AI (use simple templates)", key="skip_ai", value=False)
    provider = st.selectbox("AI provider", ["OpenAI", "Google Gemini"], key="provider",
                            help="Choose the company that provides your AI key.")
    model_options = OPENAI_MODELS if provider == "OpenAI" else GEMINI_MODELS
    if st.session_state.get("model") not in model_options:
            st.session_state["model"] = model_options[0]
    model = st.selectbox("Model", model_options, key="model")
    ai_key = st.text_input("API key", type="password", key="ai_key", help=FIELD_HELP["ai_key"],
                           disabled=st.session_state.skip_ai)
    help_popover("openai" if provider == "OpenAI" else "gemini")
    if not st.session_state.skip_ai and st.button("Test AI key", disabled=not ai_key):
        try:
            test_llm(provider, ai_key, model)
            st.session_state.ai_valid = True
            st.success("Your AI writer is connected.")
        except ValidationError as exc:
            st.session_state.ai_valid = False
            add_error(str(exc))
    ai_ok = st.session_state.skip_ai or st.session_state.get("ai_valid", False)
    nav(ai_ok)

# Step 4 — Voice
elif st.session_state.step == 3:
    st.header("4. Your studio's brand voice")
    st.caption("Pick a starting point, then make it sound like your studio.")
    preset_cols = st.columns(3)
    for col, preset in zip(preset_cols, PRESETS):
        with col:
            if st.button(preset, use_container_width=True):
                st.session_state.voice = PRESETS[preset]
    voice = st.text_area("How should your posts sound?", key="voice", height=130,
                         help=FIELD_HELP["voice"])
    hashtags = st.text_input("Hashtags to always include", key="hashtags",
                             help=FIELD_HELP["hashtags"], placeholder="#AIFilm, #NewMusic")
    banned = st.text_input("Words to avoid", key="banned_words",
                           help=FIELD_HELP["banned"], placeholder="game-changing, revolutionary")
    with st.expander("Where do I find good brand voice examples?"):
        st.write("Describe the feeling you want, then add a few examples of posts you like. Keep it specific: tone, sentence length, emoji use and words to avoid.")
    latest = st.session_state.get("pending_channel", {}).get("latest")
    preview_clicked = st.button("Preview announcement", disabled=not (voice.strip() and latest))
    regenerate_clicked = st.button("Regenerate", disabled=not bool(st.session_state.get("voice_preview")))
    if preview_clicked or regenerate_clicked:
        with st.spinner("Writing a preview…"):
            try:
                if st.session_state.skip_ai:
                    preview = f"New upload: {latest['title']}"
                else:
                    provider = st.session_state.provider
                    key = st.session_state.ai_key
                    model = st.session_state.model
                    prompt = (f"Write one short YouTube release announcement, max 280 characters. "
                              f"Brand voice: {voice}. Avoid: {banned}. Include 1-3 relevant hashtags. "
                              f"Title: {latest['title']}. Description: {latest.get('description','')[:1200]}")
                    import requests
                    if provider == "OpenAI":
                        resp = requests.post("https://api.openai.com/v1/chat/completions",
                            headers={"Authorization": f"Bearer {key}"},
                            json={"model": model, "messages": [{"role": "user", "content": prompt}],
                                  "max_tokens": 120, "temperature": 0.7}, timeout=20)
                        resp.raise_for_status()
                        preview = resp.json()["choices"][0]["message"]["content"].strip()
                    else:
                        resp = requests.post(
                            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}",
                            json={"contents": [{"parts": [{"text": prompt}]}],
                                  "generationConfig": {"maxOutputTokens": 120, "temperature": 0.7}},
                            timeout=20)
                        resp.raise_for_status()
                        preview = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                extra_tags = [x.strip() for x in hashtags.split(",") if x.strip()]
                for tag in extra_tags:
                    if tag not in preview:
                        preview += " " + tag
                st.session_state.voice_preview = preview[:280]
            except Exception:
                st.session_state.voice_preview = f"New upload: {latest['title']}"[:280]
                st.warning("The AI preview couldn't be generated. Here's the simple fallback.")
    if st.session_state.get("voice_preview"):
        st.success("Your announcement preview")
        st.markdown(f"> {st.session_state.voice_preview}")
    nav(bool(voice.strip()))

# Step 5 — GitHub
elif st.session_state.step == 4:
    st.header("5. Connect your GitHub account")
    token = st.text_input("GitHub token", type="password", key="github_token",
                          help=FIELD_HELP["github_token"])
    help_popover("github")
    if st.button("Connect GitHub", disabled=not token):
        try:
            client = GitHubClient(token)
            user, scopes = client.user_and_scopes()
            missing = {"repo", "workflow"} - scopes
            if missing:
                st.session_state.github_valid = False
                add_error("Your token is missing these permissions: " + ", ".join(sorted(missing)) +
                          ". Create a new token and tick exactly repo and workflow.")
            else:
                st.session_state.github_valid = True
                st.session_state.github_user = user["login"]
                st.success(f"Connected as {user['login']}")
        except GitHubError as exc:
            st.session_state.github_valid = False
            add_error(str(exc))
    repo_name = st.text_input("Name for your repository", value="release-bot",
                              key="repo_name", help=FIELD_HELP["repo_name"])
    private = st.checkbox("Make repository private", value=True, key="repo_private",
                          help=FIELD_HELP["private"])
    st.caption("Public repositories get free standard-runner Actions minutes. Private repositories have a monthly allowance.")
    repo_ok = bool(re.fullmatch(r"[A-Za-z0-9._-]{1,100}", repo_name)) and repo_name not in (".", "..")
    if st.session_state.get("github_valid") and repo_ok and st.button("Check repository name"):
        try:
            exists = GitHubClient(token).repo_exists(st.session_state.github_user, repo_name)
            st.session_state.repo_available = not exists
            if exists:
                add_error("That repository name already exists in your account. Choose another name.")
            else:
                st.success("That repository name is available.")
        except GitHubError as exc:
            add_error(str(exc))
    nav(bool(st.session_state.get("github_valid") and repo_ok and
             st.session_state.get("repo_available", False)))

# Step 6 — Deploy
else:
    st.header("6. Deploy your Release Bot")
    st.write("Review your setup. Your credentials are masked below.")
    channel_summary = [{"name": c["name"], "channel_id": c["channel_id"],
                        "notify": st.session_state.notify, "post_shorts": c["post_shorts"]}
                       for c in st.session_state.channels]
    st.json({"channels": channel_summary, "provider": "templates" if st.session_state.skip_ai else st.session_state.provider,
             "model": st.session_state.get("model", "none"),
             "discord": mask(st.session_state.get("discord_url", "")),
             "telegram_bot_token": mask(st.session_state.get("telegram_token", "")),
             "telegram_chat_id": mask(st.session_state.get("telegram_chat_id", "")),
             "ai_key": mask(st.session_state.get("ai_key", "")),
             "github_user": st.session_state.get("github_user"),
             "repository": st.session_state.get("repo_name"),
             "private": st.session_state.get("repo_private", True)})
    if st.button("Deploy my bot", type="primary", use_container_width=True,
                 disabled=st.session_state.get("deployed", False)):
        owner = st.session_state.github_user
        repo = st.session_state.repo_name
        secrets = {}
        if st.session_state.get("discord_url"):
            secrets["DISCORD_WEBHOOK_URL"] = st.session_state.discord_url
        if st.session_state.get("telegram_token"):
            secrets["TELEGRAM_BOT_TOKEN"] = st.session_state.telegram_token
        if st.session_state.get("telegram_chat_id"):
            secrets["TELEGRAM_CHAT_ID"] = st.session_state.telegram_chat_id
        if not st.session_state.skip_ai:
            secrets["OPENAI_API_KEY" if st.session_state.provider == "OpenAI" else "GEMINI_API_KEY"] = st.session_state.ai_key
        hashtags_list = [x.strip() for x in st.session_state.get("hashtags", "").split(",") if x.strip()]
        config_text = build_config(channel_summary, st.session_state.get("voice", ""),
                                   hashtags_list, st.session_state.get("provider", "OpenAI"),
                                   st.session_state.get("model", ""), st.session_state.skip_ai,
                                   st.session_state.get("banned_words", ""))
        status = st.status("Preparing deployment…", expanded=True)
        try:
            client = GitHubClient(st.session_state.github_token)
            def update_status(message: str) -> None:
                status.write("✓ " + message)
            result = deploy(client, owner, repo, st.session_state.repo_private,
                            config_text, secrets, progress=update_status)
            status.update(label="Your bot is live!", state="complete", expanded=True)
            st.session_state.deployed = True
            st.session_state.deploy_result = result
            # Clear credential values from Streamlit session state immediately after deployment.
            for key in ("discord_url", "telegram_token", "ai_key", "github_token"):
                st.session_state.pop(key, None)
            st.success("Your bot is live! It checks your channel every 15 minutes.")
        except GitHubError as exc:
            status.update(label="Deployment needs attention", state="error")
            add_error(str(exc))
            st.info("You can retry. Repository creation and config updates are safe to repeat.")
    if st.session_state.get("deployed"):
        result = st.session_state.deploy_result
        st.success("🎉 Your Release Bot is live!")
        st.markdown(f"- [Open your repository]({result['repo']})\n- [Open GitHub Actions]({result['actions']})")
        st.subheader("What happens next")
        st.write("GitHub Actions checks your YouTube channels every 15 minutes and posts new releases using your studio voice.")
        st.subheader("How to turn it off")
        st.write("Disable the Release Bot workflow in your repository's Actions tab, or delete the repository.")
        test_token = st.text_input("GitHub token (only needed for a test run)", type="password",
                                   key="test_github_token",
                                   help="Re-enter your GitHub token to trigger an optional test workflow. It is cleared after use.")
        force_video_id = st.text_input("Video ID (only if your workflow uses a force input)",
                                       key="force_video_id")
        if st.button("Send a test announcement now", disabled=not test_token):
            try:
                client = GitHubClient(test_token)
                input_name = client.workflow_test_input(st.session_state.github_user, st.session_state.repo_name)
                if input_name == "test_notify":
                    client.dispatch_test(st.session_state.github_user, st.session_state.repo_name, "test_notify", "true")
                    st.success("Test workflow triggered. Check the Actions page for its result.")
                elif input_name in ("force", "force_video_id"):
                    if force_video_id.strip():
                        client.dispatch_test(st.session_state.github_user, st.session_state.repo_name, input_name, force_video_id.strip())
                        st.success("Test workflow triggered. Check the Actions page for its result.")
                    else:
                        st.info("Enter a video ID before starting a force test.")
                else:
                    st.info("This bot template does not define a test/force workflow input. Open Actions and run the workflow manually instead.")
            except GitHubError as exc:
                add_error(str(exc))
            finally:
                st.session_state.pop("test_github_token", None)

with st.expander("Debug details (no credentials)", expanded=False):
    st.write("\n".join(st.session_state.debug_messages) if st.session_state.debug_messages else "No debug details.")
