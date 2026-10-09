"""Anmeldung und eigener Ordner fuer den Molekuelbaukasten auf www2.

    Adresse (@hu-berlin.de) --> Passwort per Mail --> Anmeldung --> Ordner

Wer sich anmeldet, bekommt einen Ordner auf dem Server, in den die
Exportknoepfe der Seite schreiben, und einen Knopf, der ihn wieder
herunterlaedt.

**Die Adresse wird nirgends gespeichert.** Gespeichert wird ihr HMAC mit
einem Schluessel (Pfeffer), der nur hier liegt; nach diesem Wert heissen
Kontodatei und Ordner. Ein blosser SHA-256 reichte nicht: HU-Adressen sind
erratbar (vorname.nachname@, cms-Kennungen), und eine Namensliste waere in
Sekunden durchprobiert. Im Klartext existiert die Adresse nur, solange die
eine Anfrage laeuft, die das Passwort verschickt.

Was das *nicht* leistet, steht besser hier als nirgends: das CGI laeuft als
'webserv', wie die CGIs der anderen Einrichtungen auf diesem Server auch
(kein cgiwrap). Was es lesen kann, koennen sie auch lesen - den Pfeffer,
die Kontodateien und die abgelegten Dateien. Der Pfeffer schuetzt gegen ein
Leck nach aussen, nicht gegen die Mitbewohner. Die Dateien im Ordner liegen
unverschluesselt; das ist so entschieden, weil ein vergessenes Passwort
sonst die Daten mitnaehme.

Passwoerter: zufaellig, per Mail, als PBKDF2 gespeichert. Ein neu
angefordertes Passwort gilt *zusaetzlich* zum alten, bis es benutzt wird -
sonst koennte jeder, der eine Adresse kennt, deren Passwort mit einer
Anforderung ungueltig machen.

Anmeldung: ein Zeichen (Token) mit Ablaufzeit und HMAC, 12 Stunden gueltig.
Kein Sitzungsspeicher auf dem Server. Das CGI legt es in ein Cookie
(HttpOnly, SameSite=Strict): die Seite selbst kommt nur mit gueltigem
Cookie heraus (seite.cgi), und JavaScript kann es nicht lesen.

Ohne Netz und ohne Mailer pruefbar: test/konten_pruefen.py setzt einen
eigenen Ordner und einen Mailer, der nur mitschreibt.
"""

import base64, fcntl, hashlib, hmac, io, json, os, re, secrets, subprocess
import time, zipfile
from email.message import EmailMessage

# --- Grenzen ----------------------------------------------------------------
TOKEN_SEKUNDEN   = 12 * 3600
MAIL_PAUSE       = 600          # je Konto: hoechstens eine Mail in 10 min
MAILS_JE_STUNDE  = 30           # fuer alle zusammen - gegen Mailbomben
PBKDF2_RUNDEN    = 200_000
MAX_DATEI        = 1_400_000    # Byte - als Base64 ein Drittel mehr, und
                                # xtb.cgi nimmt hoechstens 2 MB je Anfrage
MAX_ORDNER       = 50_000_000
MAX_DATEIEN      = 200
UNBENUTZT_TAGE   = 7            # angefordert, nie angemeldet
UNGESEHEN_TAGE   = 180          # Konto samt Ordner weg

ENDUNGEN = {".png": "image/png", ".csv": "text/csv; charset=utf-8",
            ".xyz": "chemical/x-xyz", ".txt": "text/plain; charset=utf-8"}

# Ohne Verwechsler (0/O, 1/l/I): das Passwort wird aus einer Mail abgetippt.
ZEICHEN = "abcdefghjkmnpqrstuvwxyz23456789"

ADRESSE = re.compile(r"^[a-z0-9._%+-]+@([a-z0-9-]+\.)*hu-berlin\.de$")

SENDMAIL = "/usr/sbin/sendmail"


class KontoFehler(Exception):
    """Fehler mit Text fuer die Seite und HTTP-Status."""
    def __init__(self, text, status="400 Bad Request"):
        Exception.__init__(self, text)
        self.status = status


def adresse_pruefen(adresse):
    """Kleingeschrieben und ohne Raender - oder KontoFehler.

    Die Domain wird am Ende verankert und mit '@' oder '.' davor: sonst
    ginge 'jemand@evilhu-berlin.de' durch.
    """
    a = str(adresse or "").strip().lower()
    if len(a) > 254 or not ADRESSE.match(a):
        raise KontoFehler("Bitte eine Adresse der Humboldt-Universitaet angeben "
                          "(endet auf hu-berlin.de).")
    return a


