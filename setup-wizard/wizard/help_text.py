"""Beginner-friendly help text used by the setup wizard."""

FIELD_HELP = {
    "channel": "Paste your channel link or @name. We'll find the technical ID for you.",
    "shorts": "Shorts are the vertical videos under 60 seconds.",
    "discord": "A webhook is a private link that lets the bot post in one Discord channel.",
    "telegram_token": "The bot token connects the wizard to the Telegram bot you created.",
    "telegram_chat": "The chat ID tells Telegram where announcements should be sent.",
    "ai_key": "This lets the bot write your announcement posts. It's billed to your own AI account, usually pennies per month.",
    "voice": "Describe the tone, style and personality you want your announcements to have.",
    "hashtags": "Comma-separated hashtags that should appear in every announcement.",
    "banned": "Words or phrases the AI should never use.",
    "github_token": "This lets the wizard create your private copy of the bot on GitHub. It is used temporarily and never saved.",
    "repo_name": "The name of the new repository on your GitHub account.",
    "private": "Private repositories have limited free Actions minutes. Public repositories include free standard-runner minutes.",
}

HELP = {
    "channel": """1. Open YouTube and go to your channel page.
2. Copy the link from the address bar (it may look like youtube.com/@yourname).
3. Paste it here.
4. If it doesn't work, open the channel's “more about this channel” section, choose Share channel, then Copy channel ID.""",
    "discord": """1. Open Discord and go to your server. You need the Manage Webhooks permission.
2. Open the channel where announcements should appear and choose Edit Channel.
3. Select Integrations, then Webhooks, then New Webhook.
4. Give it a name such as “Release Bot”.
5. Choose Copy Webhook URL and paste it here. Treat this link like a password.""",
    "telegram_token": """1. Open Telegram and search for @BotFather.
2. Send /newbot and follow the instructions.
3. BotFather will give you a token that looks like 123456:ABC-DEF.
4. Paste that token here. Treat it like a password.""",
    "telegram_chat": """1. Add your new bot to your channel or group as an administrator.
2. Send a message in that chat.
3. Select Find my chat ID below.
4. Choose the chat shown by the wizard.""",
    "openai": """1. Go to https://platform.openai.com and sign in.
2. Open API keys and choose Create new secret key.
3. Copy the key immediately and paste it here.
4. You may need to add billing credit to your API account.""",
    "gemini": """1. Go to https://aistudio.google.com/apikey.
2. Choose Create API key.
3. Copy the key and paste it here.""",
    "github": """1. Sign in to https://github.com (create a free account if needed).
2. Open https://github.com/settings/tokens/new.
3. Name it “Release Bot Setup” and choose a short expiry, such as 7 days.
4. Tick exactly these scopes: repo and workflow.
5. Generate the token, copy it and paste it here.
6. You can revoke the token after setup is complete.""",
    "channel_id": """If the channel link lookup fails:
1. Open your YouTube channel.
2. Open the channel information / “more about this channel” panel.
3. Choose Share channel, then Copy channel ID.
4. Paste the ID. It starts with UC.""",
}
PRESETS = {
    "Hype": "Energetic, confident and exciting. Build anticipation without sounding spammy. Use punchy sentences and at most two fitting emojis.",
    "Cinematic": "Atmospheric, evocative and cinematic. Use vivid but restrained language that makes the release feel like an experience. Avoid clichés.",
    "Chill": "Warm, relaxed and conversational. Keep it natural, friendly and understated. Avoid forced excitement.",
}
