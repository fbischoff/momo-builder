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

import math, os, re, sys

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
print("=== Z-Matrix: Partnerdieder im Gleichschritt ===")
# Ethen: H3-C1-C2-H5 gescannt, H4-C1-C2-H6 laeuft mit (0-basiert 2,0,1,4 und
# 3,0,1,5). Beide Eintraege auf 90 Grad - die Rueckrechnung muss beide Dieder
# treffen und die CH2-Gruppen dabei planar lassen.
reihenfolge, zeilen = K.zmatrix_bauen(ETHEN[0], ETHEN[1], [2, 0, 1, 4], (3, 5))
pruef("Partner steht gleich hinter der Bedingung", reihenfolge[:6] == [4, 1, 0, 2, 3, 5],
      str(reihenfolge))
pruef("Partner n bezieht sich auf k, j, m",
      (zeilen[5]["ra"], zeilen[5]["rb"], zeilen[5]["rc"]) == (2, 3, 5),
      str((zeilen[5]["ra"], zeilen[5]["rb"], zeilen[5]["rc"])))
zeilen[3]["d"] = zeilen[5]["d"] = 90.0
k = K.zurueck_ordnen(zmatrix_nach_kartesisch(zeilen), reihenfolge)
d1 = K.wert_messen("dihedral", [3, 1, 2, 5], k)
d2 = K.wert_messen("dihedral", [4, 1, 2, 6], k)
pruef("beide Dieder auf 90 Grad", abs(d1 - 90) < 1e-6 and abs(d2 - 90) < 1e-6,
      "%.4f / %.4f" % (d1, d2))
summe = sum(K.winkel(k[a], k[0], k[b]) for a, b in ((1, 2), (1, 3), (2, 3)))
pruef("die CH2-Gruppe dreht sich als Ganzes (bleibt planar)", abs(summe - 360) < 1e-6,
      "Winkelsumme %.4f" % summe)
e = K.mopac_eingabe("PM6", "t", zeilen, lambda p, f: 1, [(4, 3, 6)])
pruef("SYMMETRY-Block hinter der Geometrie", e.rstrip().endswith(" 4 3 6"),
      repr(e.rstrip()[-12:]))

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
print("=== Schwingungen lesen ===")
# Echte Ausgaben, gekuerzt: xtb 6.6.1 --hess und MOPAC 23.2.5 FORCE AUX, beide
# am Wasser. Die MOPAC-Geometrie ist das PM6-Minimum, die xtb-Geometrie die
# UFF-Geometrie aus beispiele/wasser.xyz.
G98 = """ Harmonic frequencies (cm**-1), IR intensities (km*mol-1),
                      1                      2                      3
                        a                      a                      a
 Frequencies --  1620.3240              3234.1260              3237.0092
 Red. masses --     2.1337                 1.5662                 2.0964
 IR Inten    --   121.6110                 4.0063                13.5415
 Atom AN      X      Y      Z        X      Y      Z        X      Y      Z
   1   8     0.00  -0.01   0.27     0.03  -0.00   0.19    -0.27   0.00   0.02
   2   1     0.40   0.01  -0.55    -0.64   0.01  -0.42     0.47  -0.01   0.37
   3   1    -0.41   0.01  -0.54     0.51   0.00  -0.34     0.60   0.01  -0.46
"""
s = K.g98_lesen(G98, ["O", "H", "H"])
pruef("g98.out: drei Schwingungen", [x["freq"] for x in s] == [1620.32, 3234.13, 3237.01],
      str([x["freq"] for x in s]))
pruef("g98.out: IR-Intensitaeten", [x["ir"] for x in s] == [121.611, 4.0063, 13.5415])
# Die Biegeschwingung muss den Impuls erhalten: m_O dz_O + 2 m_H dz_H = 0.
# Mit den massengewichteten Zahlen aus der Datei waere das 16*0.27 - 2*0.55.
b = s[0]["mode"]
impuls = 15.999 * b[0][2] + 1.008 * (b[1][2] + b[2][2])
pruef("g98.out: kartesisch nach Entgewichten (Impuls erhalten)",
      abs(impuls) < 0.05 * 15.999 * abs(b[0][2]), "Impuls %.4f" % impuls)
