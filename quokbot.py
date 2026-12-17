# ============================================================
#  QuokBot - Your Chat Operator
#  Twitch-Helfer fuer Zuschauer und Moderatoren (frueher "Chime")
#
#  Mehrere Accounts, jeder mit eigenen Einstellungen pro Funktion.
#  Alles wird in der Oberflaeche eingestellt und automatisch in
#  "settings.json" gespeichert, die Logins in "account_login.json".
#  Hier musst du normalerweise nichts aendern.
#
#  Copyright (C) 2026 Naveelea und Mitwirkende (siehe CREDITS unten)
#  Freie Software unter der GNU General Public License, Version 3
#  oder (nach deiner Wahl) jeder spaeteren Version, mit Zusatz-
#  bedingungen nach Abschnitt 7 (Urheber-Nennung, siehe NOTICE.md).
#  OHNE JEDE GEWAEHRLEISTUNG. Lizenztext: LICENSE.md
# ============================================================

VERSION = "1.1.1"                # bei jedem Release erhoehen (1.0.1 Fehlerbehebung, 1.1.0 neue Funktion, 2.0.0 grosser Umbau)

# Namen - jede Stelle einzeln einstellbar
NAME_TITELLEISTE = "QuokBot"       # oberste Fensterleiste (lila)
NAME_KOPFZEILE = "QuokBot"         # in der Oberflaeche neben dem Symbol (dahinter steht immer "by" + URHEBER)
NAME_TRAY = "QuokBot"              # erste Zeile im Tooltip des Tray-Symbols

# Urheber-Nennung und Credits - Pflicht laut Lizenz (siehe NOTICE.md), bitte nicht entfernen.
# "by Naveelea" steht fest in der Kopfzeile. Wer am Code etwas veraendert, darf sich unten in
# CREDITS eintragen (Name, was gemacht wurde). Vorhandene Eintraege bleiben stehen.
URHEBER = "Naveelea"
CREDITS = [
    ("Naveelea", "Idea and development"),
]

# Client-ID der Twitch-App, die QuokBot ab Werk benutzt (oeffentlich, kein Geheimnis).
# Leer = jeder Nutzer muss unter Einstellungen eine eigene eintragen.
# Eine dort eingetragene eigene Client-ID hat immer Vorrang.
STANDARD_CLIENT_ID = "71mrowpx85h1xg9nolczuibxhz8pip"

PORT = 8765                      # Oberflaeche: http://127.0.0.1:8765
OFFLINE_PRUEFEN_MINUTEN = 2      # wie oft geprueft wird, ob ein Stream live ist


import ast
import html
import json
import math
import os
import queue
import random
import re
import secrets
import socket
import socketserver
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ORDNER = os.path.dirname(os.path.abspath(__file__))
LOGIN_DATEI = os.path.join(ORDNER, "account_login.json")
ALT_LOGIN_DATEI = os.path.join(ORDNER, "twitch_login.json")      # Login der Ein-Account-Version
EINSTELLUNGEN_DATEI = os.path.join(ORDNER, "settings.json")
# Fruehere (deutsche) Dateinamen -> neue Namen. QuokBot benennt beim Start selbst um.
UMBENENNEN = [("einstellungen.json", "settings.json"), ("konten_login.json", "account_login.json"),
              ("statistik.json", "statistics.json"), ("nutzer.json", "users.json")]
# Aus der Zeit als "Chime": alte Programmdateien wandern in einen Unterordner, erzeugte Dateien werden neu erstellt.
ALT_CHIME_PROGRAMM = ["chime.py", "chime_ui.html", "Chime.pyw", "chime_with_console.bat", "chime_mit_konsole.bat"]
ALT_CHIME_ERZEUGT = ["chime.ico", "chime_logo.png"]
ALT_CHIME_ORDNER = "old_chime_files"
ALTER_SPRACH_ORDNER = "sprachen"
ALT_DATEI = os.path.join(ORDNER, "twitch_timer_alt.py")
UI_DATEI = os.path.join(ORDNER, "quokbot_ui.html")
ICON_DATEI = os.path.join(ORDNER, "quokbot.ico")
NEUSTART_MARKE = os.path.join(ORDNER, "neustart.flag")
LOG_DATEI = os.path.join(ORDNER, "quokbot.log")
OHNE_KONSOLE = sys.stdout is None   # gestartet mit pythonw (ohne Konsolenfenster)

NEUSTART_CODE = 3                # Signal an die .bat-Datei: bitte neu starten
LAEUFT_SCHON_CODE = 4            # Signal an die .bat-Datei: laeuft bereits, Fenster zu
# Berechtigungen, die QuokBot bei Twitch anfragt. Die Mod-Rechte gelten nur in Kanaelen,
# in denen der Account wirklich Moderator ist (fuer Follows und kommende Mod-Funktionen).
BENOETIGTE_SCOPES = [
    "user:write:chat",                  # Nachrichten schreiben
    "user:read:emotes",                 # eigene Emotes fuer die Emote-Auswahl
    "user:read:moderated_channels",     # pruefen, wo der Account Moderator ist
    "moderator:read:followers",         # Follows sehen (nur als Mod)
    "moderator:manage:banned_users",    # Timeout/Bann (kommender Bad-Word-Filter)
    "moderator:manage:chat_messages",   # Nachrichten loeschen (kommender Spam-Schutz)
    "moderator:manage:warnings",        # offizielle Twitch-Verwarnung (Auto-Mod-Stufen)
    "user:read:follows",                # gefolgte Kanaele fuer die Live-Benachrichtigung
]
SCOPES = " ".join(BENOETIGTE_SCOPES)
TOKEN_URL = "https://id.twitch.tv/oauth2/token"
SITZUNG = secrets.token_urlsafe(24)   # schuetzt die Oberflaeche vor fremden Webseiten

STARTUP_ORDNER = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows",
                              "Start Menu", "Programs", "Startup")
AUTOSTART_LINK = os.path.join(STARTUP_ORDNER, "QuokBot.lnk")

sperre = threading.RLock()        # schuetzt Einstellungen und Logins
einstellungen = None
tokens = {}                       # Konto-ID -> Twitch-Login (Token)
konto_status = {}                 # Konto-ID -> "login_noetig"

protokoll = deque(maxlen=500)
protokoll_sperre = threading.Lock()
protokoll_zaehler = 0


def konto_name(kid):
    k = konto(kid) if kid else None
    if not k:
        return None
    return k["name"] or k["login"] or "Account"


def log(text, kid=None):
    global protokoll_zaehler
    jetzt = datetime.now()
    name = konto_name(kid)
    zeile = f"[{jetzt:%d.%m. %H:%M:%S}] " + (f"[{name}] " if name else "") + text
    if sys.stdout:
        print(zeile, flush=True)
    with protokoll_sperre:
        protokoll_zaehler += 1
        protokoll.append({"id": protokoll_zaehler, "zeit": f"{jetzt:%H:%M:%S}", "text": text, "konto": kid})
        try:   # zusaetzlich in quokbot.log, falls ohne Konsole etwas schiefgeht
            with open(LOG_DATEI, "a", encoding="utf-8") as datei:
                datei.write(zeile + "\n")
        except OSError:
            pass


def log_kuerzen():
    """Haelt quokbot.log klein (behaelt nur das Ende)."""
    try:
        if os.path.getsize(LOG_DATEI) > 1_000_000:
            with open(LOG_DATEI, encoding="utf-8", errors="replace") as datei:
                ende = datei.read()[-200_000:]
            with open(LOG_DATEI, "w", encoding="utf-8") as datei:
                datei.write(ende)
    except OSError:
        pass


# ---------- Einstellungen ----------

TIMER_VORGABE = {
    "aktiv": True,
    "kanal": "",
    "nutzer": [],
    "ersatz_aktiv": True,
    "standard": {"nachrichten": [], "min": 8, "max": 12},
    "ersatz": {"nachrichten": [], "min": 5, "max": 7},
}
APP_VORGABE = {"theme": "system", "im_tray_starten": False, "schliessen_beendet": False, "sprache": "de",
               "benachrichtigungen": True, "ton": True, "updates": None, "sprache_gefragt": False}
EVENT_TYPEN = ("follow", "sub", "resub", "subgift", "bits", "raid", "watchstreak")
OHNE_ANZAHL = ("follow", "sub")          # bei diesen Events gibt es keine Anzahl


def reaktion_norm(r):
    r = r if isinstance(r, dict) else {}
    typ = r.get("typ") if r.get("typ") in EVENT_TYPEN else "sub"
    bedingung = r.get("bedingung") if r.get("bedingung") in ("alle", "genau", "ab") else "alle"
    try:
        anzahl = int(r.get("anzahl"))
        anzahl = anzahl if anzahl >= 1 else None
    except (TypeError, ValueError):
        anzahl = None
    if typ in OHNE_ANZAHL:
        bedingung = "alle"
    return {
        "id": str(r.get("id") or neue_id())[:16],
        "typ": typ,
        "bedingung": bedingung,
        "anzahl": anzahl,
        "text": str(r.get("text", ""))[:500],
        "aktiv": bool(r.get("aktiv", True)),
    }


def events_norm(e):
    e = e if isinstance(e, dict) else {}
    try:
        pause = min(600.0, max(2.0, float(e.get("pause", 5))))
    except (TypeError, ValueError):
        pause = 5.0
    liste = e.get("reaktionen") if isinstance(e.get("reaktionen"), list) else []
    return {
        "aktiv": bool(e.get("aktiv", False)),
        "kanal": kanal_norm(e.get("kanal", "")),
        "pause": pause,
        "reaktionen": [reaktion_norm(r) for r in liste if isinstance(r, dict)][:200],
    }


STRAFEN = ("loeschen", "timeout", "bann", "stufen")
STUFEN_TYPEN = ("verwarnung", "loeschen", "timeout", "bann")
TIMEOUT_MAX = 1209600                    # 14 Tage, mehr erlaubt Twitch nicht
STUFEN_VORGABE = [{"typ": "verwarnung", "dauer": 600}, {"typ": "timeout", "dauer": 600},
                  {"typ": "timeout", "dauer": 86400}, {"typ": "bann", "dauer": 600}]


def dauer_norm(wert, vorgabe=600):
    try:
        return min(TIMEOUT_MAX, max(1, int(wert)))
    except (TypeError, ValueError):
        return vorgabe


def wort_norm(w):
    """Ein Begriff (Wort oder Phrase) des Auto-Mods."""
    w = w if isinstance(w, dict) else {}
    try:
        abstand = min(20, max(0, int(w.get("abstand", 3))))
    except (TypeError, ValueError):
        abstand = 3
    return {
        "id": str(w.get("id") or neue_id())[:16],
        "wort": " ".join(str(w.get("wort", "")).split())[:100],
        "modus": w.get("modus") if w.get("modus") in ("wort", "teil", "kontext") else "wort",
        "abstand": abstand,                     # nur "kontext": so viele Woerter duerfen dazwischen stehen
        "strafe": w.get("strafe") if w.get("strafe") in STRAFEN else "timeout",
        "dauer": dauer_norm(w.get("dauer", 600)),
        "vips_ausnehmen": bool(w.get("vips_ausnehmen", False)),
        "aktiv": bool(w.get("aktiv", True)),
    }


def stufe_norm(s):
    s = s if isinstance(s, dict) else {}
    return {"typ": s.get("typ") if s.get("typ") in STUFEN_TYPEN else "timeout", "dauer": dauer_norm(s.get("dauer", 600))}


def filter_norm(f):
    f = f if isinstance(f, dict) else {}
    liste = f.get("woerter") if isinstance(f.get("woerter"), list) else []
    stufen = [stufe_norm(s) for s in f.get("stufen", STUFEN_VORGABE) if isinstance(s, dict)][:10] \
        if isinstance(f.get("stufen", STUFEN_VORGABE), list) else []
    try:
        verfall = min(3650, max(0, int(f.get("verfall_tage", 30))))
    except (TypeError, ValueError):
        verfall = 30
    return {
        "aktiv": bool(f.get("aktiv", False)),
        "kanal": kanal_norm(f.get("kanal", "")),
        "vips_ausnehmen": bool(f.get("vips_ausnehmen", True)),
        # leer = "Forbidden word" in der eingestellten Sprache (frueher stand hier fest "Unerlaubtes Wort")
        "grund": "" if f.get("grund") == "Unerlaubtes Wort" else str(f.get("grund", ""))[:200],
        "hinweis": str(f.get("hinweis", ""))[:500],
        "woerter": [wort_norm(w) for w in liste if isinstance(w, dict)][:1000],
        "stufen": stufen or [stufe_norm(s) for s in STUFEN_VORGABE],
        "verfall_tage": verfall,              # 0 = Verstoesse verfallen nie
    }


def namen_liste(liste, grenze=200):
    """Liste von Kanal-/Nutzernamen: klein, ohne @ und Doppelte."""
    ergebnis = []
    for n in liste if isinstance(liste, list) else []:
        n = kanal_norm(n)
        if n and n not in ergebnis:
            ergebnis.append(n)
    return ergebnis[:grenze]


def erwaehnungen_norm(e):
    e = e if isinstance(e, dict) else {}
    stichworte = []
    for s in e.get("stichworte", []) if isinstance(e.get("stichworte"), list) else []:
        s = " ".join(str(s).split())[:100]
        if s and s.casefold() not in [x.casefold() for x in stichworte]:
            stichworte.append(s)
    try:
        pause = min(3600, max(0, int(e.get("pause", 30))))
    except (TypeError, ValueError):
        pause = 30
    return {
        "aktiv": bool(e.get("aktiv", False)),
        "kanaele": namen_liste(e.get("kanaele", []), 50),
        "eigener_name": bool(e.get("eigener_name", True)),
        "stichworte": stichworte[:200],
        "ignorieren": namen_liste(e.get("ignorieren", [])),
        "pause": pause,                          # Sekunden zwischen zwei Benachrichtigungen
    }


BEKANNTE_BOTS = ["nightbot", "streamelements", "streamlabs", "moobot", "fossabot", "wizebot", "botrixoficial",
                 "sery_bot", "pokemoncommunitygame", "kofistreambot", "creatisbot", "deepbot", "phantombot", "coebot"]
NIE_SENDEN = ["!discord", "!socials", "!youtube", "!instagram", "!twitter", "!tiktok", "!follow", "!sub", "!prime",
              "!merch", "!donate", "!tip", "!commands", "!lurk", "!uptime", "!followage", "!song", "!sr"]
GIVEAWAY_BEGRIFFE = ["giveaway", "verlosung", "gewinnspiel", "!giveaway", "#giveaway"]


def begriffe_liste(liste, grenze=200, klein=False):
    ergebnis = []
    for s in liste if isinstance(liste, list) else []:
        s = " ".join(str(s).split())[:100]
        if klein:
            s = s.lower()
        if s and s.casefold() not in [x.casefold() for x in ergebnis]:
            ergebnis.append(s)
    return ergebnis[:grenze]


def spielregel_norm(r):
    r = r if isinstance(r, dict) else {}
    return {
        "id": str(r.get("id") or neue_id())[:16],
        "erkennen": " ".join(str(r.get("erkennen", "")).split())[:200],
        "art": r.get("art") if r.get("art") in ("spiel", "giveaway") else "spiel",
        "antwort": str(r.get("antwort", "")).strip()[:500],
        "aktiv": bool(r.get("aktiv", True)),
    }


def zahl_im_bereich(wert, unten, oben, vorgabe):
    try:
        return min(oben, max(unten, int(wert)))
    except (TypeError, ValueError):
        return vorgabe


def spiele_norm(s):
    s = s if isinstance(s, dict) else {}
    regeln = s.get("regeln") if isinstance(s.get("regeln"), list) else []
    return {
        "aktiv": bool(s.get("aktiv", False)),
        "kanaele": namen_liste(s.get("kanaele", []), 50),
        "bots": namen_liste(s.get("bots", BEKANNTE_BOTS)),
        "auto_erkennen": bool(s.get("auto_erkennen", True)),
        "regeln": [spielregel_norm(r) for r in regeln if isinstance(r, dict)][:200],
        "pause": zahl_im_bereich(s.get("pause", 60), 10, 3600, 60),     # Sek. zwischen zwei Antworten pro Kanal
        "nie_senden": begriffe_liste(s.get("nie_senden", NIE_SENDEN), klein=True),
        "giveaway_melden": bool(s.get("giveaway_melden", True)),
        "giveaway_begriffe": begriffe_liste(s.get("giveaway_begriffe", GIVEAWAY_BEGRIFFE)),
        "giveaways_mitmachen": bool(s.get("giveaways_mitmachen", False)),
        "wellen": bool(s.get("wellen", True)),
        "wellen_anzahl": zahl_im_bereich(s.get("wellen_anzahl", 5), 2, 100, 5),
        "wellen_sekunden": zahl_im_bereich(s.get("wellen_sekunden", 30), 5, 600, 30),
    }


SPAM_TEXTE = ["buy followers", "buy viewers", "cheap viewers", "best viewers", "followers, primes and viewers",
              "become famous", "promotion of your channel", "streamboo", "dogehype", "bigfollows", "remove the space",
              "viewers on", "followers and viewers"]
SPAM_STRAFEN = ("loeschen", "verwarnung", "timeout", "bann")


def spam_strafe(d, strafe, dauer):
    d = d if isinstance(d, dict) else {}
    return {"strafe": d.get("strafe") if d.get("strafe") in SPAM_STRAFEN else strafe,
            "dauer": dauer_norm(d.get("dauer", dauer), dauer)}


def spam_norm(s):
    s = s if isinstance(s, dict) else {}

    def teil(name, vorgabe_aktiv, strafe, dauer, **zahlen):
        d = s.get(name) if isinstance(s.get(name), dict) else {}
        ergebnis = {"aktiv": bool(d.get("aktiv", vorgabe_aktiv)), **spam_strafe(d, strafe, dauer)}
        for feld, (unten, oben, vorgabe) in zahlen.items():
            ergebnis[feld] = zahl_im_bereich(d.get(feld, vorgabe), unten, oben, vorgabe)
        return ergebnis, d

    links, d = teil("links", True, "loeschen", 600)
    links["erlaubte_domains"] = begriffe_liste(d.get("erlaubte_domains", ["clips.twitch.tv"]), klein=True)
    texte, d = teil("texte", True, "bann", 600)
    texte["liste"] = begriffe_liste(d.get("liste", SPAM_TEXTE))
    texte["nur_erstschreiber"] = bool(d.get("nur_erstschreiber", False))
    # Erstschreiber strenger: Links immer entfernen (auch erlaubte), Ausnahmen gelten fuer sie nicht
    links["erstschreiber_streng"] = bool(s.get("links", {}).get("erstschreiber_streng", False)) \
        if isinstance(s.get("links"), dict) else False
    return {
        "aktiv": bool(s.get("aktiv", False)),
        "kanal": kanal_norm(s.get("kanal", "")),
        "vips_ausnehmen": bool(s.get("vips_ausnehmen", True)),
        "subs_ausnehmen": bool(s.get("subs_ausnehmen", False)),
        "erlaubt": namen_liste(s.get("erlaubt", [])),
        "hinweis": str(s.get("hinweis", ""))[:500],
        "links": links,
        "texte": texte,
        "caps": teil("caps", True, "loeschen", 60, prozent=(30, 100, 70), mindestlaenge=(5, 500, 15))[0],
        "wiederholung": teil("wiederholung", True, "loeschen", 60, zeichen=(4, 200, 15), woerter=(3, 100, 8))[0],
        "emotes": teil("emotes", False, "loeschen", 60, anzahl=(3, 200, 15))[0],
        "flut": teil("flut", True, "timeout", 60, gleiche=(2, 20, 3), viele=(3, 50, 8), sekunden=(5, 300, 20))[0],
    }


def notizen_norm(n):
    n = n if isinstance(n, dict) else {}
    return {
        "melden": bool(n.get("melden", True)),                          # Benachrichtigung, wenn er wieder schreibt
        "pause_stunden": zahl_im_bereich(n.get("pause_stunden", 6), 0, 168, 6),
    }


def live_norm(l):
    l = l if isinstance(l, dict) else {}
    melden = {}
    for login, an in (l.get("melden") or {}).items() if isinstance(l.get("melden"), dict) else []:
        login = kanal_norm(login)
        if login and isinstance(an, bool):            # None = Eintrag entfernen
            melden[login] = an
    return {
        "aktiv": bool(l.get("aktiv", False)),
        "melden": dict(list(melden.items())[:3000]),   # Kanal -> Benachrichtigung an/aus
        "eigene": [kanal_norm(x) for x in nutzer_norm(l.get("eigene", []))][:500],   # selbst eingetragene Kanaele
    }


def gruss_norm(g):
    g = g if isinstance(g, dict) else {}
    texte = []
    for t in g.get("texte", ["Hey {channel}, have a great stream! <3"]) if isinstance(g.get("texte", []), list) else []:
        t = str(t).strip()[:500]
        if t and t not in texte:
            texte.append(t)
    vmin = zahl_im_bereich(g.get("verzoegerung_min", 20), 0, 1800, 20)
    vmax = zahl_im_bereich(g.get("verzoegerung_max", 90), 0, 1800, 90)
    gesendet = {}
    for login, e in (g.get("gesendet") or {}).items() if isinstance(g.get("gesendet"), dict) else []:
        if isinstance(e, dict) and kanal_norm(login):
            gesendet[kanal_norm(login)] = {"seit": str(e.get("seit", ""))[:40], "zeit": zahl_im_bereich(e.get("zeit", 0), 0, 1e11, 0)}
    return {
        "aktiv": bool(g.get("aktiv", False)),
        "kanaele": [kanal_norm(x) for x in nutzer_norm(g.get("kanaele", []))][:100],
        "texte": texte[:50],
        "verzoegerung_min": min(vmin, vmax), "verzoegerung_max": max(vmin, vmax),   # Sekunden nach dem Live-Gehen
        "spaet_minuten": zahl_im_bereich(g.get("spaet_minuten", 30), 0, 720, 30),  # auch grüßen, wenn QuokBot später startet
        "gesendet": gesendet,                                                      # Kanal -> {seit: Streamstart, zeit}
    }


def taeglich_eintrag_norm(e):
    e = e if isinstance(e, dict) else {}
    ab = str(e.get("ab", "")).strip()
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", ab):
        ab = ""
    return {
        "id": str(e.get("id") or neue_id()),
        "aktiv": bool(e.get("aktiv", True)),
        "kanal": kanal_norm(e.get("kanal", "")),
        "text": str(e.get("text", "")).strip()[:500],
        "nur_live": bool(e.get("nur_live", True)),          # nur senden, wenn der Kanal live ist
        "ab": ab,                                           # fruehestens ab dieser Uhrzeit ("" = egal)
    }


def taeglich_norm(t):
    t = t if isinstance(t, dict) else {}
    eintraege = [taeglich_eintrag_norm(e) for e in t.get("eintraege", []) if isinstance(e, dict)][:100]
    ids = {e["id"] for e in eintraege}
    vmin = zahl_im_bereich(t.get("verzoegerung_min", 30), 0, 1800, 30)
    vmax = zahl_im_bereich(t.get("verzoegerung_max", 120), 0, 1800, 120)
    gesendet = t.get("gesendet") if isinstance(t.get("gesendet"), dict) else {}
    return {
        "aktiv": bool(t.get("aktiv", False)),
        "eintraege": eintraege,
        "verzoegerung_min": min(vmin, vmax), "verzoegerung_max": max(vmin, vmax),
        "gesendet": {i: str(d)[:10] for i, d in gesendet.items() if i in ids},   # Eintrag -> Tag (JJJJ-MM-TT)
    }


def modansicht_norm(m):
    m = m if isinstance(m, dict) else {}
    return {
        "aktiv": bool(m.get("aktiv", False)),
        "kanal": kanal_norm(m.get("kanal", "")),
        "erst_melden": bool(m.get("erst_melden", False)),   # Windows-Benachrichtigung bei Erstschreibern
        "timeout": zahl_im_bereich(m.get("timeout", 600), 1, 1209600, 600),
        "grund": str(m.get("grund", "")).strip()[:200],
    }


def neue_id():
    return secrets.token_hex(4)


def kanal_norm(text):
    return str(text or "").strip().lower().strip("/").rsplit("/", 1)[-1].lstrip("#@")


def nutzer_norm(liste):
    ergebnis = []
    for n in liste if isinstance(liste, list) else []:
        n = str(n).strip().lower().lstrip("@")
        if n and n not in ergebnis:
            ergebnis.append(n)
    return ergebnis


def modus_norm(b, vorgabe):
    b = b if isinstance(b, dict) else {}
    roh = b.get("nachrichten", vorgabe["nachrichten"])
    texte = [str(t).strip()[:500] for t in (roh if isinstance(roh, list) else []) if str(t).strip()]
    try:
        minimum, maximum = float(b.get("min", vorgabe["min"])), float(b.get("max", vorgabe["max"]))
    except (TypeError, ValueError):
        minimum, maximum = vorgabe["min"], vorgabe["max"]
    minimum, maximum = max(0.5, minimum), max(0.5, maximum)
    if maximum < minimum:
        minimum, maximum = maximum, minimum
    return {"nachrichten": texte, "min": minimum, "max": maximum}


def timer_norm(t):
    t = t if isinstance(t, dict) else {}
    return {
        "aktiv": bool(t.get("aktiv", True)),
        "kanal": kanal_norm(t.get("kanal", "")),
        "nutzer": nutzer_norm(t.get("nutzer", [])),
        "ersatz_aktiv": bool(t.get("ersatz_aktiv", True)),
        "standard": modus_norm(t.get("standard"), TIMER_VORGABE["standard"]),
        "ersatz": modus_norm(t.get("ersatz"), TIMER_VORGABE["ersatz"]),
    }


def konto_norm(k):
    return {
        "id": str(k.get("id") or neue_id()),
        "twitch_id": str(k.get("twitch_id") or ""),
        "login": str(k.get("login") or ""),
        "name": str(k.get("name") or ""),
        "aktiv": bool(k.get("aktiv", True)),
        "timer": timer_norm(k.get("timer")),
        "events": events_norm(k.get("events")),
        "filter": filter_norm(k.get("filter")),
        "erwaehnungen": erwaehnungen_norm(k.get("erwaehnungen")),
        "spiele": spiele_norm(k.get("spiele")),
        "spam": spam_norm(k.get("spam")),
        "notizen": notizen_norm(k.get("notizen")),
        "live": live_norm(k.get("live")),
        "gruss": gruss_norm(k.get("gruss")),
        "taeglich": taeglich_norm(k.get("taeglich")),
        "modansicht": modansicht_norm(k.get("modansicht")),
    }


def app_norm(a):
    a = a if isinstance(a, dict) else {}
    theme = a.get("theme", "system")
    sprache = str(a.get("sprache", "en"))             # Englisch ist Standard und Rueckfallebene
    return {
        "theme": theme if theme in ("system", "hell", "dunkel") else "system",
        "im_tray_starten": bool(a.get("im_tray_starten", False)),
        "schliessen_beendet": bool(a.get("schliessen_beendet", False)),
        "sprache": sprache if re.fullmatch(r"[a-z]{2}(-[a-z]{2})?", sprache) else "en",
        "benachrichtigungen": bool(a.get("benachrichtigungen", True)),
        "ton": bool(a.get("ton", True)),
        "desktop_gefragt": bool(a.get("desktop_gefragt", False)),   # Frage nach Desktop-Verknuepfung schon gestellt
        "sprache_gefragt": bool(a.get("sprache_gefragt", False)),   # Sprache beim ersten Start schon gewaehlt
        # Update-Pruefung: None = noch nicht gefragt (Opt-in, vorher fragt QuokBot GitHub nie), dann True/False
        "updates": a.get("updates") if isinstance(a.get("updates"), bool) else None,
    }


SPRACH_ORDNER = os.path.join(ORDNER, "languages")


def dateien_umbenennen():
    """Alte deutsche Dateinamen auf die neuen englischen umstellen (einmalig, beim Start).
    Gibt es beide, gewinnt die alte Datei mit den echten Daten, die neue (leere/Vorlage) wird ersetzt;
    beim Sprachordner werden nur unsere eigenen Dateien ersetzt, eigene Uebersetzungen wandern mit."""
    meldungen = []
    for alt, neu in UMBENENNEN:
        a, n = os.path.join(ORDNER, alt), os.path.join(ORDNER, neu)
        if not os.path.exists(a):
            continue
        try:
            if alt.endswith(".bat") and os.path.exists(n):
                os.remove(a)                       # neue .bat ist schon da, die alte wird nicht mehr gebraucht
            else:
                if os.path.exists(n) and not alt.endswith(".bat"):
                    if not datei_leer(n):
                        continue                   # neue Datei hat schon echte Daten: nichts ueberschreiben
                    os.remove(n)
                os.replace(a, n)
            meldungen.append(f"{alt} -> {neu}")
        except OSError as fehler:
            meldungen.append(f"{alt}: {fehler}")
    alt_ordner = os.path.join(ORDNER, ALTER_SPRACH_ORDNER)
    if os.path.isdir(alt_ordner):
        try:
            if not os.path.isdir(SPRACH_ORDNER):
                os.replace(alt_ordner, SPRACH_ORDNER)
            else:
                for name in os.listdir(alt_ordner):
                    quelle = os.path.join(alt_ordner, name)
                    if os.path.exists(os.path.join(SPRACH_ORDNER, name)):
                        os.remove(quelle)           # mitgelieferte Datei, die neue Version liegt schon in languages
                    else:
                        os.replace(quelle, os.path.join(SPRACH_ORDNER, name))   # eigene Uebersetzung behalten
                os.rmdir(alt_ordner)
            meldungen.append(f"{ALTER_SPRACH_ORDNER}/ -> languages/")
        except OSError as fehler:
            meldungen.append(f"{ALTER_SPRACH_ORDNER}/: {fehler}")
    return meldungen


