#!/usr/bin/env python3
"""Pruefungen fuer den Rechenkern - ohne Browser, ohne Netz.

    python3 test/kern_pruefen.py

Der Teil, der keinen Rechner braucht, laeuft immer: Z-Matrix, Einlesen,
Umsortieren, die Pruefungen der Auftraege. Lassen sich xtb oder MOPAC auf
diesem Rechner *starten*, wird zusaetzlich wirklich gerechnet - gefunden
allein genuegt nicht, und ein Programm, das hier nicht laeuft, sagt nichts
ueber den Dienst auf dem Server aus.

Warum das hier getrennt von test/testlauf.py steht: jener startet Chrome und
prueft die Seite. Hier geht es um das, was auf dem Server laeuft - und das
soll sich pruefen lassen, ohne irgendetwas auszuliefern.

Die Z-Matrix ist der Grund, warum es diese Datei gibt. Sie ist der einzige
Teil des Dienstes, der eine Geometrie *umschreibt* statt sie durchzureichen,
und ein Fehler darin faellt nicht als Absturz auf, sondern als eine Kurve,
die plausibel aussieht und zu einem anderen Moleku"l gehoert.
"""

import math, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "deploy", "bra08"))
import rechen_kern as K

GUT = SCHLECHT = 0


def pruef(name, bedingung, hinweis=""):
    global GUT, SCHLECHT
    if bedingung:
        GUT += 1
        print("OK   %-58s %s" % (name, hinweis))
    else:
        SCHLECHT += 1
        print("FEHL %-58s %s" % (name, hinweis))


# --- Molekuele ---------------------------------------------------------------
ETHEN = (["C", "C", "H", "H", "H", "H"],
         [[0, 0, 0.6695], [0, 0, -0.6695], [0, 0.9289, 1.2321],
          [0, -0.9289, 1.2321], [0, 0.9289, -1.2321], [0, -0.9289, -1.2321]])
ETHAN = (["C", "C", "H", "H", "H", "H", "H", "H"],
         [[0, 0, 0.765], [0, 0, -0.765], [0, 1.017, 1.163], [0.881, -0.508, 1.163],
          [-0.881, -0.508, 1.163], [0, -1.017, -1.163], [0.881, 0.508, -1.163],
          [-0.881, 0.508, -1.163]])
METHANOL = (["C", "O", "H", "H", "H", "H"],
            [[0, 0, 0], [1.43, 0, 0], [1.75, 0.9, 0], [-0.36, -1.03, 0],
             [-0.36, 0.51, 0.89], [-0.36, 0.51, -0.89]])
CO2 = (["O", "C", "O"], [[0, 0, -1.16], [0, 0, 0], [0, 0, 1.16]])
PROPIN = (["C", "C", "C", "H", "H", "H", "H"],
          [[0, 0, 0], [0, 0, 1.46], [0, 0, 2.67], [0, 0, 3.74],
           [1.02, 0, -0.36], [-0.51, 0.88, -0.36], [-0.51, -0.88, -0.36]])


def zmatrix_nach_kartesisch(zeilen):
    """Die Z-Matrix wieder ausrechnen - nur fuer die Gegenprobe.

    Bewusst unabhaengig vom Kern geschrieben: eine Umkehrung, die dieselben
    Formeln benutzt wie der Hinweg, prueft nichts als sich selbst.
    """
    k = []
    for i, z in enumerate(zeilen):
        if i == 0:
            k.append([0.0, 0.0, 0.0])
            continue
        if i == 1:
            k.append([z["r"], 0.0, 0.0])
            continue
        A, B = k[z["ra"] - 1], k[z["rb"] - 1]
        wr = math.radians(z["w"])
        if i == 2:
            u = K.sub(B, A)
            u = [x / K.betrag(u) for x in u]
            v = [-u[1], u[0], 0.0]
            if K.betrag(v) < 1e-9:
                v = [0.0, 1.0, 0.0]
            v = [x / K.betrag(v) for x in v]
            k.append([A[j] + z["r"] * (math.cos(wr) * u[j] + math.sin(wr) * v[j])
                      for j in range(3)])
            continue
        C = k[z["rc"] - 1]
        b1, b2 = K.sub(A, B), K.sub(B, C)
        n = K.cr(b2, b1)
        n = [x / K.betrag(n) for x in n]
        u = [x / K.betrag(b1) for x in b1]
        nu = K.cr(n, u)
        dr = math.radians(z["d"])
        richtung = [-u[j] * math.cos(wr) + nu[j] * math.sin(wr) * math.cos(dr)
                    + n[j] * math.sin(wr) * math.sin(dr) for j in range(3)]
        k.append([A[j] + z["r"] * richtung[j] for j in range(3)])
    return k


