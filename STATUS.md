# Molekuelbaukasten - Stand

Ein Avogadro-artiger Molekuelbaukasten, der ohne Server im Browser laeuft.
Gedacht als Ersatz fuer WebMO in der Lehre: kein Account, keine Installation,
keine Wartung.

## Was drin ist

- Molekuel zeichnen: Klick ins Leere setzt ein Atom, Ziehen von Atom zu Atom
  macht eine Bindung, Klick auf eine Bindung schaltet die Ordnung 1 -> 2 -> 3
  weiter
- Klick auf ein Atom macht daraus das im Periodensystem gewaehlte Element -
  die Bindungen bleiben stehen, die Wasserstoffe werden nachgezogen
- Rechtsklick loescht ein Atom (samt seiner Wasserstoffe) oder eine Bindung
- Periodensystem mit allen 118 Elementen als Elementwahl
- Wasserstoff-Autofill, der auch ueberzaehlige H wieder wegnimmt
- Geometrieoptimierung mit einem vereinfachten UFF-Kraftfeld, sichtbar laufend
- XYZ laden (auch per Drag and Drop) und speichern
- Export als TURBOMOLE `coord`, MADNESS-`moldft`-Input und Psi4-Input
- Fingerbedienung auf dem Tablet: Tippen setzt, langes Druecken loescht,
  zwei Finger kneifen zum Zoomen und schieben die Ansicht

Und als Modellierwerkzeug:

- **Messen**: 2, 3 oder 4 Atome anklicken gibt Abstand, Winkel oder
  Diederwinkel - mit Etikett im Bild und in der Reihenfolge des Anklickens
- **Verstellen**: Wert eintragen, das Fragment jenseits der Bindung wandert
  starr mit; oder das Fragment mit der Maus ziehen
- **Zwangsbedingungen**: eine oder mehrere Groessen werden bei der Optimierung
  exakt festgehalten
- **Scan**: eine Groesse wird abgefahren, alle uebrigen Freiheitsgrade dabei
  optimiert; Ergebnis als Kurve, Tabelle, CSV und Mehrbild-XYZ
- **Energieverlauf** jeder Optimierung als Kurve, exportierbar als PNG und CSV
- **Kurvenpunkte sind anklickbar**: ein Klick holt die Geometrie dieses Punktes
  zurueck und hebt die Tabellenzeile hervor - Pfeiltasten blaettern, ein
  Abspielknopf faehrt die Trajektorie ab. Damit laesst sich der Scheitel einer
  Barriere ansehen und genau diese Struktur exportieren.

## Aufbau

```
index.html            alles: Markup, <style>, ein inline <script>
vendor/three.min.js   three.js r149 (UMD), 608 kB, mit eingecheckt
beispiele/*.xyz       vier fertige Molekuele
test/testlauf.py      Pruefungen, laufen in Chrome ohne Fenster
test/pruefungen.js    die Prueffaelle selbst
```

## Benutzen

`index.html` doppelklicken. Das war es - es gibt keinen Build und keinen Server.

Zum Ausliefern die beiden Dateien `index.html` und `vendor/three.min.js`
zusammen auf den Webserver kopieren, Verzeichnisstruktur beibehalten - oder
`deploy/www2/deploy.sh` benutzen (siehe unten).

## Rechnen mit GFN2-xTB auf bra08

Das Kraftfeld bleibt Voreinstellung und laeuft im Browser. Zuschaltbar ist
**GFN2-xTB auf bra08** - fuer alles, was ein Kraftfeld prinzipiell nicht kann.
Der Anlass war ein Ethen-Scan ueber den Diederwinkel: die C=C muss sich beim
Verdrillen verlaengern, weil die pi-Bindung bricht. Im Kraftfeld ist die
Bindungsordnung aber eine feste Eingabe, keine Folge der Geometrie:

| C=C beim Verdrillen auf 90 Grad | |
|---|---|
| Kraftfeld | +0.0002 A |
| GFN2-xTB | **+0.0233 A** (1.3162 -> 1.3395) |

```
Browser --https--> bra08:8443 (xtb-server.py) --> xtb
```