def registry_zweig_loeschen(pfad):
    """Loescht einen Schluessel unter HKEY_CURRENT_USER samt Unterschluesseln (fehlt er: nichts zu tun)."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, pfad) as schluessel:
            unter = []
            while True:
                try:
                    unter.append(winreg.EnumKey(schluessel, len(unter)))
                except OSError:
                    break
        for name in unter:
            registry_zweig_loeschen(pfad + "\\" + name)
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, pfad)
        return True
    except FileNotFoundError:
        return False


def chime_umzug():
    """Einmaliger Umzug von "Chime" zu "QuokBot" beim Start: alte Programmdateien in einen Unterordner,
    Log mitnehmen, Verknuepfungen (Autostart, Desktop) neu anlegen, alte Windows-Anmeldung entfernen.
    Einstellungen, Logins und Statistik behalten ihre Namen und bleiben unberuehrt."""
    meldungen = []
    alt_log = os.path.join(ORDNER, "chime.log")
    if os.path.exists(alt_log):
        try:
            if os.path.exists(LOG_DATEI):
                with open(alt_log, encoding="utf-8", errors="replace") as alt, open(LOG_DATEI, encoding="utf-8", errors="replace") as neu:
                    inhalt = alt.read() + neu.read()
                with open(LOG_DATEI, "w", encoding="utf-8") as datei:
                    datei.write(inhalt)
                os.remove(alt_log)
            else:
                os.replace(alt_log, LOG_DATEI)
            meldungen.append("chime.log -> quokbot.log")
        except OSError as fehler:
            meldungen.append(f"chime.log: {fehler}")
    for name in ALT_CHIME_ERZEUGT:
        try:
            os.remove(os.path.join(ORDNER, name))
            meldungen.append(f"{name} removed (new logo)")
        except FileNotFoundError:
            pass
        except OSError as fehler:
            meldungen.append(f"{name}: {fehler}")
    for name in ALT_CHIME_PROGRAMM:
        quelle = os.path.join(ORDNER, name)
        if not os.path.exists(quelle):
            continue
        try:
            os.makedirs(os.path.join(ORDNER, ALT_CHIME_ORDNER), exist_ok=True)
            os.replace(quelle, os.path.join(ORDNER, ALT_CHIME_ORDNER, name))
            meldungen.append(f"{name} -> {ALT_CHIME_ORDNER}/{name}")
        except OSError as fehler:
            meldungen.append(f"{name}: {fehler}")
    if os.name != "nt":
        return meldungen
    for wo, alt, neu, argumente in [("Autostart", os.path.join(STARTUP_ORDNER, "Chime.lnk"), AUTOSTART_LINK, " --autostart"),
                                    ("Desktop", os.path.join(desktop_ordner(), "Chime.lnk"),
                                     os.path.join(desktop_ordner(), "QuokBot.lnk"), "")]:
        if not os.path.exists(alt):
            continue
        try:
            verknuepfung_anlegen(neu, argumente)
            if os.path.exists(neu):
                os.remove(alt)
                meldungen.append(f"{wo}: Chime.lnk -> QuokBot.lnk")
        except (OSError, subprocess.SubprocessError) as fehler:
            meldungen.append(f"{wo}: {fehler}")
    try:
        import winreg
        protokoll_alt = "Software\\Classes\\chime"
        try:
            befehl = winreg.QueryValue(winreg.HKEY_CURRENT_USER, protokoll_alt + "\\shell\\open\\command")
        except OSError:
            befehl = ""
        if "chime.py" in befehl and registry_zweig_loeschen(protokoll_alt):   # nur unser eigenes chime://
            meldungen.append("chime:// (Windows registry) removed")
        if registry_zweig_loeschen("Software\\Classes\\AppUserModelId\\Chime.TwitchBot"):
            meldungen.append("Chime.TwitchBot (Windows registry) removed")
    except (ImportError, OSError) as fehler:
        meldungen.append(f"Registry: {fehler}")
    return meldungen


def laeuft_schon():
    """Haelt schon ein anderes QuokBot (oder das alte Chime) den Port? Dann nichts umbenennen (es benutzt die Dateien gerade)."""
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=0.5):
            return True
    except OSError:
        return False


_sprach_dateien = {"zeit": 0.0, "namen": {}}     # Code -> Dateiname in languages/ (kurz zwischengespeichert)


def sprachdatei_pfad(code):
    """Pfad zu languages/<code>.json - nur fuer Dateien, die dort wirklich liegen (sonst None).
    Der Pfad kommt aus der Ordnerliste, nie aus der Anfrage: so kann niemand andere Dateien lesen lassen."""
    if not re.fullmatch(r"[a-z]{2}(-[a-z]{2})?", str(code)):
        return None
    if time.time() - _sprach_dateien["zeit"] > 2:       # T() laeuft sehr oft: Ordner hoechstens alle 2 Sek. lesen
        try:
            _sprach_dateien["namen"] = {n[:-5]: n for n in os.listdir(SPRACH_ORDNER) if n.endswith(".json")}
        except OSError:
            _sprach_dateien["namen"] = {}
        _sprach_dateien["zeit"] = time.time()
    name = _sprach_dateien["namen"].get(str(code))
    return os.path.join(SPRACH_ORDNER, name) if name else None


def sprachdatei_lesen(code):
    """Uebersetzungen aus languages/<code>.json (englischer Text -> Uebersetzung). Fehlt die Datei: leer = Englisch."""
    pfad = sprachdatei_pfad(code)
    if not pfad:
        return {}
    daten = json_lesen(pfad)
    if not isinstance(daten, dict):
        return {}
    # "@sprache", "@info" usw. sind Angaben zur Datei, keine Texte (Texte wie "@{name}, ..." bleiben drin)
    return {str(k): str(v) for k, v in daten.items()
            if not re.fullmatch(r"@[a-z_]+", str(k)) and isinstance(v, (str, int, float))}


_uebersetzung = {"code": None, "stand": None, "texte": {}}


def T(text, /, **werte):                       # "/": ein Platzhalter darf selbst {text} heissen
    """Text in der eingestellten Sprache. Im Code steht Englisch; Platzhalter {name} werden ersetzt.
    Fehlt eine Uebersetzung (oder die Sprachdatei), bleibt der englische Text."""
    code = ((einstellungen or {}).get("app") or {}).get("sprache", "en")
    pfad = sprachdatei_pfad(code)
    try:
        stand = os.path.getmtime(pfad) if pfad else None
    except OSError:
        stand = None
    if _uebersetzung["code"] != code or _uebersetzung["stand"] != stand:   # Sprache oder Datei geaendert
        _uebersetzung.update(code=code, stand=stand, texte=sprachdatei_lesen(code) if stand else {})
    s = _uebersetzung["texte"].get(text, text)
    if werte:
        s = re.sub(r"\{(\w+)\}", lambda m: str(werte[m.group(1)]) if m.group(1) in werte else m.group(0), s)
    return s


# Platzhalter in eigenen Nachrichten: englische Namen gehen genauso wie die deutschen
PLATZHALTER_ALIAS = {"channel": "kanal", "game": "spiel", "months": "monate", "count": "anzahl", "amount": "anzahl",
                     "gifter": "schenker", "recipients": "empfaenger", "recipient": "empfaenger", "tier": "stufe",
                     "viewers": "zuschauer", "term": "begriff", "word": "wort", "penalty": "strafe",
                     "violation": "verstoss", "reason": "grund", "title": "titel"}


def platzhalter_ersetzen(text, werte):
    def ersatz(m):
        k = m.group(1).lower()
        k = PLATZHALTER_ALIAS.get(k, k)
        return str(werte[k]) if k in werte else m.group(0)
    return re.sub(r"\{(\w+)\}", ersatz, text)


def datei_leer(pfad):
    """Fehlt die Datei, ist sie leer oder steht nichts Brauchbares drin?"""
    try:
        if os.path.getsize(pfad) == 0:
            return True
    except OSError:
        return True
    return not json_lesen(pfad)


def erster_start():
    """Allererster Start: Einstellungen, Logins oder Statistik fehlen bzw. sind leer."""
    return any(datei_leer(p) for p in (EINSTELLUNGEN_DATEI, LOGIN_DATEI, STATISTIK_DATEI))


desktop_frage = [False]            # wird in main() gesetzt: Oberflaeche fragt nach der Desktop-Verknuepfung
sprache_frage = [False]            # wird in main() gesetzt: Oberflaeche fragt zuerst nach der Sprache
SPRACH_FRAGE = "Which language should QuokBot use?"
SPRACH_HINWEIS = "You can change this anytime in Settings."


def sprachen_liste():
    """Alle Sprachen im Ordner languages: Code, Name (aus "@sprache") und die Frage in der jeweiligen Sprache.
    Englisch zuerst. Fuer die Sprachauswahl beim ersten Start."""
    sprachen = []
    try:
        namen = sorted(n for n in os.listdir(SPRACH_ORDNER) if n.endswith(".json"))
    except OSError:
        namen = []
    for datei in namen:
        code = datei[:-5]
        if not re.fullmatch(r"[a-z]{2}(-[a-z]{2})?", code):
            continue
        daten = json_lesen(os.path.join(SPRACH_ORDNER, datei))
        daten = daten if isinstance(daten, dict) else {}
        sprachen.append({"code": code, "name": str(daten.get("@sprache") or code),
                         "frage": str(daten.get(SPRACH_FRAGE) or SPRACH_FRAGE),
                         "hinweis": str(daten.get(SPRACH_HINWEIS) or SPRACH_HINWEIS)})
    if not any(s["code"] == "en" for s in sprachen):
        sprachen.append({"code": "en", "name": "English", "frage": SPRACH_FRAGE, "hinweis": SPRACH_HINWEIS})
    sprachen.sort(key=lambda s: (s["code"] != "en", s["name"].casefold()))
    return sprachen


def desktop_frage_beantworten(erstellen):
    desktop_frage[0] = False
    with sperre:
        e = kopie(einstellungen)
        e["app"]["desktop_gefragt"] = True
        speichern(e)
    if erstellen:
        return desktop_link_anlegen()
    log(T("No desktop shortcut wanted (you can create one later in Settings)."))
    return True, ""


def v1_zu_v2(e):
    """Wandelt die Einstellungen der Ein-Account-Version in einen ersten Account um."""
    konto_alt = {
        "id": neue_id(),
        "aktiv": True,
        "timer": {
            "aktiv": True,
            "kanal": e.get("kanal", ""),
            "nutzer": e.get("nutzer", []),
            "ersatz_aktiv": e.get("ersatz_aktiv", True),
            "standard": e.get("standard"),
            "ersatz": e.get("ersatz"),
        },
    }
    return {"version": 2, "client_id": e.get("client_id", ""), "konten": [konto_alt]}


def normalisieren(e):
    e = e if isinstance(e, dict) else {}
    if "version" not in e:
        e = v1_zu_v2(e)
    konten, ids = [], set()
    for k in e.get("konten", []):
        if isinstance(k, dict):
            k = konto_norm(k)
            if k["id"] not in ids:
                ids.add(k["id"])
                konten.append(k)
    return {
        "version": 2,
        "client_id": str(e.get("client_id", "")).strip(),
        "app": app_norm(e.get("app")),
        "konten": konten,
    }


def alte_einstellungen():
    """Uebernimmt die Werte aus einer ganz alten twitch_timer.py (umbenannt in twitch_timer_alt.py)."""
    try:
        with open(ALT_DATEI, encoding="utf-8") as datei:
            baum = ast.parse(datei.read())
    except (OSError, SyntaxError, ValueError):
        return None
    w = {}
    for knoten in baum.body:   # liest nur feste Werte, fuehrt nichts aus
        if isinstance(knoten, ast.Assign) and len(knoten.targets) == 1 and isinstance(knoten.targets[0], ast.Name):
            try:
                w[knoten.targets[0].id] = ast.literal_eval(knoten.value)
            except Exception:
                pass
    if "KANAL" not in w:
        return None
    return {
        "kanal": "" if w.get("KANAL") == "streamername" else w.get("KANAL", ""),
        "client_id": "" if str(w.get("CLIENT_ID", "")).startswith("HIER_") else w.get("CLIENT_ID", ""),
        "nutzer": w.get("NUTZER_LISTE", []),
        "ersatz_aktiv": True,
        "standard": {
            "nachrichten": w.get("STANDARD_NACHRICHTEN", w.get("NACHRICHTEN", ["!cam", "!stats"])),
            "min": w.get("STANDARD_INTERVALL_MIN", w.get("INTERVALL_MIN", 8)),
            "max": w.get("STANDARD_INTERVALL_MAX", w.get("INTERVALL_MAX", 12)),
        },
        "ersatz": {
            "nachrichten": w.get("ERSATZ_NACHRICHTEN", ["!hilfe"]),
            "min": w.get("ERSATZ_INTERVALL_MIN", 5),
            "max": w.get("ERSATZ_INTERVALL_MAX", 7),
        },
    }


def json_schreiben(pfad, daten):
    temp = pfad + ".tmp"
    with open(temp, "w", encoding="utf-8") as datei:
        json.dump(daten, datei, ensure_ascii=False, indent=2)
    os.replace(temp, pfad)


def json_lesen(pfad):
    try:
        with open(pfad, encoding="utf-8") as datei:
            return json.load(datei)
    except (OSError, ValueError):
        return None


def einstellungen_laden():
    global tokens
    tokens = json_lesen(LOGIN_DATEI) or {}
    roh = json_lesen(EINSTELLUNGEN_DATEI)
    if roh is None and os.path.exists(EINSTELLUNGEN_DATEI):
        # Datei kaputt: sicherheitshalber aufheben statt ueberschreiben
        try:
            os.replace(EINSTELLUNGEN_DATEI, EINSTELLUNGEN_DATEI + ".defekt")
        except OSError:
            pass
    if roh is None:
        roh = alte_einstellungen() or {"version": 2}
    migriert = "version" not in roh
    e = normalisieren(roh)
    if migriert and e["konten"]:
        alt_login = json_lesen(ALT_LOGIN_DATEI)
        if alt_login and not tokens:
            tokens = {e["konten"][0]["id"]: alt_login}
            json_schreiben(LOGIN_DATEI, tokens)
    json_schreiben(EINSTELLUNGEN_DATEI, e)
    if migriert:
        log(T("Settings switched to multiple accounts. Your previous account is the first one."))
    return e


def kopie(daten):
    return json.loads(json.dumps(daten))


def konto(kid):
    for k in (einstellungen or {}).get("konten", []):
        if k["id"] == kid:
            return k
    return None


def speichern(e):
    """Uebernimmt neue Einstellungen (normalisiert) und schreibt sie auf die Platte."""
    global einstellungen
    e = normalisieren(e)
    json_schreiben(EINSTELLUNGEN_DATEI, e)
    einstellungen = e
    return e


def tokens_speichern():
    """Schreibt die Logins. Mehrere Versuche, weil z. B. ein Virenscanner die Datei kurz sperren kann und
    ein nicht gespeicherter neuer Login nach dem naechsten Start verloren waere."""
    for versuch in range(5):
        try:
            return json_schreiben(LOGIN_DATEI, tokens)
        except OSError:
            if versuch == 4:
                raise
            time.sleep(0.2)


def client_id():
    """Die Client-ID, mit der QuokBot gerade arbeitet: die eigene aus den Einstellungen, sonst die Standard-ID."""
    return ((einstellungen or {}).get("client_id") or STANDARD_CLIENT_ID).strip()


def einrichtung_ok():
    return bool(client_id() and any(k["id"] in tokens for k in einstellungen["konten"]))


def app_aendern(neu):
    """Allgemeine Einstellungen. Gibt True zurueck, wenn neu gestartet wird."""
    with sperre:
        e = kopie(einstellungen)
        alt_client = e["client_id"]
        if "client_id" in neu:
            e["client_id"] = str(neu["client_id"]).strip()
        e["app"] = app_norm({**e["app"], **{s: neu[s] for s in APP_VORGABE if s in neu}})
        e = speichern(e)
    if "autostart" in neu:
        autostart_setzen(bool(neu["autostart"]))
    if "updates" in neu:
        update_wecker.set()                  # sofort pruefen (oder Stand loeschen, wenn ausgeschaltet)
    if (e["client_id"] or STANDARD_CLIENT_ID) != (alt_client or STANDARD_CLIENT_ID):   # die benutzte ID hat sich geaendert
        log(T("Client ID changed, restarting ..."))
        threading.Timer(0.4, neustarten).start()
        return True
    return False


def konto_aendern(kid, neu):
    """Einstellungen eines Accounts: aktiv und/oder (Teile der) Timer-Einstellungen."""
    with sperre:
        e = kopie(einstellungen)
        k = next((x for x in e["konten"] if x["id"] == kid), None)
        if k is None:
            return False
        vorher = kopie(k)
        if "aktiv" in neu:
            k["aktiv"] = bool(neu["aktiv"])
        t = neu.get("timer")
        if isinstance(t, dict):
            for s in ("aktiv", "kanal", "nutzer", "ersatz_aktiv"):
                if s in t:
                    k["timer"][s] = t[s]
            for s in ("standard", "ersatz"):
                if isinstance(t.get(s), dict):
                    k["timer"][s] = {**k["timer"][s], **t[s]}
        ev = neu.get("events")
        if isinstance(ev, dict):
            for s in ("aktiv", "kanal", "pause", "reaktionen"):
                if s in ev:
                    k["events"][s] = ev[s]
        fi = neu.get("filter")
        if isinstance(fi, dict):
            for s in ("aktiv", "kanal", "vips_ausnehmen", "grund", "hinweis", "woerter", "stufen", "verfall_tage"):
                if s in fi:
                    k["filter"][s] = fi[s]
        er = neu.get("erwaehnungen")
        if isinstance(er, dict):
            for s in ("aktiv", "kanaele", "eigener_name", "stichworte", "ignorieren", "pause"):
                if s in er:
                    k["erwaehnungen"][s] = er[s]
        sp = neu.get("spiele")
        if isinstance(sp, dict):
            for s in spiele_norm({}):
                if s in sp:
                    k["spiele"][s] = sp[s]
        nz = neu.get("notizen")
        if isinstance(nz, dict):
            k["notizen"] = {**k["notizen"], **nz}
        lv = neu.get("live")
        if isinstance(lv, dict):
            if "aktiv" in lv:
                k["live"]["aktiv"] = lv["aktiv"]
            if isinstance(lv.get("eigene"), list):
                k["live"]["eigene"] = lv["eigene"]
            if isinstance(lv.get("melden"), dict):       # einzelne Kanaele umschalten, None entfernt
                k["live"]["melden"] = {**k["live"]["melden"], **lv["melden"]}
        gr = neu.get("gruss")
        if isinstance(gr, dict):
            for s in ("aktiv", "kanaele", "texte", "verzoegerung_min", "verzoegerung_max", "spaet_minuten"):
                if s in gr:
                    k["gruss"][s] = gr[s]
        tg = neu.get("taeglich")
        if isinstance(tg, dict):
            for s in ("aktiv", "eintraege", "verzoegerung_min", "verzoegerung_max"):
                if s in tg:
                    k["taeglich"][s] = tg[s]
            if isinstance(tg.get("gesendet_loeschen"), str):   # "heute nochmal senden"
                k["taeglich"]["gesendet"].pop(tg["gesendet_loeschen"], None)
        ma = neu.get("modansicht")
        if isinstance(ma, dict):
            for s in ("aktiv", "kanal", "erst_melden", "timeout", "grund"):
                if s in ma:
                    k["modansicht"][s] = ma[s]
        sm = neu.get("spam")
        if isinstance(sm, dict):
            for s, wert in sm.items():
                if s in k["spam"]:
                    k["spam"][s] = {**k["spam"][s], **wert} if isinstance(k["spam"][s], dict) and isinstance(wert, dict) else wert
        speichern(e)
        k = konto(kid)
    rechte_wecker.set()                        # neuer Kanal? Mod-Rechte gleich pruefen
    lv = lv_arbeiter.get(kid)
    if lv and "live" in neu:
        lv.wecker.set()                        # neue Kanaele gleich nachschlagen
    ta = tg_arbeiter.get(kid)
    if ta and "taeglich" in neu:
        ta.wecker.set()                        # neuer Befehl: gleich pruefen, ob er faellig ist
    if k["aktiv"] != vorher["aktiv"]:
        log(T("Account activated.") if k["aktiv"] else T("Account paused."), kid)
    if k["timer"]["aktiv"] != vorher["timer"]["aktiv"]:
        log(T("Timer turned on.") if k["timer"]["aktiv"] else T("Timer turned off."), kid)
    if k["timer"]["ersatz_aktiv"] != vorher["timer"]["ersatz_aktiv"]:
        log(T("Fallback mode turned on.") if k["timer"]["ersatz_aktiv"] else T("Fallback mode turned off."), kid)
    if k["timer"]["kanal"] != vorher["timer"]["kanal"] and k["timer"]["kanal"]:
        log(T("Channel changed to {kanal}.", kanal=k["timer"]["kanal"]), kid)
    if k["events"]["aktiv"] != vorher["events"]["aktiv"]:
        log(T("Event reactions turned on.") if k["events"]["aktiv"] else T("Event reactions turned off."), kid)
    if k["spam"]["aktiv"] != vorher["spam"]["aktiv"]:
        log(T("Spam protection turned on.") if k["spam"]["aktiv"] else T("Spam protection turned off."), kid)
    if k["spam"]["kanal"] != vorher["spam"]["kanal"]:
        log(T("Spam protection: channel changed to {kanal}.", kanal=k["spam"]["kanal"]) if k["spam"]["kanal"]
            else T("Spam protection: channel removed, spam protection is idle."), kid)
    if k["spiele"]["aktiv"] != vorher["spiele"]["aktiv"]:
        log(T("Games & giveaways turned on.") if k["spiele"]["aktiv"] else T("Games & giveaways turned off."), kid)
    if k["erwaehnungen"]["aktiv"] != vorher["erwaehnungen"]["aktiv"]:
        log(T("Mentions turned on.") if k["erwaehnungen"]["aktiv"] else T("Mentions turned off."), kid)
    if k["filter"]["aktiv"] != vorher["filter"]["aktiv"]:
        log(T("Auto-Mod turned on.") if k["filter"]["aktiv"] else T("Auto-Mod turned off."), kid)
    if k["filter"]["kanal"] != vorher["filter"]["kanal"]:
        log(T("Auto-Mod: channel changed to {kanal}.", kanal=k["filter"]["kanal"]) if k["filter"]["kanal"]
            else T("Auto-Mod: channel removed, Auto-Mod is idle."), kid)
    if k["events"]["kanal"] != vorher["events"]["kanal"]:
        log(T("Events: channel changed to {kanal}.", kanal=k["events"]["kanal"]) if k["events"]["kanal"]
            else T("Events: channel removed, event reactions are idle."), kid)
    arbeiter_abgleichen()
    return True


# ---------- Twitch-Anfragen ----------

class LoginNoetig(Exception):
    pass


def http(methode, url, formular=None, json_daten=None, token=None):
    """Schickt eine Anfrage und gibt (Statuscode, Antwort als dict) zurueck."""
    kopf = {"User-Agent": "QuokBot"}
    inhalt = None
    if token:
        kopf["Authorization"] = "Bearer " + token
        kopf["Client-Id"] = client_id()
    if json_daten is not None:
        inhalt = json.dumps(json_daten).encode()
        kopf["Content-Type"] = "application/json"
    elif formular is not None:
        inhalt = urllib.parse.urlencode(formular).encode()
    anfrage = urllib.request.Request(url, data=inhalt, headers=kopf, method=methode)
    try:
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            return antwort.status, json.loads(antwort.read() or b"{}")
    except urllib.error.HTTPError as fehler:
        try:
            return fehler.code, json.loads(fehler.read() or b"{}")
        except ValueError:
            return fehler.code, {}


# ---------- Update-Pruefung (Opt-in) ----------
# Nur wenn der Nutzer es erlaubt hat: bei jedem Start und danach stuendlich die Versionsnummer des neuesten Releases
# bei GitHub abfragen. Es wird nichts mitgeschickt ausser der ueblichen Anfrage selbst.

UPDATE_REPO = "NaveeleaL/QuokBot"
UPDATE_URL = f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest"
UPDATE_ABSTAND = 3600
update_stand = {"neu": None, "url": None, "geprueft": None, "fehler": None}
update_wecker = threading.Event()


def version_tupel(text):
    """'v1.2.3' -> (1, 2, 3); None, wenn keine Versionsnummer drinsteht."""
    zahlen = [int(z) for z in re.findall(r"\d+", str(text or ""))[:3]]
    return tuple(zahlen + [0] * (3 - len(zahlen))) if zahlen else None


def update_pruefen():
    try:
        status, daten = http("GET", UPDATE_URL)
    except (OSError, ValueError):
        update_stand.update(geprueft=time.time(), fehler=T("Couldn't reach GitHub. QuokBot will try again later."))
        return
    if status == 404:                        # noch kein Release veroeffentlicht
        update_stand.update(neu=None, url=None, geprueft=time.time(), fehler=None)
        return
    if status != 200:
        update_stand.update(geprueft=time.time(), fehler=T("GitHub isn't responding right now. QuokBot will try again later."))
        return
    tag = str(daten.get("tag_name") or "")
    neueste, eigene = version_tupel(tag), version_tupel(VERSION)
    url = str(daten.get("html_url") or "")
    if not url.startswith(f"https://github.com/{UPDATE_REPO}/"):
        url = f"https://github.com/{UPDATE_REPO}/releases/latest"
    if neueste and eigene and neueste > eigene:
        neu = ".".join(map(str, neueste))
        if update_stand["neu"] != neu:
            log(T("Update available: QuokBot {version}.", version=neu))
        update_stand.update(neu=neu, url=url, geprueft=time.time(), fehler=None)
    else:
        update_stand.update(neu=None, url=None, geprueft=time.time(), fehler=None)


def update_waechter():
    letzte = 0.0
    while True:
        if einstellungen["app"].get("updates") is True:
            if time.time() - letzte >= UPDATE_ABSTAND:
                try:
                    update_pruefen()
                except Exception as fehler:
                    update_stand.update(geprueft=time.time(), fehler=str(fehler))
                letzte = time.time()
        else:                                # aus oder noch nicht gefragt: nichts abfragen, nichts anzeigen
            update_stand.update(neu=None, url=None, geprueft=None, fehler=None)
            letzte = 0.0
        update_wecker.wait(60)             # oft nachsehen, ob die Stunde um ist (auch nach dem Standby)
        update_wecker.clear()


erneuern_sperren = {}             # Konto-ID -> Lock: pro Account erneuert immer nur einer gleichzeitig


def erneuern_sperre(kid):
    with sperre:
        return erneuern_sperren.setdefault(kid, threading.Lock())


def erneuern(kid, abgelehnt):
    """Holt mit dem Refresh-Token einen neuen Zugang (passiert automatisch).
    abgelehnt = der Zugang, den Twitch gerade nicht mehr akzeptiert hat. Jeder Refresh-Token gilt nur EINMAL:
    Merken mehrere Funktionen gleichzeitig, dass der Zugang abgelaufen ist (typisch beim Start), erneuert nur
    die erste. Die anderen warten und nehmen danach deren neuen Zugang."""
    with erneuern_sperre(kid):
        with sperre:
            alt = tokens.get(kid)
        if not alt:
            raise LoginNoetig()
        if alt.get("access_token") != abgelehnt:      # inzwischen schon erneuert oder neu angemeldet
            return alt
        status, t = http("POST", TOKEN_URL, formular={
            "client_id": client_id(),
            "grant_type": "refresh_token",
            "refresh_token": alt.get("refresh_token", ""),
        })
        if status == 429 or status >= 500:            # Stoerung bei Twitch: der Login ist noch gut, spaeter nochmal
            raise RuntimeError(f"Twitch error {status}: {t.get('message', t)}")
        if status != 200:
            log(T("Twitch didn't renew the login ({grund}).", grund=f"{status}: {t.get('message', '?')}"), kid)
            raise LoginNoetig()
        with sperre:
            if tokens.get(kid) is not alt:            # waehrenddessen neu angemeldet oder entfernt: nicht ueberschreiben
                if kid in tokens:
                    return tokens[kid]
                raise LoginNoetig()
            tokens[kid] = t
            try:
                tokens_speichern()
            except OSError as fehler:
                log(T("The renewed login couldn't be saved ({fehler}).", fehler=fehler), kid)
        return t


def erneuern_abwarten():
    """Vor dem Beenden: laeuft gerade eine Erneuerung, erst speichern lassen. Sonst waere der alte Login
    verbraucht und der neue verloren. Die Sperren bleiben zu, damit keine neue Erneuerung mehr beginnt."""
    ende = time.time() + 10
    with sperre:
        sperren = [erneuern_sperren.setdefault(k, threading.Lock()) for k in tokens]
    for s in sperren:
        s.acquire(timeout=max(0, ende - time.time()))


def api(kid, methode, pfad, json_daten=None):
    with sperre:
        t = tokens.get(kid)
    if not t:
        raise LoginNoetig()
    url = "https://api.twitch.tv/helix/" + pfad
    status, d = http(methode, url, json_daten=json_daten, token=t["access_token"])
    if status == 401:
        # Erst den Login erneuern. Klappt das nicht, ist er wirklich abgelaufen (LoginNoetig).
        t = erneuern(kid, t["access_token"])
        status, d = http(methode, url, json_daten=json_daten, token=t["access_token"])
        # Weiterhin 401 trotz frischem Login: keine Berechtigung (z. B. kein Moderator), kein Login-Problem
    if status >= 400:
        raise RuntimeError(f"Twitch error {status}: {d.get('message', d)}")
    return d


def token_scopes(kid):
    """Welche Berechtigungen hat der Login dieses Accounts? (fragt Twitch notfalls einmal)"""
    with sperre:
        t = tokens.get(kid)
    if not t:
        raise LoginNoetig()
    if isinstance(t.get("scope"), list):
        return set(t["scope"])
    for versuch in range(2):
        anfrage = urllib.request.Request("https://id.twitch.tv/oauth2/validate",
                                         headers={"Authorization": "OAuth " + t["access_token"], "User-Agent": "QuokBot"})
        try:
            with urllib.request.urlopen(anfrage, timeout=20) as antwort:
                scopes = json.loads(antwort.read() or b"{}").get("scopes") or []
            break
        except urllib.error.HTTPError as fehler:
            if fehler.code == 401 and versuch == 0:
                t = erneuern(kid, t["access_token"])
                if isinstance(t.get("scope"), list):
                    return set(t["scope"])
                continue
            raise LoginNoetig()
    with sperre:
        if kid in tokens:
            tokens[kid]["scope"] = scopes
            tokens_speichern()
    return set(scopes)


def fehlende_scopes(kid):
    """Berechtigungen, fuer die sich der Account neu anmelden muesste (ohne Twitch zu fragen)."""
    t = tokens.get(kid)
    if not t or not isinstance(t.get("scope"), list):
        return []
    return [s for s in BENOETIGTE_SCOPES if s not in t["scope"]]


nutzer_cache = {}


def nutzer_holen(kid, login):
    """Twitch-Nutzerdaten zu einem Kanalnamen (zwischengespeichert)."""
    login = login.lower()
    if login not in nutzer_cache:
        treffer = api(kid, "GET", "users?login=" + urllib.parse.quote(login))["data"]
        if not treffer:
            return None
        nutzer_cache[login] = treffer[0]
    return nutzer_cache[login]


def nachricht_senden(kid, broadcaster_id, sender_id, text, quelle="Sonstiges"):
    """Schickt eine Chatnachricht. Gibt (gesendet, Grund) zurueck."""
    bot_vormerken(kid, text[:500])       # vorher merken: der Chat zeigt sie evtl. schon, bevor Twitch antwortet
    ergebnis = api(kid, "POST", "chat/messages", json_daten={
        "broadcaster_id": broadcaster_id, "sender_id": sender_id, "message": text[:500],
    })["data"][0]
    if ergebnis.get("is_sent"):
        statistik_zaehlen(kid, "gesendet", quelle)
        return True, None
    return False, (ergebnis.get("drop_reason") or {}).get("message") or T("unknown")


# ---------- Persoenliche Statistik (statistics.json) ----------
# Pro Account und Tag: von QuokBot gesendet (nach Funktion), eigene Nachrichten (nach Kanal),
# Live dabei (Sekunden nach Kanal), Mod-Aktionen (nach Art und Funktion).

STATISTIK_DATEI = os.path.join(ORDNER, "statistics.json")
STATISTIK_TAGE = 400
statistik = {}                     # Konto-ID -> {"JJJJ-MM-TT": {"gesendet": {}, "eigene": {}, "live": {}, "mod": {}, "mod_quelle": {}}}
statistik_sperre = threading.Lock()
statistik_geaendert = [False]
bot_gesendet = {}                # Konto-ID -> deque[(Zeit, Text)]: eigene QuokBot-Nachrichten nicht doppelt zaehlen


def statistik_laden():
    roh = json_lesen(STATISTIK_DATEI)
    with statistik_sperre:
        statistik.clear()
        if isinstance(roh, dict):
            for kid, tage in roh.items():
                if isinstance(tage, dict):
                    statistik[kid] = {t: w for t, w in tage.items() if isinstance(w, dict)}


def statistik_speichern(immer=False):
    with statistik_sperre:
        if not statistik_geaendert[0] and not immer:
            return
        grenze = time.strftime("%Y-%m-%d", time.localtime(time.time() - STATISTIK_TAGE * 86400))
        for tage in statistik.values():
            for t in [t for t in tage if t < grenze]:
                del tage[t]
        daten = kopie(statistik)
        statistik_geaendert[0] = False
    try:
        json_schreiben(STATISTIK_DATEI, daten)
    except OSError as fehler:
        log(T("Statistics couldn't be saved: {fehler}", fehler=fehler))


def statistik_zaehlen(kid, bereich, schluessel, menge=1):
    if not kid or not schluessel:
        return
    tag = time.strftime("%Y-%m-%d")
    with statistik_sperre:
        b = statistik.setdefault(kid, {}).setdefault(tag, {}).setdefault(bereich, {})
        b[schluessel] = b.get(schluessel, 0) + menge
        statistik_geaendert[0] = True


def bot_vormerken(kid, text):
    """Text, den QuokBot gleich sendet: taucht er im Chat auf, ist das keine eigene Nachricht."""
    bot_gesendet.setdefault(kid, deque(maxlen=50)).append((time.time(), " ".join(text.split())))


def statistik_chat(n):
    """Jede Chatnachricht, die QuokBot mitliest: eigene Nachrichten der Accounts zaehlen."""
    for k in (einstellungen or {}).get("konten", []):
        if not k["login"] or k["login"] != n["login"]:
            continue
        text = " ".join(n["text"].split())
        liste = bot_gesendet.get(k["id"]) or deque()
        treffer = next((x for x in liste if x[1] == text and time.time() - x[0] < 60), None)
        if treffer:                            # das hat QuokBot selbst geschrieben, zaehlt schon unter "gesendet"
            liste.remove(treffer)
            continue
        statistik_zaehlen(k["id"], "eigene", n["kanal"])


def statistik_live_ticker():
    """Zaehlt jede Minute, welche Kanaele gerade live sind (Timer-Kanal, Live-Glocke, Gruss-Kanaele)."""
    letzte = time.time()
    while True:
        time.sleep(60)
        jetzt = time.time()
        sekunden = min(180, jetzt - letzte)    # nach Ruhezustand nicht Stunden auf einmal zaehlen
        letzte = jetzt
        try:
            for k in list((einstellungen or {}).get("konten", [])):
                if not k["aktiv"]:
                    continue
                live = set()
                a = arbeiter.get(k["id"])
                if a and a.live:
                    live.add(a.kanal)
                lv = lv_arbeiter.get(k["id"])
                if lv:
                    live |= {x for x in lv.live if k["live"]["melden"].get(x, x in k["live"]["eigene"])}
                ga = gr_arbeiter.get(k["id"])
                if ga:
                    live |= set(ga.live)
                for kanal in live:
                    statistik_zaehlen(k["id"], "live", kanal, int(sekunden))
            statistik_speichern()
        except Exception as fehler:
            log(T("Statistics: {fehler}", fehler=fehler))


def statistik_heute(kid):
    with statistik_sperre:
        t = kopie(statistik.get(kid, {}).get(time.strftime("%Y-%m-%d"), {}))
    return {b: sum(t.get(b, {}).values()) for b in ("gesendet", "eigene", "live", "mod")}


# ---------- Accounts anmelden (Twitch Device-Login) ----------

anmeldung = {"status": None}
anmeldung_stopp = [threading.Event()]


def anmeldung_starten(fuer_konto=None):
    if not client_id():
        anmeldung.clear()
        anmeldung.update(status="fehler", text=T("Please enter the client ID under Settings first."))
        return
    anmeldung_stopp[0].set()
    stopp = threading.Event()
    anmeldung_stopp[0] = stopp
    anmeldung.clear()
    k = konto(fuer_konto) if fuer_konto else None
    anmeldung.update(status="start", konto=fuer_konto, fuer=(k["name"] or k["login"]) if k and k["twitch_id"] else "")
    threading.Thread(target=anmeldung_lauf, args=(stopp, fuer_konto), daemon=True).start()


def anmeldung_abbrechen():
    anmeldung_stopp[0].set()
    anmeldung.clear()
    anmeldung.update(status=None)


def anmeldung_lauf(stopp, fuer_konto):
    cid = client_id()
    status, d = http("POST", "https://id.twitch.tv/oauth2/device",
                     formular={"client_id": cid, "scopes": SCOPES})
    if stopp.is_set():
        return
    if status != 200:
        anmeldung.update(status="fehler", text=T("Twitch rejects the login ({grund}). Is the client ID correct and the app set to 'Public'?", grund=d.get('message', status)))
        return
    ende = time.time() + d["expires_in"]
    anmeldung.update(status="warte", url=d["verification_uri"], code=d["user_code"], ende=ende)
    while not stopp.wait(d.get("interval", 5)):
        if time.time() > ende:
            anmeldung.update(status="fehler", text=T("The code has expired. Please start again."))
            return
        status, t = http("POST", TOKEN_URL, formular={
            "client_id": cid,
            "scopes": SCOPES,
            "device_code": d["device_code"],
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
        })
        if stopp.is_set():
            return
        if status == 200:
            anmeldung_fertig(t, fuer_konto)
            return
        if t.get("message") not in ("authorization_pending", "slow_down"):
            anmeldung.update(status="fehler", text=T("Login failed: {grund}", grund=t.get('message', t)))
            return


def anmeldung_fertig(t, fuer_konto):
    status, u = http("GET", "https://api.twitch.tv/helix/users", token=t["access_token"])
    if status != 200 or not u.get("data"):
        anmeldung.update(status="fehler", text=T("Logged in, but Twitch doesn't return any account data. Please try again."))
        return
    nutzer = u["data"][0]
    ziel_alt = konto(fuer_konto) if fuer_konto else None
    if ziel_alt and ziel_alt["twitch_id"] and ziel_alt["twitch_id"] != nutzer["id"]:
        # Login erneuern fuer Account A, aber im Browser war Account B angemeldet: nichts vermischen
        anmeldung.update(status="fehler", text=T("{ist} was logged in on Twitch, but {soll} should be renewed. Please log in with the right account in the browser (or open the link in a private window) and try again.",
                                                 ist=nutzer['display_name'], soll=ziel_alt['name'] or ziel_alt['login']))
        return
    with sperre:
        e = kopie(einstellungen)
        k = next((x for x in e["konten"] if x["twitch_id"] == nutzer["id"]), None)
        if k is None and fuer_konto:
            ziel = next((x for x in e["konten"] if x["id"] == fuer_konto), None)
            if ziel and not ziel["twitch_id"]:
                k = ziel      # z. B. der uebernommene Account aus der alten Version
        neu = k is None
        if neu:
            k = konto_norm({"timer": TIMER_VORGABE})
            e["konten"].append(k)
        k.update(twitch_id=nutzer["id"], login=nutzer["login"], name=nutzer["display_name"], aktiv=True)
        speichern(e)
        tokens[k["id"]] = t
        tokens_speichern()
        konto_status.pop(k["id"], None)
    anmeldung.clear()
    anmeldung.update(status="fertig", name=nutzer["display_name"], konto=k["id"], erneuert=not neu)
    log(T("Account added.") if neu else T("Account logged in again."), k["id"])
    rechte_vergessen(k["id"])
    arbeiter_abgleichen()


def konto_info_setzen(kid, nutzer):
    """Merkt sich Name und Twitch-ID eines Accounts (z. B. nach der Uebernahme aus der alten Version)."""
    with sperre:
        k = konto(kid)
        if k and (k["twitch_id"], k["login"], k["name"]) != (nutzer["id"], nutzer["login"], nutzer["display_name"]):
            e = kopie(einstellungen)
            for x in e["konten"]:
                if x["id"] == kid:
                    x.update(twitch_id=nutzer["id"], login=nutzer["login"], name=nutzer["display_name"])
            speichern(e)


def konten_sortieren(ids):
    """Neue Reihenfolge der Accounts (Liste von Konto-IDs). Unbekannte IDs werden ignoriert, fehlende hinten angehaengt."""
    with sperre:
        e = kopie(einstellungen)
        nach_id = {k["id"]: k for k in e["konten"]}
        neu = [nach_id.pop(i) for i in ids if isinstance(i, str) and i in nach_id]
        neu += [k for k in e["konten"] if k["id"] in nach_id]
        if [k["id"] for k in neu] == [k["id"] for k in e["konten"]]:
            return
        e["konten"] = neu
        speichern(e)
    log(T("Account order changed: {namen}", namen=", ".join(k["name"] or k["login"] or "?" for k in neu)))


def konto_entfernen(kid):
    name = konto_name(kid)
    with sperre:
        e = kopie(einstellungen)
        e["konten"] = [k for k in e["konten"] if k["id"] != kid]
        speichern(e)
        t = tokens.pop(kid, None)
        tokens_speichern()
        konto_status.pop(kid, None)
    with statistik_sperre:
        statistik.pop(kid, None)               # Statistik gehoert zum Account
        statistik_geaendert[0] = True
    arbeiter_abgleichen()
    if t:   # Zugang auch bei Twitch zurueckziehen (im Hintergrund, Fehler egal)
        threading.Thread(target=http, args=("POST", "https://id.twitch.tv/oauth2/revoke"),
                         kwargs={"formular": {"client_id": client_id(),
                                              "token": t.get("access_token", "")}}, daemon=True).start()
    log(T("Account {name} logged out and removed.", name=name or "").replace("  ", " "))


# ---------- Wer ist im Chat? ----------
# Liest anonym (ohne Account) beim Chatserver mit, wer den Chat betritt
# oder verlaesst. Ein Mitleser pro Kanal, auch wenn mehrere Accounts
# denselben Kanal nutzen. Twitch meldet das mit einiger Verzoegerung.

chats = {}
chats_sperre = threading.Lock()


def beobachtet_in(kanal, name):
    """Ist name in irgendeinem Account, der diesen Kanal nutzt, als beobachteter Nutzer eingetragen?"""
    return any(k["timer"]["kanal"] == kanal and name in k["timer"]["nutzer"]
               for k in (einstellungen or {}).get("konten", []))


def tag_wert(wert):
    """Entschluesselt einen IRC-Tag-Wert (\\s = Leerzeichen usw.)."""
    ersatz = {"s": " ", ":": ";", "\\": "\\", "r": "\r", "n": "\n"}
    teile, i = [], 0
    while i < len(wert):
        if wert[i] == "\\" and i + 1 < len(wert):
            teile.append(ersatz.get(wert[i + 1], wert[i + 1]))
            i += 2
        else:
            teile.append(wert[i])
            i += 1
    return "".join(teile)


def irc_zerlegen(zeile):
    """Zerlegt eine Chatserver-Zeile in (Tags, Absender, Befehl, Parameter, Text)."""
    tags = {}
    if zeile.startswith("@") and " " in zeile:
        roh, zeile = zeile[1:].split(" ", 1)
        for t in roh.split(";"):
            schluessel, _, wert = t.partition("=")
            tags[schluessel] = tag_wert(wert)
    absender = ""
    if zeile.startswith(":") and " " in zeile:
        absender, zeile = zeile[1:].split(" ", 1)
    text = None
    if " :" in zeile:
        zeile, text = zeile.split(" :", 1)
    elif zeile.startswith(":"):
        zeile, text = "", zeile[1:]
    teile = zeile.split()
    befehl = teile[0] if teile else ""
    return tags, absender.split("!")[0], befehl, teile[1:], text


ANONYM_LOGINS = ("ananonymousgifter", "ananonymouscheerer")
STUFEN = {"Prime": "Prime", "1000": "Tier 1", "2000": "Tier 2", "3000": "Tier 3"}


def anzeige(tags, login=""):
    login = (tags.get("login") or login or "").lower()
    if login in ANONYM_LOGINS:
        return T("Anonymous")
    return tags.get("display-name") or login


def zahl(text, vorgabe=0):
    try:
        return int(text)
    except (TypeError, ValueError):
        return vorgabe


class Chat:
    """Liest den Chat eines Kanals anonym mit: Anwesenheit und Events (Subs, Bits, Raids ...)."""

    def __init__(self, kanal):
        self.kanal = kanal
        self.anwesend = set()
        self.bereit = threading.Event()
        self.stopp = threading.Event()
        self.nutzer_zahl = 1
        self.hoerer = []                 # Funktionen, die Events bekommen
        self.nachrichten_hoerer = []     # Funktionen, die jede Chatnachricht bekommen
        self.loesch_hoerer = []          # Funktionen, die geloeschte Nachrichten / Timeouts / Banns erfahren
        self.geschenke = {}              # gesammelte Sub-Geschenke (mehrere auf einmal)
        self.geschenk_sperre = threading.Lock()
        threading.Thread(target=self.laufen, daemon=True).start()

    def da(self, name):
        name = name.lower()
        if not name or name.startswith("justinfan"):     # der anonyme Mitleser selbst
            return
        if name not in self.anwesend:
            self.anwesend.add(name)
            if self.bereit.is_set() and beobachtet_in(self.kanal, name):
                log(T("{name} is now in {kanal}'s chat.", name=name, kanal=self.kanal))

    def melden(self, event):
        event.setdefault("kanal", self.kanal)
        for h in list(self.hoerer):
            try:
                h(dict(event))
            except Exception as fehler:
                log(T("Error while processing an event: {fehler}", fehler=fehler))

    def zeile(self, zeile):
        tags, absender, befehl, parameter, text = irc_zerlegen(zeile)
        if befehl == "PING":
            return "PONG :" + (text or "tmi.twitch.tv")
        if befehl == "353" and text:                    # Liste beim Betreten des Chats
            for name in text.split():
                self.da(name)
        elif befehl == "366":                           # Ende dieser Liste
            self.bereit.set()
            log(T("Chat of {kanal} connected, {n} users visible.", kanal=self.kanal, n=len(self.anwesend)))
        elif befehl == "JOIN":
            self.da(absender)
        elif befehl == "PART":
            name = absender.lower()
            if name in self.anwesend:
                self.anwesend.discard(name)
                if beobachtet_in(self.kanal, name):
                    log(T("{name} left {kanal}'s chat.", name=name, kanal=self.kanal))
        elif befehl == "PRIVMSG":
            self.da(absender)
            if not self.eigener_kanal(tags):
                return None
            if tags.get("bits"):
                self.melden({"typ": "bits", "name": anzeige(tags, absender), "anzahl": zahl(tags["bits"])})
            text = text or ""
            if text.startswith("\x01ACTION ") and text.endswith("\x01"):   # /me-Nachricht
                text = text[8:-1]
            # Twitch-Emotes stehen als Positionen im Tag "emotes" (z. B. 25:0-4,12-16/1902:6-10)
            bereiche = []
            for teil in tags.get("emotes", "").split("/"):
                for b in teil.partition(":")[2].split(","):
                    von, _, bis = b.partition("-")
                    if von.isdigit() and bis.isdigit():
                        bereiche.append((int(von), int(bis)))
            ohne = list(text)
            for von, bis in bereiche:
                ohne[von:bis + 1] = [" "] * (bis + 1 - von)
            nachricht = {
                "id": tags.get("id", ""), "user_id": tags.get("user-id", ""), "login": absender.lower(), "kanal": self.kanal,
                "name": tags.get("display-name") or absender, "text": text,
                "abzeichen": {b.split("/")[0] for b in tags.get("badges", "").split(",") if b},
                "erstschreiber": tags.get("first-msg") == "1",
                "emote_anzahl": len(bereiche), "text_ohne_emotes": "".join(ohne)[:len(text)],
                "farbe": tags.get("color", ""),
                # Twitch-Emotes dieser Nachricht (Name -> ID), auch fremde Abo-Emotes, fuer die Mod-Ansicht
                "emotes": {text[von:bis + 1]: teil.partition(":")[0] for teil in tags.get("emotes", "").split("/")
                           for von, bis in [tuple(map(int, b.split("-"))) for b in teil.partition(":")[2].split(",")
                                            if re.fullmatch(r"\d+-\d+", b)]},
            }
            try:
                statistik_chat(nachricht)
            except Exception as fehler:
                log(T("Statistics: {fehler}", fehler=fehler))
            for h in list(self.nachrichten_hoerer):
                try:
                    h(dict(nachricht))
                except Exception as fehler:
                    log(T("Error while processing a message: {fehler}", fehler=fehler))
        elif befehl == "USERNOTICE" and self.eigener_kanal(tags):
            self.usernotice(tags)
        elif befehl in ("CLEARMSG", "CLEARCHAT"):        # ein Mod hat geloescht / gesperrt
            ereignis = {"art": "nachricht", "id": tags.get("target-msg-id", "")} if befehl == "CLEARMSG" else \
                {"art": "nutzer", "user_id": tags.get("target-user-id", ""), "dauer": zahl(tags.get("ban-duration"))} \
                if tags.get("target-user-id") else {"art": "alles"}
            for h in list(self.loesch_hoerer):
                try:
                    h(ereignis)
                except Exception as fehler:
                    log(T("Error while processing a deletion: {fehler}", fehler=fehler))
        elif befehl == "RECONNECT":
            return "RECONNECT"
        return None

    @staticmethod
    def eigener_kanal(tags):
        # Im "geteilten Chat" mehrerer Streamer kommen auch Events der anderen Kanaele an
        quelle = tags.get("source-room-id")
        return not quelle or quelle == tags.get("room-id")

    def usernotice(self, tags):
        art = tags.get("msg-id", "")
        name = anzeige(tags)
        stufe = T(STUFEN.get(tags.get("msg-param-sub-plan", ""), ""))
        if art == "sub":
            self.melden({"typ": "sub", "name": name, "anzahl": 1, "stufe": stufe})
        elif art == "resub":
            self.melden({"typ": "resub", "name": name, "stufe": stufe,
                         "anzahl": zahl(tags.get("msg-param-cumulative-months"), 1)})
        elif art == "raid":
            self.melden({"typ": "raid", "name": tags.get("msg-param-displayName") or name,
                         "anzahl": zahl(tags.get("msg-param-viewerCount"))})
        elif art == "viewermilestone":
            # Watch-Streak, den der Zuschauer im Chat teilt. Andere Meilensteine (Kategorie) ignorieren.
            kategorie = tags.get("msg-param-category", "")
            if kategorie and kategorie != "watch-streak":
                return
            n = zahl(tags.get("msg-param-value"))
            if n < 1:                                # Rueckfall: Zahl aus dem Systemtext von Twitch
                treffer = re.search(r"\d+", tags.get("system-msg", ""))
                n = int(treffer.group()) if treffer else 0
            if n >= 1:
                self.melden({"typ": "watchstreak", "name": name, "anzahl": n})
        elif art == "submysterygift":
            # Mehrere Subs auf einmal: die einzelnen Empfaenger kommen gleich danach
            schluessel = tags.get("msg-param-community-gift-id") or "von:" + (tags.get("login") or "")
            with self.geschenk_sperre:
                self.geschenke[schluessel] = {"schenker": name, "anzahl": zahl(tags.get("msg-param-mass-gift-count"), 1),
                                              "empfaenger": [], "stufe": stufe, "login": tags.get("login") or ""}
            threading.Timer(4, self.geschenk_fertig, args=(schluessel,)).start()
        elif art == "subgift":
            empfaenger = tags.get("msg-param-recipient-display-name") or tags.get("msg-param-recipient-user-name", "")
            gift_id = tags.get("msg-param-community-gift-id")
            with self.geschenk_sperre:
                schluessel = gift_id if gift_id in self.geschenke else "von:" + (tags.get("login") or "")
                g = self.geschenke.get(schluessel)
                if g:
                    g["empfaenger"].append(empfaenger)
                    voll = len(g["empfaenger"]) >= g["anzahl"]
            if g:
                if voll:
                    self.geschenk_fertig(schluessel)
                return
            self.melden({"typ": "subgift", "name": name, "schenker": name, "empfaenger": empfaenger,
                         "anzahl": 1, "stufe": stufe})

    def geschenk_fertig(self, schluessel):
        with self.geschenk_sperre:
            g = self.geschenke.pop(schluessel, None)
        if not g:
            return
        namen = g["empfaenger"]
        if len(namen) > 5:
            liste = ", ".join(namen[:5]) + T(" and {n} more", n=len(namen) - 5)
        else:
            liste = ", ".join(namen)
        self.melden({"typ": "subgift", "name": g["schenker"], "schenker": g["schenker"], "empfaenger": liste,
                     "anzahl": g["anzahl"], "stufe": g["stufe"]})

    def laufen(self):
        while not self.stopp.is_set():
            try:
                roh = socket.create_connection(("irc.chat.twitch.tv", 6697), timeout=20)
                kontext = ssl.create_default_context()
                kontext.minimum_version = ssl.TLSVersion.TLSv1_2    # keine veralteten TLS-Versionen
                with kontext.wrap_socket(roh, server_hostname="irc.chat.twitch.tv") as s:
                    s.settimeout(5)

                    def senden(text):
                        s.sendall((text + "\r\n").encode())
                    senden("CAP REQ :twitch.tv/membership twitch.tv/tags twitch.tv/commands")
                    senden("PASS SCHMOOPIIE")
                    senden(f"NICK justinfan{random.randint(10000, 99999)}")
                    senden("JOIN #" + self.kanal)
                    puffer, zuletzt = "", time.time()
                    while not self.stopp.is_set():
                        try:
                            daten = s.recv(4096)
                        except socket.timeout:
                            if time.time() - zuletzt > 420:
                                raise OSError(T("no response from the chat server"))
                            continue
                        if not daten:
                            raise OSError(T("connection lost"))
                        zuletzt = time.time()
                        puffer += daten.decode("utf-8", "replace")
                        *zeilen, puffer = puffer.split("\r\n")
                        for z in zeilen:
                            antwort = self.zeile(z)
                            if antwort == "RECONNECT":
                                raise OSError(T("Twitch requests a reconnect"))
                            if antwort:
                                senden(antwort)
            except OSError as fehler:
                self.anwesend.clear()
                self.bereit.clear()
                if self.stopp.is_set():
                    return
                log(T("Chat of {kanal} interrupted ({fehler}), retrying in 10 sec.", kanal=self.kanal, fehler=fehler))
                self.stopp.wait(10)


def chat_holen(kanal):
    with chats_sperre:
        c = chats.get(kanal)
        if c:
            c.nutzer_zahl += 1
        else:
            c = chats[kanal] = Chat(kanal)
        return c


def chat_freigeben(kanal):
    with chats_sperre:
        c = chats.get(kanal)
        if c:
            c.nutzer_zahl -= 1
            if c.nutzer_zahl <= 0:
                c.stopp.set()
                del chats[kanal]


# ---------- Timer (eine Instanz pro Account) ----------

MARKEN_SEKUNDEN = [30, 15, 10, 5, 4, 3, 2, 1]


MODUS_EN = {"Standard": "Standard", "Ersatz": "Fallback"}


def zeit_text(sekunden):
    sekunden = max(0, int(round(sekunden)))
    minuten, rest = divmod(sekunden, 60)
    if minuten and rest:
        return T("{m} min. {s} sec.", m=minuten, s=rest)
    return T("{m} min.", m=minuten) if minuten else T("{s} sec.", s=rest)


def naechste_marke(rest):
    """Naechster Zeitpunkt (Restsekunden), zu dem eine Meldung kommt."""
    if rest > 60:
        return (math.ceil(rest / 60) - 1) * 60
    for marke in MARKEN_SEKUNDEN:
        if marke < rest:
            return marke
    return 0


arbeiter = {}                      # Konto-ID -> laufender Timer
arbeiter_sperre = threading.RLock()


class TimerArbeiter:
    def __init__(self, kid):
        self.kid = kid
        self.kanal = konto(kid)["timer"]["kanal"]
        self.stopp = threading.Event()
        self.geaendert = threading.Event()      # settimer/resettimer
        self.timer = {"aktiv": False, "ende": 0.0, "dauer": 0.0}
        self.live = None
        self.kanal_name = None
        self.fehler = None
        self.letzte = None
        self.chat = chat_holen(self.kanal)
        threading.Thread(target=self.laufen, daemon=True).start()

    def beenden(self):
        self.stopp.set()
        self.geaendert.set()
        chat_freigeben(self.kanal)

    def einstellung(self):
        k = konto(self.kid)
        return k["timer"] if k else timer_norm({})

    def modus(self):
        """Gibt (Nachrichten, Min, Max, Name) passend zur Chat-Besetzung zurueck."""
        t = self.einstellung()
        if not t["ersatz_aktiv"] or not t["nutzer"] or any(n in self.chat.anwesend for n in t["nutzer"]):
            b, name = t["standard"], "Standard"
        else:
            b, name = t["ersatz"], "Ersatz"
        return b["nachrichten"], b["min"], b["max"], name

    def wartezeit(self):
        _, minimum, maximum, name = self.modus()
        return random.uniform(minimum, maximum) * 60, name

    def countdown(self, sekunden):
        self.timer.update(aktiv=True, dauer=sekunden, ende=time.time() + sekunden)
        self.geaendert.clear()
        zuletzt = None
        try:
            while not self.stopp.is_set():
                rest = self.timer["ende"] - time.time()
                if rest <= 0:
                    return
                marke = naechste_marke(rest)
                if self.geaendert.wait(rest - marke):
                    self.geaendert.clear()
                    zuletzt = None
                    continue
                if marke and marke != zuletzt and not OHNE_KONSOLE:
                    log(T("Next message in about {zeit}", zeit=zeit_text(marke)), self.kid)
                    zuletzt = marke
        finally:
            self.timer["aktiv"] = False

    def setzen(self, sekunden=None):
        if not self.timer["aktiv"]:
            log(T("No timer running right now (stream offline?)."), self.kid)
            return
        if sekunden is None:
            self.timer["ende"] = time.time() + self.timer["dauer"]
            log(T("Timer reset: next message in about {zeit}", zeit=zeit_text(self.timer["dauer"])), self.kid)
        else:
            self.timer["ende"] = time.time() + sekunden
            log(T("Sending the message right away.") if sekunden == 0
                else T("Timer set: next message in about {zeit}", zeit=zeit_text(sekunden)), self.kid)
        self.geaendert.set()

    def laufen(self):
        kid = self.kid
        ich = streamer = None
        war_live = None
        for _ in range(30):                     # kurz warten, bis die Chat-Liste da ist
            if self.chat.bereit.is_set() or self.stopp.wait(1):
                break
        while not self.stopp.is_set():
            try:
                if ich is None:
                    ich = api(kid, "GET", "users")["data"][0]
                    konto_info_setzen(kid, ich)
                    treffer = api(kid, "GET", "users?login=" + urllib.parse.quote(self.kanal))["data"]
                    if not treffer:
                        self.fehler = T("Channel '{kanal}' not found", kanal=self.kanal)
                        log(T("Channel '{kanal}' wasn't found. Please check it in the timer.", kanal=self.kanal), kid)
                        ich = None
                        self.stopp.wait(60)
                        continue
                    streamer = treffer[0]
                    self.kanal_name = streamer["display_name"]
                    self.fehler = None
                    log(T("Timer running in channel {kanal}.", kanal=streamer["display_name"]), kid)

                live = bool(api(kid, "GET", "streams?user_id=" + streamer["id"])["data"])
                self.live = live
                self.fehler = None
                if live != war_live:
                    log(T("{kanal} is LIVE.", kanal=streamer["display_name"]) if live
                        else T("{kanal} is offline, waiting ...", kanal=streamer["display_name"]), kid)
                    war_live = live
                    if live:
                        warten, name = self.wartezeit()
                        log(T("First message in about {n} min. (mode: {modus}).", n=f"{warten / 60:.1f}", modus=T(MODUS_EN[name])), kid)
                        self.countdown(warten)
                        continue

                if not live:
                    self.stopp.wait(OFFLINE_PRUEFEN_MINUTEN * 60)
                    continue
                if self.stopp.is_set():
                    return

                # Zufaellige Nachricht aus der passenden Liste, moeglichst nicht zweimal dieselbe
                nachrichten, _, _, name = self.modus()
                if not nachrichten:
                    log(T("No messages set for {modus} mode, skipping.", modus=T(MODUS_EN[name])), kid)
                else:
                    auswahl = [n for n in nachrichten if n != self.letzte] or nachrichten
                    text = random.choice(auswahl)
                    bot_vormerken(kid, text)
                    ergebnis = api(kid, "POST", "chat/messages", json_daten={
                        "broadcaster_id": streamer["id"],
                        "sender_id": ich["id"],
                        "message": text,
                    })["data"][0]
                    if ergebnis.get("is_sent"):
                        log(T("Sent ({modus}): {text}", modus=T(MODUS_EN[name]), text=text), kid)
                        statistik_zaehlen(kid, "gesendet", "Timer")
                        self.letzte = text
                    else:
                        grund = (ergebnis.get("drop_reason") or {}).get("message") or T("unknown")
                        log(T("Not sent ({text}): {grund}", text=text, grund=grund), kid)

                warten, name = self.wartezeit()
                log(T("Next message in about {n} min. (mode: {modus}).", n=f"{warten / 60:.1f}", modus=T(MODUS_EN[name])), kid)
                self.countdown(warten)

            except LoginNoetig:
                konto_status[kid] = "login_noetig"
                log(T("Login expired. Please log in again under Accounts."), kid)
                with arbeiter_sperre:
                    if arbeiter.get(kid) is self:
                        del arbeiter[kid]
                self.beenden()
                return
            except Exception as fehler:         # jeder Fehler: melden und weitermachen, der Timer darf nie stehen bleiben
                self.fehler = str(fehler)
                log(T("Error: {fehler} - retrying in 1 minute.", fehler=fehler), kid)
                self.stopp.wait(60)


# ---------- Event-Reaktionen (eine Instanz pro Account) ----------

EVENT_NAMEN = {"follow": "Follow", "sub": "New sub", "resub": "Resub", "subgift": "Gifted subs",
               "bits": "Bits", "raid": "Raid", "watchstreak": "Watch streak"}


def event_beschreibung(e):
    typ, name, n = e["typ"], e.get("name", ""), e.get("anzahl", 0)
    if typ == "follow":
        return T("Follow from {name}", name=name)
    if typ == "sub":
        return T("New sub from {name}", name=name) + (f" ({e['stufe']})" if e.get("stufe") else "")
    if typ == "resub":
        return T("Resub from {name}, month {n}", name=name, n=n)
    if typ == "subgift":
        return T("{name} gifts {n} sub" if n == 1 else "{name} gifts {n} subs", name=name, n=n) + (T(" to {wem}", wem=e["empfaenger"]) if e.get("empfaenger") else "")
    if typ == "bits":
        return T("{n} bits from {name}", name=name, n=n)
    if typ == "raid":
        return T("Raid from {name} with {n} viewers", name=name, n=n)
    if typ == "watchstreak":
        return T("{name} shared a watch streak of {n} streams", name=name, n=n)
    return typ


def reaktion_waehlen(reaktionen, typ, anzahl):
    """Sucht die passendste Reaktion: genau > ab (hoechster Wert) > jede Anzahl. Gleichstand = Zufall."""
    kandidaten = []
    for r in reaktionen:
        if not r["aktiv"] or r["typ"] != typ or not r["text"].strip():
            continue
        if typ in OHNE_ANZAHL or r["bedingung"] == "alle":
            rang = (0, 0)
        elif r["anzahl"] is None:
            continue
        elif r["bedingung"] == "genau":
            if anzahl != r["anzahl"]:
                continue
            rang = (2, r["anzahl"])
        else:
            if anzahl < r["anzahl"]:
                continue
            rang = (1, r["anzahl"])
        kandidaten.append((rang, r))
    if not kandidaten:
        return None
    bester = max(rang for rang, _ in kandidaten)
    return random.choice([r for rang, r in kandidaten if rang == bester])


def platzhalter_fuellen(text, e):
    n = str(e.get("anzahl", ""))
    werte = {
        "name": e.get("name", ""), "anzahl": n, "monate": n, "bits": n, "zuschauer": n, "subs": n, "streak": n,
        "schenker": e.get("schenker", e.get("name", "")), "empfaenger": e.get("empfaenger", ""),
        "stufe": e.get("stufe", ""), "kanal": e.get("kanal_name") or e.get("kanal", ""),
    }
    return platzhalter_ersetzen(text, werte)


ev_arbeiter = {}                   # Konto-ID -> laufende Event-Reaktionen


class EventArbeiter:
    def __init__(self, kid, kanal):
        self.kid = kid
        self.kanal = kanal
        self.stopp = threading.Event()
        self.schlange = queue.Queue()
        self.kanal_name = None
        self.fehler = None
        self.follow_status = None       # None | "ok" | "scope" | "kein_mod"
        self.letzte = deque(maxlen=30)   # zuletzt erkannte Events fuer die Oberflaeche
        self.letztes_senden = 0.0
        self.chat = chat_holen(kanal)
        self.chat.hoerer.append(self.ereignis)
        threading.Thread(target=self.laufen, daemon=True).start()

    def beenden(self):
        self.stopp.set()
        if self.ereignis in self.chat.hoerer:
            self.chat.hoerer.remove(self.ereignis)
        chat_freigeben(self.kanal)
        self.schlange.put(None)

    def einstellung(self):
        k = konto(self.kid)
        return k["events"] if k else events_norm({})

    def ereignis(self, e):
        e["zeit"] = time.time()
        self.schlange.put(e)

    def login_weg(self):
        konto_status[self.kid] = "login_noetig"
        log(T("Login expired. Please log in again under Accounts."), self.kid)
        with arbeiter_sperre:
            if ev_arbeiter.get(self.kid) is self:
                del ev_arbeiter[self.kid]
        self.beenden()
        threading.Thread(target=arbeiter_abgleichen, daemon=True).start()

    def laufen(self):
        while not self.stopp.is_set():          # wer bin ich, wer ist der Streamer?
            try:
                self.ich = api(self.kid, "GET", "users")["data"][0]
                konto_info_setzen(self.kid, self.ich)
                self.streamer = nutzer_holen(self.kid, self.kanal)
                if not self.streamer:
                    self.fehler = T("Channel '{kanal}' not found", kanal=self.kanal)
                    log(T("Events: channel '{kanal}' wasn't found.", kanal=self.kanal), self.kid)
                    self.stopp.wait(60)
                    continue
                self.kanal_name = self.streamer["display_name"]
                self.fehler = None
                log(T("Events: listening in {kanal}'s chat.", kanal=self.kanal_name), self.kid)
                break
            except LoginNoetig:
                return self.login_weg()
            except (urllib.error.URLError, OSError, RuntimeError, KeyError, IndexError, ValueError) as fehler:
                self.fehler = str(fehler)
                self.stopp.wait(60)
        threading.Thread(target=self.follows_pruefen, daemon=True).start()
        while not self.stopp.is_set():
            e = self.schlange.get()
            if e is None or self.stopp.is_set():
                return
            try:
                self.verarbeiten(e)
            except LoginNoetig:
                return self.login_weg()
            except (urllib.error.URLError, OSError, RuntimeError, KeyError, IndexError, ValueError) as fehler:
                log(T("Events: reaction failed ({fehler}).", fehler=fehler), self.kid)

    def verarbeiten(self, e):
        einst = self.einstellung()
        e["kanal_name"] = self.kanal_name
        beschreibung = event_beschreibung(e)
        eintrag = {"zeit": datetime.fromtimestamp(e["zeit"]).strftime("%H:%M:%S"), "typ": e["typ"],
                   "text": beschreibung, "antwort": None, "status": "keine"}
        self.letzte.appendleft(eintrag)
        r = reaktion_waehlen(einst["reaktionen"], e["typ"], e.get("anzahl", 0))
        if not r:
            log(T("Event: {was} (no matching reaction).", was=beschreibung), self.kid)
            return
        # kurz warten wie ein Mensch, und Mindestabstand zwischen zwei Reaktionen einhalten
        warten = max(random.uniform(1.5, 3.5), self.letztes_senden + einst["pause"] - time.time())
        if time.time() + warten - e["zeit"] > 180:
            eintrag["status"] = "zu_spaet"
            log(T("Event: {was} (too many events at once, skipped).", was=beschreibung), self.kid)
            return
        eintrag["status"] = "wartet"
        if self.stopp.wait(warten):
            return
        text = platzhalter_fuellen(r["text"], e).strip()
        gesendet, grund = nachricht_senden(self.kid, self.streamer["id"], self.ich["id"], text, "Events")
        self.letztes_senden = time.time()
        eintrag["antwort"] = text
        if gesendet:
            eintrag["status"] = "gesendet"
            log(T("Event: {was}. Sent: {text}", was=beschreibung, text=text), self.kid)
        else:
            eintrag["status"] = "abgelehnt"
            log(T("Event: {was}. Not sent ({text}): {grund}", was=beschreibung, text=text, grund=grund), self.kid)

    def follows_pruefen(self):
        """Follows sieht Twitch nur fuer Moderatoren: alle 30 Sek. die neuesten Follower vergleichen."""
        gesehen = None
        warten = 0
        while not self.stopp.wait(warten):
            warten = 30
            if not any(r["aktiv"] and r["typ"] == "follow" for r in self.einstellung()["reaktionen"]):
                self.follow_status, gesehen = None, None
                continue
            try:
                d = api(self.kid, "GET", f"channels/followers?broadcaster_id={self.streamer['id']}&first=20")
            except LoginNoetig:
                return self.login_weg()
            except (urllib.error.URLError, OSError, RuntimeError, ValueError):
                continue
            daten = d.get("data") or []
            if not daten and d.get("total", 0) > 0:
                try:
                    fehlt = "moderator:read:followers" not in token_scopes(self.kid)
                except LoginNoetig:
                    return self.login_weg()
                neu_status = "scope" if fehlt else "kein_mod"
                if self.follow_status != neu_status:
                    log(T("Events: follows are only visible after the account logs in again.") if fehlt
                        else T("Events: follows are only visible if the account is a moderator in {kanal}.", kanal=self.kanal_name), self.kid)
                self.follow_status = neu_status
                continue
            self.follow_status = "ok"
            ids = [x["user_id"] for x in daten]
            if gesehen is None:                  # beim ersten Mal nur merken, nicht reagieren
                gesehen = set(ids)
                continue
            neu = [x for x in daten if x["user_id"] not in gesehen]
            gesehen.update(ids)
            if len(neu) > 5:
                log(T("Events: {n} new follows at once, probably follow bots. No reaction.", n=len(neu)), self.kid)
                continue
            for x in reversed(neu):
                self.ereignis({"typ": "follow", "name": x.get("user_name") or x.get("user_login", ""), "anzahl": 1,
                               "kanal": self.kanal})


# ---------- Auto-Mod (eine Instanz pro Account, braucht Mod-Rechte) ----------

TITEL_EN = {"Auto-Mod": "Auto-Mod", "Spam-Schutz": "Spam protection"}


def dauer_text(sekunden):
    for teiler, einheit in ((86400, "day"), (3600, "hrs."), (60, "min."), (1, "sec.")):
        if sekunden % teiler == 0:
            n = sekunden // teiler
            if einheit == "day":
                return f"{n} " + T("day" if n == 1 else "days")
            return f"{n} {T(einheit)}"
    return f"{sekunden} {T('sec.')}"


def aktion_von(w, stufen, verstoss):
    """Was passiert bei diesem Begriff? Bei "stufen" haengt es davon ab, der wievielte Verstoss es ist."""
    if w["strafe"] == "stufen":
        nr = max(1, min(verstoss, len(stufen)))
        s = stufen[nr - 1]
        return {"typ": s["typ"], "dauer": s["dauer"], "stufe": nr}
    return {"typ": w["strafe"], "dauer": w["dauer"], "stufe": None}


def aktion_text(a):
    text = {"bann": T("Ban"), "verwarnung": T("Warning"), "loeschen": T("Message deleted")}.get(a["typ"]) \
        or f"Timeout {dauer_text(a['dauer'])}"
    return T("Stage {n}: {aktion}", n=a["stufe"], aktion=text) if a.get("stufe") else text


def aktion_rang(a):
    return {"loeschen": (1, 0), "verwarnung": (1, 1), "timeout": (2, a["dauer"]), "bann": (3, 0)}[a["typ"]]


def wort_trifft(text, w):
    """Steht der Begriff (Gross-/Kleinschreibung egal) in der Nachricht?"""
    wort = w["wort"].casefold()
    if not wort:
        return False
    text = " ".join(text.split()).casefold()     # mehrere Leerzeichen zaehlen wie eins
    if w["modus"] == "teil":
        return wort in text
    teile = wort.split()
    if w["modus"] == "kontext" and len(teile) > 1:
        # Woerter in dieser Reihenfolge, mit hoechstens "abstand" anderen Woertern dazwischen
        dazwischen = r"(?:\W+\w+){0,%d}\W+" % w.get("abstand", 3)
        muster = r"(?<!\w)" + dazwischen.join(re.escape(t) for t in teile) + r"(?!\w)"
        return re.search(muster, text) is not None
    return re.search(r"(?<!\w)" + re.escape(wort) + r"(?!\w)", text) is not None


def filter_pruefen(woerter, text, vip=False, vips_global=True):
    """Alle Begriffe, die bei dieser Nachricht greifen (VIP-Ausnahmen beruecksichtigt)."""
    return [w for w in woerter if w["aktiv"] and not (vip and (vips_global or w["vips_ausnehmen"]))
            and wort_trifft(text, w)]


# ---------- Nutzer-Daten: Verstoesse, Stufen und Strafen-Verlauf (bleiben ueber Neustarts erhalten) ----------
# Pro Account und Kanal: Zuschauer-ID -> {name, login, anzahl, zuletzt, strafen: [...]}

NUTZER_DATEI = os.path.join(ORDNER, "users.json")
VERSTOSS_DATEI = os.path.join(ORDNER, "automod_verstoesse.json")    # alte Datei, wird uebernommen
verstoesse = None
verstoss_sperre = threading.Lock()


def nutzer_daten_laden():
    global verstoesse
    if verstoesse is None:
        verstoesse = json_lesen(NUTZER_DATEI) or json_lesen(VERSTOSS_DATEI) or {}
        for konto_daten in verstoesse.values():          # leere Eintraege aelterer Versionen aufraeumen
            konto_daten.pop("", None)
    return verstoesse


def verstoesse_kanal(kid, kanal):
    return nutzer_daten_laden().setdefault(kid, {}).setdefault(kanal, {})


def nutzer_daten_speichern():
    json_schreiben(NUTZER_DATEI, verstoesse)


def verfallen(e, verfall_tage):
    return bool(verfall_tage and time.time() - e.get("zuletzt", 0) > verfall_tage * 86400)


def verstoss_anzahl(kid, kanal, uid, verfall_tage):
    with verstoss_sperre:
        e = verstoesse_kanal(kid, kanal).get(uid)
    if not e or verfallen(e, verfall_tage):
        return 0
    return e.get("anzahl", 0)


def verstoss_erhoehen(kid, kanal, uid, name, verfall_tage, login=""):
    n = verstoss_anzahl(kid, kanal, uid, verfall_tage) + 1
    with verstoss_sperre:
        e = verstoesse_kanal(kid, kanal).setdefault(uid, {})
        e.update(name=name, anzahl=n, zuletzt=time.time())
        if login:
            e["login"] = login
        nutzer_daten_speichern()
    return n


def strafe_merken(kid, kanal, uid, name, login, quelle, aktion, grund, text, info=None):
    """Merkt sich eine verhaengte Strafe im Verlauf des Zuschauers (fuer die Nutzerverwaltung).
    aktion/grund: fertiger Text (fuer alte Versionen und das Protokoll). info: dieselben Angaben sprachneutral,
    daraus baut die Oberflaeche den Text in der gerade eingestellten Sprache:
    {"a": {"typ", "dauer", "stufe"}, "wort", "verstoss", "regeln": [englische Regelnamen], "grund": freier Text, "manuell": bool}"""
    with verstoss_sperre:
        e = verstoesse_kanal(kid, kanal).setdefault(uid, {"anzahl": 0, "zuletzt": 0})
        e.update(name=name, login=login or e.get("login", ""))
        eintrag = {"zeit": time.time(), "quelle": quelle, "aktion": aktion, "grund": grund, "text": text[:200]}
        if info:
            eintrag["info"] = info
        e.setdefault("strafen", []).insert(0, eintrag)
        del e["strafen"][30:]
        nutzer_daten_speichern()


def verstoss_aendern(kid, kanal, uid, aktion):
    """aktion: "senken" (eine Stufe zurueck), "zuruecksetzen" (Verlauf bleibt) oder "loeschen" (alles weg)."""
    with verstoss_sperre:
        daten = verstoesse_kanal(kid, kanal)
        e = daten.get(uid)
        if not e:
            return None
        if aktion == "loeschen":
            daten.pop(uid, None)
        elif aktion == "senken":
            e["anzahl"] = max(0, e.get("anzahl", 0) - 1)
        else:
            e["anzahl"] = 0
        nutzer_daten_speichern()
        return e.get("name", "")


def verstoss_zuruecksetzen(kid, kanal, uid):
    verstoss_aendern(kid, kanal, uid, "zuruecksetzen")


def notiz_hinzufuegen(kid, kanal, uid, name, login, text):
    notiz = {"id": neue_id(), "zeit": time.time(), "text": text.strip()[:1000]}
    with verstoss_sperre:
        e = verstoesse_kanal(kid, kanal).setdefault(uid, {"anzahl": 0, "zuletzt": 0})
        if name:
            e["name"] = name
        if login:
            e["login"] = login
        e.setdefault("notizen", []).insert(0, notiz)
        nutzer_daten_speichern()
    return notiz


def notiz_loeschen(kid, kanal, uid, nid):
    with verstoss_sperre:
        e = verstoesse_kanal(kid, kanal).get(uid)
        if e and e.get("notizen"):
            e["notizen"] = [x for x in e["notizen"] if x["id"] != nid]
            nutzer_daten_speichern()


def notiz_kanaele(kid):
    """Kanaele, in denen es zu diesem Account Notizen gibt."""
    with verstoss_sperre:
        return tuple(sorted(kanal for kanal, daten in nutzer_daten_laden().get(kid, {}).items()
                            if kanal and any(e.get("notizen") for e in daten.values())))


def notizen_von(kid, kanal, uid):
    with verstoss_sperre:
        e = verstoesse_kanal(kid, kanal).get(uid)
        return (e.get("name") or e.get("login") or "", list(e.get("notizen") or [])) if e else ("", [])


fi_arbeiter = {}                   # Konto-ID -> laufender Auto-Mod


class FilterArbeiter:
    """Auto-Mod. Dient auch als Grundlage fuer den Spam-Schutz (Mod-Rechte pruefen, Strafen ausfuehren)."""
    TITEL = "Auto-Mod"

    def verzeichnis(self):
        return fi_arbeiter

    def __init__(self, kid, kanal):
        self.kid = kid
        self.kanal = kanal
        self.stopp = threading.Event()
        self.schlange = queue.Queue()
        self.kanal_name = None
        self.fehler = None
        self.mod_status = None           # None | "ok" | "kein_mod" | "scope"
        self.letzte = deque(maxlen=40)
        self.letzter_hinweis = 0.0
        self.chat = chat_holen(kanal)
        self.chat.nachrichten_hoerer.append(self.nachricht)
        threading.Thread(target=self.laufen, daemon=True).start()

    def beenden(self):
        self.stopp.set()
        if self.nachricht in self.chat.nachrichten_hoerer:
            self.chat.nachrichten_hoerer.remove(self.nachricht)
        chat_freigeben(self.kanal)
        self.schlange.put(None)

    def einstellung(self):
        k = konto(self.kid)
        return k["filter"] if k else filter_norm({})

    def nachricht(self, n):
        # nur Nachrichten mit Treffer kommen in die Warteschlange, damit nichts aufstaut
        if self.mod_status == "ok" and filter_pruefen(self.einstellung()["woerter"], n["text"], vips_global=False):
            self.schlange.put(n)

    def login_weg(self):
        konto_status[self.kid] = "login_noetig"
        log(T("Login expired. Please log in again under Accounts."), self.kid)
        with arbeiter_sperre:
            if self.verzeichnis().get(self.kid) is self:
                del self.verzeichnis()[self.kid]
        self.beenden()
        threading.Thread(target=arbeiter_abgleichen, daemon=True).start()

    def rechte_pruefen(self):
        """Ist der Account in diesem Kanal Moderator (oder selbst der Streamer)? Gleiche Pruefung wie im Hintergrund."""
        return mod_rechte_pruefen(self.kid, self.kanal)

    def laufen(self):
        while not self.stopp.is_set():          # wer bin ich, wer ist der Streamer?
            try:
                self.ich = api(self.kid, "GET", "users")["data"][0]
                konto_info_setzen(self.kid, self.ich)
                self.streamer = nutzer_holen(self.kid, self.kanal)
                if not self.streamer:
                    self.fehler = T("Channel '{kanal}' not found", kanal=self.kanal)
                    log(T("{titel}: channel '{kanal}' wasn't found.", titel=T(TITEL_EN.get(self.TITEL, self.TITEL)), kanal=self.kanal), self.kid)
                    self.stopp.wait(60)
                    continue
                self.kanal_name = self.streamer["display_name"]
                self.fehler = None
                break
            except LoginNoetig:
                return self.login_weg()
            except (urllib.error.URLError, OSError, RuntimeError, KeyError, IndexError, ValueError) as fehler:
                self.fehler = str(fehler)
                self.stopp.wait(60)
        threading.Thread(target=self.rechte_laufend_pruefen, daemon=True).start()
        while not self.stopp.is_set():
            n = self.schlange.get()
            if n is None or self.stopp.is_set():
                return
            try:
                self.bestrafen(n)
            except LoginNoetig:
                return self.login_weg()
            except Exception as fehler:          # ein Fehler darf den Schutz nicht dauerhaft abschalten
                log(T("{titel}: action failed ({fehler}).", titel=T(TITEL_EN.get(self.TITEL, self.TITEL)), fehler=fehler), self.kid)

    def rechte_laufend_pruefen(self):
        warten = 0
        while not self.stopp.wait(warten):
            warten = 600                       # alle 10 Minuten, Mod-Rechte koennen sich aendern
            status = self.rechte_pruefen()
            if status == "login":
                return self.login_weg()
            if status in ("fehler", "kein_kanal"):
                warten = 60
                continue
            if status != self.mod_status:
                t = T(TITEL_EN.get(self.TITEL, self.TITEL))
                log({"ok": T("{titel} active in {kanal}.", titel=t, kanal=self.kanal_name),
                     "kein_mod": T("{titel}: the account isn't a moderator in {kanal}, {titel} is idle.", titel=t, kanal=self.kanal_name),
                     "scope": T("{titel}: please log the account in again once (mod permissions missing).", titel=t)}[status],
                    self.kid)
            self.mod_status = status

    def bestrafen(self, n):
        einst = self.einstellung()
        if n["user_id"] in (self.ich["id"], self.streamer["id"]):
            return
        if {"broadcaster", "moderator"} & n["abzeichen"]:
            return                             # Mods und Streamer nie bestrafen
        # VIP-Ausnahme: global an = immer ausgenommen, sonst entscheidet der einzelne Begriff
        treffer = filter_pruefen(einst["woerter"], n["text"], vip="vip" in n["abzeichen"],
                                 vips_global=einst["vips_ausnehmen"])
        if not treffer:
            return
        mit_stufen = any(t["strafe"] == "stufen" for t in treffer)
        verstoss = verstoss_anzahl(self.kid, self.kanal, n["user_id"], einst["verfall_tage"]) + 1 if mit_stufen else 0
        a, w = max(((aktion_von(t, einst["stufen"], verstoss), t) for t in treffer), key=lambda x: aktion_rang(x[0]))
        eintrag = {"zeit": datetime.now().strftime("%H:%M:%S"), "name": n["name"], "wort": w["wort"],
                   "aktion": aktion_text(a), "text": n["text"][:200], "status": "ok"}
        try:
            self.ausfuehren(a, n, einst["grund"] or T("Forbidden word"), eintrag)
        except RuntimeError as fehler:
            eintrag["status"] = "fehler"
            eintrag["fehler"] = str(fehler)
            self.letzte.appendleft(eintrag)
            log(T("Auto-Mod: {name} wrote “{wort}”, {aktion} failed: {fehler}", name=n["name"], wort=w["wort"], aktion=aktion_text(a), fehler=fehler), self.kid)
            return
        if mit_stufen:
            verstoss = verstoss_erhoehen(self.kid, self.kanal, n["user_id"], n["name"], einst["verfall_tage"], n["login"])
            eintrag["verstoss"] = verstoss
        strafe_merken(self.kid, self.kanal, n["user_id"], n["name"], n["login"], self.TITEL,
                      eintrag["aktion"], f"„{w['wort']}“" + (", " + T("violation {n}", n=verstoss) if mit_stufen else ""), n["text"],
                      {"a": a, "wort": w["wort"], "verstoss": verstoss if mit_stufen else None})
        self.letzte.appendleft(eintrag)
        log(T("Auto-Mod: {name} wrote “{wort}” -> {aktion}", name=n["name"], wort=w["wort"], aktion=aktion_text(a))
            + (" (" + T("violation {n}", n=verstoss) + ")" if mit_stufen else ""), self.kid)

        self.hinweis_senden(einst["hinweis"], {"name": n["name"], "wort": w["wort"], "begriff": w["wort"],
                                               "strafe": aktion_text(a), "verstoss": str(verstoss) if mit_stufen else "1"})

    def ausfuehren(self, a, n, grund, eintrag):
        """Fuehrt eine Strafe aus (loeschen/verwarnung/timeout/bann). Wirft RuntimeError bei Fehlern."""
        basis = f"broadcaster_id={self.streamer['id']}&moderator_id={self.ich['id']}"
        if a["typ"] in ("loeschen", "verwarnung") and n["id"]:
            api(self.kid, "DELETE", f"moderation/chat?{basis}&message_id={urllib.parse.quote(n['id'])}")
        if a["typ"] == "verwarnung":
            if "moderator:manage:warnings" in token_scopes(self.kid):
                api(self.kid, "POST", f"moderation/warnings?{basis}",
                    json_daten={"data": {"user_id": n["user_id"], "reason": grund}})
            else:
                eintrag["aktion"] += T(" (only deleted, please log in again)")
                log(T("{titel}: for warnings, please log the account in again once. The message was only deleted.", titel=T(TITEL_EN.get(self.TITEL, self.TITEL))), self.kid)
        elif a["typ"] in ("timeout", "bann"):
            daten = {"user_id": n["user_id"], "reason": grund}
            if a["typ"] == "timeout":
                daten["duration"] = a["dauer"]
            api(self.kid, "POST", f"moderation/bans?{basis}", json_daten={"data": daten})
        statistik_zaehlen(self.kid, "mod", a["typ"])           # nur erreicht, wenn Twitch nichts abgelehnt hat
        statistik_zaehlen(self.kid, "mod_quelle", self.TITEL)

    def hinweis_senden(self, vorlage, werte):
        """Optionaler Hinweis im Chat (hoechstens alle 15 Sekunden)."""
        if not vorlage.strip() or time.time() - self.letzter_hinweis <= 15:
            return
        self.letzter_hinweis = time.time()
        werte = {**werte, "kanal": self.kanal_name or self.kanal}
        text = platzhalter_ersetzen(vorlage, werte).strip()
        gesendet, grund = nachricht_senden(self.kid, self.streamer["id"], self.ich["id"], text, self.TITEL)
        if not gesendet:
            log(T("{titel}: notice not sent: {grund}", titel=T(TITEL_EN.get(self.TITEL, self.TITEL)), grund=grund), self.kid)


def filter_soll_laufen(k):
    return bool(client_id() and k["aktiv"] and k["filter"]["aktiv"] and k["filter"]["kanal"]
                and k["id"] in tokens and konto_status.get(k["id"]) != "login_noetig")


# ---------- Spam-Schutz (Links, Spam-Texte, Grossbuchstaben ...; braucht Mod-Rechte) ----------

TLDS = ("com|net|org|de|at|ch|io|gg|tv|me|ly|co|xyz|ru|info|biz|us|uk|eu|link|app|live|shop|store|site|online|"
        "top|club|fun|be|to|cc|gl|nl|fr|it|es|pl|pro|vip|win|click|stream|social|team|gift|money|cash")
LINK_MUSTER = re.compile(r"(?i)(?<![\w@.])((?:https?://|www\.)[^\s]+|(?:[a-z0-9][a-z0-9-]*\.)+(?:" + TLDS + r")(?![\w-])(?:/[^\s]*)?)")


def link_teile(url):
    """'https://www.Seite.de/abc' -> ('seite.de', 'seite.de/abc')"""
    u = re.sub(r"(?i)^https?://", "", url.strip().rstrip(".,!?)]}\"'")).lower()
    if u.startswith("www."):
        u = u[4:]
    return u.split("/", 1)[0], u


def link_erlaubt(url, erlaubte):
    host, voll = link_teile(url)
    for e in erlaubte:
        e_host, e_voll = link_teile(e)
        if "/" in e_voll:
            if voll.startswith(e_voll):
                return True
        elif host == e_host or host.endswith("." + e_host):
            return True
    return False


def spam_pruefen(s, n, verlauf=None):
    """Welche Spam-Regeln greifen bei dieser Nachricht? -> Liste von (Regel-Name englisch, Regel-Einstellung).
    Die Namen bleiben englisch (sprachneutral gespeichert) und werden erst bei der Anzeige mit T()/tx() uebersetzt."""
    treffer = []
    text = n["text"]
    if s["links"]["aktiv"]:
        links = [m.group(1) for m in LINK_MUSTER.finditer(text)]
        streng = s["links"].get("erstschreiber_streng") and n.get("erstschreiber")
        if links and streng:
            treffer.append(("Link from first-time chatter", s["links"]))
        elif any(not link_erlaubt(u, s["links"]["erlaubte_domains"]) for u in links):
            treffer.append(("Link", s["links"]))
    t = s["texte"]
    if t["aktiv"] and (n.get("erstschreiber") or not t["nur_erstschreiber"]):
        flach = " ".join(text.split()).casefold()
        if any(b.casefold() in flach for b in t["liste"]):
            treffer.append(("Spam text", t))
    c = s["caps"]
    if c["aktiv"]:
        buchstaben = [z for z in n.get("text_ohne_emotes", text) if z.isalpha()]
        if len(buchstaben) >= c["mindestlaenge"] and sum(z.isupper() for z in buchstaben) * 100 >= c["prozent"] * len(buchstaben):
            treffer.append(("Capital letters", c))
    w = s["wiederholung"]
    if w["aktiv"]:
        ohne = n.get("text_ohne_emotes", text)
        woerter = [x.casefold() for x in ohne.split() if len(x) >= 2]
        meist = max((woerter.count(x) for x in set(woerter)), default=0)
        if re.search(r"(\S)\1{%d,}" % (w["zeichen"] - 1), ohne) or meist >= w["woerter"]:
            treffer.append(("Repetition", w))
    e = s["emotes"]
    if e["aktiv"] and n.get("emote_anzahl", 0) >= e["anzahl"]:
        treffer.append(("Emote spam", e))
    f = s["flut"]
    if f["aktiv"] and verlauf is not None:
        jetzt, schluessel = time.time(), " ".join(text.split()).casefold()
        eigene = verlauf.setdefault(n["login"], deque(maxlen=60))
        eigene.append((jetzt, schluessel))
        while eigene and jetzt - eigene[0][0] > f["sekunden"]:
            eigene.popleft()
        if sum(1 for _, x in eigene if x == schluessel) >= f["gleiche"] or len(eigene) >= f["viele"]:
            treffer.append(("Flood", f))
            eigene.clear()                   # nicht fuer jede weitere Nachricht erneut
    return treffer


def spam_ausgenommen(s, n):
    if {"broadcaster", "moderator"} & n["abzeichen"]:
        return True
    if n.get("erstschreiber") and s["links"].get("erstschreiber_streng"):
        return False                         # Erstschreiber: VIP-/Abo-/Erlaubt-Ausnahmen gelten nicht
    if s["vips_ausnehmen"] and "vip" in n["abzeichen"]:
        return True
    if s["subs_ausnehmen"] and {"subscriber", "founder"} & n["abzeichen"]:
        return True
    return n["login"] in s["erlaubt"]


ls_arbeiter = {}                   # Konto-ID -> laufender Spam-Schutz


class SpamArbeiter(FilterArbeiter):
    TITEL = "Spam-Schutz"

    def verzeichnis(self):
        return ls_arbeiter

    def __init__(self, kid, kanal):
        self.verlauf = {}            # Nutzer -> letzte Nachrichten (fuer "Flut")
        super().__init__(kid, kanal)

    def einstellung(self):
        k = konto(self.kid)
        return k["spam"] if k else spam_norm({})

    def nachricht(self, n):
        if self.mod_status != "ok":
            return
        s = self.einstellung()
        if spam_ausgenommen(s, n) or n["user_id"] in (getattr(self, "ich", {}) or {}).get("id", ""):
            return
        if len(self.verlauf) > 5000:
            self.verlauf.clear()
        treffer = spam_pruefen(s, n, self.verlauf)
        if treffer:
            n["_treffer"] = treffer
            self.schlange.put(n)

    def bestrafen(self, n):
        s = self.einstellung()
        if n["user_id"] in (self.ich["id"], self.streamer["id"]):
            return
        aktionen = [({"typ": r["strafe"], "dauer": r["dauer"], "stufe": None}, name) for name, r in n["_treffer"]]
        a, name = max(aktionen, key=lambda x: aktion_rang(x[0]))
        regeln = list(dict.fromkeys(x for x, _ in n["_treffer"]))
        alle = ", ".join(T(x) for x in regeln)
        eintrag = {"zeit": datetime.now().strftime("%H:%M:%S"), "name": n["name"], "wort": alle,
                   "aktion": aktion_text(a), "text": n["text"][:200], "status": "ok"}
        try:
            self.ausfuehren(a, n, T("Spam protection: {grund}", grund=T(name)), eintrag)
        except RuntimeError as fehler:
            eintrag.update(status="fehler", fehler=str(fehler))
            self.letzte.appendleft(eintrag)
            log(T("Spam protection: {name} ({regeln}), {aktion} failed: {fehler}", name=n["name"], regeln=alle, aktion=aktion_text(a), fehler=fehler), self.kid)
            return
        self.letzte.appendleft(eintrag)
        strafe_merken(self.kid, self.kanal, n["user_id"], n["name"], n["login"], self.TITEL, eintrag["aktion"], alle, n["text"],
                      {"a": a, "regeln": regeln})
        log(T("Spam protection: {name} ({regeln}) -> {aktion}", name=n["name"], regeln=alle, aktion=aktion_text(a)), self.kid)
        self.hinweis_senden(s["hinweis"], {"name": n["name"], "grund": T(name), "strafe": aktion_text(a)})


def spam_soll_laufen(k):
    return bool(client_id() and k["aktiv"] and k["spam"]["aktiv"] and k["spam"]["kanal"]
                and k["id"] in tokens and konto_status.get(k["id"]) != "login_noetig")


# ---------- Erwaehnungen (eine Instanz pro Account, liest nur mit) ----------

er_arbeiter = {}                   # Konto-ID -> laufende Erwaehnungs-Erkennung
erwaehnung_zaehler = [0]


def erwaehnung_grund(k, n):
    """Warum ist diese Nachricht eine Erwaehnung? (oder None)"""
    e = k["erwaehnungen"]
    text = " ".join(n["text"].split()).casefold()
    if e["eigener_name"]:
        for name in {k["login"].casefold(), k["name"].casefold()} - {""}:
            if re.search(r"(?<!\w)@?" + re.escape(name) + r"(?!\w)", text):
                return T("Your name")
    for s in e["stichworte"]:
        if re.search(r"(?<!\w)" + re.escape(s.casefold()) + r"(?!\w)", text):
            return T("Keyword “{wort}”", wort=s)
    return None


class ErwaehnungArbeiter:
    def __init__(self, kid, kanaele):
        self.kid = kid
        self.kanaele = tuple(kanaele)
        self.letzte = deque(maxlen=100)
        self.letzte_meldung = 0.0
        self.wartend = []                # Erwaehnungen waehrend der Pause
        self.nachzuegler = None          # Timer fuer die Sammel-Benachrichtigung
        self.sperre = threading.Lock()
        self.chats = [chat_holen(kanal) for kanal in self.kanaele]
        for c in self.chats:
            c.nachrichten_hoerer.append(self.nachricht)

    def beenden(self):
        for c in self.chats:
            if self.nachricht in c.nachrichten_hoerer:
                c.nachrichten_hoerer.remove(self.nachricht)
        for kanal in self.kanaele:
            chat_freigeben(kanal)
        if self.nachzuegler:
            self.nachzuegler.cancel()

    def nachricht(self, n):
        k = konto(self.kid)
        if not k:
            return
        e = k["erwaehnungen"]
        absender = n["login"].lower()
        if absender == k["login"].lower() or absender in e["ignorieren"]:
            return
        grund = erwaehnung_grund(k, n)
        if not grund:
            return
        kanal = n.get("kanal") or ""
        erwaehnung_zaehler[0] += 1
        eintrag = {"id": erwaehnung_zaehler[0], "zeit": datetime.now().strftime("%H:%M:%S"),
                   "datum": datetime.now().strftime("%d.%m."), "kanal": kanal, "name": n["name"],
                   "text": n["text"][:300], "grund": grund}
        self.letzte.appendleft(eintrag)
        log(T("Mention in {kanal} by {name}: {text}", kanal=kanal, name=n["name"], text=n["text"][:120]), self.kid)
        self.melden(eintrag, e["pause"])

    def melden(self, eintrag, pause):
        with self.sperre:
            rest = self.letzte_meldung + pause - time.time()
            if rest > 0:                     # Pause laeuft: sammeln und danach zusammengefasst melden
                self.wartend.append(eintrag)
                if not self.nachzuegler:
                    self.nachzuegler = threading.Timer(rest, self.sammel_meldung)
                    self.nachzuegler.daemon = True
                    self.nachzuegler.start()
                return
            self.letzte_meldung = time.time()
        benachrichtigen(T("{name} in {kanal}", name=eintrag["name"], kanal=eintrag["kanal"]), eintrag["text"], tab="erwaehnungen", kid=self.kid)

    def sammel_meldung(self):
        with self.sperre:
            liste, self.wartend, self.nachzuegler = self.wartend, [], None
            if not liste:
                return
            self.letzte_meldung = time.time()
        if len(liste) == 1:
            e = liste[0]
            benachrichtigen(T("{name} in {kanal}", name=e["name"], kanal=e["kanal"]), e["text"], tab="erwaehnungen", kid=self.kid)
        else:
            namen = ", ".join(dict.fromkeys(e["name"] for e in liste))
            benachrichtigen(T("{n} more mentions", n=len(liste)), T("from {namen}", namen=namen)[:255], tab="erwaehnungen", kid=self.kid)


def erwaehnungen_soll_laufen(k):
    e = k["erwaehnungen"]
    return bool(k["aktiv"] and e["aktiv"] and e["kanaele"] and (k["login"] or e["stichworte"]))


# ---------- Spiele & Giveaways (eine Instanz pro Account) ----------

# Typische Aufrufe von Spiel-Bots: "Type !join", "Tippe !pokecatch", "!enter um mitzumachen" ...
AUFRUF_MUSTER = [
    re.compile(r"(?<!\w)(?:type|tippe|tipp|tippt|schreib|schreibe|schreibt|use|nutze|nutzt|benutze|enter|write|send|sende)"
               r"\s+[\"'„“»]?([!#][\w-]+)", re.IGNORECASE),
    re.compile(r"([!#][\w-]+)[\"'“«]?\s+(?:to|um|zum)\s+(?:join|enter|play|participate|catch|mitzumachen|teilzunehmen|"
               r"mitzuspielen|beizutreten|fangen|mitmachen|teilnehmen)(?!\w)", re.IGNORECASE),
]


def begriff_in(text, begriff):
    return re.search(r"(?<!\w)" + re.escape(begriff.casefold()) + r"(?!\w)", text.casefold()) is not None


def spiel_pruefen(s, n):
    """Was bedeutet diese Nachricht fuer Spiele/Giveaways? None oder
    {"art": "spiel"|"giveaway", "antwort": Befehl oder None, "grund": Text}."""
    if n["login"] not in s["bots"] and not ({"broadcaster", "moderator"} & n["abzeichen"]):
        return None                                   # nur Bots, Streamer und Mods zaehlen
    text = " ".join(n["text"].split())
    for r in s["regeln"]:                             # eigene Regeln haben Vorrang
        if r["aktiv"] and r["erkennen"] and r["erkennen"].casefold() in text.casefold():
            if r["art"] == "giveaway":
                return {"art": "giveaway", "antwort": None, "grund": T("Rule “{text}”", text=r["erkennen"])}
            return {"art": "spiel", "antwort": r["antwort"] or None, "grund": T("Rule “{text}”", text=r["erkennen"])}
    befehl = None
    if s["auto_erkennen"]:
        for muster in AUFRUF_MUSTER:
            treffer = muster.search(text)
            if treffer:
                befehl = treffer.group(1)
                break
        if befehl and befehl.lower() in s["nie_senden"]:
            befehl = None
    giveaway = next((b for b in s["giveaway_begriffe"] if begriff_in(text, b)), None)
    if giveaway or (befehl and befehl.startswith("#")):
        mitmachen = befehl and befehl.startswith("!") and s["giveaways_mitmachen"]
        return {"art": "giveaway", "antwort": befehl if mitmachen else None,
                "grund": T("Term “{text}”", text=giveaway) if giveaway else T("Call {befehl}", befehl=befehl)}
    if befehl:
        return {"art": "spiel", "antwort": befehl, "grund": T("Call {befehl}", befehl=befehl)}
    return None


sp_arbeiter = {}                   # Konto-ID -> laufende Spiele-Erkennung
spiel_zaehler = [0]


class SpielArbeiter:
    def __init__(self, kid, kanaele):
        self.kid = kid
        self.kanaele = tuple(kanaele)
        self.letzte = deque(maxlen=60)
        self.letzte_antwort = {}          # Kanal -> Zeit der letzten automatischen Antwort
        self.gemeldet = {}                # (Kanal, Schluessel) -> Zeit, gegen doppelte Meldungen
        self.wellen = {}                  # Kanal -> {Text: {Nutzer: Zeit}}
        self.sperre = threading.Lock()
        self.ich = None
        self.chats = [chat_holen(kanal) for kanal in self.kanaele]
        for c in self.chats:
            c.nachrichten_hoerer.append(self.nachricht)

    def beenden(self):
        for c in self.chats:
            if self.nachricht in c.nachrichten_hoerer:
                c.nachrichten_hoerer.remove(self.nachricht)
        for kanal in self.kanaele:
            chat_freigeben(kanal)

    def frisch(self, schluessel, sekunden):
        """True, wenn das zu diesem Schluessel lange genug her ist (und merkt es sich dann)."""
        jetzt = time.time()
        with self.sperre:
            if jetzt - self.gemeldet.get(schluessel, 0) < sekunden:
                return False
            self.gemeldet[schluessel] = jetzt
            if len(self.gemeldet) > 2000:
                self.gemeldet = {s: t for s, t in self.gemeldet.items() if jetzt - t < 3600}
        return True

    def eintrag(self, kanal, art, name, text, grund, aktion):
        spiel_zaehler[0] += 1
        e = {"id": spiel_zaehler[0], "zeit": datetime.now().strftime("%H:%M:%S"), "kanal": kanal, "art": art,
             "name": name, "text": text[:300], "grund": grund, "aktion": aktion}
        self.letzte.appendleft(e)
        return e

    def nachricht(self, n):
        k = konto(self.kid)
        if not k or n["login"] == k["login"].lower():
            return
        s, kanal = k["spiele"], n["kanal"]
        befund = spiel_pruefen(s, n)
        if befund and self.frisch((kanal, "text", n["text"].casefold()), 300):   # gleiche Bot-Nachricht nicht doppelt
            self.behandeln(k, s, n, befund)
        if s["wellen"] and n["login"] not in s["bots"]:
            self.welle(s, n)

    def behandeln(self, k, s, n, befund):
        kanal = n["kanal"]
        if befund["art"] == "giveaway":
            gemeldet = s["giveaway_melden"] and self.frisch((kanal, "giveaway"), 120)
            e = self.eintrag(kanal, "giveaway", n["name"], n["text"], befund["grund"],
                             T("reported") if gemeldet else (T("reporting off") if not s["giveaway_melden"] else T("already reported")))
            log(T("Giveaway detected in {kanal} ({grund}): {text}", kanal=kanal, grund=befund["grund"], text=n["text"][:120]), self.kid)
            if gemeldet:
                benachrichtigen(T("Giveaway in {kanal}", kanal=kanal), f"{n['name']}: {n['text']}", tab="spiele", kid=self.kid)
        else:
            e = self.eintrag(kanal, "spiel", n["name"], n["text"], befund["grund"], "")
            log(T("Game detected in {kanal} ({grund}).", kanal=kanal, grund=befund["grund"]), self.kid)
        if befund["antwort"]:
            self.antworten(s, kanal, befund["antwort"], e)
        elif befund["art"] == "spiel":
            e["aktion"] = T("no reply set")

    def antworten(self, s, kanal, text, e):
        jetzt = time.time()
        with self.sperre:
            if jetzt - self.letzte_antwort.get(kanal, 0) < s["pause"]:
                e["aktion"] = (e["aktion"] + ", " if e["aktion"] else "") + T("skipped (pause)")
                return
            self.letzte_antwort[kanal] = jetzt
        e["aktion"] = (e["aktion"] + ", " if e["aktion"] else "") + T("sending “{text}” …", text=text)
        threading.Timer(random.uniform(3, 8), self.senden, args=(kanal, text, e)).start()

    def senden(self, kanal, text, e):
        vorher = e["aktion"].rsplit(", ", 1)[0] if ", " in e["aktion"] else ""
        try:
            if not self.ich:
                self.ich = api(self.kid, "GET", "users")["data"][0]
            streamer = nutzer_holen(self.kid, kanal)
            gesendet, grund = nachricht_senden(self.kid, streamer["id"], self.ich["id"], text, "Spiele")
            ergebnis = T("“{text}” sent", text=text) if gesendet else T("not sent: ") + str(grund)
            log(T("Games: {ergebnis} in {kanal}.", ergebnis=ergebnis, kanal=kanal), self.kid)
        except LoginNoetig:
            konto_status[self.kid] = "login_noetig"
            ergebnis = T("not sent: ") + T("Login expired")
            log(T("Games: login expired. Please log in again under Accounts."), self.kid)
            threading.Thread(target=arbeiter_abgleichen, daemon=True).start()
        except (urllib.error.URLError, OSError, RuntimeError, KeyError, IndexError, TypeError, ValueError) as fehler:
            ergebnis = T("not sent: ") + str(fehler)
            log(T("Games: reply in {kanal} failed ({fehler}).", kanal=kanal, fehler=fehler), self.kid)
        e["aktion"] = (vorher + ", " if vorher else "") + ergebnis

    def welle(self, s, n):
        """Schreiben viele verschiedene Leute kurz hintereinander dasselbe (#... oder !...)?"""
        text = " ".join(n["text"].split())
        if not text or text[0] not in "#!" or len(text) > 40 or text.lower() in s["nie_senden"]:
            return
        kanal, schluessel, jetzt = n["kanal"], text.casefold(), time.time()
        with self.sperre:
            kanal_wellen = self.wellen.setdefault(kanal, {})
            nutzer = kanal_wellen.setdefault(schluessel, {})
            nutzer[n["login"]] = jetzt
            for login in [x for x, t in nutzer.items() if jetzt - t > s["wellen_sekunden"]]:
                del nutzer[login]
            if len(kanal_wellen) > 500:      # aufraeumen
                for t in [x for x, v in kanal_wellen.items() if not v or max(v.values()) < jetzt - 600]:
                    del kanal_wellen[t]
            anzahl = len(nutzer)
        bekannt = any(begriff_in(text, b) for b in s["giveaway_begriffe"])
        if anzahl >= (2 if bekannt else s["wellen_anzahl"]) and self.frisch((kanal, "welle", schluessel), 600):
            grund = T("{n} people in {s} sec.", n=anzahl, s=s["wellen_sekunden"]) + (T(" (giveaway term)") if bekannt else "")
            meldung = s["giveaway_melden"]
            self.eintrag(kanal, "welle", "", text, grund, T("reported") if meldung else T("reporting off"))
            log(T("Chat wave in {kanal}: {n} people write “{text}”.", kanal=kanal, n=anzahl, text=text), self.kid)
            if meldung:
                benachrichtigen(T("Many people write “{text}”", text=text), T("Chat wave in {kanal}: {n} people in {s} seconds. Maybe a giveaway?",
                                kanal=kanal, n=anzahl, s=s["wellen_sekunden"]), tab="spiele", kid=self.kid)


def spiele_soll_laufen(k):
    s = k["spiele"]
    return bool(k["aktiv"] and s["aktiv"] and s["kanaele"])


# ---------- Nutzer-Notizen: Hinweis, wenn ein Zuschauer mit Notiz schreibt ----------

no_arbeiter = {}                   # Konto-ID -> Beobachter fuer Zuschauer mit Notizen


class NotizArbeiter:
    def __init__(self, kid, kanaele):
        self.kid = kid
        self.kanaele = tuple(kanaele)
        self.gesehen = {}                # (Kanal, Zuschauer-ID) -> Zeit der letzten Nachricht
        self.gemeldet = {}               # (Kanal, Zuschauer-ID) -> Zeit der letzten Benachrichtigung
        self.chats = [chat_holen(kanal) for kanal in self.kanaele]
        for c in self.chats:
            c.nachrichten_hoerer.append(self.nachricht)

    def beenden(self):
        for c in self.chats:
            if self.nachricht in c.nachrichten_hoerer:
                c.nachrichten_hoerer.remove(self.nachricht)
        for kanal in self.kanaele:
            chat_freigeben(kanal)

    def nachricht(self, n):
        k = konto(self.kid)
        if not k or not n["user_id"]:
            return
        kanal = n["kanal"]
        name, notizen = notizen_von(self.kid, kanal, n["user_id"])
        if not notizen:
            return
        schluessel = (kanal, n["user_id"])
        jetzt = time.time()
        self.gesehen[schluessel] = jetzt
        einst = k["notizen"]
        if not einst["melden"] or jetzt - self.gemeldet.get(schluessel, 0) < einst["pause_stunden"] * 3600:
            return
        self.gemeldet[schluessel] = jetzt
        text = notizen[0]["text"] + (T(" (+{n} more note)" if len(notizen) == 2 else " (+{n} more notes)", n=len(notizen) - 1) if len(notizen) > 1 else "")
        log(T("Note: {name} writes in {kanal}.", name=n["name"], kanal=kanal), self.kid)
        benachrichtigen(T("{name} writes in {kanal}", name=n["name"], kanal=kanal), T("Your note: {text}", text=text), tab="nutzer", kid=self.kid,
                        extra={"kanal": kanal, "user": n["user_id"]})

    def aktiv_vor(self, kanal, uid):
        t = self.gesehen.get((kanal, uid))
        return int(time.time() - t) if t else None


# ---------- Live-Benachrichtigung fuer Lieblingskanaele ----------

lv_arbeiter = {}                   # Konto-ID -> Beobachter fuer gefolgte/eingetragene Kanaele
live_gemeldet = {}                 # Kanal -> Startzeit des Streams, der schon gemeldet wurde (ueber alle Accounts)
live_gemeldet_sperre = threading.Lock()
LIVE_PRUEFEN = 60                  # Sekunden zwischen zwei Live-Pruefungen
GEFOLGT_NEU = 600                  # Liste der gefolgten Kanaele alle 10 Minuten neu laden


def in_paketen(liste, groesse=100):
    for i in range(0, len(liste), groesse):
        yield liste[i:i + groesse]


class LiveArbeiter:
    def __init__(self, kid):
        self.kid = kid
        self.stopp = threading.Event()
        self.wecker = threading.Event()
        self.status = None             # None (lädt) | "ok" | "scope" | "login" | "fehler"
        self.fehler = None
        self.gefolgt = None            # [{"login", "name"}], None = noch nicht geladen
        self.gefolgt_zeit = 0.0
        self.profile = {}              # Kanal -> {"name", "bild"} oder None (gibt es nicht)
        self.live = {}                 # Kanal -> {"name", "titel", "spiel", "seit", "zuschauer"}
        self.bekannt = set()           # Kanaele, deren Zustand schon einmal geprueft wurde
        self.geprueft = None           # Zeit der letzten Live-Pruefung
        self.letzte = deque(maxlen=30)
        threading.Thread(target=self.laufen, daemon=True).start()

    def beenden(self):
        self.stopp.set()
        self.wecker.set()

    def laufen(self):
        while not self.stopp.is_set():
            warten = LIVE_PRUEFEN
            try:
                self.runde()
                self.fehler = None
            except LoginNoetig:
                self.status, warten, self.gefolgt = "login", 300, None   # nach neuem Login alles neu laden
            except Exception as fehler:             # nie dauerhaft ausfallen
                self.fehler, warten = str(fehler), 60
            self.wecker.wait(warten)
            self.wecker.clear()

    def runde(self):
        k = konto(self.kid)
        if not k:
            return
        einst = k["live"]
        if self.gefolgt is None or time.time() - self.gefolgt_zeit > GEFOLGT_NEU:
            self.gefolgt_laden()
        kanaele = list(dict.fromkeys([g["login"] for g in self.gefolgt or []] + einst["eigene"]))
        self.profile_laden([x for x in kanaele if x not in self.profile])
        if not einst["aktiv"]:
            self.live, self.bekannt, self.geprueft = {}, set(), None   # aus: nichts pruefen, nichts melden
            return
        live = {}
        for paket in in_paketen([x for x in kanaele if self.profile.get(x) is not False]):
            d = api(self.kid, "GET", "streams?first=100&" + "&".join("user_login=" + urllib.parse.quote(x) for x in paket))
            for s in d.get("data") or []:
                if s.get("type", "live") == "live":
                    live[s["user_login"].lower()] = {"name": s.get("user_name") or s["user_login"], "titel": s.get("title", ""),
                                                     "spiel": s.get("game_name", ""), "seit": s.get("started_at", ""),
                                                     "zuschauer": s.get("viewer_count", 0)}
        for login, s in live.items():
            melden = einst["melden"].get(login, login in einst["eigene"])
            if login in self.bekannt and login not in self.live and melden:
                self.melden(login, s)
        self.live = live
        self.bekannt = set(kanaele)
        self.geprueft = time.time()

    def gefolgt_laden(self):
        if "user:read:follows" not in token_scopes(self.kid):
            self.status, self.gefolgt, self.gefolgt_zeit = "scope", [], time.time()
            return
        ich = ich_holen(self.kid)
        liste, weiter = [], ""
        for _ in range(50):                    # hoechstens 5000 Kanaele
            d = api(self.kid, "GET", f"channels/followed?user_id={ich['id']}&first=100"
                    + (f"&after={urllib.parse.quote(weiter)}" if weiter else ""))
            liste += [{"login": x["broadcaster_login"].lower(), "name": x.get("broadcaster_name") or x["broadcaster_login"]}
                      for x in d.get("data") or []]
            weiter = (d.get("pagination") or {}).get("cursor")
            if not weiter:
                break
        self.gefolgt, self.gefolgt_zeit, self.status = liste, time.time(), "ok"

    def profile_laden(self, logins):
        for paket in in_paketen(logins):
            d = api(self.kid, "GET", "users?" + "&".join("login=" + urllib.parse.quote(x) for x in paket))
            gefunden = {u["login"].lower(): u for u in d.get("data") or []}
            for x in paket:
                u = gefunden.get(x)
                self.profile[x] = {"name": u.get("display_name") or x, "bild": u.get("profile_image_url", "")} if u else False

    def melden(self, login, s):
        with live_gemeldet_sperre:              # folgen zwei Accounts demselben Kanal: nur einmal melden
            if live_gemeldet.get(login) == s["seit"]:
                return
            live_gemeldet[login] = s["seit"]
        text = " · ".join(x for x in (s["spiel"], s["titel"]) if x) or T("Live on Twitch now")
        self.letzte.appendleft({"zeit": datetime.now().strftime("%H:%M"), "login": login, "name": s["name"],
                                "spiel": s["spiel"], "titel": s["titel"]})
        log(T("Live: {name} is live", name=s["name"]) + (f" ({s['spiel']})" if s["spiel"] else "") + ".", self.kid)
        benachrichtigen(T("{name} is live", name=s["name"]), text, url=f"https://www.twitch.tv/{login}")


def live_liste(k):
    """Alle Kanaele fuer den Live-Tab: gefolgte und selbst eingetragene, live zuerst."""
    einst, la = k["live"], lv_arbeiter.get(k["id"])
    gefolgt = {g["login"]: g["name"] for g in (la.gefolgt or [])} if la else {}
    liste = []
    for login in dict.fromkeys(list(gefolgt) + einst["eigene"]):
        p = la.profile.get(login) if la else None
        s = la.live.get(login) if la else None
        liste.append({
            "login": login, "name": (p or {}).get("name") or gefolgt.get(login) or login, "bild": (p or {}).get("bild", ""),
            "gefolgt": login in gefolgt, "eigen": login in einst["eigene"], "unbekannt": p is False,
            "melden": einst["melden"].get(login, login in einst["eigene"]), "live": s,
        })
    liste.sort(key=lambda x: (not x["live"], not x["melden"], x["name"].lower()))
    return liste


# ---------- Gruss beim Live-Gehen ----------

gr_arbeiter = {}                   # Konto-ID -> Beobachter fuer die Gruss-Kanaele
GRUSS_SPERRE_STD = 3               # nach einem Gruss mindestens so lange nicht nochmal (z. B. Stream-Neustart)


def stream_alter(seit):
    """Sekunden seit Streamstart (ISO-Zeit von Twitch), None wenn unbekannt."""
    try:
        start = datetime.fromisoformat(str(seit).replace("Z", "+00:00"))
        return max(0.0, time.time() - start.timestamp())
    except ValueError:
        return None


def gruss_merken(kid, login, seit):
    with sperre:
        e = kopie(einstellungen)
        for k in e["konten"]:
            if k["id"] == kid:
                g = k["gruss"]["gesendet"]
                g[login] = {"seit": seit, "zeit": int(time.time())}
                for alt in [x for x, w in g.items() if time.time() - w["zeit"] > 7 * 86400]:
                    del g[alt]                 # Aufraeumen: nur die letzten 7 Tage merken
        speichern(e)


def gruss_text_fuellen(text, s):
    werte = {"kanal": s.get("user_name") or s.get("user_login", ""), "spiel": s.get("game_name", ""),
             "titel": s.get("title", "")}
    return platzhalter_ersetzen(text, werte).strip()


class GrussArbeiter:
    def __init__(self, kid, kanaele):
        self.kid = kid
        self.kanaele = tuple(kanaele)
        self.stopp = threading.Event()
        self.fehler = None
        self.live = {}                 # Kanal -> Stream-Daten von Twitch
        self.bekannt = set()           # Kanaele, die schon einmal geprueft wurden
        self.uebersprungen = {}        # Kanal -> Streamstart, der bewusst nicht gegruesst wird (zu spaet)
        self.geplant = {}              # Kanal -> Zeitpunkt, zu dem der Gruss gesendet wird
        self.unbekannt = set()         # Kanaele, die es bei Twitch nicht gibt
        self.letzter_text = None
        self.letzte = deque(maxlen=30)
        threading.Thread(target=self.laufen, daemon=True).start()

    def beenden(self):
        self.stopp.set()

    def laufen(self):
        try:
            d = api(self.kid, "GET", "users?" + "&".join("login=" + urllib.parse.quote(x) for x in self.kanaele))
            da = {u["login"].lower() for u in d.get("data") or []}
            self.unbekannt = set(self.kanaele) - da
        except LoginNoetig:
            return
        except Exception:
            pass
        while not self.stopp.is_set():
            try:
                self.runde()
                self.fehler = None
            except LoginNoetig:
                self.fehler = T("Login expired")
                self.stopp.wait(300)
                continue
            except Exception as fehler:
                self.fehler = str(fehler)
            self.stopp.wait(LIVE_PRUEFEN)

    def runde(self):
        k = konto(self.kid)
        if not k:
            return
        einst = k["gruss"]
        pruefen = [x for x in self.kanaele if x not in self.unbekannt]
        live = {}
        for paket in in_paketen(pruefen):
            d = api(self.kid, "GET", "streams?first=100&" + "&".join("user_login=" + urllib.parse.quote(x) for x in paket))
            for s in d.get("data") or []:
                if s.get("type", "live") == "live":
                    live[s["user_login"].lower()] = s
        for login, s in live.items():
            seit = s.get("started_at", "")
            schon = einst["gesendet"].get(login)
            if schon and (schon["seit"] == seit or time.time() - schon["zeit"] < GRUSS_SPERRE_STD * 3600):
                continue                         # diesen Stream schon gegruesst
            if login in self.geplant or self.uebersprungen.get(login) == seit:
                continue
            gerade_live = login in self.bekannt and login not in self.live
            alter = stream_alter(seit)
            if not gerade_live and (alter is None or alter > einst["spaet_minuten"] * 60):
                self.uebersprungen[login] = seit   # Stream laeuft schon zu lange: nicht mehr gruessen
                log(T("Greeting: {name} has been live for a while, no greeting.", name=s.get("user_name") or login), self.kid)
                continue
            warten = random.uniform(einst["verzoegerung_min"], einst["verzoegerung_max"])
            self.geplant[login] = time.time() + warten
            threading.Thread(target=self.gruessen, args=(login, s, warten), daemon=True).start()
        self.live = live
        self.bekannt = set(pruefen)

    def gruessen(self, login, s, warten):
        try:
            if self.stopp.wait(warten):
                return
            k = konto(self.kid)
            einst = k["gruss"] if k else None
            if not einst or not einst["aktiv"] or login not in einst["kanaele"]:
                return
            if login not in self.live:               # inzwischen wieder offline
                return
            texte = einst["texte"]
            if not texte:
                return
            vorlage = random.choice([t for t in texte if t != self.letzter_text] or texte)
            self.letzter_text = vorlage              # die Vorlage merken, nicht den ausgefuellten Text
            text = gruss_text_fuellen(vorlage, s)
            name = s.get("user_name") or login
            try:
                gesendet, grund = nachricht_senden(self.kid, s["user_id"], ich_holen(self.kid)["id"], text, "Gruß")
            except LoginNoetig:
                gesendet, grund = False, T("Login expired")
            except Exception as fehler:
                gesendet, grund = False, str(fehler)
            gruss_merken(self.kid, login, s.get("started_at", ""))   # auch bei Fehler: nicht immer wieder versuchen
            self.letzte.appendleft({"zeit": datetime.now().strftime("%H:%M"), "kanal": name, "text": text,
                                    "ok": gesendet, "grund": grund or ""})
            log(T("Greeting to {name}: “{text}”", name=name, text=text) + (T(" sent.") if gesendet else T(" not sent ({grund}).", grund=grund)), self.kid)
        finally:
            self.geplant.pop(login, None)


# ---------- Taegliche Befehle (!daily, !claim ...) ----------

tg_arbeiter = {}                   # Konto-ID -> Sender fuer taegliche Befehle


def taeglich_merken(kid, eid, tag):
    with sperre:
        e = kopie(einstellungen)
        for k in e["konten"]:
            if k["id"] == kid:
                k["taeglich"]["gesendet"][eid] = tag
        speichern(e)


class TaeglichArbeiter:
    def __init__(self, kid):
        self.kid = kid
        self.stopp = threading.Event()
        self.wecker = threading.Event()
        self.fehler = None
        self.live = {}                 # Kanal -> Stream-Daten (nur Kanaele, die gebraucht werden)
        self.geplant = {}              # Eintrag-ID -> Sendezeitpunkt
        self.letzte = deque(maxlen=30)
        threading.Thread(target=self.laufen, daemon=True).start()

    def beenden(self):
        self.stopp.set()
        self.wecker.set()

    def laufen(self):
        while not self.stopp.is_set():
            try:
                self.runde()
                self.fehler = None
            except LoginNoetig:
                self.fehler = T("Login expired")
            except Exception as fehler:
                self.fehler = str(fehler)
            self.wecker.wait(LIVE_PRUEFEN)
            self.wecker.clear()

    def faellig(self, einst, heute):
        jetzt = datetime.now().strftime("%H:%M")
        return [e for e in einst["eintraege"]
                if e["aktiv"] and e["kanal"] and e["text"] and einst["gesendet"].get(e["id"]) != heute
                and e["id"] not in self.geplant and (not e["ab"] or jetzt >= e["ab"])]

    def runde(self):
        k = konto(self.kid)
        if not k:
            return
        einst, heute = k["taeglich"], datetime.now().strftime("%Y-%m-%d")
        offen = self.faellig(einst, heute)
        brauchen = sorted({e["kanal"] for e in offen if e["nur_live"]})
        live = {}
        for paket in in_paketen(brauchen):
            d = api(self.kid, "GET", "streams?first=100&" + "&".join("user_login=" + urllib.parse.quote(x) for x in paket))
            for s in d.get("data") or []:
                if s.get("type", "live") == "live":
                    live[s["user_login"].lower()] = s
        self.live = live
        pro_kanal = {}
        for e in offen:
            if e["nur_live"] and e["kanal"] not in live:
                continue
            # mehrere Befehle im selben Kanal: nacheinander, nicht im selben Moment
            versatz = pro_kanal.get(e["kanal"], 0)
            pro_kanal[e["kanal"]] = versatz + random.uniform(8, 20)
            warten = random.uniform(einst["verzoegerung_min"], einst["verzoegerung_max"]) + versatz
            self.geplant[e["id"]] = time.time() + warten
            threading.Thread(target=self.senden, args=(e["id"], warten, heute), daemon=True).start()

    def senden(self, eid, warten, heute):
        try:
            if self.stopp.wait(warten):
                return
            k = konto(self.kid)
            einst = k["taeglich"] if k else None
            e = next((x for x in (einst or {}).get("eintraege", []) if x["id"] == eid), None)
            if not einst or not einst["aktiv"] or not e or not e["aktiv"] or einst["gesendet"].get(eid) == heute:
                return
            if e["nur_live"] and e["kanal"] not in self.live:
                return                               # inzwischen offline: spaeter nochmal
            try:
                s = self.live.get(e["kanal"])
                ziel = s["user_id"] if s else (nutzer_holen(self.kid, e["kanal"]) or {}).get("id")
                if not ziel:
                    gesendet, grund = False, T("Channel not found")
                else:
                    gesendet, grund = nachricht_senden(self.kid, ziel, ich_holen(self.kid)["id"], e["text"], "Täglich")
            except LoginNoetig:
                gesendet, grund = False, T("Login expired")
            except Exception as fehler:
                gesendet, grund = False, str(fehler)
            taeglich_merken(self.kid, eid, heute)   # auch bei Fehler: heute nicht dauernd wiederholen
            self.letzte.appendleft({"zeit": datetime.now().strftime("%d.%m. %H:%M"), "kanal": e["kanal"], "text": e["text"],
                                    "ok": gesendet, "grund": grund or ""})
            log(T("Daily: “{text}” in {kanal}", text=e["text"], kanal=e["kanal"]) + (T(" sent.") if gesendet else T(" not sent ({grund}).", grund=grund)), self.kid)
        finally:
            self.geplant.pop(eid, None)


def taeglich_soll_laufen(k):
    return bool(client_id() and k["aktiv"] and k["taeglich"]["aktiv"]
                and any(e["aktiv"] and e["kanal"] and e["text"] for e in k["taeglich"]["eintraege"])
                and k["id"] in tokens and konto_status.get(k["id"]) != "login_noetig")


# ---------- Mod-Ansicht: Live-Chat mit Loeschen/Timeout/Bann, Erstschreiber hervorgehoben ----------

mo_arbeiter = {}                   # Konto-ID -> Chat-Puffer der Mod-Ansicht
MOD_PUFFER = 300


class ModArbeiter:
    def __init__(self, kid, kanal):
        self.kid = kid
        self.kanal = kanal
        self.lauf_id = neue_id()
        self.nr = 0
        self.puffer = deque(maxlen=MOD_PUFFER)
        self.sperre = threading.Lock()
        self.streamer = None
        self.erst_gemeldet = 0.0
        self.chat = chat_holen(kanal)
        self.chat.nachrichten_hoerer.append(self.nachricht)
        self.chat.loesch_hoerer.append(self.geloescht)
        threading.Thread(target=self.streamer_holen, daemon=True).start()

    def beenden(self):
        for liste, f in ((self.chat.nachrichten_hoerer, self.nachricht), (self.chat.loesch_hoerer, self.geloescht)):
            if f in liste:
                liste.remove(f)
        chat_freigeben(self.kanal)

    def streamer_holen(self):
        for _ in range(10):
            try:
                self.streamer = nutzer_holen(self.kid, self.kanal)
                return
            except LoginNoetig:
                return
            except Exception:
                time.sleep(30)

    def nachricht(self, n):
        with self.sperre:
            self.nr += 1
            self.puffer.append({
                "nr": self.nr, "id": n["id"], "zeit": datetime.now().strftime("%H:%M"), "user_id": n["user_id"],
                "login": n["login"], "name": n["name"], "farbe": n.get("farbe", ""), "text": n["text"],
                "abzeichen": sorted(n["abzeichen"]), "erst": n["erstschreiber"], "emotes": n.get("emotes", {}),
                "geloescht": "",
            })
        k = konto(self.kid)
        if n["erstschreiber"] and k and k["modansicht"]["erst_melden"] and time.time() - self.erst_gemeldet > 10:
            self.erst_gemeldet = time.time()       # bei vielen auf einmal nicht jede einzeln
            benachrichtigen(T("First-time chatter in {kanal}", kanal=self.kanal), f"{n['name']}: {n['text'][:200]}", tab="mod", kid=self.kid)

    def geloescht(self, e):
        with self.sperre:
            for m in self.puffer:
                if e["art"] == "nachricht" and m["id"] == e["id"]:
                    m["geloescht"] = m["geloescht"] or T("deleted")
                elif e["art"] == "nutzer" and m["user_id"] == e["user_id"]:
                    m["geloescht"] = f"Timeout {fmt_dauer_kurz(e['dauer'])}" if e["dauer"] else T("banned")
                elif e["art"] == "alles":
                    m["geloescht"] = m["geloescht"] or T("chat cleared")

    def seit(self, nr):
        with self.sperre:
            neu = [dict(m) for m in self.puffer if m["nr"] > nr]
            weg = {m["nr"]: m["geloescht"] for m in self.puffer if m["geloescht"]}
        return neu, weg

    def aktion(self, typ, nr, dauer, grund):
        """Loeschen / Timeout / Bann fuer eine Nachricht aus dem Puffer. -> (ok, Fehlertext)"""
        with self.sperre:
            m = next((x for x in self.puffer if x["nr"] == nr), None)
        if not m:
            return False, T("Message is no longer in the history")
        if not self.streamer:
            self.streamer_holen()
        if not self.streamer:
            return False, T("Channel not found")
        recht = mod_rechte(self.kid, self.kanal) or mod_rechte_pruefen(self.kid, self.kanal)
        if recht != "ok":
            return False, {"kein_mod": T("You aren't a moderator in this channel"),
                           "scope": T("Please log the account in again")}.get(recht, T("Mod rights unclear"))
        basis = f"broadcaster_id={self.streamer['id']}&moderator_id={ich_holen(self.kid)['id']}"
        if typ == "loeschen":
            api(self.kid, "DELETE", f"moderation/chat?{basis}&message_id={urllib.parse.quote(m['id'])}")
            vermerk = T("deleted")
        else:
            daten = {"user_id": m["user_id"], "reason": grund or T("Mod view")}
            if typ == "timeout":
                daten["duration"] = dauer
            api(self.kid, "POST", f"moderation/bans?{basis}", json_daten={"data": daten})
            vermerk = f"Timeout {fmt_dauer_kurz(dauer)}" if typ == "timeout" else T("banned")
        with self.sperre:
            for x in self.puffer:
                if x["nr"] == nr or (typ != "loeschen" and x["user_id"] == m["user_id"]):
                    x["geloescht"] = vermerk
        statistik_zaehlen(self.kid, "mod", typ)
        statistik_zaehlen(self.kid, "mod_quelle", "Mod-Ansicht")
        strafe_merken(self.kid, self.kanal, m["user_id"], m["name"], m["login"], "Mod-Ansicht",
                      {"loeschen": T("Message deleted"), "timeout": f"Timeout {fmt_dauer_kurz(dauer)}", "bann": T("Ban")}[typ],
                      grund or T("manually"), m["text"],
                      {"a": {"typ": typ, "dauer": dauer, "stufe": None}, "grund": grund or None, "manuell": not grund})
        log(T("Mod view: {name} -> {vermerk}.", name=m["name"], vermerk=vermerk), self.kid)
        return True, ""


def fmt_dauer_kurz(s):
    s = int(s or 0)
    for teiler, name in ((86400, "d"), (3600, "hrs."), (60, "min.")):
        if s >= teiler and s % teiler == 0:
            return f"{s // teiler} {T(name)}"
    return f"{s} {T('sec.')}"


def modansicht_soll_laufen(k):
    return bool(k["aktiv"] and k["modansicht"]["aktiv"] and k["modansicht"]["kanal"])


def gruss_soll_laufen(k):
    return bool(client_id() and k["aktiv"] and k["gruss"]["aktiv"] and k["gruss"]["kanaele"]
                and k["id"] in tokens and konto_status.get(k["id"]) != "login_noetig")


def live_soll_laufen(k):
    return bool(client_id() and k["aktiv"] and k["id"] in tokens
                and konto_status.get(k["id"]) != "login_noetig")


def notizen_soll_laufen(k):
    return bool(k["aktiv"] and notiz_kanaele(k["id"]))


def events_kanal(k):
    # Jede Funktion hat ihren eigenen Kanal. Leer = Funktion bleibt aus.
    return k["events"]["kanal"]


def events_soll_laufen(k):
    return bool(client_id() and k["aktiv"] and k["events"]["aktiv"] and events_kanal(k)
                and k["id"] in tokens and konto_status.get(k["id"]) != "login_noetig")


def timer_soll_laufen(k):
    return bool(client_id() and k["aktiv"] and k["timer"]["aktiv"] and k["timer"]["kanal"]
                and k["id"] in tokens and konto_status.get(k["id"]) != "login_noetig")


def arbeiter_abgleichen():
    """Startet/stoppt die Timer passend zu den Einstellungen."""
    with arbeiter_sperre, sperre:
        ids = set()
        for k in einstellungen["konten"]:
            ids.add(k["id"])
            a = arbeiter.get(k["id"])
            soll = timer_soll_laufen(k)
            if a and (not soll or a.kanal != k["timer"]["kanal"]):
                a.beenden()
                del arbeiter[k["id"]]
                a = None
            if soll and not a:
                arbeiter[k["id"]] = TimerArbeiter(k["id"])

            ea = ev_arbeiter.get(k["id"])
            soll = events_soll_laufen(k)
            if ea and (not soll or ea.kanal != events_kanal(k)):
                ea.beenden()
                del ev_arbeiter[k["id"]]
                ea = None
            if soll and not ea:
                ev_arbeiter[k["id"]] = EventArbeiter(k["id"], events_kanal(k))

            fa = fi_arbeiter.get(k["id"])
            soll = filter_soll_laufen(k)
            if fa and (not soll or fa.kanal != k["filter"]["kanal"]):
                fa.beenden()
                del fi_arbeiter[k["id"]]
                fa = None
            if soll and not fa:
                fi_arbeiter[k["id"]] = FilterArbeiter(k["id"], k["filter"]["kanal"])

            la = ls_arbeiter.get(k["id"])
            soll = spam_soll_laufen(k)
            if la and (not soll or la.kanal != k["spam"]["kanal"]):
                la.beenden()
                del ls_arbeiter[k["id"]]
                la = None
            if soll and not la:
                ls_arbeiter[k["id"]] = SpamArbeiter(k["id"], k["spam"]["kanal"])

            ra = er_arbeiter.get(k["id"])
            soll = erwaehnungen_soll_laufen(k)
            if ra and (not soll or ra.kanaele != tuple(k["erwaehnungen"]["kanaele"])):
                alte = ra.letzte                     # Liste der Erwaehnungen behalten
                ra.beenden()
                del er_arbeiter[k["id"]]
                ra = None
                if soll:
                    er_arbeiter[k["id"]] = ErwaehnungArbeiter(k["id"], k["erwaehnungen"]["kanaele"])
                    er_arbeiter[k["id"]].letzte = alte
                    ra = er_arbeiter[k["id"]]
            if soll and not ra:
                er_arbeiter[k["id"]] = ErwaehnungArbeiter(k["id"], k["erwaehnungen"]["kanaele"])

            sa = sp_arbeiter.get(k["id"])
            soll = spiele_soll_laufen(k)
            if sa and (not soll or sa.kanaele != tuple(k["spiele"]["kanaele"])):
                alte = sa.letzte
                sa.beenden()
                del sp_arbeiter[k["id"]]
                sa = None
                if soll:
                    sa = sp_arbeiter[k["id"]] = SpielArbeiter(k["id"], k["spiele"]["kanaele"])
                    sa.letzte = alte
            if soll and not sa:
                sp_arbeiter[k["id"]] = SpielArbeiter(k["id"], k["spiele"]["kanaele"])

            na = no_arbeiter.get(k["id"])
            soll = notizen_soll_laufen(k)
            kanaele = notiz_kanaele(k["id"]) if soll else ()
            if na and (not soll or na.kanaele != kanaele):
                alt_gesehen, alt_gemeldet = na.gesehen, na.gemeldet
                na.beenden()
                del no_arbeiter[k["id"]]
                na = None
                if soll:
                    na = no_arbeiter[k["id"]] = NotizArbeiter(k["id"], kanaele)
                    na.gesehen, na.gemeldet = alt_gesehen, alt_gemeldet
            if soll and not na:
                no_arbeiter[k["id"]] = NotizArbeiter(k["id"], kanaele)

            lv = lv_arbeiter.get(k["id"])
            soll = live_soll_laufen(k)
            if lv and not soll:
                lv.beenden()
                del lv_arbeiter[k["id"]]
                lv = None
            if soll and not lv:
                lv_arbeiter[k["id"]] = LiveArbeiter(k["id"])

            ga = gr_arbeiter.get(k["id"])
            soll = gruss_soll_laufen(k)
            if ga and (not soll or ga.kanaele != tuple(k["gruss"]["kanaele"])):
                alte, alt_letzter = ga.letzte, ga.letzter_text
                ga.beenden()
                del gr_arbeiter[k["id"]]
                ga = None
                if soll:
                    ga = gr_arbeiter[k["id"]] = GrussArbeiter(k["id"], k["gruss"]["kanaele"])
                    ga.letzte, ga.letzter_text = alte, alt_letzter
            if soll and not ga:
                gr_arbeiter[k["id"]] = GrussArbeiter(k["id"], k["gruss"]["kanaele"])

            ta = tg_arbeiter.get(k["id"])
            soll = taeglich_soll_laufen(k)
            if ta and not soll:
                ta.beenden()
                del tg_arbeiter[k["id"]]
            elif soll and not ta:
                tg_arbeiter[k["id"]] = TaeglichArbeiter(k["id"])

            ma = mo_arbeiter.get(k["id"])
            soll = modansicht_soll_laufen(k)
            if ma and (not soll or ma.kanal != k["modansicht"]["kanal"]):
                ma.beenden()
                del mo_arbeiter[k["id"]]
                ma = None
            if soll and not ma:
                mo_arbeiter[k["id"]] = ModArbeiter(k["id"], k["modansicht"]["kanal"])
        for liste in (arbeiter, ev_arbeiter, fi_arbeiter, ls_arbeiter, er_arbeiter, sp_arbeiter, no_arbeiter, lv_arbeiter,
                      gr_arbeiter, tg_arbeiter, mo_arbeiter):
            for kid in list(liste):
                if kid not in ids:
                    liste.pop(kid).beenden()


# ---------- Autostart ----------

def autostart_an():
    return os.path.exists(AUTOSTART_LINK)


def autostart_setzen(an):
    if os.name != "nt":
        return
    alt = os.path.join(STARTUP_ORDNER, "Twitch Timer.lnk")
    if os.path.exists(alt):
        try:
            os.remove(alt)
        except OSError:
            pass
    if not an:
        try:
            os.remove(AUTOSTART_LINK)
            log(T("Autostart turned off."))
        except OSError:
            pass
        return
    try:
        verknuepfung_anlegen(AUTOSTART_LINK, " --autostart")
        log(T("Autostart turned on.") if autostart_an() else T("Autostart couldn't be set up."))
    except (OSError, subprocess.SubprocessError) as fehler:
        log(T("Autostart couldn't be set up: {fehler}", fehler=fehler))


def verknuepfung_anlegen(pfad, argumente=""):
    """Windows-Verknuepfung auf QuokBot (ohne Konsolenfenster, mit QuokBot-Symbol)."""
    if not os.path.exists(ICON_DATEI):
        icon_datei_schreiben()
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    umgebung = {**os.environ, "QUOKBOT_LINK": pfad, "QUOKBOT_ARGS": argumente,
                "QUOKBOT_PYW": pyw if os.path.exists(pyw) else sys.executable,
                "QUOKBOT_SKRIPT": os.path.abspath(__file__), "QUOKBOT_ICON": ICON_DATEI}
    befehl = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:QUOKBOT_LINK);"
              "$s.TargetPath = $env:QUOKBOT_PYW;"
              "$s.Arguments = [char]34 + $env:QUOKBOT_SKRIPT + [char]34 + $env:QUOKBOT_ARGS;"
              "$s.WorkingDirectory = Split-Path $env:QUOKBOT_SKRIPT;"
              "$s.IconLocation = $env:QUOKBOT_ICON + ',0';"
              "$s.Description = 'QuokBot';"
              "$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", befehl], env=umgebung,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=30, check=False)


