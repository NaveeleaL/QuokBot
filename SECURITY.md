# Security policy

## Supported versions

Only the [latest release](https://github.com/NaveeleaL/QuokBot/releases/latest) receives fixes. Please update before reporting a problem.

## Reporting a vulnerability

**Please don't open a public issue for security problems.** Report them privately instead:

- **GitHub:** Open the **Security** tab of this repository and click **Report a vulnerability**.
- **Discord:** Send a direct message to **naveelea**.

Please describe what the problem is, how to reproduce it, and what could happen. QuokBot is a hobby project, so it may take a few days to answer, but every report is taken seriously.

## What counts

For example:

- Ways for other websites or programs to control QuokBot or read its data (its interface only listens on `127.0.0.1` and is protected by a session key).
- Ways that login tokens could leak from `account_login.json` or end up somewhere else.
- QuokBot sending data anywhere other than Twitch, 7TV and (if turned on) the GitHub update check.

## Keeping your account safe

- Never share `account_login.json`. Anyone who has it can write in chat as you.
- If you think your tokens leaked, log the account out in QuokBot (Accounts → ⋯ → Log out) and log in again. You can also remove QuokBot under [Twitch → Settings → Connections](https://www.twitch.tv/settings/connections).
- Only download QuokBot from this repository's releases.
