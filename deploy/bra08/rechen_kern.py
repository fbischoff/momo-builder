#!/usr/bin/env python3
"""Rechenkern fuer den Molekuelbaukasten: Pruefung, Schleuse, xtb-Aufruf.

Eine Datei, drei Aufrufer - und das ist Absicht. Zwei Kopien wuerden
auseinanderdriften, und was dabei auseinanderdriftet, waeren ausgerechnet die
Pruefungen, die Grenzen und die Zwangsfeder:

  - als Modul von deploy/www2/xtb.cgi, dem CGI neben der Seite auf www2
  - als Modul von deploy/bra08/xtb-server.py, dem HTTPS-Dienst auf bra08
  - als Skript: Auftrag als JSON auf der Standardeingabe, Ergebnis als JSON
    auf der Standardausgabe. So ruft der lokale Helfer ihn per SSH.

Mehr als das kann er nicht, und genau das ist der Sinn. Wer ihn ueber SSH
erreichbar macht, traegt ihn in authorized_keys als erzwungenes Kommando ein

    command="~/bin/xtb-dienst",no-pty,no-port-forwarding,...

und dann ist ueber diesen Schluessel nichts weiter erreichbar als ein
xtb-Lauf - auch wenn die Gegenstelle uebernommen wird.

Alles, was von aussen kommt, wird geprueft, bevor es eine Datei beruehrt.
Nirgends laeuft Nutzereingabe durch eine Shell: xtb wird als Argumentliste
gestartet, die Eingabedateien werden aus geprueften Zahlen zusammengesetzt.
"""

import fcntl, json, math, os, pwd, re, shutil, subprocess, sys, tempfile, time

HIER = os.path.dirname(os.path.abspath(__file__))


def programm_suchen(name, kandidaten):
    """(Programm, durchsuchte Pfade) - der erste ausfuehrbare Treffer.

    Der Kern laeuft auf zwei Rechnern, und die Programme liegen dort nicht am
    selben Platz: bra08 hat eine systemweite Installation unter /apps, auf
    www2 gibt es kein root und damit nur eine Kopie im Konto. Gesucht statt
    fest eingetragen - und die durchsuchten Pfade kommen mit zurueck, weil
    "nicht gefunden" ohne sie keine brauchbare Auskunft ist: es unterscheidet
    nicht zwischen "fehlt", "liegt woanders" und "der Webserverbenutzer darf
    es nicht ausfuehren".

    MOLBAU_XTB bzw. MOLBAU_MOPAC schlagen die Suche; das braucht, wer
    mehrere Fassungen nebeneinander hat.
    """
    versucht = []
    for k in [os.environ.get("MOLBAU_" + name.upper())] + kandidaten + [shutil.which(name)]:
        if not k or k in versucht:
            continue
        versucht.append(k)
        if os.access(k, os.X_OK):
            return k, versucht
    return None, versucht


XTB, XTB_VERSUCHT = programm_suchen("xtb", [
    "/apps/xTB/6.7.1/bin/xtb",
    os.path.join(HIER, "xtb", "bin", "xtb"),
    os.path.join(os.path.dirname(HIER), "xtb", "bin", "xtb"),
    os.path.expanduser("~/xtb/bin/xtb")])

# Die Parameterdateien liegen in der Installation neben bin/. xtb bringt zwar
# eingebaute Werte mit, sucht aber zuerst hier; ein leeres XTBPATH laesst es
# im Arbeitsverzeichnis stoebern.
XTBPATH = os.environ.get("MOLBAU_XTBPATH") or (
    os.path.join(os.path.dirname(os.path.dirname(XTB)), "share", "xtb") if XTB else None)

# MOPAC braucht kein Parameterverzeichnis - die Parameter sind einkompiliert.
# Seine Bibliotheken findet es ueber RPATH=$ORIGIN/../lib selbst, deshalb ist
# hier auch kein LD_LIBRARY_PATH noetig (nachgemessen beim Einrichten).
MOPAC, MOPAC_VERSUCHT = programm_suchen("mopac", [
    os.path.join(HIER, "mopac", "bin", "mopac"),
    os.path.join(os.path.dirname(HIER), "mopac", "bin", "mopac"),
    os.path.expanduser("~/mopac/bin/mopac")])


# Welche Methoden auf diesem Rechner *liegen*. Gefunden heisst noch nicht
# lauffaehig - dazu programm_laeuft().
def methoden():
    return {"gfn2": bool(XTB), "pm6": bool(MOPAC)}


def suchbericht(versucht):
    """Zu jedem durchsuchten Pfad, was dort vorliegt.

    "nicht gefunden" allein ist keine Auskunft: es unterscheidet nicht
    zwischen "das Programm ist nicht installiert", "es liegt woanders" und
    "der Webserverbenutzer kommt in das Verzeichnis nicht hinein". Das sind
    drei verschiedene naechste Schritte, und genau an dieser Unterscheidung
    hing schon die Einrichtung der Passwortdatei (siehe xtb.cgi).
    """
    teile = []
    for pfad in versucht:
        ordner = os.path.dirname(pfad)
        if os.path.isfile(pfad):
            lage = "da" if os.access(pfad, os.X_OK) else "da, aber nicht ausfuehrbar"
        elif not os.path.isdir(ordner):
            lage = "Ordner fehlt"
        elif not os.access(ordner, os.X_OK | os.R_OK):
            lage = "Ordner nicht betretbar"
        else:
            lage = "nicht vorhanden"
        teile.append("%s (%s)" % (pfad, lage))
    return " | ".join(teile)


def programm_laeuft(pfad, umgebung=None, versucht=None):
    """(laeuft, Fassung oder Grund) - startet das Programm ueberhaupt?

    Gefunden und ausfuehrbar heisst nicht lauffaehig: auf einem Mac mit
    Apple Silicon liegt oft ein x86_64-Binaerprogramm herum, und
    os.access(X_OK) sagt dazu freundlich ja. Erst der Startversuch
    entscheidet, und der kostet ein paar Zehntelsekunden - vertretbar fuer
    eine Auskunft, die einmal je Verbindungstest eingeholt wird.

    Nicht lauffaehig ist kein Fehler dieses Dienstes, sondern eine Tatsache
    ueber den Rechner. Deshalb kommt der Grund als Text zurueck und nicht
    als Ausnahme: die Seite soll "PM6 ist hier nicht lauffaehig" anzeigen
    koennen, statt bei jedem Auftrag aufs Neue zu scheitern.
    """
    if not pfad:
        # Die Suchpfade mitliefern, wenn der Aufrufer sie hat: ohne sie kann
        # niemand entscheiden, ob das Programm fehlt oder nur woanders liegt.
        return False, ("nicht gefunden - gesucht wurde: " + suchbericht(versucht)
                       if versucht else "nicht gefunden")
    try:
        lauf = subprocess.run([pfad, "--version"], capture_output=True, text=True,
                              timeout=20, cwd=tempfile.gettempdir(),
                              env=dict(os.environ, **(umgebung or {})))
    except OSError as e:
        return False, (e.strerror or str(e))
    except Exception as e:
        return False, type(e).__name__
    text = lauf.stdout + lauf.stderr
    m = (re.search(r"xtb\s+version\s+([0-9][\w.]*)", text, re.I)
         or re.search(r"MOPAC\s+(?:version\s+)?v?([0-9][\w.]*)", text, re.I))
    # Gestartet hat es; ob wir die Fassung aus dem Kopftext herauslesen
    # koennen, ist eine andere Frage. Ein geaenderter Kopftext darf keine
    # funktionierende Methode verschwinden lassen.
    name = ("xtb " if "xtb" in os.path.basename(pfad).lower() else "MOPAC ") + m.group(1) \
        if m else None
    return True, name


