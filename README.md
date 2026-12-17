<p align="center">
  <img src="assets/logo.svg" alt="QuokBot logo" width="120">
</p>

<h1 align="center">QuokBot</h1>
<p align="center"><b>Your Chat Operator</b><br>
A free Twitch helper for viewers and moderators that runs entirely on your own PC.</p>

<p align="center">
  <img alt="License: GPL v3" src="https://img.shields.io/badge/license-GPLv3-blue">
  <img alt="Platform: Windows" src="https://img.shields.io/badge/platform-Windows-0078D6">
  <img alt="Python 3.8+" src="https://img.shields.io/badge/python-3.8%2B-3776AB">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-none-brightgreen">
</p>

---

QuokBot takes care of the routine work in Twitch chats for you: it sends timed messages, reacts to subs and raids, helps you moderate, joins chat games, tells you when someone mentions you or a channel goes live, and much more. Everything is set up in a clean interface with tabs, and every account gets its own settings.

QuokBot is made for **viewers and moderators**, not for streamers. It always writes with **your own Twitch account**, just like you would.

## Contents

- [Your data stays on your PC](#your-data-stays-on-your-pc)
- [Requirements](#requirements)
- [Installation and start](#installation-and-start)
- [First steps](#first-steps)
- [Features](#features)
- [Settings](#settings)
- [Using your own client ID](#using-your-own-client-id)
- [Permissions QuokBot asks for](#permissions-quokbot-asks-for)
- [Files QuokBot creates](#files-quokbot-creates)
- [Console commands](#console-commands)
- [Translations](#translations)
- [Troubleshooting](#troubleshooting)
- [Use it responsibly](#use-it-responsibly)
- [License and credits](#license-and-credits)

## Your data stays on your PC

QuokBot is a local program. There is **no QuokBot server, no cloud and no account with us**.

- **Runs locally:** QuokBot runs on your PC. Its interface is a small local web page at `http://127.0.0.1:8765` that only your own PC can open.
- **Nothing is uploaded:** Your settings, logins, statistics and notes are stored as files in the QuokBot folder and nowhere else. QuokBot has no analytics, no tracking and no telemetry.
- **No password:** You log in on twitch.tv itself (Twitch device login). QuokBot never sees your Twitch password.
- **Your login token stays with you:** Twitch sends the login token directly to your PC. As far as we know, the owner of the Twitch app (the built-in client ID) can't see who logs in and has no access to your token, your account or your data. If you'd rather not use the built-in app at all, you can [use your own client ID](#using-your-own-client-id).
- **Who QuokBot talks to:** only Twitch (`id.twitch.tv`, `api.twitch.tv`, the Twitch chat and Twitch's emote images) and 7TV (for 7TV emote lists and images). That's it.
- **Update check is opt-in:** On the first start, QuokBot asks whether it may check for updates. Only if you say yes does it ask GitHub (`api.github.com`) on every start and then once an hour for the latest version number of QuokBot. No personal data is sent, and nothing is downloaded or installed automatically. You can turn it off anytime in Settings.
- **Open source:** All of the code is in this repository, so anyone can check what it does.

> [!IMPORTANT]
> `account_login.json` contains your login tokens. Never share this file, and don't upload it anywhere (for example to GitHub). Anyone who has it can write in chat as you until you log out.

## Requirements

- **Windows 10 or 11.** The tray icon, notifications, autostart and shortcuts are Windows features.
- **Python 3.8 or newer** (the latest version is recommended). QuokBot only uses Python's standard library, so there is nothing else to install.
- **Microsoft Edge or Google Chrome** for the app window. Edge is already part of Windows. Without either of them, QuokBot opens in your default browser.

## Installation and start

1. **Install Python** from [python.org](https://www.python.org/downloads/). During setup, tick **"Add python.exe to PATH"**.
2. **Download QuokBot:** Open the [latest release](../../releases/latest), download **`QuokBot-vX.Y.Z.zip`** under "Assets" and extract it into a folder of your choice, for example `C:\QuokBot`. (Not the "Source code" ZIPs; those contain the whole repository including the README.)
3. **Start QuokBot:** Double-click **`QuokBot.pyw`**. QuokBot starts without a console window and opens its interface.
4. On the very first start, QuokBot asks three short questions: which **language** to use (each language asks in its own language), whether it may **check for updates**, and whether it should put a **shortcut on your desktop**. You can change all of this later in Settings.

To start QuokBot **with a console window** (to type commands or look for errors), double-click **`quokbot_with_console.bat`** instead.

If QuokBot is already running, starting it again only brings its window to the front.

**Updating:** Quit QuokBot, download the newest release and copy its files over the old ones. Your settings and logins stay as they are, because the release ZIP doesn't contain any of them.

## First steps

1. Open the **Accounts** tab and click **Add account**.
2. QuokBot shows a short code. Open [twitch.tv/activate](https://www.twitch.tv/activate), log in there as usual and enter the code.
3. Allow access. QuokBot notices it automatically and adds the account.
4. Pick a feature on the left, enter a channel, and turn it on with its switch.

You can add **several accounts**. Each one has its own settings in every feature. Use the account picker at the top to switch between them.

Every feature has its own channel. If a feature has no channel, it's off. Features never borrow settings from each other.

## Features

The tabs on the left light up when a feature is on and turn orange if something needs your attention, for example missing mod rights.

### Overview

One card per feature with its current state: whether it's on, which channel it uses, whether the stream is live, and what it did last. The "Today" card shows the day's statistics at a glance.

### Timer

Writes messages into a channel at random intervals, for example `!points` or `!discord`.

- The timer only writes while the stream is **live** and checks regularly whether it has started.
- You set a minimum and maximum time between messages. QuokBot picks a random time in between.
- **Watched users:** You can name users, such as the streamer's bot. While at least one of them is in chat, QuokBot uses the **standard** messages; otherwise it uses the **fallback** messages. Twitch reports who is in chat with a delay of a few minutes.

### Events

Reacts in chat to **follows, new subs, resubs, gifted subs, bits, raids and watch streaks**.

- For each reaction, you choose the event and, where it makes sense, an amount: **exactly**, **from** a value, or **any amount**. If several reactions match, the most precise one wins; on a tie, chance decides.
- Placeholders fill in the details, for example `{name}`, `{months}`, `{tier}`, `{gifter}`, `{count}`, `{recipients}`, `{bits}`, `{viewers}`, `{streak}` or `{channel}`.
- QuokBot replies with a short random delay (1–3 seconds) and keeps a minimum gap between two reactions.
- Twitch and 7TV emotes can be picked from an emote list.
- Follows are only visible to moderators, so the account must be a mod in that channel to react to follows.
- Watch streaks only show up when a viewer shares their streak in chat.

### Auto-Mod

Moderates a channel based on your own list of terms. **The account must be a moderator there.**

- Three ways a term can match: as a **whole word**, **also inside words**, or **in context** (the words of a phrase in this order, with a few words in between).
- Penalties per term: **delete** the message, **timeout**, **ban**, or **stages**.
- **Stages** escalate with each violation, for example: official Twitch warning → 10-minute timeout → 1-hour timeout. Violations expire after a time you set.
- Exceptions for VIPs (globally or per term), a reason that shows up in Twitch's mod log, and an optional notice in chat such as `@{name}, please mind your language.`
- A **test field** shows what a message would trigger before you rely on it.

### Spam protection

Catches typical spam in a channel. **The account must be a moderator there.** Each rule can be turned on separately and has its own penalty:

- **Links**, with a list of allowed sites (e.g. `clips.twitch.tv`).
- **Spam texts**, optionally only for people writing in the channel for the first time (spam bots almost always do).
- **Caps lock**, not counting emotes.
- **Repeated messages.**
- **Emote spam.**
- **Flooding** (many messages in a short time).

Mods and the streamer are always exempt. VIPs, subs and a list of allowed users can be exempt too. An optional strict mode removes **every link from first-time chatters**, even allowed ones.

### Users

All violations, stages and penalties from Auto-Mod and spam protection, plus the channel's **current Twitch bans**, including those by other mods.

- Lift a ban or timeout, lower a viewer's stage by one, reset or delete their record.
- **Notes:** Add a note to any viewer. QuokBot notifies you when that viewer writes in chat again.

### Mentions

Notifies you when someone mentions **your name** or one of your **keywords** in the chats you choose.

- Ignore list for senders such as `nightbot` or `streamelements`.
- A minimum gap between notifications. Anything that arrives during the pause is summed up in one notification afterwards.
- The tab keeps a list of recent mentions.

### Games and giveaways

Joins chat games and tells you about giveaways.

- **Automatic detection:** When a bot, the streamer or a mod writes something like "Type !join" or "!enter to participate", QuokBot replies with exactly that command, after a random 3–8 seconds. It only reacts to bots, the streamer and mods, never to ordinary viewers.
- **Custom rules:** "When this text appears, reply with that" or "report it as a giveaway". They take priority over automatic detection.
- **Giveaways:** QuokBot notifies you when a giveaway term appears. Joining **bot** giveaways automatically is off by default and only happens when the bot names a command. QuokBot **never answers hashtags** by itself.
- **Chat waves:** For giveaways where the streamer only announces a hashtag verbally, QuokBot notices when many people suddenly write the same `#…` or `!…` and tells you. It never joins in by itself.
- A list of bots, a pause per channel, and a "never send" list for commands QuokBot must never write.

### Live notifications

Tells you when your favorite channels go live. Clicking the notification opens the stream.

- Shows the channels you follow (this needs the follow permission, see below) plus any channels you add by hand.
- Turn notifications on or off per channel with the bell, or for all shown channels at once.
- QuokBot checks every minute and only notifies when a channel goes from offline to live.

### Greeting

Writes a greeting in chat **once per stream** when a channel goes live.

- Picks one of your messages at random, avoiding the same one twice in a row, with a short natural delay.
- Placeholders: `{channel}` and `{game}` (the current category).
- Optionally also greets if QuokBot starts later, up to a number of minutes after the stream started.
- After a stream restart, it greets again only after 3 hours at the earliest.

### Daily commands

Sends commands like `!daily` or `!claim` **once a day** per channel.

- Optionally only while the channel is live, and not before a time of day you choose.
- Several commands in the same channel are sent with a gap between them, with a random wait so it feels natural.
- You can reset a command so it's sent once more on the same day.

### Mod view

Shows a channel's chat live, made for moderating. **The account must be a moderator there.**

- Hover over a message to delete it, time out or ban the person, with a reason that shows up in Twitch's mod log and in Users.
- **First-time chatters** are highlighted with a "New" tag and can be filtered. Optionally, QuokBot notifies you when someone writes for the first time (at most every 10 seconds).

### Statistics

What each account has done with QuokBot, per day and over longer periods:

- Messages **sent by QuokBot**, per feature.
- **Your own messages** per channel (QuokBot's messages aren't counted twice).
- **Live time:** how long the watched channels were live while QuokBot was running.
- **Mod actions.**

QuokBot only counts what it sees itself while it's running.

### Accounts

- Add as many accounts as you like and **drag** them into any order. Account 1 is selected at startup.
- **Pause** an account with its switch: paused accounts don't send anything.
- The **⋯ menu** lets you renew the login without losing any settings, or log out.
- Each account shows how many features are on, and whether any of them has a problem.

## Settings

- **Twitch connection:** an optional [own client ID](#using-your-own-client-id).
- **Startup and window:** start with Windows, start in the tray (no window opens), and whether closing the window quits QuokBot or keeps it running in the tray. Create a desktop shortcut at any time.
- **Notifications:** Windows notifications on or off, with or without sound, plus a test button.
- **Appearance:** light, dark or the system default.
- **Language:** English or German.
- **Updates:** "Check for updates automatically" (off until you agree). If a new version is out, the Settings tab gets an orange dot and the new version is highlighted in orange, with a link to the release page.
- **About and credits:** copyright, license and everyone who has contributed to QuokBot.

## Using your own client ID

QuokBot comes with a built-in client ID, so it works right away. If you'd rather not log in through that Twitch app, you can create your own in a few minutes. It's free.

1. Make sure **two-factor authentication** is turned on for your Twitch account. Twitch requires it to register apps.
2. Open the [Twitch Developer Console](https://dev.twitch.tv/console) and log in.
3. Go to **Applications → Register Your Application** and fill in:
   - **Name:** any name you like (it must be unique on Twitch and must not contain "Twitch"), e.g. `QuokBot yourname`.
   - **OAuth Redirect URLs:** `http://localhost` (QuokBot doesn't use it, but the field is required).
   - **Category:** `Chat Bot`.
   - **Client Type:** **`Public`**. This is important: QuokBot logs in without a client secret, which only works with a public client.
4. Click **Create**, then **Manage** next to your new app and copy the **Client ID**. You don't need a client secret.
5. In QuokBot, open **Settings → Twitch connection**, paste the client ID and click **Apply**.

QuokBot then restarts, and every account has to log in once more. To go back to the built-in client ID, click **Use built-in client ID** in the same place.

> [!NOTE]
> Your own client ID only applies to your QuokBot. Nobody else can see it, and it doesn't give anyone access to your account.

## Permissions QuokBot asks for

When you log in, Twitch shows which permissions QuokBot asks for. Each one is used for a specific feature:

| Permission | What QuokBot uses it for |
|---|---|
| `user:write:chat` | Writing messages in chat (timer, events, greetings, games, daily commands, notices) |
| `user:read:emotes` | Showing your own emotes in the emote picker |
| `user:read:follows` | Listing the channels you follow in the Live tab |
| `user:read:moderated_channels` | Checking in which channels the account is a moderator |
| `moderator:read:followers` | Seeing new follows (only in channels where you're a mod) |
| `moderator:manage:banned_users` | Timeouts, bans and lifting them |
| `moderator:manage:chat_messages` | Deleting messages |
| `moderator:manage:warnings` | Sending official Twitch warnings |

All moderator permissions only work in channels where the account really is a moderator. When a new QuokBot version needs another permission, the affected accounts show a hint to log in again once.

## Files QuokBot creates

Everything is stored in the QuokBot folder:

| File | Contents |
|---|---|
| `settings.json` | All settings of all accounts |
| `account_login.json` | Login tokens. **Keep private!** |
| `statistics.json` | Statistics |
| `users.json` | Violations, penalties and notes (only created once there's data) |
| `quokbot.log` | Log of what QuokBot did (kept small automatically) |
| `quokbot.ico`, `quokbot_logo.png` | Icons, created automatically |

Outside the folder, QuokBot only creates the desktop and autostart shortcuts if you want them, and registers itself in your Windows user profile (`HKEY_CURRENT_USER`) so that notifications show its name and logo and clicking one opens the right tab. It doesn't need admin rights.

**Uninstalling:** Turn off "Start with Windows", quit QuokBot, and delete the folder and the desktop shortcut. The small registration in your Windows user profile does no harm once the folder is gone.

## Console commands

When started with `quokbot_with_console.bat`, you can type these commands:

```text
restart                 restart QuokBot
quit                    quit QuokBot
resettimer [ACCOUNT]    reset the timer to the last rolled time
settimer TIME [ACCOUNT] set the timer: 5 | 1.5 | 90s | 2:30 | 0 (= now)
status                  show the state of all accounts
help                    show this help
```

Without `ACCOUNT`, the first running timer is used.

## Translations

QuokBot is available in **English** and **German**. Language files are in the `languages` folder.

To add a language, copy `languages/en.json`, rename it (e.g. `fr.json`) and translate the values on the right. Keep the keys on the left and placeholders like `{name}` unchanged. Anything missing is shown in English. Pull requests with new languages are welcome!

## Troubleshooting

- **The window doesn't open:** Open `http://127.0.0.1:8765` in your browser. If another program uses port 8765, change `PORT` at the top of `quokbot.py`.
- **"Login expired" or "Needs new login":** Open the ⋯ menu of the account under Accounts and choose **Renew login**. Your settings stay.
- **"Not a moderator":** Auto-Mod, spam protection, the mod view and follow events only work in channels where the account is a mod.
- **No notifications:** Check that notifications are on under Settings and that Windows' "Do not disturb" is off. Use the test button.
- **Something else:** Start QuokBot with `quokbot_with_console.bat` and look at the messages there or in `quokbot.log`.

## Use it responsibly

QuokBot writes with your own account, so you are responsible for what it sends. Please follow the [Twitch Terms of Service](https://www.twitch.tv/p/legal/terms-of-service/) and [Community Guidelines](https://safety.twitch.tv/s/article/Community-Guidelines) and the rules of each channel. Many channels don't like automated messages; ask first if you're unsure, and keep timers and reactions moderate.

QuokBot is not affiliated with or endorsed by Twitch or 7TV.

## License and credits

QuokBot is free software under the **GNU General Public License v3.0 or later**, see [LICENSE.md](LICENSE.md). It comes with no warranty.

Additional terms apply under section 7 of the license: the attribution "by Naveelea" in the header and the "About and credits" section in the settings must be preserved in all copies and modified versions. Details, and how to request an exception for extensively reworked versions, are in [NOTICE.md](NOTICE.md).

**Contributing:** Improvements are welcome! If you change QuokBot's code, add yourself to the `CREDITS` list at the top of `quokbot.py`; your name then appears in the app under "About and credits". See [CONTRIBUTING.md](CONTRIBUTING.md) for details.

Made with ❤️ by **Naveelea**.
