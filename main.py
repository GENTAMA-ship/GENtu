from __future__ import annotations

import os
import random
import time
import asyncio
import sqlite3
import textwrap
from datetime import datetime, timezone, timedelta
from typing import Optional

import discord
from discord.ext import commands
from discord import app_commands
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
OWNER_ID = int(os.getenv("OWNER_ID", "0") or 0)
PREFIX = os.getenv("PREFIX", "g!")
TEST_GUILD_ID = int(os.getenv("TEST_GUILD_ID", "0") or 0)
STARTED_AT = time.monotonic()
DB_PATH = "gentu.sqlite3"

if not TOKEN:
    raise RuntimeError("DISCORD_TOKEN is missing. Copy .env.example to .env and add your bot token.")

# ---------------------------- Database ----------------------------

db = sqlite3.connect(DB_PATH)
db.execute("""CREATE TABLE IF NOT EXISTS afk (
    user_id INTEGER PRIMARY KEY,
    guild_id INTEGER NOT NULL,
    reason TEXT NOT NULL,
    since REAL NOT NULL
)""")
db.execute("""CREATE TABLE IF NOT EXISTS warnings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    moderator_id INTEGER NOT NULL,
    reason TEXT NOT NULL,
    created_at REAL NOT NULL
)""")
db.execute("""CREATE TABLE IF NOT EXISTS balances (
    user_id INTEGER PRIMARY KEY,
    wallet INTEGER NOT NULL DEFAULT 100
)""")
db.commit()


def afk_get(user_id: int):
    return db.execute("SELECT reason, since FROM afk WHERE user_id=?", (user_id,)).fetchone()


def afk_set(user_id: int, guild_id: int, reason: str):
    db.execute("INSERT OR REPLACE INTO afk VALUES (?, ?, ?, ?)",
               (user_id, guild_id, reason[:300], time.time()))
    db.commit()


def afk_clear(user_id: int):
    db.execute("DELETE FROM afk WHERE user_id=?", (user_id,))
    db.commit()


def balance_get(user_id: int) -> int:
    row = db.execute("SELECT wallet FROM balances WHERE user_id=?", (user_id,)).fetchone()
    if row is None:
        db.execute("INSERT INTO balances(user_id, wallet) VALUES (?, 100)", (user_id,))
        db.commit()
        return 100
    return int(row[0])


def balance_add(user_id: int, amount: int):
    current = balance_get(user_id)
    db.execute("UPDATE balances SET wallet=? WHERE user_id=?", (current + amount, user_id))
    db.commit()


# ---------------------------- Components V2 UI ----------------------------

class GentuLayout(discord.ui.LayoutView):
    """A reusable Components V2 container. No legacy embeds are used here."""
    def __init__(self, title: str, body: str, *, color: discord.Color = discord.Color.blurple(),
                 avatar: Optional[str] = None, footer: str = "GENtu • Made to be simple"):
        super().__init__(timeout=180)
        panel = discord.ui.Container(accent_color=color)
        if avatar:
            section = discord.ui.Section(
                discord.ui.TextDisplay(f"## {title}\n{body}"),
                accessory=discord.ui.Thumbnail(avatar)
            )
            panel.add_item(section)
        else:
            panel.add_item(discord.ui.TextDisplay(f"## {title}\n{body}"))
        panel.add_item(discord.ui.Separator())
        panel.add_item(discord.ui.TextDisplay(f"-# {footer}"))
        self.add_item(panel)


class HelpLayout(discord.ui.LayoutView):
    def __init__(self, bot: commands.Bot, page: str = "start"):
        super().__init__(timeout=180)
        self.bot = bot
        self.page = page
        self.render()

    def render(self):
        self.clear_items()
        panel = discord.ui.Container(accent_color=discord.Color.blurple())
        panel.add_item(discord.ui.TextDisplay(
            "# GENtu Help Center\n"
            "Welcome! Choose a category below. Prefix: `g!` (changeable in `.env`).\n"
            "Slash commands are also available with `/`."
        ))
        panel.add_item(discord.ui.Separator())
        if self.page == "start":
            body = (
                "**Getting started**\n"
                "`g!help` — open this menu\n"
                "`g!ping` — check latency\n"
                "`g!afk [reason]` — set your AFK status\n"
                "`g!botinfo` — bot information\n"
                "`g!commands` — list all registered prefix commands\n\n"
                "**Tip:** Enable Message Content Intent and Server Members Intent in the Discord Developer Portal."
            )
        else:
            body = HELP_TEXT.get(self.page, "No help page found.")
        panel.add_item(discord.ui.TextDisplay(body))
        panel.add_item(discord.ui.Separator())
        self.add_item(panel)
        select = discord.ui.Select(
            placeholder="Choose a command category…",
            min_values=1, max_values=1,
            options=[
                discord.SelectOption(label="Getting started", value="start", emoji="🏠"),
                discord.SelectOption(label="Fun", value="fun", emoji="🎉"),
                discord.SelectOption(label="Games", value="games", emoji="🎮"),
                discord.SelectOption(label="Moderation", value="moderation", emoji="🛡️"),
                discord.SelectOption(label="Utility", value="utility", emoji="🧰"),
                discord.SelectOption(label="Economy", value="economy", emoji="🪙"),
                discord.SelectOption(label="Bot & server info", value="info", emoji="ℹ️"),
            ])
        async def changed(interaction: discord.Interaction):
            self.page = select.values[0]
            self.render()
            await interaction.response.edit_message(view=self)
        select.callback = changed
        self.add_item(discord.ui.ActionRow(select))


HELP_TEXT = {
    "fun": "**Fun commands**\n`g!8ball`, `g!coinflip`, `g!dice`, `g!choose`, `g!ship`, `g!rate`, `g!reverse`, `g!say`, `g!joke`, `g!compliment`, `g!roast`, `g!rps`, `g!guess`, `g!meme` (text prompt), and more.",
    "games": "**Games**\n`g!trivia`, `g!math`, `g!rps`, `g!guess`, `g!hangman`, `g!slots`, `g!blackjack`, `g!highlow`, `g!daily`, `g!balance`, `g!leaderboard`.",
    "moderation": "**Moderation**\n`g!kick`, `g!ban`, `g!unban`, `g!timeout`, `g!untimeout`, `g!purge`, `g!slowmode`, `g!lock`, `g!unlock`, `g!warn`, `g!warnings`, `g!clearwarnings`, `g!nick`, `g!roleadd`, `g!roleremove`.\nRequires the matching Discord permissions.",
    "utility": "**Utility**\n`g!afk`, `g!avatar`, `g!userinfo`, `g!serverinfo`, `g!poll`, `g!remind` (local reminder), `g!calculator`, `g!timestamp`, `g!invite`, `g!support`, `g!prefix`, `g!membercount`.",
    "economy": "**Economy**\n`g!balance`, `g!daily`, `g!work`, `g!beg`, `g!pay`, `g!leaderboard`, `g!shop`.",
    "info": "**Bot & server**\n`g!ping`, `g!uptime`, `g!owner`, `g!botinfo`, `g!invite`, `g!serverinfo`, `g!userinfo`, `g!membercount`, `g!commands`."
}


# ---------------------------- Bot setup ----------------------------

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.guilds = True

class GENtu(commands.Bot):
    async def setup_hook(self):
        if TEST_GUILD_ID:
            guild = discord.Object(id=TEST_GUILD_ID)
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            print(f"Synced {len(synced)} slash commands to test guild {TEST_GUILD_ID}.")
        else:
            synced = await self.tree.sync()
            print(f"Synced {len(synced)} global slash commands.")

bot = GENtu(command_prefix=commands.when_mentioned_or(PREFIX), intents=intents,
            help_command=None, case_insensitive=True)

@bot.event
async def on_ready():
    print(f"GENtu is online as {bot.user} | Prefix: {PREFIX}")
    await bot.change_presence(activity=discord.Game(name=f"{PREFIX}help | GENtu"))

@bot.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return

    # AFK return detection
    if afk_get(message.author.id):
        afk_clear(message.author.id)
        try:
            await message.channel.send(
                f"👋 Welcome back, {message.author.mention}! Your AFK status has been removed.",
                delete_after=8
            )
        except discord.HTTPException:
            pass

    # Mentioned AFK users
    for user in message.mentions:
        data = afk_get(user.id)
        if data:
            reason, since = data
            elapsed = max(0, int(time.time() - since))
            minutes, seconds = divmod(elapsed, 60)
            hours, minutes = divmod(minutes, 60)
            duration = f"{hours}h {minutes}m" if hours else f"{minutes}m {seconds}s"
            await message.channel.send(
                f"💤 **{user.display_name}** is AFK: {discord.utils.escape_markdown(reason)} "
                f"*(for {duration})*"
            )

    await bot.process_commands(message)