def methoden_geprueft():
    """{"gfn2": (laeuft, Fassung|Grund), "pm6": ...} - wirklich nachgesehen.

    Die Seite fragt das beim Verbindungstest ab und blendet aus, was hier
    nicht laeuft: ein Auswahleintrag, der erst beim Rechnen zugibt, dass er
    nichts kann, ist schlimmer als einer, der von vornherein fehlt.
    """
    raus = {}
    for schluessel, pfad, umgebung, versucht, skript in (
            ("gfn2", XTB, {"XTBPATH": XTBPATH or ""}, XTB_VERSUCHT, "xtb"),
            ("pm6", MOPAC, None, MOPAC_VERSUCHT, "mopac")):
        laeuft, text = programm_laeuft(pfad, umgebung, versucht)
        if not laeuft and not pfad:
            # Den naechsten Schritt gleich mitliefern. Wer diese Meldung im
            # Browser liest, sitzt sonst vor einer Pfadliste und weiss nicht,
            # was er damit anfangen soll.
            text += ". Einrichten mit deploy/www2/%s-installieren.sh" % skript
        raus[schluessel] = (laeuft, text)
    return raus


MAX_ATOME    = 100          # darueber wird es fuer einen Webdienst zu teuer
MAX_PUNKTE   = 60           # Scanpunkte
# Harte Wanduhr-Grenze je Auftrag. Auf bra08 duerfen es 120 s sein, auf einem
# Webserver, der zwanzig anderen Einrichtungen gehoert, deutlich weniger -
# deshalb einstellbar statt eingemauert.
MAX_SEKUNDEN = int(os.environ.get("MOLBAU_SEKUNDEN", "120"))

# bra08 hat sechs Kerne. Drei Plaetze mal zwei Threads fuellen sie genau aus.
# Ohne Schleuse startete jede Anfrage ihr eigenes xtb: bei sechzehn
# gleichzeitigen Auftraegen waren das 64 Threads auf 6 Kernen und der
# vierfache Zeitbedarf je Auftrag (nachgemessen).
PLAETZE      = int(os.environ.get("MOLBAU_PLAETZE", "3"))
KERNE        = int(os.environ.get("MOLBAU_KERNE", "2"))
WARTEN_MAX   = 60           # Sekunden auf einen freien Platz
# OMP_STACKSIZE: xtb legt Zwischenergebnisse auf dem Thread-Stack ab. 1 GB ist
# die Empfehlung der Grimme-Gruppe fuer grosse Systeme; bei hoechstens 100
# Atomen ist das weit jenseits des Noetigen, und auf einem geteilten Server
# will man es kleiner haben.
STACK        = os.environ.get("MOLBAU_STACK", "1G")


def schleusenort():
    """Verzeichnis fuer die Sperrdateien der Schleuse.

    ~/.cache ist der richtige Platz - aber nur, solange der Dienst unter einem
    eigenen Konto laeuft. Als CGI laeuft er unter dem Webserverbenutzer, dessen
    Heimatverzeichnis ihm nicht gehoert und oft gar nicht existiert. Dann muss
    es das Temporaerverzeichnis tun, mit der UID im Namen: die Schleuse soll
    die Auftraege *dieses* Dienstes zaehlen und nicht die eines fremden.
    """
    ort = os.environ.get("MOLBAU_SCHLEUSE")
    if ort:
        return ort
    cache = os.path.expanduser("~/.cache")
    if os.path.isdir(cache) and os.access(cache, os.W_OK):
        return os.path.join(cache, "molbau-schleuse")
    return os.path.join(tempfile.gettempdir(), "molbau-schleuse-%d" % os.geteuid())


SCHLEUSE = schleusenort()

ELEMENTE = set("""H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr
Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb
Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt
Au Hg Tl Pb Bi Po At Rn""".split())

TYPEN = {"abstand": ("distance", 2), "winkel": ("angle", 3), "dieder": ("dihedral", 4)}


class Fehler(Exception):
    pass


def platz_belegen():
    """Einen von PLAETZE Plaetzen belegen, notfalls darauf warten.

    Liefert eine Funktion, die den Platz wieder freigibt.

    Die Sperre haengt an einer offenen Datei: endet der Prozess - auch
    unsanft - gibt das Betriebssystem sie von selbst wieder frei. Ein
    Zaehler in einer Datei koennte dagegen haengenbleiben.

    Gewartet wird statt sofort abgewiesen: die Auftraege dauern Bruchteile
    von Sekunden, ein kurzer Stau loest sich schneller auf, als ein Nutzer
    einen zweiten Versuch tippen koennte.
    """
    ort, eigener = SCHLEUSE, None
    os.makedirs(ort, mode=0o700, exist_ok=True)
    # Liegt die Schleuse im gemeinsamen /tmp, kann ein anderer Nutzer des
    # Rechners den Namen vorbelegt haben. Dann ist sie unbrauchbar - aber
    # abweisen waere falsch: der Dienst soll rechnen, notfalls ohne Schleuse.
    # Ein eigenes Verzeichnis nur fuer diesen Auftrag heisst: kein Zaehler,
    # kein Stau, nur der Schutz gegen eine Sperre, die einem Fremden gehoert.
    # Es wird am Ende wieder weggeraeumt - sonst bliebe je Auftrag eines
    # liegen, und das faellt erst auf, wenn /tmp voll ist.
    if os.stat(ort).st_uid != os.geteuid():
        ort = eigener = tempfile.mkdtemp(prefix="molbau-schleuse-")

    def freigeben(f):
        f.close()                       # gibt die Sperre frei
        if eigener:
            shutil.rmtree(eigener, ignore_errors=True)

    frist = time.time() + WARTEN_MAX
    while True:
        for i in range(PLAETZE):
            f = open(os.path.join(ort, "platz%d" % i), "a+")
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return lambda: freigeben(f)
            except OSError:
                f.close()
        if time.time() >= frist:
            if eigener:
                shutil.rmtree(eigener, ignore_errors=True)
            raise Fehler("Der Rechner ist ausgelastet (%d Plaetze belegt). "
                         "Bitte gleich noch einmal versuchen." % PLAETZE)
        time.sleep(0.25)


