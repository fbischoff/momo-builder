#!/usr/bin/env python3
"""Rechendienst des Molekuelbaukastens auf www2 - xtb laeuft hier selbst.

    Browser --https--> www2 (dieses CGI) --> xtb

Vorher fuehrte der Weg von hier per SSH nach bra08. Das ist gescheitert, und
zwar an einer Tatsache, die erst die Fehlermeldung dieses CGI zutage
foerderte: **auf www2 gibt es kein cgiwrap**. Das Skript laeuft als
Webserverbenutzer, nicht unter dem eigenen Konto. Eine 600-Datei des Kontos
ist fuer es unlesbar, und alles, was es lesen *koennte*, koennen auch die CGIs
der anderen Einrichtungen auf demselben Server lesen - ein privater
SSH-Schluessel liegt dort also offen.

Der Ausweg ist nicht ein besser versteckter Schluessel, sondern gar keiner:
xtb ist ein statisch gebundenes Programm, das ohne root und ohne Bibliotheken
im Konto liegen kann. Damit entfaellt die ganze SSH-Schicht, und mit ihr das
selbst ausgestellte Zertifikat auf bra08, der Port 8443, das
Mixed-Content-Problem und die Frage, ob bra08 von ausserhalb des HU-Netzes
erreichbar ist. Es bleibt: eine Seite und ein CGI daneben, gleiche Herkunft.

Der Preis: gerechnet wird auf einem Webserver, der zwanzig anderen
Einrichtungen gehoert. Deshalb stehen die Grenzen weiter unten deutlich enger
als auf bra08 - ein Auftrag, zwei Plaetze, ein Thread, eine Minute.

Geprueft wird der Auftrag im Rechenkern (rechen_kern.py, dieselbe Datei wie auf
bra08): nirgends laeuft Nutzereingabe durch eine Shell, xtb wird als
Argumentliste gestartet, die Eingabedateien werden aus geprueften Zahlen
zusammengesetzt.

Das Passwort prueft dieses Skript selbst und nicht Apache. Der Grund ist
handfest: Apache beantwortet eine fehlende Anmeldung mit

    401 + WWW-Authenticate: Basic realm="..."

und dieser Header laesst den Browser seinen Anmeldedialog aufklappen - auch
bei einer fetch-Anfrage aus der Seite heraus. Der Nutzer sieht dann ein
Systemfenster statt einer Meldung im Baukasten und weiss nicht, was es von ihm
will. Hier antworten wir stattdessen mit 401 *ohne* diesen Header und mit einer
Begruendung als JSON, die die Seite anzeigen kann.

Preis: bei falscher Anmeldung startet das CGI immerhin kurz. Es bricht aber ab,
bevor es irgendetwas anfasst - kein xtb, keine Datei, kein Unterprozess.
"""

import base64, hashlib, hmac, http.cookies, importlib.util, json, os, pwd, subprocess, sys

HIER = os.path.dirname(os.path.abspath(__file__))


def heimatkandidaten():
    """Moegliche Heimatverzeichnisse des Kontos, unter dem das CGI laeuft.

    Auf $HOME ist hier kein Verlass: der Webserverbenutzer hat keines, das ihm
    gehoert, und die Benutzerdatenbank liefert auf www2 /usr/local/www - ein
    Verzeichnis, das mit diesem Webspace nichts zu tun hat. Massgeblich ist
    deshalb der Platz dieses Skripts selbst; alles Weitere wird trotzdem
    mitgeprueft, falls jemand den Dienst absichtlich woanders hinlegt.
    """
    kandidaten = [HIER, os.path.dirname(HIER), os.environ.get("HOME")]
    try:
        kandidaten.append(pwd.getpwuid(os.geteuid()).pw_dir)
    except Exception:
        pass
    raus = []
    for k in kandidaten:
        if k and k not in raus:
            raus.append(k)
    return raus


