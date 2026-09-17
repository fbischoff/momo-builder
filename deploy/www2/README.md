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
+-------------------------------------+    |
                                           |
   danach passiert alles im Browser -------+
   (three.js, Kraftfeld, Export)
```

## Der Unterschied zum Analysis-Trainer

Der Trainer braucht CGI, cgiwrap, Python-Abhaengigkeiten, einen stabilen
Sitzungsschluessel und ein 700er-Verzeichnis, damit Apache den Quelltext nicht
ausliefert. **Hier faellt das alles weg.** Der Baukasten ist statisch: Apache
schickt drei Dateien, der Rest laeuft im Browser. Daraus folgt:

- **kein Passwortschutz noetig.** Der Trainer proxyt den unauthentifizierten
  `llm3`-Endpunkt, waere also ohne Passwort ein offener LLM-Proxy unter
  HU-Namen. Diese Seite spricht ueberhaupt keinen Endpunkt an und sendet nichts
  zurueck - es gibt nichts zu missbrauchen und nichts zu schuetzen.
- **kein Datenschutzthema.** Es entsteht kein personenbezogenes Datum, nicht
  einmal ein Pseudonym. Molekuele verlassen den Rechner der Studierenden nie.
- **kein Sperrverzeichnis.** Dass das Home die DocumentRoot ist, ist hier
  gleichgueltig: alle Dateien *sollen* ausgeliefert werden.
- **nichts neu zu starten**, weil nichts laeuft.

Die Richtlinie verweist reines Lehrmaterial auf Moodle. Das Argument dagegen
ist hier duenner als beim Trainer - es ist eine interaktive Anwendung, aber
eben eine rein clientseitige. Falls das beanstandet wird: die Seite laeuft
genauso gut aus Moodle heraus oder von einem USB-Stick, sie besteht aus zwei
Dateien.

## Erstinstallation

```bash
cp deploy/deploy.local.env.example deploy/deploy.local.env
$EDITOR deploy/deploy.local.env       # Werte wie beim Analysis-Trainer
deploy/www2/deploy.sh
```

Das Verzeichnis wird angelegt, falls es fehlt. Mehr ist nicht zu tun.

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
| HTTP 200 auf die Seite | falsches `WWW2_SITE`/`WWW2_WEB_DIR`, fehlender `DirectoryIndex` |
| `id="pse"` im Quelltext | Apache liefert ein Verzeichnislisting oder eine Fehlerseite statt der Seite |
| `vendor/three.min.js` 200 und > 100 kB | die haeufigste Art, das kaputtzumachen: three.js nicht mit hochgeladen. Die Seite laedt dann, aber die 3D-Flaeche bleibt leer. |
| `beispiele/wasser.xyz` 200 | nur ein Hinweis, nicht kritisch |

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

## Rahmenbedingungen

10 GB Quota - der Baukasten belegt 0,7 MB, davon 0,6 MB three.js. `.htaccess`
mit `mod_deflate` und `mod_expires` wird genutzt, `mod_rewrite` nicht (beim
Trainer bewusst gemieden, weil ein per `AllowOverride` verbotenes
`RewriteEngine` das ganze Verzeichnis mit 500 beantwortet; hier wird es
schlicht nicht gebraucht).
