#!/usr/bin/env bash
#
# Gemeinsames fuer die Skripte in deploy/www2/ - wird mit `.` eingelesen,
# nicht gestartet.
#
# Warum ueberhaupt: deploy.sh, xtb-installieren.sh und mopac-installieren.sh
# taten dreimal dasselbe - Konto einlesen, eine SSH-Verbindung offenhalten,
# ein Paket holen und die Pruefsumme vergleichen, eine Sperr-.htaccess
# schreiben, von aussen nachmessen, dass etwas nicht abrufbar ist. Dreimal
# geschrieben heisst dreimal zu pflegen, und das faellt erst auf, wenn eine
# der drei Fassungen etwas nicht mehr kann, was die anderen koennen.
#
# Die Gegenprobe von aussen ist der Grund, warum das hier zusammengehoert:
# sie ist in allen dreien dieselbe Vorsichtsmassnahme gegen dieselbe
# Eigenheit von www2 - das Home ist die DocumentRoot, es gibt kein
# "ausserhalb des Webbaums".

# --- Konto und Ziel ---------------------------------------------------------
# Bereits gesetzte Umgebungsvariablen haben Vorrang (set -a exportiert das
# Eingelesene, damit es auch Unterprozesse sehen).
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LOCAL_ENV="${MOLBAU_LOCAL_ENV:-$ROOT/deploy/deploy.local.env}"
if [ -f "$LOCAL_ENV" ]; then
    set -a; . "$LOCAL_ENV"; set +a
fi

ACCOUNT="${WWW2_ACCOUNT:-}"
HOST="${WWW2_HOST:-www2.hu-berlin.de}"
SITE="${WWW2_SITE-}"

HOME_URL="https://${HOST}/${SITE:+${SITE}/}"

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }

konto_pruefen() {
    [ -n "$ACCOUNT" ] && return 0
    echo "WWW2_ACCOUNT ist nicht gesetzt - siehe deploy/deploy.local.env." >&2
    exit 1
}

# --- Aufraeumen -------------------------------------------------------------
# Ein Trap statt mehrerer nacheinander gesetzter: der zweite `trap ... EXIT`
# ersetzt den ersten, und wer das vergisst, laesst beim Abbruch entweder das
# Staging-Verzeichnis oder die SSH-Verbindung stehen. Hier sammelt eine Liste,
# was weg muss, und der Trap steht genau einmal.
MOLBAU_WEG=()
aufraeumen_mit() { MOLBAU_WEG+=("$1"); }
molbau_aufraeumen() {
    local pfad
    for pfad in ${MOLBAU_WEG+"${MOLBAU_WEG[@]}"}; do rm -rf "$pfad"; done
    [ -n "${CTL:-}" ] && ssh -o ControlPath="$CTL" -O exit "${ACCOUNT}@${HOST}" 2>/dev/null
    return 0
}
trap molbau_aufraeumen EXIT

# --- Eine Verbindung fuer alles ---------------------------------------------
# Sonst fragt www2 bei jedem einzelnen Schritt neu nach dem Passwort.
# Setzt CTL und das Feld SSH.
ssh_verbindung() {
    CTL="$(mktemp -u "${TMPDIR:-/tmp}/www2-${1:-molbau}-XXXXXX")"
    SSH=(ssh -o ControlMaster=auto -o ControlPath="$CTL" -o ControlPersist=600)
}

# --- Paket holen und pruefen ------------------------------------------------
# paket_holen <zwischenspeicher> <datei> <url> <sha256>
#
# Die Pruefsumme steht im aufrufenden Skript und wird nicht nebenbei
# mitgeladen: eine Pruefsumme aus derselben Quelle wie die Datei prueft
# nichts.
paket_holen() {
    local cache="$1" paket="$2" url="$3" summe="$4" ist
    mkdir -p "$cache"
    if [ ! -f "$cache/$paket" ]; then
        say "Herunterladen: $url"
        curl -sSL --fail -o "$cache/$paket.teil" "$url"
        mv "$cache/$paket.teil" "$cache/$paket"
    else
        say "Aus dem Zwischenspeicher: $cache/$paket"
    fi

    say "Pruefsumme"
    ist="$(shasum -a 256 "$cache/$paket" | cut -d' ' -f1)"
    if [ "$ist" != "$summe" ]; then
        echo "  Pruefsumme stimmt nicht!" >&2
        echo "  erwartet: $summe" >&2
        echo "  bekommen: $ist" >&2
        echo "  Entweder wurde unter demselben Namen eine neue Fassung" >&2
        echo "  veroeffentlicht - dann den Wert im Skript bewusst nachziehen -" >&2
        echo "  oder die Datei ist unterwegs beschaedigt worden." >&2
        rm -f "$cache/$paket"
        exit 1
    fi
    echo "  ok ($summe)"
}

# --- Sperre gegen den Abruf -------------------------------------------------
# sperr_htaccess <verzeichnis>
#
# Auf www2 ist das Home die DocumentRoot. Was im Konto liegt, liegt damit im
# Webbaum - ein Programm von 63 MB waere sonst unter HU-Adresse abrufbar,
# ohne dass es jemandem nuetzt.
#
# Zwei Schreibweisen, weil nicht feststeht, welches Autorisierungsmodul
# geladen ist; die falsche in einem <IfModule> kostet nichts, ein blosses
# "Order allow,deny" ohne mod_access_compat dagegen einen 500er.
sperr_htaccess() {
    cat > "$1/.htaccess" <<'HTA'
# Hier liegt ein Programm, kein Webinhalt. Das Home ist auf www2 die
# DocumentRoot, also waeren diese Dateien sonst abrufbar.
<IfModule mod_authz_core.c>
    Require all denied
</IfModule>
<IfModule !mod_authz_core.c>
    Order allow,deny
    Deny from all
</IfModule>
Options -Indexes -ExecCGI
HTA
}

# --- Gegenprobe von aussen --------------------------------------------------
# nicht_abrufbar <basis-url> <weg> [<weg> ...]
#
# Gemessen statt geglaubt: eine .htaccess, die gar nicht ausgewertet wird,
# sieht von innen genauso aus wie eine, die greift. Nur ein Abruf von aussen
# unterscheidet die beiden Faelle.
#
# Liefert 1, wenn etwas abrufbar war - was daraus folgt, entscheidet der
# Aufrufer: ein erreichbarer Quelltext ist aergerlich, ein erreichbarer
# Schluessel ein Abbruchgrund.
nicht_abrufbar() {
    local basis="$1" weg c schlecht=0
    shift
    for weg in "$@"; do
        c="$(curl -sS -m 30 -o /dev/null -w '%{http_code}' "${basis}${weg}" || echo 000)"
        case "$c" in
            403|404) printf '  %-34s %s  ok\n' "$weg" "$c" ;;
            500)     printf '  %-34s %s  gesperrt, aber die .htaccess wird nicht\n' "$weg" "$c"
                     printf '  %-34s     angenommen - AllowOverride pruefen.\n' "" ;;
            *)       printf '  %-34s %s  ABRUFBAR - sofort pruefen!\n' "$weg" "$c" >&2
                     schlecht=1 ;;
        esac
    done
    return $schlecht
}
