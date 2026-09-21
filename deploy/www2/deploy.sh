#!/usr/bin/env bash
#
# Molekuelbaukasten auf www2 aktualisieren. Vom Arbeitsrechner, aus dem
# Projektverzeichnis:
#
#     deploy/www2/deploy.sh               # hochladen, Rechte, Pruefung
#     deploy/www2/deploy.sh --stage-only  # nur zeigen, was uebertragen wuerde
#     deploy/www2/deploy.sh --clean       # zusaetzlich verwaiste Dateien loeschen
#
# Uebertragen werden die Seite selbst und der Rechendienst: xtb.cgi mit dem
# Rechenkern xtb_kern.py daneben. Das Programm xtb gehoert nicht dazu - es
# liegt in ~/xtb/ und wird einmalig mit deploy/www2/xtb-installieren.sh
# eingerichtet. Ohne xtb laeuft die Seite trotzdem, nur eben mit Kraftfeld
# statt GFN2-xTB; das ist der Normalfall beim Doppelklick auf index.html.
#
# Konto und Host stehen in deploy/deploy.local.env (nicht im Repository,
# Vorlage: deploy/deploy.local.env.example). Alternativ als Umgebungsvariable:
#   WWW2_ACCOUNT                  WWW2_HOST (www2.hu-berlin.de)
#   WWW2_WEB_DIR (molekuelbaukasten)
#   WWW2_SITE                     -> URL-Praefix unterhalb des Hosts
#   MOLBAU_AUTH ("nutzer:passwort") -> falls .htaccess Basic Auth erzwingt
#
# Wird NICHT angefasst: ~/<WEB_DIR>/.htpasswd
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

# Bereits gesetzte Umgebungsvariablen haben Vorrang (set -a exportiert das
# Eingelesene, damit es auch Unterprozesse sehen).
LOCAL_ENV="${MOLBAU_LOCAL_ENV:-$ROOT/deploy/deploy.local.env}"
if [ -f "$LOCAL_ENV" ]; then
    set -a; . "$LOCAL_ENV"; set +a
fi

ACCOUNT="${WWW2_ACCOUNT:-}"
HOST="${WWW2_HOST:-www2.hu-berlin.de}"
WEB_DIR="${WWW2_WEB_DIR:-molekuelbaukasten}"
SITE="${WWW2_SITE-}"
URL="${WWW2_URL:-https://${HOST}/${SITE:+${SITE}/}${WEB_DIR}/}"

STAGE_ONLY=0; CLEAN=0
while [ $# -gt 0 ]; do
    case "$1" in
        --stage-only) STAGE_ONLY=1 ;;
        --clean)      CLEAN=1 ;;
        -h|--help)    sed -n '3,24p' "$0" | sed -e 's/^#//' -e 's/^ //'; exit 0 ;;
        *) echo "Unbekannte Option: $1 (--help)" >&2; exit 1 ;;
    esac
    shift
done

if [ -z "$ACCOUNT" ]; then
    cat >&2 <<MSG
WWW2_ACCOUNT ist nicht gesetzt.

  cp deploy/deploy.local.env.example deploy/deploy.local.env
  \$EDITOR deploy/deploy.local.env

Dieselben Werte wie beim Analysis-Trainer; von dort uebernehmen:
  grep -E '^WWW2_' ../analysis-trainer/deploy/deploy.local.env

Einmalig geht auch:
  WWW2_ACCOUNT=kennung WWW2_SITE=institut/gruppe $0
MSG
    exit 1
fi

cd "$ROOT"
say() { printf '\n\033[1m%s\033[0m\n' "$*"; }