def zahl(wert, name, klein=-1e4, gross=1e4):
    try:
        f = float(wert)
    except (TypeError, ValueError):
        raise Fehler("%s ist keine Zahl" % name)
    if not math.isfinite(f) or not (klein <= f <= gross):
        raise Fehler("%s liegt ausserhalb des erlaubten Bereichs" % name)
    return f


def atome_pruefen(roh):
    """Erwartet [[Symbol, x, y, z], ...] und gibt geprueftes XYZ zurueck."""
    if not isinstance(roh, list) or not roh:
        raise Fehler("keine Atome uebergeben")
    if len(roh) > MAX_ATOME:
        raise Fehler("hoechstens %d Atome" % MAX_ATOME)
    zeilen = []
    for n, a in enumerate(roh):
        if not isinstance(a, list) or len(a) != 4:
            raise Fehler("Atom %d hat nicht die Form [Symbol, x, y, z]" % (n + 1))
        sym = str(a[0]).strip().capitalize()
        if sym not in ELEMENTE:
            raise Fehler("unbekanntes Element in Atom %d" % (n + 1))
        x, y, z = (zahl(a[i + 1], "Koordinate", -500, 500) for i in range(3))
        zeilen.append("%-3s %16.10f %16.10f %16.10f" % (sym, x, y, z))
    return "%d\n\n%s\n" % (len(zeilen), "\n".join(zeilen))


def zwaenge_pruefen(roh, natome):
    if roh is None:
        return []
    if not isinstance(roh, list) or len(roh) > 10:
        raise Fehler("hoechstens 10 Zwangsbedingungen")
    raus = []
    for z in roh:
        typ = str(z.get("typ", ""))
        if typ not in TYPEN:
            raise Fehler("unbekannter Bedingungstyp")
        name, zahl_atome = TYPEN[typ]
        idx = z.get("atome")
        if not isinstance(idx, list) or len(idx) != zahl_atome:
            raise Fehler("%s braucht %d Atome" % (typ, zahl_atome))
        nummern = []
        for i in idx:
            if not isinstance(i, int) or not (1 <= i <= natome):
                raise Fehler("Atomnummer ausserhalb des Molekuels")
            nummern.append(i)
        if len(set(nummern)) != len(nummern):
            raise Fehler("dieselbe Atomnummer mehrfach in einer Bedingung")
        raus.append((name, nummern, zahl(z.get("wert"), "Sollwert", -1e3, 1e3)))
    return raus


# Kraft der Zwangsfeder. xtb haelt eine Bedingung nicht hart, sondern federnd,
# und das ist der einzige heikle Parameter dieses ganzen Dienstes.
#
# Ist die Feder schwaecher als die Barriere, gegen die sie zieht, wandert das
# Molekuel nach jedem Sollwertsprung wieder an seinen alten Platz zurueck - der
# Scan liefert dann n-mal dieselbe Geometrie, ohne Fehler und mit Exit 0.
# Nachgemessen am Ethen-Diederscan (je fuenf Laeufe, 1/2/4 Threads):
#
#   Feder 0.1   scheitert immer
#   Feder 0.5   scheitert bei 1 und 2 Threads, gelingt bei 4   <- Kippkante
#   Feder 1.0   gelingt durchweg
#   Feder 5.0   gelingt durchweg, und der Sollwert wird getroffen
#               (89.4 statt 84.0 Grad am Ende des Bereichs)
#
# Die scheinbare Abhaengigkeit von der Thread-Zahl bei 0.5 ist genau das:
# scheinbar. Dort entscheidet numerisches Rauschen, auf welcher Seite der
# Kippkante ein Lauf landet. Mit 5.0 ist die Frage gegenstandslos.
FEDER = float(os.environ.get("MOLBAU_FEDER", "5.0"))


def eingabe_bauen(zwaenge, ersatzwerte=None):
    """$constrain-Block. ersatzwerte[i] ueberschreibt den Sollwert der i-ten
    Bedingung - so wird beim Scan Punkt fuer Punkt weitergerueckt."""
    if not zwaenge:
        return None
    zeilen = ["$constrain", "  force constant=%.3f" % FEDER]
    for n, (name, idx, wert) in enumerate(zwaenge):
        if ersatzwerte and n in ersatzwerte:
            wert = ersatzwerte[n]
        zeilen.append("  %s: %s, %.6f" % (name, ",".join(str(i) for i in idx), wert))
    zeilen.append("$end")
    return "\n".join(zeilen) + "\n"


# --- Geometrie ---------------------------------------------------------------
# Alles auf Listen [x, y, z]; kein numpy, weil der Dienst mit dem blanken
# python3 auskommen soll, das auf dem Webserver liegt.
def sub(a, b): return [a[k] - b[k] for k in range(3)]
def dt(a, b):  return sum(a[k] * b[k] for k in range(3))
def cr(a, b):  return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
def betrag(a): return math.sqrt(dt(a, a))


def abstand(p, q):
    return betrag(sub(p, q))


def winkel(p, q, r):
    u, w = sub(p, q), sub(r, q)
    c = dt(u, w) / (betrag(u) * betrag(w))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def dieder(p, q, r, s):
    b1, b2, b3 = sub(q, p), sub(r, q), sub(s, r)
    n1, n2 = cr(b1, b2), cr(b2, b3)
    nb = betrag(b2)
    return math.degrees(math.atan2(dt(cr(n1, n2), [x / nb for x in b2]), dt(n1, n2)))


def wert_messen(typ, idx, v):
    """Abstand, Winkel oder Diederwinkel aus Koordinaten (Liste von [x,y,z]).
    Gebraucht fuer die Nachkontrolle, ob ein Scan sich wirklich bewegt hat."""
    p = [v[i - 1] for i in idx]                 # Atomnummern sind 1-basiert
    if typ == "distance":
        return abstand(p[0], p[1])
    if typ == "angle":
        return winkel(p[0], p[1], p[2])
    return dieder(p[0], p[1], p[2], p[3])


