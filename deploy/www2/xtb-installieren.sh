#!/usr/bin/env bash
#
# xtb auf www2 einrichten - einmalig. Vom Arbeitsrechner, aus dem
# Projektverzeichnis:
#
#     deploy/www2/xtb-installieren.sh             # holen, pruefen, hochladen, testen
#     deploy/www2/xtb-installieren.sh --nur-test  # nur den Testlauf drueben
#     deploy/www2/xtb-installieren.sh --passwort  # nur das Dienstpasswort setzen
#
# Warum das ueberhaupt geht, ohne root und ohne Paketverwaltung: das
# Linux-Paket der Grimme-Gruppe ist ein *statisch gebundenes* Programm
# (nachgemessen: keine .dynamic-Sektion, keine einzige NEEDED-Zeile). Es
# braucht kein glibc bestimmter Fassung, keine Intel-Bibliotheken, kein
# libgomp - es liegt einfach im Konto und laeuft.
#
# Es landet in ~/xtb/ und damit, weil auf www2 das Home die DocumentRoot ist,
# im Webbaum. Deshalb bekommt das Verzeichnis eine .htaccess, die jeden Abruf
# verbietet, und dieses Skript misst am Ende von aussen nach, dass die 63 MB
# wirklich nicht herunterladbar sind.
#
# Konto und Host stehen in deploy/deploy.local.env (nicht im Repository).
#
set -euo pipefail

FASSUNG="6.7.1"
PAKET="xtb-${FASSUNG}-linux-x86_64.tar.xz"
URL="https://github.com/grimme-lab/xtb/releases/download/v${FASSUNG}/${PAKET}"
# Fest eingetragen und nicht nebenbei mit heruntergeladen - eine Pruefsumme,
# die aus derselben Quelle stammt wie die Datei, prueft nichts.
SUMME="62a8d18778286e815292ee53d76ce447daf460a4dea3782c0f25cbac7019b5df"

. "$(dirname "${BASH_SOURCE[0]}")/gemeinsam.sh"
CACHE="${MOLBAU_CACHE:-${TMPDIR:-/tmp}}/molbau-xtb"

NUR_TEST=0; NUR_PASSWORT=0
while [ $# -gt 0 ]; do
    case "$1" in
        --nur-test)  NUR_TEST=1 ;;
        --passwort)  NUR_PASSWORT=1 ;;
        -h|--help)   sed -n '3,9p' "$0" | sed -e 's/^#//' -e 's/^ //'; exit 0 ;;
        *) echo "Unbekannte Option: $1 (--help)" >&2; exit 1 ;;
    esac
    shift
done

konto_pruefen
cd "$ROOT"
ssh_verbindung xtb

# --- Passwort ---------------------------------------------------------------
passwort_setzen() {
    say "Passwort des Rechendienstes setzen"
    echo "Das ist das Passwort, das Studierende im Baukasten unter 'Rechner'"
    echo "eintragen. Es geht als Ableitung nach www2, nie im Klartext."
    local p1 p2
    read -r -s -p "  Passwort: " p1; echo
    read -r -s -p "  noch einmal: " p2; echo
    if [ "$p1" != "$p2" ]; then echo "  Die beiden Eingaben sind verschieden." >&2; exit 1; fi
    [ -n "$p1" ] || { echo "  Leer." >&2; exit 1; }
    "${SSH[@]}" "${ACCOUNT}@${HOST}" "mkdir -p ~/xtb"
    scp -o ControlPath="$CTL" -q deploy/www2/passwort-setzen.py \
        "${ACCOUNT}@${HOST}:~/xtb/passwort-setzen.py"
    # Das Passwort ueber die Standardeingabe, nicht als Argument: Argumente
    # stehen auf einem geteilten Rechner in der Prozessliste.
    printf '%s\n' "$p1" | "${SSH[@]}" "${ACCOUNT}@${HOST}" "python3 ~/xtb/passwort-setzen.py"
}

if [ "$NUR_PASSWORT" = 1 ]; then passwort_setzen; exit 0; fi

