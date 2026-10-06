"""Pruefungen fuer Anmeldung und Ordner (deploy/www2/konten.py).

    python3 test/konten_pruefen.py

Ohne Netz und ohne Mailer: ein frisches Temporaerverzeichnis als Ablage,
ein Mailer, der nur mitschreibt, und eine Uhr, die die Pruefung selbst
stellt. Geprueft wird vor allem, was man von aussen nicht sieht - dass die
Adresse in keiner Datei steht, dass ein Pfad nicht aus dem Ordner
herausfuehrt, dass ein fremdes Passwort-Anfordern das eigene nicht
entwertet.
"""

import base64, io, json, os, shutil, sys, tempfile, zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "deploy", "www2"))
import konten as KO

GUT = SCHLECHT = 0


def pruef(name, bedingung, hinweis=""):
    global GUT, SCHLECHT
    if bedingung:
        GUT += 1
        print("OK   %-58s %s" % (name, hinweis))
    else:
        SCHLECHT += 1
        print("FEHL %-58s %s" % (name, hinweis))


def fehler(f, *a):
    """Den KontoFehler eines Aufrufs, oder None."""
    try:
        f(*a)
    except KO.KontoFehler as e:
        return e
    return None


class Uhr:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t


POST = []


def mailer(an, betreff, text, von=None):
    POST.append({"an": an, "betreff": betreff, "text": text})


def letztes_passwort():
    for zeile in POST[-1]["text"].splitlines():
        z = zeile.strip()
        if z.count("-") == 2 and len(z) == 14:
            return z
    return None