def bilder_lesen(text, natome):
    """Mehrbild-XYZ in [(energie, [[x,y,z], ...]), ...].

    Der Rumpf darf abgeschnitten sein: xtb wird an der Wanduhr abgeraeumt,
    und dann endet xtbscan.log mitten in einem Bild. Angefangene Bilder
    werden verworfen, die vollstaendigen davor bleiben - ein halbes Bild
    darf hier keinen Programmabbruch ausloesen.

    natome ist die Atomzahl, die wir hingeschickt haben. Bilder mit einer
    anderen fallen heraus: die Kopfzeile eines Bildes ist nur "eine Zahl
    allein auf einer Zeile", und das trifft auch auf Zeilen zu, die gar
    keine Bildgrenze sind. Ohne diese Schranke landet so etwas als Bild in
    der Trajektorie, und die Symbolliste, die weiter unten je Atom
    nachgeschlagen wird, ist dafuer zu kurz.
    """
    z = text.split("\n")

    def zeile(k):
        return z[k] if 0 <= k < len(z) else ""

    raus, i = [], 0
    while i < len(z):
        if not z[i].strip().isdigit():
            i += 1
            continue
        n = int(z[i].strip())
        if n != natome:
            i += 1
            continue
        m = re.search(r"energy:\s*(-?\d+\.\d+)", zeile(i + 1))
        koord = []
        for a in range(n):
            t = zeile(i + 2 + a).split()
            if len(t) < 4:
                break
            koord.append([float(t[1]), float(t[2]), float(t[3])])
        if len(koord) == n:
            raus.append((float(m.group(1)) if m else float("nan"), koord))
        i += 2 + n
    return raus


def lesen(pfad):
    """Dateiinhalt, oder None wenn es die Datei nicht gibt.

    xtb schreibt seine Ausgabedateien je nach Auftragsart - xtbopt.xyz nur
    beim Optimieren, xtbscan.log nur beim Scan, wbo nur wenn es so weit kam.
    "Gibt es nicht" ist hier also der Normalfall und kein Fehler.
    """
    try:
        with open(pfad) as f:
            return f.read()
    except OSError:
        return None


def schreiben(pfad, text):
    with open(pfad, "w") as f:
        f.write(text)


def wbo_lesen(pfad):
    """Wiberg-Bindungsordnungen - xtb sagt damit selbst, was gebunden ist."""
    raus = []
    for zeile in (lesen(pfad) or "").splitlines():
        t = zeile.split()
        if len(t) >= 3:
            raus.append([int(t[0]), int(t[1]), round(float(t[2]), 4)])
    return raus


# =============================================================================
# MOPAC / PM6
# =============================================================================
# xtb haelt eine Zwangsbedingung federnd und nimmt sie als eigenen Block neben
# der kartesischen Geometrie entgegen. MOPAC kann das nicht: es haelt
# Koordinaten hart fest, aber nur solche, die in der Eingabe *vorkommen*. Eine
# kartesische Eingabe kennt keinen Diederwinkel, also gibt es dort nichts
# festzuhalten.
#
# Deshalb wird fuer jede Bedingung eine Z-Matrix gebaut, in der die gesuchte
# Groesse ausdruecklich als Eintrag steht. Der Kniff ist die Reihenfolge: die
# Atome der Bedingung kommen zuerst, und zwar rueckwaerts. Fuer den Dieder
# i-j-k-l heisst die Reihenfolge l, k, j, i - dann bezieht sich der Eintrag
# des vierten Atoms (i) auf 3, 2, 1 (also j, k, l), und das *ist* der
# gesuchte Diederwinkel. Fuer den Winkel i-j-k entsprechend k, j, i, fuer den
# Abstand i-j eben j, i.
#
# Daraus folgt die Grenze: genau eine Bedingung. Zwei lassen sich nicht beide
# an den Anfang derselben Reihenfolge stellen.

PFAD_TABELLE = "POINTS ON REACTION PATH"

MULTIPLIZITAET = {1: None, 2: "DOUBLET", 3: "TRIPLET", 4: "QUARTET", 5: "QUINTET",
                  6: "SEXTET", 7: "SEPTET", 8: "OCTET", 9: "NONET"}


def bezugsatome(n, gesetzt, koord):
    """(A, B, C) aus den schon gesetzten Atomen als Bezug fuer Atom n.

    Entlang der Bindungen und nicht nach dem schoensten Winkel: A ist das
    naechste schon gesetzte Atom, B das naechste zu A, C das naechste zu B.
    Damit haengt jedes Atom an der Kette, an der es chemisch auch haengt.

    Das ist keine Geschmacksfrage. Wird eine Z-Matrix-Groesse veraendert -
    und genau das tut ein Scan -, so bewegt sich nur, was ueber sie
    definiert ist. Haengt eine Methylgruppe nicht an dem Atom, dessen
    Diederwinkel gedreht wird, dann dreht sich das eine Atom und der Rest
    bleibt stehen. Nachgemessen am Methanol: die Auswahl nach dem besten
    Winkel setzte zwei Wasserstoffe 0.005 A voneinander entfernt, und MOPAC
    brach mit "GEOMETRY IN ERROR" ab.

    Gegen Entartung wird trotzdem geschuetzt: ein Bezugswinkel nahe 0 oder
    180 Grad macht den Diederwinkel wertlos, deshalb wird in so einem Fall
    der naechste Kandidat genommen.
    """
    nah = lambda p, aus: sorted(aus, key=lambda a: abstand(koord[p], koord[a]))
    A = nah(n, gesetzt)[0]
    rest = [a for a in gesetzt if a != A]
    if not rest:
        return A, None, None
    kandB = nah(A, rest)
    B = next((b for b in kandB if 5.0 < winkel(koord[n], koord[A], koord[b]) < 175.0),
             kandB[0])
    rest = [a for a in rest if a != B]
    if not rest:
        return A, B, None
    kandC = nah(B, rest)
    C = next((c for c in kandC if 5.0 < winkel(koord[A], koord[B], koord[c]) < 175.0),
             kandC[0])
    return A, B, C


def zmatrix_bauen(symbole, koord, fest):
    """(Reihenfolge, Zeilen) - Z-Matrix, in der die Bedingung ein Eintrag ist.

    fest sind die 2, 3 oder 4 Atomindizes der Bedingung (0-basiert) in der
    Reihenfolge i, j, k, l. Reihenfolge[p] ist das Atom, das an Z-Matrix-Platz
    p steht - damit wird alles, was MOPAC zurueckgibt, wieder in die
    Reihenfolge der Seite gebracht.
    """
    m = len(fest)
    reihenfolge = list(reversed(fest))
    rest = [i for i in range(len(symbole)) if i not in reihenfolge]
    # Der Naehe nach anhaengen statt in Eingabereihenfolge: so liegen die
    # Bezugsatome beieinander, und die Winkel bleiben gutartig.
    while rest:
        n = min(rest, key=lambda a: min(abstand(koord[a], koord[g]) for g in reihenfolge))
        reihenfolge.append(n)
        rest.remove(n)

    platz = {a: p for p, a in enumerate(reihenfolge)}
    zeilen = []
    for p, a in enumerate(reihenfolge):
        if p < m:
            # Die Atome der Bedingung der Reihe nach - nur so steht die
            # gesuchte Groesse am Platz, an dem wir sie spaeter festhalten.
            A = reihenfolge[p-1] if p >= 1 else None
            B = reihenfolge[p-2] if p >= 2 else None
            C = reihenfolge[p-3] if p >= 3 else None
        else:
            A, B, C = bezugsatome(a, reihenfolge[:p], koord)
        zeilen.append({
            "sym": symbole[a],
            "r":  abstand(koord[a], koord[A]) if A is not None else 0.0,
            "w":  winkel(koord[a], koord[A], koord[B]) if B is not None else 0.0,
            "d":  dieder(koord[a], koord[A], koord[B], koord[C]) if C is not None else 0.0,
            "ra": platz[A] + 1 if A is not None else 0,
            "rb": platz[B] + 1 if B is not None else 0,
            "rc": platz[C] + 1 if C is not None else 0,
        })
    return reihenfolge, zeilen