# --- 1. Paket holen und pruefen ---------------------------------------------
if [ "$NUR_TEST" = 0 ]; then
    paket_holen "$CACHE" "$PAKET" "$URL" "$SUMME"

    # --- 2. Zusammenstellen, was hinueber muss ------------------------------
    # Nicht das ganze Paket: die statischen Bibliotheken (libxtb.a, libcpx.a),
    # die Fortran-Modulverzeichnisse und cpx zusammen sind noch einmal so
    # gross wie das Programm und werden hier von niemandem gebraucht. Es
    # bleiben bin/xtb und die Parameterdateien.
    STAGE="$(mktemp -d "${TMPDIR:-/tmp}/molbau-xtb-stage-XXXXXX")"
    aufraeumen_mit "$STAGE"
    tar xJf "$CACHE/$PAKET" -C "$STAGE" \
        "xtb-dist/bin/xtb" "xtb-dist/share/xtb"
    mkdir -p "$STAGE/ziel/bin" "$STAGE/ziel/share"
    mv "$STAGE/xtb-dist/bin/xtb"   "$STAGE/ziel/bin/"
    mv "$STAGE/xtb-dist/share/xtb" "$STAGE/ziel/share/"

    # ~/xtb liegt im Webbaum - auf www2 ist das Home die DocumentRoot, es gibt
    # kein "ausserhalb". Also verbieten wir den Abruf hier und messen weiter
    # unten nach, dass das Verbot auch greift.
    sperr_htaccess "$STAGE/ziel"

    say "Zu uebertragen:"
    ( cd "$STAGE/ziel" && find . -type f | sed 's|^\./|  |' | sort )
    printf '  --- %s\n' "$(du -sh "$STAGE/ziel" | cut -f1) gesamt"

    # --- 3. Gegenseite ansehen ---------------------------------------------
    say "Der Rechner drueben"
    "${SSH[@]}" "${ACCOUNT}@${HOST}" bash -s <<'REMOTE'
set -eu
printf '  Host:    %s\n' "$(hostname)"
printf '  System:  %s %s\n' "$(uname -s)" "$(uname -m)"
printf '  Kerne:   %s\n' "$(nproc 2>/dev/null || echo '?')"
printf '  python3: %s\n' "$(python3 -V 2>&1)"
frei="$(df -Pk "$HOME" | awk 'NR==2 {print $4}')"
printf '  frei in %s: %s MB\n' "$HOME" "$((frei / 1024))"
if [ "$frei" -lt 150000 ]; then
    echo "  Zu wenig Platz: xtb braucht rund 90 MB." >&2
    exit 1
fi
quota -s 2>/dev/null | head -4 || true
REMOTE

    # --- 4. Hochladen -------------------------------------------------------
    # Ohne Fortschrittsanzeige: macOS liefert inzwischen openrsync aus, und das
    # kennt weder --info=progress2 noch --progress. Die Flaggen, die deploy.sh
    # schon benutzt, kann es - mehr wird hier nicht verlangt.
    say "Hochladen nach ${ACCOUNT}@${HOST}:~/xtb/ (63 MB, das dauert) ..."
    "${SSH[@]}" "${ACCOUNT}@${HOST}" "mkdir -p ~/xtb"
    rsync -rlpt -e "ssh -o ControlPath=$CTL" \
          "$STAGE/ziel"/ "${ACCOUNT}@${HOST}:~/xtb/"

    # --- 5. Rechte ----------------------------------------------------------
    # Das CGI laeuft als Webserverbenutzer, nicht unter diesem Konto. Damit es
    # xtb starten kann, muss das Programm fuer alle ausfuehrbar sein und jedes
    # Verzeichnis auf dem Weg dorthin betretbar. Das ist kein Versehen,
    # sondern die Bedingung, unter der der Dienst ueberhaupt laeuft - und es
    # ist unbedenklich: xtb ist freie Software, und sie sagt niemandem etwas
    # ueber dieses Konto.
    say "Rechte"
    "${SSH[@]}" "${ACCOUNT}@${HOST}" bash -s <<'REMOTE'
set -eu
cd "$HOME/xtb"
find . -type d -exec chmod 755 {} +
find . -type f -exec chmod 644 {} +
chmod 755 bin/xtb
printf '  %s\n' "$(ls -l bin/xtb)"
printf '  Parameterdateien: %s\n' "$(ls share/xtb | wc -l | tr -d ' ')"
REMOTE
fi

# --- 6. Testlauf drueben -----------------------------------------------------
# Nicht "laeuft es an", sondern: rechnet es richtig, und wie lange braucht es.
# Der Diederscan ist dabei der eigentliche Test - er ist der einzige Auftrag,
# der schweigend Unsinn liefern kann (siehe FEDER in rechen_kern.py), und der
# lokale macOS-Bau schreibt sein xtbscan.log ueberhaupt nicht.
say "Testlauf auf ${HOST}"
"${SSH[@]}" "${ACCOUNT}@${HOST}" bash -s <<'REMOTE'
set -eu
X="$HOME/xtb/bin/xtb"
if [ ! -x "$X" ]; then echo "  $X fehlt oder ist nicht ausfuehrbar." >&2; exit 1; fi
export XTBPATH="$HOME/xtb/share/xtb"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_STACKSIZE=256M
printf '  %s\n' "$("$X" --version 2>&1 | grep -i 'xtb version' | head -1 | xargs)"

