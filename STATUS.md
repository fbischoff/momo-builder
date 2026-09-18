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

| C=C ueber 0 bis 84 Grad | |
|---|---|
| Kraftfeld | +0.0002 A |
| GFN2-xTB | **+0.0214 A** |

```
Browser --https--> www2 (xtb.cgi) --ssh--> bra08 (~/bin/xtb-dienst) --> xtb
```

Der Browser kann kein SSH, also vermittelt ein CGI. Dass es auf **www2** sitzt
und nicht auf bra08, hat einen handfesten Grund: gleiche Herkunft wie die Seite.
Damit entfaellt CORS, und vor allem entfaellt Mixed Content - eine https-Seite
darf kein http laden, und bra08 hat kein Zertifikat.

**Nicht ein Gradient je Schritt, sondern der ganze Auftrag.** Ein SSH-Aufruf
kostet rund eine Sekunde, die Rechnung selbst Millisekunden (gemessen: 16 ms
fuer Ethen). Pro Schritt zu fragen hiesse 100 s fuer eine Optimierung. xtb kann
relaxed scans selbst, also wandert der komplette Auftrag hinueber - zehn Punkte
in unter zwei Sekunden. Das Ergebnis (`xtbscan.log`) ist ein Mehrbild-XYZ mit
Energien und faellt ohne Umweg in Kurve, Tabelle und die anklickbaren Punkte.

### Einrichten

```bash
# 1. Schluessel auf www2 erzeugen
ssh <konto>@www2.hu-berlin.de \
    "ssh-keygen -t ed25519 -N '' -f ~/.ssh/bra08_xtb -C molbau-xtb && cat ~/.ssh/bra08_xtb.pub"

# 2. auf bra08 eintragen - MIT erzwungenem Kommando
ssh flbi@bra08.chemie.hu-berlin.de \
    'echo "command=\"/users/flbi/bin/xtb-dienst\",no-pty,no-port-forwarding,\
no-agent-forwarding,no-X11-forwarding <SCHLUESSEL>" >> ~/.ssh/authorized_keys'

# 3. Passwort fuer den Rechendienst - wird abgefragt, nicht hingeschrieben:
#    so landet es weder in der Befehlsgeschichte noch in dieser Datei.
ssh <konto>@www2.hu-berlin.de \
    'read -s -p "Passwort: " P && printf "%s" "$P" > ~/.molbau-passwort \
     && chmod 600 ~/.molbau-passwort && echo " gesetzt"' 
```

Ohne www2 geht es auch: `python3 deploy/lokal/xtb-helfer.py` startet denselben
Dienst auf dem eigenen Rechner (Adresse `http://127.0.0.1:8738/` im Baukasten
eintragen). Braucht einen eigenen SSH-Zugang zu bra08.

### Was den Zugang absichert

| Massnahme | wogegen |
|---|---|
| **Erzwungenes Kommando** in `authorized_keys` | Der Schluessel auf dem Webserver kann auf bra08 **nichts** starten ausser diesem einen Skript. Wer www2 uebernimmt, bekommt keine Shell. |
| **Passwort, geprueft im CGI** | Ohne waere das ein offener Rechenzugang unter HU-Namen. Die Seite selbst bleibt oeffentlich - sie kann fuer sich genommen nur im Browser rechnen. Verglichen wird mit `hmac.compare_digest`; fehlt `~/.molbau-passwort`, wird alles abgewiesen. |
| **kein `WWW-Authenticate`** | Mit Apache-Basic-Auth oeffnete der *Browser* auf diesen Header hin seinen eigenen Anmeldedialog, sobald die Seite den Dienst anfragte - ein Systemfenster ohne Zusammenhang zur Seite. Das CGI antwortet stattdessen 401 ohne den Header und mit einer Begruendung als JSON. `deploy.sh` misst nach, dass der Header wirklich fehlt. |
| **Pruefung im Dienst, nicht im CGI** | Elementliste, Zahlenbereiche, Atomnummern, Auftragsart. Nutzereingaben beruehren nirgends eine Shell: xtb wird als Argumentliste gestartet, die Eingabedateien aus geprueften Zahlen gebaut. Nachgemessen: `"0; rm -rf /tmp/x"` als Koordinate wird abgewiesen. |
| **Grenzen** | 100 Atome, 120 s, 60 Scanpunkte, 3 Plaetze mal 2 Threads, 2 MB je Anfrage. |
| **Suchpfade in der Fehlermeldung** | Findet das CGI Passwortdatei oder Schluessel nicht, nennt es die Stellen, an denen es nachgesehen hat. Ohne das raet man, ob die Datei fehlt oder das CGI nur woanders sucht - genau daran ist die Einrichtung einmal haengengeblieben. |
| **Gegenprobe beim Deploy** | `deploy.sh` ruft `.ssh/bra08_xtb` und `.molbau-passwort` von aussen ab und bricht ab, wenn eine davon nicht mit 403/404 antwortet. Das Home **ist** auf www2 die DocumentRoot - Apache sperrt Punktdateien zwar von sich aus (nachgemessen), aber eine geaenderte Konfiguration wuerde das still aufheben. |

### Gleichzeitigkeit

Gemessen mit echten Auftraegen, sechzehn auf einmal:

| | xtb-Zeit je Auftrag | Ausfaelle |
|---|---|---|
| ohne Begrenzung | 0.5 bis 1.2 s | 1 von 16 |
| **mit Schleuse und Wiederholung** | **0.05 bis 0.16 s** | **keine** |

Drei Dinge halten das zusammen:

- **Schleuse im Dienst** (`~/bin/xtb-dienst` auf bra08): drei Plaetze, per
  `flock` auf Dateien - endet ein Prozess unsanft, gibt das Betriebssystem die
  Sperre von selbst frei. Wer keinen Platz bekommt, wartet bis zu 60 s, statt
  sofort abgewiesen zu werden; die Auftraege dauern Bruchteile von Sekunden,
  ein Stau loest sich schneller auf, als jemand einen zweiten Versuch tippt.
- **Zwei Threads je Auftrag** statt vier. Drei Plaetze mal zwei Threads fuellen
  die sechs Kerne von bra08 genau aus. Ohne das waren es bei sechzehn
  Auftraegen 64 Threads auf 6 Kernen und der vierfache Zeitbedarf.
- **Wiederholung bei abgewiesener Verbindung.** sshd verwirft ab einer Handvoll
  gleichzeitiger Verbindungsaufbauten einen Teil rundheraus (`MaxStartups`,
  voreingestellt `10:30:100`). Das geschieht *vor* jeder Anmeldung, dagegen
  kann keine Schleuse etwas. Das Verwerfen ist zufaellig - mit drei Versuchen
  und zufaellig gestreuter Pause kamen alle sechzehn durch (fuenf brauchten
  einen zweiten Anlauf).

Ein einzelner Nutzer kann ohnehin nichts ueberlappen: waehrend ein Auftrag
laeuft, sind "Optimieren" und "Scan starten" gesperrt.

SLURM waere die andere Moeglichkeit (`sbatch` ist auf bra08 da), lohnt sich
aber nicht: die Warteschlange kostet mehr Latenz, als ein ganzer Auftrag heute
dauert.

### Grenzen

GFN2-xTB ist eine Einzelreferenzmethode. Die Ethen-Barriere kommt mit 25 statt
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