def zmatrix_pruefen(zeilen, m):
    """Ist die Bedingung in dieser Z-Matrix ueberhaupt definiert?

    Ein Diederwinkel um ein gestrecktes Stueck herum ist keine Groesse,
    sondern eine Nullteilung - und das Ergebnis waere nicht falsch, sondern
    beliebig. Lieber hier abbrechen als eine Kurve ausgeben, die niemand als
    Unsinn erkennt.
    """
    for z in zeilen[1:m]:
        if z["rb"] and not (2.0 < z["w"] < 178.0):
            raise Fehler("Die Bedingung laeuft ueber ein gestrecktes Stueck "
                         "des Molekuels (Winkel %.1f Grad). Dort ist sie nicht "
                         "definiert - PM6 haelt Bedingungen hart und braucht "
                         "dafuer eine Z-Matrix. Mit GFN2-xTB geht es." % z["w"])


def mopac_eingabe(kopf, titel, zeilen, freigabe):
    """MOPAC-Eingabe aus Z-Matrix-Zeilen. freigabe(p, feld) -> 0, 1 oder -1."""
    aus = [kopf, " " + titel, ""]
    for p, z in enumerate(zeilen):
        aus.append(" %-3s %14.8f %2d %14.8f %2d %14.8f %2d %4d %4d %4d"
                   % (z["sym"], z["r"], freigabe(p, "r"),
                      z["w"], freigabe(p, "w"), z["d"], freigabe(p, "d"),
                      z["ra"], z["rb"], z["rc"]))
    return "\n".join(aus) + "\n"


def mopac_kopf(ladung, multiplizitaet, biradikal, zusatz=""):
    """Die Schluesselwortzeile.

    PRECISE, weil die Voreinstellung fuer einen Scan zu locker ist: benachbarte
    Punkte unterscheiden sich um Bruchteile einer kcal/mol, und eine Kurve aus
    ungleich genau konvergierten Punkten hat Stufen, die wie Physik aussehen.
    """
    teile = ["PM6", "PRECISE"]
    if ladung:
        teile.append("CHARGE=%d" % ladung)
    if biradikal:
        # OPEN(2,2) C.I.=2, Kurzform BIRADICAL: zwei Determinanten statt
        # einer. Das ist der Grund, warum MOPAC ueberhaupt danebensteht -
        # verdrilltes Ethen ist ein Diradikal, und dafuer reicht ein
        # Determinant nicht.
        teile.append("BIRADICAL")
    elif multiplizitaet > 1:
        teile.append("UHF")
        teile.append(MULTIPLIZITAET[multiplizitaet])
    if zusatz:
        teile.append(zusatz)
    return " ".join(teile)


def mopac_kartesisch(kopf, titel, symbole, koord, beweglich):
    aus = [kopf + (" XYZ" if beweglich else " XYZ 1SCF"), " " + titel, ""]
    f = 1 if beweglich else 0
    for sym, k in zip(symbole, koord):
        aus.append(" %-3s %14.8f %d %14.8f %d %14.8f %d" % (sym, k[0], f, k[1], f, k[2], f))
    return "\n".join(aus) + "\n"


def mopac_waerme(text):
    """Alle Bildungsenthalpien der Ausgabe, in kcal/mol."""
    return [float(x) for x in
            re.findall(r"FINAL HEAT OF FORMATION\s*=\s*(-?\d+\.?\d*)", text)]


def mopac_kartesisch_lesen(text, natome):
    """Die letzte kartesische Geometrie aus der .out-Datei, in Z-Matrix-Ordnung.

    MOPAC schreibt sie als "   3    H    x y z" unter der Ueberschrift
    CARTESIAN COORDINATES. Die Ueberschrift kommt zweimal vor - einmal fuer
    die Eingabe, einmal fuer das Ergebnis; genommen wird die letzte.
    """
    bloecke = text.split("CARTESIAN COORDINATES")
    for roh in reversed(bloecke[1:]):
        koord = []
        for zeile in roh.split("\n"):
            t = zeile.split()
            if len(t) == 5 and t[0].isdigit():
                try:
                    koord.append([float(t[2]), float(t[3]), float(t[4])])
                except ValueError:
                    break
            elif koord:
                break
        if len(koord) == natome:
            return koord
    return None


def mopac_fehler(text):
    """Die Begruendung aus einem gescheiterten Lauf, oder None.

    MOPAC endet auch im Fehlerfall mit Ruecksprungwert 0 und schreibt sogar
    "JOB ENDED NORMALLY" - erkennbar ist ein Fehlschlag nur daran, dass keine
    Bildungsenthalpie dasteht. Die Begruendung steht dann im Fehlerblock.
    """
    zeilen = []
    for zeile in text.split("\n"):
        z = zeile.strip(" *").strip()
        if z and ("rror" in z or "not " in z.lower()) and "termination messages" not in z:
            zeilen.append(z)
    return " | ".join(zeilen[:3])[:400] if zeilen else None