def suchen(name):
    """Ersten vorhandenen Treffer liefern, sonst None - samt Suchpfaden."""
    versucht = []
    for h in heimatkandidaten():
        pfad = os.path.join(h, name)
        versucht.append(pfad)
        if os.path.exists(pfad):
            return pfad, versucht
    return None, versucht


# Punktdateien, damit Apache sie nicht ausliefert (nachgemessen: 403). Das Home
# ist auf www2 die DocumentRoot, es gibt kein "ausserhalb des Webbaums".
#
# Zwei Dateien, und der Unterschied ist wichtig:
#
#   .molbau-passwort-hash   Rechte 644, PBKDF2-Ableitung des Passworts
#   .molbau-passwort        Rechte 600, das Passwort im Klartext
#
# Das CGI laeuft als Webserverbenutzer. Eine 600-Datei des Kontos kann es
# nicht lesen - genau daran ist der erste Entwurf gescheitert. Lesbar machen
# heisst hier aber: lesbar auch fuer die CGIs aller anderen Einrichtungen auf
# diesem Server. Deshalb steht dort nicht das Passwort, sondern nur eine
# Ableitung: wer die Datei liest, hat damit noch kein Passwort in der Hand,
# und ein anderswo benutztes Passwort bleibt anderswo sicher.
#
# Der Klartextweg bleibt fuer bra08 und den lokalen Helfer, wo der Dienst
# unter dem eigenen Konto laeuft und 600 also funktioniert.
HASHDATEI, HASH_VERSUCHT = suchen(".molbau-passwort-hash")
PASSWORTDATEI, PASSWORT_VERSUCHT = suchen(".molbau-passwort")

MAX_ANFRAGE = 2_000_000       # Byte


# --- Grenzen fuer den Rechenkern --------------------------------------------
# Gesetzt, BEVOR der Kern geladen wird: er liest sie beim Import.
#
# bra08 ist ein Rechner zum Rechnen und darf ausgelastet werden. Hier laeuft
# der Dienst auf einem geteilten Webserver, und der soll von uns nichts
# merken. Ein Thread je Auftrag, zwei Auftraege gleichzeitig, eine Minute
# Wanduhr. Zum Vergleich: auf bra08 kostet ein relaxed scan ueber zehn Punkte
# 0.1 bis 0.2 s - die Minute ist keine knappe Grenze, sondern eine Notbremse
# gegen Auftraege, die aus dem Ruder laufen.
os.environ.setdefault("MOLBAU_PLAETZE",  "2")
os.environ.setdefault("MOLBAU_KERNE",    "1")
os.environ.setdefault("MOLBAU_SEKUNDEN", "60")
# 1 GB Thread-Stack ist die Empfehlung fuer grosse Systeme. Bei hoechstens 100
# Atomen ist das nicht noetig, und auf einem Webserver waere es unhoeflich.
os.environ.setdefault("MOLBAU_STACK",    "256M")


class FehlenderKern(Exception):
    pass


def kern_laden():
    """Den Rechenkern neben diesem Skript laden.

    Ueber den Pfad statt ueber den Modulnamen: das CGI liegt nicht auf dem
    Python-Suchpfad, und PYTHONPATH laesst sich hier niemand setzen.
    """
    pfad = os.path.join(HIER, "rechen_kern.py")
    if not os.path.exists(pfad):
        raise FehlenderKern(pfad)
    spec = importlib.util.spec_from_file_location("rechen_kern", pfad)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# --- Anmeldung und eigener Ordner (konten.py) --------------------------------
# Die Ablage liegt NICHT im Webverzeichnis: deploy.sh --clean raeumt dort
# alles weg, was nicht mit hochgeladen wird. Sie liegt daneben im Home, wie
# ~/xtb/, eingerichtet und gesperrt von deploy.sh. Fehlt sie, gibt es keine
# Anmeldung - das Rechnen mit dem gemeinsamen Passwort geht trotzdem.
DATEN, DATEN_VERSUCHT = (os.environ["MOLBAU_DATEN"], []) if os.environ.get("MOLBAU_DATEN") \
    else suchen("molbau-daten")