pruef("g98.out: groesste Auslenkung auf 1 normiert",
      abs(max(K.betrag(d) for d in b) - 1) < 1e-3)
pruef("g98.out: abgeschnitten heisst verworfen",
      K.g98_lesen(G98.rsplit("\n", 2)[0], ["O", "H", "H"]) == [])

AUX = """ HEAT_OF_FORMATION:KCAL/MOL=-0.543065D+02
 GRADIENT_NORM:KCAL/MOL/ANGSTROM=+0.508095D-02
 DIP_VEC:DEBYE[3]= +0.12217D+01 +0.16684D+01 -0.14861D-06
 ATOM_CHARGES[03]=
 -0.61878 +0.30939 +0.30939
 ORIENTATION_ATOM_X:ANGSTROMS[09]=
   -0.0371   -0.0506    0.0000
    0.9118   -0.0506    0.0000
   -0.3235    0.8540   -0.0000
 ISOTOPIC_MASSES[03]=
  15.9994   1.0079   1.0079
 ZERO_POINT_ENERGY:KCAL/MOL=     9.255448
 VIB._FREQ:CM(-1)[09]=
  1334.58  2526.40  2613.30     0.74     0.55     0.02   -28.21   -27.27    38.04
 NORMAL_MODES[081]=
  -0.1900  -0.2594   0.0000   0.2211   0.6320  -0.0000   0.5357   0.4016  -0.0000  -0.2221
   0.1627  -0.0000   0.6798  -0.0000  -0.0000   0.2052  -0.6481   0.0000  -0.0545  -0.0744
   0.0000   0.6570  -0.2533   0.0000  -0.4398   0.5498  -0.0000   0.9424   0.0000   0.0000
   0.2365  -0.0000   0.0000   0.2365   0.0000  -0.0000   0.0000   0.9424  -0.0000   0.0000
   0.2365  -0.0000  -0.0000   0.2365   0.0000  -0.0000   0.0000   0.9424  -0.0000  -0.0000
   0.2365   0.0000   0.0000   0.2365   0.0000  -0.0000  -0.3345   0.0000   0.0000   0.6664
  -0.0000   0.0000   0.6664   0.0000  -0.0000  -0.0000   0.0000   0.0000  -0.7071  -0.0000
   0.0000   0.7071   0.1533  -0.1122   0.0000   0.0385   0.6932   0.0000  -0.6492  -0.2460
  -0.0000
 VIB._T_DIP:ELECTRONS[09]=
    0.744    1.303    0.404    0.000    0.000    0.000    1.463    0.000    0.800
"""
WPM6 = [[-0.002682399, 0.004588581, -0.000783425],
        [0.766570776, -0.009241494, 0.554518973],
        [-0.764471449, -0.002369287, 0.564843028]]
aux = K.aux_lesen(AUX)
pruef("AUX: Fortran-Zahlen", abs(aux["HEAT_OF_FORMATION"][0] + 54.3065) < 1e-9)
s, R = K.mopac_schwingungen(aux, WPM6)
pruef("AUX: Starrkoerperbewegungen heraus, Schwingungen bleiben",
      [x["freq"] for x in s] == [1334.58, 2526.4, 2613.3], str([x["freq"] for x in s]))
# Die Rotation bei -28 cm-1 hat den groessten Uebergangsdipol (1.463). Bliebe
# sie drin oder flosse sie in die Normierung ein, staende 100 bei ihr.
pruef("AUX: staerkste Bande ist die asymmetrische Streckschwingung",
      [x["ir"] for x in s].index(100.0) == 1, str([x["ir"] for x in s]))