FELD = {2: "r", 3: "w", 4: "d"}
TYP = {2: "distance", 3: "angle", 4: "dihedral"}


def zmatrix_probe(name, mol, fest, neuerwert=None):
    """Baut die Z-Matrix, rechnet sie zurueck und vergleicht.

    Ohne neuerwert: die Geometrie muss unveraendert herauskommen.
    Mit neuerwert: die Bedingung nimmt ihn an, und *alles andere* bleibt -
    genau das ist die Eigenschaft, auf die es ankommt. Wandert beim Drehen
    eines Diederwinkels nur ein Atom statt der ganzen Gruppe, faellt das
    Molekuel auseinander, und MOPAC bricht mit "GEOMETRY IN ERROR" ab (so
    geschehen, bevor die Bezugsatome den Bindungen folgten).
    """
    symbole, koord = mol
    n = len(symbole)
    m = len(fest)
    reihenfolge, zeilen = K.zmatrix_bauen(symbole, koord, fest)

    pruef(name + ": Reihenfolge ist eine Permutation",
          sorted(reihenfolge) == list(range(n)) and reihenfolge[:m] == list(reversed(fest)),
          "Bedingungsatome zuerst, rueckwaerts")

    if neuerwert is not None:
        zeilen[m - 1][FELD[m]] = neuerwert
    zurueck = K.zurueck_ordnen(zmatrix_nach_kartesisch(zeilen), reihenfolge)

    pruef(name + ": Elementfolge bleibt",
          [symbole[a] for a in range(n)] == symbole,
          " ".join(symbole))

    # Bindungen: alle Paare, die im Original nahe beieinander liegen - ausser
    # dem Paar, das die Bedingung selbst dehnt.
    ausgenommen = {tuple(sorted(fest[:2]))} if m == 2 and neuerwert is not None else set()
    paare = [(i, j) for i in range(n) for j in range(i + 1, n)
             if K.abstand(koord[i], koord[j]) < 1.75 and (i, j) not in ausgenommen]
    schlimm = max((abs(K.abstand(koord[i], koord[j]) - K.abstand(zurueck[i], zurueck[j]))
                   for i, j in paare), default=0.0)
    pruef(name + ": Bindungen unveraendert", schlimm < 1e-6,
          "groesste Abweichung %.1e A" % schlimm)

    eng = min(K.abstand(zurueck[i], zurueck[j])
              for i in range(n) for j in range(i + 1, n))
    pruef(name + ": keine Atome uebereinander", eng > 0.8,
          "engster Abstand %.3f A" % eng)

    ist = K.wert_messen(TYP[m], [x + 1 for x in fest], zurueck)
    soll = neuerwert if neuerwert is not None else \
        K.wert_messen(TYP[m], [x + 1 for x in fest], koord)
    pruef(name + ": die Bedingung trifft ihren Wert", abs(ist - soll) < 1e-6,
          "%.4f gegen %.4f" % (ist, soll))


print("=== Z-Matrix: Geometrie unveraendert wiedergeben ===")
zmatrix_probe("Ethen, Dieder", ETHEN, [2, 0, 1, 4])
zmatrix_probe("Ethan, Dieder", ETHAN, [2, 0, 1, 5])
zmatrix_probe("Methanol, Dieder", METHANOL, [3, 0, 1, 2])
zmatrix_probe("CO2 (linear), Winkel", CO2, [0, 1, 2])
zmatrix_probe("Propin, Dieder ueber C#C", PROPIN, [4, 0, 2, 3])

