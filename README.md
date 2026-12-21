# GENtu — beginner-friendly multipurpose Discord bot

GENtu is a Python `discord.py` starter bot with prefix commands, 26 slash commands, Components V2 interfaces, moderation tools, games, utility helpers, an SQLite economy, and a persistent AFK system.

## 1. What you need

- Python 3.10 or newer (recommended)
- A Discord account and a server where you can add bots
- A bot application created at https://discord.com/developers/applications

## 2. Install

Open a terminal in this folder:

```bash
python -m venv .venv
```

Activate it:

**Windows**
```powershell
.venv\Scripts\activate
```

**macOS / Linux**
```bash
source .venv/bin/activate
```

Install packages:

```bash
python -m pip install -r requirements.txt
```

## 3. Create your bot and token

1. Open the Discord Developer Portal.
2. Create an application named **GENtu**.
3. Open **Bot** and create/reset the bot token.
4. Under **Privileged Gateway Intents**, enable:
   - Message Content Intent (required for prefix commands)
   - Server Members Intent (used by member-related features)
5. Copy the token. Never share it or upload it to GitHub.

## 4. Configure GENtu

Copy `.env.example` to a new file named `.env`.

Put your values in it:

```env
DISCORD_TOKEN=your_real_bot_token
OWNER_ID=your_discord_user_id
PREFIX=g!
```

Optional: set `TEST_GUILD_ID` to your own server ID while testing. Slash commands sync to that server immediately. Remove it (or leave it blank) to sync globally; global updates can take longer to appear.

## 5. Invite the bot

In Developer Portal → OAuth2 → URL Generator:

- Scopes: `bot`, `applications.commands`
- Bot permissions: View Channels, Send Messages, Read Message History, Embed Links, Manage Messages, Kick Members, Ban Members, Moderate Members, Manage Channels, Manage Roles, Add Reactions.

Only grant permissions that you intend to use. The bot cannot override Discord role hierarchy.

## 6. Run

```bash
python main.py
```

You should see `GENtu is online` in your terminal.

## 7. Try these commands

```text
g!help
g!ping
g!uptime
g!owner
g!botinfo
g!afk studying
g!avatar
g!serverinfo
g!8ball Will I pass?
g!coinflip
g!rps rock
g!daily
g!balance
g!warn @member Please follow the rules
g!timeout @member 10 Spamming
```

You can also type `/` in Discord to see the 26 slash commands.

## AFK system

- `g!afk [reason]` saves your AFK status to `gentu.sqlite3`.
- If someone mentions you, GENtu replies with your reason and how long you have been AFK.
- When you send a message, GENtu clears your AFK status and welcomes you back.
- AFK data persists after a bot restart.

## Components V2

GENtu uses `discord.ui.LayoutView`, `Container`, `TextDisplay`, `Section`, `Thumbnail`, `Separator`, and `Select` for its help, information, and AFK/profile interfaces. Components V2 messages must not be sent with legacy `embed=` or ordinary `content=` in the same message; the project uses V2 layouts for those responses.

## Important beginner notes

- Prefix commands require Message Content Intent to be enabled both in code and in the Developer Portal.
- `OWNER_ID` is your numeric Discord user ID, not your username.
- Moderation commands require matching permissions for the person using the command and for GENtu.
- GENtu cannot moderate users whose highest role is equal to or higher than the bot's highest role.
- The economy and warnings are stored locally in SQLite. Back up `gentu.sqlite3`.
- Run one bot process against one database file. Do not share the same SQLite file across multiple hosts.
- The starter includes a wide command catalogue. Some informational/party helpers are intentionally lightweight; they are not a replacement for a fully featured ticket, logging, anti-raid, or reminder service.

## Troubleshooting

**Bot is online but prefix commands do not work:** enable Message Content Intent in the Developer Portal and restart the bot.

**Slash commands are missing:** check the terminal for sync errors. For quick testing, set `TEST_GUILD_ID` to your server ID and restart. Make sure the invite included `applications.commands`.

**Missing permissions:** move GENtu's role above the roles it must manage, and grant only the required permissions.

**Invalid token:** regenerate the token in the Developer Portal and update `.env`. Do not paste the token into chat.

## Files

- `main.py` — bot code
- `requirements.txt` — Python dependencies
- `.env.example` — configuration template
- `gentu.sqlite3` — created automatically on first run
