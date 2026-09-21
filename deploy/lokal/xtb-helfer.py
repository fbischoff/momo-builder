#!/usr/bin/env python3
"""Lokaler Rechenhelfer fuer den Molekuelbaukasten.

Nimmt Auftraege vom Browser entgegen und reicht sie per SSH an bra08 weiter,
wo rechen_kern.py sie ausfuehrt.

    python3 deploy/lokal/xtb-helfer.py

Dann im Baukasten unter "Rechner" als Dienst http://127.0.0.1:8738/ eintragen.
Voraussetzung ist ein SSH-Zugang zu bra08 ohne Passwortabfrage (Schluessel im
Agenten oder in ~/.ssh) und der Rechenkern drueben:

    scp deploy/bra08/rechen_kern.py flbi@bra08.chemie.hu-berlin.de:~/bin/xtb-dienst
    ssh flbi@bra08.chemie.hu-berlin.de chmod 755 '~/bin/xtb-dienst'

Das ist eine Kopie und keine zweite Fassung - sie wird beim Aktualisieren
mitgezogen, sonst rechnet der Helfer gegen einen Kern, den es hier nicht mehr
gibt.

Wozu das gut ist: damit laeuft der Baukasten samt xtb auch per Doppelklick,
ohne www2 - und man sieht beim Entwickeln sofort, woran es haengt. Der Weg
ueber SSH ist hier unbedenklich, weil der Schluessel auf dem eigenen Rechner
bleibt; auf einem geteilten Webserver waere er es nicht, und genau daran ist
der erste Entwurf von xtb.cgi gescheitert.

Auf dem Mac ist das nicht bloss bequem, sondern noetig: xtb 6.6.1 fuer
macOS/arm64 bricht bei --opt ab und schreibt bei --scan kein xtbscan.log
(Fortran-Formatfehler in der Optimierer-Ausgabe). Nur --grad laeuft dort.
"""

import http.server, json, os, random, socketserver, subprocess, sys, threading, time

ZIEL       = os.environ.get("MOLBAU_ZIEL", "flbi@bra08.chemie.hu-berlin.de")
DIENST     = os.environ.get("MOLBAU_DIENST", "~/bin/xtb-dienst")
PORT       = int(os.environ.get("MOLBAU_PORT", "8738"))
ZEITGRENZE = 210    # 60 s Warten + 120 s Rechnen drueben, plus Reserve

# Anfragen nebenlaeufig annehmen ist richtig, sie alle gleichzeitig nach bra08
# weiterzureichen nicht: sshd weist ab einer Handvoll gleichzeitiger
# Verbindungsaufbauten einen Teil rundheraus ab. Drei gleichzeitige Aufbauten
# entsprechen den drei Plaetzen der Schleuse drueben.
SSH_GLEICHZEITIG = threading.BoundedSemaphore(3)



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


class Helfer(http.server.BaseHTTPRequestHandler):
    def _kopf(self, status=200, laenge=0):
        self.send_response(status)
        # Der Baukasten laeuft unter file:// oder auf einem anderen Port, ist
        # also immer fremder Herkunft. Ohne diese Kopfzeilen lehnt der Browser ab.
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "content-type, authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(laenge))
        self.end_headers()

    def _senden(self, obj, status=200):
        rumpf = json.dumps(obj).encode()
        self._kopf(status, len(rumpf))
        self.wfile.write(rumpf)

    def do_OPTIONS(self):
        self._kopf(204, 0)

    def do_GET(self):
        self._senden({"ok": True, "dienst": "bereit", "ziel": ZIEL})

    def do_POST(self):
        n = int(self.headers.get("content-length") or 0)
        if n <= 0 or n > 2_000_000:
            self._senden({"ok": False, "fehler": "Anfrage fehlt oder ist zu gross"}, 413)
            return
        rumpf = self.rfile.read(n).decode("utf-8", "replace")
        befehl = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", ZIEL, DIENST]
        try:
            with SSH_GLEICHZEITIG:
                lauf, verbindungsfehler = ssh_mit_wiederholung(befehl, rumpf, ZEITGRENZE)
        except subprocess.TimeoutExpired:
            self._senden({"ok": False, "fehler": "bra08 antwortet nicht"}, 504); return
        except OSError as e:
            self._senden({"ok": False, "fehler": "ssh liess sich nicht starten: %s" % e}, 500); return
        if verbindungsfehler:
            self._senden({"ok": False, "fehler": "bra08 nach mehreren Versuchen "
                          "nicht erreichbar (" + verbindungsfehler[:120] + ")"}, 502)
            return
        try:
            self._senden(json.loads(lauf.stdout))
        except ValueError:
            fehler = (lauf.stderr or "").strip().splitlines()
            self._senden({"ok": False, "fehler": "bra08: " +
                          (fehler[-1][:200] if fehler else "keine gueltige Antwort")}, 502)

    def log_message(self, form, *args):
        sys.stderr.write("  %s\n" % (form % args))


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    """Nebenlaeufig, aber nicht als Lastverteiler gemeint.

    Einthreadig ging es nicht: schon eine Statusabfrage der Seite blieb hinter
    einem laufenden Auftrag stehen, und bei mehreren gleichzeitigen Anfragen
    lief der Annahmepuffer ueber - curl bekam schlicht "connection refused".
    Begrenzt wird die Last drueben auf bra08 von der Schleuse im Dienst; hier
    geht es nur darum, Anfragen ueberhaupt anzunehmen.
    """
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64


if __name__ == "__main__":
    print("Rechenhelfer auf http://127.0.0.1:%d/  ->  %s" % (PORT, ZIEL))
    print("Im Baukasten unter 'Rechner' als Dienst eintragen. Abbruch mit Strg+C.")
    with Server(("127.0.0.1", PORT), Helfer) as s:
        try: s.serve_forever()
        except KeyboardInterrupt: print("\nbeendet")