_KONTEN = []


def konten_laden():
    """(Konten-Objekt, Modul), oder (None, None), wenn die Ablage nicht
    eingerichtet ist. Einmal je Anfrage geladen."""
    if _KONTEN:
        return _KONTEN[0]
    raus = (None, None)
    pfad = os.path.join(HIER, "konten.py")
    if DATEN and os.path.isdir(DATEN) and os.path.exists(pfad):
        spec = importlib.util.spec_from_file_location("konten", pfad)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        raus = (m.Konten(DATEN, von=os.environ.get("MOLBAU_MAIL_VON") or None), m)
    _KONTEN.append(raus)
    return raus


def seite_url():
    """Adresse der Seite, fuer die Mail. Aus dem, was Apache mitgibt."""
    host = os.environ.get("HTTP_HOST", "")
    weg = os.path.dirname(os.environ.get("SCRIPT_NAME", "")).rstrip("/") + "/"
    return ("https://%s%s" % (host, weg)) if host else ""


COOKIE = "molbau_token"


def mitgeschicktes_token():
    """Aus dem Cookie - so kommt es von der Seite. Der Kopf X-Molbau-Token
    bleibt fuer Skripte und Pruefungen, die kein Cookie fuehren."""
    roh = os.environ.get("HTTP_COOKIE", "")
    if roh:
        try:
            c = http.cookies.SimpleCookie()
            c.load(roh)
            if COOKIE in c and c[COOKIE].value:
                return c[COOKIE].value
        except http.cookies.CookieError:
            pass
    return os.environ.get("HTTP_X_MOLBAU_TOKEN") or None


def cookie_kopf(wert, sekunden):
    """Set-Cookie fuer das Token. HttpOnly: kein JavaScript kommt heran, auch
    keines, das jemand einschleust. SameSite=Strict: eine fremde Seite kann
    keinen Auftrag mit diesem Cookie absetzen. Path: nur dieses Verzeichnis,
    nicht die anderen Anwendungen im selben Konto."""
    weg = os.path.dirname(os.environ.get("SCRIPT_NAME", "")).rstrip("/") + "/"
    teile = ["%s=%s" % (COOKIE, wert), "Path=%s" % weg, "Max-Age=%d" % sekunden,
             "HttpOnly", "SameSite=Strict"]
    if os.environ.get("HTTPS", "").lower() in ("on", "1"):
        teile.append("Secure")
    return ("Set-Cookie", "; ".join(teile))


def roh_antworten(daten, typ, name):
    """Eine Datei statt JSON - fuer Herunterladen und ZIP."""
    sys.stdout.write("Status: 200 OK\r\n")
    sys.stdout.write("Content-Type: %s\r\n" % typ)
    sys.stdout.write("Content-Disposition: attachment; filename=\"%s\"\r\n" % name)
    sys.stdout.write("Cache-Control: no-store\r\n")
    sys.stdout.write("Content-Length: %d\r\n\r\n" % len(daten))
    sys.stdout.flush()
    sys.stdout.buffer.write(daten)
    sys.stdout.buffer.flush()


def konto_beantworten(auftrag):
    K, modul = konten_laden()
    if not K:
        if auftrag.get("aktion") == "konten_auskunft":
            antworten({"ok": True, "konten": False})
        else:
            antworten({"ok": False, "fehler": "Die Anmeldung ist auf diesem Server "
                       "nicht eingerichtet (deploy/www2/deploy.sh legt ~/molbau-daten/ an)."},
                      "503 Service Unavailable")
        return
    try:
        r = K.bearbeiten(auftrag, mitgeschicktes_token(), seite_url())
    except modul.KontoFehler as e:
        antworten({"ok": False, "fehler": str(e)}, e.status)
        return
    if isinstance(r, tuple):
        roh_antworten(*r)
        return
    kopf = []
    if auftrag.get("aktion") == "anmelden" and r.get("token"):
        # Das Token geht nur ins Cookie, nicht in den Rumpf: was JavaScript
        # nie sieht, kann auch kein eingeschleustes Skript weitergeben.
        kopf.append(cookie_kopf(r.pop("token"), int(r.get("gueltig") or 0)))
    elif auftrag.get("aktion") == "abmelden":
        kopf.append(cookie_kopf("", 0))
    antworten(r, kopf=kopf)


