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
# Welche Methoden der Dienst anbietet. GFN2-xTB ist abgeschaltet: seine
# geschlossenschalige Rechnung springt an Bindungsbruechen zwischen zwei
# Loesungen (verdrilltes Ethen bei 90 Grad: 63 oder 68 kcal/mol, je nach
# Vorgeschichte), und einen UHF-Singulett, der das auffinge, hat xtb nicht.
# PM6 mit UHF-Singulett deckt dieselben Lehrbeispiele ab und ist dort glatt.
# Der Code bleibt; MOLBAU_METHODEN=gfn2,pm6 schaltet xtb wieder ein.
METHODEN_AN = [m.strip() for m in os.environ.get("MOLBAU_METHODEN", "pm6").split(",")
               if m.strip() in ("gfn2", "pm6")]


def methoden():
    return {"gfn2": bool(XTB) and "gfn2" in METHODEN_AN,
            "pm6": bool(MOPAC) and "pm6" in METHODEN_AN}


def mit_xtb(text):
    """Den Verweis auf xtb nur anhaengen, wenn es xtb hier auch gibt."""
    return text + " Mit GFN2-xTB geht es." if "gfn2" in METHODEN_AN else text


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
        if schluessel not in METHODEN_AN:
            raus[schluessel] = (False, "auf diesem Dienst abgeschaltet")
            continue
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
# Frequenzen kosten mehr als alles andere: beide Programme bilden die
# Hesse-Matrix numerisch, aus 6N Gradienten. Bei 100 Atomen sind das 600
# Rechnungen in einem Auftrag - auf www2 mit einem Thread und einer Minute
# ist das zu viel. Einstellbar, weil bra08 mehr vertraegt.
MAX_ATOME_FREQ = int(os.environ.get("MOLBAU_ATOME_FREQ", "60"))

# Implizite Loesungsmittel. Schluessel -> (Name fuer xtb --alpb,
# Dielektrizitaetskonstante fuer MOPAC EPS=). Nur diese Liste: der Name geht
# als Argument an xtb, und auf eine Kommandozeile kommt nichts, was nicht
# hier steht. Die Seite fuehrt dieselben Schluessel.
#
# Die beiden Modelle sind nicht dasselbe: ALPB (xtb) ist ein linearisiertes
# Poisson-Boltzmann-Modell mit eigens an GFN2 angepassten Parametern je
# Loesungsmittel, COSMO (MOPAC) ein Leiter-Kontinuum, das nur die
# Dielektrizitaetskonstante kennt. Toluol und Benzol sind fuer COSMO damit
# fast dasselbe, fuer ALPB nicht.
LOESUNGSMITTEL = {
    "wasser":        ("water",        78.36),
    "dmso":          ("dmso",         46.83),
    "acetonitril":   ("acetonitrile", 35.69),
    "methanol":      ("methanol",     32.61),
    "ethanol":       ("ethanol",      24.85),
    "aceton":        ("acetone",      20.49),
    "dichlormethan": ("ch2cl2",        8.93),
    "thf":           ("thf",           7.43),
    "chloroform":    ("chcl3",         4.71),
    "toluol":        ("toluene",       2.37),
    "benzol":        ("benzene",       2.27),
    "hexan":         ("hexane",        1.88),
}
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

# Mittlere Atommassen in u, in der Reihenfolge der Ordnungszahl. Gebraucht,
# um massengewichtete Normalkoordinaten in kartesische Auslenkungen
# umzurechnen - xtb schreibt in g98.out die massengewichteten, obwohl das
# Gaussian-Format kartesische verspricht (nachgemessen an der Biegeschwingung
# des Wassers: O/H = 0.49 statt 0.12, und der Impuls bliebe nicht erhalten).
MASSEN = dict(zip("""H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr
Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb
Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt
Au Hg Tl Pb Bi Po At Rn""".split(), [
    1.008, 4.0026, 6.94, 9.0122, 10.81, 12.011, 14.007, 15.999, 18.998, 20.180,
    22.990, 24.305, 26.982, 28.085, 30.974, 32.06, 35.45, 39.948, 39.098, 40.078,
    44.956, 47.867, 50.942, 51.996, 54.938, 55.845, 58.933, 58.693, 63.546, 65.38,
    69.723, 72.630, 74.922, 78.971, 79.904, 83.798, 85.468, 87.62, 88.906, 91.224,
    92.906, 95.95, 97.0, 101.07, 102.91, 106.42, 107.87, 112.41, 114.82, 118.71,
    121.76, 127.60, 126.90, 131.29, 132.91, 137.33, 138.91, 140.12, 140.91, 144.24,
    145.0, 150.36, 151.96, 157.25, 158.93, 162.50, 164.93, 167.26, 168.93, 173.05,
    174.97, 178.49, 180.95, 183.84, 186.21, 190.23, 192.22, 195.08, 196.97, 200.59,
    204.38, 207.2, 208.98, 209.0, 210.0, 222.0]))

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


def gleichschritt_pruefen(roh, nr, zwaenge):
    """Bedingungen, die beim Scan im Gleichschritt mitlaufen: dieselben Werte
    wie die gescannte, an jedem Punkt.

    Wozu: ein einzelner Diederwinkel H-C-C-H dreht ein Ethen nicht. Beide
    Programme halten ihn ein, indem sie das eine H aus der Ebene biegen und
    den Rest stehen lassen - der andere Dieder H-C-C-H bleibt bei 0 Grad, die
    Winkelsumme am C faellt auf 332 Grad, und bei 140 bis 150 Grad springt der
    Weg auf den anderen Ast: 40 bis 60 kcal/mol in einem Schritt, bei RHF,
    und UHF gleichermassen (nachgemessen). Die Verdrillung ist erst
    mit dem zweiten Dieder um dieselbe Bindung festgelegt.

    Deshalb nur Diederwinkel, und nur solche um dieselbe mittlere Bindung.
    Andere Paare im Gleichschritt zu fahren mag xtb koennen; was es bedeutet,
    waere aber Zufall. Die Atomfolge wird auf j-k der gescannten ausgerichtet
    (ein Dieder ist rueckwaerts gelesen derselbe).
    """
    if not roh:
        return []
    if not isinstance(roh, list) or len(roh) > 3:
        raise Fehler("hoechstens drei Bedingungen im Gleichschritt")
    name, idx, _w = zwaenge[nr]
    if name != "dihedral":
        raise Fehler("Im Gleichschritt laufen nur Diederwinkel mit.")
    raus = []
    for k in roh:
        if not isinstance(k, int) or not (0 <= k < len(zwaenge)) or k == nr or k in raus:
            raise Fehler("Gleichschritt verweist auf keine passende Bedingung")
        n2, i2, w2 = zwaenge[k]
        if n2 != "dihedral":
            raise Fehler("Im Gleichschritt laufen nur Diederwinkel mit.")
        if i2[1:3] == idx[2:0:-1]:
            i2 = list(reversed(i2))
        if i2[1:3] != idx[1:3]:
            raise Fehler("Im Gleichschritt laufen nur Diederwinkel um dieselbe "
                         "Bindung mit.")
        if i2[0] == idx[0] or i2[3] == idx[3]:
            raise Fehler("Der mitlaufende Diederwinkel braucht zwei andere "
                         "Endatome als der gescannte.")
        zwaenge[k] = (n2, i2, w2)
        raus.append(k)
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