def desktop_ordner():
    """Echter Desktop-Ordner (auch wenn er per OneDrive umgeleitet ist)."""
    vorgabe = os.path.join(os.path.expanduser("~"), "Desktop")
    try:
        import ctypes
        puffer = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, puffer) == 0:   # CSIDL_DESKTOPDIRECTORY
            return puffer.value or vorgabe
    except Exception:
        pass
    return vorgabe


def desktop_link_anlegen():
    """-> (ok, Text fuer die Oberflaeche)"""
    if os.name != "nt":
        return False, T("Only works on Windows.")
    pfad = os.path.join(desktop_ordner(), "QuokBot.lnk")
    try:
        alt = os.path.join(os.path.dirname(pfad), "Twitch Timer.lnk")
        if os.path.exists(alt):
            os.remove(alt)
        verknuepfung_anlegen(pfad)
    except (OSError, subprocess.SubprocessError) as fehler:
        log(T("Desktop shortcut couldn't be created: {fehler}", fehler=fehler))
        return False, T("That didn't work, details are in the log.")
    if not os.path.exists(pfad):
        log(T("Desktop shortcut couldn't be created."))
        return False, T("That didn't work, details are in the log.")
    log(T("Desktop shortcut created."))
    return True, T("The “QuokBot” shortcut is now on your desktop.")