lage = [aux["ORIENTATION_ATOM_X"][3*i:3*i + 3] for i in range(3)]
c = [sum(p[k] for p in lage) / 3 for k in range(3)]
cw = [sum(p[k] for p in WPM6) / 3 for k in range(3)]
fehler = max(K.abstand([a + b for a, b in zip(K.drehen(R, K.sub(lage[i], c)), cw)], WPM6[i])
             for i in range(3))
pruef("AUX: Drehung zurueck ins System der Seite", fehler < 2e-3, "%.1e A" % fehler)
b = s[0]["mode"]
pruef("AUX: Biegung steht in der Molekuelebene der Seite",
      abs(b[0][0]) < 0.01 and abs(b[1][2]) > 0.9, str(b))
impuls = [15.999 * b[0][k] + 1.008 * (b[1][k] + b[2][k]) for k in range(3)]
pruef("AUX: kartesisch nach Entgewichten (Impuls erhalten)",
      max(abs(x) for x in impuls) < 0.02, str([round(x, 4) for x in impuls]))

print()
print("=== Optimierungsverlauf lesen ===")
# Gekuerzt aus einer echten MOPAC-AUX-Datei (Wasser, zwei Zyklen). Jeder
# Zyklus bringt dieselben Schluessel noch einmal - aux_lesen allein behielte
# nur den letzten.
VAUX = """ HEAT_OF_FORM_UPDATED:KCAL/MOL=-0.555959788138D+02
 GRADIENT_NORM_UPDATED:KCAL/MOL/ANG=+0.495731401173D+02
 ATOM_X_UPDATED:ANGSTROMS[09]=
    0.000000    0.000000    0.117300
    0.000000    0.757200   -0.469200
    0.000000   -0.757200   -0.469200
 GRADIENTS_UPDATED:KCAL/MOL/ANGSTROM[09]=
   1.0  2.0  3.0  4.0  5.0  6.0  7.0  8.0  9.0
 HEAT_OF_FORM_UPDATED:KCAL/MOL=-0.563266411763D+02
 GRADIENT_NORM_UPDATED:KCAL/MOL/ANG=+0.297957531460D+02
 ATOM_X_UPDATED:ANGSTROMS[09]=
    0.000000    0.000000    0.119000
    0.000000    0.760000   -0.470000
    0.000000   -0.760000   -0.470000
 HEAT_OF_FORMATION:KCAL/MOL=-0.563266411763D+02
"""
v = K.aux_verlauf(VAUX, 3)
pruef("AUX-Verlauf: beide Zyklen, in Reihenfolge",
      len(v) == 2 and abs(v[0][0] + 55.5959788138) < 1e-9 and abs(v[1][0] + 56.3266411763) < 1e-9,
      str([round(x[0], 4) for x in v]))
pruef("AUX-Verlauf: Gradientennorm und Koordinaten je Zyklus",
      abs(v[1][1] - 29.7957531460) < 1e-9 and v[1][2][1] == [0.0, 0.76, -0.47])
pruef("AUX-Verlauf: abgeschnittener Zyklus faellt heraus",
      len(K.aux_verlauf(VAUX.rsplit("    0.000000   -0.760000", 1)[0], 3)) == 1)
lang = [(float(i), 0.1, [[0.0, 0.0, float(i)]]) for i in range(500)]
gepackt = K.verlauf_packen(lang)
pruef("Verlauf wird auf MAX_VERLAUF ausgeduennt, Anfang und Ende bleiben",
      len(gepackt) == K.MAX_VERLAUF and gepackt[0]["schritt"] == 1 and gepackt[-1]["schritt"] == 500,
      "%d von 500, Schritte %d bis %d" % (len(gepackt), gepackt[0]["schritt"], gepackt[-1]["schritt"]))
gepackt = K.verlauf_packen([(1.0, None, [[1, 2, 3], [4, 5, 6]])], [1, 0])
pruef("Verlauf aus der Z-Matrix wird zurueckgeordnet", gepackt[0]["koord"] == [4, 5, 6, 1, 2, 3])