# --- Eigenschaften: Dipol, Ladungen, Schwingungen ----------------------------
def xtb_dipol(text):
    """[x, y, z, Betrag] in Debye, oder None.

    xtb druckt den Dipol bei jedem Lauf, zweimal: "q only" ist nur der Anteil
    der Punktladungen, "full" der ganze. Genommen wird der letzte Block -
    bei einer Optimierung gehoert er zur Endgeometrie.

    Vorsicht mit der Kopfzeile "x y z tot (Debye)": in Debye ist nur der
    Betrag. Die Komponenten stehen in atomaren Einheiten (e a0) - beim
    Wasser 0.894 neben 2.271, und 0.894 * 2.5417 = 2.271.
    """
    teil = text.rsplit("molecular dipole:", 1)
    if len(teil) < 2:
        return None
    m = re.search(r"full:\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)",
                  teil[1])
    if not m:
        return None
    return [round(float(m.group(k)) * DEBYE_JE_AU, 3) for k in (1, 2, 3)] + [float(m.group(4))]


DEBYE_JE_AU = 2.541746


def ladungen_lesen(pfad, natome):
    """Die Datei charges: eine Ladung je Zeile, in Eingabereihenfolge."""
    try:
        q = [float(z.split()[0]) for z in (lesen(pfad) or "").splitlines() if z.strip()]
    except ValueError:
        return None
    return [round(x, 4) for x in q] if len(q) == natome else None


def mode_normieren(verschiebung):
    """Ein Normalmode als [[dx,dy,dz], ...], groesste Atomauslenkung 1.

    Die beiden Programme normieren verschieden - xtb kartesisch auf 1,
    MOPAC massengewichtet. Fuer die Seite zaehlt nur die Gestalt, die
    Amplitude stellt sie selbst ein; so sieht dieselbe Schwingung aus
    beiden Quellen gleich gross aus.
    """
    groesste = max(math.sqrt(dt(d, d)) for d in verschiebung) or 1.0
    return [[round(x / groesste, 4) for x in d] for d in verschiebung]


def g98_lesen(text, symbole):
    """g98.out von xtb --hess in [{freq, ir, mode}, ...].

    Gaussian-Format: je drei Schwingungen ein Block, erst die Kopfzeilen
    ("Frequencies --", "IR Inten --"), dann eine Zeile je Atom mit drei mal
    x y z. Translation und Rotation hat xtb schon herausgenommen.
    Imaginaere Frequenzen stehen dort negativ, und so bleiben sie.

    Die Vektoren sind massengewichtet (siehe MASSEN) und werden hier durch
    die Wurzel der Masse geteilt.
    """
    natome = len(symbole)
    wurzel = [math.sqrt(MASSEN[x]) for x in symbole]
    z = text.split("\n")
    raus, i = [], 0
    while i < len(z):
        if not z[i].strip().startswith("Frequencies --"):
            i += 1
            continue
        freq = [float(x) for x in z[i].split("--", 1)[1].split()]
        ir, j = [], i + 1
        while j < len(z) and not z[j].strip().startswith("Atom"):
            if z[j].strip().startswith("IR Inten"):
                ir = [float(x) for x in z[j].split("--", 1)[1].split()]
            j += 1
        moden = [[] for _ in freq]
        for a in range(natome):
            t = z[j + 1 + a].split() if j + 1 + a < len(z) else []
            if len(t) != 2 + 3 * len(freq):
                moden = None                 # abgeschnitten: Block verwerfen
                break
            for k in range(len(freq)):
                moden[k].append([float(x) / wurzel[a] for x in t[2 + 3*k:5 + 3*k]])
        if moden:
            for k, f in enumerate(freq):
                raus.append({"freq": round(f, 2),
                             "ir": round(ir[k], 4) if k < len(ir) else None,
                             "mode": mode_normieren(moden[k])})
        i = j + 1 + natome
    return raus


def xtb_thermo(text):
    """Nullpunktsenergie und freie Enthalpie (RRHO, 298.15 K) in Hartree."""
    raus = {}
    for name, muster in (("nullpunkt", r"zero point energy\s+(-?\d+\.\d+)"),
                         ("g", r"TOTAL FREE ENERGY\s+(-?\d+\.\d+)"),
                         ("imaginaer", r"# imaginary freq\.\s+(\d+)")):
        m = re.findall(muster, text)
        if m:
            raus[name] = int(m[-1]) if name == "imaginaer" else float(m[-1])
    return raus


def gestreckt(koord):
    """Liegen alle Atome auf einer Geraden? Dann gibt es 3N-5 Schwingungen."""
    if len(koord) <= 2:
        return True
    a = koord[0]
    b = max(koord[1:], key=lambda p: abstand(a, p))
    achse = sub(b, a)
    lang = betrag(achse)
    return all(betrag(cr(sub(p, a), achse)) / lang < 1e-3 for p in koord)


def jacobi(a):
    """Eigenwerte und -vektoren (Spalten) einer kleinen symmetrischen Matrix.

    Ohne numpy, siehe oben. Gebraucht fuer 4x4 (Drehung) und fuer die
    Trennung von Schwingung und Starrkoerperbewegung - beides klein.
    """
    n = len(a)
    a = [r[:] for r in a]
    v = [[float(i == j) for j in range(n)] for i in range(n)]
    for _durchgang in range(100):
        aus = sum(a[i][j] ** 2 for i in range(n) for j in range(n) if i != j)
        if aus < 1e-22:
            break
        for p in range(n):
            for q in range(p + 1, n):
                if abs(a[p][q]) < 1e-300:
                    continue
                th = (a[q][q] - a[p][p]) / (2 * a[p][q])
                t = (1.0 if th >= 0 else -1.0) / (abs(th) + math.sqrt(th * th + 1))
                c = 1 / math.sqrt(t * t + 1)
                s = t * c
                for k in range(n):
                    akp, akq = a[k][p], a[k][q]
                    a[k][p], a[k][q] = c * akp - s * akq, s * akp + c * akq
                for k in range(n):
                    apk, aqk = a[p][k], a[q][k]
                    a[p][k], a[q][k] = c * apk - s * aqk, s * apk + c * aqk
                for k in range(n):
                    vkp, vkq = v[k][p], v[k][q]
                    v[k][p], v[k][q] = c * vkp - s * vkq, s * vkp + c * vkq
    return [a[i][i] for i in range(n)], v


