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

Das Passwort prueft dieses Skript selbst und nicht Apache. Der Grund ist
handfest: Apache beantwortet eine fehlende Anmeldung mit

    401 + WWW-Authenticate: Basic realm="..."

und dieser Header laesst den Browser seinen Anmeldedialog aufklappen - auch
bei einer fetch-Anfrage aus der Seite heraus. Der Nutzer sieht dann ein
Systemfenster statt einer Meldung im Baukasten und weiss nicht, was es von ihm
will. Hier antworten wir stattdessen mit 401 *ohne* diesen Header und mit einer
Begruendung als JSON, die die Seite anzeigen kann.

Preis: bei falscher Anmeldung startet das CGI immerhin kurz. Es bricht aber ab,
bevor es irgendetwas anfasst - kein ssh, keine Datei, kein Unterprozess.
"""

import base64, hmac, json, os, pwd, random, subprocess, sys, time

def heimatkandidaten():
    """Moegliche Heimatverzeichnisse des Kontos, unter dem das CGI laeuft.

    Auf $HOME ist hier kein Verlass: cgiwrap setzt es nicht zwangslaeufig, und
    wenn doch, muss es nicht das Konto-Home sein. Massgeblich ist der Eintrag
    in der Benutzerdatenbank zur effektiven UID - $HOME wird trotzdem
    mitgeprueft, falls jemand den Dienst absichtlich woanders hinlegt.
    """
    hier = os.path.dirname(os.path.abspath(__file__))
    kandidaten = [
        # Zuerst das eigene Verzeichnis: dort liegt dieses Skript, also kommt
        # das CGI dort mit Sicherheit hin. Auf das Kontoverzeichnis ist kein
        # Verlass - auf www2 liefert die Benutzerdatenbank /usr/local/www, und
        # dorthin reicht das CGI nicht.
        hier,
        os.path.dirname(hier),
        os.environ.get("HOME"),
    ]
    try:
        kandidaten.append(pwd.getpwuid(os.geteuid()).pw_dir)
    except Exception:
        pass
    raus = []
    for k in kandidaten:
        if k and k not in raus:
            raus.append(k)
    return raus


def suchen(name):
    """Ersten vorhandenen Treffer liefern, sonst None - samt Suchpfaden."""
    versucht = []
    for h in heimatkandidaten():
        pfad = os.path.join(h, name)
        versucht.append(pfad)
        if os.path.exists(pfad):
            return pfad, versucht
    return None, versucht


# Punktdateien, damit Apache sie nicht ausliefert (nachgemessen: 403). Das Home
# ist auf www2 die DocumentRoot, es gibt kein "ausserhalb des Webbaums".
SCHLUESSEL, SCHLUESSEL_VERSUCHT = suchen(".ssh/bra08_xtb")
PASSWORTDATEI, PASSWORT_VERSUCHT = suchen(".molbau-passwort")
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


def passwort_erwartet():
    if not PASSWORTDATEI:
        return None
    try:
        with open(PASSWORTDATEI) as f:
            return f.read().strip()
    except OSError:
        return None


def angemeldet():
    """True, wenn die Anfrage das richtige Passwort mitbringt.

    Ohne Passwortdatei wird alles abgewiesen - lieber unbenutzbar als ein
    offener Rechenzugang unter HU-Namen.
    """
    soll = passwort_erwartet()
    if not soll:
        return False
    kopf = os.environ.get("HTTP_AUTHORIZATION", "")
    if not kopf.lower().startswith("basic "):
        return False
    try:
        roh = base64.b64decode(kopf.split(None, 1)[1]).decode("utf-8", "replace")
    except Exception:
        return False
    ist = roh.split(":", 1)[1] if ":" in roh else ""
    # compare_digest, damit die Laufzeit nichts ueber das Passwort verraet.
    return hmac.compare_digest(ist, soll)


def main():
    art = os.environ.get("REQUEST_METHOD", "GET").upper()

    if not angemeldet():
        # Bewusst OHNE WWW-Authenticate: sonst oeffnet der Browser seinen
        # eigenen Anmeldedialog, und die Seite kann nichts dazu sagen.
        if passwort_erwartet() is None:
            # Die Suchpfade mitschicken, und zu jedem, ob das Verzeichnis
            # ueberhaupt betretbar ist. Ohne das raet man, ob die Datei fehlt,
            # das CGI woanders nachsieht oder schlicht nicht hineinkommt -
            # drei Ursachen, die sich sonst nicht unterscheiden lassen.
            try:
                wer = pwd.getpwuid(os.geteuid()).pw_name
            except Exception:
                wer = "uid %d" % os.geteuid()
            teile = []
            for pfad in PASSWORT_VERSUCHT:
                if os.path.exists(pfad):
                    lage = "da, aber nicht lesbar"
                elif os.access(os.path.dirname(pfad), os.X_OK):
                    lage = "nicht vorhanden"
                else:
                    lage = "Ordner nicht betretbar"
                teile.append("%s (%s)" % (pfad, lage))
            grund = ("Der Rechendienst ist noch nicht eingerichtet. Das CGI laeuft "
                     "als '%s' und hat gesucht: %s" % (wer, " | ".join(teile)))
        else:
            grund = "Passwort fehlt oder ist falsch."
        antworten({"ok": False, "anmeldung": True, "fehler": grund},
                  "401 Unauthorized")
        return

    # GET dient nur dazu, dass die Seite merkt, ob der Dienst ueberhaupt da ist.
    if art == "GET":
        antworten({"ok": True, "dienst": "bereit", "ziel": ZIEL})
        return

    if art != "POST":
        antworten({"ok": False, "fehler": "nur GET und POST"}, "405 Method Not Allowed")
        return

    if not SCHLUESSEL:
        antworten({"ok": False,
                   "fehler": "Auf dem Webserver fehlt der SSH-Schluessel fuer bra08. "
                             "Gesucht wurde nach: " + ", ".join(SCHLUESSEL_VERSUCHT)},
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
