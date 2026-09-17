#!/usr/bin/env python3
"""Fuehrt die Pruefungen aus test/pruefungen.js gegen index.html aus.

Warum ein echter Browser statt node: der Baukasten haengt an three.js und am
DOM. Ein Test gegen nachgebaute Attrappen wuerde genau die Fehler nicht finden,
die im Browser auftreten. Chrome laeuft hier ohne Fenster.

    python3 test/testlauf.py

Rueckgabewert 0, wenn alle Pruefungen bestehen.
"""
import json, os, re, subprocess, sys, tempfile

HIER    = os.path.dirname(os.path.abspath(__file__))
PROJEKT = os.path.dirname(HIER)
CHROME  = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

# Echte XYZ-Dateien aus der Lehre. Fehlt eine, wird der betreffende Fall
# uebersprungen statt den ganzen Lauf abzubrechen.
XYZ_QUELLEN = {
    "h2o_dimer": "~/lehre/schuelertag/h2o_dimer.xyz",
    "s1":        "~/lehre/momo/lecture/global_minimum/s1.xyz",
    "ethan":     "~/lehre/khe/ITNW-WS.0910/Computerchemie_Pankewitz/Vorlesung/Teil2/figures/ethan.xyz",
    "final":     "~/lehre/schuelertag/titelbild/final.xyz",
}


def dateien_sammeln():
    raus, fehlend = {}, []
    for name, pfad in XYZ_QUELLEN.items():
        p = os.path.expanduser(pfad)
        if os.path.exists(p):
            raus[name] = open(p, errors="replace").read()
        else:
            fehlend.append(pfad)
    return raus, fehlend


def main():
    if not os.path.exists(CHROME):
        print("Chrome nicht gefunden:", CHROME)
        return 2

    dateien, fehlend = dateien_sammeln()
    for p in fehlend:
        print("uebersprungen, Datei fehlt:", p)

    pruefungen = open(os.path.join(HIER, "pruefungen.js")).read()
    seite = open(os.path.join(PROJEKT, "index.html")).read()
    block = ("\n<script>\n(function () {\nvar DATEIEN = "
             + json.dumps(dateien) + ";\n" + pruefungen + "\n</script>\n")
    seite = seite.replace("</body>", block + "\n</body>")

    # Die Testseite muss neben vendor/three.min.js liegen, damit das relative
    # <script src> greift - also ins Projektverzeichnis, nicht nach /tmp.
    # Der Name traegt die Prozessnummer: zwei gleichzeitige Laeufe loeschten
    # sich sonst gegenseitig die Datei unter den Fuessen weg.
    ziel = os.path.join(PROJEKT, "_testlauf-%d.html" % os.getpid())
    open(ziel, "w").write(seite)
    try:
        roh = subprocess.run(
            [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox",
             "--enable-unsafe-swiftshader", "--virtual-time-budget=15000",
             "--allow-file-access-from-files", "--dump-dom", "file://" + ziel],
            capture_output=True, text=True, timeout=180).stdout
    except subprocess.TimeoutExpired:
        print("Chrome hat nicht geantwortet (180 s).")
        print("Meist laufen noch Chrome-Prozesse aus einem abgebrochenen Lauf:")
        print("    pkill -f 'Google Chrome'")
        return 2
    finally:
        if os.path.exists(ziel):
            os.remove(ziel)

    m = re.search(r'<pre id="testergebnis">(.*?)</pre>', roh, re.S)
    if not m:
        print("Kein Ergebnis - die Seite hat einen Fehler geworfen.")
        return 2
    text = m.group(1).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    print(text)
    schlecht = text.count("FEHL")
    print(("ALLE PRUEFUNGEN BESTANDEN" if not schlecht
           else "%d PRUEFUNG(EN) FEHLGESCHLAGEN" % schlecht))
    return 1 if schlecht else 0


if __name__ == "__main__":
    sys.exit(main())