def token_gilt():
    t = mitgeschicktes_token()
    if not t:
        return False
    K, _ = konten_laden()
    return bool(K and K.token_pruefen(t))


def antworten(obj, status="200 OK", kopf=()):
    text = json.dumps(obj)
    sys.stdout.write("Status: %s\r\n" % status)
    for name, wert in kopf:
        sys.stdout.write("%s: %s\r\n" % (name, wert))
    sys.stdout.write("Content-Type: application/json; charset=utf-8\r\n")
    sys.stdout.write("Cache-Control: no-store\r\n")
    sys.stdout.write("Content-Length: %d\r\n" % len(text.encode("utf-8")))
    sys.stdout.write("\r\n")
    sys.stdout.write(text)


def geheimnis_lesen():
    """('hash'|'klar', Wert, Datei) oder (None, None, None).

    Die Datei wird mitgeliefert, weil "Passwort ist falsch" ohne sie die
    haeufigste Sackgasse dieses Dienstes ist: eine liegengebliebene
    Klartextdatei mit einem alten Passwort sieht von aussen genauso aus wie
    eine frisch gesetzte Ableitung, und man sucht den Fehler im Browser.
    """
    for art, datei in (("hash", HASHDATEI), ("klar", PASSWORTDATEI)):
        if not datei:
            continue
        try:
            with open(datei) as f:
                wert = f.read().strip()
        except OSError:
            continue
        if wert:
            return art, wert, datei
    return None, None, None


def stimmt(ist, art, soll):
    if art == "klar":
        # compare_digest, damit die Laufzeit nichts ueber das Passwort verraet.
        return hmac.compare_digest(ist, soll)
    # pbkdf2_sha256$<Runden>$<Salz hex>$<Ableitung hex>
    try:
        marke, runden, salz, abgeleitet = soll.split("$")
        if marke != "pbkdf2_sha256":
            return False
        neu = hashlib.pbkdf2_hmac("sha256", ist.encode("utf-8"),
                                  bytes.fromhex(salz), int(runden))
    except Exception:
        return False
    return hmac.compare_digest(neu.hex(), abgeleitet)


def mitgeschicktes_passwort():
    """(Passwort, Herkunft) - oder (None, None), wenn keines ankam.

    Drei Stellen, und der Grund dafuer hat einen Nachmittag gekostet:
    **Apache reicht den Authorization-Header nicht an CGI-Skripte weiter.**
    Er entfernt ihn absichtlich, damit ein CGI nicht an fremde Anmeldedaten
    kommt; erst `CGIPassAuth On` (Apache 2.4.13+) hebt das auf, und ob
    `AllowOverride` das in einer .htaccess zulaesst, steht nicht fest. Von
    aussen sieht das exakt aus wie ein falsches Passwort - die Datei ist
    lesbar, der Vergleich schlaegt fehl, und man sucht tagelang am falschen
    Ende.

    Deshalb schickt die Seite das Passwort zusaetzlich in einem eigenen
    Header, den Apache nicht anfasst. Er traegt es als Base64 der UTF-8-Bytes:
    Headerwerte sind nicht fuer beliebiges UTF-8 gemacht, und ein Umlaut im
    Passwort ginge sonst als Latin-1 hinaus.

    Authorization bleibt gleichberechtigt: der Dienst auf bra08 bekommt ihn
    direkt ins Programm, und `curl -u` ist die bequemste Art nachzumessen -
    dort, wo CGIPassAuth gesetzt ist.
    """
    kopf = (os.environ.get("HTTP_AUTHORIZATION")
            # Manche Konfigurationen reichen ihn nur unter diesem Namen durch
            # (der uebliche RewriteRule-Umweg legt ihn dort ab).
            or os.environ.get("REDIRECT_HTTP_AUTHORIZATION") or "")
    if kopf.lower().startswith("basic "):
        try:
            roh = base64.b64decode(kopf.split(None, 1)[1]).decode("utf-8", "replace")
        except Exception:
            return None, None
        # Der Benutzername ist bedeutungslos - es gibt keine Konten, nur ein
        # gemeinsames Passwort. HTTP Basic verlangt nur die Form.
        return (roh.split(":", 1)[1] if ":" in roh else ""), "Authorization"

    eigen = os.environ.get("HTTP_X_MOLBAU_PASSWORT")
    if eigen:
        try:
            return base64.b64decode(eigen).decode("utf-8", "replace"), "X-Molbau-Passwort"
        except Exception:
            return None, None
    return None, None