def rechnen(auftrag):
    """Auftrag pruefen, einen Platz belegen, rechnen lassen.

    Geprueft wird hier und nicht in den beiden Rechenwegen: die Grenzen
    gelten fuer den Dienst, nicht fuer ein Programm.
    """
    art = str(auftrag.get("auftrag", "sp"))
    if art not in ("sp", "opt", "scan"):
        raise Fehler("unbekannte Auftragsart")

    methode = str(auftrag.get("methode", "gfn2")).lower()
    if methode not in ("gfn2", "pm6"):
        raise Fehler("unbekannte Methode")
    programm = XTB if methode == "gfn2" else MOPAC
    if not programm:
        # Die Suchpfade mitliefern: ohne sie ist "fehlt" nicht von "liegt
        # woanders" und nicht von "der Webserverbenutzer darf es nicht
        # ausfuehren" zu unterscheiden.
        name, versucht = (("xtb", XTB_VERSUCHT) if methode == "gfn2"
                          else ("MOPAC", MOPAC_VERSUCHT))
        raise Fehler("%s ist auf diesem Rechner nicht zu finden. Gesucht "
                     "wurde: %s" % (name, suchbericht(versucht)))

    xyz = atome_pruefen(auftrag.get("atome"))
    natome = int(xyz.split("\n", 1)[0])
    ladung = int(zahl(auftrag.get("ladung", 0), "Ladung", -10, 10))
    uhf = int(zahl(auftrag.get("uhf", 0), "ungepaarte Elektronen", 0, 8))
    biradikal = bool(auftrag.get("biradikal"))
    zwaenge = zwaenge_pruefen(auftrag.get("zwaenge"), natome)

    scan = None
    if art == "scan":
        s = auftrag.get("scan") or {}
        nr = s.get("nr", 0)
        if not isinstance(nr, int) or not (0 <= nr < len(zwaenge)):
            raise Fehler("Scan verweist auf keine vorhandene Bedingung")
        punkte = int(zahl(s.get("punkte", 10), "Punktzahl", 2, MAX_PUNKTE))
        scan = {"nr": nr, "punkte": punkte,
                "von": zahl(s.get("von"), "Scananfang", -1e3, 1e3),
                "bis": zahl(s.get("bis"), "Scanende", -1e3, 1e3)}

    auf = {"art": art, "xyz": xyz, "natome": natome, "ladung": ladung,
           "uhf": uhf, "biradikal": biradikal, "zwaenge": zwaenge, "scan": scan,
           "symbole": [z.split()[0] for z in xyz.split("\n")[2:2 + natome]],
           "koord": [[float(x) for x in z.split()[1:4]]
                     for z in xyz.split("\n")[2:2 + natome]]}

    t_warte = time.time()
    freigeben = platz_belegen()
    gewartet = time.time() - t_warte
    d = tempfile.mkdtemp(prefix="molbau-")
    try:
        t0 = time.time()
        ergebnis = (xtb_rechnen(auf, d) if methode == "gfn2"
                    else mopac_rechnen(auf, d))
        ergebnis.update({"ok": True, "art": art, "methode": methode,
                         "wartezeit": round(gewartet, 2),
                         "sekunden": round(time.time() - t0, 2)})
        return ergebnis
    finally:
        shutil.rmtree(d, ignore_errors=True)
        freigeben()


def programm_starten(befehl, d, umgebung, frist):
    """subprocess.run mit einer brauchbaren Fehlermeldung.

    Ein Programm kann vorhanden und ausfuehrbar sein und sich trotzdem nicht
    starten lassen - auf einem Mac mit Apple-Silicon liegt oft ein
    x86_64-Binaerprogramm herum, und os.access() sagt dazu freundlich ja.
    Ohne diesen Faenger kommt beim Nutzer "interner Fehler: OSError" an, und
    das ist keine Auskunft.
    """
    try:
        return subprocess.run(befehl, cwd=d, env=umgebung, capture_output=True,
                              text=True, timeout=max(5, frist))
    except OSError as e:
        raise Fehler("%s laesst sich nicht starten: %s. Gefunden wurde es, "
                     "ausfuehrbar ist es auch - passt es zu diesem Rechner?"
                     % (os.path.basename(befehl[0]), e.strerror or e))


def trajektorie_bauen(symbole, bilder, werte):
    """Mehrbild-XYZ in der Gestalt, die die Seite liest.

    Beide Rechenwege liefern ihre Punkte anders - xtb ein xtbscan.log, MOPAC
    eine .xyz-Datei mit eigener Kopfzeile. Was herausgeht, ist dasselbe:
    sonst braeuchte die Seite zwei Leseroutinen fuer dieselbe Sache.
    """
    return "".join(
        "%d\n energy: %.12f   ist: %.6f\n%s\n"
        % (len(symbole), e, ist,
           "\n".join("%-3s %16.10f %16.10f %16.10f" % (symbole[n], q[0], q[1], q[2])
                     for n, q in enumerate(k)))
        for (e, k), ist in zip(bilder, werte))


# --- GFN2-xTB ----------------------------------------------------------------
def xtb_rechnen(auf, d):
    art, xyz, natome = auf["art"], auf["xyz"], auf["natome"]
    zwaenge, scan = auf["zwaenge"], auf["scan"]
    umgebung = dict(os.environ, XTBPATH=XTBPATH, OMP_NUM_THREADS=str(KERNE),
                    MKL_NUM_THREADS=str(KERNE), OMP_STACKSIZE=STACK,
                    # xtb legt sonst ~/.xtbrc an - als Webserverbenutzer
                    # gibt es kein eigenes Home, und ein fremdes soll es
                    # erst recht nicht beschreiben.
                    XDG_CONFIG_HOME=d, HOME=d)
    t0 = time.time()

    def einmal(geometrie, eingabe, modus, frist):
        """Ein xtb-Aufruf. Liefert (energie, neue Geometrie oder None)."""
        schreiben(os.path.join(d, "m.xyz"), geometrie)
        # Die Reihenfolge der Schalter ist xtb gleichgueltig; sie steht
        # so nur der Lesbarkeit halber.
        befehl = [XTB, "m.xyz", modus]
        if eingabe:
            schreiben(os.path.join(d, "in.inp"), eingabe)
            befehl += ["--input", "in.inp"]
        befehl += ["--gfn", "2", "--chrg", str(auf["ladung"]), "--uhf", str(auf["uhf"])]
        lauf = programm_starten(befehl, d, umgebung, frist)
        energien = re.findall(r"TOTAL ENERGY\s+(-?\d+\.\d+)", lauf.stdout)
        if not energien:
            zeilen = [z for z in lauf.stdout.splitlines() if z.strip()][-8:]
            raise Fehler("xtb ist gescheitert: " + " | ".join(zeilen)[-400:])
        return float(energien[-1]), lesen(os.path.join(d, "xtbopt.xyz"))

    # Hartree: xtb rechnet in atomaren Einheiten. Die Seite bekommt die
    # Einheit mitgeteilt statt sie zu wissen - MOPAC liefert kcal/mol.
    ergebnis = {"einheit": "Eh"}

    if art == "scan":
        # xtb faehrt den Scan selbst ($scan-Block) - aber es wird
        # nachgeprueft, ob die gescannte Groesse sich ueberhaupt bewegt hat.
        # Ist die Zwangsfeder schwaecher als die Barriere, gegen die sie
        # zieht, kommen n-mal dieselbe Geometrie heraus: kein Fehler,
        # Exit 0, im Protokoll steht sogar "RELAXED SCAN". Mit FEDER = 5.0
        # ist das bei den ueblichen Molekuelen kein Thema, bei starren
        # Systemen kann es wieder auftreten - und eine still falsche Kurve
        # ist das Schlimmste, was ein Lehrwerkzeug ausgeben kann.
        zname, zidx, _ = zwaenge[scan["nr"]]
        eingabe = eingabe_bauen(zwaenge) + (
            "$scan\n  %d: %.6f, %.6f, %d\n$end\n"
            % (scan["nr"] + 1, scan["von"], scan["bis"], scan["punkte"]))
        einmal(xyz, eingabe, "--opt", MAX_SEKUNDEN - (time.time() - t0))

        bilder = bilder_lesen(lesen(os.path.join(d, "xtbscan.log")) or "", natome)
        werte = [wert_messen(zname, zidx, k) for _e, k in bilder]
        scan_pruefen(werte, "Die Zwangsfeder (%.1f) ist zu schwach fuer die "
                            "Barriere, gegen die sie zieht" % FEDER)
        ergebnis["trajektorie"] = trajektorie_bauen(auf["symbole"], bilder, werte)
        ergebnis["energie"] = bilder[-1][0]
        ergebnis["geometrie"] = lesen(os.path.join(d, "xtbopt.xyz"))
    else:
        e, neu_geo = einmal(xyz, eingabe_bauen(zwaenge),
                            "--grad" if art == "sp" else "--opt", MAX_SEKUNDEN)
        ergebnis["energie"] = e
        if art == "opt":
            ergebnis["geometrie"] = neu_geo

    ergebnis["bindungsordnungen"] = wbo_lesen(os.path.join(d, "wbo"))
    return ergebnis


