# Betrieb auf www2.hu-berlin.de

Oeffentlich auf Port 443, CA-vertrauenswuerdiges Zertifikat, kein VPN, kein
sudo - dasselbe Konto und derselbe Host wie beim Analysis-Trainer, nur ein
anderes Verzeichnis.

```
Studierende (beliebiges Netz)      www2.hu-berlin.de
      |                                    |
      | HTTPS 443                          |
      v                                    |
+-------------------------------------+    |
| Apache                              |    |
|   ~/molekuelbaukasten/index.html    |    |
|   ~/molekuelbaukasten/vendor/...    |    |
|   ~/molekuelbaukasten/beispiele/... |    |
|   ~/molekuelbaukasten/xtb.cgi ------|----+--> ~/xtb/bin/xtb
|   ~/molekuelbaukasten/rechen_kern.py   |         (GFN2-xTB, im Konto)
+-------------------------------------+    |
                                           |
   das Zeichnen und das Kraftfeld ---------+
   laufen im Browser (three.js)
```

Zwei Betriebsarten in einer Seite: **das Kraftfeld laeuft im Browser** und
braucht den Server nicht, **GFN2-xTB laeuft auf dem Server** und wird
zugeschaltet, wer es braucht. Fehlt xtb, bleibt die Seite vollstaendig
benutzbar - sie kann dann nur kein xtb.

## Der Unterschied zum Analysis-Trainer

Der Trainer braucht cgiwrap, Python-Abhaengigkeiten, einen stabilen
Sitzungsschluessel und ein 700er-Verzeichnis, damit Apache den Quelltext nicht
ausliefert. Hier ist es weniger, aber nicht mehr nichts:

- **Die Seite selbst ist statisch, aber nicht offen.** Zeichnen, Kraftfeld,
  Optimieren, Scannen, Export - alles im Browser. Ausgeliefert wird sie aber
  nur nach **Anmeldung** mit einer Adresse `@hu-berlin.de` (siehe "Anmeldung
  und eigener Ordner"). Damit entsteht fuer jeden Nutzer ein Pseudonym, und
  fuer jeden, der exportiert, ein Ordner mit Dateien.
- **Der Rechendienst ist es nicht.** `xtb.cgi` startet ein Programm auf einem
  Server, der zwanzig anderen Einrichtungen gehoert. Deshalb hat er ein
  Passwort (sonst waere es ein offener Rechenzugang unter HU-Namen) und enge
  Grenzen: ein Thread, zwei gleichzeitige Auftraege, eine Minute, hoechstens
  100 Atome.
- **Kein cgiwrap.** Das CGI laeuft als `webserv`, nicht unter diesem Konto -
  nachgemessen. Was es lesen kann, koennen die CGIs der anderen
  Einrichtungen auch lesen. Daraus folgt alles Weitere: kein SSH-Schluessel
  hier, kein Passwort im Klartext, sondern eine PBKDF2-Ableitung in einer
  644-Datei.
- **Kein Sperrverzeichnis, aber zwei Sperren.** Dass das Home die
  DocumentRoot ist, faellt an zwei Stellen ins Gewicht: `~/xtb/` bekommt eine
  `.htaccess`, die jeden Abruf verbietet (sonst laegen dort 63 MB Programm als
  Download unter HU-Adresse), und `rechen_kern.py` wird ebenso gesperrt. Beides
  misst `deploy.sh` von aussen nach.
- **nichts neu zu starten.** Ein CGI ist kein Dienst: Apache startet es je
  Anfrage. Es gibt keinen Prozess, der haengenbleiben koennte.

Die Richtlinie verweist reines Lehrmaterial auf Moodle. Dagegen steht hier,
dass es keine Materialsammlung ist, sondern eine Anwendung mit einem
Rechenteil, der auf einen Server gehoert. Falls es beanstandet wird: die Seite
selbst laeuft genauso gut aus Moodle heraus oder von einem USB-Stick - sie
besteht aus zwei Dateien. Verloren ginge nur GFN2-xTB, denn ein Browser kann
keins starten.

## Erstinstallation

```bash
cp deploy/deploy.local.env.example deploy/deploy.local.env
$EDITOR deploy/deploy.local.env       # Werte wie beim Analysis-Trainer
deploy/www2/deploy.sh                 # die Seite
deploy/www2/xtb-installieren.sh       # xtb, einmalig
```

Das Verzeichnis wird angelegt, falls es fehlt. Ohne den zweiten Schritt laeuft
die Seite mit Kraftfeld, und `xtb.cgi` antwortet mit 503 und der Liste der
Pfade, unter denen es xtb gesucht hat.

Alle Skripte hier lesen `gemeinsam.sh` ein - Konto aus `deploy.local.env`,
eine offengehaltene SSH-Verbindung, Paket samt Pruefsumme holen, die
Sperr-`.htaccess` schreiben, von aussen nachmessen, dass etwas *nicht*
abrufbar ist. Wer ein weiteres Programm einrichtet, faengt dort an.

## xtb einrichten

```bash
deploy/www2/xtb-installieren.sh             # holen, pruefen, hochladen, testen
deploy/www2/xtb-installieren.sh --nur-test  # nur den Testlauf drueben
deploy/www2/xtb-installieren.sh --passwort  # nur das Dienstpasswort setzen
```

**Warum das ohne root geht:** das Linux-Paket der Grimme-Gruppe ist ein
statisch gebundenes Programm - nachgemessen, die ELF-Datei hat keine
`.dynamic`-Sektion und keine einzige `NEEDED`-Zeile. Kein glibc bestimmter
Fassung, keine Intel-Bibliotheken, kein `libgomp`: die Datei liegt im Konto
und laeuft. Von den 90 MB des Pakets werden nur `bin/xtb` und die
Parameterdateien uebertragen; die statischen Bibliotheken und die
Fortran-Modulverzeichnisse braucht hier niemand.

Das Skript prueft die Pruefsumme des Pakets gegen einen **fest eingetragenen**
Wert - eine Pruefsumme, die aus derselben Quelle stammt wie die Datei, prueft
nichts. Danach rechnet es drueben Wasser und einen Ethen-Diederscan und
prueft, ob der Scan sich ueberhaupt bewegt hat. Das ist der eigentliche Test:
ein Scan mit zu schwacher Zwangsfeder liefert n-mal dieselbe Geometrie, ohne
Fehler und mit Exit 0 (Einzelheiten bei `FEDER` in `rechen_kern.py`).

### Das Passwort

`--passwort` fragt danach und schreibt `~/.molbau-passwort-hash` mit den
Rechten 644. Beides ist Absicht:

- **644, nicht 600**, weil das CGI als `webserv` laeuft und an eine 600-Datei
  dieses Kontos nicht herankommt. Genau daran ist der erste Entwurf
  gescheitert.
- **Ableitung, nicht Klartext**, weil 644 auf diesem Server heisst: lesbar
  auch fuer die CGIs aller anderen Einrichtungen. Wer die Datei liest, hat
  damit weder Zugang zum Dienst noch ein Passwort, das anderswo noch einmal
  benutzt wird. PBKDF2, 200000 Runden - gut eine Zehntelsekunde je Anfrage,
  neben einem xtb-Lauf nicht messbar.

Das Passwort wandert ueber die Standardeingabe nach drueben, nie als
Befehlszeilenargument: auf einem geteilten Rechner steht die Prozessliste
allen offen.

**Der `Authorization`-Header kommt beim CGI nicht an.** Apache entfernt ihn,
bevor ein CGI ihn sieht - damit ein CGI nicht an fremde Anmeldedaten kommt.
Erst `CGIPassAuth On` (Apache 2.4.13+) hebt das auf, und ob `AllowOverride`
die Direktive in einer `.htaccess` zulaesst, steht nicht fest; eine unerlaubte
Direktive beantwortet das ganze Verzeichnis mit 500. Deshalb schickt die Seite
das Passwort zusaetzlich in einem eigenen Header, den Apache unveraendert
durchreicht:

    X-Molbau-Passwort: <Base64 der UTF-8-Bytes des Passworts>

Base64, weil Headerwerte nicht fuer beliebiges UTF-8 gemacht sind. Von aussen
messen heisst damit:

```bash
curl -sS -H "X-Molbau-Passwort: $(printf '%s' 'DASPASSWORT' | base64)" \
     https://www2.hu-berlin.de/mathetrainer/molekuelbaukasten/xtb.cgi
```

Das CGI unterscheidet in der Meldung, ob **gar kein** Passwort ankam oder ein
**falsches** - diese beiden Faelle waren einmal ein Satz, und der hat einen
Nachmittag gekostet.

**Einen Benutzernamen gibt es nicht.** HTTP Basic verlangt die Form
`benutzer:passwort`, also setzt die Seite `molbau` davor - aber das ist kein
Konto, weder auf www2 noch sonstwo, und das CGI wirft alles vor dem
Doppelpunkt weg. Es zaehlt nur das Passwort. Zum Nachmessen von aussen taugt
deshalb jeder Name:

```bash
curl -sS -u egal https://www2.hu-berlin.de/mathetrainer/molekuelbaukasten/xtb.cgi
```

curl fragt das Passwort dann ab, statt es in die History zu schreiben - das
setzt allerdings `CGIPassAuth On` voraus, sonst kommt das Passwort gar nicht
an und die Antwort sagt genau das. 200 heisst: der Dienst laeuft und das
Passwort stimmt. 401 mit "Passwort fehlt
oder ist falsch" heisst: die Datei ist lesbar, die Ableitung passt nicht. 401
mit einer Pfadliste heisst: keine Passwortdatei lesbar.

**Umlaute im Passwort** waren einmal eine Falle: `btoa` im Browser macht aus
jedem Zeichen ein Byte, schickt `ä` also als Latin-1, waehrend der Server
UTF-8 liest - dasselbe Passwort ist dann still falsch. Die Seite wandelt
inzwischen erst nach UTF-8 (`base64Utf8` in `index.html`). Wer eine aeltere
Fassung ausgeliefert hat, sieht den Fehler nur als "Passwort fehlt oder ist
falsch".

## MOPAC einrichten (zweites Programm, wahlweise)

```bash
deploy/www2/mopac-installieren.sh             # holen, pruefen, hochladen, testen
deploy/www2/mopac-installieren.sh --nur-test  # nur den Testlauf drueben
```

MOPAC 23.2.5, Apache-2.0, landet in `~/mopac/` und belegt 26 MB. Es ist
**nicht** noetig - ohne MOPAC bleibt PM6 in der Methodenliste als "nicht
eingerichtet" stehen. (GFN2-xTB ist abgeschaltet, siehe STATUS.md; ohne
MOPAC rechnet der Dienst also nichts.) Der Dienst startet jedes
Programm einmal, bevor er es anbietet: ein Binaerprogramm fuer die falsche
Architektur ist vorhanden und ausfuehrbar und laeuft trotzdem nicht, und der
Grund steht dann in der Meldung der Seite. Es liegt dort
fuer den einen Fall, den xtb nicht kann: ein echtes UHF mit getrennten Alpha-
und Beta-Orbitalen samt `<S**2>`, auch als Singulett. Alles, was unterwegs ein
Diradikal wird, braucht die gebrochene Symmetrie; xtbs `--uhf` setzt nur die Zahl ungepaarter
Elektronen, und `--tblite --spinpol` aendert am geschlossenschaligen Singulett
2.5e-09 Hartree - also nichts (nachgemessen).