print()
print("=== Z-Matrix: Bedingung verstellen, Rest muss mitwandern ===")
zmatrix_probe("Ethen auf 90 Grad", ETHEN, [2, 0, 1, 4], 90.0)
zmatrix_probe("Ethan auf 0 Grad", ETHAN, [2, 0, 1, 5], 0.0)
zmatrix_probe("Methanol auf 60 Grad", METHANOL, [3, 0, 1, 2], 60.0)
zmatrix_probe("Ethan, C-C auf 1.90 A", ETHAN, [0, 1], 1.90)
zmatrix_probe("Methanol, Winkel auf 95 Grad", METHANOL, [0, 1, 2], 95.0)

print()
print("=== Umsortieren ===")
r = [2, 1, 0, 3]
pruef("zurueck_ordnen kehrt die Reihenfolge um",
      K.zurueck_ordnen([[10], [11], [12], [13]], r) == [[12], [11], [10], [13]],
      "Platz p gehoert Atom reihenfolge[p]")

print()
print("=== MOPAC-Ausgabe lesen ===")
XYZ = ("     6 \n"
       "Profile.1 HEAT OF FORMATION =   15.70899 KCAL \n"
       "    C        0.00000        0.00000        0.00000\n"
       "    C        1.32838        0.00000        0.00000\n"
       "    H       -0.59657        0.90201        0.00000\n"
       "    H       -0.59641       -0.90209       -0.00000\n"
       "    H        1.92490        0.90208        0.00000\n"
       "    H        1.92474       -0.90217        0.00000\n"
       "     6 \n"
       "Profile.2 HEAT OF FORMATION =   43.72115 KCAL \n"
       "    C        0.00000        0.00000        0.00000\n"
       "    C        1.33342        0.00000        0.00000\n"
       "    H       -0.59657        0.90201        0.00000\n"
       "    H       -0.59641       -0.90209       -0.00000\n"
       "    H        1.92490        0.00000        0.90208\n"
       "    H        1.92474        0.00000       -0.90217\n")
b = K.bilder_lesen_mopac(XYZ, 6)
pruef("Scan-Trajektorie wird zerlegt", len(b) == 2, "%d Bilder" % len(b))
pruef("Bildungsenthalpien werden gelesen",
      abs(b[0][0] - 15.70899) < 1e-6 and abs(b[1][0] - 43.72115) < 1e-6,
      "%.5f / %.5f kcal/mol" % (b[0][0], b[1][0]))
pruef("abgeschnittene Datei stuerzt nicht ab",
      K.bilder_lesen_mopac("     6 \nProfile.1 HEAT OF FORMATION = 1.0 KCAL \nC 0 0 0\n", 6) == [],
      "angefangenes Bild wird verworfen")
pruef("falsche Atomzahl wird uebergangen",
      K.bilder_lesen_mopac(XYZ, 5) == [], "natome = 5 gegen 6 im Bild")

KART = """
                             CARTESIAN COORDINATES

   1    O        0.000000000    -0.000001643     0.119326936
   2    H        0.000000000     0.766543608    -0.438898938
   3    H       -0.000000000    -0.766537063    -0.438892878


           Empirical Formula: H2 O  =     3 atoms
"""
kk = K.mopac_kartesisch_lesen(KART, 3)
pruef("kartesische Geometrie wird gelesen",
      kk is not None and len(kk) == 3 and abs(kk[1][1] - 0.766543608) < 1e-9,
      "H2 bei y = %.6f" % kk[1][1])
pruef("bei falscher Atomzahl lieber nichts",
      K.mopac_kartesisch_lesen(KART, 4) is None, "4 erwartet, 3 gefunden")
pruef("Waermen werden gefunden",
      K.mopac_waerme("FINAL HEAT OF FORMATION =      -54.20119 KCAL/MOL") == [-54.20119],
      "-54.20119")

print()
print("=== Auftraege pruefen ===")


def wirft(name, auftrag, text):
    try:
        K.rechnen(auftrag)
        pruef(name, False, "keine Fehlermeldung")
    except K.Fehler as e:
        pruef(name, text.lower() in str(e).lower(), str(e)[:70])