print()
print("=== Dipol, Ladungen, <S**2> lesen ===")
DIP = """molecular dipole:
                 x           y           z       tot (Debye)
 q only:        0.004      -0.012       0.638
   full:        0.006      -0.017       0.900       2.287
"""
d = K.xtb_dipol(DIP)
pruef("xtb: der volle Dipol, nicht nur der Punktladungsanteil",
      d and d[3] == 2.287 and abs(d[2] - 2.288) < 0.002, str(d))
pruef("xtb: Komponenten in Debye wie der Betrag",
      abs(K.betrag(d[:3]) - d[3]) < 0.01, "|(x,y,z)| = %.3f" % K.betrag(d[:3]))
MOUT = """              NET ATOMIC CHARGES AND DIPOLE CONTRIBUTIONS

  ATOM NO.   TYPE          CHARGE      No. of ELECS.   s-Pop       p-Pop
    1          O          -0.697321        6.6973     1.79575     4.90157
    2          H           0.348717        0.6513     0.65128
    3          H           0.348604        0.6514     0.65140
 DIPOLE           X         Y         Z       TOTAL
 POINT-CHG.     0.014    -0.038     2.030     2.030
 HYBRID         0.002    -0.007     0.373     0.373
 SUM            0.016    -0.045     2.403     2.403
          (S**2)                   =   0.998951
"""
pruef("MOPAC: Ladungen", K.mopac_ladungen(MOUT, 3) == [-0.6973, 0.3487, 0.3486],
      str(K.mopac_ladungen(MOUT, 3)))
pruef("MOPAC: falsche Atomzahl gibt nichts", K.mopac_ladungen(MOUT, 4) is None)
pruef("MOPAC: Dipol aus der SUM-Zeile", K.mopac_dipol(MOUT) == [0.016, -0.045, 2.403, 2.403])
pruef("MOPAC: <S**2>", K.mopac_s2(MOUT) == 0.998951)
pruef("MOPAC: UHF-Singulett ist UHF ohne Multiplizitaet",
      K.mopac_kopf(0, 1, uhf_singulett=True) == "PM6 PRECISE UHF")
pruef("MOPAC: Loesungsmittel als EPS",
      K.mopac_kopf(0, 1, eps=78.36) == "PM6 PRECISE EPS=78.36")
pruef("gestreckt: CO2 ja, Wasser nein",
      K.gestreckt(CO2[1]) and not K.gestreckt(WPM6))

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
wirft("UHF-Singulett und Multiplizitaet schliessen sich aus",
      {"methode": "pm6", "auftrag": "sp", "atome": W, "uhf": 2, "uhf_singulett": True},
      "Singulett")
wirft("unbekanntes Element",
      {"methode": "pm6", "auftrag": "sp", "atome": [["Xx", 0, 0, 0]]}, "element")
wirft("unbekanntes Loesungsmittel",
      {"methode": "pm6", "auftrag": "sp", "atome": W, "loesungsmittel": "water; rm"},
      "Loesungsmittel")
# GFN2-xTB ist abgeschaltet - und zwar im Dienst, nicht nur in der Seite: wer
# den Auftrag von Hand schickt, bekommt es auch nicht.
pruef("GFN2-xTB ist in der Voreinstellung abgeschaltet",
      K.METHODEN_AN == ["pm6"] and K.methoden_geprueft()["gfn2"] == (False, "auf diesem Dienst abgeschaltet")
      and not K.methoden()["gfn2"], str(K.METHODEN_AN))
wirft("ein GFN2-Auftrag wird abgewiesen",
      {"methode": "gfn2", "auftrag": "sp", "atome": W}, "abgeschaltet")
pruef("Fehlermeldungen verweisen nicht auf das abgeschaltete xtb",
      "xTB" not in K.mit_xtb("PM6 kann das nicht."))