def sendmail_mailer(an, betreff, text, von=None):
    """Mail ueber das lokale sendmail - auf www2 vorhanden (nachgemessen)."""
    m = EmailMessage()
    m["To"] = an
    m["Subject"] = betreff
    if von:
        m["From"] = von
    m.set_content(text)
    # Die Adresse geht auf stdin, nicht in die Argumentliste: -t liest die
    # Empfaenger aus dem Kopf. Sie taucht so auch in keiner Prozessliste auf.
    p = subprocess.run([SENDMAIL, "-t", "-oi"], input=m.as_bytes(),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
    if p.returncode != 0:
        raise KontoFehler("Die Mail konnte nicht verschickt werden (sendmail %d)."
                          % p.returncode, "502 Bad Gateway")


def protokoll_mailer(datei):
    """Statt zu verschicken in eine Datei schreiben - nur fuer Pruefungen
    des ganzen CGI am eigenen Rechner (MOLBAU_MAIL_PROTOKOLL)."""
    def mailer(an, betreff, text, von=None):
        with open(datei, "a") as f:
            f.write(json.dumps({"an": an, "betreff": betreff, "text": text}) + "\n")
    return mailer


class Konten:
    def __init__(self, wurzel, mailer=None, jetzt=time.time, von=None):
        self.wurzel = wurzel
        if mailer is None and os.environ.get("MOLBAU_MAIL_PROTOKOLL"):
            mailer = protokoll_mailer(os.environ["MOLBAU_MAIL_PROTOKOLL"])
        self.mailer = mailer or sendmail_mailer
        self.jetzt = jetzt
        self.von = von
        self.konten = os.path.join(wurzel, "konten")
        self.ordner = os.path.join(wurzel, "ordner")
        for d in (self.konten, self.ordner):
            os.makedirs(d, exist_ok=True)
        self.pfeffer = self._pfeffer()

    # --- Grundlagen ---------------------------------------------------------
    def _pfeffer(self):
        """32 Zufallsbytes, beim ersten Aufruf angelegt. O_EXCL, damit zwei
        gleichzeitige erste Anfragen nicht zwei verschiedene schreiben."""
        pfad = os.path.join(self.wurzel, ".pfeffer")
        try:
            fd = os.open(pfad, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(secrets.token_hex(32))
        except FileExistsError:
            pass
        with open(pfad) as f:
            wert = f.read().strip()
        if len(wert) != 64:
            raise KontoFehler("Pfefferdatei ist beschaedigt.", "500 Internal Server Error")
        return bytes.fromhex(wert)

    def kennung(self, adresse):
        return hmac.new(self.pfeffer, b"konto|" + adresse_pruefen(adresse).encode(),
                        hashlib.sha256).hexdigest()

    def _kontodatei(self, kennung):
        if not re.fullmatch(r"[0-9a-f]{64}", kennung or ""):
            raise KontoFehler("ungueltige Kennung")
        return os.path.join(self.konten, kennung + ".json")

    def _lesen(self, kennung):
        try:
            with open(self._kontodatei(kennung)) as f:
                return json.load(f)
        except FileNotFoundError:
            return None

    def _schreiben(self, kennung, konto):
        # Erst daneben schreiben, dann umbenennen: ein abgebrochener Lauf
        # hinterlaesst nie eine halbe Kontodatei.
        pfad = self._kontodatei(kennung)
        tmp = pfad + ".%d.tmp" % os.getpid()
        with open(tmp, "w") as f:
            json.dump(konto, f)
        os.replace(tmp, pfad)

    @staticmethod
    def _ableiten(passwort, salz):
        return hashlib.pbkdf2_hmac("sha256", passwort.encode("utf-8"), salz,
                                   PBKDF2_RUNDEN).hex()

    # --- Passwort anfordern -------------------------------------------------
    def _mail_erlaubt(self):
        """Hoechstens MAILS_JE_STUNDE Mails insgesamt. Unter einer Sperre,
        sonst zaehlen zwei gleichzeitige Anfragen beide die alte Liste."""
        pfad = os.path.join(self.wurzel, "mails.json")
        with open(os.path.join(self.wurzel, ".mails.sperre"), "a") as sperre:
            fcntl.flock(sperre, fcntl.LOCK_EX)
            try:
                with open(pfad) as f:
                    zeiten = json.load(f)
            except (FileNotFoundError, ValueError):
                zeiten = []
            t = self.jetzt()
            zeiten = [z for z in zeiten if t - z < 3600]
            if len(zeiten) >= MAILS_JE_STUNDE:
                return False
            zeiten.append(t)
            with open(pfad + ".tmp", "w") as f:
                json.dump(zeiten, f)
            os.replace(pfad + ".tmp", pfad)
            return True

    def passwort_anfordern(self, adresse, seite=""):
        a = adresse_pruefen(adresse)
        k = self.kennung(a)
        t = self.jetzt()
        konto = self._lesen(k) or {"v": 1, "angelegt": t, "gesehen": None,
                                   "passwoerter": [], "letzte_mail": 0}
        if t - konto.get("letzte_mail", 0) < MAIL_PAUSE:
            warte = int((MAIL_PAUSE - (t - konto["letzte_mail"])) // 60) + 1
            raise KontoFehler("Fuer diese Adresse ist gerade erst ein Passwort "
                              "verschickt worden. Bitte im Postfach nachsehen "
                              "(auch im Spam) oder in %d min noch einmal." % warte,
                              "429 Too Many Requests")
        if not self._mail_erlaubt():
            raise KontoFehler("Gerade werden sehr viele Passwoerter angefordert. "
                              "Bitte in einer Stunde noch einmal.",
                              "429 Too Many Requests")

        passwort = "-".join("".join(secrets.choice(ZEICHEN) for _ in range(4))
                            for _ in range(3))
        salz = secrets.token_bytes(16)
        # Das neue gilt zusaetzlich: nur ein schon benutztes altes bleibt,
        # unbenutzte aeltere Anforderungen fallen weg.
        behalten = [p for p in konto["passwoerter"] if p.get("benutzt")][-1:]
        konto["passwoerter"] = behalten + [{"salz": salz.hex(),
                                            "hash": self._ableiten(passwort, salz),
                                            "seit": t, "benutzt": False}]
        konto["letzte_mail"] = t

        text = ("Ihr Passwort fuer den Molekuelbaukasten:\n\n    %s\n\n"
                "Anmelden mit dieser Adresse und dem Passwort%s\n\n"
                "Ein frueheres Passwort gilt weiter, bis Sie dieses benutzen.\n"
                "Haben Sie keines angefordert, koennen Sie diese Mail einfach\n"
                "loeschen - ohne Anmeldung geschieht nichts.\n\n"
                "Gespeichert wird nicht Ihre Adresse, sondern nur ein\n"
                "Pruefwert daraus. Konto und Ordner werden geloescht, wenn\n"
                "sie %d Tage nicht benutzt wurden.\n\n"
                "(automatisch verschickt - bitte nicht antworten)\n"
                % (passwort, (" unter\n\n    " + seite) if seite else ".", UNGESEHEN_TAGE))
        # Erst verschicken, dann speichern: scheitert die Mail, bleibt das
        # Konto, wie es war, und die Pause beginnt nicht.
        self.mailer(a, "Molekuelbaukasten: Ihr Passwort", text, self.von)
        self._schreiben(k, konto)
        return {"ok": True, "verschickt": True}

    # --- Anmelden -------------------------------------------------------------
    def anmelden(self, adresse, passwort):
        a = adresse_pruefen(adresse)
        k = self.kennung(a)
        konto = self._lesen(k)
        passwort = str(passwort or "").strip().lower()
        treffer = None
        for p in (konto or {}).get("passwoerter", []):
            ist = self._ableiten(passwort, bytes.fromhex(p["salz"]))
            if hmac.compare_digest(ist, p["hash"]):
                treffer = p
        if not treffer:
            # Dieselbe Antwort fuer "kein Konto" und "falsches Passwort".
            raise KontoFehler("Adresse oder Passwort stimmen nicht.",
                              "401 Unauthorized")
        # Mit dem neuen angemeldet: das alte ist erledigt. Mit dem alten: ein
        # noch offenes neues bleibt stehen, es kann ja gleich benutzt werden.
        if treffer.get("benutzt"):
            konto["passwoerter"] = [treffer] + [p for p in konto["passwoerter"]
                                                if p is not treffer and not p.get("benutzt")]
        else:
            treffer["benutzt"] = True
            konto["passwoerter"] = [treffer]
        konto["gesehen"] = self.jetzt()
        self._schreiben(k, konto)
        return {"ok": True, "token": self.token(k), "gueltig": TOKEN_SEKUNDEN}

    def token(self, kennung):
        ablauf = int(self.jetzt()) + TOKEN_SEKUNDEN
        nutz = "%s.%d" % (kennung, ablauf)
        sig = hmac.new(self.pfeffer, b"token|" + nutz.encode(), hashlib.sha256).hexdigest()[:32]
        return "v1.%s.%s" % (nutz, sig)

    def token_pruefen(self, token):
        """Kennung oder None. Ein abgelaufenes, veraendertes oder zu einem
        geloeschten Konto gehoerendes Token gilt nicht."""
        teile = str(token or "").split(".")
        if len(teile) != 4 or teile[0] != "v1":
            return None
        _, k, ablauf, sig = teile
        nutz = "%s.%s" % (k, ablauf)
        soll = hmac.new(self.pfeffer, b"token|" + nutz.encode(), hashlib.sha256).hexdigest()[:32]
        if not hmac.compare_digest(soll, sig):
            return None
        try:
            if int(ablauf) < self.jetzt():
                return None
        except ValueError:
            return None
        konto = self._lesen(k)
        if not konto:
            return None
        return k

    # --- Ordner ---------------------------------------------------------------
    def _ordner(self, kennung):
        self._kontodatei(kennung)                 # prueft die Form
        d = os.path.join(self.ordner, kennung)
        os.makedirs(d, exist_ok=True)
        return d

    @staticmethod
    def dateiname(name):
        """Nur Buchstaben, Ziffern, . _ -, und eine erlaubte Endung.

        Ein Pfad schrumpft auf seinen letzten Teil - '../x.csv' wird 'x.csv',
        nicht ein Platz ausserhalb des Ordners.
        """
        name = os.path.basename(str(name or "").replace("\\", "/"))
        stamm, endung = os.path.splitext(name)
        endung = endung.lower()
        if endung not in ENDUNGEN:
            raise KontoFehler("Nur %s lassen sich ablegen."
                              % ", ".join(sorted(ENDUNGEN)))
        stamm = re.sub(r"[^A-Za-z0-9._-]", "_", stamm).lstrip(".")[:80] or "datei"
        return stamm + endung

    def ablegen(self, kennung, name, daten):
        if len(daten) > MAX_DATEI:
            raise KontoFehler("Die Datei ist zu gross (hoechstens %.1f MB)."
                              % (MAX_DATEI / 1e6), "413 Payload Too Large")
        d = self._ordner(kennung)
        vorhanden = self.liste(kennung)
        if len(vorhanden) >= MAX_DATEIEN:
            raise KontoFehler("Der Ordner ist voll (%d Dateien). Bitte erst "
                              "aufraeumen." % MAX_DATEIEN, "507 Insufficient Storage")
        if sum(e["groesse"] for e in vorhanden) + len(daten) > MAX_ORDNER:
            raise KontoFehler("Der Ordner ist voll (%d MB). Bitte erst aufraeumen."
                              % (MAX_ORDNER // 1_000_000), "507 Insufficient Storage")
        name = self.dateiname(name)
        # Nicht ueberschreiben: scan.csv zweimal heisst scan.csv und scan-2.csv.
        stamm, endung = os.path.splitext(name)
        n = 1
        while os.path.exists(os.path.join(d, name)):
            n += 1
            name = "%s-%d%s" % (stamm, n, endung)
        tmp = os.path.join(d, ".%s.%d.tmp" % (name, os.getpid()))
        with open(tmp, "wb") as f:
            f.write(daten)
        os.replace(tmp, os.path.join(d, name))
        return {"ok": True, "name": name}

    def liste(self, kennung):
        d = self._ordner(kennung)
        raus = []
        for name in os.listdir(d):
            if name.startswith("."):
                continue
            st = os.stat(os.path.join(d, name))
            raus.append({"name": name, "groesse": st.st_size, "zeit": int(st.st_mtime)})
        raus.sort(key=lambda e: -e["zeit"])
        return raus

    def _vorhandene(self, kennung, name):
        """Pfad einer Datei, die es im Ordner gibt - nachgeschlagen in der
        Liste, nicht zusammengesetzt aus dem, was ankam."""
        for e in self.liste(kennung):
            if e["name"] == name:
                return os.path.join(self._ordner(kennung), e["name"])
        raise KontoFehler("Diese Datei gibt es nicht.", "404 Not Found")

    def holen(self, kennung, name):
        pfad = self._vorhandene(kennung, name)
        with open(pfad, "rb") as f:
            daten = f.read()
        return daten, ENDUNGEN.get(os.path.splitext(pfad)[1].lower(),
                                   "application/octet-stream"), os.path.basename(pfad)

    def loeschen(self, kennung, name):
        os.remove(self._vorhandene(kennung, name))
        return {"ok": True}

    def alle_zip(self, kennung):
        puffer = io.BytesIO()
        with zipfile.ZipFile(puffer, "w", zipfile.ZIP_DEFLATED) as z:
            for e in self.liste(kennung):
                z.write(os.path.join(self._ordner(kennung), e["name"]), e["name"])
        return puffer.getvalue(), "application/zip", "molekuelbaukasten.zip"

    # --- Aufraeumen -----------------------------------------------------------
    def aufraeumen(self):
        """Konten weg, die nie benutzt wurden (nach UNBENUTZT_TAGE) oder
        lange nicht mehr (nach UNGESEHEN_TAGE) - samt Ordner."""
        t = self.jetzt()
        weg = 0
        for datei in os.listdir(self.konten):
            if not datei.endswith(".json"):
                continue
            k = datei[:-5]
            try:
                konto = self._lesen(k)
            except (ValueError, KontoFehler):
                continue
            if not konto:
                continue
            gesehen = konto.get("gesehen")
            alt = (gesehen is None and t - konto.get("angelegt", t) > UNBENUTZT_TAGE * 86400) \
                or (gesehen is not None and t - gesehen > UNGESEHEN_TAGE * 86400)
            if not alt:
                continue
            d = os.path.join(self.ordner, k)
            if os.path.isdir(d):
                for name in os.listdir(d):
                    os.remove(os.path.join(d, name))
                os.rmdir(d)
            os.remove(os.path.join(self.konten, datei))
            weg += 1
        return weg

    # --- Eine Anfrage beantworten ----------------------------------------------
    # Ohne Anmeldung: Auskunft, Passwort anfordern, Anmelden.
    # Mit Token: alles, was den eigenen Ordner betrifft.
    OFFEN = ("konten_auskunft", "passwort_anfordern", "anmelden", "abmelden")
    ORDNER = ("ablegen", "liste", "holen", "loeschen", "alle_zip")
    AKTIONEN = OFFEN + ORDNER

    def bearbeiten(self, auftrag, token=None, seite=""):
        """dict (als JSON zu senden) oder (Bytes, Typ, Dateiname)."""
        aktion = auftrag.get("aktion")
        if aktion == "konten_auskunft":
            return {"ok": True, "konten": True, "angemeldet": bool(self.token_pruefen(token))}
        if aktion == "abmelden":
            # Das Token selbst bleibt bis zu seinem Ablauf gueltig - es gibt
            # keinen Sitzungsspeicher, in dem es sich streichen liesse. Das
            # CGI loescht das Cookie; mehr braucht es nicht, weil das Token
            # nie anders als im Cookie die Seite verlaesst.
            return {"ok": True, "abgemeldet": True}
        if aktion == "passwort_anfordern":
            return self.passwort_anfordern(auftrag.get("adresse"), seite)
        if aktion == "anmelden":
            antwort = self.anmelden(auftrag.get("adresse"), auftrag.get("passwort"))
            # Gelegentlich, nicht bei jeder Anmeldung: das Aufraeumen liest
            # alle Kontodateien.
            if secrets.randbelow(20) == 0:
                self.aufraeumen()
            return antwort
        if aktion not in self.ORDNER:
            raise KontoFehler("unbekannte Aktion")

        k = self.token_pruefen(token)
        if not k:
            raise KontoFehler("Nicht angemeldet oder Anmeldung abgelaufen - bitte "
                              "neu anmelden.", "401 Unauthorized")
        if aktion == "ablegen":
            try:
                daten = base64.b64decode(auftrag.get("inhalt") or "", validate=True)
            except ValueError:
                raise KontoFehler("Inhalt ist kein gueltiges Base64.")
            return self.ablegen(k, auftrag.get("name"), daten)
        if aktion == "liste":
            return {"ok": True, "dateien": self.liste(k)}
        if aktion == "holen":
            return self.holen(k, auftrag.get("name"))
        if aktion == "loeschen":
            return self.loeschen(k, auftrag.get("name"))
        return self.alle_zip(k)