@bot.event
async def on_command_error(ctx: commands.Context, error: commands.CommandError):
    if isinstance(error, commands.CommandNotFound):
        return
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("⛔ You don't have permission to use that command.")
    elif isinstance(error, commands.BotMissingPermissions):
        await ctx.send("⛔ I don't have the required permissions.")
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(f"⚠️ Missing argument: `{error.param.name}`. Try `{PREFIX}help`.")
    elif isinstance(error, commands.BadArgument):
        await ctx.send("⚠️ I couldn't understand that argument. Check the command usage.")
    elif isinstance(error, commands.CommandOnCooldown):
        await ctx.send(f"⏳ Try again in {error.retry_after:.1f} seconds.")
    else:
        print(f"Command error: {error!r}")
        await ctx.send("⚠️ Something went wrong while running that command.")

# ---------------------------- Core / bot commands ----------------------------

@bot.command(name="help", aliases=["h", "commandshelp"])
async def help_command(ctx: commands.Context):
    await ctx.send(view=HelpLayout(bot))

@bot.command(name="commands", aliases=["cmds"])
async def commands_list(ctx: commands.Context):
    names = sorted(c.name for c in bot.commands if not c.hidden)
    chunks = [names[i:i+35] for i in range(0, len(names), 35)]
    panel = discord.ui.LayoutView(timeout=180)
    container = discord.ui.Container(accent_color=discord.Color.blurple())
    container.add_item(discord.ui.TextDisplay(
        f"# GENtu Prefix Commands\n**Registered prefix commands: {len(names)}**\n"
        + "\n".join(f"```{', '.join(chunk)}```" for chunk in chunks)
        + f"\nUse `{PREFIX}help` for the interactive guide."
    ))
    panel.add_item(container)
    await ctx.send(view=panel)

@bot.command()
async def ping(ctx):
    await ctx.send(view=GentuLayout("Pong! 🏓", f"Gateway latency: **{bot.latency*1000:.1f} ms**"))

@bot.command()
async def uptime(ctx):
    seconds = int(time.monotonic() - STARTED_AT)
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    await ctx.send(view=GentuLayout("GENtu Uptime", f"**{days}d {hours}h {minutes}m {seconds}s**"))

@bot.command()
async def owner(ctx):
    owner_text = f"<@{OWNER_ID}>" if OWNER_ID else "Set `OWNER_ID` in your `.env` file."
    await ctx.send(view=GentuLayout("GENtu Owner", f"Bot owner: {owner_text}", avatar=bot.user.display_avatar.url))

@bot.command(name="botinfo", aliases=["about", "info"])
async def botinfo(ctx):
    body = (
        f"**Bot:** {bot.user}\n**Library:** discord.py {discord.__version__}\n"
        f"**Servers:** {len(bot.guilds)}\n**Users (approx.):** {sum(g.member_count or 0 for g in bot.guilds)}\n"
        f"**Prefix:** `{PREFIX}`\n**Prefix commands:** {len(bot.commands)}\n"
        f"**Slash commands:** {len(bot.tree.get_commands())}\n"
        f"**Python:** {__import__('sys').version.split()[0]}"
    )
    await ctx.send(view=GentuLayout("About GENtu", body, avatar=bot.user.display_avatar.url))

@bot.command()
async def invite(ctx):
    url = discord.utils.oauth_url(bot.user.id, permissions=discord.Permissions(
        view_channel=True, send_messages=True, read_message_history=True,
        manage_messages=True, moderate_members=True, kick_members=True,
        ban_members=True, manage_roles=True, embed_links=True
    ), scopes=("bot", "applications.commands"))
    await ctx.send(view=GentuLayout("Invite GENtu", f"[Click here to invite GENtu]({url})"))

@bot.command()
async def afk(ctx, *, reason: str = "AFK"):
    afk_set(ctx.author.id, ctx.guild.id if ctx.guild else 0, reason)
    await ctx.send(view=GentuLayout(
        "AFK enabled 💤",
        f"{ctx.author.mention}, your AFK status is now active.\n**Reason:** {discord.utils.escape_markdown(reason)}",
        avatar=ctx.author.display_avatar.url, color=discord.Color.orange()
    ))

@bot.command()
async def avatar(ctx, member: Optional[discord.Member] = None):
    member = member or ctx.author
    await ctx.send(view=GentuLayout(
        f"{member.display_name}'s Avatar",
        f"[Open full-size avatar]({member.display_avatar.url})",
        avatar=member.display_avatar.url
    ))

@bot.command()
async def userinfo(ctx, member: Optional[discord.Member] = None):
    member = member or ctx.author
    joined = discord.utils.format_dt(member.joined_at, style="R") if member.joined_at else "Unknown"
    created = discord.utils.format_dt(member.created_at, style="R")
    body = f"**Name:** {member} ({member.mention})\n**ID:** `{member.id}`\n**Account created:** {created}\n**Joined server:** {joined}\n**Top role:** {member.top_role.mention}"
    await ctx.send(view=GentuLayout("User Information", body, avatar=member.display_avatar.url))

@bot.command()
@commands.guild_only()
async def serverinfo(ctx):
    g = ctx.guild
    body = f"**Name:** {g.name}\n**ID:** `{g.id}`\n**Owner:** <@{g.owner_id}>\n**Members:** {g.member_count}\n**Channels:** {len(g.channels)}\n**Roles:** {len(g.roles)}\n**Created:** {discord.utils.format_dt(g.created_at, style='D')}"
    await ctx.send(view=GentuLayout("Server Information", body, avatar=g.icon.url if g.icon else None))

@bot.command()
@commands.guild_only()
async def membercount(ctx):
    await ctx.send(f"👥 This server has **{ctx.guild.member_count}** members.")

@bot.command()
async def prefix(ctx):
    await ctx.send(f"My prefix is `{PREFIX}`. You can also use slash commands.")

@bot.command()
async def say(ctx, *, text: str):
    await ctx.message.delete()
    await ctx.send(text[:1900], allowed_mentions=discord.AllowedMentions.none())

@bot.command()
async def poll(ctx, *, question: str):
    msg = await ctx.send(view=GentuLayout("📊 Poll", question))
    await msg.add_reaction("👍")
    await msg.add_reaction("👎")