# --- 1. Vor dem Hochladen pruefen -------------------------------------------
# Eine kaputte Seite faellt hier auf und nicht erst im Hoersaal. Der Lauf
# braucht Chrome; fehlt er, wird nur gewarnt statt abgebrochen.
if [ -x "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ]; then
    say "Pruefungen ..."
    if ! python3 test/testlauf.py | tail -3; then
        echo "  Pruefungen fehlgeschlagen - nicht hochgeladen." >&2
        exit 1
    fi
else
    echo "Chrome nicht gefunden, Pruefungen uebersprungen." >&2
fi

# --- 2. Zielstruktur zusammenstellen ----------------------------------------
# Kopieren statt direkt rsyncen, damit .htaccess aus deploy/www2/ neben den
# Anwendungsdateien landet und --clean einen definierten Soll-Stand hat.
STAGE="$(mktemp -d "${TMPDIR:-/tmp}/molbau-XXXXXX")"
trap 'rm -rf "$STAGE"' EXIT

mkdir -p "$STAGE/vendor" "$STAGE/beispiele"
cp index.html            "$STAGE/"
cp vendor/three.min.js   "$STAGE/vendor/"
cp beispiele/*.xyz       "$STAGE/beispiele/"
cp deploy/www2/.htaccess "$STAGE/"
cp deploy/www2/xtb.cgi    "$STAGE/"
# Der Rechenkern liegt unter deploy/bra08/ und wird von hier aus mitgenommen,
# statt eine zweite Kopie zu pflegen: bra08 und www2 rechnen mit derselben
# Datei, sonst driften Pruefungen, Grenzen und die Zwangsfeder auseinander.
cp deploy/bra08/xtb_kern.py "$STAGE/"

say "Zu uebertragen:"
( cd "$STAGE" && find . -type f | sed 's|^\./|  |' | sort )
printf '  --- %s\n' "$(du -sh "$STAGE" | cut -f1) gesamt"

if [ "$STAGE_ONLY" = 1 ]; then
    say "Nur zusammengestellt (--stage-only), nichts hochgeladen."
    exit 0
fi

# --- 3. Hochladen ------------------------------------------------------------
CTL="$(mktemp -u "${TMPDIR:-/tmp}/www2-ssh-XXXXXX")"
SSH=(ssh -o ControlMaster=auto -o ControlPath="$CTL" -o ControlPersist=300)
trap 'rm -rf "$STAGE"; ssh -o ControlPath="$CTL" -O exit "${ACCOUNT}@${HOST}" 2>/dev/null || true' EXIT

say "Hochladen nach ${ACCOUNT}@${HOST}:~/${WEB_DIR}/ ..."
"${SSH[@]}" "${ACCOUNT}@${HOST}" "mkdir -p ~/${WEB_DIR}"

RSYNC=(rsync -rlpt --checksum -e "ssh -o ControlPath=$CTL")
# --checksum statt der Zeitstempel: die Dateien entstehen hier teils neu
# erzeugt (beispiele/), haetten also immer eine frische mtime und wuerden
# sonst bei jedem Lauf uebertragen.
if [ "$CLEAN" = 1 ]; then
    # .htpasswd ueberlebt, alles andere richtet sich nach dem Staging-Verzeichnis.
    RSYNC+=(--delete --exclude '.htpasswd')
fi
"${RSYNC[@]}" "$STAGE"/ "${ACCOUNT}@${HOST}:~/${WEB_DIR}/"

# --- 4. Rechte ---------------------------------------------------------------
# Verzeichnisse 755, Dateien 644. Ausfuehrbar muss nur xtb.cgi sein;
# xtb_kern.py wird importiert, nicht gestartet. Das Home selbst gehoert
# root:webserv und wird nicht angefasst.
say "Rechte ..."
"${SSH[@]}" "${ACCOUNT}@${HOST}" env WEB_DIR="${WEB_DIR}" bash -s <<'REMOTE'
set -eu
cd "$HOME/$WEB_DIR"
find . -type d -exec chmod 755 {} +
find . -type f -exec chmod 644 {} +
# www2 verlangt fuer CGI 0555-0775, sonst antwortet Apache mit 403.
[ -f xtb.cgi ] && chmod 755 xtb.cgi
# Absoluten Pfad zur Passwortdatei einsetzen, falls der Schutz aktiviert wurde.
sed -i "s|__HTPASSWD__|$HOME/$WEB_DIR/.htpasswd|" .htaccess
[ -f .htpasswd ] && chmod 644 .htpasswd
echo "  $(find . -type f | wc -l | tr -d ' ') Dateien, $(du -sh . | cut -f1)"
REMOTE

# --- 5. Von aussen pruefen ---------------------------------------------------
# Drei Dinge muessen stimmen, und genau die werden gemessen: die Seite kommt,
# three.min.js kommt (sonst bleibt die 3D-Flaeche leer), und es ist wirklich
# unsere Seite und nicht das Verzeichnislisting oder eine Fehlerseite.
say "Pruefe ${URL}"
AUTH=(); [ -n "${MOLBAU_AUTH:-}" ] && AUTH=(-u "$MOLBAU_AUTH")
hole() { curl -sS -m 30 "${AUTH[@]+"${AUTH[@]}"}" "$@"; }

code="$(hole -o /dev/null -w '%{http_code}' "$URL" || echo 000)"
case "$code" in
    200) echo "  HTTP 200 - Seite laeuft." ;;
    401) echo "  HTTP 401 - Passwortschutz aktiv."
         echo "  Fuer einen echten Test: MOLBAU_AUTH='nutzer:passwort' $0"; exit 0 ;;
    403) echo "  HTTP 403 - Leserecht oder DirectoryIndex pruefen." >&2; exit 1 ;;
    404) echo "  HTTP 404 - WWW2_SITE/WWW2_WEB_DIR passen nicht zur URL." >&2; exit 1 ;;
    *)   echo "  HTTP $code - unerwartet." >&2; exit 1 ;;
esac

# Erst vollstaendig einlesen, dann pruefen - nicht "curl | grep -q".
# grep -q steigt beim ersten Treffer aus, schliesst damit die Pipe, curl bricht
# mit Fehler 56 ab, und "set -o pipefail" macht daraus einen Fehlschlag der
# ganzen Pipeline. Die Pruefung schlug also gerade dann fehl, wenn sie zutraf.
seite="$(hole "$URL" || true)"
case "$seite" in
    *'id="pse"'*) echo "  Inhalt ok - Periodensystem im Quelltext gefunden." ;;
    *) echo "  Antwort ist nicht der Molekuelbaukasten (Verzeichnislisting?)." >&2
       exit 1 ;;
esac

jscode="$(hole -o /dev/null -w '%{http_code}' "${URL}vendor/three.min.js" || echo 000)"
jssize="$(hole -o /dev/null -w '%{size_download}' "${URL}vendor/three.min.js" || echo 0)"
if [ "$jscode" = 200 ] && [ "$jssize" -gt 100000 ]; then
    echo "  vendor/three.min.js ok (HTTP $jscode, $((jssize / 1024)) kB uebertragen)."
else
    echo "  vendor/three.min.js fehlt oder ist unvollstaendig (HTTP $jscode, $jssize Byte)." >&2
    echo "  Ohne three.js bleibt die 3D-Flaeche leer." >&2
    exit 1
fi

# --- Gegenprobe: was nicht ausgeliefert werden darf --------------------------
# Das Home ist auf www2 die DocumentRoot - es gibt kein "ausserhalb des
# Webbaums". Apache sperrt Punktdateien zwar von sich aus (nachgemessen: 403),
# aber eine geaenderte Serverkonfiguration wuerde das still aufheben. Deshalb
# bei jedem Hochladen nachmessen statt darauf zu vertrauen.
#
# Die Passwortdatei steht mit auf der Liste, obwohl dort nur eine Ableitung
# liegt: die Ableitung soll nicht ins Netz, und die Punktdateisperre ist das
# einzige, was zwischen ihr und der Welt steht.
say "Gegenprobe: nicht abrufbar"
for geheim in ".molbau-passwort-hash" ".molbau-passwort" ".ssh/authorized_keys"; do
    c="$(curl -sS -m 20 -o /dev/null -w '%{http_code}' \
         "https://${HOST}/${SITE:+${SITE}/}${geheim}" || echo 000)"
    case "$c" in
        403|404) printf '  %-30s %s  ok\n' "$geheim" "$c" ;;
        *)       printf '  %-30s %s  ABRUFBAR - sofort pruefen!\n' "$geheim" "$c" >&2; exit 1 ;;
    esac
done

# Der Rechenkern ist kein Geheimnis, aber auch kein Webinhalt - die .htaccess
# sperrt ihn, und ob sie ueberhaupt ausgewertet wird, sieht man nur von aussen.
kerncode="$(curl -sS -m 20 -o /dev/null -w '%{http_code}' "${URL}xtb_kern.py" || echo 000)"
case "$kerncode" in
    403|404) printf '  %-30s %s  ok\n' "xtb_kern.py" "$kerncode" ;;
    *)       printf '  %-30s %s  wird als Quelltext ausgeliefert - <Files>-Block\n' \
                    "xtb_kern.py" "$kerncode" >&2
             echo "  in der .htaccess pruefen (AllowOverride?)." >&2 ;;
esac

# --- Rechendienst ----------------------------------------------------------
cgicode="$(curl -sS -m 20 -o /dev/null -w '%{http_code}' "${URL}xtb.cgi" || echo 000)"
case "$cgicode" in
    401) echo "  xtb.cgi: HTTP 401 - Dienst laeuft und verlangt das Passwort."
         # Der Browser darf hier keinen Anmeldedialog bekommen.
         if curl -sS -m 20 -i "${URL}xtb.cgi" | grep -qi "^www-authenticate:"; then
             echo "  ACHTUNG: Apache schickt WWW-Authenticate - der Browser oeffnet" >&2
             echo "  dann seinen eigenen Anmeldedialog. Den <Files>-Block mit" >&2
             echo "  AuthType aus der .htaccess entfernen." >&2
         fi ;;
    200) echo "  xtb.cgi: HTTP 200 - erreichbar, aber OHNE Passwortschutz." >&2
         echo "  Auf dem Server fehlt ~/.molbau-passwort-hash:" >&2
         echo "      deploy/www2/xtb-installieren.sh --passwort" >&2 ;;
    403) echo "  xtb.cgi: HTTP 403 - meist fehlendes Ausfuehrungsrecht." >&2 ;;
    500) echo "  xtb.cgi: HTTP 500 - CGI defekt (Shebang? Zeilenenden?)." >&2 ;;
    503) echo "  xtb.cgi: HTTP 503 - auf dem Server fehlt xtb:" >&2
         echo "      deploy/www2/xtb-installieren.sh" >&2 ;;
    *)   echo "  xtb.cgi: HTTP $cgicode" ;;
esac

xyzcode="$(hole -o /dev/null -w '%{http_code}' "${URL}beispiele/wasser.xyz" || echo 000)"
[ "$xyzcode" = 200 ] && echo "  beispiele/ ok." \
                     || echo "  beispiele/ liefert HTTP $xyzcode (nicht kritisch)."

say "Fertig: ${URL}"
echo "Kein Neustart notwendig - die Seite ist statisch."
