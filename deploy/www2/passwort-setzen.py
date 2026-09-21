#!/usr/bin/env python3
"""Passwort des Rechendienstes setzen - als Ableitung, nicht im Klartext.

Laeuft auf dem Webserver und liest das Passwort von der Standardeingabe, nicht
aus der Befehlszeile: auf einem geteilten Rechner sieht jeder mit `ps`, womit
ein fremder Prozess aufgerufen wurde.

Geschrieben wird ~/.molbau-passwort-hash mit den Rechten 644. Das ist Absicht
und der Grund fuer die Ableitung: das CGI laeuft als Webserverbenutzer und
kann eine 600-Datei des Kontos nicht lesen - daran ist der erste Entwurf
gescheitert. Lesbar heisst hier aber zugleich: lesbar fuer die CGIs aller
anderen Einrichtungen auf diesem Server. Wer die Datei liest, bekommt deshalb
nur die Ableitung zu sehen. Damit kommt er nicht an den Dienst, und vor allem
nicht an ein Passwort, das anderswo noch einmal benutzt wird.

PBKDF2 mit 200000 Runden: das kostet hier gut eine Zehntelsekunde je Anfrage -
neben einem xtb-Lauf nicht messbar - und macht das Durchprobieren teuer.
"""

import hashlib, os, secrets, sys

RUNDEN = 200_000

passwort = sys.stdin.readline().rstrip("\n")
if len(passwort) < 6:
    raise SystemExit("Passwort ist zu kurz (mindestens 6 Zeichen).")

salz = secrets.token_bytes(16)
abgeleitet = hashlib.pbkdf2_hmac("sha256", passwort.encode("utf-8"), salz, RUNDEN)
zeile = "pbkdf2_sha256$%d$%s$%s\n" % (RUNDEN, salz.hex(), abgeleitet.hex())

ziel = os.path.expanduser("~/.molbau-passwort-hash")
# Erst mit 600 anlegen, dann oeffnen: zwischen Anlegen und chmod soll die
# Datei nie mit weiteren Rechten dastehen, als sie am Ende haben soll.
fd = os.open(ziel, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f:
    f.write(zeile)
os.chmod(ziel, 0o644)
print("geschrieben: %s (Rechte 644, %d Runden)" % (ziel, RUNDEN))

klar = os.path.expanduser("~/.molbau-passwort")
if os.path.exists(klar):
    print("Hinweis: %s liegt noch da und wird vom CGI nicht mehr gebraucht."
          % klar)