Anders als xtb ist MOPAC dynamisch gebunden. Ohne root geht es trotzdem:
`libmopac.so.2` und Intels `libiomp5.so` liegen im Paket, und die Binaerdatei
findet sie ueber `RPATH=$ORIGIN/../lib` von selbst. Von aussen gebraucht werden
nur glibc >= 2.34 und die GCC-Laufzeit; das Skript misst die glibc-Fassung
drueben nach, bevor es etwas hochlaedt.

**Zur Pruefsumme:** openmopac veroeffentlicht zu diesem Paket keine. Der Wert
im Skript ist der beim ersten Holen gemessene. Er schuetzt gegen eine spaeter
veraenderte Datei, nicht gegen ein von Anfang an untergeschobenes Paket - bei
xtb ist die Lage besser, dort kommt die Summe aus der Veroeffentlichung.

### Was PM6 im Baukasten anders macht

| | GFN2-xTB | PM6 |
|---|---|---|
| Energie | Gesamtenergie in Hartree | Bildungsenthalpie in kcal/mol |
| Zwangsbedingungen | bis zu 10, federnd | genau eine, hart |
| offenschaliger Singulett | nein | UHF-Singulett, als Haken in der Oberflaeche |
| Bindungsordnungen | Wiberg, kommen mit | keine |