**Der Browser spricht direkt mit bra08.** Kein Umweg ueber www2, keine
SSH-Schicht, kein Schluessel auf einem fremden Server.

### Warum nicht ueber www2

Der erste Entwurf fuehrte ueber ein CGI auf www2, das per SSH nach bra08
weiterreicht. Das ist gescheitert, und zwar an einer Tatsache, die erst die
Fehlermeldung des CGI zutage foerderte:

> Das CGI laeuft als **'webserv'** … `.molbau-passwort` (da, aber nicht lesbar)

**Auf www2 gibt es kein cgiwrap.** Das CGI laeuft als Webserver-Benutzer, nicht
unter dem eigenen Konto. Eine 600-Datei des Kontos ist fuer es unlesbar - egal
wo sie liegt. Und alles, was es lesen *koennte*, koennen auch die CGIs anderer
Einrichtungen auf demselben Server lesen. Ein privater SSH-Schluessel dort ist
fuer fremde Webseiten greifbar; `ssh` verweigert ausserdem den Dienst bei einem
gruppenlesbaren Schluessel (nachgemessen: mit 600 meldet er sich an, mit 640
"Permissions are too open"). `deploy/www2/xtb.cgi` bleibt im Repository, falls
dort je cgiwrap eingerichtet wird - benutzbar ist es derzeit nicht.

### Einrichten auf bra08

```bash
scp deploy/bra08/*.py flbi@bra08.chemie.hu-berlin.de:~/molbau/
ssh flbi@bra08.chemie.hu-berlin.de
  cd ~/molbau
  openssl req -x509 -newkey rsa:2048 -keyout key.pem -out cert.pem -days 825 -nodes \
      -subj "/CN=bra08.chemie.hu-berlin.de" \
      -addext "subjectAltName=DNS:bra08.chemie.hu-berlin.de"
  chmod 600 key.pem
  read -s -p "Passwort: " P && printf "%s" "$P" > ~/.molbau-passwort && chmod 600 ~/.molbau-passwort
  python3 xtb-server.py --port 8443
```

Dauerbetrieb ueber `deploy/bra08/molbau-xtb.service` (systemd als Benutzer,
kein root noetig).

**Zum Zertifikat:** das selbst ausgestellte genuegt zum Ausprobieren, muss aber
einmal je Browser von Hand bestaetigt werden (die Adresse aufrufen, Warnung
wegklicken). Fuer den Kursbetrieb gehoert dort ein Zertifikat der DFN-PKI hin -
dann vertrauen die Browser von sich aus. Port 443 ist ohne root nicht bindbar,
deshalb 8443. certbot ist auf bra08 nicht vorhanden, und Let's Encrypt scheidet
ohne Port 80 aus.

**Noch nicht geprueft:** ob bra08:8443 von ausserhalb des HU-Netzes erreichbar
ist. Gemessen wurde nur von 141.20.72.81, also von innen.

### Die Zwangsfeder des $scan muss staerker sein als die Barriere

xtb faehrt den relaxed scan selbst, und es haengt an genau einem Parameter:
`force constant` im `$constrain`-Block. xtb haelt eine Bedingung nicht hart,
sondern federnd. Ist die Feder schwaecher als die Barriere, gegen die sie
zieht, wandert das Molekuel nach jedem Sollwertsprung an seinen alten Platz
zurueck - der Scan liefert n-mal dieselbe Geometrie, ohne Fehler, mit Exit 0,
und im Protokoll steht sogar `RELAXED SCAN` und `scaning constraint 1`.

Nachgemessen am Ethen-Diederscan auf bra08 (xtb 6.7.1), je fuenf Laeufe in
frischen Verzeichnissen:

| force constant | 0.1 | 0.5 | 1.0 | 2.0 | 5.0 |
|---|---|---|---|---|---|
| 1 Thread | 0/5 | 0/5 | 5/5 | 5/5 | 5/5 |
| 2 Threads | 0/5 | 0/5 | 5/5 | 5/5 | 5/5 |
| 4 Threads | 0/5 | 5/5 | 5/5 | 5/5 | 5/5 |