def drehung_finden(von, nach):
    """Drehmatrix R mit nach_i - Schwerpunkt ~ R (von_i - Schwerpunkt).

    Horns Quaternionenverfahren: der Eigenvektor zum groessten Eigenwert
    einer 4x4-Matrix ist die beste Drehung. Gebraucht, weil MOPAC fuer
    FORCE das Molekuel in seine Hauptachsen dreht - die Schwingungen kaemen
    sonst in einem anderen Koordinatensystem zurueck als das Molekuel der
    Seite, und die Pfeile zeigten ins Leere. NOREOR verhindert das Drehen,
    verdirbt aber die Abtrennung von Translation und Rotation (nachgemessen:
    Wasser bekam sechs "Schwingungen" bei -9000 cm-1).
    """
    n = len(von)
    cv = [sum(p[k] for p in von) / n for k in range(3)]
    cn = [sum(p[k] for p in nach) / n for k in range(3)]
    S = [[sum((von[i][x] - cv[x]) * (nach[i][y] - cn[y]) for i in range(n))
          for y in range(3)] for x in range(3)]
    (xx, xy, xz), (yx, yy, yz), (zx, zy, zz) = S
    N = [[xx + yy + zz, yz - zy, zx - xz, xy - yx],
         [yz - zy, xx - yy - zz, xy + yx, zx + xz],
         [zx - xz, xy + yx, -xx + yy - zz, yz + zy],
         [xy - yx, zx + xz, yz + zy, -xx - yy + zz]]
    w, v = jacobi(N)
    k = max(range(4), key=lambda i: w[i])
    q0, qx, qy, qz = (v[i][k] for i in range(4))
    return [[q0*q0 + qx*qx - qy*qy - qz*qz, 2*(qx*qy - q0*qz), 2*(qx*qz + q0*qy)],
            [2*(qy*qx + q0*qz), q0*q0 - qx*qx + qy*qy - qz*qz, 2*(qy*qz - q0*qx)],
            [2*(qz*qx - q0*qy), 2*(qz*qy + q0*qx), q0*q0 - qx*qx - qy*qy + qz*qz]]


def drehen(R, d):
    return [sum(R[i][k] * d[k] for k in range(3)) for i in range(3)]


def aux_lesen(text):
    """MOPACs .aux-Datei in {SCHLUESSEL: [Werte]}.

    Die Datei ist fuer Programme gedacht: "NAME:EINHEIT[anzahl]=" und dann
    die Werte, notfalls ueber mehrere Zeilen, bis zum naechsten Namen.
    Zahlen in Fortran-Schreibweise (0.5D+01). Was keine Zahl ist, bleibt Text.
    """
    raus, schluessel = {}, None
    for zeile in text.split("\n"):
        if zeile.strip().startswith("#"):
            continue
        m = re.match(r"^\s*([A-Z][A-Z0-9_.]*)(?::[^\[=]*)?(?:\[\d+\])?=(.*)$", zeile)
        if m:
            schluessel, rest = m.group(1), m.group(2)
            raus[schluessel] = []
        elif schluessel is None:
            continue
        else:
            rest = zeile
        for t in rest.split():
            try:
                raus[schluessel].append(float(t.replace("D", "E")))
            except ValueError:
                raus[schluessel].append(t)
    return raus


# --- Optimierungsverlauf -----------------------------------------------------
# Beide Programme schreiben je Optimierungszyklus Energie, Gradientennorm und
# Geometrie mit: MOPAC mit AUX in die .aux-Datei (HEAT_OF_FORM_UPDATED,
# GRADIENT_NORM_UPDATED, ATOM_X_UPDATED), xtb nach xtbopt.log. Die Seite
# zeigt daraus dieselbe Kurve wie beim Kraftfeld - mit anklickbaren Punkten.
#
# Gedeckelt, weil die Antwort sonst mit der Atomzahl mal der Zyklenzahl
# waechst: bei 100 Atomen und 300 Zyklen waeren es 900 kB. Ausgeduennt wird
# gleichmaessig, der erste und der letzte Zyklus bleiben immer.
MAX_VERLAUF = 120


def aux_verlauf(text, natome):
    """[(Bildungsenthalpie, Gradientennorm, [[x,y,z], ...]), ...] je Zyklus.

    Die Schluessel kommen je Zyklus wieder; aux_lesen() behielte nur den
    letzten. Deshalb wird erst an HEAT_OF_FORM_UPDATED zerlegt.
    """
    raus = []
    for teil in re.split(r"(?m)^\s*(?=HEAT_OF_FORM_UPDATED)", text)[1:]:
        a = aux_lesen(teil)
        e = [x for x in a.get("HEAT_OF_FORM_UPDATED", []) if isinstance(x, float)]
        g = [x for x in a.get("GRADIENT_NORM_UPDATED", []) if isinstance(x, float)]
        x = [v for v in a.get("ATOM_X_UPDATED", []) if isinstance(v, float)]
        if not e or len(x) != 3 * natome:
            continue                      # abgeschnitten: Zyklus verwerfen
        raus.append((e[0], g[0] if g else None, [x[3*i:3*i + 3] for i in range(natome)]))
    return raus


def xtb_verlauf(text, natome):
    """Dasselbe aus xtbopt.log: Mehrbild-XYZ, "energy: ... gnorm: ..." als
    Kommentar. Die Gradientennorm steht in Eh/a0."""
    bilder = bilder_lesen(text, natome)
    gnorm = [float(x) for x in re.findall(r"gnorm:\s*(\d+\.\d+)", text)]
    if len(gnorm) != len(bilder):
        gnorm = [None] * len(bilder)
    return [(e, g, k) for (e, k), g in zip(bilder, gnorm)]


def verlauf_packen(zyklen, reihenfolge=None):
    """Fuer die Antwort: hoechstens MAX_VERLAUF Zyklen, Schritt 1-basiert.
    reihenfolge: bei einer Z-Matrix die Platzbelegung, siehe zurueck_ordnen."""
    n = len(zyklen)
    if not n:
        return []
    if n <= MAX_VERLAUF:
        wahl = list(range(n))
    else:
        wahl = sorted({round(i * (n - 1) / (MAX_VERLAUF - 1)) for i in range(MAX_VERLAUF)})
    raus = []
    for i in wahl:
        e, g, k = zyklen[i]
        if reihenfolge:
            k = zurueck_ordnen(k, reihenfolge)
        raus.append({"schritt": i + 1, "energie": e, "gradient": g,
                     "koord": [round(v, 5) for p in k for v in p]})
    return raus