K.METHODEN_AN = ["gfn2", "pm6"]
wirft("UHF-Singulett nur mit PM6",
      {"methode": "gfn2", "auftrag": "sp", "atome": W, "uhf_singulett": True}, "PM6")
K.METHODEN_AN = ["pm6"]
wirft("Frequenzen: ein Atom schwingt nicht",
      {"methode": "pm6", "auftrag": "freq", "atome": [["Ne", 0, 0, 0]]}, "einzelnes")
wirft("Frequenzen: Atomgrenze",
      {"methode": "pm6", "auftrag": "freq",
       "atome": [["H", 0, 0, 0.8 * i] for i in range(K.MAX_ATOME_FREQ + 1)]}, "hoechstens")
E6 = [["C", 0, 0, 0.6695], ["C", 0, 0, -0.6695], ["H", 0, 0.9289, 1.2321],
      ["H", 0, -0.9289, 1.2321], ["H", 0, 0.9289, -1.2321], ["H", 0, -0.9289, -1.2321]]


def ethen_scan(methode, partner, **zusatz):
    a = {"methode": methode, "auftrag": "scan", "atome": E6,
         "zwaenge": [{"typ": "dieder", "atome": [3, 1, 2, 5], "wert": 0.0}, partner],
         "scan": {"nr": 0, "von": 0.0, "bis": 180.0, "punkte": 19, "gleichschritt": [1]}}
    a.update(zusatz)
    return a


wirft("Gleichschritt nur um dieselbe Bindung",
      ethen_scan("pm6", {"typ": "dieder", "atome": [4, 1, 3, 2], "wert": 0.0}), "dieselbe Bindung")
wirft("Gleichschritt braucht andere Endatome",
      ethen_scan("pm6", {"typ": "dieder", "atome": [3, 1, 2, 6], "wert": 0.0}), "andere Endatome")
wirft("Gleichschritt nur fuer Diederwinkel",
      ethen_scan("pm6", {"typ": "abstand", "atome": [1, 2], "wert": 1.3}), "Diederwinkel")
pruef("jeder Loesungsmittelname ist ein einfaches Wort",
      all(re.match(r"^[a-z0-9]+$", v[0]) for v in K.LOESUNGSMITTEL.values()),
      "geht als Argument an xtb")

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
# Abgeschaltet heisst nicht entfernt: der xtb-Weg bleibt im Kern und wird
# weiter geprueft, damit MOLBAU_METHODEN=gfn2,pm6 ihn ohne Ueberraschung
# zurueckholt.
K.METHODEN_AN = ["gfn2", "pm6"]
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

BEISPIELE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "beispiele")


def beispiel(name):
    z = [l.split() for l in open(os.path.join(BEISPIELE, name + ".xyz")).read().strip().split("\n")[2:]]
    return [[t[0]] + [float(x) for x in t[1:4]] for t in z]


def stationaer_probe(methode):
    """Optimieren und Frequenzrechnen muessen sich einig sein.

    Was der Optimierer als konvergiert abgibt, darf die Frequenzrechnung
    nicht als "kein stationaerer Punkt" bemaengeln - und die unoptimierte
    Kraftfeldgeometrie muss sie bemaengeln, sonst prueft sie nichts.
    """
    for name in ("wasser", "methan", "ethanol", "benzol"):
        roh = beispiel(name)
        o = K.rechnen({"methode": methode, "auftrag": "opt", "atome": roh})
        geo = [[z.split()[0]] + [float(x) for x in z.split()[1:4]]
               for z in o["geometrie"].strip().split("\n")[2:]]
        f = K.rechnen({"methode": methode, "auftrag": "freq", "atome": geo})
        g, grenze = f["gradient"]
        pruef("%s %s: optimiert gilt als stationaer" % (methode, name),
              not f.get("hinweise") and g < grenze, "Gradient %.2g < %.2g" % (g, grenze))
    f = K.rechnen({"methode": methode, "auftrag": "freq", "atome": beispiel("ethanol")})
    pruef("%s: Kraftfeldgeometrie gilt nicht als stationaer" % methode,
          bool(f.get("hinweise")) and f["gradient"][0] >= f["gradient"][1],
          "Gradient %.2g" % f["gradient"][0])