Die Energien der beiden sind **nicht** vergleichbar: eine Gesamtenergie und
eine Bildungsenthalpie sind verschiedene Groessen, nicht dieselbe in anderen
Einheiten. Differenzen auf einer Kurve sind vergleichbar, Absolutwerte nicht.
Die Einheit kommt deshalb in jeder Antwort des Dienstes mit und steht nicht
in der Seite fest.

**Nur eine Bedingung, und warum.** xtb nimmt Zwangsbedingungen als eigenen
Block neben der kartesischen Geometrie entgegen und haelt sie federnd. MOPAC
kann das nicht: es haelt fest, was in der Eingabe *vorkommt*, und eine
kartesische Eingabe enthaelt keinen Diederwinkel. Der Dienst baut deshalb je
Bedingung eine Z-Matrix, in der die gesuchte Groesse ausdruecklich ein
Eintrag ist - die Atome der Bedingung stehen darin zuerst, und zwar
rueckwaerts. Zwei Bedingungen lassen sich nicht beide an den Anfang derselben
Reihenfolge stellen; wer mehrere braucht, nimmt GFN2-xTB.

Eine Bedingung, die ueber ein gestrecktes Stueck laeuft (ein Diederwinkel um
eine Dreifachbindung herum), wird abgewiesen statt gerechnet. Dort ist sie
nicht definiert, und das Ergebnis waere nicht falsch, sondern beliebig.

Der Testlauf prueft nicht "startet es", sondern rechnet drei Bildungsenthalpien
und vergleicht sie mit hier gemessenen Werten (Abweichung > 0.5 kcal/mol bricht
ab). Der dritte Lauf ist zugleich eine Lehre in Testform:

| Lauf | erwartet | |
|---|---|---|
| planares Ethen | 15.70894 | |
| 90 Grad, CH2 planar erzwungen | 77.42065 | Barriere **61.7** kcal/mol |
| 90 Grad, nur ein Dieder fixiert | 43.72114 | Barriere **28.0** kcal/mol |

Die zweite Zahl ist die echte Torsion, die dritte ein Artefakt: mit nur *einem*
festgehaltenen Diederwinkel knickt das Molekuel beide Kohlenstoffe um 0.65 A
aus der Ebene, statt sich zu verdrillen. Die Doppelbindung wird nie gebrochen,
und heraus kommt weniger als die halbe Barriere. Das haengt an der
Zwangsbedingung, nicht am Programm - RHF, UHF, CI und DFT zeigen es alle
gleichermassen.

## Anmeldung und eigener Ordner

**Die Seite gibt es nur mit Anmeldung.** Adresse `@hu-berlin.de` (auch
Unterdomains), Passwort per Mail. Angemeldet legen die Exportknoepfe ihre
Dateien im eigenen Ordner auf dem Server ab statt im Download, "Meine
Dateien" holt sie wieder, und gerechnet wird ohne das gemeinsame Passwort.

```
Browser --> seite.cgi --+-- gueltiges Cookie --> index.html
                        +-- sonst ------------> anmelden.html --> xtb.cgi
                                                (Passwort per Mail, Anmelden,
                                                 setzt das Cookie)
```

| Datei | Rolle |
|---|---|
| `seite.cgi` | Pforte, `DirectoryIndex`. Liefert `index.html` nur mit gueltigem Cookie; ohne Ablage gar nicht (503) - verschlossen statt offen |
| `anmelden.html` | Anmeldeseite, frei abrufbar (enthaelt nichts) |
| `konten.py` | Konten, Passwoerter, Token, Ordner |
| `.htaccess` | sperrt den direkten Abruf von `index.html` |

Das Token liegt in einem Cookie `molbau_token`: HttpOnly (kein JavaScript
kommt heran, auch kein eingeschleustes), SameSite=Strict (eine fremde Seite
kann keinen Auftrag damit absetzen), Secure, Pfad nur dieses Verzeichnis,
zwoelf Stunden. Es steht nie im Rumpf einer Antwort. Abmelden loescht das
Cookie; das Token selbst verfaellt mit seiner Zeit, einen Sitzungsspeicher,
in dem es sich streichen liesse, gibt es nicht.

