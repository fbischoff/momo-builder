#!/usr/bin/env python3
"""Bruecke vom Browser zum Rechendienst auf bra08.

    Browser --https--> www2 (dieses CGI) --ssh--> bra08 --> xtb

Der Browser kann kein SSH, also muss jemand vermitteln. Dass die Vermittlung
auf www2 sitzt und nicht auf bra08, hat einen handfesten Grund: gleiche
Herkunft wie die Seite selbst. Damit entfaellt CORS, und vor allem entfaellt
das Mixed-Content-Problem - eine https-Seite darf kein http laden, und bra08
hat kein Zertifikat.

Das CGI leitet nur durch. Geprueft wird der Auftrag drueben im Dienst, der
ueber ein erzwungenes Kommando in authorized_keys angebunden ist: der
Schluessel hier kann auf bra08 nichts anderes starten als genau jenes Skript.
Selbst wer diesen Webspace uebernimmt, bekommt damit keine Shell auf bra08.

Der Passwortschutz liegt in der .htaccess (Basic Auth), nicht hier - das
prueft Apache, bevor das CGI ueberhaupt startet.
"""

import json, os, random, subprocess, sys, time

SCHLUESSEL  = os.path.expanduser("~/.ssh/bra08_xtb")
ZIEL        = "flbi@bra08.chemie.hu-berlin.de"
MAX_ANFRAGE = 2_000_000       # Byte
# Drueben koennen 60 s Warten an der Schleuse und 120 s Rechnen zusammenkommen,
# macht 180. Genau so lange zu warten hiesse, die Antwort im ungueltigsten
# Moment abzuschneiden - also Reserve einplanen.
ZEITGRENZE  = 210



# sshd weist ab einer Handvoll gleichzeitiger Verbindungsaufbauten einen Teil
# der Anfragen rundheraus ab (MaxStartups, voreingestellt 10:30:100). Das
# passiert *vor* jeder Anmeldung, also kann keine Schleuse auf der Gegenseite
# etwas daran aendern - nachgemessen fielen bei sechzehn gleichzeitigen
# Auftraegen zwei so aus. Das Verwerfen ist zufaellig, ein zweiter Versuch
# gelingt fast immer. Die Wartezeit bekommt einen Zufallsanteil, damit nicht
# alle Abgewiesenen gleichzeitig wiederkommen.
ABWEISUNG = ("kex_exchange_identification", "Connection reset by peer",
             "Connection closed by", "Connection refused",
             "Too many authentication failures")


def ssh_mit_wiederholung(befehl, rumpf, zeitgrenze, versuche=3):
    """Liefert (lauf, fehlertext). fehlertext ist None, wenn es geklappt hat."""
    letzter = "unbekannt"
    for n in range(versuche):
        lauf = subprocess.run(befehl, input=rumpf, capture_output=True,
                              text=True, timeout=zeitgrenze)
        if lauf.returncode == 0 or lauf.stdout.strip():
            return lauf, None
        fehler = (lauf.stderr or "").strip()
        letzter = fehler.splitlines()[-1] if fehler else "keine Antwort"
        if not any(m in fehler for m in ABWEISUNG):
            return lauf, letzter               # echter Fehler, nicht wiederholen
        if n < versuche - 1:
            time.sleep(0.3 * (n + 1) + random.random() * 0.4)
    return lauf, letzter


def antworten(obj, status="200 OK"):
    text = json.dumps(obj)
    sys.stdout.write("Status: %s\r\n" % status)
    sys.stdout.write("Content-Type: application/json; charset=utf-8\r\n")
    sys.stdout.write("Cache-Control: no-store\r\n")
    sys.stdout.write("Content-Length: %d\r\n" % len(text.encode("utf-8")))
    sys.stdout.write("\r\n")
    sys.stdout.write(text)


def main():
    art = os.environ.get("REQUEST_METHOD", "GET").upper()

    # GET dient nur dazu, dass die Seite merkt, ob der Dienst ueberhaupt da ist.
    if art == "GET":
        antworten({"ok": True, "dienst": "bereit", "ziel": ZIEL})
        return

    if art != "POST":
        antworten({"ok": False, "fehler": "nur GET und POST"}, "405 Method Not Allowed")
        return

    if not os.path.exists(SCHLUESSEL):
        antworten({"ok": False,
                   "fehler": "Auf dem Webserver fehlt der SSH-Schluessel fuer bra08."},
                  "503 Service Unavailable")
        return

    try:
        laenge = int(os.environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        laenge = 0
    if laenge <= 0 or laenge > MAX_ANFRAGE:
        antworten({"ok": False, "fehler": "Anfrage fehlt oder ist zu gross"},
                  "413 Payload Too Large")
        return

    rumpf = sys.stdin.read(laenge)

    befehl = ["ssh", "-i", SCHLUESSEL,
              "-o", "BatchMode=yes",
              "-o", "StrictHostKeyChecking=accept-new",
              "-o", "ConnectTimeout=10",
              "-o", "ServerAliveInterval=15",
              ZIEL]
    try:
        lauf, verbindungsfehler = ssh_mit_wiederholung(befehl, rumpf, ZEITGRENZE)
    except subprocess.TimeoutExpired:
        antworten({"ok": False, "fehler": "bra08 hat nicht rechtzeitig geantwortet"},
                  "504 Gateway Timeout")
        return
    except OSError as e:
        antworten({"ok": False, "fehler": "ssh liess sich nicht starten: %s" % e},
                  "500 Internal Server Error")
        return

    if verbindungsfehler:
        antworten({"ok": False,
                   "fehler": "bra08 war auch nach mehreren Versuchen nicht "
                             "erreichbar (" + verbindungsfehler[:120] + ")"},
                  "502 Bad Gateway")
        return

    try:
        ergebnis = json.loads(lauf.stdout)
    except ValueError:
        antworten({"ok": False,
                   "fehler": "bra08 hat keine gueltige Antwort geliefert"},
                  "502 Bad Gateway")
        return

    antworten(ergebnis)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:      # nie einen Backtrace ausliefern
        antworten({"ok": False, "fehler": "internes Problem: %s" % type(e).__name__},
                  "500 Internal Server Error")