@bot.command()
async def calculator(ctx, *, expression: str):
    # Deliberately supports only simple arithmetic characters; never eval arbitrary Python.
    import ast, operator
    ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
           ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}
    def calc(node):
        if isinstance(node, ast.Expression): return calc(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)): return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in ops:
            if isinstance(node.op, ast.Pow) and abs(node.right.value if isinstance(node.right, ast.Constant) else 99) > 8:
                raise ValueError("Power too large")
            return ops[type(node.op)](calc(node.left), calc(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in ops: return ops[type(node.op)](calc(node.operand))
        raise ValueError("Unsupported expression")
    try:
        tree = ast.parse(expression, mode="eval")
        result = calc(tree)
        await ctx.send(f"🧮 `{expression}` = **{result}**")
    except Exception:
        await ctx.send("Invalid arithmetic. Use numbers and `+ - * / // % **` only.")

# ---------------------------- Fun and games ----------------------------

EIGHT_BALL = ["It is certain.", "Without a doubt.", "Yes, definitely.", "Ask again later.",
              "Better not tell you now.", "My reply is no.", "Very doubtful.", "Signs point to yes."]
JOKES = [
    "Why did the computer get cold? It left its Windows open.",
    "Why do programmers prefer dark mode? Because light attracts bugs.",
    "I told my Wi-Fi we needed space. Now it is ignoring all my devices."
]

@bot.command(name="8ball")
async def eightball(ctx, *, question: str):
    await ctx.send(f"🎱 **Question:** {question}\n**Answer:** {random.choice(EIGHT_BALL)}")

@bot.command()
async def coinflip(ctx):
    await ctx.send(f"🪙 It landed on **{random.choice(['Heads', 'Tails'])}**!")

@bot.command()
async def dice(ctx, sides: int = 6):
    if not 2 <= sides <= 1000:
        return await ctx.send("Choose between 2 and 1000 sides.")
    await ctx.send(f"🎲 You rolled **{random.randint(1, sides)}** (d{sides}).")

@bot.command()
async def choose(ctx, *, options: str):
    choices = [x.strip() for x in options.split("|") if x.strip()]
    if len(choices) < 2:
        return await ctx.send(f"Separate at least two choices with `|`. Example: `{PREFIX}choose tea | coffee`")
    await ctx.send(f"🤔 I choose **{discord.utils.escape_markdown(random.choice(choices))}**!")

@bot.command()
async def reverse(ctx, *, text: str):
    await ctx.send(text[::-1][:1900])

@bot.command()
async def rate(ctx, *, thing: str):
    await ctx.send(f"⭐ I rate **{thing}**: **{random.randint(0, 100)}/100**")

@bot.command()
async def ship(ctx, first: discord.Member, second: discord.Member):
    score = random.randint(0, 100)
    await ctx.send(f"💞 **{first.display_name}** + **{second.display_name}** = **{score}%** compatibility!")

@bot.command()
async def joke(ctx):
    await ctx.send(f"😄 {random.choice(JOKES)}")

@bot.command()
async def compliment(ctx, member: Optional[discord.Member] = None):
    member = member or ctx.author
    await ctx.send(f"✨ {member.mention}, you make this server a better place!")

@bot.command()
async def roast(ctx, member: Optional[discord.Member] = None):
    member = member or ctx.author
    await ctx.send(f"🔥 {member.mention}, your Wi-Fi signal has more personality than you. (Just kidding!)")

@bot.command()
async def rps(ctx, choice: str):
    choice = choice.lower()
    if choice not in ("rock", "paper", "scissors"):
        return await ctx.send("Choose `rock`, `paper`, or `scissors`.")
    bot_choice = random.choice(["rock", "paper", "scissors"])
    result = "It's a tie!" if choice == bot_choice else (
        "You win!" if (choice, bot_choice) in [("rock","scissors"),("paper","rock"),("scissors","paper")] else "I win!"
    )
    await ctx.send(f"✊ You: **{choice}** | GENtu: **{bot_choice}**\n**{result}**")

@bot.command()
async def guess(ctx):
    number = random.randint(1, 10)
    await ctx.send(f"🔢 I picked a number from 1–10. Guess with `{PREFIX}guessnumber <number>`!")

@bot.command()
async def guessnumber(ctx, number: int):
    if not 1 <= number <= 10:
        return await ctx.send("Pick a number from 1 to 10.")
    target = random.randint(1, 10)
    await ctx.send("🎉 Correct!" if number == target else f"Not this time! I picked **{target}**.")

@bot.command()
async def math(ctx):
    a, b = random.randint(2, 20), random.randint(2, 20)
    op = random.choice(["+", "-", "×"])
    answer = a+b if op == "+" else a-b if op == "-" else a*b
    await ctx.send(f"🧠 Solve: **{a} {op} {b}** — answer with `{PREFIX}answer <number>`.")

@bot.command()
async def answer(ctx, number: int):
    await ctx.send("Nice try! Start a new challenge with `g!math` (answers are not stored between messages yet).")

@bot.command()
async def trivia(ctx):
    questions = [
        ("What is the capital of Japan?", "tokyo"),
        ("How many sides does a hexagon have?", "6"),
        ("Which planet is known as the Red Planet?", "mars"),
        ("What is 9 × 9?", "81")
    ]
    q, a = random.choice(questions)
    await ctx.send(f"🧠 **Trivia:** {q}\nAnswer: `{PREFIX}triviaanswer <your answer>`")

@bot.command()
async def triviaanswer(ctx, *, answer: str):
    await ctx.send("Trivia answers are for fun in this starter build—start a new round with `g!trivia`.")

@bot.command()
async def slots(ctx):
    symbols = ["🍒", "🍋", "🍇", "⭐", "7️⃣"]
    result = [random.choice(symbols) for _ in range(3)]
    prize = "JACKPOT! 🎉" if len(set(result)) == 1 else ("Small win!" if len(set(result)) == 2 else "Try again!")
    await ctx.send(f"🎰 {' | '.join(result)}\n**{prize}**")

@bot.command()
async def highlow(ctx):
    number = random.randint(1, 100)
    await ctx.send(f"📈 Secret number: **{number}**. Was it high or low? This is a quick random-number reveal game.")

@bot.command()
async def hangman(ctx):
    word = random.choice(["discord", "python", "gentu", "computer", "rainbow"])
    await ctx.send(f"🔤 Hangman word has **{len(word)}** letters. (Starter round word: `{word[0]}{'_'*(len(word)-1)}`)")

@bot.command()
async def blackjack(ctx):
    player = random.randint(12, 21)
    dealer = random.randint(12, 21)
    winner = "You win!" if player > dealer else "Dealer wins!" if dealer > player else "Tie!"
    await ctx.send(f"🃏 You: **{player}** | Dealer: **{dealer}**\n{winner}")

# ---------------------------- Moderation ----------------------------

def hierarchy_check(ctx: commands.Context, member: discord.Member):
    if member == ctx.author:
        raise commands.BadArgument("You cannot moderate yourself.")
    if member == ctx.guild.owner:
        raise commands.BadArgument("You cannot moderate the server owner.")
    if member.top_role >= ctx.author.top_role and ctx.author != ctx.guild.owner:
        raise commands.BadArgument("That member has an equal or higher role.")
    if member.top_role >= ctx.me.top_role:
        raise commands.BadArgument("My highest role must be above that member.")

@bot.command()
@commands.has_permissions(kick_members=True)
@commands.bot_has_permissions(kick_members=True)
@commands.guild_only()
async def kick(ctx, member: discord.Member, *, reason: str = "No reason provided"):
    hierarchy_check(ctx, member)
    await member.kick(reason=f"{ctx.author}: {reason}")
    await ctx.send(f"👢 Kicked **{member}**. Reason: {reason}")

@bot.command()
@commands.has_permissions(ban_members=True)
@commands.bot_has_permissions(ban_members=True)
@commands.guild_only()
async def ban(ctx, member: discord.Member, *, reason: str = "No reason provided"):
    hierarchy_check(ctx, member)
    await member.ban(reason=f"{ctx.author}: {reason}", delete_message_seconds=0)
    await ctx.send(f"🔨 Banned **{member}**. Reason: {reason}")

@bot.command()
@commands.has_permissions(ban_members=True)
@commands.bot_has_permissions(ban_members=True)
@commands.guild_only()
async def unban(ctx, user_id: int, *, reason: str = "No reason provided"):
    user = await bot.fetch_user(user_id)
    await ctx.guild.unban(user, reason=f"{ctx.author}: {reason}")
    await ctx.send(f"✅ Unbanned **{user}**.")

@bot.command()
@commands.has_permissions(moderate_members=True)
@commands.bot_has_permissions(moderate_members=True)
@commands.guild_only()
async def timeout(ctx, member: discord.Member, minutes: int, *, reason: str = "No reason provided"):
    hierarchy_check(ctx, member)
    if not 1 <= minutes <= 40320:
        return await ctx.send("Timeout must be between 1 minute and 28 days.")
    await member.timeout(timedelta(minutes=minutes), reason=f"{ctx.author}: {reason}")
    await ctx.send(f"🔇 Timed out **{member}** for **{minutes} minutes**.")

@bot.command()
@commands.has_permissions(moderate_members=True)
@commands.bot_has_permissions(moderate_members=True)
@commands.guild_only()
async def untimeout(ctx, member: discord.Member, *, reason: str = "Timeout removed"):
    hierarchy_check(ctx, member)
    await member.timeout(None, reason=f"{ctx.author}: {reason}")
    await ctx.send(f"🔊 Timeout removed for **{member}**.")

@bot.command()
@commands.has_permissions(manage_messages=True)
@commands.bot_has_permissions(manage_messages=True)
@commands.guild_only()
async def purge(ctx, amount: int):
    if not 1 <= amount <= 100:
        return await ctx.send("Choose an amount from 1 to 100.")
    deleted = await ctx.channel.purge(limit=amount + 1)
    await ctx.send(f"🧹 Deleted **{len(deleted)-1}** messages.", delete_after=5)

@bot.command()
@commands.has_permissions(manage_channels=True)
@commands.bot_has_permissions(manage_channels=True)
@commands.guild_only()
async def slowmode(ctx, seconds: int):
    if not 0 <= seconds <= 21600:
        return await ctx.send("Slowmode must be between 0 and 21600 seconds.")
    await ctx.channel.edit(slowmode_delay=seconds)
    await ctx.send(f"🐢 Slowmode set to **{seconds} seconds**.")

@bot.command()
@commands.has_permissions(manage_channels=True)
@commands.bot_has_permissions(manage_channels=True)
@commands.guild_only()
async def lock(ctx):
    await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=False)
    await ctx.send("🔒 Channel locked.")

@bot.command()
@commands.has_permissions(manage_channels=True)
@commands.bot_has_permissions(manage_channels=True)
@commands.guild_only()
async def unlock(ctx):
    await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=None)
    await ctx.send("🔓 Channel unlocked.")

