#!/usr/bin/env bash
#
# MOPAC auf www2 einrichten - einmalig. Vom Arbeitsrechner, aus dem
# Projektverzeichnis:
#
#     deploy/www2/mopac-installieren.sh             # holen, pruefen, hochladen, testen
#     deploy/www2/mopac-installieren.sh --nur-test  # nur den Testlauf drueben
#
# Warum MOPAC neben xtb: es kann etwas, das xtb nicht kann - eine kleine CI
# (`OPEN(2,2) C.I.=2`, Kurzform `BIRADICAL`) und ein echtes UHF mit getrennten
# Alpha- und Beta-Orbitalen samt <S**2>. Fuer alles, was unterwegs ein Diradikal
# wird - verdrilltes Ethen ist der Lehrbuchfall -, ist das der Unterschied
# zwischen "ein Determinant zu wenig" und "beschrieben". xtb hat dafuer nichts:
# --uhf setzt dort nur die Zahl ungepaarter Elektronen, und --tblite --spinpol
# aendert am geschlossenschaligen Singulett 2.5e-09 Hartree, also nichts.
#
# Ohne root geht es, obwohl MOPAC anders als xtb dynamisch gebunden ist:
# libmopac.so.2 und Intels libiomp5.so liegen im Paket, und die Binaerdatei
# findet sie ueber RPATH=$ORIGIN/../lib von selbst. Von aussen gebraucht werden
# nur glibc (>= 2.34) und die GCC-Laufzeit.
#
# Apache-2.0. Die LICENSE-Datei wird mit uebertragen, das verlangt die Lizenz.
#
set -euo pipefail

FASSUNG="23.2.5"
PAKET="mopac-${FASSUNG}-linux.tar.gz"
URL="https://github.com/openmopac/mopac/releases/download/v${FASSUNG}/${PAKET}"
# ACHTUNG, Unterschied zu xtb: openmopac veroeffentlicht zu diesem Paket KEINE
# Pruefsumme. Der Wert hier ist der, den wir beim ersten Holen gemessen haben.
# Er schuetzt damit nicht gegen ein von Anfang an untergeschobenes Paket,
# sondern nur dagegen, dass sich die Datei spaeter unbemerkt aendert. Das ist
# weniger, als es bei xtb ist, und es soll hier stehen statt still zu gelten.
SUMME="bc1a814aaf58451ab743efedd967a3ed3b26f61689f562dcc9339a5c4b1a9377"
GLIBC_MIN="2.34"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LOCAL_ENV="${MOLBAU_LOCAL_ENV:-$ROOT/deploy/deploy.local.env}"
if [ -f "$LOCAL_ENV" ]; then set -a; . "$LOCAL_ENV"; set +a; fi

ACCOUNT="${WWW2_ACCOUNT:-}"
HOST="${WWW2_HOST:-www2.hu-berlin.de}"
SITE="${WWW2_SITE-}"
CACHE="${MOLBAU_CACHE:-${TMPDIR:-/tmp}}/molbau-mopac"

NUR_TEST=0
while [ $# -gt 0 ]; do
    case "$1" in
        --nur-test) NUR_TEST=1 ;;
        -h|--help)  sed -n '3,8p' "$0" | sed -e 's/^#//' -e 's/^ //'; exit 0 ;;
        *) echo "Unbekannte Option: $1 (--help)" >&2; exit 1 ;;
    esac
    shift
done
[ -n "$ACCOUNT" ] || { echo "WWW2_ACCOUNT fehlt - siehe deploy/deploy.local.env." >&2; exit 1; }

cd "$ROOT"
say() { printf '\n\033[1m%s\033[0m\n' "$*"; }

CTL="$(mktemp -u "${TMPDIR:-/tmp}/www2-mopac-XXXXXX")"
SSH=(ssh -o ControlMaster=auto -o ControlPath="$CTL" -o ControlPersist=600)
trap 'ssh -o ControlPath="$CTL" -O exit "${ACCOUNT}@${HOST}" 2>/dev/null || true' EXIT

