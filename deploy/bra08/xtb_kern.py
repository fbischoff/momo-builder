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

import fcntl, json, math, os, re, shutil, subprocess, sys, tempfile, time

HIER = os.path.dirname(os.path.abspath(__file__))


def xtb_suchen():
    """(Programm, Parameterverzeichnis, durchsuchte Pfade).

    Der Kern laeuft auf zwei Rechnern, und dort liegt xtb nicht am selben
    Platz: bra08 hat eine systemweite Installation unter /apps, auf www2 gibt
    es kein root und damit nur eine Kopie im Konto. Gesucht statt fest
    eingetragen - und die durchsuchten Pfade werden mitgeliefert, weil "xtb
    nicht gefunden" ohne sie keine brauchbare Auskunft ist.

    MOLBAU_XTB schlaegt die Suche; das braucht, wer mehrere Fassungen
    nebeneinander hat.
    """
    versucht = []
    kandidaten = [os.environ.get("MOLBAU_XTB"),
                  "/apps/xTB/6.7.1/bin/xtb",
                  os.path.join(HIER, "xtb", "bin", "xtb"),
                  os.path.join(os.path.dirname(HIER), "xtb", "bin", "xtb"),
                  os.path.expanduser("~/xtb/bin/xtb"),
                  shutil.which("xtb")]
    for k in kandidaten:
        if not k or k in versucht:
            continue
        versucht.append(k)
        if os.access(k, os.X_OK):
            # Die Parameterdateien liegen in der Installation neben bin/.
            # xtb bringt zwar eingebaute Werte mit, sucht aber zuerst hier;
            # ein leeres XTBPATH laesst es im Arbeitsverzeichnis stoebern.
            pfad = os.environ.get("MOLBAU_XTBPATH") or \
                   os.path.join(os.path.dirname(os.path.dirname(k)), "share", "xtb")
            return k, pfad, versucht
    return None, None, versucht


XTB, XTBPATH, XTB_VERSUCHT = xtb_suchen()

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


def wert_messen(typ, idx, v):
    """Abstand, Winkel oder Diederwinkel aus Koordinaten (Liste von [x,y,z]).
    Gebraucht fuer die Nachkontrolle, ob ein Scan sich wirklich bewegt hat."""
    def sub(a, b): return [a[k] - b[k] for k in range(3)]
    def dt(a, b):  return sum(a[k] * b[k] for k in range(3))
    def cr(a, b):  return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
    p = [v[i - 1] for i in idx]                 # Atomnummern sind 1-basiert
    if typ == "distance":
        return math.sqrt(dt(sub(p[0], p[1]), sub(p[0], p[1])))
    if typ == "angle":
        u, w = sub(p[0], p[1]), sub(p[2], p[1])
        c = dt(u, w) / math.sqrt(dt(u, u) * dt(w, w))
        return math.degrees(math.acos(max(-1.0, min(1.0, c))))
    b1, b2, b3 = sub(p[1], p[0]), sub(p[2], p[1]), sub(p[3], p[2])
    n1, n2 = cr(b1, b2), cr(b2, b3)
    nb = math.sqrt(dt(b2, b2))
    return math.degrees(math.atan2(dt(cr(n1, n2), [x / nb for x in b2]), dt(n1, n2)))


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


def rechnen(auftrag):
    if not XTB:
        # Die Suchpfade mitliefern: ohne sie ist "xtb fehlt" nicht von "xtb
        # liegt woanders" und nicht von "der Webserverbenutzer darf es nicht
        # ausfuehren" zu unterscheiden.
        raise Fehler("xtb ist auf diesem Rechner nicht ausfuehrbar zu finden. "
                     "Gesucht wurde: " + ", ".join(XTB_VERSUCHT))
    art = str(auftrag.get("auftrag", "sp"))
    if art not in ("sp", "opt", "scan"):
        raise Fehler("unbekannte Auftragsart")

    xyz = atome_pruefen(auftrag.get("atome"))
    natome = int(xyz.split("\n", 1)[0])
    ladung = int(zahl(auftrag.get("ladung", 0), "Ladung", -10, 10))
    uhf = int(zahl(auftrag.get("uhf", 0), "ungepaarte Elektronen", 0, 10))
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

    t_warte = time.time()
    freigeben = platz_belegen()
    gewartet = time.time() - t_warte
    d = tempfile.mkdtemp(prefix="molbau-")
    try:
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
            befehl += ["--gfn", "2", "--chrg", str(ladung), "--uhf", str(uhf)]
            lauf = subprocess.run(befehl, cwd=d, env=umgebung, capture_output=True,
                                  text=True, timeout=max(5, frist))
            energien = re.findall(r"TOTAL ENERGY\s+(-?\d+\.\d+)", lauf.stdout)
            if not energien:
                zeilen = [z for z in lauf.stdout.splitlines() if z.strip()][-8:]
                raise Fehler("xtb ist gescheitert: " + " | ".join(zeilen)[-400:])
            return float(energien[-1]), lesen(os.path.join(d, "xtbopt.xyz"))

        ergebnis = {"ok": True, "art": art, "wartezeit": round(gewartet, 2)}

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
            if not werte or (max(werte) - min(werte)) <= 1e-3:
                raise Fehler(
                    "Der Scan ist nicht von der Stelle gekommen: alle %d Punkte "
                    "liegen beim selben Wert. Die Zwangsfeder (%.1f) ist zu "
                    "schwach fuer die Barriere, gegen die sie zieht - ein "
                    "kleinerer Scanbereich oder eine steifere Feder hilft."
                    % (len(werte), FEDER))

            # Die Elementsymbole einmal aus der hingeschickten Geometrie holen.
            # xtbscan.log traegt sie zwar auch, aber die Reihenfolge der Atome
            # ist unsere - sie muss es sein, sonst zeigt die Seite die
            # zurueckkommenden Koordinaten den falschen Atomen zu.
            symbole = [z.split()[0] for z in xyz.split("\n")[2:2 + natome]]
            ergebnis["trajektorie"] = "".join(
                "%d\n energy: %.12f   ist: %.6f\n%s\n"
                % (natome, e, ist,
                   "\n".join("%-3s %16.10f %16.10f %16.10f"
                             % (symbole[n], q[0], q[1], q[2])
                             for n, q in enumerate(k)))
                for (e, k), ist in zip(bilder, werte))
            ergebnis["energie"] = bilder[-1][0]
            geo = os.path.join(d, "xtbopt.xyz")
            ergebnis["geometrie"] = lesen(geo)
        else:
            eingabe = eingabe_bauen(zwaenge)
            e, neu_geo = einmal(xyz, eingabe, "--grad" if art == "sp" else "--opt",
                                MAX_SEKUNDEN)
            ergebnis["energie"] = e
            if art == "opt":
                ergebnis["geometrie"] = neu_geo

        ergebnis["sekunden"] = round(time.time() - t0, 2)
        ergebnis["bindungsordnungen"] = wbo_lesen(os.path.join(d, "wbo"))
        return ergebnis
    finally:
        shutil.rmtree(d, ignore_errors=True)
        freigeben()


def main():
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