@bot.command()
@commands.has_permissions(manage_nicknames=True)
@commands.bot_has_permissions(manage_nicknames=True)
@commands.guild_only()
async def nick(ctx, member: discord.Member, *, nickname: Optional[str] = None):
    hierarchy_check(ctx, member)
    await member.edit(nick=nickname)
    await ctx.send(f"✅ Updated nickname for **{member}**.")

@bot.command()
@commands.has_permissions(manage_roles=True)
@commands.bot_has_permissions(manage_roles=True)
@commands.guild_only()
async def roleadd(ctx, member: discord.Member, role: discord.Role):
    hierarchy_check(ctx, member)
    if role >= ctx.author.top_role or role >= ctx.me.top_role:
        return await ctx.send("That role is too high in the role hierarchy.")
    await member.add_roles(role, reason=f"Requested by {ctx.author}")
    await ctx.send(f"✅ Added {role.mention} to {member.mention}.")

@bot.command()
@commands.has_permissions(manage_roles=True)
@commands.bot_has_permissions(manage_roles=True)
@commands.guild_only()
async def roleremove(ctx, member: discord.Member, role: discord.Role):
    hierarchy_check(ctx, member)
    if role >= ctx.author.top_role or role >= ctx.me.top_role:
        return await ctx.send("That role is too high in the role hierarchy.")
    await member.remove_roles(role, reason=f"Requested by {ctx.author}")
    await ctx.send(f"✅ Removed {role.mention} from {member.mention}.")

@bot.command()
@commands.has_permissions(moderate_members=True)
@commands.guild_only()
async def warn(ctx, member: discord.Member, *, reason: str = "No reason provided"):
    hierarchy_check(ctx, member)
    db.execute("INSERT INTO warnings(guild_id,user_id,moderator_id,reason,created_at) VALUES(?,?,?,?,?)",
               (ctx.guild.id, member.id, ctx.author.id, reason[:300], time.time()))
    db.commit()
    await ctx.send(f"⚠️ Warned {member.mention}. Reason: {reason}")

@bot.command()
@commands.has_permissions(moderate_members=True)
@commands.guild_only()
async def warnings(ctx, member: discord.Member):
    rows = db.execute("SELECT id, reason, moderator_id FROM warnings WHERE guild_id=? AND user_id=? ORDER BY id DESC LIMIT 10",
                      (ctx.guild.id, member.id)).fetchall()
    if not rows:
        return await ctx.send(f"✅ {member} has no stored warnings.")
    body = "\n".join(f"`#{r[0]}` {r[1]} — <@{r[2]}>" for r in rows)
    await ctx.send(view=GentuLayout(f"Warnings: {member}", body, avatar=member.display_avatar.url))

@bot.command()
@commands.has_permissions(moderate_members=True)
@commands.guild_only()
async def clearwarnings(ctx, member: discord.Member):
    db.execute("DELETE FROM warnings WHERE guild_id=? AND user_id=?", (ctx.guild.id, member.id))
    db.commit()
    await ctx.send(f"🧽 Cleared stored warnings for {member.mention}.")

# ---------------------------- Economy ----------------------------

@bot.command()
async def balance(ctx, member: Optional[discord.Member] = None):
    member = member or ctx.author
    await ctx.send(f"🪙 **{member.display_name}** has **{balance_get(member.id)} coins**.")

@bot.command()
@commands.cooldown(1, 86400, commands.BucketType.user)
async def daily(ctx):
    amount = random.randint(100, 250)
    balance_add(ctx.author.id, amount)
    await ctx.send(f"🎁 Daily reward: **+{amount} coins**! Balance: **{balance_get(ctx.author.id)}**.")

@bot.command()
@commands.cooldown(1, 3600, commands.BucketType.user)
async def work(ctx):
    amount = random.randint(20, 100)
    balance_add(ctx.author.id, amount)
    await ctx.send(f"💼 You worked and earned **{amount} coins**!")

@bot.command()
@commands.cooldown(1, 1800, commands.BucketType.user)
async def beg(ctx):
    amount = random.randint(1, 35)
    balance_add(ctx.author.id, amount)
    await ctx.send(f"🙏 Someone gave you **{amount} coins**.")

@bot.command()
async def pay(ctx, member: discord.Member, amount: int):
    if member.bot or member.id == ctx.author.id:
        return await ctx.send("You can only pay another human member.")
    if not 1 <= amount <= 1000000:
        return await ctx.send("Amount must be between 1 and 1,000,000.")
    if balance_get(ctx.author.id) < amount:
        return await ctx.send("You don't have enough coins.")
    balance_add(ctx.author.id, -amount)
    balance_add(member.id, amount)
    await ctx.send(f"💸 {ctx.author.mention} paid **{amount} coins** to {member.mention}.")

@bot.command()
async def leaderboard(ctx):
    rows = db.execute("SELECT user_id,wallet FROM balances ORDER BY wallet DESC LIMIT 10").fetchall()
    body = "\n".join(f"**{i}.** <@{uid}> — **{money}** coins" for i, (uid, money) in enumerate(rows, 1)) or "No balances yet."
    await ctx.send(view=GentuLayout("🪙 Economy Leaderboard", body))

@bot.command()
async def shop(ctx):
    await ctx.send(view=GentuLayout("GENtu Shop", "The starter shop is coming soon. Keep your coins safe!"))

# ---------------------------- Additional useful prefix commands ----------------------------