if [ "$NUR_TEST" = 0 ]; then
    mkdir -p "$CACHE"
    if [ ! -f "$CACHE/$PAKET" ]; then
        say "Herunterladen: $URL"
        curl -sSL --fail -o "$CACHE/$PAKET.teil" "$URL"
        mv "$CACHE/$PAKET.teil" "$CACHE/$PAKET"
    else
        say "Aus dem Zwischenspeicher: $CACHE/$PAKET"
    fi

    say "Pruefsumme"
    ist="$(shasum -a 256 "$CACHE/$PAKET" | cut -d' ' -f1)"
    if [ "$ist" != "$SUMME" ]; then
        echo "  Pruefsumme stimmt nicht!" >&2
        echo "  erwartet: $SUMME" >&2
        echo "  bekommen: $ist" >&2
        echo "  Entweder wurde eine neue Fassung unter demselben Namen" >&2
        echo "  veroeffentlicht - dann den Wert im Skript bewusst nachziehen -" >&2
        echo "  oder die Datei ist unterwegs beschaedigt worden." >&2
        rm -f "$CACHE/$PAKET"
        exit 1
    fi
    echo "  ok ($SUMME)"

    # bin/ und lib/ und die Lizenz. Nicht mit: examples/, include/ und die
    # Fortran/C-Schnittstelle - das braucht nur, wer gegen libmopac linkt.
    STAGE="$(mktemp -d "${TMPDIR:-/tmp}/molbau-mopac-stage-XXXXXX")"
    trap 'rm -rf "$STAGE"; ssh -o ControlPath="$CTL" -O exit "${ACCOUNT}@${HOST}" 2>/dev/null || true' EXIT
    tar xzf "$CACHE/$PAKET" -C "$STAGE"
    Q="$STAGE/mopac-${FASSUNG}-linux"
    mkdir -p "$STAGE/ziel"
    cp -R "$Q/bin" "$Q/lib" "$STAGE/ziel/"
    cp "$Q/LICENSE" "$STAGE/ziel/"

    cat > "$STAGE/ziel/.htaccess" <<'HTA'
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

    say "Zu uebertragen:"
    ( cd "$STAGE/ziel" && find . -type f | sed 's|^\./|  |' | sort )
    printf '  --- %s gesamt\n' "$(du -sh "$STAGE/ziel" | cut -f1)"

    say "Der Rechner drueben"
    "${SSH[@]}" "${ACCOUNT}@${HOST}" env GLIBC_MIN="$GLIBC_MIN" bash -s <<'REMOTE'
set -eu
printf '  Host:   %s  (%s)\n' "$(hostname)" "$(uname -m)"
g="$(ldd --version 2>/dev/null | head -1 | grep -oE '[0-9]+\.[0-9]+$' || echo 0)"
printf '  glibc:  %s   (MOPAC braucht >= %s)\n' "$g" "$GLIBC_MIN"
# Versionsvergleich ohne bc: sort -V entscheidet.
if [ "$(printf '%s\n%s\n' "$GLIBC_MIN" "$g" | sort -V | head -1)" != "$GLIBC_MIN" ]; then
    echo "  glibc ist zu alt fuer dieses Paket." >&2; exit 1
fi
frei="$(df -Pk "$HOME" | awk 'NR==2 {print $4}')"
printf '  frei:   %s MB\n' "$((frei / 1024))"
[ "$frei" -gt 60000 ] || { echo "  Zu wenig Platz (rund 30 MB noetig)." >&2; exit 1; }
REMOTE

    say "Hochladen nach ${ACCOUNT}@${HOST}:~/mopac/ (26 MB) ..."
    "${SSH[@]}" "${ACCOUNT}@${HOST}" "mkdir -p ~/mopac"
    rsync -rlpt -e "ssh -o ControlPath=$CTL" "$STAGE/ziel"/ "${ACCOUNT}@${HOST}:~/mopac/"

    say "Rechte"
    # Wie bei xtb: das CGI laeuft als Webserverbenutzer, also muessen Programm
    # und Bibliotheken fuer alle lesbar und ausfuehrbar sein.
    "${SSH[@]}" "${ACCOUNT}@${HOST}" bash -s <<'REMOTE'