# ---------- Befehle (Konsole und Oberflaeche) ----------

HILFE = """Commands:
  restart                 restart QuokBot
  quit                    quit QuokBot
  resettimer [ACCOUNT]    reset the timer to the last rolled time
  settimer TIME [ACCOUNT] set the timer: 5 | 1.5 | 90s | 2:30 | 0 (= now)
  status                  show the state of all accounts
  help                    show this help
  (without ACCOUNT, the first running timer is used)"""


def dauer_lesen(text):
    """Wandelt '5', '1.5', '90s', '2m', '2:30' in Sekunden um (None wenn ungueltig)."""
    text = text.strip().lower().replace(",", ".")
    try:
        if ":" in text:
            minuten, sekunden = text.split(":", 1)
            wert = float(minuten) * 60 + float(sekunden)
        else:
            wert = None
            for endung, faktor in (("sek", 1), ("s", 1), ("min", 60), ("m", 60)):
                if text.endswith(endung):
                    wert = float(text[:-len(endung)]) * faktor
                    break
            if wert is None:
                wert = float(text) * 60
    except ValueError:
        return None
    return wert if wert >= 0 else None


def ziel_arbeiter(kid=None, name=None):
    with arbeiter_sperre:
        if kid:
            return arbeiter.get(kid)
        if name:
            name = name.lower().lstrip("@")
            for k in einstellungen["konten"]:
                if name in (k["login"].lower(), k["name"].lower()):
                    return arbeiter.get(k["id"])
            return None
        return next(iter(arbeiter.values()), None)