def starrkoerper(koord, massen):
    """Orthonormale Basis der Translationen und Rotationen, massengewichtet."""
    n = len(koord)
    M = sum(massen)
    c = [sum(massen[i] * koord[i][k] for i in range(n)) / M for k in range(3)]
    roh = []
    for k in range(3):
        roh.append([math.sqrt(massen[i]) * (1.0 if j == k else 0.0)
                    for i in range(n) for j in range(3)])
    for k in range(3):
        e = [0.0, 0.0, 0.0]
        e[k] = 1.0
        roh.append([math.sqrt(massen[i]) * cr(e, sub(koord[i], c))[j]
                    for i in range(n) for j in range(3)])
    basis = []
    for v in roh:                                  # Gram-Schmidt
        for b in basis:
            s = sum(x * y for x, y in zip(v, b))
            v = [x - s * y for x, y in zip(v, b)]
        lang = math.sqrt(sum(x * x for x in v))
        if lang > 1e-6:                            # gestreckt: eine Rotation weniger
            basis.append([x / lang for x in v])
    return basis


def mopac_schwingungen(aux, koord):
    """Schwingungen aus der .aux-Datei, im Koordinatensystem der Seite.

    Drei Dinge sind dabei nicht so, wie man sie erwartet (alles am Wasser
    und Ethan nachgemessen):

    - MOPAC listet alle 3N Eigenwerte, die sechs fuer Translation und
      Rotation eingeschlossen. Getrennt wird nach der Gestalt, nicht nach dem
      Betrag: abseits eines stationaeren Punktes liegen die Rotationen bei
      einigen hundert cm-1, mitten zwischen echten Schwingungen.
    - NORMAL_MODES ist massengewichtet. Die kartesische Auslenkung ist der
      Vektor geteilt durch die Wurzel der Masse - ohne das schwingt in
      C-H-Moden der Kohlenstoff mehr als der Wasserstoff.
    - Das Molekuel ist dabei in seine Hauptachsen gedreht
      (ORIENTATION_ATOM_X); zurueckgedreht wird mit drehung_finden().

    Die Intensitaet: MOPAC gibt ein Uebergangsdipolmoment, keine
    Absorption in km/mol. Proportional zur Absorption ist Frequenz mal
    dessen Quadrat; zurueck geht das auf das staerkste Band = 100 bezogen,
    mit der Einheit "relativ".
    """
    n = len(koord)
    n3 = 3 * n
    freq = [x for x in aux.get("VIB._FREQ", []) if isinstance(x, float)]
    roh = [x for x in aux.get("NORMAL_MODES", []) if isinstance(x, float)]
    massen = [x for x in aux.get("ISOTOPIC_MASSES", []) if isinstance(x, float)]
    lage = [x for x in aux.get("ORIENTATION_ATOM_X", []) if isinstance(x, float)]
    tdip = [x for x in aux.get("VIB._T_DIP", []) if isinstance(x, float)]
    if not freq or len(roh) != len(freq) * n3 or len(massen) != n or len(lage) != n3:
        return None
    lage = [lage[3*i:3*i + 3] for i in range(n)]
    basis = starrkoerper(lage, massen)
    moden = []
    for k, f in enumerate(freq):
        v = roh[k * n3:(k + 1) * n3]
        lang = math.sqrt(sum(x * x for x in v)) or 1.0
        v = [x / lang for x in v]
        anteil = sum(sum(x * y for x, y in zip(v, b)) ** 2 for b in basis)
        moden.append((anteil, k, f, v))
    # Die Starrkoerperbewegungen sind die mit dem groessten Anteil daran.
    zahl_starr = 5 if gestreckt(koord) else 6
    moden.sort(key=lambda t: -t[0])
    echt = sorted(moden[zahl_starr:], key=lambda t: t[2])
    R = drehung_finden(lage, koord)
    raus = []
    for _anteil, k, f, v in echt:
        d = [drehen(R, [v[3*i + j] / math.sqrt(massen[i]) for j in range(3)])
             for i in range(n)]
        raus.append({"freq": round(f, 2),
                     "ir": abs(f) * tdip[k] ** 2 if k < len(tdip) else None,
                     "mode": mode_normieren(d)})
    staerkste = max([s["ir"] for s in raus if s["ir"] is not None] or [0])
    for s in raus:
        if s["ir"] is not None:
            s["ir"] = round(100.0 * s["ir"] / staerkste, 2) if staerkste else 0.0
    return raus, R


def mopac_dipol(text):
    """[x, y, z, Betrag] in Debye aus der SUM-Zeile der letzten Dipoltabelle."""
    m = re.findall(r"^\s*SUM\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)",
                   text, re.M)
    return [float(x) for x in m[-1]] if m else None


def mopac_ladungen(text, natome):
    """Die letzte Tabelle NET ATOMIC CHARGES, in der Reihenfolge der Eingabe.

    Bei einer Z-Matrix-Eingabe ist das die Z-Matrix-Reihenfolge - der
    Aufrufer ordnet dann zurueck.
    """
    teil = text.rsplit("NET ATOMIC CHARGES", 1)
    if len(teil) < 2:
        return None
    q = []
    for zeile in teil[1].split("\n")[1:]:
        t = zeile.split()
        if len(t) >= 3 and t[0].isdigit():
            try:
                q.append(round(float(t[2]), 4))
            except ValueError:
                break
        elif q:
            break
    return q if len(q) == natome else None


def mopac_s2(text):
    """<S**2> eines UHF-Laufs, oder None. 0 heisst: die Symmetrie ist nicht
    gebrochen, und UHF ist dasselbe wie RHF geblieben."""
    m = re.findall(r"\(S\*\*2\)\s*=\s*(-?\d+\.\d+)", text)
    return float(m[-1]) if m else None


# Wann eine Geometrie stationaer ist, entscheidet eine Zahl je Programm - und
# zwar dieselbe, mit der dessen Optimierer aufhoert. Waeren es zwei, bekaeme
# man nach einer ordentlich konvergierten Optimierung zu hoeren, die Geometrie
# sei kein stationaerer Punkt (oder umgekehrt keinen Hinweis, wo einer
# hingehoert). Beide Programme rechnen die Hesse-Matrix, wo man sie hinstellt;
# abseits eines stationaeren Punktes sehen die Frequenzen trotzdem plausibel
# aus, und das ist das Gefaehrliche.
#
# xtb: Optimierungsstufe "normal", Kriterium 1e-3 Eh/a0 auf die Norm des
# kartesischen Gradienten - xtb druckt es beim Optimieren als
# "grad. convergence" und meldet in --hess dieselbe Groesse als GRADIENT NORM
# (nachgemessen: Ethanol 0.000459 nach --opt, 0.000459 in --hess).
#
# MOPAC: GNORM ausdruecklich gesetzt, statt das Kriterium PRECISE zu
# ueberlassen - das druckt MOPAC nirgends aus, und eine Zahl, die man nicht
# kennt, kann man nicht zweimal verwenden. 0.05 kcal/mol/A liegt nahe bei dem,
# was PRECISE ergab (0.001 bis 0.03), und FORCE misst danach mit
# GRADIENT_NORM dieselbe Norm (nachgemessen: GNORM=0.1 gibt 0.07 bis 0.09).
XTB_OPT_STUFE = "normal"
MOPAC_GNORM = 0.05
STATIONAER = {"Eh": 1e-3, "kcal/mol": MOPAC_GNORM}   # Eh/a0 bzw. kcal/mol/A