set -eu
cd "$HOME/mopac"
find . -type d -exec chmod 755 {} +
find . -type f -exec chmod 644 {} +
chmod 755 bin/* lib/*.so*
printf '  %s\n' "$(ls -l bin/mopac | awk '{print $1, $5, $9}')"
REMOTE
fi

# --- Testlauf ---------------------------------------------------------------
# Nicht "startet es", sondern "rechnet es dasselbe wie hier". Die drei Zahlen
# sind auf dem Arbeitsrechner mit MOPAC 23.2.5 gemessen; weichen sie drueben
# ab, stimmt etwas an der Installation nicht.
#
# Der dritte Lauf ist zugleich die Lehre dieser Sitzung in Testform: mit nur
# EINEM fixierten Diederwinkel knickt das Molekuel, statt sich zu verdrillen,
# und liefert weniger als die halbe Barriere. Das ist kein Fehler des
# Programms, sondern der Zwangsbedingung - und es soll gemessen bleiben.
say "Testlauf auf ${HOST}"
"${SSH[@]}" "${ACCOUNT}@${HOST}" bash -s <<'REMOTE'
set -eu
M="$HOME/mopac/bin/mopac"
[ -x "$M" ] || { echo "  $M fehlt oder ist nicht ausfuehrbar." >&2; exit 1; }
d="$(mktemp -d)"; trap 'rm -rf "$d"' EXIT; cd "$d"

# Flag 0 = festgehalten, Flag 1 = optimiert. Die beiden 180-Grad-Dieder
# entscheiden, ob die CH2-Gruppen planar bleiben muessen.
schreib() {  # $1 Datei, $2 Schluesselwoerter, $3 Torsion, $4 Flag der 180er
cat > "$1" <<INP
$2 AUX PRECISE
 Test

 C     0.000000 0     0.000000 0     0.000000 0    0  0  0
 C     1.330000 1     0.000000 0     0.000000 0    1  0  0
 H     1.080000 1   121.000000 1     0.000000 0    1  2  0
 H     1.080000 1   121.000000 1   180.000000 $4    1  2  3
 H     1.080000 1   121.000000 1   $3.000000 0    2  1  3
 H     1.080000 1   121.000000 1   180.000000 $4    2  1  5
INP
}
hof() { grep "FINAL HEAT OF FORMATION" "$1" | head -1 | awk '{print $6}'; }

schreib planar.mop  "PM6" "  0" 0
schreib torsion.mop "PM6" " 90" 0
schreib knick.mop   "PM6" " 90" 1
for f in planar torsion knick; do "$M" $f.mop > /dev/null 2>&1 || true; done

printf '  %s\n' "$(grep -m1 -o 'MOPAC v[0-9.]*' planar.out || echo 'Fassung unbekannt')"
python3 - <<'PY'
import re, sys
soll = {"planar": 15.70894, "torsion": 77.42065, "knick": 43.72114}
werte, schlecht = {}, []
for n in ("planar", "torsion", "knick"):
    try:
        t = open(n + ".out", errors="replace").read()
        werte[n] = float(re.search(r"FINAL HEAT OF FORMATION\s*=\s*(-?[\d.]+)", t).group(1))
    except Exception:
        print("  %-9s kein Ergebnis" % n); schlecht.append(n); continue
    ab = abs(werte[n] - soll[n])
    print("  %-9s %10.5f kcal/mol   (erwartet %9.5f, Abweichung %.5f)%s"
          % (n, werte[n], soll[n], ab, "   <-- ABWEICHUNG" if ab > 0.5 else ""))
    if ab > 0.5: schlecht.append(n)
if len(werte) == 3:
    print()
    print("  Barriere, CH2 planar erzwungen (echte Torsion): %6.2f kcal/mol   (Referenz ca. 65)"
          % (werte["torsion"] - werte["planar"]))
    print("  Barriere, nur ein Dieder fixiert:               %6.2f kcal/mol   <- Artefakt,"
          % (werte["knick"] - werte["planar"]))
    print("                                                            das Molekuel knickt statt zu verdrillen")
sys.exit(1 if schlecht else 0)
PY
echo "  MOPAC rechnet auf diesem Rechner richtig."
REMOTE

say "Gegenprobe: ~/mopac darf nicht ausgeliefert werden"
for weg in "mopac/bin/mopac" "mopac/lib/libmopac.so.2" "mopac/"; do
    c="$(curl -sS -m 30 -o /dev/null -w '%{http_code}' \
         "https://${HOST}/${SITE:+${SITE}/}${weg}" || echo 000)"
    case "$c" in
        403|404) printf '  %-34s %s  ok\n' "$weg" "$c" ;;
        500)     printf '  %-34s %s  gesperrt, aber .htaccess wird nicht angenommen\n' "$weg" "$c" ;;
        *)       printf '  %-34s %s  ABRUFBAR - sofort pruefen!\n' "$weg" "$c" >&2; exit 1 ;;
    esac
done

say "Fertig."
cat <<'ENDE'
MOPAC liegt jetzt in ~/mopac/ und laesst sich drueben direkt benutzen:

    ssh <konto>@www2.hu-berlin.de
      d=$(mktemp -d); cd $d
      cat > m.mop <<'EOF'
      PM6 BIRADICAL
       verdrilltes Ethen
      EOF
      ~/mopac/bin/mopac m.mop && cat m.out

Der Molekuelbaukasten ruft es noch NICHT auf - xtb_kern.py kennt bisher nur
xtb. Das waere der naechste Schritt: ein Methodenschalter in der Oberflaeche,
ein zweiter Aufrufpfad und ein Parser fuer die MOPAC-Ausgabe.
ENDE