**Die Thread-Zahl ist nicht die Ursache.** Bei 0.5 liegt der Lauf auf der
Kippkante, und dort entscheidet numerisches Rauschen, auf welche Seite er
faellt - das sah wie eine Abhaengigkeit von der Thread-Zahl aus und war keine.
Eine fruehere Fassung dieses Abschnitts hat genau das behauptet; sie war
falsch. Ab 1.0 gelingt der Scan bei jeder Thread-Zahl, und 5.0 trifft
zusaetzlich den Sollwert (89.4 statt 84.0 Grad am Bereichsende).

Deshalb: `FEDER = 5.0`, **zwei Threads** je Auftrag und **drei Plaetze** -
das fuellt bra08s sechs Kerne genau aus.

Die **Nachkontrolle** bleibt: nach jedem Scan wird gemessen, ob die gescannte
Groesse sich ueberhaupt bewegt hat; wenn nicht, gibt es eine Fehlermeldung
statt einer flachen Linie, und die rät zu kleinerem Bereich oder steiferer
Feder. Mit 5.0 tritt der Fall bei den ueblichen Molekuelen nicht auf, bei sehr
starren Systemen kann er wiederkommen - und eine still falsche Kurve ist das
Schlimmste, was ein Lehrwerkzeug ausgeben kann.

Gemessen nach der Umstellung: fuenf von fuenf Laeufen ueber den Dienst
richtig, je 0.1 bis 0.2 s.

**Lokal nicht nachstellbar:** xtb 6.6.1 (macOS/arm64) schreibt ueberhaupt kein
`xtbscan.log` - ein Fortran-Formatfehler in der Optimierer-Ausgabe. `--grad`
laeuft dort normal. Scan-Fragen also immer auf bra08 pruefen.

### Grenzen

GFN2-xTB ist eine Einzelreferenzmethode. Die Ethen-Barriere kommt mit 28 statt
etwa 65 kcal/mol heraus - verdrilltes Ethen ist ein Diradikal, und dafuer ist
die Methode nicht gemacht. Fuer die Lehre ist gerade das ein brauchbarer Punkt:
Kraftfeld gar nichts, xtb qualitativ richtig und quantitativ daneben, und warum.

## Ausliefern auf www2

    deploy/www2/deploy.sh                 # hochladen, Rechte, Pruefung
    deploy/www2/deploy.sh --stage-only    # nur zeigen, was uebertragen wuerde
    deploy/www2/deploy.sh --clean         # zusaetzlich verwaiste Dateien loeschen

Ziel: **https://www2.hu-berlin.de/mathetrainer/molekuelbaukasten/**

Konto und Host stehen in `deploy/deploy.local.env` (nicht im Repository,
dieselben Werte wie beim Analysis-Trainer). Das Skript laesst erst die
Pruefungen laufen, laedt dann hoch, setzt die Rechte und misst von aussen nach,
dass die Seite **und** `vendor/three.min.js` ankommen - three.js zu vergessen
ist die eine Art, das kaputtzumachen, bei der die Seite laedt und trotzdem
leer bleibt.

Anders als der Analysis-Trainer braucht der Baukasten kein CGI, keine
Abhaengigkeiten, keinen Sitzungsschluessel und keinen Passwortschutz: er ist
statisch, spricht keinen Endpunkt an und erzeugt kein personenbezogenes Datum.
Einzelheiten in `deploy/www2/README.md`.

## Pruefen

```sh
python3 test/testlauf.py
```

Startet Chrome ohne Fenster, laedt die echte `index.html` und prueft 130 Faelle:
XYZ-Dialekte, analytische Gradienten gegen finite Differenzen, die Geometrien
von Wasser, Methan, Benzol, Ethan, Ethen und Ethin, die Maussteuerung
(Klick gegen Ziehen, Bindung erzeugen, Ordnung erhoehen, Undo) und die
Rechenzeit.

Warum ein echter Browser und keine Attrappen: die beiden Fehler, die diese
Pruefungen tatsaechlich gefunden haben - ein Vorzeichenfehler im
Torsionsgradienten und Netze ohne Weltmatrix beim Picken - waeren gegen
nachgebaute Objekte beide unsichtbar geblieben.

In der Browserkonsole steht ausserdem `molbau` bereit:

| Aufruf | Zweck |
|---|---|
| `molbau.pruefeGradient()` | analytischer Gradient gegen finite Differenzen |
| `molbau.optimiere()` | Optimierung ohne Warten auf den Zeichentakt |
| `molbau.messen(i,j[,k[,l]])` | Abstand, Winkel, Diederwinkel ueber Atomindizes |
| `molbau.koord(ids)` | dasselbe ueber Atom-IDs, mit Typ |
| `molbau.setze(ids, wert)` | Groesse verstellen, Fragment wandert starr mit |
| `molbau.fragment(von, ueber)` | Atome jenseits einer Bindung, `null` im Ring |
| `molbau.zwangOptimiere(bed[, max[, schwelle]])` | Optimierung mit Zwangsbedingungen |
| `molbau.scan(bed, nr, von, bis, n)` | Scan ohne Warten auf den Zeichentakt |
| `molbau.pruefeKoordGradient(typ, idx)` | dq/dx gegen finite Differenzen |
| `molbau.punktZeigen(n)` | Geometrie des n-ten Kurvenpunkts zurueckholen |
| `molbau.energie()` | Kraftfeldenergie der aktuellen Geometrie |
| `molbau.xyz()` | aktuelle Geometrie als XYZ |

## Was am Code haengt - keine Geschmacksfragen