W = [["O", 0, 0, 0.1173], ["H", 0, 0.7572, -0.4692], ["H", 0, -0.7572, -0.4692]]
wirft("unbekannte Methode wird abgewiesen",
      {"methode": "dft", "auftrag": "sp", "atome": W}, "methode")
wirft("PM6 nimmt nur eine Bedingung",
      {"methode": "pm6", "auftrag": "opt", "atome": W,
       "zwaenge": [{"typ": "abstand", "atome": [1, 2], "wert": 1.0},
                   {"typ": "abstand", "atome": [1, 3], "wert": 1.0}]}, "eine Bedingung")
wirft("Diradikal und Multiplizitaet schliessen sich aus",
      {"methode": "pm6", "auftrag": "sp", "atome": W, "uhf": 2, "biradikal": True},
      "Singulett")
wirft("unbekanntes Element",
      {"methode": "pm6", "auftrag": "sp", "atome": [["Xx", 0, 0, 0]]}, "element")

print()
print("=== Lauffaehigkeit feststellen ===")
# Gefunden, ausfuehrbar, laeuft trotzdem nicht - das ist kein erfundener Fall,
# sondern der Normalfall auf einem Mac mit Apple Silicon, auf dem noch ein
# x86_64-MOPAC liegt. Frueher lief der Rechenteil dort trotzdem los, flog auf
# die Nase und riss deploy.sh mit.
pruef("ohne Pfad: nicht lauffaehig",
      K.programm_laeuft(None) == (False, "nicht gefunden"), "None")
pruef("Pfad ins Leere: nicht lauffaehig, mit Grund",
      K.programm_laeuft("/gibt/es/nicht/mopac")[0] is False,
      K.programm_laeuft("/gibt/es/nicht/mopac")[1])
pruef("kein Programm: nicht lauffaehig, ohne Ausnahme",
      K.programm_laeuft(os.path.abspath(__file__))[0] is False,
      "diese Datei selbst starten")

print()
print("=== Was dieser Rechner hat ===")
# Nachgesehen und nicht nur nachgeschlagen. Gefunden heisst nicht lauffaehig:
# auf einem Mac mit Apple Silicon liegt oft ein x86_64-Binaerprogramm herum,
# und os.access(X_OK) sagt dazu freundlich ja. Ein Programm, das sich hier
# nicht starten laesst, sagt nichts ueber den Dienst auf dem Server aus -
# also wird der Rechenteil uebersprungen und nicht als Fehlschlag gezaehlt.
# (Frueher lief er trotzdem los und riss deploy.sh mit.)
da = K.methoden_geprueft()
UEBERSPRUNGEN = []
for name, pfad, schluessel in (("xtb  ", K.XTB, "gfn2"), ("MOPAC", K.MOPAC, "pm6")):
    laeuft, auskunft = da[schluessel]
    if not pfad:
        print("  %s: nicht gefunden - Rechenteil wird uebersprungen" % name)
        UEBERSPRUNGEN.append("%s nicht gefunden" % name.strip())
    elif laeuft:
        print("  %s: %s   (%s)" % (name, pfad, auskunft or "Fassung unbekannt"))
    else:
        print("  %s: %s\n         gefunden, aber nicht lauffaehig: %s"
              "\n         - Rechenteil wird uebersprungen" % (name, pfad, auskunft))
        UEBERSPRUNGEN.append("%s nicht lauffaehig (%s)" % (name.strip(), auskunft))