def neustarten():
    log(T("Restarting ..."))
    statistik_speichern()
    try:
        open(NEUSTART_MARKE, "w").close()   # nach dem Neustart kein zweites Fenster oeffnen
    except OSError:
        pass
    tray_entfernen()
    erneuern_abwarten()
    if os.environ.get("QUOKBOT_BAT"):
        os._exit(NEUSTART_CODE)          # die .bat-Datei startet das Skript wieder
    flags = 0 if OHNE_KONSOLE else getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    subprocess.Popen([sys.executable, os.path.abspath(__file__)] + sys.argv[1:],
                     cwd=ORDNER, creationflags=flags)
    os._exit(0)


def beenden():
    log(T("QuokBot is quitting."))
    statistik_speichern()
    tray_entfernen()
    try:
        fenster_schliessen()
    except Exception:
        pass
    erneuern_abwarten()
    os._exit(0)


def fenster_schliessen():
    """Schliesst offene Oberflaechen-Fenster (beim Beenden)."""
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes as w
    user32 = ctypes.windll.user32
    user32.FindWindowW.argtypes = [w.LPCWSTR, w.LPCWSTR]
    user32.FindWindowW.restype = w.HWND
    user32.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    for _ in range(20):
        hwnd = user32.FindWindowW("Chrome_WidgetWin_1", FENSTER_TITEL)
        if not hwnd:
            return
        user32.PostMessageW(hwnd, 0x0010, 0, 0)    # WM_CLOSE
        time.sleep(0.1)