d="$(mktemp -d)"; trap 'rm -rf "$d"' EXIT; cd "$d"

cat > wasser.xyz <<'XYZ'
3

O    0.0000000000    0.0000000000    0.1173000000
H    0.0000000000    0.7572000000   -0.4692000000
H    0.0000000000   -0.7572000000   -0.4692000000
XYZ
t0=$(date +%s%N)
"$X" wasser.xyz --grad --gfn 2 --chrg 0 --uhf 0 > wasser.log 2>&1 || true
t1=$(date +%s%N)
e="$(grep 'TOTAL ENERGY' wasser.log | tail -1 | awk '{print $4}')"
if [ -z "$e" ]; then
    echo "  Einzelpunkt gescheitert:" >&2; tail -20 wasser.log >&2; exit 1
fi
printf '  Wasser, Einzelpunkt: %s Eh in %s ms\n' "$e" "$(( (t1 - t0) / 1000000 ))"

cat > ethen.xyz <<'XYZ'
6

C    0.0000000000    0.0000000000    0.6695000000
C    0.0000000000    0.0000000000   -0.6695000000
H    0.0000000000    0.9289000000    1.2321000000
H    0.0000000000   -0.9289000000    1.2321000000
H    0.0000000000    0.9289000000   -1.2321000000
H    0.0000000000   -0.9289000000   -1.2321000000
XYZ
cat > scan.inp <<'INP'
$constrain
  force constant=5.0
  dihedral: 3,1,2,5, 0.0
$end
$scan
  1: 0.0, 90.0, 10
$end
INP
t0=$(date +%s%N)
"$X" ethen.xyz --opt --input scan.inp --gfn 2 --chrg 0 --uhf 0 > scan.log 2>&1 || true
t1=$(date +%s%N)
if [ ! -f xtbscan.log ]; then
    echo "  KEIN xtbscan.log - der Scan ist nicht gelaufen." >&2
    tail -20 scan.log >&2; exit 1
fi
n="$(grep -c 'energy:' xtbscan.log || true)"
# Bewegt sich die gescannte Groesse ueberhaupt? Eine zu schwache Zwangsfeder
# liefert n-mal dieselbe Geometrie, ohne Fehler und mit Exit 0.
spanne="$(python3 - <<'PY'
import math
z=open("xtbscan.log").read().split("\n")
def dieder(p):
    def s(a,b): return [a[i]-b[i] for i in range(3)]
    def d(a,b): return sum(a[i]*b[i] for i in range(3))
    def c(a,b): return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
    b1,b2,b3=s(p[1],p[0]),s(p[2],p[1]),s(p[3],p[2])
    n1,n2=c(b1,b2),c(b2,b3); nb=math.sqrt(d(b2,b2))
    return math.degrees(math.atan2(d(c(n1,n2),[x/nb for x in b2]), d(n1,n2)))
w=[];i=0
while i < len(z):
    if not z[i].strip().isdigit(): i+=1; continue
    n=int(z[i].strip()); k=[]
    for a in range(n):
        t=z[i+2+a].split()
        if len(t)>=4: k.append([float(t[1]),float(t[2]),float(t[3])])
    if len(k)==n: w.append(dieder([k[2],k[0],k[1],k[4]]))
    i+=2+n
print("%.1f %.1f" % (min(w), max(w)) if w else "0 0")
PY
)"
von="${spanne% *}"; bis="${spanne#* }"
printf '  Ethen, Diederscan: %s Punkte in %s ms, Winkel %s bis %s Grad\n' \
       "$n" "$(( (t1 - t0) / 1000000 ))" "$von" "$bis"
gewandert="$(python3 -c "print(1 if abs($bis-$von) > 45 else 0)")"
if [ "$gewandert" != 1 ]; then
    echo "  Der Scan ist nicht von der Stelle gekommen - Zwangsfeder pruefen." >&2
    exit 1
fi
echo "  xtb rechnet auf diesem Rechner richtig."
REMOTE

# --- 7. Gegenprobe von aussen ------------------------------------------------
# Das Programm darf nicht abrufbar sein. Gemessen statt geglaubt: eine
# .htaccess, die nicht ausgewertet wird, sieht von innen genauso aus wie eine,
# die greift.
say "Gegenprobe: ~/xtb darf nicht ausgeliefert werden"
nicht_abrufbar "$HOME_URL" "xtb/bin/xtb" "xtb/share/xtb/param_gfn2-xtb.txt" "xtb/" || exit 1

if [ "$NUR_TEST" = 0 ]; then
    passwort_setzen
    say "Fertig."
    echo "Jetzt die Seite ausliefern, damit xtb.cgi und rechen_kern.py hinueberkommen:"
    echo "    deploy/www2/deploy.sh"
else
    say "Fertig (--nur-test)."
fi