def anmeldung_pruefen():
    """None, wenn die Anfrage das richtige Passwort mitbringt - sonst der
    Grund, im Klartext fuer die Seite.

    Pruefung und Begruendung in *einer* Funktion, weil sie dieselben drei
    Auskuenfte brauchen: ob es eine Passwortdatei gibt, ob ueberhaupt ein
    Passwort ankam, und ob es stimmt. Getrennt gaben sie dieselben Dateien
    bis zu dreimal je abgewiesener Anfrage aus - und sie konnten
    auseinanderlaufen.

    Ohne Passwortdatei wird alles abgewiesen: lieber unbenutzbar als ein
    offener Rechenzugang unter HU-Namen.
    """
    art, soll, datei = geheimnis_lesen()
    if not soll:
        # Die Suchpfade mitschicken, und zu jedem, ob das Verzeichnis
        # ueberhaupt betretbar ist. Ohne das raet man, ob die Datei fehlt,
        # das CGI woanders nachsieht oder schlicht nicht hineinkommt - drei
        # Ursachen, die sich sonst nicht unterscheiden lassen. Genau diese
        # Meldung hat seinerzeit gezeigt, dass es hier kein cgiwrap gibt.
        try:
            wer = pwd.getpwuid(os.geteuid()).pw_name
        except Exception:
            wer = "uid %d" % os.geteuid()
        teile = []
        for pfad in HASH_VERSUCHT + PASSWORT_VERSUCHT:
            if os.path.exists(pfad):
                lage = "da, aber nicht lesbar"
            elif os.access(os.path.dirname(pfad), os.X_OK):
                lage = "nicht vorhanden"
            else:
                lage = "Ordner nicht betretbar"
            teile.append("%s (%s)" % (pfad, lage))
        return ("Der Rechendienst ist noch nicht eingerichtet. Das CGI laeuft "
                "als '%s' und hat gesucht: %s" % (wer, " | ".join(teile)))

    ist, woher = mitgeschicktes_passwort()
    if ist is None:
        # Der wichtigste Zweig, und frueher im selben Satz wie "falsch"
        # versteckt. Ein Passwort, das nie ankommt, und ein falsches
        # Passwort sind voellig verschiedene Fehler - und der erste ist
        # nicht einmal einer des Nutzers.
        return ("Es ist gar kein Passwort angekommen. Apache entfernt den "
                "Authorization-Header, bevor ein CGI ihn sieht, solange nicht "
                "'CGIPassAuth On' gesetzt ist. Die Seite schickt es deshalb "
                "zusaetzlich als X-Molbau-Passwort - eine zu alte index.html "
                "tut das noch nicht.")

    if not stimmt(ist, art, soll):
        return ("Passwort ist falsch (angekommen ueber %s). Verglichen wurde "
                "gegen %s (%s)."
                % (woher, datei, "Ableitung" if art == "hash" else "Klartext"))
    return None