# --- PM6 / MOPAC -------------------------------------------------------------
def mopac_rechnen(auf, d):
    art, zwaenge, scan = auf["art"], auf["zwaenge"], auf["scan"]
    symbole, koord, natome = auf["symbole"], auf["koord"], auf["natome"]

    if auf["biradikal"] and auf["uhf"]:
        raise Fehler("BIRADICAL beschreibt einen offenschaligen Singulett. "
                     "Mit einer Multiplizitaet groesser eins zusammen ergibt "
                     "das keinen Sinn - eines von beidem.")
    if art != "scan" and len(zwaenge) > 1:
        raise Fehler("PM6 haelt hoechstens eine Bedingung fest. MOPAC kennt "
                     "keine Zwangsfedern; festhalten laesst sich nur, was in "
                     "der Z-Matrix steht, und dafuer kann genau eine Groesse "
                     "an deren Anfang stehen. Mit GFN2-xTB gehen mehrere.")

    def starten(eingabe, frist):
        """Ein MOPAC-Lauf. Liefert den Text der .out-Datei."""
        schreiben(os.path.join(d, "j.mop"), eingabe)
        # MOPAC schreibt sonst in ein Home, das ihm nicht gehoert - als
        # Webserverbenutzer gibt es keines.
        programm_starten([MOPAC, "j.mop"], d,
                         dict(os.environ, HOME=d, OMP_NUM_THREADS=str(KERNE)),
                         frist)
        text = lesen(os.path.join(d, "j.out")) or ""
        # MOPAC endet auch im Fehlerfall mit Ruecksprungwert 0 und schreibt
        # "JOB ENDED NORMALLY" - der Ruecksprungwert taugt nicht als Urteil.
        # Gerechnet wurde etwas, wenn eine Bildungsenthalpie dasteht; beim
        # Scan steht stattdessen die Tabelle des Reaktionswegs, und *nur*
        # sie. Wer allein auf die Enthalpie prueft, haelt jeden gelungenen
        # Scan fuer gescheitert (nachgemessen).
        if not mopac_waerme(text) and PFAD_TABELLE not in text:
            raise Fehler("MOPAC ist gescheitert: "
                         + (mopac_fehler(text) or "kein Ergebnis in der Ausgabe"))
        return text

    kopf = mopac_kopf(auf["ladung"], auf["uhf"] + 1, auf["biradikal"])
    # MOPAC gibt eine Bildungsenthalpie in kcal/mol, keine Gesamtenergie in
    # Hartree. Das ist kein Umrechnungsfehler, sondern eine andere Groesse -
    # halbempirische Verfahren sind auf Bildungsenthalpien angepasst.
    ergebnis = {"einheit": "kcal/mol"}

    if art == "scan":
        nr = scan["nr"]
        if len(zwaenge) > 1:
            raise Fehler("PM6 scannt hoechstens eine Bedingung, und weitere "
                         "festhalten kann es dabei nicht. Mit GFN2-xTB geht es.")
        zname, zidx, _ = zwaenge[nr]
        fest = [i - 1 for i in zidx]                  # 0-basiert
        reihenfolge, zeilen = zmatrix_bauen(symbole, koord, fest)
        m = len(fest)
        zmatrix_pruefen(zeilen, m)

        # Der Anfangswert wird in die Z-Matrix hineingeschrieben: sie legt die
        # Geometrie fest, also rueckt das Molekuel damit auf den Startpunkt.
        feld = {2: "r", 3: "w", 4: "d"}[m]
        zeilen[m-1][feld] = scan["von"]
        weite = (scan["bis"] - scan["von"]) / (scan["punkte"] - 1)

        def freigabe(p, f):
            if p == m - 1 and f == feld:
                return -1        # das ist die gescannte Groesse
            if p == 0:
                return 0
            if p == 1 and f != "r":
                return 0
            if p == 2 and f == "d":
                return 0
            return 1

        kopf_scan = mopac_kopf(auf["ladung"], auf["uhf"] + 1, auf["biradikal"],
                               "STEP=%.6f POINT=%d" % (weite, scan["punkte"]))
        starten(mopac_eingabe(kopf_scan, "Scan", zeilen, freigabe),
                MAX_SEKUNDEN)

        # MOPAC legt die Punkte als Mehrbild-XYZ neben die Ausgabe - in
        # Z-Matrix-Reihenfolge, die nicht die der Seite ist.
        roh = bilder_lesen_mopac(lesen(os.path.join(d, "j.xyz")) or "", natome)
        if len(roh) < 2:
            raise Fehler("Der Scan hat keine Punkte geliefert. MOPAC schreibt "
                         "sie nach j.xyz; die Datei fehlt oder ist leer.")
        bilder = [(e, zurueck_ordnen(k, reihenfolge)) for e, k in roh]
        werte = [wert_messen(zname, zidx, k) for _e, k in bilder]
        scan_pruefen(werte, "Die Bedingung steht in der Z-Matrix fest, hat "
                            "sich aber nicht bewegt")
        ergebnis["trajektorie"] = trajektorie_bauen(symbole, bilder, werte)
        ergebnis["energie"] = bilder[-1][0]
        ergebnis["geometrie"] = xyz_schreiben(symbole, bilder[-1][1])
        return ergebnis

    if zwaenge and art == "opt":
        zname, zidx, sollwert = zwaenge[0]
        fest = [i - 1 for i in zidx]
        reihenfolge, zeilen = zmatrix_bauen(symbole, koord, fest)
        m = len(fest)
        zmatrix_pruefen(zeilen, m)
        feld = {2: "r", 3: "w", 4: "d"}[m]
        zeilen[m-1][feld] = sollwert

        def freigabe(p, f):
            if p == m - 1 and f == feld:
                return 0         # festgehalten
            if p == 0:
                return 0
            if p == 1 and f != "r":
                return 0
            if p == 2 and f == "d":
                return 0
            return 1

        text = starten(mopac_eingabe(kopf, "Optimierung mit Bedingung",
                                     zeilen, freigabe), MAX_SEKUNDEN)
        neu = mopac_kartesisch_lesen(text, natome)
        if neu is None:
            raise Fehler("MOPAC hat keine Geometrie zurueckgegeben.")
        ergebnis["energie"] = mopac_waerme(text)[-1]
        ergebnis["geometrie"] = xyz_schreiben(symbole, zurueck_ordnen(neu, reihenfolge))
        return ergebnis

    # Ohne Bedingung geht es kartesisch - keine Z-Matrix, keine Umsortiererei.
    text = starten(mopac_kartesisch(kopf, "Molekuelbaukasten", symbole, koord,
                                    beweglich=(art == "opt")), MAX_SEKUNDEN)
    ergebnis["energie"] = mopac_waerme(text)[-1]
    if art == "opt":
        neu = mopac_kartesisch_lesen(text, natome)
        if neu is None:
            raise Fehler("MOPAC hat keine Geometrie zurueckgegeben.")
        ergebnis["geometrie"] = xyz_schreiben(symbole, neu)
    return ergebnis