def hinweis_gradient(norm, einheit):
    if norm is None or norm < STATIONAER[einheit]:
        return None
    e = "Eh/a0" if einheit == "Eh" else "kcal/mol/A"
    return ("Die Geometrie ist kein stationaerer Punkt (Gradient %.2g %s, der "
            "Optimierer hoert bei %.2g auf). Die Frequenzen gelten nur an einem "
            "Minimum oder Sattelpunkt - erst mit derselben Methode optimieren."
            % (norm, e, STATIONAER[einheit]))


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


def zmatrix_bauen(symbole, koord, fest, partner=None):
    """(Reihenfolge, Zeilen) - Z-Matrix, in der die Bedingung ein Eintrag ist.

    fest sind die 2, 3 oder 4 Atomindizes der Bedingung (0-basiert) in der
    Reihenfolge i, j, k, l. Reihenfolge[p] ist das Atom, das an Z-Matrix-Platz
    p steht - damit wird alles, was MOPAC zurueckgibt, wieder in die
    Reihenfolge der Seite gebracht.

    partner = (m, n): ein zweiter Dieder m-j-k-n um dieselbe Bindung, der beim
    Scan im Gleichschritt mitlaufen soll. Dann kommen m und n gleich hinter
    die Bedingung, mit festen Bezuegen: m an j, k, i und n an k, j, m. Der
    Eintrag von n ist damit der Dieder n-k-j-m, also m-j-k-n rueckwaerts - und
    den kann MOPAC per SYMMETRY dem Eintrag von i gleichsetzen.

    m bezieht sich auf i, sein Geschwister am selben Atom, und nicht auf l am
    anderen Ende: so dreht es sich mit, wenn der Scan i weiterrueckt, und
    jeder Punkt beginnt mit einer ganz gedrehten Gruppe statt mit einem
    zurueckgelassenen Atom, das der Optimierer erst nachholen muss.
    """
    m = len(fest)
    reihenfolge = list(reversed(fest))
    bezug = {}
    if partner:
        pm, pn = partner
        i, j, k, l = fest
        reihenfolge += [pm, pn]
        bezug = {pm: (j, k, i), pn: (k, j, pm)}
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
        elif a in bezug:
            A, B, C = bezug[a]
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
            raise Fehler(mit_xtb("Die Bedingung laeuft ueber ein gestrecktes Stueck "
                         "des Molekuels (Winkel %.1f Grad). Dort ist sie nicht "
                         "definiert - PM6 haelt Bedingungen hart und braucht "
                         "dafuer eine Z-Matrix." % z["w"]))


def mopac_eingabe(kopf, titel, zeilen, freigabe, symmetrie=()):
    """MOPAC-Eingabe aus Z-Matrix-Zeilen. freigabe(p, feld) -> 0, 1 oder -1.

    symmetrie: (Bezugsplatz, Funktion, abhaengiger Platz), 1-basiert, als
    SYMMETRY-Block hinter der Geometrie. Funktion 3 heisst: der Dieder des
    abhaengigen Atoms ist der des Bezugsatoms.
    """
    aus = [kopf, " " + titel, ""]
    for p, z in enumerate(zeilen):
        aus.append(" %-3s %14.8f %2d %14.8f %2d %14.8f %2d %4d %4d %4d"
                   % (z["sym"], z["r"], freigabe(p, "r"),
                      z["w"], freigabe(p, "w"), z["d"], freigabe(p, "d"),
                      z["ra"], z["rb"], z["rc"]))
    if symmetrie:
        aus.append("")
        aus += [" %d %d %d" % t for t in symmetrie]
        aus.append("")
    return "\n".join(aus) + "\n"


def mopac_kopf(ladung, multiplizitaet, zusatz="", eps=None, uhf_singulett=False):
    """Die Schluesselwortzeile.

    PRECISE, weil die Voreinstellung fuer einen Scan zu locker ist: benachbarte
    Punkte unterscheiden sich um Bruchteile einer kcal/mol, und eine Kurve aus
    ungleich genau konvergierten Punkten hat Stufen, die wie Physik aussehen.
    """
    teile = ["PM6", "PRECISE"]
    if ladung:
        teile.append("CHARGE=%d" % ladung)
    if multiplizitaet > 1:
        teile.append("UHF")
        teile.append(MULTIPLIZITAET[multiplizitaet])
    elif uhf_singulett:
        # UHF ohne Multiplizitaet ist der UHF-Singulett. Ob die Symmetrie
        # bricht, entscheidet MOPAC selbst - beim H2 tut es das ab etwa
        # 1.2 A (nachgemessen: <S**2> 0 bei 0.74 A, 0.95 bei 2 A, 1.00 bei
        # 5 A), und genau das ist die Dissoziationskurve, die RHF nicht kann.
        teile.append("UHF")
    if eps:
        # COSMO. Nur die Dielektrizitaetskonstante, kein Loesungsmittelname -
        # mehr kennt das Modell nicht.
        teile.append("EPS=%.2f" % eps)
    if zusatz:
        teile.append(zusatz)
    return " ".join(teile)


