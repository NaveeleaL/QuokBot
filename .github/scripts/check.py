"""Automatic checks for QuokBot (run by GitHub Actions on every push and pull request).

Uses only the Python standard library. Run it locally from the repository root:
    python .github/scripts/check.py
"""
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from html.parser import HTMLParser

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
MIN_PYTHON = (3, 8)
PRIVATE_DATEIEN = ["account_login.json", "settings.json", "statistics.json", "users.json", "click.json",
                   "twitch_login.json", "konten_login.json", "einstellungen.json", "statistik.json", "nutzer.json"]
PLATZHALTER = re.compile(r"\{(\w+)\}")

fehler, hinweise = [], []


def pfad(*teile):
    return os.path.join(WURZEL, *teile)


def python_pruefen():
    for name in ("quokbot.py", "QuokBot.pyw"):
        quelle = open(pfad(name), encoding="utf-8").read()
        try:
            ast.parse(quelle, filename=name, feature_version=MIN_PYTHON)
        except SyntaxError as e:
            fehler.append(f"{name}:{e.lineno}: syntax error or not compatible with Python "
                          f"{MIN_PYTHON[0]}.{MIN_PYTHON[1]}: {e.msg}")
        try:
            compile(quelle, name, "exec")
        except SyntaxError as e:
            fehler.append(f"{name}:{e.lineno}: {e.msg}")


def platzhalter_alias():
    """PLATZHALTER_ALIAS aus quokbot.py: englische Platzhalter-Namen -> interne (z. B. channel -> kanal).
    Uebersetzungen duerfen die Namen in ihrer Sprache verwenden, QuokBot versteht beide."""
    baum = ast.parse(open(pfad("quokbot.py"), encoding="utf-8").read())
    for knoten in baum.body:
        if isinstance(knoten, ast.Assign) and any(getattr(z, "id", "") == "PLATZHALTER_ALIAS" for z in knoten.targets):
            return ast.literal_eval(knoten.value)
    hinweise.append("PLATZHALTER_ALIAS not found in quokbot.py")
    return {}


def sprachen_pruefen():
    alias = platzhalter_alias()
    norm = lambda text: {alias.get(p, p) for p in PLATZHALTER.findall(text)}
    ordner = pfad("languages")
    dateien = {}
    for name in sorted(os.listdir(ordner)):
        if not name.endswith(".json"):
            continue
        try:
            daten = json.load(open(os.path.join(ordner, name), encoding="utf-8"))
        except ValueError as e:
            fehler.append(f"languages/{name}: invalid JSON: {e}")
            continue
        if not isinstance(daten, dict):
            fehler.append(f"languages/{name}: must be a JSON object")
            continue
        for k, v in daten.items():
            if not isinstance(v, str):
                fehler.append(f"languages/{name}: value of {k!r} is not text")
            elif not re.fullmatch(r"@[a-z_]+", k) and norm(k) != norm(v):
                fehler.append(f"languages/{name}: placeholders differ in {k!r} -> {v!r}")
        dateien[name] = {k for k in daten if not re.fullmatch(r"@[a-z_]+", k)}
    if "en.json" not in dateien:
        fehler.append("languages/en.json is missing")
        return
    for name, schluessel in dateien.items():
        if name == "en.json":
            continue
        fehlt = sorted(dateien["en.json"] - schluessel)
        if fehlt:
            hinweise.append(f"languages/{name}: {len(fehlt)} text(s) not translated yet (shown in English), "
                            f"e.g. {fehlt[0]!r}")
        if name == "de.json" and fehlt:
            fehler.append(f"languages/de.json is missing {len(fehlt)} text(s) from en.json, e.g. {fehlt[0]!r}")
        zuviel = sorted(schluessel - dateien["en.json"])
        if zuviel:
            hinweise.append(f"languages/{name}: {len(zuviel)} entries not in en.json, e.g. {zuviel[0]!r}")


class SkriptSammler(HTMLParser):
    """Collects the content of all inline <script> blocks (a real HTML parser instead of a regular expression)."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.skripte, self._im_skript = [], False

    def handle_starttag(self, tag, attrs):
        if tag == "script" and not dict(attrs).get("src"):
            self._im_skript = True
            self.skripte.append("")

    def handle_endtag(self, tag):
        if tag == "script":
            self._im_skript = False

    def handle_data(self, data):
        if self._im_skript:
            self.skripte[-1] += data


def skripte_lesen(datei):
    sammler = SkriptSammler()
    sammler.feed(open(datei, encoding="utf-8").read())
    sammler.close()
    return sammler.skripte


def oberflaeche_pruefen():
    """Checks the JavaScript in quokbot_ui.html for syntax errors (needs Node.js; skipped without it)."""
    skripte = skripte_lesen(pfad("quokbot_ui.html"))
    if not skripte:
        fehler.append("quokbot_ui.html: no <script> found")
        return
    try:
        subprocess.run(["node", "--version"], capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        hinweise.append("Node.js not found, JavaScript syntax check skipped")
        return
    for nr, skript in enumerate(skripte, 1):
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as datei:
            datei.write(skript)
        try:
            ergebnis = subprocess.run(["node", "--check", datei.name], capture_output=True, text=True)
            if ergebnis.returncode:
                fehler.append(f"quokbot_ui.html, script {nr}: JavaScript syntax error:\n"
                              + ergebnis.stderr.replace(datei.name, f"script {nr}").strip())
        finally:
            os.remove(datei.name)


def private_dateien_pruefen():
    for name in PRIVATE_DATEIEN:
        if os.path.exists(pfad(name)):
            fehler.append(f"{name} must never be in the repository (private settings or login data)")
    for name in os.listdir(WURZEL):
        if name.endswith(".log"):
            fehler.append(f"{name}: log files must not be in the repository")


def version_pruefen():
    quelle = open(pfad("quokbot.py"), encoding="utf-8").read()
    if not re.search(r'^VERSION = "\d+\.\d+\.\d+"', quelle, flags=re.M):
        fehler.append('quokbot.py: VERSION = "X.Y.Z" not found')


if __name__ == "__main__":
    for schritt in (python_pruefen, sprachen_pruefen, oberflaeche_pruefen, private_dateien_pruefen, version_pruefen):
        schritt()
    for h in hinweise:
        print("note:", h)
    for f in fehler:
        print("ERROR:", f)
    print("All checks passed." if not fehler else f"{len(fehler)} problem(s) found.")
    sys.exit(1 if fehler else 0)