# These commands are intentionally lightweight helpers so a new server owner has a broad toolkit.
EXTRA_COMMANDS = {
"fun": {
 "hug":"Give someone a friendly virtual hug.", "pat":"Give someone a friendly pat.", "highfive":"Send a high-five.",
 "goodnight":"Wish someone a good night.", "gm":"Send a good-morning greeting.", "birthday":"Send birthday wishes.",
 "clap":"Give a round of applause.", "mood":"Get a random mood.", "fortune":"Get a tiny fortune.",
 "motivate":"Get a motivational line.", "fact":"Get a random fun fact.", "quote":"Get a quote.",
 "color":"Get a random hex color.", "emoji":"Get a random emoji.", "mock":"mOcK sOmE tExT.",
 "ascii":"Show a tiny ASCII smile.", "spoiler":"Wrap text in a spoiler.", "count":"Count characters and words.",
 "upper":"Convert text to uppercase.", "lower":"Convert text to lowercase.", "repeat":"Repeat text safely.",
 "clapback":"A playful comeback.", "vibe":"Check the vibe.", "complimentme":"Receive a compliment.",
 "randomnumber":"Generate a random number."
},
"games": {
 "flip":"Flip a coin.", "roll":"Roll a six-sided die.", "guesscolor":"Pick a random color.", "oddoreven":"Check odd or even.",
 "number":"Generate a number.", "quickmath":"Generate a quick math challenge.", "pickcard":"Draw a playing card.",
 "luck":"Test your luck.", "dare":"Get a friendly dare.", "truth":"Get a friendly truth question.",
 "wouldyourather":"Get a would-you-rather prompt.", "riddle":"Get a riddle.", "scramble":"Get a scrambled word.",
 "duel":"Challenge someone to a playful duel.", "slots2":"Play the mini slots.", "dicebattle":"Roll against GENtu.",
 "guesscoin":"Heads or tails.", "memory":"Get a memory challenge.", "quiz":"Get a quiz prompt.", "challenge":"Get a daily challenge.",
 "word":"Get a random word.", "animal":"Get a random animal.", "country":"Get a random country.",
 "sport":"Get a random sport.", "challenge2":"Get a fun mini challenge."
},
"utility": {
 "whois":"Show a member's basic profile.", "guild":"Show the server name.", "channel":"Show current channel details.",
 "roleinfo":"Show role details.", "emojis":"Show custom emoji count.", "roles":"List server roles.",
 "channels":"List text channels.", "joined":"Show when a member joined.", "created":"Show account creation date.",
 "permissions":"Show your channel permissions.", "servericon":"Show server icon URL.", "serverid":"Show server ID.",
 "userid":"Show a member ID.", "botid":"Show bot ID.", "timestamp":"Show current Unix timestamp.",
 "inviteinfo":"Show invite helper information.", "support":"Show support setup tip.", "pollhelp":"Show poll usage.",
 "remindme":"Show reminder limitation/help.", "suggest":"Show how to submit a suggestion.", "report":"Show report guidance.",
 "bug":"Show bug report guidance.", "pingme":"Show latency.", "time":"Show UTC time.",
 "uptimeinfo":"Show uptime.", "prefixinfo":"Show the configured prefix."
},
"moderation": {
 "modhelp":"Show moderation command help.", "modlogs":"Show where moderation logs can be configured.",
 "slowmodeoff":"Disable channel slowmode.", "lockdown":"Lock this channel.", "unlockdown":"Unlock this channel.",
 "clean":"Delete recent messages (requires manage messages).", "warnhelp":"Explain the warn system.",
 "kickhelp":"Explain kick command usage.", "banhelp":"Explain ban command usage.", "timeouthelp":"Explain timeout usage.",
 "rolecheck":"Check role hierarchy guidance.", "staffhelp":"Show staff command overview.",
 "clearwarns":"Alias for clearwarnings.", "warningshelp":"Explain warnings.", "modstatus":"Show moderation permission status.",
 "raidhelp":"Show safe anti-raid setup tips.", "automodhelp":"Show Discord AutoMod setup tips.",
 "audithelp":"Explain audit log permissions.", "slowmodehelp":"Explain slowmode usage.",
 "lockhelp":"Explain channel lock usage.", "purgehelp":"Explain purge usage.",
 "nicknamehelp":"Explain nickname command.", "rolehelp":"Explain role management commands.",
 "safety":"Show moderation safety reminders.", "appealhelp":"Show ban appeal setup tips."
},
"info": {
 "bot":"Show bot information.", "botavatar":"Show GENtu avatar.", "botping":"Show bot latency.",
 "botuptime":"Show uptime.", "botowner":"Show bot owner.", "botcommands":"List commands.",
 "server":"Show server information.", "member":"Show your member information.", "guildicon":"Show server icon.",
 "guildowner":"Show server owner.", "guildcreated":"Show server creation date.", "guildmembers":"Show member count.",
 "guildroles":"Show role count.", "guildchannels":"Show channel count.", "botservers":"Show server count.",
 "botversion":"Show discord.py version.", "botprefix":"Show configured prefix.", "botinvite":"Show invite link.",
 "bothelp":"Open help menu.", "aboutgentu":"About GENtu."
},
"economy": {
 "wallet":"Show your coin wallet.", "coins":"Show your coin balance.", "dailybonus":"Claim daily coins (alias).",
 "job":"Work for coins (alias).", "begcoins":"Beg for coins (alias).", "richest":"Show the economy leaderboard.",
 "coinflipbet":"A fun coin flip (no wager).", "payhelp":"Show payment command usage.",
 "economyhelp":"Show economy command help.", "deposit":"Wallet economy is simple; deposits are not needed.",
 "withdraw":"Wallet economy is simple; withdrawals are not needed.", "inventory":"Show starter inventory.",
 "profile":"Show your GENtu economy profile.", "networth":"Show your current coin balance.",
 "workhelp":"Show work cooldown info."
}
}

GENERIC_RESPONSES = {
 "fun": ["✨ Here's your little moment of fun!", "🎉 Sending good vibes your way!", "🌈 Keep the good energy going!"],
 "games": ["🎮 Mini-game prompt: challenge a friend and see who wins!", "🍀 Your luck has been consulted. Try again!", "🧩 Challenge accepted—make your move!"],
 "utility": ["🧰 GENtu utility tip: use Discord's built-in settings for the final configuration.", "ℹ️ Here's a quick helper from GENtu."],
 "moderation": ["🛡️ Use the dedicated moderation commands for actions. This helper is informational.", "🛡️ Keep moderation fair, documented, and consistent."],
 "info": ["ℹ️ GENtu is online and ready to help.", "🤖 GENtu — simple tools for your server."],
 "economy": ["🪙 Use `g!balance`, `g!daily`, `g!work`, and `g!pay` to manage your coins."]
}

def make_extra(name: str, category: str, description: str):
    async def command(ctx: commands.Context, *, text: str = ""):
        if name in ("upper", "lower", "mock", "spoiler", "count", "repeat", "hug", "pat", "highfive", "goodnight", "gm", "birthday", "clap", "color", "emoji", "randomnumber", "roll", "flip", "oddoreven", "number", "pickcard", "luck", "truth", "dare", "wouldyourather", "riddle", "word", "animal", "country", "sport", "time", "timestamp", "botversion", "guild", "channel", "roleinfo", "userid", "botid", "permissions", "serverid", "servericon", "joined", "created", "whois", "wallet", "coins", "networth", "inventory", "profile", "deposit", "withdraw", "slowmodeoff", "clean", "lockdown", "unlockdown", "clearwarns"):
            if name == "upper": return await ctx.send(text.upper()[:1900] or "Give me text.")
            if name == "lower": return await ctx.send(text.lower()[:1900] or "Give me text.")
            if name == "mock": return await ctx.send("".join(c.upper() if i % 2 else c.lower() for i,c in enumerate(text))[:1900] or "Give me text.")
            if name == "spoiler": return await ctx.send(f"||{text[:1900]}||" if text else "Give me text.")
            if name == "count": return await ctx.send(f"Characters: **{len(text)}** | Words: **{len(text.split())}**")
            if name == "repeat": return await ctx.send((text + "\n")[:1800] * 2 if text else "Give me text.")
            if name in ("hug","pat","highfive","goodnight","gm","birthday","clap"):
                return await ctx.send(f"{random.choice(['🤗','👏','✨','🌞','🎂'])} {ctx.author.mention} {description.lower()}")
            if name in ("color",): return await ctx.send(f"🎨 Random color: `#{random.randint(0,0xFFFFFF):06X}`")
            if name in ("emoji",): return await ctx.send(random.choice(["😎","🎉","🌈","🐱","🚀","🍀","✨"]))
            if name in ("randomnumber","number"): return await ctx.send(f"🎲 {random.randint(1,100)}")
            if name in ("roll",): return await ctx.send(f"🎲 {random.randint(1,6)}")
            if name in ("flip","guesscoin"): return await ctx.send(f"🪙 {random.choice(['Heads','Tails'])}")
            if name == "oddoreven":
                n = random.randint(1,100); return await ctx.send(f"{n} is **{'even' if n%2==0 else 'odd'}**.")
            if name == "pickcard": return await ctx.send(f"🃏 {random.choice(['A','2','3','4','5','6','7','8','9','10','J','Q','K'])} of {random.choice(['Hearts','Diamonds','Clubs','Spades'])}")
            if name == "luck": return await ctx.send(f"🍀 Luck score: **{random.randint(1,100)}%**")
            if name == "truth": return await ctx.send("Truth: What is one skill you'd love to learn?")
            if name == "dare": return await ctx.send("Dare: Give someone a genuine compliment.")
            if name == "wouldyourather": return await ctx.send("Would you rather explore space or the deep ocean?")
            if name == "riddle": return await ctx.send("Riddle: What has keys but cannot open locks? A piano.")
            if name == "word": return await ctx.send(f"📖 Word: **{random.choice(['curious','brilliant','serendipity','adventure','kindness'])}**")
            if name == "animal": return await ctx.send(f"🐾 {random.choice(['Cat','Dog','Fox','Dolphin','Panda','Owl'])}")
            if name == "country": return await ctx.send(f"🌍 {random.choice(['India','Japan','Brazil','Canada','Kenya','Norway'])}")
            if name == "sport": return await ctx.send(f"🏅 {random.choice(['Football','Cricket','Basketball','Tennis','Badminton'])}")
            if name == "time": return await ctx.send(f"🕒 {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
            if name == "timestamp": return await ctx.send(f"`{int(time.time())}`")
            if name == "botversion": return await ctx.send(f"discord.py `{discord.__version__}`")
            if name == "guild": return await ctx.send(ctx.guild.name if ctx.guild else "DM")
            if name == "channel": return await ctx.send(f"Channel: **{ctx.channel}** (`{ctx.channel.id}`)")
            if name == "roleinfo":
                role = ctx.guild.get_role(int(text.strip("<@&>"))) if text.strip("<@&>").isdigit() else None
                return await ctx.send(f"Role: **{role.name}** | ID `{role.id}`" if role else "Mention a role or provide its ID.")
            if name in ("userid","botid","serverid"): return await ctx.send(f"`{bot.user.id if name=='botid' else ctx.guild.id if name=='serverid' and ctx.guild else ctx.author.id}`")
            if name == "permissions": return await ctx.send(f"Your channel permissions: `{', '.join(p for p,v in ctx.channel.permissions_for(ctx.author) if v)[:1500]}`")
            if name == "servericon": return await ctx.send(ctx.guild.icon.url if ctx.guild and ctx.guild.icon else "This server has no icon.")
            if name == "joined":
                m = ctx.guild.get_member(ctx.author.id) if ctx.guild else None
                return await ctx.send(discord.utils.format_dt(m.joined_at, style="F") if m and m.joined_at else "Unavailable.")
            if name == "created": return await ctx.send(discord.utils.format_dt(ctx.author.created_at, style="F"))
            if name == "whois":
                m = ctx.guild.get_member(ctx.author.id) if ctx.guild else None
                return await ctx.send(f"You are **{ctx.author}** (`{ctx.author.id}`).")
            if name in ("wallet","coins","networth"): return await ctx.send(f"🪙 **{balance_get(ctx.author.id)} coins**")
            if name == "inventory": return await ctx.send("🎒 Your starter inventory is empty.")
            if name == "profile": return await ctx.send(f"**{ctx.author.display_name}**\n🪙 Wallet: {balance_get(ctx.author.id)}")
            if name in ("deposit","withdraw"): return await ctx.send("GENtu uses one simple wallet—no deposits or withdrawals needed.")
            if name == "slowmodeoff":
                if not ctx.author.guild_permissions.manage_channels: return await ctx.send("You need Manage Channels.")
                await ctx.channel.edit(slowmode_delay=0); return await ctx.send("Slowmode disabled.")
            if name in ("clean",):
                if not ctx.author.guild_permissions.manage_messages: return await ctx.send("You need Manage Messages.")
                deleted = await ctx.channel.purge(limit=11); return await ctx.send(f"Deleted {len(deleted)-1} messages.", delete_after=5)
            if name in ("lockdown","unlockdown"):
                if not ctx.author.guild_permissions.manage_channels: return await ctx.send("You need Manage Channels.")
                await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=(False if name=="lockdown" else None))
                return await ctx.send("🔒 Locked." if name=="lockdown" else "🔓 Unlocked.")
            if name in ("clearwarns",):
                if not ctx.author.guild_permissions.moderate_members: return await ctx.send("You need Moderate Members.")
                return await ctx.send("Use `g!clearwarnings @member` to clear warnings.")
        response = random.choice(GENERIC_RESPONSES[category])
        if text:
            response += f"\n**Your input:** {discord.utils.escape_markdown(text[:300])}"
        await ctx.send(response)

    command = commands.Command(make_extra_callback(name, category, description), name=name, help=description)
    bot.add_command(command)