def zurueck_ordnen(koord, reihenfolge):
    """Z-Matrix-Reihenfolge -> Reihenfolge der Seite.

    reihenfolge[p] ist das Atom der Seite, das an Z-Matrix-Platz p steht.
    Ohne diesen Schritt kaemen die Koordinaten richtig gerechnet, aber den
    falschen Atomen zugeordnet zurueck - und das sieht man einer Kurve nicht
    an, nur der Struktur.
    """
    raus = [None] * len(koord)
    for p, a in enumerate(reihenfolge):
        raus[a] = koord[p]
    return raus


def bilder_lesen_mopac(text, natome):
    """Die .xyz-Datei eines MOPAC-Scans lesen.

    Gleiche Gestalt wie ein Mehrbild-XYZ, nur steht die Energie in der
    Kommentarzeile als "HEAT OF FORMATION =  15.70899 KCAL".
    """
    z = text.split("\n")

    def zeile(k):
        return z[k] if 0 <= k < len(z) else ""

    raus, i = [], 0
    while i < len(z):
        if not z[i].strip().isdigit():
            i += 1
            continue
        n = int(z[i].strip())
        if n != natome:
            i += 1
            continue
        m = re.search(r"HEAT OF FORMATION\s*=\s*(-?\d+\.?\d*)", zeile(i + 1))
        koord = []
        for a in range(n):
            t = zeile(i + 2 + a).split()
            if len(t) < 4:
                break
            koord.append([float(t[1]), float(t[2]), float(t[3])])
        if len(koord) == n:
            raus.append((float(m.group(1)) if m else float("nan"), koord))
        i += 2 + n
    return raus


def xyz_schreiben(symbole, koord):
    return "%d\n\n%s\n" % (len(symbole), "\n".join(
        "%-3s %16.10f %16.10f %16.10f" % (s, k[0], k[1], k[2])
        for s, k in zip(symbole, koord)))


def scan_pruefen(werte, ursache):
    """Hat sich die gescannte Groesse ueberhaupt bewegt?

    Eine flache Linie ist das Schlimmste, was ein Lehrwerkzeug ausgeben kann:
    sie sieht nach einem Ergebnis aus.
    """
    if not werte or (max(werte) - min(werte)) <= 1e-3:
        raise Fehler("Der Scan ist nicht von der Stelle gekommen: alle %d Punkte "
                     "liegen beim selben Wert. %s - ein kleinerer Scanbereich "
                     "hilft." % (len(werte), ursache))


def auskunft():
    """Was dieser Rechner kann, als Text fuer Menschen.

        python3 rechen_kern.py --auskunft

    Gedacht fuer die Fehlersuche auf dem Server: ueber ssh aufgerufen sagt
    es, welche Programme da sind, ob sie starten und wo gesucht wurde. Das
    ist dieselbe Auskunft, die die Seite beim Verbindungstest bekommt - nur
    ohne Passwort, ohne Webserver und ohne Browser dazwischen.

    Achtung: als eigenes Konto aufgerufen sieht es anders aus als aus dem
    CGI heraus, denn das laeuft als Webserverbenutzer und hat ein anderes
    Heimatverzeichnis. Was hier gefunden wird, muss dort noch betretbar sein.
    """
    print("Rechenkern des Molekuelbaukastens")
    try:
        wer = pwd.getpwuid(os.geteuid()).pw_name
    except Exception:
        wer = "?"
    # Der Benutzer ist die erste Frage bei der Fehlersuche auf www2: das CGI
    # laeuft als 'webserv', nicht unter dem eigenen Konto, und sieht deshalb
    # ein anderes Heimatverzeichnis als dieser Aufruf ueber ssh.
    print("  Benutzer:          %s (uid %d)" % (wer, os.geteuid()))
    print("  Diese Datei:       %s" % os.path.abspath(__file__))
    print("  Heimatverzeichnis: %s" % os.path.expanduser("~"))
    print("  Schleuse:          %s" % SCHLEUSE)
    print("  Grenzen:           %d Atome, %d s, %d Scanpunkte, %d Plaetze x %d Kerne"
          % (MAX_ATOME, MAX_SEKUNDEN, MAX_PUNKTE, PLAETZE, KERNE))
    for schluessel, name, pfad, versucht in (
            ("gfn2", "GFN2-xTB (xtb)", XTB, XTB_VERSUCHT),
            ("pm6", "PM6 (MOPAC)", MOPAC, MOPAC_VERSUCHT)):
        print()
        print("  %s" % name)
        laeuft, text = methoden_geprueft()[schluessel]
        if pfad:
            print("    gefunden:  %s" % pfad)
            print("    laeuft:    %s" % ("ja - " + (text or "Fassung unbekannt")
                                         if laeuft else "NEIN - " + text))
        else:
            print("    NICHT GEFUNDEN")
        for teil in suchbericht(versucht).split(" | "):
            print("      %s" % teil)
        if not pfad:
            print("    Einrichten mit deploy/www2/%s-installieren.sh"
                  % ("xtb" if schluessel == "gfn2" else "mopac"))


def main():
    if "--auskunft" in sys.argv[1:]:
        auskunft()
        return
    try:
        roh = sys.stdin.read(4_000_000)      # Deckel gegen aufgeblasene Anfragen
        auftrag = json.loads(roh or "{}")
        if not isinstance(auftrag, dict):
            raise Fehler("Auftrag muss ein JSON-Objekt sein")
        antwort = rechnen(auftrag)
    except Fehler as e:
        antwort = {"ok": False, "fehler": str(e)}
    except subprocess.TimeoutExpired:
        antwort = {"ok": False, "fehler": "Zeitgrenze von %d s ueberschritten" % MAX_SEKUNDEN}
    except Exception as e:                    # nie einen Backtrace nach aussen geben
        antwort = {"ok": False, "fehler": "interner Fehler: %s" % type(e).__name__}
    sys.stdout.write(json.dumps(antwort))


if __name__ == "__main__":
    main()