WURZEL = tempfile.mkdtemp(prefix="molbau-konten-")
try:
    uhr = Uhr()
    K = KO.Konten(WURZEL, mailer=mailer, jetzt=uhr)

    # --- Adressen -----------------------------------------------------------
    for a in ("anna.beispiel@hu-berlin.de", "x@chemie.hu-berlin.de",
              "  Anna.Beispiel@HU-Berlin.de "):
        pruef("Adresse angenommen: %r" % a, fehler(KO.adresse_pruefen, a) is None)
    for a in ("anna@evilhu-berlin.de", "anna@hu-berlin.de.evil.com", "anna@gmail.com",
              "hu-berlin.de", "@hu-berlin.de", "a b@hu-berlin.de", "", None,
              "a@hu-berlin.de\n"  + "b@hu-berlin.de"):
        pruef("Adresse abgewiesen: %r" % a, fehler(KO.adresse_pruefen, a) is not None)
    pruef("gross/klein und Raender aendern die Kennung nicht",
          K.kennung("Anna.Beispiel@HU-Berlin.de ") == K.kennung("anna.beispiel@hu-berlin.de"))
    pruef("verschiedene Adressen, verschiedene Kennungen",
          K.kennung("a@hu-berlin.de") != K.kennung("b@hu-berlin.de"))
    pruef("die Kennung ist kein blosser SHA-256 der Adresse",
          K.kennung("a@hu-berlin.de") != __import__("hashlib").sha256(b"a@hu-berlin.de").hexdigest())
    K2 = KO.Konten(WURZEL, mailer=mailer, jetzt=uhr)
    pruef("der Pfeffer bleibt zwischen zwei Anfragen derselbe",
          K2.kennung("a@hu-berlin.de") == K.kennung("a@hu-berlin.de"))

    # --- Passwort anfordern, anmelden ---------------------------------------
    ADR = "anna.beispiel@hu-berlin.de"
    K.passwort_anfordern(ADR, "https://example/seite/")
    pw1 = letztes_passwort()
    pruef("eine Mail an die Adresse, mit Passwort",
          len(POST) == 1 and POST[0]["an"] == ADR and pw1 is not None, str(pw1))
    pruef("in der Mail steht die Seite", "https://example/seite/" in POST[0]["text"])
    e = fehler(K.passwort_anfordern, ADR)
    pruef("zweite Anforderung innerhalb von 10 min: abgewiesen",
          e is not None and e.status.startswith("429") and len(POST) == 1,
          e and str(e)[:50])

    r = K.anmelden(ADR.upper(), pw1.upper())
    pruef("Anmelden mit dem Passwort (Gross/klein egal)", r.get("ok") and r.get("token"))
    tok = r["token"]
    pruef("das Token gilt", K.token_pruefen(tok) == K.kennung(ADR))
    e = fehler(K.anmelden, ADR, "falsch-falsch-xx")
    pruef("falsches Passwort: 401", e is not None and e.status.startswith("401"))
    e2 = fehler(K.anmelden, "niemand@hu-berlin.de", pw1)
    pruef("unbekannte Adresse: dieselbe Meldung wie falsches Passwort",
          e2 is not None and str(e2) == str(e))

    # Jemand fordert fuer Annas Adresse ein neues Passwort an. Ihr altes
    # muss weiter gelten, bis das neue benutzt wird.
    uhr.t += 601
    K.passwort_anfordern(ADR)
    pw2 = letztes_passwort()
    pruef("neues Passwort angefordert: das alte gilt weiter",
          pw2 != pw1 and K.anmelden(ADR, pw1).get("ok"))
    uhr.t += 601
    K.passwort_anfordern(ADR)
    pw3 = letztes_passwort()
    pruef("eine unbenutzte aeltere Anforderung faellt weg",
          fehler(K.anmelden, ADR, pw2) is not None and K.anmelden(ADR, pw1).get("ok"))
    pruef("das neue gilt", K.anmelden(ADR, pw3).get("ok"))
    pruef("nach Benutzung des neuen gilt das alte nicht mehr",
          fehler(K.anmelden, ADR, pw1) is not None)

    # --- Token ----------------------------------------------------------------
    tok = K.anmelden(ADR, pw3)["token"]
    teile = tok.split(".")
    fremd = K.kennung("b@hu-berlin.de")
    pruef("veraenderte Kennung im Token: ungueltig",
          K.token_pruefen(".".join([teile[0], fremd, teile[2], teile[3]])) is None)
    pruef("verlaengerte Ablaufzeit im Token: ungueltig",
          K.token_pruefen(".".join([teile[0], teile[1], str(int(teile[2]) + 99999), teile[3]])) is None)
    pruef("Unsinn als Token: ungueltig",
          all(K.token_pruefen(x) is None for x in (None, "", "v1", "v1.a.b.c", "v2." + tok[3:])))
    uhr.t += KO.TOKEN_SEKUNDEN + 1
    pruef("nach 12 Stunden abgelaufen", K.token_pruefen(tok) is None)
    tok = K.anmelden(ADR, pw3)["token"]

    # --- Ordner -----------------------------------------------------------------
    k = K.kennung(ADR)
    pruef("ablegen", K.ablegen(k, "scan.csv", b"a;b\n1;2\n")["name"] == "scan.csv")
    pruef("derselbe Name noch einmal: scan-2.csv, nichts ueberschrieben",
          K.ablegen(k, "scan.csv", b"zwei\n")["name"] == "scan-2.csv" and
          K.holen(k, "scan.csv")[0] == b"a;b\n1;2\n")
    pruef("ein Pfad schrumpft auf den Namen",
          K.ablegen(k, "../../konten/x.csv", b"x")["name"] == "x.csv" and
          os.path.exists(os.path.join(WURZEL, "ordner", k, "x.csv")))
    pruef("Punktdatei wird keine", K.ablegen(k, ".htaccess.txt", b"x")["name"] == "htaccess.txt")
    pruef("Sonderzeichen werden ersetzt",
          K.ablegen(k, "C2H6 Scan (neu).csv", b"x")["name"] == "C2H6_Scan__neu_.csv")
    pruef("falsche Endung abgewiesen", fehler(K.ablegen, k, "boese.cgi", b"x") is not None)
    pruef("zu grosse Datei abgewiesen",
          fehler(K.ablegen, k, "gross.png", b"0" * (KO.MAX_DATEI + 1)) is not None)
    namen = [e["name"] for e in K.liste(k)]
    pruef("die Liste zeigt die Dateien", sorted(namen) == sorted(
        ["scan.csv", "scan-2.csv", "x.csv", "htaccess.txt", "C2H6_Scan__neu_.csv"]), ", ".join(namen))
    pruef("holen nur, was in der Liste steht",
          fehler(K.holen, k, "../" + k + "/scan.csv") is not None and
          fehler(K.holen, k, "/etc/passwd") is not None)
    daten, typ, name = K.holen(k, "scan.csv")
    pruef("holen liefert Inhalt, Typ und Name", daten == b"a;b\n1;2\n" and typ.startswith("text/csv"))
    z = zipfile.ZipFile(io.BytesIO(K.alle_zip(k)[0]))
    pruef("alles als ZIP", sorted(z.namelist()) == sorted(namen))
    K.loeschen(k, "x.csv")
    pruef("loeschen", "x.csv" not in [e["name"] for e in K.liste(k)])
    kb = K.kennung("b@hu-berlin.de")
    pruef("ein anderes Konto sieht den Ordner nicht", K.liste(kb) == [])

    # --- bearbeiten(): wie das CGI es aufruft -----------------------------------
    r = K.bearbeiten({"aktion": "ablegen", "name": "bild.png",
                      "inhalt": base64.b64encode(b"\x89PNG..").decode()}, tok)
    pruef("ablegen ueber bearbeiten() mit Token", r.get("name") == "bild.png")
    e = fehler(K.bearbeiten, {"aktion": "liste"}, None)
    pruef("Ordneraktion ohne Token: 401", e is not None and e.status.startswith("401"))
    e = fehler(K.bearbeiten, {"aktion": "liste"}, tok[:-1] + ("0" if tok[-1] != "0" else "1"))
    pruef("Ordneraktion mit gefaelschtem Token: 401", e is not None and e.status.startswith("401"))
    pruef("unbekannte Aktion abgewiesen", fehler(K.bearbeiten, {"aktion": "rm"}, tok) is not None)

    # --- Die Adresse steht nirgends ---------------------------------------------
    gefunden = []
    for wurzel, _, dateien in os.walk(WURZEL):
        for d in dateien + [os.path.basename(wurzel)]:
            pfad = os.path.join(wurzel, d)
            inhalt = open(pfad, "rb").read() if os.path.isfile(pfad) else b""
            for a in (ADR, "anna", "beispiel"):
                if a.encode() in inhalt or a in pfad:
                    gefunden.append(pfad)
    pruef("die Adresse steht in keiner Datei und keinem Namen", not gefunden, ", ".join(gefunden))
    pruef("Passwoerter stehen nicht im Klartext da",
          not any(pw.encode() in open(os.path.join(WURZEL, "konten", f), "rb").read()
                  for pw in (pw1, pw2, pw3) for f in os.listdir(os.path.join(WURZEL, "konten"))))

    # --- Mailgrenze fuer alle zusammen ------------------------------------------
    POST.clear()
    for i in range(KO.MAILS_JE_STUNDE + 3):
        fehler(K.passwort_anfordern, "n%d@hu-berlin.de" % i)
    pruef("hoechstens %d Mails je Stunde" % KO.MAILS_JE_STUNDE,
          len(POST) == KO.MAILS_JE_STUNDE, "%d verschickt" % len(POST))
    # (Annas drei Mails liegen hier schon mehr als 12 Stunden zurueck.)

    # Scheitert die Mail, bleibt alles, wie es war - auch die Pause.
    uhr.t += 3601
    def kaputt(*a):
        raise KO.KontoFehler("sendmail kaputt", "502 Bad Gateway")
    Kk = KO.Konten(WURZEL, mailer=kaputt, jetzt=uhr)
    e = fehler(Kk.passwort_anfordern, "neu@hu-berlin.de")
    pruef("Mail gescheitert: Fehler kommt an, kein Konto angelegt",
          e is not None and Kk._lesen(Kk.kennung("neu@hu-berlin.de")) is None)

    # --- Aufraeumen --------------------------------------------------------------
    vorher = len(os.listdir(os.path.join(WURZEL, "konten")))
    uhr.t += KO.UNBENUTZT_TAGE * 86400 + 1
    weg = K.aufraeumen()
    pruef("nie benutzte Konten verschwinden nach %d Tagen" % KO.UNBENUTZT_TAGE,
          weg == vorher - 1 and K._lesen(k) is not None, "%d von %d" % (weg, vorher))
    uhr.t += KO.UNGESEHEN_TAGE * 86400
    K.aufraeumen()
    pruef("nach %d Tagen ohne Anmeldung: Konto und Ordner weg" % KO.UNGESEHEN_TAGE,
          K._lesen(k) is None and not os.path.exists(os.path.join(WURZEL, "ordner", k)))