def befehl_ausfuehren(zeile, kid=None):
    teile = zeile.strip().split()
    if not teile:
        return
    befehl = teile[0].lower().lstrip("!/")

    if befehl == "restart":
        threading.Timer(0.3, neustarten).start()

    elif befehl in ("quit", "beenden", "exit"):
        threading.Timer(0.3, beenden).start()

    elif befehl == "resettimer":
        a = ziel_arbeiter(kid, teile[1] if len(teile) > 1 else None)
        if a:
            a.setzen()
        else:
            log(T("No running timer found."), kid)

    elif befehl == "settimer":
        sekunden = dauer_lesen(teile[1]) if len(teile) > 1 else None
        if sekunden is None:
            log(T("Usage: settimer 5  |  settimer 90s  |  settimer 2:30 [account]"), kid)
            return
        a = ziel_arbeiter(kid, teile[2] if len(teile) > 2 else None)
        if a:
            a.setzen(sekunden)
        else:
            log(T("No running timer found."), kid)

    elif befehl == "status":
        for k in einstellungen["konten"]:
            a = arbeiter.get(k["id"])
            if not a:
                log(T("Timer isn't running (off, paused or login needed)."), k["id"])
                continue
            _, minimum, maximum, name = a.modus()
            da = [n for n in k["timer"]["nutzer"] if n in a.chat.anwesend]
            rest = (T("next message in about {zeit}", zeit=zeit_text(a.timer["ende"] - time.time()))
                    if a.timer["aktiv"] else T("no countdown (offline?)"))
            log(T("{kanal} | mode {modus} ({min}-{max} min.) | in chat: {namen} | {rest}", kanal=k["timer"]["kanal"], modus=T(MODUS_EN[name]),
                  min=f"{minimum:g}", max=f"{maximum:g}", namen=", ".join(da) or T("nobody"), rest=rest), k["id"])

    elif befehl in ("help", "hilfe", "?"):
        for z in T(HILFE).splitlines():
            log(z)

    else:
        log(T("Unknown command '{befehl}'. Type help for all commands.", befehl=teile[0]))


def eingabe_lesen():
    while True:
        try:
            zeile = input()
        except (EOFError, KeyboardInterrupt, RuntimeError):
            return
        try:
            befehl_ausfuehren(zeile)
        except Exception as fehler:
            log(T("Command failed: {fehler}", fehler=fehler))


# ---------- Emotes (Twitch und 7TV) ----------
# Die Liste dient der Oberflaeche: Emote-Auswahl und Bilder statt Emote-Namen.
# Im Chat selbst bleiben Emotes einfach Woerter, Twitch/7TV zeigen sie dort als Bild.

emote_cache = {}
emote_sperre = threading.Lock()


def gecacht(schluessel, laden, dauer=1800):
    with emote_sperre:
        alt = emote_cache.get(schluessel)
    if alt and time.time() - alt[0] < dauer:
        return alt[1]
    try:
        wert = laden()
    except LoginNoetig:
        raise
    except Exception:
        return alt[1] if alt else []
    with emote_sperre:
        emote_cache[schluessel] = (time.time(), wert)
    return wert


def twitch_emotes(daten, bereich):
    return [{"n": x["name"], "u": f"https://static-cdn.jtvnw.net/emoticons/v2/{x['id']}/default/dark/1.0",
             "q": "twitch", "b": bereich} for x in daten or [] if x.get("name") and x.get("id")]


def stv_emotes(liste, bereich):
    ergebnis = []
    for x in liste or []:
        host = ((x.get("data") or {}).get("host") or {})
        if x.get("name") and host.get("url"):
            ergebnis.append({"n": x["name"], "u": "https:" + host["url"] + "/1x.webp", "q": "7tv", "b": bereich})
    return ergebnis


def json_holen(url):
    status, d = http("GET", url)
    if status != 200:
        raise RuntimeError(f"{url}: {status}")
    return d


def eigene_emotes(kid):
    ich = konto(kid)["twitch_id"] if konto(kid) else ""
    if not ich:
        return []
    alle, weiter = [], ""
    for _ in range(25):
        d = api(kid, "GET", f"chat/emotes/user?user_id={ich}" + (f"&after={urllib.parse.quote(weiter)}" if weiter else ""))
        alle += d.get("data") or []
        weiter = (d.get("pagination") or {}).get("cursor")
        if not weiter:
            break
    return twitch_emotes(alle, "eigene")


def emotes_fuer(kid, kanal):
    ergebnis = list(gecacht("7tv:global", lambda: stv_emotes(json_holen("https://7tv.io/v3/emote-sets/global").get("emotes"), "global")))
    if not kid or kid not in tokens or not client_id():
        return ergebnis
    try:
        ergebnis += gecacht("tw:global", lambda: twitch_emotes(api(kid, "GET", "chat/emotes/global")["data"], "global"))
        if kanal:
            streamer = nutzer_holen(kid, kanal)
            if streamer:
                sid = streamer["id"]
                ergebnis += gecacht("tw:kanal:" + sid, lambda: twitch_emotes(
                    api(kid, "GET", "chat/emotes?broadcaster_id=" + sid)["data"], "kanal"))
                ergebnis += gecacht("7tv:kanal:" + sid, lambda: stv_emotes(
                    (json_holen("https://7tv.io/v3/users/twitch/" + sid).get("emote_set") or {}).get("emotes"), "kanal"), 900)
        if "user:read:emotes" in token_scopes(kid):
            ergebnis += gecacht("tw:eigene:" + kid, lambda: eigene_emotes(kid), 900)
    except LoginNoetig:
        pass
    except (urllib.error.URLError, OSError, RuntimeError, KeyError, ValueError):
        pass
    return ergebnis


# ---------- Nutzerverwaltung ----------

ich_cache = {}                     # Konto-ID -> eigene Twitch-Nutzerdaten
gesperrt_cache = {}                # (Konto, Kanal) -> (Zeit, Status, Liste)


def ich_holen(kid):
    if kid not in ich_cache:
        ich_cache[kid] = api(kid, "GET", "users")["data"][0]
    return ich_cache[kid]


# ---------- Mod-Rechte pro Kanal (unabhaengig davon, ob eine Funktion laeuft) ----------

rechte_cache = {}                  # (Konto, Kanal) -> (Zeit, Status)
rechte_wecker = threading.Event()
RECHTE_ALTER = 600                 # Mod-Rechte alle 10 Minuten neu pruefen