Frei bleiben `vendor/three.min.js` (eine freie Bibliothek) und
`beispiele/*.xyz`. Am eigenen Rechner bleibt `index.html` per Doppelklick
benutzbar, ohne Anmeldung - die Pforte gibt es nur auf dem Server.

**Was gespeichert wird, und was nicht:**

| | |
|---|---|
| die Adresse | **nirgends.** Kontodatei und Ordner heissen nach HMAC(Pfeffer, Adresse). Im Klartext existiert sie nur waehrend der Anfrage, die das Passwort verschickt - und im Mailprotokoll des Servers, das wir nicht in der Hand haben |
| das Passwort | als PBKDF2-Ableitung. Ein neu angefordertes gilt zusaetzlich zum alten, bis es benutzt wird |
| die Dateien | **unverschluesselt** in `~/molbau-daten/ordner/<kennung>/` |
| Aufbewahrung | nie benutzte Konten 7 Tage, sonst 180 Tage nach der letzten Anmeldung - dann Konto samt Ordner weg |

Ein blosser SHA-256 der Adresse reichte nicht: HU-Adressen sind erratbar.
Der Pfeffer (`~/molbau-daten/.pfeffer`, vom CGI beim ersten Aufruf
angelegt) macht das Zurueckrechnen ohne ihn unmoeglich.

**Die Grenze dieses Schutzes:** das CGI laeuft als `webserv`, wie die CGIs
der anderen Einrichtungen auf www2 (kein cgiwrap). Was es lesen kann -
Pfeffer, Kontodateien, Ordner -, koennen sie auch lesen. Der Pfeffer schuetzt
gegen ein Leck nach aussen, nicht gegen die Mitbewohner auf dem Server. Das
ist bekannt und so entschieden; die Seite sagt es neben dem Anmeldeformular.

**Grenzen:** eine Mail je Adresse in zehn Minuten, dreissig je Stunde fuer
alle. Je Datei 1.4 MB, je Ordner 50 MB und 200 Dateien; png, csv, xyz, txt.

**Wo es liegt:** `~/molbau-daten/`, nicht im Webverzeichnis - `deploy.sh
--clean` raeumt dort alles weg, was nicht hochgeladen wird. `deploy.sh` legt
die Ablage an (Rechte 0733: `webserv` darf anlegen, nicht auflisten), sperrt
sie mit derselben `.htaccess` wie `~/xtb/` und misst von aussen nach - mit
`sonde.txt`, einer gewoehnlichen Datei, die die Punktdateisperre nicht
erfasst. Ist sie abrufbar, bricht `deploy.sh` ab. Geloescht wird dort von
`deploy.sh` nie etwas.

Absender der Mail: ohne weiteres setzt sendmail `webserv@...`. Ein anderer
Absender: `MOLBAU_MAIL_VON` in `xtb.cgi` setzen.

Ohne `~/molbau-daten/` gibt es keine Anmeldung und damit **keine Seite**:
`seite.cgi` antwortet dann mit 503. Wer die Seite wieder ohne Anmeldung
anbieten will, setzt in der `.htaccess` `DirectoryIndex index.html` und
nimmt die Sperre fuer `index.html` heraus.

## Aenderungen einspielen

```bash
deploy/www2/deploy.sh                 # hochladen, Rechte, Pruefung
deploy/www2/deploy.sh --stage-only    # nur zeigen, was uebertragen wuerde
deploy/www2/deploy.sh --clean         # zusaetzlich verwaiste Dateien loeschen
```

`deploy.sh` laesst **vor** dem Hochladen `test/testlauf.py` laufen und bricht
ab, wenn eine Pruefung fehlschlaegt - eine kaputte Fassung soll im Hoersaal
nicht auffallen, sondern hier.

Danach misst es von aussen nach:

| Messung | wogegen sie schuetzt |
|---|---|
| HTTP 200 auf die Seite | falsches `WWW2_SITE`/`WWW2_WEB_DIR`, fehlender `DirectoryIndex`; 503 heisst: keine Ablage, Seite verschlossen |
| ohne Cookie `id="anmeldeSeite"`, **nicht** `id="pse"` | **Abbruchgrund**: kommt die Seite selbst, ist die Pforte offen |
| `index.html` direkt 403/404 | **Abbruchgrund**: sonst laege die Seite am Anmelden vorbei da |
| `vendor/three.min.js` 200 und > 100 kB | die haeufigste Art, das kaputtzumachen: three.js nicht mit hochgeladen. Die Seite laedt dann, aber die 3D-Flaeche bleibt leer. |
| `beispiele/wasser.xyz` 200 | nur ein Hinweis, nicht kritisch |
| `.molbau-passwort-hash` 403/404 | die Punktdateisperre ist das einzige, was die Ableitung vom Netz trennt |
| `rechen_kern.py`, `konten.py` 403/404 | ohne die `<Files>`-Sperre liefert Apache die Module als Klartext aus |
| `molbau-daten/sonde.txt` und Co. 403/404 | **Abbruchgrund**: dort liegen die Dateien der Nutzer und der Pfeffer |
| `konten_auskunft` sagt `"konten": true` | das CGI findet `~/molbau-daten/` |
| `xtb.cgi` 401 **ohne** `WWW-Authenticate` | mit dem Header oeffnet der Browser seinen eigenen Anmeldedialog, und die Seite kann nichts dazu sagen |
| `xtb.cgi` nicht 503 | 503 heisst: xtb fehlt auf dem Server |

`--clean` loescht auf dem Server, was lokal nicht mehr existiert; `.htpasswd`
bleibt immer verschont.

## Fehlersuche

| Symptom | Ursache |
|---|---|
| Seite laedt, 3D-Flaeche bleibt leer und meldet fehlendes three.js | `vendor/` nicht mit uebertragen, oder Verzeichnisrechte nicht 755 |
| HTTP 403 | Leserecht fehlt (Dateien muessen 644 sein) oder `DirectoryIndex` greift nicht |
| HTTP 404 | `WWW2_SITE`/`WWW2_WEB_DIR` passen nicht zur aufgerufenen URL |
| Verzeichnislisting statt Seite | `.htaccess` fehlt - sie wird mit hochgeladen, aber `AllowOverride` muss sie zulassen |
| alte Fassung im Browser | Strg+Umschalt+R. Die `.htaccess` setzt fuer `index.html` bereits Cache-Dauer 0, fuer `three.min.js` bewusst 30 Tage |
| "Dienst ist noch nicht eingerichtet", mit Pfadliste | `~/.molbau-passwort-hash` fehlt oder ist nicht lesbar: `xtb-installieren.sh --passwort`. Die Liste sagt zu jedem Pfad, ob die Datei fehlt, da aber unlesbar ist, oder ob das CGI nicht einmal in das Verzeichnis kommt - drei Ursachen, die sich sonst nicht unterscheiden lassen |
| HTTP 503 vom Rechendienst, mit Pfadliste | xtb fehlt oder ist fuer `webserv` nicht ausfuehrbar: `xtb-installieren.sh` |
| "Die Anmeldung ist auf diesem Server nicht eingerichtet" statt der Seite | `seite.cgi` findet `~/molbau-daten/` nicht, oder `konten.py` fehlt: `deploy.sh` |
| Nach dem Anmelden wieder die Anmeldeseite | das Cookie kommt nicht an: Seite ueber `https://` aufrufen (Secure), und unter derselben Adresse wie `xtb.cgi` (Pfad) |
| "Die Mail konnte nicht verschickt werden (sendmail N)" | sendmail laeuft als `webserv` nicht durch - auf der Konsole `echo test \| /usr/sbin/sendmail -v adresse` probieren |
| "Der Rechner ist ausgelastet" | beide Plaetze belegt. Die Schleuse wartet bis zu 60 s auf einen freien |
| Zeitgrenze ueberschritten | 60 s sind hier eine Notbremse, kein Budget. Weniger Atome oder weniger Scanpunkte |

## Rahmenbedingungen

10 GB Quota - die Seite belegt 0,7 MB (davon 0,6 MB three.js), xtb noch
einmal rund 90 MB. `.htaccess`
mit `mod_deflate` und `mod_expires` wird genutzt, `mod_rewrite` nicht (beim
Trainer bewusst gemieden, weil ein per `AllowOverride` verbotenes
`RewriteEngine` das ganze Verzeichnis mit 500 beantwortet; hier wird es
schlicht nicht gebraucht).