def main():
    art = os.environ.get("REQUEST_METHOD", "GET").upper()

    # Der Rumpf wird zuerst gelesen: ob eine Anfrage ueberhaupt eine
    # Anmeldung braucht, steht darin. Passwort anfordern und Anmelden gehen
    # ohne - sonst kaeme niemand je zu einem Passwort.
    auftrag = None
    if art == "POST":
        try:
            laenge = int(os.environ.get("CONTENT_LENGTH") or 0)
        except ValueError:
            laenge = 0
        if laenge <= 0 or laenge > MAX_ANFRAGE:
            antworten({"ok": False, "fehler": "Anfrage fehlt oder ist zu gross"},
                      "413 Payload Too Large")
            return
        try:
            auftrag = json.loads(sys.stdin.read(laenge) or "{}")
        except ValueError:
            auftrag = None
        if not isinstance(auftrag, dict):
            antworten({"ok": False, "fehler": "Der Auftrag ist kein gueltiges JSON-Objekt"},
                      "400 Bad Request")
            return
        if auftrag.get("aktion"):
            konto_beantworten(auftrag)
            return

    # Rechnen: wer angemeldet ist, braucht das gemeinsame Passwort nicht.
    # Bewusst OHNE WWW-Authenticate antworten (siehe Kopftext).
    grund = None if token_gilt() else anmeldung_pruefen()
    if grund:
        antworten({"ok": False, "anmeldung": True, "fehler": grund},
                  "401 Unauthorized")
        return

    if art not in ("GET", "POST"):
        antworten({"ok": False, "fehler": "nur GET und POST"},
                  "405 Method Not Allowed")
        return

    try:
        kern = kern_laden()
    except FehlenderKern as e:
        # deploy.sh nimmt rechen_kern.py mit hoch. Fehlt er, ist die Seite von
        # Hand kopiert worden - eine Auskunft, die man nur bekommt, wenn sie
        # hier steht.
        antworten({"ok": False,
                   "fehler": "Der Rechenkern fehlt (%s). Die Seite ist "
                             "unvollstaendig ausgeliefert - deploy/www2/deploy.sh"
                             % e},
                  "503 Service Unavailable")
        return

    # Erst abweisen, wenn *kein* Programm da ist. Fehlt nur eines, soll das
    # andere weiterrechnen - und welche Methode fehlt, sagt der Kern beim
    # Auftrag selbst, samt der Pfade, unter denen er gesucht hat.
    if not any(kern.methoden().values()):
        antworten({"ok": False,
                   "fehler": "Auf dem Webserver ist weder xtb noch MOPAC "
                             "ausfuehrbar zu finden. Gesucht wurde: "
                             + ", ".join(kern.XTB_VERSUCHT + kern.MOPAC_VERSUCHT)
                             + ". Einrichten mit deploy/www2/xtb-installieren.sh "
                               "bzw. mopac-installieren.sh"},
                  "503 Service Unavailable")
        return

    # GET dient nur dazu, dass die Seite merkt, ob der Dienst ueberhaupt da ist -
    # und welche Methoden dieser Rechner hat. Die Seite blendet aus, was fehlt:
    # ein Auswahleintrag, der erst beim Rechnen zugibt, dass er nichts kann,
    # ist schlimmer als gar keiner.
    if art == "GET":
        # Was hier nicht startet, wird der Seite gar nicht erst angeboten.
        antworten(kern.dienst_auskunft())
        return

    try:
        antworten(kern.rechnen(auftrag))
    except kern.Fehler as e:
        antworten({"ok": False, "fehler": str(e)})
    except subprocess.TimeoutExpired:
        antworten({"ok": False,
                   "fehler": "Zeitgrenze von %d s ueberschritten. Auf einem "
                             "Webserver ist sie knapp gesetzt - weniger Atome "
                             "oder weniger Scanpunkte helfen."
                             % kern.MAX_SEKUNDEN},
                  "504 Gateway Timeout")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:      # nie einen Backtrace ausliefern
        antworten({"ok": False, "fehler": "internes Problem: %s" % type(e).__name__},
                  "500 Internal Server Error")