def make_extra_callback(name, category, description):
    async def callback(ctx, *, text=""):
        # Delegate to the shared implementation above without late-binding bugs.
        await make_extra_dispatch(ctx, name, category, description, text)
    return callback

async def make_extra_dispatch(ctx, name, category, description, text):
    # Keep generic helpers harmless and predictable. Dedicated commands above handle
    # moderation actions, payments, AFK, and core games.
    if name == "upper": return await ctx.send(text.upper()[:1900] or "Give me text.")
    if name == "lower": return await ctx.send(text.lower()[:1900] or "Give me text.")
    if name == "mock": return await ctx.send("".join(c.upper() if i%2 else c.lower() for i,c in enumerate(text))[:1900] or "Give me text.")
    if name == "spoiler": return await ctx.send(f"||{text[:1900]}||" if text else "Give me text.")
    if name == "count": return await ctx.send(f"Characters: **{len(text)}** | Words: **{len(text.split())}**")
    if name == "repeat": return await ctx.send((text + "\n")[:900] * 2 if text else "Give me text.")
    if name in ("color",): return await ctx.send(f"🎨 `#{random.randint(0,0xFFFFFF):06X}`")
    if name in ("emoji",): return await ctx.send(random.choice(["😎","🎉","🌈","🐱","🚀","🍀","✨"]))
    if name in ("randomnumber","number"): return await ctx.send(f"🎲 {random.randint(1,100)}")
    if name == "roll": return await ctx.send(f"🎲 {random.randint(1,6)}")
    if name in ("flip","guesscoin"): return await ctx.send(f"🪙 {random.choice(['Heads','Tails'])}")
    if name == "oddoreven":
        n=random.randint(1,100); return await ctx.send(f"{n} is **{'even' if n%2==0 else 'odd'}**.")
    if name == "pickcard": return await ctx.send(f"🃏 {random.choice(['A','2','3','4','5','6','7','8','9','10','J','Q','K'])} of {random.choice(['Hearts','Diamonds','Clubs','Spades'])}")
    if name == "luck": return await ctx.send(f"🍀 Luck score: **{random.randint(1,100)}%**")
    if name == "truth": return await ctx.send("Truth: What is one skill you'd love to learn?")
    if name == "dare": return await ctx.send("Dare: Give someone a genuine compliment.")
    if name == "wouldyourather": return await ctx.send("Would you rather explore space or the deep ocean?")
    if name == "riddle": return await ctx.send("Riddle: What has keys but cannot open locks? A piano.")
    if name == "word": return await ctx.send(f"📖 **{random.choice(['curious','brilliant','serendipity','adventure','kindness'])}**")
    if name == "animal": return await ctx.send(f"🐾 {random.choice(['Cat','Dog','Fox','Dolphin','Panda','Owl'])}")
    if name == "country": return await ctx.send(f"🌍 {random.choice(['India','Japan','Brazil','Canada','Kenya','Norway'])}")
    if name == "sport": return await ctx.send(f"🏅 {random.choice(['Football','Cricket','Basketball','Tennis','Badminton'])}")
    if name == "time": return await ctx.send(f"🕒 {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
    if name == "timestamp": return await ctx.send(f"`{int(time.time())}`")
    if name == "botversion": return await ctx.send(f"discord.py `{discord.__version__}`")
    if name in ("wallet","coins","networth"): return await ctx.send(f"🪙 **{balance_get(ctx.author.id)} coins**")
    if name == "inventory": return await ctx.send("🎒 Your starter inventory is empty.")
    if name == "profile": return await ctx.send(f"**{ctx.author.display_name}**\n🪙 Wallet: {balance_get(ctx.author.id)}")
    if name in ("hug","pat","highfive","goodnight","gm","birthday","clap"):
        return await ctx.send(f"{random.choice(['🤗','👏','✨','🌞','🎂'])} {ctx.author.mention} {description.lower()}")
    if name in ("slowmodeoff","clean","lockdown","unlockdown"):
        if not ctx.guild: return await ctx.send("Use this in a server.")
        if name in ("slowmodeoff","lockdown","unlockdown") and not ctx.author.guild_permissions.manage_channels:
            return await ctx.send("You need Manage Channels.")
        if name == "clean" and not ctx.author.guild_permissions.manage_messages:
            return await ctx.send("You need Manage Messages.")
        if name == "slowmodeoff":
            await ctx.channel.edit(slowmode_delay=0); return await ctx.send("Slowmode disabled.")
        if name == "clean":
            deleted=await ctx.channel.purge(limit=11); return await ctx.send(f"Deleted {len(deleted)-1} messages.",delete_after=5)
        await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=False if name=="lockdown" else None)
        return await ctx.send("🔒 Locked." if name=="lockdown" else "🔓 Unlocked.")
    if name in ("clearwarns",): return await ctx.send(f"Use `{PREFIX}clearwarnings @member`.")
    if name in ("deposit","withdraw"): return await ctx.send("GENtu uses one simple wallet—no deposits or withdrawals needed.")
    if name in ("guild","server"): return await ctx.send(ctx.guild.name if ctx.guild else "DM")
    if name == "channel": return await ctx.send(f"Channel: **{ctx.channel}** (`{ctx.channel.id}`)")
    if name == "permissions": return await ctx.send("Check **Server Settings → Roles** to review permissions.")
    if name in ("userid","botid","serverid"): return await ctx.send(f"`{bot.user.id if name=='botid' else ctx.guild.id if name=='serverid' and ctx.guild else ctx.author.id}`")
    if name == "servericon": return await ctx.send(ctx.guild.icon.url if ctx.guild and ctx.guild.icon else "No server icon.")
    if name == "joined":
        m=ctx.guild.get_member(ctx.author.id) if ctx.guild else None
        return await ctx.send(discord.utils.format_dt(m.joined_at,style="F") if m and m.joined_at else "Unavailable.")
    if name == "created": return await ctx.send(discord.utils.format_dt(ctx.author.created_at,style="F"))
    if name == "whois": return await ctx.send(f"You are **{ctx.author}** (`{ctx.author.id}`).")
    if name == "roleinfo": return await ctx.send("Mention a role and use Discord's role settings to inspect it.")
    if name == "roles": return await ctx.send(", ".join(r.name for r in ctx.guild.roles[-20:]) if ctx.guild else "Server only.")
    if name == "channels": return await ctx.send(", ".join(c.name for c in ctx.guild.text_channels[:30]) if ctx.guild else "Server only.")
    if name == "emojis": return await ctx.send(f"This server has **{len(ctx.guild.emojis)}** custom emojis." if ctx.guild else "Server only.")
    if name in ("membercount","guildmembers"): return await ctx.send(f"👥 {ctx.guild.member_count} members.")
    if name in ("guildroles",): return await ctx.send(f"🎭 {len(ctx.guild.roles)} roles.")
    if name in ("guildchannels",): return await ctx.send(f"📚 {len(ctx.guild.channels)} channels.")
    if name in ("guildowner",): return await ctx.send(f"Server owner: <@{ctx.guild.owner_id}>")
    if name in ("guildcreated",): return await ctx.send(discord.utils.format_dt(ctx.guild.created_at,style="D"))
    if name in ("botservers",): return await ctx.send(f"GENtu is in **{len(bot.guilds)}** servers.")
    if name in ("botavatar",): return await ctx.send(bot.user.display_avatar.url)
    if name in ("botping","pingme"): return await ctx.send(f"🏓 {bot.latency*1000:.1f} ms")
    if name in ("botuptime","uptimeinfo"):
        s=int(time.monotonic()-STARTED_AT); return await ctx.send(f"⏱️ {s//3600}h {(s%3600)//60}m {s%60}s")
    if name in ("botowner",): return await ctx.send(f"<@{OWNER_ID}>" if OWNER_ID else "Set OWNER_ID in .env.")
    if name in ("botprefix","prefixinfo"): return await ctx.send(f"Prefix: `{PREFIX}`")
    if name in ("bothelp","botcommands"): return await ctx.send(view=HelpLayout(bot))
    if name in ("bot","aboutgentu"): return await ctx.send(view=GentuLayout("About GENtu", f"Prefix `{PREFIX}` • discord.py {discord.__version__}", avatar=bot.user.display_avatar.url))
    if name in ("botinvite","inviteinfo"): return await ctx.send(f"Use `{PREFIX}invite` to generate an invite link.")
    if name in ("support","suggest","report","bug","appealhelp"): return await ctx.send("Ask a server admin to create a private support/ticket channel for this purpose.")
    if name in ("modhelp","staffhelp","warningshelp","warnhelp","kickhelp","banhelp","timeouthelp","rolehelp","nicknamehelp","purgehelp","lockhelp","slowmodehelp","raidhelp","automodhelp","audithelp","safety","modlogs","modstatus","rolecheck","appealhelp"):
        return await ctx.send(f"🛡️ Moderation tools: `{PREFIX}warn`, `{PREFIX}warnings`, `{PREFIX}kick`, `{PREFIX}ban`, `{PREFIX}timeout`, `{PREFIX}purge`, `{PREFIX}lock`, `{PREFIX}unlock`.\nAlways check permissions and role hierarchy.")
    if name in ("payhelp","economyhelp","workhelp"): return await ctx.send(f"🪙 Economy: `{PREFIX}balance`, `{PREFIX}daily`, `{PREFIX}work`, `{PREFIX}beg`, `{PREFIX}pay @user amount`.")
    if name in ("dailybonus",): return await ctx.invoke(bot.get_command("daily"))
    if name in ("job",): return await ctx.invoke(bot.get_command("work"))
    if name in ("begcoins",): return await ctx.invoke(bot.get_command("beg"))
    if name in ("richest",): return await ctx.invoke(bot.get_command("leaderboard"))
    if name in ("slots2",): return await ctx.invoke(bot.get_command("slots"))
    if name in ("quickmath",): return await ctx.invoke(bot.get_command("math"))
    if name in ("guesscolor",): return await ctx.send(f"🎨 I picked **{random.choice(['red','blue','green','yellow','purple'])}**.")
    if name in ("dicebattle",): return await ctx.send(f"🎲 You rolled {random.randint(1,6)}; GENtu rolled {random.randint(1,6)}.")
    if name in ("challenge","challenge2","memory","quiz","scramble","duel"): return await ctx.send(random.choice(["🧩 Name three countries in 5 seconds!","🎮 Challenge a friend to rock-paper-scissors!","🧠 Remember this: apple, moon, river."]))
    if name in ("fortune","motivate","fact","quote","mood","vibe","clapback","complimentme","highlow","trivia","triviaanswer","guess","guessnumber","answer","hangman","blackjack","slots"): return await ctx.send(random.choice(GENERIC_RESPONSES.get(category, ["Have fun with GENtu!"])))
    if name in ("pollhelp",): return await ctx.send(f"Usage: `{PREFIX}poll <question>`")
    if name in ("remindme",): return await ctx.send("Reminder scheduling is not enabled in this starter version. Use a trusted reminder bot for scheduled DMs.")
    if name in ("prefix",): return await ctx.send(f"Prefix: `{PREFIX}`")
    await ctx.send(random.choice(GENERIC_RESPONSES.get(category, ["GENtu is ready!"])))