| Punkt | Warum das so ist |
|---|---|
| **three.js r149** | Ab r150 ist der UMD-Build abgekuendigt, ab r161 weg. Nur ein klassisches `<script src>` laedt unter `file://`; ES-Module tun das nicht. Ein Versionssprung bricht den Doppelklick-Betrieb. |
| **Kamerasteuerung selbst geschrieben** | `OrbitControls` liegt in `examples/jsm` und ist ein ES-Modul, also aus demselben Grund unbenutzbar. |
| **kein `fetch`, kein `XMLHttpRequest`** | Beide sind unter `file://` gesperrt. Dateien kommen ueber `FileReader`, Downloads ueber `Blob` + `URL.createObjectURL`. |
| **Winkelterm in `cos(theta)`** | In `theta` enthaelt die Ableitung `1/sin(theta)` und explodiert an linearen Fragmenten (CO2, Alkine). In `cos` ist sie ueberall glatt. |
| **zwei Radiensaetze** | Die Kovalenzradien in den Elementdaten (aus MADNESS `atomutil.cc`) dienen dem Bindungenerkennen und der Anzeige. Das Kraftfeld benutzt eigene UFF-Radien nach Hybridisierung - mit den Kovalenzradien kaeme Benzol auf 1.47 statt 1.40 A. |
| **Stoerung vor der Optimierung** | Frisch abgesaettigte Molekuele sind exakt symmetrisch. Ethan steht dann ekliptisch, und das ist ein Sattelpunkt mit exakt verschwindendem Gradienten - ohne die Stoerung bliebe der Optimierer dort sitzen. |
| **Loeschen nur ueber `ev.button === 2`, nicht ueber `contextmenu`** | Auf dem Mac ist Strg+Klick ebenfalls ein Rechtsklick und loest `contextmenu` aus. Strg ist hier aber mit dem Verschieben der Ansicht belegt. Ueber die Tastennummer bleiben beide Gesten getrennt; `contextmenu` wird nur abgefangen, damit kein Browsermenue aufklappt. |
| **Geloeschte Atome nehmen nur endstaendige H mit** | Sonst blieben beim Loeschen eines Kohlenstoffs vier freischwebende Wasserstoffe stehen. Ein H, das noch an einem zweiten Atom haengt, gehoert diesem und bleibt; und ein geloeschtes H reisst nichts mit, sonst raeumte ein Fehlklick das halbe Molekuel ab. |
| **`touch-action: none` auf der Leinwand** | Ohne das deutet Safari jede Beruehrung als Scrollen oder Zoomen und bricht die Zeigerfolge mit `pointercancel` ab. Es kommt dann nie ein `pointerup` an - auf dem iPad liess sich deshalb kein einziges Atom setzen. |
| **Zugschwelle haengt am Zeigertyp** | Vier Pixel sind fuer die Maus richtig und fuer den Finger unbrauchbar: ein Antippen wackelt regelmaessig um zehn Pixel und mehr, galt damit als Ziehen und drehte nur die Ansicht. Finger bekommen 14 px, die Maus behaelt 4. |
| **`pointercancel` wird beantwortet** | Safari bricht Zeigerfolgen von sich aus ab (Systemgeste, Mitteilung, Anruf). Ohne Empfaenger bliebe `maus.unten` haengen und die Flaeche reagierte bis zum Neuladen nicht mehr. |
| **Im Hochformat steht die Geometrie ueber dem Periodensystem** | Gestapelt laegen "Optimieren" und die Export-Knoepfe sonst unterhalb des sichtbaren Bereichs der Leiste und waeren nur durch Scrollen erreichbar. |
| **Zwang: Konvergenztest auf dem *projizierten* Gradienten** | Die Zwangskraft ist am Ziel legitim von null verschieden. Wer `max\|g\|` statt `max\|g_t\|` prueft, bekommt eine Optimierung, die nur an der Schrittgrenze endet. |
| **Zwang: Projektion vor der FIRE-Mischung, Geschwindigkeit mitprojizieren** | Leistungstest, Mischrichtung und MD-Stoss muessen denselben projizierten Gradienten sehen. Und eine Geschwindigkeitskomponente laengs der Bedingung raeumt SHAKE jeden Schritt weg: FIRE zaehlte sonst Schritte hoch, die nie stattfanden, `dt` wuechse, und der erste tangentiale Schritt flaege aus dem Bild. |
| **Winkelbedingungen laufen im Kosinus** | Die Umrechnung `dtheta/dcos = -1/sin` wird damit nie gebildet, 0 und 180 Grad sind analytisch harmlos. Die Toleranz muss dafuer mitgewandelt werden (`max(sin(theta), 0.05) * tol`), und die Eingabe ist auf 0.5 bis 179.5 Grad begrenzt - dort ist die Bedingung wirklich rangdefizient. |
| **Diederdifferenzen ueber `atan2(sin d, cos d)`** | 179 und -179 Grad liegen zwei Grad auseinander, nicht 358. Ohne die Umwicklung dreht SHAKE beim Durchgang durch 180 Grad den langen Weg herum. |
| **Torsionsbarriere gehoert zur *Bindung*, nicht zum Einzelwinkel** | Um eine C-C-Bindung im Ethan gibt es neun H-C-C-H-Winkel, und wegen `cos(3(phi+-120)) = cos(3phi)` addieren sich alle neun. Ohne die Teilung kam die Rotationsbarriere neunfach heraus (18.8 statt 3.3 kcal/mol). Gefunden hat das erst der Scan - die alten Pruefungen sahen nur, dass Ethan gestaffelt steht. |
| **Stoerung vor der Optimierung: 0.04 A** | Seit die Torsionsbarriere richtig geteilt wird, ist das Drehmoment am ekliptischen Sattel neunmal kleiner. Mit den alten 0.01 A blieb Ethan dort stehen. |
| **Die Schublade loest `ansichtAnpassen()` aus** | Ein `toggle` ist kein `resize`. Ohne den Aufruf behaelt die Leinwand Groesse und Seitenverhaeltnis: das Bild ist beschnitten, und der Mausstrahl trifft nicht mehr das, was man sieht. |
| **Kameramatrizen vor jedem `project()` auffrischen** | `matrixWorldInverse` wird erst beim Zeichnen erneuert. Wer direkt nach `kameraSetzen()` projiziert - etwa fuer ein Etikett - bekaeme die Bildschirmlage der vorigen Kamerastellung. |
| **`innereKoordinate` prueft die Atomzahl** | Passt sie nicht zum Typ, griffe der Code auf `idx[3] = undefined` zu und rechnete `3*undefined = NaN`. Das verseucht Gradient, Optimierer und Koordinaten - lautlos. |
| **Geometriebilder gedeckelt, mit eigenem Platz fuers letzte** | Je Optimierungsschritt ein Bild waeren im schlimmsten Fall 19 MB. Gehalten werden hoechstens 512; laeuft der Vorrat ueber, faellt jedes zweite weg und die Schrittweite verdoppelt sich. Der Konvergenzschritt ist aber so gut wie nie ein Vielfaches der Schrittweite - ohne den festen Platz fuers letzte Bild zeigte der Endpunkt der Kurve die vorletzte Geometrie bei der letzten Energie, und nichts faellt dabei auf. |
| **Zurueckgeholt werden Koordinaten, nicht XYZ** | Ein XYZ-Bild neu einzulesen wuerde die Bindungen raten und die Ordnungen verlieren - beim Benzol faellt die Kekule-Struktur auf lauter Einfachbindungen zusammen. Die Topologie aendert sich waehrend Optimierung und Scan nie, also genuegt es, die Koordinaten in die vorhandenen Atome zu schreiben. |
| **Ein Undo-Schritt fuers ganze Blaettern** | Wer die Kurve abfaehrt, klickt zwanzig Punkte an. Ein Schnappschuss je Klick raeumte den 60 Eintraege tiefen Stapel leer. Eine Sperre legt genau einen an und wird von jeder echten Bearbeitung wieder geloest - auch vom Laden eines Molekuels, sonst fuehrte Strg+Z auf das *vorige* Molekuel zurueck. |
| **Erst anhalten, dann die Quelle bestimmen** | Ein Klick auf die Kurve haelt eine laufende Rechnung an, und deren Ende veroeffentlicht ihren Verlauf. Wer die Datenquelle vorher liest, greift danach auf den falschen Lauf zu. |
| **Die Tabelle scrollt selbst, nicht per scrollIntoView** | Das scrollt den naechsten scrollbaren Vorfahren - hier die ganze Schublade, deren Kopfzeile und Graph dabei aus dem Bild wandern. |
| **Gruppe und Periode in den Elementdaten** | Aus der Ordnungszahl allein ist die Position im Periodensystem nicht ausrechenbar, ohne Lanthanoide und Actinoide von Hand zu behandeln. |