if da["pm6"][0]:
    print()
    print("=== PM6 wirklich rechnen ===")
    stationaer_probe("pm6")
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

    # Der Verlauf einer Optimierung: erstes Bild die Eingabe, letztes das
    # Ergebnis - mit und ohne Bedingung (dort ueber die Z-Matrix).
    for bed in ([], [{"typ": "dieder", "atome": [4, 1, 2, 3], "wert": 60.0}]):
        roh = beispiel("ethanol")
        r = K.rechnen({"methode": "pm6", "auftrag": "opt", "atome": roh, "zwaenge": bed})
        v = r["verlauf"]
        geo = [[float(x) for x in z.split()[1:4]] for z in r["geometrie"].strip().split("\n")[2:]]
        ende = max(abs(v[-1]["koord"][3*i + k] - geo[i][k]) for i in range(len(geo)) for k in range(3))
        anfang = max(abs(v[0]["koord"][3*i + k] - roh[i][k + 1]) for i in range(len(roh)) for k in range(3))
        name = "mit Bedingung" if bed else "ohne Bedingung"
        pruef("PM6-Verlauf %s: letztes Bild ist das Ergebnis" % name,
              len(v) > 3 and ende < 1e-4 and abs(v[-1]["energie"] - r["energie"]) < 1e-3,
              "%d Zyklen, %.1e A" % (len(v), ende))
        if not bed:
            pruef("PM6-Verlauf: erstes Bild ist die Eingabe", anfang < 1e-4, "%.1e A" % anfang)
        pruef("PM6-Verlauf %s: die Energie sinkt insgesamt" % name,
              v[-1]["energie"] < v[0]["energie"], "%.2f -> %.2f" % (v[0]["energie"], v[-1]["energie"]))

    r = K.rechnen({"methode": "pm6", "auftrag": "sp", "atome": W})
    rw = K.rechnen({"methode": "pm6", "auftrag": "sp", "atome": W, "loesungsmittel": "wasser"})
    pruef("COSMO(Wasser) senkt die Bildungsenthalpie",
          rw["energie"] < r["energie"] - 3, "%.1f kcal/mol" % (rw["energie"] - r["energie"]))
    pruef("PM6: Dipol und Ladungen kommen mit",
          r["dipol"] and r["ladungen"] and r["ladungen"][0] < 0, str(r["ladungen"]))

    r = K.rechnen({"methode": "pm6", "auftrag": "freq", "atome": W})
    f = [x["freq"] for x in r["schwingungen"]]
    pruef("PM6-Frequenzen Wasser: drei Schwingungen", len(f) == 3 and min(f) > 1000, str(f))
    pruef("PM6-Frequenzen: Dipol zurueckgedreht",
          abs(r["dipol"][2]) > 0.9 * r["dipol"][3], str(r["dipol"]))

    # Ethen verdrillen, mit dem Partner rueckwaerts angegeben (6-2-1-4 ist
    # 4-1-2-6). Ohne Partner sprang die Kurve bei 140 Grad um 40 bis 60
    # kcal/mol; mit ihm ist sie um 90 Grad spiegelsymmetrisch.
    for name, zusatz, barriere in (("RHF", {}, 61.7), ("UHF-Singulett", {"uhf_singulett": True}, 31.5)):
        r = K.rechnen(ethen_scan("pm6", {"typ": "dieder", "atome": [6, 2, 1, 4], "wert": 0.0}, **zusatz))
        b = K.bilder_lesen(r["trajektorie"], 6)
        E = [e - b[0][0] for e, _ in b]
        asym = max(abs(E[i] - E[18 - i]) for i in range(9))
        pruef("PM6 %s: Ethen-Torsion symmetrisch und glatt" % name,
              len(E) == 19 and asym < 0.05 and abs(max(E) - barriere) < 1.0
              and all(E[i + 1] > E[i] for i in range(9)),
              "Barriere %.1f kcal/mol, Asymmetrie %.3f" % (max(E), asym))

    # H2 auseinanderziehen: RHF laeuft davon, UHF bleibt bei zwei Atomen.
    h2 = lambda d: [["H", 0, 0, 0], ["H", 0, 0, d]]
    rhf = K.rechnen({"methode": "pm6", "auftrag": "sp", "atome": h2(3.0)})
    uhf = K.rechnen({"methode": "pm6", "auftrag": "sp", "atome": h2(3.0), "uhf_singulett": True})
    pruef("UHF-Singulett: H2 bei 3 A bricht die Symmetrie",
          uhf["s2"] > 0.9 and uhf["energie"] < rhf["energie"] - 50,
          "<S**2> = %.3f, %.0f gegen %.0f kcal/mol" % (uhf["s2"], uhf["energie"], rhf["energie"]))
    uhf = K.rechnen({"methode": "pm6", "auftrag": "sp", "atome": h2(0.74), "uhf_singulett": True})
    pruef("UHF-Singulett: H2 im Gleichgewicht bleibt geschlossenschalig",
          uhf["s2"] < 0.01, "<S**2> = %.3f" % uhf["s2"])

