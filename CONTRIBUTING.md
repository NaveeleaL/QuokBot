# Contributing to QuokBot

Thanks for wanting to make QuokBot better! Bug reports, ideas, translations and code are all welcome.

## Ways to help

- **Report a bug:** Open an issue and describe what you did, what you expected and what happened instead. The matching lines from `quokbot.log` help a lot. Please remove channel names or other details you don't want to share first.
- **Suggest a feature:** Open an issue and explain what it should do and who it helps. QuokBot is made for **viewers and moderators**, so features for streamers (own giveaways, polls, `!discord` commands for your own channel and so on) usually don't fit.
- **Translate:** Copy `languages/en.json`, rename it (e.g. `fr.json`), translate the values on the right and send a pull request. Keep the keys on the left and placeholders like `{name}` unchanged.
- **Change the code:** Fork the repository, make your change and open a pull request.

## Credits and attribution

QuokBot is licensed under the [GNU GPL v3.0 or later](LICENSE.md) with **additional terms** (section 7). The full text is in [NOTICE.md](NOTICE.md); in short:

- **Add yourself to the credits.** If you change QuokBot's code, add a line with your name and what you did to the `CREDITS` list at the top of `quokbot.py`:

  ```python
  CREDITS = [
      ("Naveelea", "Idea and development"),
      ("YourName", "What you did"),
  ]
  ```

  Your name then appears in the app under **Settings → About and credits**.
- **Keep the existing attributions.** In every copy and modified version, the text **"by Naveelea"** in the header and the **"About and credits"** section with all names must stay visible. Existing credits entries must not be removed or changed. You may rename the program in your own version.
- **Exceptions on request.** If you have reworked QuokBot extensively and would like to adapt these attributions for your version, you can ask Naveelea for written permission on Discord: **naveelea**. Details are in [NOTICE.md](NOTICE.md).

By submitting a pull request, you agree that your contribution is licensed under the same terms.

## Guidelines for code

- **Standard library only.** QuokBot runs with a plain Python installation, without `pip install`. Please don't add external packages.
- **Everything stays local.** QuokBot only talks to Twitch and 7TV, plus GitHub for the update check if the user has agreed to it. No analytics, tracking or uploads of any kind. Anything new that contacts the internet must be opt-in.
- **Each feature is independent.** Every feature has its own channel and its own settings, and never takes values from another feature. An empty channel means the feature is off.
- **Texts are written in English** and translated through the language files:
  - in `quokbot_ui.html`: `tx("English text {placeholder}", { placeholder: value })`
  - in `quokbot.py`: `T("English text {placeholder}", placeholder=value)`
  - static texts in the HTML are translated automatically

  Add every new text to `languages/de.json` (English → German) and `languages/en.json` (English → English).
- **Don't commit personal files.** `settings.json`, `account_login.json`, `statistics.json`, `users.json` and `quokbot.log` contain your settings, login tokens and chat data. The `.gitignore` keeps them out, but please double-check before you commit. **Never share `account_login.json`.**
- **Test your change** with the console version (`quokbot_with_console.bat`), in English and German, and mention in the pull request what you tested.
- **Run the automatic checks** before opening a pull request: `python .github/scripts/check.py` (from the repository folder). They also run on GitHub for every pull request and check the Python and JavaScript syntax, the language files and that no private files are included.

## Code of conduct

Be friendly and respectful. Everyone here works on QuokBot in their free time.