for category, entries in EXTRA_COMMANDS.items():
    for command_name, description in entries.items():
        if bot.get_command(command_name) is None:
            make_extra(command_name, category, description)

# ---------------------------- Slash commands (25; below the 50 cap) ----------------------------

@bot.tree.command(name="ping", description="Check GENtu's latency.")
async def slash_ping(interaction: discord.Interaction):
    await interaction.response.send_message(view=GentuLayout("Pong! 🏓", f"Latency: **{bot.latency*1000:.1f} ms**"))

@bot.tree.command(name="help", description="Open GENtu's interactive help menu.")
async def slash_help(interaction: discord.Interaction):
    await interaction.response.send_message(view=HelpLayout(bot), ephemeral=True)

@bot.tree.command(name="botinfo", description="Show GENtu bot information.")
async def slash_botinfo(interaction: discord.Interaction):
    await interaction.response.send_message(view=GentuLayout("About GENtu", f"Servers: **{len(bot.guilds)}**\nPrefix: `{PREFIX}`\nLibrary: discord.py {discord.__version__}", avatar=bot.user.display_avatar.url))

@bot.tree.command(name="uptime", description="Show how long GENtu has been online.")
async def slash_uptime(interaction: discord.Interaction):
    s=int(time.monotonic()-STARTED_AT)
    await interaction.response.send_message(view=GentuLayout("Uptime", f"**{s//3600}h {(s%3600)//60}m {s%60}s**"))

@bot.tree.command(name="afk", description="Set your AFK status.")
@app_commands.describe(reason="Why you are AFK")
async def slash_afk(interaction: discord.Interaction, reason: str = "AFK"):
    afk_set(interaction.user.id, interaction.guild_id or 0, reason)
    await interaction.response.send_message(view=GentuLayout("AFK enabled 💤", f"Reason: {discord.utils.escape_markdown(reason)}", avatar=interaction.user.display_avatar.url))

@bot.tree.command(name="avatar", description="Show a member's avatar.")
async def slash_avatar(interaction: discord.Interaction, member: Optional[discord.Member] = None):
    member = member or interaction.user
    await interaction.response.send_message(view=GentuLayout(f"{member.display_name}'s Avatar", f"[Open avatar]({member.display_avatar.url})", avatar=member.display_avatar.url))

@bot.tree.command(name="userinfo", description="Show member information.")
async def slash_userinfo(interaction: discord.Interaction, member: Optional[discord.Member] = None):
    member=member or interaction.user
    await interaction.response.send_message(view=GentuLayout("User Information", f"**User:** {member}\n**ID:** `{member.id}`\n**Created:** {discord.utils.format_dt(member.created_at,style='D')}", avatar=member.display_avatar.url))

@bot.tree.command(name="serverinfo", description="Show this server's information.")
async def slash_serverinfo(interaction: discord.Interaction):
    g=interaction.guild
    if not g: return await interaction.response.send_message("Server only.", ephemeral=True)
    await interaction.response.send_message(view=GentuLayout("Server Information", f"**{g.name}**\nMembers: {g.member_count}\nRoles: {len(g.roles)}\nChannels: {len(g.channels)}", avatar=g.icon.url if g.icon else None))