if da["gfn2"][0]:
    print()
    print("=== GFN2-xTB wirklich rechnen ===")
    # Die Schwelle der Frequenzrechnung ist das Kriterium des xtb-Optimierers.
    # Aendert eine neue xtb-Fassung die Stufe "normal", soll das hier auffallen
    # und nicht erst als Hinweis an einer optimierten Geometrie.
    import subprocess, tempfile
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, "m.xyz"), "w").write(K.atome_pruefen(W))
        lauf = subprocess.run([K.XTB, "m.xyz", "--opt", K.XTB_OPT_STUFE], cwd=d,
                              capture_output=True, text=True,
                              env=dict(os.environ, XTBPATH=K.XTBPATH or "", OMP_NUM_THREADS="1"))
    m = re.search(r"grad\. convergence\s+(\S+)", lauf.stdout)
    pruef("xtb-Kriterium der Stufe %s = Schwelle der Frequenzrechnung" % K.XTB_OPT_STUFE,
          m and abs(float(m.group(1)) - K.STATIONAER["Eh"]) < 1e-12,
          "xtb: %s, hier: %g Eh/a0" % (m.group(1) if m else "?", K.STATIONAER["Eh"]))
    if "Missing comma" in lauf.stdout + lauf.stderr:
        print("  (diese xtb-Fassung kann --opt nicht - Stationaritaetsprobe uebersprungen)")
    else:
        stationaer_probe("gfn2")
        r = K.rechnen(ethen_scan("gfn2", {"typ": "dieder", "atome": [4, 1, 2, 6], "wert": 0.0}))
        b = K.bilder_lesen(r["trajektorie"], 6)
        E = [(e - b[0][0]) * 627.5 for e, _ in b]
        zweiter = [K.wert_messen("dihedral", [4, 1, 2, 6], k) for _e, k in b]
        pruef("GFN2: im Gleichschritt laeuft der zweite Dieder mit",
              max(K.winkelabstand(x, 10.0 * i) for i, x in enumerate(zweiter)) < 2.0,
              "groesste Abweichung %.2f Grad" % max(K.winkelabstand(x, 10.0 * i)
                                                   for i, x in enumerate(zweiter)))
        # Bis 80 Grad glatt und symmetrisch zum Rueckweg ab 100 Grad. Um 90 Grad
        # selbst nicht: dort kreuzen sich pi und pi*, und die geschlossenschalige
        # Rechnung landet je nach Vorgeschichte auf der einen oder anderen Loesung.
        pruef("GFN2: Ethen-Torsion steigt bis 80 Grad, symmetrisch bis 60 Grad",
              all(E[i + 1] > E[i] for i in range(8))
              and max(abs(E[i] - E[18 - i]) for i in range(7)) < 1.0,
              " ".join("%.0f" % x for x in E))

    r = K.rechnen({"methode": "gfn2", "auftrag": "sp", "atome": W})
    pruef("Einzelpunkt Wasser", abs(r["energie"] + 5.07) < 0.05 and r["einheit"] == "Eh",
          "%.6f %s" % (r["energie"], r["einheit"]))
    pruef("Bindungsordnungen kommen mit", len(r["bindungsordnungen"]) == 2,
          str(r["bindungsordnungen"]))
    pruef("Dipol kommt mit, entlang der C2-Achse",
          r["dipol"] and 1.8 < r["dipol"][3] < 2.8 and abs(r["dipol"][2]) > 0.9 * r["dipol"][3],
          str(r["dipol"]))
    pruef("Mulliken-Ladungen: O negativ, Summe null",
          r["ladungen"] and r["ladungen"][0] < -0.3 and abs(sum(r["ladungen"])) < 1e-3,
          str(r["ladungen"]))
    rw = K.rechnen({"methode": "gfn2", "auftrag": "sp", "atome": W, "loesungsmittel": "wasser"})
    pruef("ALPB(Wasser) senkt die Energie und hebt den Dipol",
          rw["energie"] < r["energie"] - 0.005 and rw["dipol"][3] > r["dipol"][3],
          "%.1f kcal/mol, %.2f gegen %.2f D" % ((rw["energie"] - r["energie"]) * 627.5,
                                                 rw["dipol"][3], r["dipol"][3]))
    rh = K.rechnen({"methode": "gfn2", "auftrag": "sp", "atome": W, "loesungsmittel": "hexan"})
    pruef("Hexan solvatisiert schwaecher als Wasser",
          rw["energie"] < rh["energie"] < r["energie"])

    r = K.rechnen({"methode": "gfn2", "auftrag": "freq", "atome": W})
    f = [x["freq"] for x in r["schwingungen"]]
    pruef("Wasser: drei Schwingungen, alle reell", len(f) == 3 and min(f) > 1000, str(f))
    pruef("Wasser: Thermochemie kommt mit",
          0.015 < r["thermo"].get("nullpunkt", 0) < 0.025 and r["thermo"].get("imaginaer") == 0,
          str(r["thermo"]))
    # Ekliptisches Ethan ist der Sattelpunkt der Rotation. Nicht optimiert -
    # dafuer reicht hier eine Startgeometrie mit Diederwinkel 0, und gerade
    # die soll durchgerechnet werden, nicht das Minimum daneben.
    ekl = [["C", 0, 0, 0.765], ["C", 0, 0, -0.765]] + \
          [["H", 1.02 * math.cos(math.radians(a)), 1.02 * math.sin(math.radians(a)), z]
           for z in (1.16, -1.16) for a in (90, 210, 330)]
    r = K.rechnen({"methode": "gfn2", "auftrag": "freq", "atome": ekl})
    f = [x["freq"] for x in r["schwingungen"]]
    pruef("ekliptisches Ethan: 18 Moden, genau eine imaginaer",
          len(f) == 18 and sum(1 for x in f if x < 0) == 1, "kleinste %.0f cm-1" % f[0])

print()
zusatz = ("  [uebersprungen: " + ", ".join(UEBERSPRUNGEN) + "]") if UEBERSPRUNGEN else ""
if SCHLECHT:
    print("%d PRUEFUNG(EN) FEHLGESCHLAGEN (%d bestanden)%s" % (SCHLECHT, GUT, zusatz))
    sys.exit(1)
print("ALLE %d PRUEFUNGEN BESTANDEN%s" % (GUT, zusatz))
