#!/usr/bin/env python3
"""HTTPS-Rechendienst auf bra08 fuer den Molekuelbaukasten.

    Browser --https--> bra08:8443 --> xtb

Der Umweg ueber www2 entfaellt, und mit ihm die ganze SSH-Schicht: kein
Schluessel auf einem fremden Webserver, kein erzwungenes Kommando, keine
abgewiesenen Verbindungsaufbauten. Der Dienst laeuft dort, wo gerechnet wird.

Warum HTTPS und nicht einfach HTTP: die Seite liegt auf www2 unter https, und
eine https-Seite darf kein http nachladen. Fuer localhost machen die Browser
eine Ausnahme, fuer einen fremden Rechner nicht.

Zertifikat: am besten eines ueber die DFN-PKI der HU, dann vertrauen die
Browser von sich aus. Zum Ausprobieren genuegt ein selbst ausgestelltes -
dann muss die Adresse einmal je Browser von Hand bestaetigt werden.

    python3 xtb-server.py --zertifikat cert.pem --schluessel key.pem

Port 443 ist ohne root nicht bindbar, deshalb 8443.
"""

import argparse, http.server, importlib.util, json, os, socketserver, ssl, sys

HIER = os.path.dirname(os.path.abspath(__file__))


def kern_laden():
    """Den Rechenkern neben diesem Skript laden.

    Ueber den Pfad statt ueber den Modulnamen: das Skript soll aus jedem
    Verzeichnis heraus startbar sein, ohne dass jemand PYTHONPATH setzt.
    """
    pfad = os.path.join(HIER, "rechen_kern.py")
    if not os.path.exists(pfad):
        raise SystemExit("Rechenkern fehlt: " + pfad)
    spec = importlib.util.spec_from_file_location("rechen_kern", pfad)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


KERN = kern_laden()


def passwort_lesen(pfad):
    try:
        with open(pfad) as f:
            return f.read().strip()
    except OSError:
        return None


class Dienst(http.server.BaseHTTPRequestHandler):
    server_version = "molbau-xtb"
    protocol_version = "HTTP/1.1"

    # --- Antworten ---------------------------------------------------------
    def _kopf(self, status, laenge):
        self.send_response(status)
        # Die Seite kommt von www2, der Dienst laeuft auf bra08 - also immer
        # fremder Herkunft. Ohne diese Kopfzeilen lehnt der Browser ab.
        # Erlaubt wird jede Herkunft: angemeldet wird per Passwort im
        # Authorization-Kopf, nicht per Cookie, also bringt eine Einschraenkung
        # auf bestimmte Herkuenfte keinen Sicherheitsgewinn.
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "content-type, authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Max-Age", "86400")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(laenge))
        self.end_headers()

    def _senden(self, obj, status=200):
        rumpf = json.dumps(obj).encode()
        self._kopf(status, len(rumpf))
        self.wfile.write(rumpf)

    # --- Anmeldung ---------------------------------------------------------
    def angemeldet(self):
        import base64, hmac
        soll = passwort_lesen(self.server.passwortdatei)
        if not soll:
            return None              # gar nicht eingerichtet
        kopf = self.headers.get("Authorization", "")
        if not kopf.lower().startswith("basic "):
            return False
        try:
            roh = base64.b64decode(kopf.split(None, 1)[1]).decode("utf-8", "replace")
        except Exception:
            return False
        ist = roh.split(":", 1)[1] if ":" in roh else ""
        return hmac.compare_digest(ist, soll)

    def pruefen(self):
        lage = self.angemeldet()
        if lage is None:
            self._senden({"ok": False, "anmeldung": True,
                          "fehler": "Der Dienst ist noch nicht eingerichtet: auf bra08 "
                                    "fehlt " + self.server.passwortdatei}, 401)
            return False
        if not lage:
            # Bewusst ohne WWW-Authenticate: sonst oeffnet der Browser seinen
            # eigenen Anmeldedialog, und die Seite kann nichts dazu sagen.
            self._senden({"ok": False, "anmeldung": True,
                          "fehler": "Passwort fehlt oder ist falsch."}, 401)
            return False
        return True

    # --- Verben ------------------------------------------------------------
    def do_OPTIONS(self):
        self._kopf(204, 0)

    def do_GET(self):
        if not self.pruefen():
            return
        self._senden({"ok": True, "dienst": "bereit", "ziel": "bra08 (GFN2-xTB)"})

    def do_POST(self):
        if not self.pruefen():
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0 or n > 2_000_000:
            self._senden({"ok": False, "fehler": "Anfrage fehlt oder ist zu gross"}, 413)
            return
        try:
            auftrag = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(auftrag, dict):
                raise KERN.Fehler("Auftrag muss ein JSON-Objekt sein")
            self._senden(KERN.rechnen(auftrag))
        except KERN.Fehler as e:
            self._senden({"ok": False, "fehler": str(e)})
        except Exception as e:
            self._senden({"ok": False, "fehler": "interner Fehler: %s" % type(e).__name__}, 500)

    def log_message(self, form, *args):
        sys.stderr.write("  %s %s\n" % (self.address_string(), form % args))


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=8443)
    p.add_argument("--zertifikat", default=os.path.join(HIER, "cert.pem"))
    p.add_argument("--schluessel", default=os.path.join(HIER, "key.pem"))
    p.add_argument("--passwortdatei", default=os.path.expanduser("~/.molbau-passwort"))
    a = p.parse_args()

    for datei, was in ((a.zertifikat, "Zertifikat"), (a.schluessel, "Schluessel")):
        if not os.path.exists(datei):
            raise SystemExit("%s fehlt: %s" % (was, datei))

    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(a.zertifikat, a.schluessel)
    # Alte Protokolle abschalten - der Dienst steht offen im Netz.
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2

    srv = Server(("0.0.0.0", a.port), Dienst)
    srv.passwortdatei = a.passwortdatei
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)

    if passwort_lesen(a.passwortdatei) is None:
        sys.stderr.write("WARNUNG: %s fehlt - der Dienst weist alles ab.\n" % a.passwortdatei)
    sys.stderr.write("molbau-xtb auf https://0.0.0.0:%d/  (%d Plaetze, %d Threads je Auftrag)\n"
                     % (a.port, KERN.PLAETZE, KERN.KERNE))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        sys.stderr.write("beendet\n")


if __name__ == "__main__":
    main()