def mopac_kartesisch(kopf, titel, symbole, koord, beweglich, einzelpunkt=None):
    """Kartesische Eingabe. Ohne Bewegung ist es ein Einzelpunkt (1SCF) -
    ausser fuer FORCE, das selbst entscheidet, wie oft es rechnet."""
    if einzelpunkt is None:
        einzelpunkt = not beweglich
    aus = [kopf + (" XYZ 1SCF" if einzelpunkt else " XYZ"), " " + titel, ""]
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
    if art not in ("sp", "opt", "scan", "freq"):
        raise Fehler("unbekannte Auftragsart")

    methode = str(auftrag.get("methode", "gfn2")).lower()
    if methode not in ("gfn2", "pm6"):
        raise Fehler("unbekannte Methode")
    if methode not in METHODEN_AN:
        raise Fehler("%s ist auf diesem Dienst abgeschaltet."
                     % ("GFN2-xTB" if methode == "gfn2" else "PM6"))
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
    uhf_singulett = bool(auftrag.get("uhf_singulett"))
    zwaenge = zwaenge_pruefen(auftrag.get("zwaenge"), natome)

    loesung = auftrag.get("loesungsmittel")
    if loesung in (None, "", "gas"):
        loesung = None
    elif not isinstance(loesung, str) or loesung not in LOESUNGSMITTEL:
        raise Fehler("unbekanntes Loesungsmittel")

    if uhf_singulett and methode != "pm6":
        # Nachgemessen statt angenommen: xtb --tblite --spinpol mit null
        # ungepaarten Elektronen bleibt beim H2 auf der geschlossenschaligen
        # Loesung (5 A: dieselbe Energie mit und ohne). Ein Schalter, der
        # nichts aendert, waere schlimmer als keiner.
        raise Fehler("Einen UHF-Singulett gibt es hier nur mit PM6 - xtb "
                     "bricht die Spinsymmetrie nicht.")

    if art == "freq":
        if natome < 2:
            raise Fehler("Ein einzelnes Atom hat keine Schwingungen.")
        if natome > MAX_ATOME_FREQ:
            raise Fehler("Frequenzen hoechstens fuer %d Atome: die Hesse-Matrix "
                         "wird numerisch gebildet, aus 6N Gradienten - bei %d "
                         "Atomen %d Rechnungen in einem Auftrag."
                         % (MAX_ATOME_FREQ, natome, 6 * natome))

    scan = None
    if art == "scan":
        s = auftrag.get("scan") or {}
        nr = s.get("nr", 0)
        if not isinstance(nr, int) or not (0 <= nr < len(zwaenge)):
            raise Fehler("Scan verweist auf keine vorhandene Bedingung")
        punkte = int(zahl(s.get("punkte", 10), "Punktzahl", 2, MAX_PUNKTE))
        scan = {"nr": nr, "punkte": punkte,
                "von": zahl(s.get("von"), "Scananfang", -1e3, 1e3),
                "bis": zahl(s.get("bis"), "Scanende", -1e3, 1e3),
                "mit": gleichschritt_pruefen(s.get("gleichschritt"), nr, zwaenge)}

    auf = {"art": art, "xyz": xyz, "natome": natome, "ladung": ladung,
           "uhf": uhf, "uhf_singulett": uhf_singulett,
           "loesung": LOESUNGSMITTEL[loesung] if loesung else None,
           "zwaenge": zwaenge, "scan": scan,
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
                         "loesungsmittel": loesung,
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
    letzter = {"text": ""}           # stdout des letzten Laufs, fuer die Eigenschaften

    def einmal(geometrie, eingabe, modus, frist):
        """Ein xtb-Aufruf. Liefert (energie, neue Geometrie oder None)."""
        schreiben(os.path.join(d, "m.xyz"), geometrie)
        # Die Reihenfolge der Schalter ist xtb gleichgueltig; sie steht
        # so nur der Lesbarkeit halber.
        befehl = [XTB, "m.xyz", modus]
        if modus == "--opt":
            befehl.append(XTB_OPT_STUFE)       # siehe STATIONAER
        if eingabe:
            schreiben(os.path.join(d, "in.inp"), eingabe)
            befehl += ["--input", "in.inp"]
        befehl += ["--gfn", "2", "--chrg", str(auf["ladung"]), "--uhf", str(auf["uhf"])]
        if auf["loesung"]:
            befehl += ["--alpb", auf["loesung"][0]]
        lauf = programm_starten(befehl, d, umgebung, frist)
        letzter["text"] = lauf.stdout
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
        gefahren = [scan["nr"]] + scan["mit"]
        # mode=concerted: alle Zeilen des $scan-Blocks ruecken gemeinsam vor,
        # statt nacheinander (sequential, die Voreinstellung bei mehreren).
        eingabe = eingabe_bauen(zwaenge, {k: scan["von"] for k in gefahren}) + (
            "$scan\n" + ("  mode=concerted\n" if scan["mit"] else "") +
            "".join("  %d: %.6f, %.6f, %d\n" % (k + 1, scan["von"], scan["bis"], scan["punkte"])
                    for k in gefahren) + "$end\n")
        einmal(xyz, eingabe, "--opt", MAX_SEKUNDEN - (time.time() - t0))

        bilder = bilder_lesen(lesen(os.path.join(d, "xtbscan.log")) or "", natome)
        werte = [wert_messen(zname, zidx, k) for _e, k in bilder]
        scan_pruefen(werte, "Die Zwangsfeder (%.1f) ist zu schwach fuer die "
                            "Barriere, gegen die sie zieht" % FEDER)
        gleichschritt_nachpruefen(zwaenge, scan["mit"], werte, bilder)
        ergebnis["trajektorie"] = trajektorie_bauen(auf["symbole"], bilder, werte)
        ergebnis["energie"] = bilder[-1][0]
        ergebnis["geometrie"] = lesen(os.path.join(d, "xtbopt.xyz"))
    elif art == "freq":
        # An der Geometrie, wie sie ist - nicht --ohess. Wer den Scheitel
        # eines Scans hierher schickt, soll dessen imaginaere Schwingung
        # sehen und nicht das Minimum, in das eine Optimierung ihn zoege.
        # Ohne $constrain: die Zwangsfeder ginge sonst in die Hesse-Matrix ein.
        e, _neu = einmal(xyz, None, "--hess", MAX_SEKUNDEN)
        ergebnis["energie"] = e
        schwingungen = g98_lesen(lesen(os.path.join(d, "g98.out")) or "", auf["symbole"])
        if not schwingungen:
            raise Fehler("xtb hat keine Schwingungen geliefert (g98.out fehlt "
                         "oder ist unvollstaendig).")
        ergebnis["schwingungen"] = schwingungen
        ergebnis["ir_einheit"] = "km/mol"
        ergebnis["thermo"] = xtb_thermo(letzter["text"])
        norm = re.findall(r"GRADIENT NORM\s+(\d+\.\d+)", letzter["text"], re.I)
        norm = float(norm[-1]) if norm else None
        if norm is not None:
            ergebnis["gradient"] = [norm, STATIONAER["Eh"]]
        h = hinweis_gradient(norm, "Eh")
        if h:
            ergebnis["hinweise"] = [h]
    else:
        e, neu_geo = einmal(xyz, eingabe_bauen(zwaenge),
                            "--grad" if art == "sp" else "--opt", MAX_SEKUNDEN)
        ergebnis["energie"] = e
        if art == "opt":
            ergebnis["geometrie"] = neu_geo
            ergebnis["verlauf"] = verlauf_packen(
                xtb_verlauf(lesen(os.path.join(d, "xtbopt.log")) or "", natome))

    ergebnis["bindungsordnungen"] = wbo_lesen(os.path.join(d, "wbo"))
    # Dipol und Ladungen gibt xtb bei jedem Lauf aus; sie gehoeren zur
    # letzten Geometrie - beim Scan also zum Endpunkt. GFN2 rechnet seine
    # Multipole aus Mulliken-Ladungen, also sind es solche.
    ergebnis["dipol"] = xtb_dipol(letzter["text"])
    ergebnis["ladungen"] = ladungen_lesen(os.path.join(d, "charges"), natome)
    ergebnis["ladungsart"] = "Mulliken"
    return ergebnis


# --- PM6 / MOPAC -------------------------------------------------------------
def mopac_rechnen(auf, d):
    art, zwaenge, scan = auf["art"], auf["zwaenge"], auf["scan"]
    symbole, koord, natome = auf["symbole"], auf["koord"], auf["natome"]

    if auf["uhf_singulett"] and auf["uhf"]:
        raise Fehler("Ein UHF-Singulett ist ein Singulett: mit einer "
                     "Multiplizitaet groesser eins zusammen ergibt das keinen "
                     "Sinn - eines davon.")
    if art != "scan" and art != "freq" and len(zwaenge) > 1:
        raise Fehler("PM6 haelt hoechstens eine Bedingung fest. MOPAC kennt "
                     "keine Zwangsfedern; festhalten laesst sich nur, was in "
                     "der Z-Matrix steht, und dafuer kann genau eine Groesse "
                     "an deren Anfang stehen." + (" Mit GFN2-xTB gehen mehrere."
                                                   if "gfn2" in METHODEN_AN else ""))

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
        # FORCE schreibt wieder anders: dort fehlt die FINAL HEAT OF
        # FORMATION, und es steht nur die Schwingungstabelle da.
        if (not mopac_waerme(text) and PFAD_TABELLE not in text
                and "DESCRIPTION OF VIBRATIONS" not in text):
            raise Fehler("MOPAC ist gescheitert: "
                         + (mopac_fehler(text) or "kein Ergebnis in der Ausgabe"))
        return text

    eps = auf["loesung"][1] if auf["loesung"] else None
    kopf = mopac_kopf(auf["ladung"], auf["uhf"] + 1, eps=eps,
                      uhf_singulett=auf["uhf_singulett"])
    # MOPAC gibt eine Bildungsenthalpie in kcal/mol, keine Gesamtenergie in
    # Hartree. Das ist kein Umrechnungsfehler, sondern eine andere Groesse -
    # halbempirische Verfahren sind auf Bildungsenthalpien angepasst.
    ergebnis = {"einheit": "kcal/mol"}
    # Alles, was optimiert, mit dem Kriterium, das auch die Frequenzrechnung
    # anlegt. Fuer einen 1SCF-Einzelpunkt ist GNORM wirkungslos.
    kopf_opt = kopf + " GNORM=%.3f" % MOPAC_GNORM

    if art == "scan":
        nr = scan["nr"]
        if len(scan["mit"]) > 1 or len(zwaenge) > 1 + len(scan["mit"]):
            raise Fehler(mit_xtb("PM6 scannt eine Bedingung, hoechstens mit einem "
                         "Diederwinkel im Gleichschritt, und weitere festhalten "
                         "kann es dabei nicht."))
        zname, zidx, _ = zwaenge[nr]
        fest = [i - 1 for i in zidx]                  # 0-basiert
        partner = None
        if scan["mit"]:
            pidx = zwaenge[scan["mit"][0]][1]         # schon auf j-k ausgerichtet
            partner = (pidx[0] - 1, pidx[3] - 1)
        reihenfolge, zeilen = zmatrix_bauen(symbole, koord, fest, partner)
        m = len(fest)
        zmatrix_pruefen(zeilen, m + (2 if partner else 0))

        # Der Anfangswert wird in die Z-Matrix hineingeschrieben: sie legt die
        # Geometrie fest, also rueckt das Molekuel damit auf den Startpunkt.
        feld = {2: "r", 3: "w", 4: "d"}[m]
        zeilen[m-1][feld] = scan["von"]
        weite = (scan["bis"] - scan["von"]) / (scan["punkte"] - 1)

        def freigabe(p, f):
            if p == m - 1 and f == feld:
                return -1        # das ist die gescannte Groesse
            if partner and p == m + 1 and f == "d":
                return 0         # haengt per SYMMETRY an der gescannten
            if p == 0:
                return 0
            if p == 1 and f != "r":
                return 0
            if p == 2 and f == "d":
                return 0
            return 1

        kopf_scan = mopac_kopf(auf["ladung"], auf["uhf"] + 1,
                               "STEP=%.6f POINT=%d GNORM=%.3f"
                               % (weite, scan["punkte"], MOPAC_GNORM)
                               + (" SYMMETRY" if partner else ""),
                               eps=eps, uhf_singulett=auf["uhf_singulett"])
        if partner:
            zeilen[m + 1]["d"] = scan["von"]
        text = starten(mopac_eingabe(kopf_scan, "Scan", zeilen, freigabe,
                                     [(m, 3, m + 2)] if partner else ()),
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
        gleichschritt_nachpruefen(zwaenge, scan["mit"], werte, bilder)
        ergebnis["trajektorie"] = trajektorie_bauen(symbole, bilder, werte)
        ergebnis["energie"] = bilder[-1][0]
        ergebnis["geometrie"] = xyz_schreiben(symbole, bilder[-1][1])
        return mopac_eigenschaften(ergebnis, text, natome, reihenfolge)

    if art == "freq":
        # Kartesisch und ohne Bedingungen - die Hesse-Matrix gehoert zur
        # Geometrie, wie sie ist. LET, weil MOPAC FORCE abseits eines
        # stationaeren Punktes sonst verweigert; ein Hinweis kommt trotzdem
        # mit (hinweis_gradient). AUX, weil die Schwingungen dort in einer
        # Form stehen, die fuer Programme gemacht ist.
        text = starten(mopac_kartesisch(kopf + " FORCE LET AUX", "Frequenzen",
                                        symbole, koord, beweglich=False,
                                        einzelpunkt=False), MAX_SEKUNDEN)
        aux = aux_lesen(lesen(os.path.join(d, "j.aux")) or "")
        gelesen = mopac_schwingungen(aux, koord)
        if not gelesen:
            raise Fehler("MOPAC hat keine Schwingungen geliefert (j.aux fehlt "
                         "oder passt nicht zum Molekuel).")
        ergebnis["schwingungen"], R = gelesen
        ergebnis["ir_einheit"] = "relativ"
        waerme = aux.get("HEAT_OF_FORMATION") or []
        ergebnis["energie"] = waerme[0] if waerme else float("nan")
        nullpunkt = aux.get("ZERO_POINT_ENERGY") or []
        if nullpunkt:
            ergebnis["thermo"] = {"nullpunkt": nullpunkt[0]}
        norm = aux.get("GRADIENT_NORM") or []
        if norm:
            ergebnis["gradient"] = [norm[0], STATIONAER["kcal/mol"]]
        h = hinweis_gradient(norm[0] if norm else None, "kcal/mol")
        if h:
            ergebnis["hinweise"] = [h]
        # Auch der Dipol steht im gedrehten System.
        dv = [x for x in aux.get("DIP_VEC", []) if isinstance(x, float)]
        if len(dv) == 3:
            dv = drehen(R, dv)
            ergebnis["dipol"] = [round(x, 3) for x in dv] + [round(betrag(dv), 3)]
        q = [x for x in aux.get("ATOM_CHARGES", []) if isinstance(x, float)]
        if len(q) == natome:
            ergebnis["ladungen"] = [round(x, 4) for x in q]
            ergebnis["ladungsart"] = LADUNGSART_MOPAC
        if mopac_s2(text) is not None:
            ergebnis["s2"] = mopac_s2(text)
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

        text = starten(mopac_eingabe(kopf_opt + " AUX", "Optimierung mit Bedingung",
                                     zeilen, freigabe), MAX_SEKUNDEN)
        ergebnis["verlauf"] = verlauf_packen(
            aux_verlauf(lesen(os.path.join(d, "j.aux")) or "", natome), reihenfolge)
        neu = mopac_kartesisch_lesen(text, natome)
        if neu is None:
            raise Fehler("MOPAC hat keine Geometrie zurueckgegeben.")
        ergebnis["energie"] = mopac_waerme(text)[-1]
        ergebnis["geometrie"] = xyz_schreiben(symbole, zurueck_ordnen(neu, reihenfolge))
        return mopac_eigenschaften(ergebnis, text, natome, reihenfolge)

    # Ohne Bedingung geht es kartesisch - keine Z-Matrix, keine Umsortiererei.
    text = starten(mopac_kartesisch(kopf_opt + (" AUX" if art == "opt" else ""),
                                    "Molekuelbaukasten", symbole, koord,
                                    beweglich=(art == "opt")), MAX_SEKUNDEN)
    if art == "opt":
        ergebnis["verlauf"] = verlauf_packen(
            aux_verlauf(lesen(os.path.join(d, "j.aux")) or "", natome))
    ergebnis["energie"] = mopac_waerme(text)[-1]
    if art == "opt":
        neu = mopac_kartesisch_lesen(text, natome)
        if neu is None:
            raise Fehler("MOPAC hat keine Geometrie zurueckgegeben.")
        ergebnis["geometrie"] = xyz_schreiben(symbole, neu)
    return mopac_eigenschaften(ergebnis, text, natome)


# In NDDO gibt es keine Ueberlappung zwischen den Basisfunktionen, und damit
# fallen Mulliken- und Coulson-Ladungen zusammen: die Ladung ist einfach die
# Diagonale der Dichtematrix. MOPAC nennt sie "net atomic charges". MULLIK
# rechnete sie in einer nachtraeglich entorthogonalisierten Basis - das sind
# dann andere Zahlen, aber keine besseren.
LADUNGSART_MOPAC = "Mulliken (NDDO)"


def mopac_eigenschaften(ergebnis, text, natome, reihenfolge=None):
    """Dipol, Ladungen und <S**2> aus der .out-Datei anhaengen.

    Bei einer Z-Matrix-Eingabe stehen die Ladungen in deren Reihenfolge und
    werden zurueckgeordnet. Der Dipol steht im Koordinatensystem der
    Z-Matrix - und genau in dem kommt auch die Geometrie zurueck.
    """
    ergebnis["dipol"] = mopac_dipol(text)
    q = mopac_ladungen(text, natome)
    if q:
        ergebnis["ladungen"] = zurueck_ordnen(q, reihenfolge) if reihenfolge else q
        ergebnis["ladungsart"] = LADUNGSART_MOPAC
    if mopac_s2(text) is not None:
        ergebnis["s2"] = mopac_s2(text)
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


def winkelabstand(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


def gleichschritt_nachpruefen(zwaenge, mit, werte, bilder):
    """Sind die mitlaufenden Dieder wirklich mitgelaufen? xtb haelt sie nur
    federnd - eine Feder, die nachgibt, gaebe wieder den Weg, um den es hier
    gerade nicht gehen soll, und die Kurve saehe trotzdem glatt aus."""
    for k in mit:
        name, idx, _w = zwaenge[k]
        weg = max(winkelabstand(wert_messen(name, idx, b[1]), w)
                  for b, w in zip(bilder, werte))
        if weg > 5.0:
            raise Fehler("Der mitlaufende Diederwinkel %s ist um %.0f Grad "
                         "zurueckgeblieben." % ("-".join(map(str, idx)), weg))


def scan_pruefen(werte, ursache):
    """Hat sich die gescannte Groesse ueberhaupt bewegt?

    Eine flache Linie ist das Schlimmste, was ein Lehrwerkzeug ausgeben kann:
    sie sieht nach einem Ergebnis aus.
    """
    if not werte or (max(werte) - min(werte)) <= 1e-3:
        raise Fehler("Der Scan ist nicht von der Stelle gekommen: alle %d Punkte "
                     "liegen beim selben Wert. %s - ein kleinerer Scanbereich "
                     "hilft." % (len(werte), ursache))


def dienst_auskunft():
    """Die Antwort auf GET: was dieser Rechner kann und wo die Grenzen liegen.

    Hier und nicht in den beiden Diensten, die sie ausliefern (xtb.cgi auf
    www2, xtb-server.py auf bra08) - sonst kennt der eine die
    Frequenzgrenze und der andere nicht.
    """
    zustand = methoden_geprueft()
    fassungen = {m: z[1] for m, z in zustand.items() if z[0] and z[1]}
    return {"ok": True, "dienst": "bereit",
            "ziel": fassungen.get("gfn2") or fassungen.get("pm6") or "Rechendienst",
            # Nachgesehen statt nachgeschlagen: ein Programm kann daliegen,
            # ausfuehrbar sein und sich trotzdem nicht starten lassen.
            "methoden": {m: z[0] for m, z in zustand.items()},
            "fassungen": fassungen,
            "gruende": {m: z[1] for m, z in zustand.items() if not z[0] and z[1]},
            "loesungsmittel": sorted(LOESUNGSMITTEL),
            "grenzen": {"atome": MAX_ATOME, "atome_freq": MAX_ATOME_FREQ,
                        "sekunden": MAX_SEKUNDEN, "punkte": MAX_PUNKTE}}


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
    print("  Grenzen:           %d Atome (Frequenzen %d), %d s, %d Scanpunkte, "
          "%d Plaetze x %d Kerne"
          % (MAX_ATOME, MAX_ATOME_FREQ, MAX_SEKUNDEN, MAX_PUNKTE, PLAETZE, KERNE))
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