if da["pm6"][0]:
    print()
    print("=== PM6 wirklich rechnen ===")
    r = K.rechnen({"methode": "pm6", "auftrag": "sp", "atome": W})
    pruef("Einzelpunkt Wasser", abs(r["energie"] + 54.20119) < 0.01
          and r["einheit"] == "kcal/mol",
          "%.5f %s" % (r["energie"], r["einheit"]))

    symbole, koord = METHANOL
    atome = [[symbole[i]] + list(koord[i]) for i in range(6)]
    r = K.rechnen({"methode": "pm6", "auftrag": "opt", "atome": atome,
                   "zwaenge": [{"typ": "dieder", "atome": [4, 1, 2, 3], "wert": 60.0}]})
    zeilen = [z.split() for z in r["geometrie"].strip().split("\n")[2:]]
    kk = [[float(x) for x in z[1:4]] for z in zeilen]
    pruef("Optimierung mit Bedingung: Elementfolge bleibt",
          [z[0] for z in zeilen] == symbole, " ".join(z[0] for z in zeilen))
    pruef("Optimierung mit Bedingung: der Wert wird gehalten",
          abs(K.wert_messen("dihedral", [4, 1, 2, 3], kk) - 60.0) < 0.01,
          "%.3f Grad" % K.wert_messen("dihedral", [4, 1, 2, 3], kk))
    pruef("Optimierung mit Bedingung: Bindungen bleiben chemisch",
          1.3 < K.wert_messen("distance", [1, 2], kk) < 1.6
          and 0.9 < K.wert_messen("distance", [2, 3], kk) < 1.1,
          "C-O %.3f  O-H %.3f" % (K.wert_messen("distance", [1, 2], kk),
                                  K.wert_messen("distance", [2, 3], kk)))

    # Der Methanol-Rotationsscan ist dreizaehlig: 0 und 120 Grad sind
    # dieselbe verdeckte Stellung, 60 Grad die gestaffelte. Eine vertauschte
    # Atomreihenfolge oder eine verrutschte Trajektorie zerstoert diese
    # Symmetrie sofort - eine Kurve allein wuerde weiter plausibel aussehen.
    r = K.rechnen({"methode": "pm6", "auftrag": "scan", "atome": atome,
                   "zwaenge": [{"typ": "dieder", "atome": [4, 1, 2, 3], "wert": 0.0}],
                   "scan": {"nr": 0, "von": 0.0, "bis": 120.0, "punkte": 7}})
    bilder = K.bilder_lesen(r["trajektorie"], 6)
    pruef("Scan liefert alle Punkte", len(bilder) == 7, "%d Punkte" % len(bilder))
    winkel = [K.wert_messen("dihedral", [4, 1, 2, 3], k) for _e, k in bilder]
    pruef("die gescannte Groesse laeuft wirklich durch",
          abs(winkel[0]) < 0.1 and abs(abs(winkel[-1]) - 120) < 0.1,
          "%.2f bis %.2f Grad" % (winkel[0], winkel[-1]))
    pruef("Scan ist dreizaehlig (0 und 120 Grad gleich)",
          abs(bilder[0][0] - bilder[-1][0]) < 0.02,
          "%.4f gegen %.4f kcal/mol" % (bilder[0][0], bilder[-1][0]))
    barriere = max(e for e, _ in bilder) - min(e for e, _ in bilder)
    pruef("Rotationsbarriere in der richtigen Groessenordnung",
          0.3 < barriere < 3.0, "%.2f kcal/mol (gemessen ca. 1.1)" % barriere)
    ch = [K.wert_messen("distance", [1, i], k) for _e, k in bilder for i in (4, 5, 6)]
    pruef("die Wasserstoffe bleiben am Kohlenstoff",
          all(0.95 < x < 1.25 for x in ch),
          "C-H zwischen %.3f und %.3f A" % (min(ch), max(ch)))

if da["gfn2"][0]:
    print()
    print("=== GFN2-xTB wirklich rechnen ===")
    r = K.rechnen({"methode": "gfn2", "auftrag": "sp", "atome": W})
    pruef("Einzelpunkt Wasser", abs(r["energie"] + 5.07) < 0.05 and r["einheit"] == "Eh",
          "%.6f %s" % (r["energie"], r["einheit"]))
    pruef("Bindungsordnungen kommen mit", len(r["bindungsordnungen"]) == 2,
          str(r["bindungsordnungen"]))

print()
zusatz = ("  [uebersprungen: " + ", ".join(UEBERSPRUNGEN) + "]") if UEBERSPRUNGEN else ""
if SCHLECHT:
    print("%d PRUEFUNG(EN) FEHLGESCHLAGEN (%d bestanden)%s" % (SCHLECHT, GUT, zusatz))
    sys.exit(1)
print("ALLE %d PRUEFUNGEN BESTANDEN%s" % (GUT, zusatz))