def mod_rechte_pruefen(kid, kanal):
    """-> "ok" | "kein_mod" | "scope" | "login" | "kein_kanal" | "fehler" und merkt sich das Ergebnis."""
    kanal = (kanal or "").strip().lower()
    if not kanal:
        return "kein_kanal"
    try:
        ich = ich_holen(kid)
        streamer = nutzer_holen(kid, kanal)
        if not streamer:
            status = "kein_kanal"
        elif ich["id"] == streamer["id"]:
            status = "ok"
        elif not {"user:read:moderated_channels", "moderator:manage:banned_users",
                  "moderator:manage:chat_messages"} <= token_scopes(kid):
            status = "scope"
        else:
            status = "kein_mod"
            weiter = ""
            for _ in range(20):
                d = api(kid, "GET", f"moderation/channels?user_id={ich['id']}&first=100"
                        + (f"&after={urllib.parse.quote(weiter)}" if weiter else ""))
                if any(x.get("broadcaster_id") == streamer["id"] for x in d.get("data") or []):
                    status = "ok"
                    break
                weiter = (d.get("pagination") or {}).get("cursor")
                if not weiter:
                    break
    except LoginNoetig:
        status = "login"
    except (urllib.error.URLError, OSError, RuntimeError, KeyError, IndexError, ValueError):
        status = "fehler"
    rechte_cache[(kid, kanal)] = (time.time(), status)
    return status


def mod_rechte(kid, kanal):
    """Letztes bekanntes Ergebnis (ohne Twitch zu fragen), None = noch nicht geprueft."""
    alt = rechte_cache.get((kid, (kanal or "").strip().lower()))
    return alt[1] if alt else None


def rechte_vergessen(kid):
    """Nach neuer Anmeldung alles fuer dieses Konto neu pruefen."""
    ich_cache.pop(kid, None)
    for s in [s for s in rechte_cache if s[0] == kid]:
        rechte_cache.pop(s, None)
    for s in [s for s in gesperrt_cache if s[0] == kid]:
        gesperrt_cache.pop(s, None)
    rechte_wecker.set()
    la = lv_arbeiter.get(kid)
    if la:                                     # neue Berechtigungen: gefolgte Kanaele neu laden
        la.gefolgt = None
        la.wecker.set()


def rechte_waechter():
    while True:
        rechte_wecker.wait(30)
        rechte_wecker.clear()
        for k in list(einstellungen["konten"]):
            if k["id"] not in tokens:
                continue
            for kanal in {k["filter"]["kanal"].strip().lower(), k["spam"]["kanal"].strip().lower(),
                          k["modansicht"]["kanal"]} - {""}:
                alt = rechte_cache.get((k["id"], kanal))
                frisch = RECHTE_ALTER if alt and alt[1] not in ("fehler",) else 60
                if alt and time.time() - alt[0] < frisch:
                    continue
                try:
                    mod_rechte_pruefen(k["id"], kanal)
                except Exception as fehler:        # der Waechter darf nie ausfallen
                    log(T("Mod rights couldn't be checked ({fehler}).", fehler=fehler), k["id"])


def gesperrte_holen(kid, kanal, neu=False):
    """Aktuell gesperrte Zuschauer (Timeouts und Banns, auch von anderen Mods). -> (Status, Liste)"""
    schluessel = (kid, kanal)
    alt = gesperrt_cache.get(schluessel)
    if alt and not neu and time.time() - alt[0] < 30:
        return alt[1], alt[2]
    liste = []
    rechte = mod_rechte(kid, kanal)
    if rechte is None or rechte == "fehler" or neu:
        rechte = mod_rechte_pruefen(kid, kanal)
    try:
        streamer = nutzer_holen(kid, kanal) if rechte == "ok" else None
        if rechte != "ok":
            status = rechte                    # kein Mod / Scope / Login / Kanal: nicht erst Twitch fragen
        elif not streamer:
            status = "kein_kanal"
        else:
            weiter = ""
            for _ in range(20):
                d = api(kid, "GET", f"moderation/banned?broadcaster_id={streamer['id']}&first=100"
                        + (f"&after={urllib.parse.quote(weiter)}" if weiter else ""))
                liste += d.get("data") or []
                weiter = (d.get("pagination") or {}).get("cursor")
                if not weiter:
                    break
            status = "ok"
    except LoginNoetig:
        status = "login"
    except RuntimeError as fehler:
        status = "kein_mod" if " 403" in str(fehler) or " 401" in str(fehler) else "fehler"
    except (urllib.error.URLError, OSError, KeyError, ValueError):
        status = "fehler"
    gesperrt_cache[schluessel] = (time.time(), status, liste)
    return status, liste


def nutzer_uebersicht(kid, kanal, neu=False):
    k = konto(kid)
    verfall = k["filter"]["verfall_tage"] if k else 0
    stufen_zahl = len(k["filter"]["stufen"]) if k else 1
    with verstoss_sperre:
        daten = json.loads(json.dumps(verstoesse_kanal(kid, kanal)))
    na = no_arbeiter.get(kid)
    eintraege = {}
    for uid, e in daten.items():
        anzahl = 0 if verfallen(e, verfall) else e.get("anzahl", 0)
        strafen, notizen = e.get("strafen", []), e.get("notizen", [])
        if not anzahl and not strafen and not notizen:
            continue
        eintraege[uid] = {
            "user_id": uid, "name": e.get("name", ""), "login": e.get("login", ""), "anzahl": anzahl,
            "stufe": min(anzahl, stufen_zahl), "zuletzt": e.get("zuletzt", 0) if anzahl else 0,
            "strafen": strafen, "notizen": notizen, "gesperrt": None,
            "aktiv_vor": na.aktiv_vor(kanal, uid) if na else None,
            "_zeit": max([e.get("zuletzt", 0)] + [s["zeit"] for s in strafen] + [x["zeit"] for x in notizen]),
        }
    status, gesperrt = gesperrte_holen(kid, kanal, neu) if kid in tokens else ("login", [])
    for b in gesperrt:
        uid = b.get("user_id", "")
        e = eintraege.setdefault(uid, {"user_id": uid, "name": b.get("user_name", ""), "login": b.get("user_login", ""),
                                       "anzahl": 0, "stufe": 0, "zuletzt": 0, "strafen": [], "notizen": [],
                                       "aktiv_vor": None, "_zeit": 0})
        seit = b.get("created_at", "")
        e["gesperrt"] = {"bis": b.get("expires_at") or None, "seit": seit, "grund": b.get("reason", ""),
                         "von": b.get("moderator_name", "")}
        try:
            e["_zeit"] = max(e["_zeit"], datetime.fromisoformat(seit.replace("Z", "+00:00")).timestamp())
        except ValueError:
            pass
    liste = sorted(eintraege.values(), key=lambda x: -x["_zeit"])
    for x in liste:
        del x["_zeit"]
    # Kanaele, zu denen es etwas zu sehen gibt
    kanaele = [x for x in (k["filter"]["kanal"], k["spam"]["kanal"]) if x] if k else []
    with verstoss_sperre:
        kanaele += [x for x in verstoesse.get(kid, {}) if verstoesse[kid][x]]
    return {"kanal": kanal, "kanaele": list(dict.fromkeys(kanaele)), "nutzer": liste,
            "gesperrt_status": status, "stufen_zahl": stufen_zahl}


def sperre_aufheben(kid, kanal, uid, name=""):
    streamer = nutzer_holen(kid, kanal)
    ich = ich_holen(kid)
    api(kid, "DELETE", f"moderation/bans?broadcaster_id={streamer['id']}&moderator_id={ich['id']}"
                       f"&user_id={urllib.parse.quote(uid)}")
    gesperrt_cache.pop((kid, kanal), None)
    with verstoss_sperre:
        e = verstoesse_kanal(kid, kanal).get(uid)
    if e:
        strafe_merken(kid, kanal, uid, e.get("name", name), e.get("login", ""), "Nutzerverwaltung",
                      T("Ban lifted"), T("manually"), "", {"a": {"typ": "aufgehoben"}, "manuell": True})
    log(T("User management: ban of {name} in {kanal} lifted.", name=name or uid, kanal=kanal), kid)


# ---------- Oberflaeche (lokaler Webserver) ----------

letzte_abfrage = [time.time()]
fenster_war_offen = [False]


def fenster_waechter():
    """Absicherung fuer "Fenster schliessen beendet QuokBot": falls das Fenster beim Schliessen
    keine Meldung mehr schicken konnte, beenden, sobald sich laenger keins mehr meldet.
    (Minimierte Fenster fragen seltener nach, deshalb grosszuegig 90 Sekunden.)"""
    while True:
        time.sleep(5)
        if (einstellungen["app"]["schliessen_beendet"] and fenster_war_offen[0]
                and time.time() - letzte_abfrage[0] > 90):
            beenden()


def fenster_zu_gemeldet():
    """Das Fenster wurde geschlossen (oder neu geladen). Beenden, falls gewuenscht."""
    if not einstellungen["app"]["schliessen_beendet"]:
        return
    gemeldet = time.time()

    def pruefen():
        if letzte_abfrage[0] < gemeldet:      # kein Fenster hat sich seitdem gemeldet
            beenden()
    threading.Timer(4, pruefen).start()


START_ID = str(int(time.time() * 1000))   # neu bei jedem Programmstart -> Oberflaeche waehlt dann Account 1


def zustand(seit):
    e = einstellungen
    konten = []
    for k in e["konten"]:
        a = arbeiter.get(k["id"])
        if not k["aktiv"]:
            status = "pausiert"
        elif k["id"] not in tokens or konto_status.get(k["id"]) == "login_noetig":
            status = "login_noetig"
        else:
            status = "ok"
        lauf = None
        if a:
            lauf = {
                "live": a.live,
                "kanal_name": a.kanal_name,
                "fehler": a.fehler,
                "chat": a.chat.bereit.is_set(),
                "modus": a.modus()[3],
                "anwesend": [n for n in k["timer"]["nutzer"] if n in a.chat.anwesend],
                "timer": {
                    "aktiv": a.timer["aktiv"],
                    "rest": max(0.0, a.timer["ende"] - time.time()) if a.timer["aktiv"] else 0,
                    "dauer": a.timer["dauer"],
                },
            }
        ea = ev_arbeiter.get(k["id"])
        events_lauf = None
        if ea:
            events_lauf = {
                "kanal": ea.kanal,
                "kanal_name": ea.kanal_name,
                "fehler": ea.fehler,
                "chat": ea.chat.bereit.is_set(),
                "follow_status": ea.follow_status,
                "letzte": list(ea.letzte),
            }
        fa = fi_arbeiter.get(k["id"])
        filter_lauf = None
        if fa:
            filter_lauf = {
                "kanal_name": fa.kanal_name,
                "fehler": fa.fehler,
                "chat": fa.chat.bereit.is_set(),
                "mod_status": fa.mod_status,
                "letzte": list(fa.letzte),
            }
        ra = er_arbeiter.get(k["id"])
        erwaehnungen_lauf = {
            "chats": {c.kanal: c.bereit.is_set() for c in ra.chats},
            "letzte": list(ra.letzte),
        } if ra else None
        la = ls_arbeiter.get(k["id"])
        spam_lauf = {
            "kanal_name": la.kanal_name, "fehler": la.fehler, "chat": la.chat.bereit.is_set(),
            "mod_status": la.mod_status, "letzte": list(la.letzte),
        } if la else None
        sa = sp_arbeiter.get(k["id"])
        spiele_lauf = {
            "chats": {c.kanal: c.bereit.is_set() for c in sa.chats},
            "letzte": [dict(e) for e in sa.letzte],
        } if sa else None
        lv = lv_arbeiter.get(k["id"])
        live_lauf = {
            "status": lv.status if lv else None, "fehler": lv.fehler if lv else None,
            "geladen": bool(lv and lv.gefolgt is not None), "geprueft": int(time.time() - lv.geprueft) if lv and lv.geprueft else None,
            "kanaele": live_liste(k), "letzte": list(lv.letzte) if lv else [],
        }
        ga = gr_arbeiter.get(k["id"])
        gruss_lauf = {
            "fehler": ga.fehler, "live": sorted(ga.live), "unbekannt": sorted(ga.unbekannt),
            "geplant": {x: max(0, int(t - time.time())) for x, t in list(ga.geplant.items())},
            "letzte": list(ga.letzte),
        } if ga else None
        ta = tg_arbeiter.get(k["id"])
        taeglich_lauf = {
            "fehler": ta.fehler, "live": sorted(ta.live), "letzte": list(ta.letzte),
            "geplant": {x: max(0, int(t - time.time())) for x, t in list(ta.geplant.items())},
        } if ta else None
        ma = mo_arbeiter.get(k["id"])
        mod_lauf = {"chat": ma.chat.bereit.is_set(), "lauf_id": ma.lauf_id, "nr": ma.nr} if ma else None
        konten.append({**k, "status": status, "lauf": lauf, "events_lauf": events_lauf, "live_lauf": live_lauf,
                       "taeglich_lauf": taeglich_lauf, "mod_lauf": mod_lauf,
                       "gruss_lauf": gruss_lauf, "statistik_heute": statistik_heute(k["id"]),
                       "filter_lauf": filter_lauf,
                       "erwaehnungen_lauf": erwaehnungen_lauf, "spiele_lauf": spiele_lauf, "spam_lauf": spam_lauf,
                       "scopes_fehlen": fehlende_scopes(k["id"]),
                       "mod_rechte": {s[1]: w[1] for s, w in list(rechte_cache.items()) if s[0] == k["id"]}})
    oeffentlich = {s: anmeldung.get(s) for s in ("status", "url", "code", "text", "name", "konto", "fuer", "erneuert")}
    if anmeldung.get("ende"):
        oeffentlich["rest"] = max(0, int(anmeldung["ende"] - time.time()))
    with protokoll_sperre:
        eintraege = [p for p in protokoll if p["id"] > seit]
    return {
        "client_id": e["client_id"],                 # die eigene (Eingabefeld)
        "client_id_aktiv": bool(client_id()),        # gibt es ueberhaupt eine (eigene oder Standard)?
        "client_id_standard": bool(STANDARD_CLIENT_ID),
        "urheber": URHEBER,
        "version": VERSION,
        "credits": [{"name": str(n), "was": str(w)} for n, w in CREDITS],
        "app": {**e["app"], "autostart": autostart_an()},
        "konten": konten,
        "anmeldung": oeffentlich,
        "offline_pruefen": OFFLINE_PRUEFEN_MINUTEN,
        "protokoll": eintraege,
        "springe_zu": springe_holen(),
        "start_id": START_ID,
        "desktop_frage": desktop_frage[0],
        "sprache_frage": sprache_frage[0] and not e["app"].get("sprache_gefragt"),
        "update": {"neu": update_stand["neu"], "url": update_stand["url"], "fehler": update_stand["fehler"],
                   "geprueft": update_stand["geprueft"], "repo": UPDATE_REPO},
        "tray": bool(tray.get("hinzugefuegt")),
    }


def springe_holen():
    """Nach Klick auf eine Benachrichtigung: einmalig sagen, welcher Tab gezeigt werden soll."""
    if not springe_zu:
        return None
    ziel = dict(springe_zu)
    springe_zu.clear()
    return ziel


class Anfrage(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def antworten(self, code, inhalt, typ="application/json"):
        daten = inhalt if isinstance(inhalt, bytes) else json.dumps(inhalt, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", typ + "; charset=utf-8")
        self.send_header("Content-Length", str(len(daten)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(daten)

    def host_ok(self):
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def erlaubt(self):
        # Nur lokale Aufrufe mit dem Sitzungsschluessel der Oberflaeche
        return self.host_ok() and self.headers.get("X-Sitzung") == SITZUNG

    def do_GET(self):
        pfad = urllib.parse.urlparse(self.path)
        if pfad.path == "/":
            if not self.host_ok():
                return self.antworten(403, {"fehler": "nicht erlaubt"})
            try:
                with open(UI_DATEI, encoding="utf-8") as datei:
                    seite = (datei.read().replace("__SITZUNG__", SITZUNG)
                             .replace("__TITELLEISTE__", html.escape(NAME_TITELLEISTE))
                             .replace("__KOPFZEILE__", html.escape(kopfzeile_name()))
                             .replace("__URHEBER__", html.escape(URHEBER)))
            except OSError:
                return self.antworten(500, "quokbot_ui.html fehlt.".encode(), "text/plain")
            return self.antworten(200, seite.encode(), "text/html")
        if pfad.path == "/api/zustand":
            if not self.erlaubt():
                return self.antworten(403, {"fehler": "nicht erlaubt"})
            letzte_abfrage[0] = time.time()
            fenster_war_offen[0] = True
            try:
                seit = int(urllib.parse.parse_qs(pfad.query).get("seit", ["0"])[0])
            except ValueError:
                seit = 0
            return self.antworten(200, zustand(seit))
        if pfad.path == "/api/nutzer":
            if not self.erlaubt():
                return self.antworten(403, {"fehler": "nicht erlaubt"})
            q = urllib.parse.parse_qs(pfad.query)
            kid = (q.get("konto") or [""])[0]
            if not konto(kid):
                return self.antworten(404, {"fehler": "kein Account"})
            k = konto(kid)
            kanal = kanal_norm((q.get("kanal") or [""])[0]) or k["filter"]["kanal"] or k["spam"]["kanal"] \
                or next(iter(notiz_kanaele(kid)), "")
            if not kanal:
                return self.antworten(200, {"kanal": "", "kanaele": [], "nutzer": [], "gesperrt_status": None, "stufen_zahl": 1})
            return self.antworten(200, nutzer_uebersicht(kid, kanal, neu=(q.get("neu") or ["0"])[0] == "1"))
        if pfad.path == "/api/sprachen":
            if not self.erlaubt():
                return self.antworten(403, {"fehler": "nicht erlaubt"})
            return self.antworten(200, {"sprachen": sprachen_liste()})
        if pfad.path == "/api/sprache":
            if not self.erlaubt():
                return self.antworten(403, {"fehler": "nicht erlaubt"})
            code = (urllib.parse.parse_qs(pfad.query).get("code") or ["en"])[0]
            return self.antworten(200, {"code": code, "texte": sprachdatei_lesen(code)})
        if pfad.path == "/api/mod/chat":
            if not self.erlaubt():
                return self.antworten(403, {"fehler": "nicht erlaubt"})
            q = urllib.parse.parse_qs(pfad.query)
            ma = mo_arbeiter.get((q.get("konto") or [""])[0])
            if not ma:
                return self.antworten(200, {"lauf_id": None, "neu": [], "weg": {}})
            seit = zahl_im_bereich((q.get("seit") or ["0"])[0], 0, 10 ** 12, 0) if (q.get("lauf") or [""])[0] == ma.lauf_id else 0
            neu, weg = ma.seit(seit)
            return self.antworten(200, {"lauf_id": ma.lauf_id, "neu": neu, "weg": weg})
        if pfad.path == "/api/statistik":
            if not self.erlaubt():
                return self.antworten(403, {"fehler": "nicht erlaubt"})
            kid = (urllib.parse.parse_qs(pfad.query).get("konto") or [""])[0]
            if not konto(kid):
                return self.antworten(404, {"fehler": "kein Account"})
            with statistik_sperre:
                tage = kopie(statistik.get(kid, {}))
            return self.antworten(200, {"tage": tage, "heute": time.strftime("%Y-%m-%d")})
        if pfad.path == "/api/emotes":
            if not self.erlaubt():
                return self.antworten(403, {"fehler": "nicht erlaubt"})
            q = urllib.parse.parse_qs(pfad.query)
            kid = (q.get("konto") or [""])[0] or None
            kanal = kanal_norm((q.get("kanal") or [""])[0])
            return self.antworten(200, {"emotes": emotes_fuer(kid, kanal)})
        self.antworten(404, {"fehler": "unbekannt"})

    def do_POST(self):
        if not self.host_ok():
            return self.antworten(403, {"fehler": "nicht erlaubt"})
        try:
            laenge = int(self.headers.get("Content-Length", 0))
            daten = json.loads(self.rfile.read(min(laenge, 100_000)) or b"{}")
        except ValueError:
            return self.antworten(400, {"fehler": "ungueltig"})
        if not isinstance(daten, dict):
            return self.antworten(400, {"fehler": "ungueltig"})
        pfad = urllib.parse.urlparse(self.path).path

        # Das Fenster meldet sich beim Schliessen per sendBeacon (kann keine Kopfzeilen setzen)
        if pfad == "/api/fenster_zu":
            if daten.get("sitzung") != SITZUNG:
                return self.antworten(403, {"fehler": "nicht erlaubt"})
            fenster_zu_gemeldet()
            return self.antworten(200, {"ok": True})

        if self.headers.get("X-Sitzung") != SITZUNG:
            return self.antworten(403, {"fehler": "nicht erlaubt"})
        kid = str(daten.get("konto") or "") or None

        if pfad == "/api/app":
            return self.antworten(200, {"ok": True, "neustart": app_aendern(daten)})
        if pfad == "/api/konto":
            return self.antworten(200, {"ok": konto_aendern(kid, daten)})
        if pfad == "/api/filter/test":
            k = konto(kid) if kid else None
            woerter = [wort_norm(w) for w in daten.get("woerter", [])] if isinstance(daten.get("woerter"), list) \
                else (k["filter"]["woerter"] if k else [])
            stufen = [stufe_norm(s) for s in daten["stufen"]] if isinstance(daten.get("stufen"), list) and daten["stufen"] \
                else (k["filter"]["stufen"] if k else [stufe_norm(s) for s in STUFEN_VORGABE])
            treffer = filter_pruefen(woerter, str(daten.get("text", ""))[:500])
            if not treffer:
                return self.antworten(200, {"treffer": [], "strafe": None, "wort": None})
            a, w = max(((aktion_von(t, stufen, 1), t) for t in treffer), key=lambda x: aktion_rang(x[0]))
            return self.antworten(200, {
                "treffer": [t["wort"] for t in treffer],
                "strafe": aktion_text(a) + (T(" (on the 1st violation)") if a["stufe"] else ""),
                "wort": w["wort"],
            })
        if pfad == "/api/spam/test":
            k = konto(kid) if kid else None
            s = spam_norm(daten["spam"]) if isinstance(daten.get("spam"), dict) else (k["spam"] if k else spam_norm({}))
            text = str(daten.get("text", ""))[:500]
            n = {"text": text, "text_ohne_emotes": text, "login": "test", "abzeichen": set(),
                 "erstschreiber": bool(daten.get("erstschreiber")), "emote_anzahl": 0}
            treffer = spam_pruefen(s, n)
            if not treffer:
                return self.antworten(200, {"treffer": [], "strafe": None})
            a, name = max((({"typ": r["strafe"], "dauer": r["dauer"], "stufe": None}, x) for x, r in treffer),
                          key=lambda x: aktion_rang(x[0]))
            return self.antworten(200, {"treffer": [T(x) for x, _ in treffer], "strafe": aktion_text(a), "grund": T(name)})
        if pfad == "/api/nutzer/notiz" and kid and konto(kid):
            kanal, uid = kanal_norm(daten.get("kanal", "")), str(daten.get("user_id", ""))
            text = str(daten.get("text", "")).strip()
            if not kanal or not text:
                return self.antworten(200, {"ok": False, "fehler": T("Channel and text are missing.")})
            name, login = str(daten.get("name", "")), str(daten.get("login", ""))
            if not uid:                                  # neuer Zuschauer: bei Twitch nachschlagen
                login = kanal_norm(login)
                try:
                    treffer = nutzer_holen(kid, login) if login else None
                except LoginNoetig:
                    return self.antworten(200, {"ok": False, "fehler": T("Login expired, please log in again under Accounts.")})
                except (RuntimeError, urllib.error.URLError, OSError) as fehler:
                    return self.antworten(200, {"ok": False, "fehler": str(fehler)})
                if not treffer:
                    return self.antworten(200, {"ok": False, "fehler": T("The Twitch name “{name}” doesn't exist.", name=login)})
                uid, name, login = treffer["id"], treffer["display_name"], treffer["login"]
            notiz_hinzufuegen(kid, kanal, uid, name, login, text)
            log(T("Note about {name} in {kanal} saved.", name=name or uid, kanal=kanal), kid)
            threading.Thread(target=arbeiter_abgleichen, daemon=True).start()
            return self.antworten(200, {"ok": True, "user_id": uid})
        if pfad == "/api/nutzer/notiz_loeschen" and kid and konto(kid):
            notiz_loeschen(kid, kanal_norm(daten.get("kanal", "")), str(daten.get("user_id", "")), str(daten.get("notiz", "")))
            threading.Thread(target=arbeiter_abgleichen, daemon=True).start()
            return self.antworten(200, {"ok": True})
        if pfad in ("/api/nutzer/aufheben", "/api/nutzer/stufe") and kid and konto(kid):
            kanal, uid = kanal_norm(daten.get("kanal", "")), str(daten.get("user_id", ""))
            if not kanal or not uid:
                return self.antworten(400, {"fehler": "ungueltig"})
            if pfad == "/api/nutzer/aufheben":
                try:
                    sperre_aufheben(kid, kanal, uid, str(daten.get("name", "")))
                    return self.antworten(200, {"ok": True})
                except LoginNoetig:
                    return self.antworten(200, {"ok": False, "fehler": T("Login expired, please log in again under Accounts.")})
                except (RuntimeError, urllib.error.URLError, OSError, KeyError, TypeError) as fehler:
                    return self.antworten(200, {"ok": False, "fehler": str(fehler)})
            aktion = daten.get("aktion") if daten.get("aktion") in ("senken", "zuruecksetzen", "loeschen") else "zuruecksetzen"
            name = verstoss_aendern(kid, kanal, uid, aktion)
            log(T("User management: {name} in {kanal}: ", name=name or uid, kanal=kanal) + {"senken": T("one stage back"),
                "zuruecksetzen": T("stages reset"), "loeschen": T("entry deleted")}[aktion] + ".", kid)
            return self.antworten(200, {"ok": True})
        if pfad == "/api/spiele/leeren" and kid:
            sa = sp_arbeiter.get(kid)
            if sa:
                sa.letzte.clear()
            return self.antworten(200, {"ok": True})
        if pfad == "/api/erwaehnungen/leeren" and kid:
            ra = er_arbeiter.get(kid)
            if ra:
                ra.letzte.clear()
            return self.antworten(200, {"ok": True})
        if pfad == "/api/desktop_frage":
            ok, text = desktop_frage_beantworten(bool(daten.get("erstellen")))
            return self.antworten(200, {"ok": ok, "text": text})
        if pfad == "/api/desktop_link":
            ok, text = desktop_link_anlegen()
            return self.antworten(200, {"ok": ok, "text": text})
        if pfad == "/api/benachrichtigung/test":
            ok = benachrichtigen("QuokBot", T("This is what notifications from QuokBot look like."), tab="einstellungen", test=True)
            return self.antworten(200, {"ok": ok})
        if pfad == "/api/automod/zuruecksetzen" and kid:
            k = konto(kid)
            if k and k["filter"]["kanal"]:
                if daten.get("user_id"):
                    verstoss_zuruecksetzen(kid, k["filter"]["kanal"], str(daten["user_id"]))
                    log(T("Auto-Mod: violations of {name} reset.", name=daten.get("name") or T("viewer")), kid)
            return self.antworten(200, {"ok": True})
        if pfad == "/api/konto/neu":
            anmeldung_starten(kid)
            return self.antworten(200, {"ok": True})
        if pfad == "/api/konto/abbrechen":
            anmeldung_abbrechen()
            return self.antworten(200, {"ok": True})
        if pfad == "/api/konto/oeffnen":
            if anmeldung.get("url"):
                webbrowser.open(anmeldung["url"])
            return self.antworten(200, {"ok": True})
        if pfad == "/api/mod/aktion" and kid:
            ma = mo_arbeiter.get(kid)
            typ = daten.get("typ")
            if not ma or typ not in ("loeschen", "timeout", "bann"):
                return self.antworten(200, {"ok": False, "fehler": T("Mod view isn't running")})
            k = konto(kid)
            dauer = zahl_im_bereich(daten.get("dauer", k["modansicht"]["timeout"]), 1, 1209600, 600)
            try:
                ok, fehler = ma.aktion(typ, zahl_im_bereich(daten.get("nr"), 0, 10 ** 12, 0), dauer, k["modansicht"]["grund"])
            except LoginNoetig:
                ok, fehler = False, T("Login expired")
            except Exception as f:
                ok, fehler = False, str(f)
            return self.antworten(200, {"ok": ok, "fehler": fehler})
        if pfad == "/api/statistik/zuruecksetzen" and kid:
            with statistik_sperre:
                statistik.pop(kid, None)
            statistik_speichern(immer=True)
            log(T("Statistics reset."), kid)
            return self.antworten(200, {"ok": True})
        if pfad == "/api/konto/reihenfolge":
            ids = daten.get("ids")
            if isinstance(ids, list):
                konten_sortieren(ids)
            return self.antworten(200, {"ok": True})
        if pfad == "/api/konto/entfernen" and kid:
            konto_entfernen(kid)
            return self.antworten(200, {"ok": True})
        if pfad == "/api/befehl":
            befehl_ausfuehren(str(daten.get("befehl", "")), kid)
            return self.antworten(200, {"ok": True})
        self.antworten(404, {"fehler": "unbekannt"})


class Server(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):   # Windows: Port nicht doppelt belegen
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]


def server_starten(nach_neustart):
    versuche = 20 if nach_neustart else 1
    for versuch in range(versuche):
        try:
            server = Server(("127.0.0.1", PORT), Anfrage)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            return True
        except OSError:
            if versuch < versuche - 1:
                time.sleep(0.5)
    return False


FENSTER_TITEL = NAME_TITELLEISTE  # daran wird ein offenes Fenster wiedererkannt
fenster_zuletzt = [0.0]


def kopfzeile_name():
    """Name fuer die Kopfzeile. "by <Urheber>" setzt die Oberflaeche selbst dahinter; steht es schon
    im eingetragenen Namen (alte Einstellung "QuokBot by Naveelea"), faellt es hier weg, damit es nicht doppelt erscheint."""
    name = NAME_KOPFZEILE.strip()
    ende = " by " + URHEBER
    if name.lower().endswith(ende.lower()):
        name = name[:-len(ende)].rstrip()
    return name or "QuokBot"


def fenster_vorholen():
    """Holt ein schon offenes Oberflaechen-Fenster nach vorne. True, wenn eins da ist."""
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes as w
    user32 = ctypes.windll.user32
    user32.FindWindowW.argtypes = [w.LPCWSTR, w.LPCWSTR]
    user32.FindWindowW.restype = w.HWND
    user32.IsIconic.argtypes = [w.HWND]
    user32.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
    user32.SetForegroundWindow.argtypes = [w.HWND]
    # Nur Edge-/Chrome-Fenster suchen, sonst zaehlt z. B. ein Explorer-Fenster
    # des Ordners "QuokBot" faelschlich als offene Oberflaeche.
    hwnd = user32.FindWindowW("Chrome_WidgetWin_1", FENSTER_TITEL)
    if not hwnd:
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)     # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    return True


def fenster_oeffnen():
    try:
        if fenster_vorholen():
            return
    except Exception:
        pass
    if time.time() - fenster_zuletzt[0] < 4:   # oeffnet sich gerade schon
        return
    fenster_zuletzt[0] = time.time()
    url = f"http://127.0.0.1:{PORT}/"
    kandidaten = [
        r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
        r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
        r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
        r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
    ]
    for pfad in kandidaten:
        pfad = os.path.expandvars(pfad)
        if os.path.isfile(pfad):
            subprocess.Popen([pfad, f"--app={url}", "--window-size=1200,820"])
            return
    webbrowser.open(url)


# ---------- Symbol im Infobereich (System Tray) ----------
# Nur Windows, ohne Zusatzpakete. Linksklick oeffnet die Oberflaeche,
# Rechtsklick zeigt ein kleines Menue. Der Tooltip zeigt den Countdown.

tray = {}


def tray_text():
    zeilen = [NAME_TRAY]
    for k in (einstellungen or {}).get("konten", []):
        name = k["name"] or k["login"] or "Account"
        a = arbeiter.get(k["id"])
        if a and a.timer["aktiv"]:
            minuten, sekunden = divmod(max(0, int(a.timer["ende"] - time.time())), 60)
            zeilen.append(f"{name}: {minuten}:{sekunden:02d}")
        elif a and a.live is False:
            zeilen.append(f"{name}: offline")
        elif konto_status.get(k["id"]) == "login_noetig" or k["id"] not in tokens:
            zeilen.append(f"{name}: " + T("login needed"))
    text = "\n".join(zeilen)
    return text if len(text) <= 127 else text[:124] + "…"


# ---------- Logo (Quokka) ----------
# Vektorformen im 64er-Raster (wie das Logo in quokbot_ui.html), ohne Zusatzpakete gerastert.

def _bezier(punkte, start, *kontrollen, schritte=16):
    """Haengt eine quadratische (1 Kontrollpunkt) oder kubische (2) Kurve als Punkte an."""
    for i in range(1, schritte + 1):
        t = i / schritte
        p = [start, *kontrollen]
        while len(p) > 1:                                  # de Casteljau
            p = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for a, b in zip(p, p[1:])]
        punkte.append(p[0])
    return punkte[-1]


def _kopf():
    p = [(32, 15)]
    s = p[0]
    for k in [((42, 15), (46.5, 22), (47.5, 29.5)), ((52.5, 34), (54.5, 41.5), (51.5, 47)),
              ((47.5, 54), (40, 56), (32, 56)), ((24, 56), (16.5, 54), (12.5, 47)),
              ((9.5, 41.5), (11.5, 34), (16.5, 29.5)), ((17.5, 22), (22, 15), (32, 15))]:
        s = _bezier(p, s, *k)
    return p


def _nase():
    p = [(27.3, 36.2)]
    s = p[0]
    for k in [((32, 34.6), (36.7, 36.2)), ((36.4, 40), (32, 41.3)), ((27.6, 40), (27.3, 36.2))]:
        s = _bezier(p, s, *k)
    return p


def _mund():
    """Grinsen als Kette kleiner Kreise (Strich mit runden Enden)."""
    linien = [[(32, 41.3), (32, 43.2)]]
    p = [(24.5, 42.3)]
    s = _bezier(p, p[0], (28, 47.8), (32, 43.2), schritte=24)
    _bezier(p, s, (36, 47.8), (39.5, 42.3), schritte=24)
    linien.append(p)
    punkte = []
    for linie in linien:
        for a, b in zip(linie, linie[1:]):
            n = max(1, int(math.dist(a, b) / 0.25))
            punkte += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)]
    return punkte


