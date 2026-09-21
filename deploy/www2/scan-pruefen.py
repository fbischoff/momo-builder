#!/usr/bin/env python3
"""Einen Ethen-Diederscan Bild fuer Bild vermessen.

Zwei Betriebsarten, und sie beantworten verschiedene Fragen:

    python3 scan-pruefen.py                 # auf www2: frischen Scan rechnen
    python3 scan-pruefen.py scan.xyz        # ein vorhandenes Mehrbild-XYZ ansehen

Ohne Argument ruft es xtb genau so auf, wie der Dienst es tut - gleiche
Schalter, gleiche Umgebung, gleiche Eingabedateien. Damit trennt sich "xtb
rechnet hier Unsinn" von "der Dienst setzt die Antwort falsch zusammen":
faellt der Scan schon hier auseinander, liegt es nicht am Code drumherum.

Mit einem Dateinamen wertet es ein Mehrbild-XYZ aus - etwa das, was der
Baukasten nach einem Scan als Trajektorie herausschreibt. Das ist der Weg,
das *tatsaechliche* Ergebnis eines Laufs anzusehen statt eines nachgestellten.

Gezeigt wird zu jedem Bild die gescannte Torsion, die C=C-Bindung und alle
vier C-H-Abstaende. Wandern Wasserstoffe "zufaellig umher", faellt das als
C-H-Abstand ausserhalb von 0.95 bis 1.25 A auf, und eine vertauschte
Atomreihenfolge faellt als abweichende Elementfolge auf. Beides sieht man an
einer Kurve nicht - die bleibt glatt, waehrend die Struktur Unsinn ist.

Die Einleseschleife ist Zeile fuer Zeile dieselbe wie in rechen_kern.py und in
der Seite. Absicht: haette sie einen Versatz, muesste er sich hier zeigen.
"""
import math, os, re, subprocess, sys, tempfile

XTB     = os.path.expanduser("~/xtb/bin/xtb")
XTBPATH = os.path.expanduser("~/xtb/share/xtb")

ETHEN = """6

C    0.0000000000    0.0000000000    0.6695000000
C    0.0000000000    0.0000000000   -0.6695000000
H    0.0000000000    0.9289000000    1.2321000000
H    0.0000000000   -0.9289000000    1.2321000000
H    0.0000000000    0.9289000000   -1.2321000000
H    0.0000000000   -0.9289000000   -1.2321000000
"""
EINGABE = """$constrain
  force constant=5.000
  dihedral: 3,1,2,5, 0.000000
$end
$scan
  1: 0.000000, 90.000000, 10
$end
"""

def sub(a, b): return [a[i] - b[i] for i in range(3)]
def dot(a, b): return sum(a[i] * b[i] for i in range(3))
def cross(a, b): return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
def abstand(a, b): return math.sqrt(dot(sub(a, b), sub(a, b)))

def dieder(p):
    b1, b2, b3 = sub(p[1], p[0]), sub(p[2], p[1]), sub(p[3], p[2])
    n1, n2 = cross(b1, b2), cross(b2, b3)
    nb = math.sqrt(dot(b2, b2))
    return math.degrees(math.atan2(dot(cross(n1, n2), [x / nb for x in b2]), dot(n1, n2)))

def bilder_lesen(text):
    """Genau die Schleife aus rechen_kern.bilder_lesen."""
    z = text.split("\n")
    raus, i = [], 0
    while i < len(z):
        if not z[i].strip().isdigit():
            i += 1
            continue
        n = int(z[i].strip())
        m = re.search(r"energy:\s*(-?\d+\.\d+)", z[i + 1] or "")
        sym, koord = [], []
        for a in range(n):
            t = (z[i + 2 + a] or "").split()
            if len(t) < 4:
                break
            sym.append(t[0])
            koord.append([float(t[1]), float(t[2]), float(t[3])])
        if len(koord) == n:
            raus.append((float(m.group(1)) if m else float("nan"), sym, koord))
        i += 2 + n
    return raus

def auswerten(text, woher):
    bilder = bilder_lesen(text)
    print("%s: %d Bilder" % (woher, len(bilder)))
    if not bilder:
        print("  (keins gefunden)"); return
    print("  %-3s %14s %8s %7s   %s" % ("Nr", "Energie/Eh", "Torsion", "C=C", "C-H (4 Stueck)"))
    for nr, (e, sym, k) in enumerate(bilder, 1):
        reihe = "".join(sym)
        tors = dieder([k[2], k[0], k[1], k[4]])
        ch = [abstand(k[0], k[2]), abstand(k[0], k[3]),
              abstand(k[1], k[4]), abstand(k[1], k[5])]
        warn = "" if all(0.95 < d < 1.25 for d in ch) else "   <-- C-H aus dem Rahmen!"
        if reihe != "CCHHHH":
            warn += "   <-- Reihenfolge: " + reihe
        print("  %-3d %14.8f %8.2f %7.4f   %s%s"
              % (nr, e, tors, abstand(k[0], k[1]),
                 " ".join("%.4f" % d for d in ch), warn))

if len(sys.argv) > 1:                      # vorhandenes Mehrbild-XYZ ansehen
    auswerten(open(sys.argv[1]).read(), sys.argv[1]); raise SystemExit

if not os.access(XTB, os.X_OK):
    raise SystemExit("Kein ausfuehrbares xtb unter %s - erst "
                     "deploy/www2/xtb-installieren.sh laufen lassen." % XTB)

d = tempfile.mkdtemp(prefix="scanpruef-")
open(os.path.join(d, "m.xyz"), "w").write(ETHEN)
open(os.path.join(d, "in.inp"), "w").write(EINGABE)
befehl = [XTB, "m.xyz", "--opt", "--input", "in.inp",
          "--gfn", "2", "--chrg", "0", "--uhf", "0"]
print("Aufruf: " + " ".join(befehl))
print("cwd:    " + d)
lauf = subprocess.run(befehl, cwd=d, capture_output=True, text=True, timeout=300,
                      env=dict(os.environ, XTBPATH=XTBPATH, OMP_NUM_THREADS="1",
                               MKL_NUM_THREADS="1", OMP_STACKSIZE="256M",
                               HOME=d, XDG_CONFIG_HOME=d))
print("Rueckgabewert: %d\n" % lauf.returncode)
log = os.path.join(d, "xtbscan.log")
if not os.path.exists(log):
    print("KEIN xtbscan.log. Letzte Zeilen der Ausgabe:")
    print("\n".join(lauf.stdout.splitlines()[-25:])); raise SystemExit(1)
auswerten(open(log).read(), "xtbscan.log")
print("\nProtokoll liegt in %s" % log)