## Genauigkeit des Kraftfelds

Kein volles UFF: die Parameter kommen aus (Element, Zahl der Bindungspartner,
Bindungsordnung) statt aus einer Atomtyptabelle. Was dabei herauskommt:

| Molekuel | gerechnet | gemessen |
|---|---|---|
| Ethan, Rotationsbarriere | 3.26 kcal/mol | 2.9 kcal/mol |
| Wasser O-H / Winkel | 0.990 A / 104.5 Grad | 0.958 A / 104.5 Grad |
| Methan C-H | 1.109 A | 1.087 A |
| Ethan C-C | 1.519 A | 1.535 A |
| Ethen C=C | 1.331 A | 1.339 A |
| Ethin C-C dreifach | 1.205 A | 1.203 A |
| Benzol C-C | 1.399 A | 1.397 A |

Das reicht als Startgeometrie fuer eine richtige Rechnung, mehr soll es nicht
sein.

Rechenzeit (gemessen, Apple Silicon): bei 120 Atomen kostet ein Kraftfeldschritt
0.23 ms, die zwoelf Schritte je Bild also 2.7 ms - bei 16.7 ms fuer 60 Bilder je
Sekunde bleibt reichlich Luft. Der van-der-Waals-Teil waechst quadratisch; bei
etwa 500 Atomen ist die Grenze erreicht, und das ist deutlich mehr, als man mit
der Maus baut. Der exportierte `coord` einer so gebauten Wassergeometrie laeuft durch
`define` und `dscf` (HF/def2-SVP: -75.95721 Hartree gegen -75.96120 an der
SCF-optimierten Geometrie - der Unterschied ist genau das zu lange O-H).

## Grenzen

- Bindungsordnungen aus einer XYZ-Datei sind geraten (das Format enthaelt sie
  nicht). Aromaten landen dabei bei Ordnung 1.
- Aromatizitaet wird nur fuer Fuenf- und Sechsringe mit abwechselnden
  Bindungsordnungen erkannt, in denen jedes Ringatom drei Partner hat.
- Metalle bekommen keine automatischen Wasserstoffe und keine geratenen
  Mehrfachbindungen; ihre Kraftfeldparameter sind grobe Ersatzwerte.
- Ladung und Multiplizitaet gehen nur in den Export, nicht ins Kraftfeld.