LILA = (124, 92, 255)
FELL, OHR_INNEN, HELL = (164, 123, 87), (110, 76, 53), (201, 162, 124)
DUNKEL, WANGE = (42, 28, 20), (240, 138, 155)
LOGO_FORMEN = [   # (Art, Daten, Farbe, Deckkraft)
    ("kreis", (32, 32, 31), LILA, 1),
    ("ellipse", (22.5, 16.5, 5.8, 7.5, -18), FELL, 1), ("ellipse", (41.5, 16.5, 5.8, 7.5, 18), FELL, 1),
    ("ellipse", (22.8, 17.2, 3, 4.6, -18), OHR_INNEN, 1), ("ellipse", (41.2, 17.2, 3, 4.6, 18), OHR_INNEN, 1),
    ("flaeche", _kopf(), FELL, 1),
    ("ellipse", (20.5, 44, 8.5, 6.5, 0), HELL, 1), ("ellipse", (43.5, 44, 8.5, 6.5, 0), HELL, 1),
    ("ellipse", (32, 50.5, 8, 4.5, 0), HELL, 1),
    ("kreis", (18.5, 41, 2.8), WANGE, 0.6), ("kreis", (45.5, 41, 2.8), WANGE, 0.6),
    ("kreis", (25.5, 30.5, 2.7), DUNKEL, 1), ("kreis", (38.5, 30.5, 2.7), DUNKEL, 1),
    ("kreis", (26.4, 29.5, 0.95), (255, 255, 255), 1), ("kreis", (39.4, 29.5, 0.95), (255, 255, 255), 1),
    ("flaeche", _nase(), DUNKEL, 1),
    ("strich", _mund(), DUNKEL, 1),
]


def _spannen(art, daten, y, dicke):
    """x-Bereiche, in denen die Form die waagerechte Linie y bedeckt."""
    if art == "kreis":
        cx, cy, r = daten
        d = r * r - (y - cy) ** 2
        return [(cx - math.sqrt(d), cx + math.sqrt(d))] if d > 0 else []
    if art == "ellipse":
        cx, cy, a, b, winkel = daten
        c, s = math.cos(math.radians(winkel)), math.sin(math.radians(winkel))
        dy = y - cy
        qa = c * c / (a * a) + s * s / (b * b)
        qb = 2 * dy * s * c * (1 / (a * a) - 1 / (b * b))
        qc = dy * dy * (s * s / (a * a) + c * c / (b * b)) - 1
        d = qb * qb - 4 * qa * qc
        if d <= 0:
            return []
        w = math.sqrt(d)
        return [(cx + (-qb - w) / (2 * qa), cx + (-qb + w) / (2 * qa))]
    if art == "flaeche":
        xs = []
        for (x1, y1), (x2, y2) in zip(daten, daten[1:] + daten[:1]):
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        return list(zip(xs[0::2], xs[1::2]))
    if art == "strich":
        r = dicke
        return [(px - math.sqrt(r * r - (y - py) ** 2), px + math.sqrt(r * r - (y - py) ** 2))
                for px, py in daten if abs(y - py) < r]
    return []


def logo_pixel(n):
    """Rastert das Logo auf n x n Pixel -> bytearray RGBA, Zeilen von oben nach unten (kantengeglaettet)."""
    s = 4 if n <= 64 else 2                    # Unterabtastung pro Pixel und Richtung
    breite = n * s
    massstab = 64 / breite                     # Logo-Einheiten pro Unterpixel
    dicke = 1.3 if n <= 24 else 0.9            # Grinsen bei kleinen Symbolen etwas kraeftiger
    ausgabe = bytearray(n * n * 4)
    summen = [[0, 0, 0, 0] for _ in range(n)]
    for sy in range(breite):
        y = (sy + 0.5) * massstab
        zeile = [None] * breite
        for art, daten, farbe, deckkraft in LOGO_FORMEN:
            for x0, x1 in _spannen(art, daten, y, dicke):
                i0 = max(0, math.ceil(x0 / massstab - 0.5))
                i1 = min(breite, math.ceil(x1 / massstab - 0.5))
                if i0 >= i1:
                    continue
                if deckkraft >= 1:
                    zeile[i0:i1] = [farbe] * (i1 - i0)
                else:
                    for i in range(i0, i1):
                        alt = zeile[i]
                        if alt is not None:
                            zeile[i] = tuple(round(alt[k] + (farbe[k] - alt[k]) * deckkraft) for k in range(3))
        for i, farbe in enumerate(zeile):
            if farbe is not None:
                z = summen[i // s]
                z[0] += farbe[0]; z[1] += farbe[1]; z[2] += farbe[2]; z[3] += 1
        if sy % s == s - 1:                    # eine Pixelzeile fertig
            py = sy // s
            for px, (r, g, b, treffer) in enumerate(summen):
                if treffer:
                    o = (py * n + px) * 4
                    ausgabe[o:o + 4] = bytes((r // treffer, g // treffer, b // treffer, treffer * 255 // (s * s)))
            summen = [[0, 0, 0, 0] for _ in range(n)]
    return ausgabe


def tray_symbol_daten(n):
    """Das QuokBot-Symbol (Quokka im lila Kreis) als Icon-Bitmap, n x n Pixel (BGRA, Zeilen von unten nach oben)."""
    import struct
    rgba = logo_pixel(n)
    pixel = bytearray()
    for y in range(n - 1, -1, -1):
        z = rgba[y * n * 4:(y + 1) * n * 4]
        bgra = bytearray(len(z))
        bgra[0::4], bgra[1::4], bgra[2::4], bgra[3::4] = z[2::4], z[1::4], z[0::4], z[3::4]
        pixel += bgra
    kopf = struct.pack("<IiiHHIIiiII", 40, n, 2 * n, 1, 32, 0, 0, 0, 0, 0, 0)
    maske = bytes(((n + 31) // 32) * 4 * n)
    return kopf + bytes(pixel) + maske


def icon_datei_schreiben():
    """Schreibt quokbot.ico (fuer Desktop- und Autostart-Verknuepfung)."""
    import struct
    groessen = [16, 20, 24, 32, 40, 48, 64, 256]
    bilder = [tray_symbol_daten(n) for n in groessen]
    kopf = struct.pack("<HHH", 0, 1, len(groessen))
    versatz = 6 + 16 * len(groessen)
    eintraege = b""
    for n, daten in zip(groessen, bilder):
        eintraege += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(daten), versatz)
        versatz += len(daten)
    with open(ICON_DATEI, "wb") as datei:
        datei.write(kopf + eintraege + b"".join(bilder))


# ---------- Windows-Benachrichtigungen (fuer alle Funktionen) ----------
# Laufen ueber das Tray-Symbol und erscheinen als normale Windows-Benachrichtigung.
# Ein Klick darauf oeffnet QuokBot im passenden Tab.

springe_zu = {}                    # einmaliger Sprung der Oberflaeche nach Klick auf eine Benachrichtigung
APP_ID = "QuokBot.TwitchBot"         # so erkennt Windows QuokBot als eigene App (statt "Python")
LOGO_DATEI = os.path.join(ORDNER, "quokbot_logo.png")


def png_schreiben(pfad, n):
    """Speichert das QuokBot-Symbol als PNG (fuer den Absender-Namen in Windows-Benachrichtigungen)."""
    import struct
    import zlib
    daten = tray_symbol_daten(n)[40:40 + n * n * 4]             # BGRA, Zeilen von unten nach oben
    zeilen = []
    for y in range(n - 1, -1, -1):
        z = daten[y * n * 4:(y + 1) * n * 4]
        rgba = bytearray(len(z))
        rgba[0::4], rgba[1::4], rgba[2::4], rgba[3::4] = z[2::4], z[1::4], z[0::4], z[3::4]
        zeilen.append(b"\0" + bytes(rgba))

    def block(art, inhalt):
        return struct.pack(">I", len(inhalt)) + art + inhalt + struct.pack(">I", zlib.crc32(art + inhalt))
    png = (b"\x89PNG\r\n\x1a\n" + block(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0))
           + block(b"IDAT", zlib.compress(b"".join(zeilen), 9)) + block(b"IEND", b""))
    with open(pfad, "wb") as datei:
        datei.write(png)


def app_identitaet():
    """Meldet QuokBot bei Windows als eigene App an: Name und Logo in Benachrichtigungen.
    Schreibt nur unter HKEY_CURRENT_USER (eigenes Benutzerkonto, keine Admin-Rechte)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        import winreg
        if not os.path.exists(LOGO_DATEI):
            png_schreiben(LOGO_DATEI, 256)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Software\\Classes\\AppUserModelId\\" + APP_ID) as schluessel:
            winreg.SetValueEx(schluessel, "DisplayName", 0, winreg.REG_SZ, NAME_TRAY or "QuokBot")
            winreg.SetValueEx(schluessel, "IconUri", 0, winreg.REG_SZ, LOGO_DATEI)
        # Link "quokbot://..." -> Klick auf eine Benachrichtigung startet QuokBot kurz mit --link (springt in den Tab)
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        befehl = f'"{pyw if os.path.exists(pyw) else sys.executable}" "{os.path.abspath(__file__)}" --link "%1"'
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Software\\Classes\\quokbot") as schluessel:
            winreg.SetValueEx(schluessel, "", 0, winreg.REG_SZ, "URL:QuokBot")
            winreg.SetValueEx(schluessel, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Software\\Classes\\quokbot\\shell\\open\\command") as schluessel:
            winreg.SetValueEx(schluessel, "", 0, winreg.REG_SZ, befehl)
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(APP_ID))
    except Exception as fehler:
        log(T("QuokBot couldn't register with Windows (notifications will then come from Python): {fehler}", fehler=fehler))


KLICK_DATEI = os.path.join(ORDNER, "click.json")   # Klick auf eine Benachrichtigung -> Sprungziel fuer das laufende QuokBot
TOAST_SKRIPT = (
    "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
    "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null;"
    "$d = New-Object Windows.Data.Xml.Dom.XmlDocument; $d.LoadXml($env:QUOKBOT_TOAST);"
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($env:QUOKBOT_APPID)"
    ".Show([Windows.UI.Notifications.ToastNotification]::new($d))")


def toast_zeigen(titel, text, ziel, ton):
    """Moderne Windows-Benachrichtigung unter QuokBots eigener App-Kennung (Absender "QuokBot" statt "Python").
    ziel: Webadresse oder quokbot://-Link, der beim Klick geoeffnet wird. -> True, wenn Windows sie angenommen hat."""
    e = lambda s: html.escape(str(s), quote=True)
    logo = "file:///" + urllib.parse.quote(LOGO_DATEI.replace("\\", "/"), safe="/:")
    xml = (f'<toast activationType="protocol" launch="{e(ziel)}">'
           f'<visual><binding template="ToastGeneric"><text>{e(titel)}</text><text>{e(text)}</text>'
           f'<image placement="appLogoOverride" src="{e(logo)}"/></binding></visual>'
           + ("" if ton else '<audio silent="true"/>') + "</toast>")
    ps = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    try:
        r = subprocess.run([ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", TOAST_SKRIPT],
                           env={**os.environ, "QUOKBOT_TOAST": xml, "QUOKBOT_APPID": APP_ID}, capture_output=True, timeout=20,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode == 0 and not r.stderr.strip()
    except (OSError, subprocess.SubprocessError):
        return False


def klick_link(tab, kid, extra):
    """quokbot://open?tab=...&konto=... -> beim Klick springt die Oberflaeche dorthin."""
    werte = {"tab": tab or "", "konto": kid or "", **{k: v for k, v in (extra or {}).items() if v}}
    return "quokbot://open?" + urllib.parse.urlencode(werte)


def klick_verarbeiten(link):
    """Wird beim Start mit --link aufgerufen: Sprungziel fuer das (laufende) QuokBot ablegen."""
    teile = urllib.parse.urlparse(link)
    werte = {k: v[0] for k, v in urllib.parse.parse_qs(teile.query).items() if k in ("tab", "konto", "kanal", "user")}
    if werte.get("tab"):
        json_schreiben(KLICK_DATEI, werte)


def klick_waechter():
    """Holt Sprungziele ab, die ein Klick auf eine Benachrichtigung abgelegt hat."""
    while True:
        time.sleep(0.5)
        if os.path.exists(KLICK_DATEI):
            werte = json_lesen(KLICK_DATEI) or {}
            try:
                os.remove(KLICK_DATEI)
            except OSError:
                pass
            if werte.get("tab"):
                springe_zu.update(werte)


def benachrichtigen(titel, text, tab=None, kid=None, test=False, extra=None, url=None):
    """Zeigt eine Windows-Benachrichtigung. Gibt True zurueck, wenn Windows sie angenommen hat.
    Zuerst als moderner Windows-Toast (Absender "QuokBot"), klappt das nicht, als Tray-Sprechblase."""
    app = (einstellungen or {}).get("app", {})
    if not test and not app.get("benachrichtigungen", True):
        return False
    if os.name != "nt":
        return False
    ton = app.get("ton", True)
    ziel = url or (klick_link(tab, kid, extra) if tab else klick_link("uebersicht", kid, None))

    def toast_oder_sprechblase():
        if toast_zeigen(titel, text, ziel, ton):
            return True
        return sprechblase(titel, text, tab, kid, extra, url, ton)
    if test:
        return toast_oder_sprechblase()             # Test: auf das Ergebnis warten
    threading.Thread(target=toast_oder_sprechblase, daemon=True).start()
    return True


def sprechblase(titel, text, tab, kid, extra, url, ton):
    """Alte Tray-Benachrichtigung (Notfall, falls Windows-Toasts nicht gehen; Absender dann "Python")."""
    if not tray.get("hinzugefuegt"):
        return False
    app = {"ton": ton}
    try:
        ctypes = tray["ctypes"]
        n = tray["nid_klasse"]()
        n.cbSize = ctypes.sizeof(n)
        n.hWnd = tray["nid"].hWnd
        n.uID = tray["nid"].uID
        n.uFlags = 0x10                                     # NIF_INFO
        n.szInfoTitle = str(titel)[:63]
        n.szInfo = (str(text) or " ")[:255]
        # eigenes, grosses QuokBot-Symbol (scharf), ggf. ohne Ton
        n.dwInfoFlags = 0x4 | 0x20 | (0 if app.get("ton", True) else 0x10)
        n.hBalloonIcon = tray.get("grosses_symbol")
        if not n.hBalloonIcon:                              # Notfall: kleines Tray-Symbol
            n.uFlags |= 0x2
            n.hIcon = tray["nid"].hIcon
            n.dwInfoFlags &= ~0x20
        # Klick: Webseite oeffnen (z. B. den Stream) oder in QuokBot zum passenden Tab springen
        tray["klick_ziel"] = {"url": url} if url else {"tab": tab, "konto": kid, **(extra or {})} if tab else {}
        return bool(tray["shell32"].Shell_NotifyIconW(1, ctypes.byref(n)))   # NIM_MODIFY
    except Exception as fehler:
        log(T("Notification failed: {fehler}", fehler=fehler))
        return False


def tray_entfernen():
    try:
        if tray.get("hinzugefuegt"):
            tray["shell32"].Shell_NotifyIconW(2, tray["ctypes"].byref(tray["nid"]))   # NIM_DELETE
            tray["hinzugefuegt"] = False
    except Exception:
        pass


def tray_starten():
    if os.name == "nt":
        threading.Thread(target=tray_schleife, daemon=True).start()


def tray_schleife():
    import ctypes
    from ctypes import wintypes as w
    user32, shell32, kernel32 = ctypes.windll.user32, ctypes.windll.shell32, ctypes.windll.kernel32
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", w.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int), ("hInstance", w.HINSTANCE), ("hIcon", w.HICON),
                    ("hCursor", w.HANDLE), ("hbrBackground", w.HBRUSH),
                    ("lpszMenuName", w.LPCWSTR), ("lpszClassName", w.LPCWSTR)]

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [("cbSize", w.DWORD), ("hWnd", w.HWND), ("uID", w.UINT), ("uFlags", w.UINT),
                    ("uCallbackMessage", w.UINT), ("hIcon", w.HICON), ("szTip", w.WCHAR * 128),
                    ("dwState", w.DWORD), ("dwStateMask", w.DWORD), ("szInfo", w.WCHAR * 256),
                    ("uVersion", w.UINT), ("szInfoTitle", w.WCHAR * 64), ("dwInfoFlags", w.DWORD),
                    ("guidItem", ctypes.c_ubyte * 16), ("hBalloonIcon", w.HICON)]

    user32.DefWindowProcW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    user32.DefWindowProcW.restype = LRESULT
    user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
    user32.RegisterClassW.restype = w.ATOM
    user32.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int,
                                       ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
    user32.CreateWindowExW.restype = w.HWND
    user32.CreateIconFromResourceEx.argtypes = [ctypes.c_char_p, w.DWORD, w.BOOL, w.DWORD,
                                                ctypes.c_int, ctypes.c_int, w.UINT]
    user32.CreateIconFromResourceEx.restype = w.HICON
    user32.RegisterWindowMessageW.argtypes = [w.LPCWSTR]
    user32.RegisterWindowMessageW.restype = w.UINT
    user32.SetTimer.argtypes = [w.HWND, ctypes.c_size_t, w.UINT, ctypes.c_void_p]
    user32.SetTimer.restype = ctypes.c_size_t
    user32.KillTimer.argtypes = [w.HWND, ctypes.c_size_t]
    user32.CreatePopupMenu.restype = w.HMENU
    user32.AppendMenuW.argtypes = [w.HMENU, w.UINT, ctypes.c_size_t, w.LPCWSTR]
    user32.SetMenuDefaultItem.argtypes = [w.HMENU, w.UINT, w.UINT]
    user32.TrackPopupMenu.argtypes = [w.HMENU, w.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                      w.HWND, ctypes.c_void_p]
    user32.TrackPopupMenu.restype = ctypes.c_int
    user32.DestroyMenu.argtypes = [w.HMENU]
    user32.GetCursorPos.argtypes = [ctypes.POINTER(w.POINT)]
    user32.SetForegroundWindow.argtypes = [w.HWND]
    user32.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    user32.GetMessageW.argtypes = [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT]
    user32.TranslateMessage.argtypes = [ctypes.POINTER(w.MSG)]
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(w.MSG)]
    user32.DispatchMessageW.restype = LRESULT
    shell32.Shell_NotifyIconW.argtypes = [w.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
    shell32.Shell_NotifyIconW.restype = w.BOOL
    kernel32.GetModuleHandleW.argtypes = [w.LPCWSTR]
    kernel32.GetModuleHandleW.restype = w.HMODULE

    try:
        user32.SetProcessDPIAware()     # scharfes Symbol und Menue bei Skalierung > 100 %
    except Exception:
        pass

    WM_TIMER, WM_LBUTTONUP, WM_RBUTTONUP = 0x0113, 0x0202, 0x0205
    TRAY_NACHRICHT = 0x8001             # WM_APP + 1
    taskleiste_neu = user32.RegisterWindowMessageW("TaskbarCreated")
    nid = NOTIFYICONDATAW()

    def hinzufuegen():
        nid.szTip = tray_text()
        tray["hinzugefuegt"] = bool(shell32.Shell_NotifyIconW(0, ctypes.byref(nid)))   # NIM_ADD
        return tray["hinzugefuegt"]

    def menue(hwnd):
        m = user32.CreatePopupMenu()
        user32.AppendMenuW(m, 0, 1, T("Open window"))
        user32.AppendMenuW(m, 0x0800, 0, None)          # Trennlinie
        user32.AppendMenuW(m, 0, 2, T("Restart"))
        user32.AppendMenuW(m, 0, 3, T("Quit"))
        user32.SetMenuDefaultItem(m, 1, 0)
        punkt = w.POINT()
        user32.GetCursorPos(ctypes.byref(punkt))
        user32.SetForegroundWindow(hwnd)                # damit das Menue beim Wegklicken zugeht
        wahl = user32.TrackPopupMenu(m, 0x0100 | 0x0020 | 0x0002, punkt.x, punkt.y, 0, hwnd, None)
        user32.PostMessageW(hwnd, 0, 0, 0)
        user32.DestroyMenu(m)
        if wahl == 1:
            threading.Thread(target=fenster_oeffnen, daemon=True).start()
        elif wahl == 2:
            befehl_ausfuehren("restart")
        elif wahl == 3:
            befehl_ausfuehren("quit")

    def fensterfunktion(hwnd, nachricht, wparam, lparam):
        try:
            if nachricht == TRAY_NACHRICHT:
                maus = lparam & 0xFFFF
                if maus == WM_LBUTTONUP:
                    threading.Thread(target=fenster_oeffnen, daemon=True).start()
                elif maus == 0x0405:                         # NIN_BALLOONUSERCLICK: Benachrichtigung angeklickt
                    ziel = tray.get("klick_ziel") or {}
                    if ziel.get("url"):                      # z. B. Live-Benachrichtigung: Stream im Browser oeffnen
                        threading.Thread(target=webbrowser.open, args=(ziel["url"],), daemon=True).start()
                    else:
                        if ziel:
                            springe_zu.update(ziel)
                        threading.Thread(target=fenster_oeffnen, daemon=True).start()
                elif maus == WM_RBUTTONUP:
                    menue(hwnd)
                return 0
            if nachricht == taskleiste_neu:                 # Explorer wurde neu gestartet
                hinzufuegen()
                return 0
            if nachricht == WM_TIMER:
                if not tray.get("hinzugefuegt"):
                    hinzufuegen()                           # Taskleiste war beim Start noch nicht bereit
                else:
                    text = tray_text()
                    if text != nid.szTip:
                        nid.szTip = text
                        shell32.Shell_NotifyIconW(1, ctypes.byref(nid))     # NIM_MODIFY
                return 0
        except Exception as fehler:
            log(T("Tray error: {fehler}", fehler=fehler))
        return user32.DefWindowProcW(hwnd, nachricht, wparam, lparam)

    rueckruf = WNDPROC(fensterfunktion)
    instanz = kernel32.GetModuleHandleW(None)
    klasse = WNDCLASSW(lpfnWndProc=rueckruf, hInstance=instanz, lpszClassName="QuokBotTray")
    user32.RegisterClassW(ctypes.byref(klasse))
    hwnd = user32.CreateWindowExW(0, "QuokBotTray", "QuokBot Tray", 0, 0, 0, 0, 0,
                                  None, None, instanz, None)
    if not hwnd:
        log(T("Tray icon couldn't be created."))
        return

    groesse = user32.GetSystemMetrics(49) or 16                 # SM_CXSMICON
    daten = tray_symbol_daten(groesse)
    nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
    nid.hWnd = hwnd
    nid.uID = 1
    nid.uFlags = 0x1 | 0x2 | 0x4                                # Nachricht, Symbol, Tooltip
    nid.uCallbackMessage = TRAY_NACHRICHT
    nid.hIcon = user32.CreateIconFromResourceEx(daten, len(daten), True, 0x00030000, groesse, groesse, 0)
    gross = tray_symbol_daten(128)                              # fuer Benachrichtigungen, scharf auch bei Skalierung
    tray.update(ctypes=ctypes, shell32=shell32, nid=nid, rueckruf=rueckruf, hwnd=hwnd, nid_klasse=NOTIFYICONDATAW,
                grosses_symbol=user32.CreateIconFromResourceEx(gross, len(gross), True, 0x00030000, 128, 128, 0))
    hinzufuegen()
    user32.SetTimer(hwnd, 1, 1000, None)                        # Tooltip jede Sekunde aktualisieren

    nachricht = w.MSG()
    while user32.GetMessageW(ctypes.byref(nachricht), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(nachricht))
        user32.DispatchMessageW(ctypes.byref(nachricht))


# ---------- Hauptprogramm ----------

def main():
    global einstellungen

    if "--icon" in sys.argv:          # nur quokbot.ico erzeugen (macht autostart_an.bat)
        icon_datei_schreiben()
        return

    nach_neustart = os.path.exists(NEUSTART_MARKE)
    if nach_neustart:
        try:
            os.remove(NEUSTART_MARKE)
        except OSError:
            pass

    if "--link" in sys.argv:                   # Klick auf eine Benachrichtigung (quokbot://...)
        i = sys.argv.index("--link")
        if i + 1 < len(sys.argv):
            klick_verarbeiten(sys.argv[i + 1])
    # alte deutsche Dateinamen und den Umzug von Chime uebernehmen (nicht, waehrend noch eins laeuft)
    umbenannt, umzug = ([], []) if laeuft_schon() else (dateien_umbenennen(), chime_umzug())
    neu_hier = erster_start()                  # vor dem Laden pruefen, das Laden legt Dateien an
    einstellungen = einstellungen_laden()
    statistik_laden()
    if not server_starten(nach_neustart):
        # Port belegt: QuokBot laeuft vermutlich schon -> nur das Fenster oeffnen
        if sys.stdout:
            print(T("QuokBot is already running. Only opening the window."), flush=True)
        fenster_oeffnen()
        sys.exit(LAEUFT_SCHON_CODE)

    log_kuerzen()
    log(T("Window ready: {adresse}", adresse=f"http://127.0.0.1:{PORT}/") + (T(" (without console)") if OHNE_KONSOLE else ""))
    for zeile in umbenannt:
        log(T("Renamed file: {was}", was=zeile))
    for zeile in umzug:
        log(T("Switch from Chime to QuokBot: {was}", was=zeile))
    app_identitaet()
    tray_starten()

    # Erster Start (oder noch nie nach Updates gefragt): zuerst die Sprache waehlen lassen,
    # damit die folgenden Fragen (Updates, Desktop-Verknuepfung) verstaendlich sind
    sprache_frage[0] = bool(not einstellungen["app"]["sprache_gefragt"]
                            and (neu_hier or einstellungen["app"].get("updates") is None))
    # Allererster Start: einmalig fragen, ob eine Desktop-Verknuepfung angelegt werden soll
    desktop_frage[0] = bool(os.name == "nt" and neu_hier and not einstellungen["app"]["desktop_gefragt"]
                            and not os.path.exists(os.path.join(desktop_ordner(), "QuokBot.lnk")))
    mit_windows = "--autostart" in sys.argv or "--still" in sys.argv
    im_tray = mit_windows and einstellungen["app"]["im_tray_starten"] and einrichtung_ok()
    if not nach_neustart and not im_tray:
        fenster_oeffnen()

    if not client_id():
        log(T("Please enter the client ID under Settings."))
    elif not einstellungen["konten"]:
        log(T("Please add a Twitch account under Accounts."))
    arbeiter_abgleichen()
    threading.Thread(target=fenster_waechter, daemon=True).start()
    threading.Thread(target=rechte_waechter, daemon=True).start()
    rechte_wecker.set()
    threading.Thread(target=statistik_live_ticker, daemon=True).start()
    threading.Thread(target=klick_waechter, daemon=True).start()
    threading.Thread(target=update_waechter, daemon=True).start()
    if sys.stdin:   # Befehle tippen geht nur mit Konsole
        threading.Thread(target=eingabe_lesen, daemon=True).start()
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    import traceback
    threading.excepthook = lambda a: log(T("Crash in background thread:") + "\n" + "".join(
        traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback)))
    try:
        main()
    except KeyboardInterrupt:
        log(T("Stopped."))
    except Exception:
        log(T("Crash:") + "\n" + traceback.format_exc())   # landet ohne Konsole in quokbot.log
        raise