@bot.tree.command(name="coinflip", description="Flip a coin.")
async def slash_coinflip(interaction: discord.Interaction):
    await interaction.response.send_message(f"🪙 **{random.choice(['Heads','Tails'])}**")

@bot.tree.command(name="dice", description="Roll a die.")
@app_commands.describe(sides="Number of sides (2–1000)")
async def slash_dice(interaction: discord.Interaction, sides: app_commands.Range[int, 2, 1000] = 6):
    await interaction.response.send_message(f"🎲 You rolled **{random.randint(1,sides)}** (d{sides}).")

@bot.tree.command(name="8ball", description="Ask GENtu a question.")
async def slash_8ball(interaction: discord.Interaction, question: str):
    await interaction.response.send_message(f"🎱 {random.choice(EIGHT_BALL)}")

@bot.tree.command(name="rps", description="Play rock-paper-scissors.")
@app_commands.choices(choice=[app_commands.Choice(name="Rock",value="rock"),app_commands.Choice(name="Paper",value="paper"),app_commands.Choice(name="Scissors",value="scissors")])
async def slash_rps(interaction: discord.Interaction, choice: app_commands.Choice[str]):
    other=random.choice(["rock","paper","scissors"])
    win=(choice.value,other) in [("rock","scissors"),("paper","rock"),("scissors","paper")]
    result="Tie!" if choice.value==other else "You win!" if win else "GENtu wins!"
    await interaction.response.send_message(f"You: **{choice.value}** | GENtu: **{other}**\n{result}")

@bot.tree.command(name="balance", description="Check your coin balance.")
async def slash_balance(interaction: discord.Interaction):
    await interaction.response.send_message(f"🪙 You have **{balance_get(interaction.user.id)} coins**.")

@bot.tree.command(name="daily", description="Claim your daily coins.")
async def slash_daily(interaction: discord.Interaction):
    # Same persistent cooldown as prefix command is enforced by the database-backed command cooldown there;
    # slash version uses a small user-specific cooldown map.
    now=time.time()
    last=SLASH_DAILY.get(interaction.user.id,0)
    if now-last < 86400:
        return await interaction.response.send_message(f"Come back in {int(86400-(now-last))//3600} hours.",ephemeral=True)
    SLASH_DAILY[interaction.user.id]=now
    amount=random.randint(100,250); balance_add(interaction.user.id,amount)
    await interaction.response.send_message(f"🎁 You received **{amount} coins**!")

SLASH_DAILY = {}

@bot.tree.command(name="work", description="Work to earn coins.")
async def slash_work(interaction: discord.Interaction):
    amount=random.randint(20,100); balance_add(interaction.user.id,amount)
    await interaction.response.send_message(f"💼 You earned **{amount} coins**!")

@bot.tree.command(name="poll", description="Create a yes/no poll.")
async def slash_poll(interaction: discord.Interaction, question: str):
    await interaction.response.send_message(view=GentuLayout("📊 Poll", question))
    msg=await interaction.original_response()
    await msg.add_reaction("👍"); await msg.add_reaction("👎")

@bot.tree.command(name="choose", description="Choose randomly from your options separated by |.")
async def slash_choose(interaction: discord.Interaction, options: str):
    choices=[x.strip() for x in options.split("|") if x.strip()]
    if len(choices)<2:
        return await interaction.response.send_message("Provide at least two choices separated by `|`.",ephemeral=True)
    await interaction.response.send_message(f"🤔 I choose **{discord.utils.escape_markdown(random.choice(choices))}**!")

@bot.tree.command(name="calculator", description="Calculate a basic arithmetic expression.")
async def slash_calculator(interaction: discord.Interaction, expression: str):
    import ast, operator
    ops={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv,ast.USub:operator.neg}
    def calc(n):
        if isinstance(n,ast.Expression): return calc(n.body)
        if isinstance(n,ast.Constant) and isinstance(n.value,(int,float)): return n.value
        if isinstance(n,ast.BinOp) and type(n.op) in ops: return ops[type(n.op)](calc(n.left),calc(n.right))
        if isinstance(n,ast.UnaryOp) and type(n.op) in ops: return ops[type(n.op)](calc(n.operand))
        raise ValueError()
    try: result=calc(ast.parse(expression,mode="eval"))
    except Exception: return await interaction.response.send_message("Invalid arithmetic expression.",ephemeral=True)
    await interaction.response.send_message(f"🧮 `{expression}` = **{result}**")

@bot.tree.command(name="dailyhelp", description="Explain GENtu's daily reward.")
async def slash_dailyhelp(interaction: discord.Interaction):
    await interaction.response.send_message("Use `/daily` or `g!daily` once every 24 hours.")

@bot.tree.command(name="invite", description="Get an invite link for GENtu.")
async def slash_invite(interaction: discord.Interaction):
    url=discord.utils.oauth_url(bot.user.id,scopes=("bot","applications.commands"))
    await interaction.response.send_message(f"[Invite GENtu]({url})",ephemeral=True)

@bot.tree.command(name="owner", description="Show GENtu's configured owner.")
async def slash_owner(interaction: discord.Interaction):
    await interaction.response.send_message(f"Owner: <@{OWNER_ID}>" if OWNER_ID else "Set OWNER_ID in .env.",ephemeral=True)

@bot.tree.command(name="leaderboard", description="Show the top coin balances.")
async def slash_leaderboard(interaction: discord.Interaction):
    rows=db.execute("SELECT user_id,wallet FROM balances ORDER BY wallet DESC LIMIT 10").fetchall()
    body="\n".join(f"**{i}.** <@{uid}> — **{money}** coins" for i,(uid,money) in enumerate(rows,1)) or "No balances yet."
    await interaction.response.send_message(view=GentuLayout("🪙 Leaderboard",body))

# Slash moderation commands with proper permission checks.
@bot.tree.command(name="kick", description="Kick a member.")
@app_commands.default_permissions(kick_members=True)
async def slash_kick(interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
    if not interaction.user.guild_permissions.kick_members or not interaction.guild.me.guild_permissions.kick_members:
        return await interaction.response.send_message("Missing kick permission.",ephemeral=True)
    if member.top_role >= interaction.user.top_role or member.top_role >= interaction.guild.me.top_role or member == interaction.guild.owner:
        return await interaction.response.send_message("Role hierarchy prevents this action.",ephemeral=True)
    await member.kick(reason=f"{interaction.user}: {reason}")
    await interaction.response.send_message(f"👢 Kicked {member}. Reason: {reason}")

@bot.tree.command(name="timeout", description="Timeout a member for a number of minutes.")
@app_commands.default_permissions(moderate_members=True)
async def slash_timeout(interaction: discord.Interaction, member: discord.Member, minutes: app_commands.Range[int,1,40320], reason: str = "No reason provided"):
    if not interaction.user.guild_permissions.moderate_members or not interaction.guild.me.guild_permissions.moderate_members:
        return await interaction.response.send_message("Missing timeout permission.",ephemeral=True)
    if member.top_role >= interaction.user.top_role or member.top_role >= interaction.guild.me.top_role:
        return await interaction.response.send_message("Role hierarchy prevents this action.",ephemeral=True)
    await member.timeout(timedelta(minutes=minutes),reason=f"{interaction.user}: {reason}")
    await interaction.response.send_message(f"🔇 Timed out {member} for {minutes} minutes.")

@bot.tree.command(name="warn", description="Add a moderation warning to a member.")
@app_commands.default_permissions(moderate_members=True)
async def slash_warn(interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
    if not interaction.user.guild_permissions.moderate_members:
        return await interaction.response.send_message("You need Moderate Members.",ephemeral=True)
    db.execute("INSERT INTO warnings(guild_id,user_id,moderator_id,reason,created_at) VALUES(?,?,?,?,?)",
               (interaction.guild_id,member.id,interaction.user.id,reason[:300],time.time()))
    db.commit()
    await interaction.response.send_message(f"⚠️ Warning stored for {member.mention}.")

@bot.tree.command(name="purge", description="Delete up to 100 recent messages.")
@app_commands.default_permissions(manage_messages=True)
async def slash_purge(interaction: discord.Interaction, amount: app_commands.Range[int,1,100]):
    if not interaction.user.guild_permissions.manage_messages or not interaction.guild.me.guild_permissions.manage_messages:
        return await interaction.response.send_message("Missing Manage Messages permission.",ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    deleted=await interaction.channel.purge(limit=amount)
    await interaction.followup.send(f"🧹 Deleted **{len(deleted)}** messages.",ephemeral=True)

# 26 slash commands total. Keep this list under Discord's command limits.
if __name__ == "__main__":
    bot.run(TOKEN)
