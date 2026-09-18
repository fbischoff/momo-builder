#!/usr/bin/env python3
"""Lokaler Rechenhelfer fuer den Molekuelbaukasten.

Dasselbe wie xtb.cgi auf www2, nur auf dem eigenen Rechner: nimmt Auftraege
vom Browser entgegen und reicht sie per SSH an bra08 weiter.

    python3 deploy/lokal/xtb-helfer.py

Dann im Baukasten unter "Rechner" als Dienst http://127.0.0.1:8738/ eintragen.
Voraussetzung ist ein SSH-Zugang zu bra08 ohne Passwortabfrage (Schluessel im
Agenten oder in ~/.ssh).

Wozu das gut ist: damit laeuft der Baukasten samt xtb auch per Doppelklick,
ohne www2 - und man sieht beim Entwickeln sofort, woran es haengt.
"""

import http.server, json, os, socketserver, subprocess, sys

ZIEL       = os.environ.get("MOLBAU_ZIEL", "flbi@bra08.chemie.hu-berlin.de")
DIENST     = os.environ.get("MOLBAU_DIENST", "~/bin/xtb-dienst")
PORT       = int(os.environ.get("MOLBAU_PORT", "8738"))
ZEITGRENZE = 180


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
            lauf = subprocess.run(befehl, input=rumpf, capture_output=True,
                                  text=True, timeout=ZEITGRENZE)
        except subprocess.TimeoutExpired:
            self._senden({"ok": False, "fehler": "bra08 antwortet nicht"}, 504); return
        except OSError as e:
            self._senden({"ok": False, "fehler": "ssh liess sich nicht starten: %s" % e}, 500); return
        try:
            self._senden(json.loads(lauf.stdout))
        except ValueError:
            fehler = (lauf.stderr or "").strip().splitlines()
            self._senden({"ok": False, "fehler": "bra08: " +
                          (fehler[-1][:200] if fehler else "keine gueltige Antwort")}, 502)

    def log_message(self, form, *args):
        sys.stderr.write("  %s\n" % (form % args))


if __name__ == "__main__":
    socketserver.TCPServer.allow_reuse_address = True
    print("Rechenhelfer auf http://127.0.0.1:%d/  ->  %s" % (PORT, ZIEL))
    print("Im Baukasten unter 'Rechner' als Dienst eintragen. Abbruch mit Strg+C.")
    with socketserver.TCPServer(("127.0.0.1", PORT), Helfer) as s:
        try: s.serve_forever()
        except KeyboardInterrupt: print("\nbeendet")