finally:
    shutil.rmtree(WURZEL, ignore_errors=True)


# --- Das ganze CGI, wie Apache es startet ---------------------------------------
# In einer Kopie des Webverzeichnisses, so wie deploy.sh es hochlaedt: Seite,
# Pforte, Anmeldeseite, CGI und Module nebeneinander. Mit eigener Ablage
# (MOLBAU_DATEN) und Mails in eine Datei (MOLBAU_MAIL_PROTOKOLL). Der
# Rechenkern fehlt hier - fuer die Frage, ob eine Anfrage an der Anmeldung
# vorbeikommt, genuegt das.
import subprocess

PROJEKT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
TMP = tempfile.mkdtemp(prefix="molbau-cgi-")
try:
    WEB = os.path.join(TMP, "web")
    os.mkdir(WEB)
    for quelle in ("index.html", "deploy/www2/xtb.cgi", "deploy/www2/seite.cgi",
                   "deploy/www2/konten.py", "deploy/www2/anmelden.html"):
        shutil.copy(os.path.join(PROJEKT, quelle), WEB)
    DATEN = os.path.join(TMP, "molbau-daten")
    os.mkdir(DATEN)
    PROTO = os.path.join(TMP, "post.jsonl")

    def cgi(auftrag=None, cookie=None, daten=DATEN, skript="xtb.cgi", kopf_token=None):
        env = {"PATH": os.environ.get("PATH", ""), "MOLBAU_MAIL_PROTOKOLL": PROTO,
               "HTTP_HOST": "www2.example", "SCRIPT_NAME": "/seite/" + skript, "HTTPS": "on"}
        if daten:
            env["MOLBAU_DATEN"] = daten
        if cookie:
            env["HTTP_COOKIE"] = cookie
        if kopf_token:
            env["HTTP_X_MOLBAU_TOKEN"] = kopf_token
        rumpf = b""
        if auftrag is None:
            env["REQUEST_METHOD"] = "GET"
        else:
            rumpf = json.dumps(auftrag).encode()
            env.update(REQUEST_METHOD="POST", CONTENT_LENGTH=str(len(rumpf)))
        p = subprocess.run([sys.executable, os.path.join(WEB, skript)], input=rumpf, env=env,
                           stdout=subprocess.PIPE, timeout=60)
        kopf, _, koerper = p.stdout.partition(b"\r\n\r\n")
        kopf = kopf.decode("latin-1")
        status = int(kopf.split("Status:")[1].split()[0])
        if "application/json" in kopf:
            return status, json.loads(koerper), kopf
        return status, koerper, kopf

    def setcookie(kopf):
        for z in kopf.split("\r\n"):
            if z.lower().startswith("set-cookie:"):
                return z.split(":", 1)[1].strip()
        return None

    # --- Pforte ohne Anmeldung --------------------------------------------------
    st, roh, kopf = cgi(skript="seite.cgi")
    pruef("Pforte: ohne Anmeldung die Anmeldeseite, nicht die Seite",
          st == 200 and b'id="anmeldeSeite"' in roh and b'id="pse"' not in roh)
    pruef("Pforte: nicht zwischenspeichern, haengt am Cookie",
          "no-store" in kopf and "Vary: Cookie" in kopf)
    st, roh, _ = cgi(skript="seite.cgi", daten=os.path.join(TMP, "fehlt"))
    pruef("Pforte: ohne Ablage verschlossen (503), nicht offen",
          st == 503 and b'id="pse"' not in roh)
    st, roh, _ = cgi(skript="seite.cgi", cookie="molbau_token=v1.unsinn.1.2")
    pruef("Pforte: gefaelschtes Cookie - Anmeldeseite", b'id="anmeldeSeite"' in roh)

    st, j, _ = cgi({"aktion": "konten_auskunft"})
    pruef("CGI: Auskunft ohne Anmeldung", st == 200 and j.get("konten") is True and
          j.get("angemeldet") is False)
    st, j, _ = cgi({"aktion": "passwort_anfordern", "adresse": "jemand@gmail.com"})
    pruef("CGI: fremde Domain abgewiesen", st == 400 and not os.path.exists(PROTO), str(j.get("fehler"))[:50])
    st, j, _ = cgi({"aktion": "passwort_anfordern", "adresse": "test.person@hu-berlin.de"})
    post = [json.loads(z) for z in open(PROTO)] if os.path.exists(PROTO) else []
    pruef("CGI: Passwort angefordert, Mail mit Link zur Seite",
          st == 200 and len(post) == 1 and "https://www2.example/seite/" in post[0]["text"],
          "Status %d" % st)
    pw = next((z.strip() for z in post[0]["text"].splitlines() if z.strip().count("-") == 2
               and len(z.strip()) == 14), None) if post else None

    # --- Anmelden setzt das Cookie ------------------------------------------------
    st, j, kopf = cgi({"aktion": "anmelden", "adresse": "test.person@hu-berlin.de", "passwort": pw})
    sc = setcookie(kopf) or ""
    pruef("CGI: anmelden setzt ein Cookie", st == 200 and sc.startswith("molbau_token=v1."), sc[:40])
    pruef("CGI: Cookie HttpOnly, SameSite=Strict, Secure, nur dieser Pfad, 12 h",
          all(t in sc for t in ("HttpOnly", "SameSite=Strict", "Secure", "Path=/seite/",
                                "Max-Age=%d" % KO.TOKEN_SEKUNDEN)), sc[sc.find(";"):])
    pruef("CGI: das Token steht nicht im Rumpf (JavaScript soll es nie sehen)",
          "token" not in j and "v1." not in json.dumps(j))
    COOKIE = sc.split(";")[0]

    st, roh, _ = cgi(skript="seite.cgi", cookie="anderes=1; " + COOKIE)
    pruef("Pforte: mit Cookie die Seite", st == 200 and b'id="pse"' in roh)
    st, j, _ = cgi({"aktion": "konten_auskunft"}, COOKIE)
    pruef("CGI: Auskunft mit Cookie: angemeldet", j.get("angemeldet") is True)

    # --- Ordner mit Cookie -------------------------------------------------------
    st, j, _ = cgi({"aktion": "ablegen", "name": "wasser.xyz",
                    "inhalt": base64.b64encode(b"3\n\nO 0 0 0\n").decode()}, COOKIE)
    pruef("CGI: ablegen mit Cookie", st == 200 and j.get("name") == "wasser.xyz")
    st, j, _ = cgi({"aktion": "ablegen", "name": "x.xyz", "inhalt": "eA=="})
    pruef("CGI: ablegen ohne Anmeldung: 401", st == 401)
    st, roh, kopf = cgi({"aktion": "holen", "name": "wasser.xyz"}, COOKIE)
    pruef("CGI: holen liefert die Datei, nicht JSON",
          st == 200 and roh == b"3\n\nO 0 0 0\n" and 'filename="wasser.xyz"' in kopf)
    st, roh, kopf = cgi({"aktion": "alle_zip"}, COOKIE)
    pruef("CGI: ZIP", st == 200 and "application/zip" in kopf and
          zipfile.ZipFile(io.BytesIO(roh)).namelist() == ["wasser.xyz"])

    # --- Rechnen: Cookie statt gemeinsamem Passwort -----------------------------------
    # Ohne Anmeldung 401. Mit Cookie kommt die Anfrage an der Anmeldung vorbei
    # (und scheitert hier erst am fehlenden Rechenkern, 503).
    st, j, _ = cgi()
    pruef("CGI: Rechendienst ohne Anmeldung: 401", st == 401 and j.get("anmeldung"))
    st, j, _ = cgi(None, COOKIE)
    pruef("CGI: Rechendienst mit Cookie: an der Anmeldung vorbei", st != 401, "Status %d" % st)
    st, j, _ = cgi(None, kopf_token=COOKIE.split("=", 1)[1])
    pruef("CGI: Token im Kopf geht auch (fuer Skripte)", st != 401, "Status %d" % st)
    st, j, _ = cgi(None, COOKIE[:-2] + "00")
    pruef("CGI: Rechendienst mit gefaelschtem Cookie: 401", st == 401)

    # --- Abmelden ------------------------------------------------------------------
    st, j, kopf = cgi({"aktion": "abmelden"}, COOKIE)
    sc = setcookie(kopf) or ""
    pruef("CGI: abmelden loescht das Cookie", st == 200 and sc.startswith("molbau_token=;") and
          "Max-Age=0" in sc, sc[:50])

    gefunden = [os.path.join(w, d) for w, _, ds in os.walk(DATEN) for d in ds
                if b"test.person" in open(os.path.join(w, d), "rb").read()]
    pruef("CGI: die Adresse steht in keiner Datei der Ablage", not gefunden, ", ".join(gefunden))
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print()
if SCHLECHT:
    print("%d PRUEFUNG(EN) FEHLGESCHLAGEN" % SCHLECHT)
    sys.exit(1)
print("ALLE %d PRUEFUNGEN BESTANDEN" % GUT)
