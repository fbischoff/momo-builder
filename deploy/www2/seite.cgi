#!/usr/bin/env python3
"""Pforte des Molekuelbaukastens auf www2: die Seite nur mit Anmeldung.

    Browser --> seite.cgi --+-- gueltiges Cookie --> index.html
                            +-- sonst ------------> anmelden.html

Die Seite selbst ist statisch, und eine Anmeldung *in* der Seite haelt
niemanden auf: index.html laege trotzdem zum Herunterladen da, mit
Kraftfeld und allem. Deshalb entscheidet der Server, bevor sie das Haus
verlaesst. Die .htaccess sperrt den direkten Abruf von index.html, und
DirectoryIndex zeigt hierher.

Das Cookie setzt xtb.cgi bei der Anmeldung (konten.py, HttpOnly,
SameSite=Strict, 12 Stunden). Ohne Ablage (~/molbau-daten/) gibt es keine
Anmeldung - und dann auch keine Seite: lieber verschlossen als offen, wenn
die Anmeldung fehlt.

Offen bleiben vendor/three.min.js und beispiele/*.xyz: eine freie
Bibliothek und vier Beispielmolekuele, ohne die Seite nutzlos.
"""

import importlib.machinery, importlib.util, os, sys

HIER = os.path.dirname(os.path.abspath(__file__))


def cgi_laden():
    """xtb.cgi als Modul - Anmeldung und Ablage werden dort gefunden, und
    zwar genau so wie fuer den Rechendienst. Eine zweite Fassung derselben
    Suche koennte sich anders entscheiden."""
    lader = importlib.machinery.SourceFileLoader("xtb_cgi", os.path.join(HIER, "xtb.cgi"))
    spec = importlib.util.spec_from_loader("xtb_cgi", lader)
    m = importlib.util.module_from_spec(spec)
    lader.exec_module(m)
    return m


def ausliefern(daten, status="200 OK"):
    out = sys.stdout
    out.write("Status: %s\r\n" % status)
    out.write("Content-Type: text/html; charset=utf-8\r\n")
    # Weder Browser noch ein Zwischenspeicher duerfen die Seite fuer den
    # naechsten aufheben - sie haengt am Cookie.
    out.write("Cache-Control: no-store, private\r\n")
    out.write("Vary: Cookie\r\n")
    out.write("X-Content-Type-Options: nosniff\r\n")
    out.write("Content-Length: %d\r\n\r\n" % len(daten))
    out.flush()
    sys.stdout.buffer.write(daten)
    sys.stdout.buffer.flush()


def datei(name):
    with open(os.path.join(HIER, name), "rb") as f:
        return f.read()


def main():
    x = cgi_laden()
    K, _ = x.konten_laden()
    if not K:
        ausliefern(b"<!doctype html><meta charset=utf-8><title>Molekuelbaukasten</title>"
                   b"<p>Die Anmeldung ist auf diesem Server nicht eingerichtet, und ohne "
                   b"sie gibt es die Seite nicht (deploy/www2/deploy.sh legt "
                   b"~/molbau-daten/ an).</p>", "503 Service Unavailable")
        return
    if K.token_pruefen(x.mitgeschicktes_token()):
        ausliefern(datei("index.html"))
    else:
        ausliefern(datei("anmelden.html"))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:      # nie einen Backtrace ausliefern
        ausliefern(("<!doctype html><meta charset=utf-8><p>Internes Problem: %s</p>"
                    % type(e).__name__).encode(), "500 Internal Server Error")
