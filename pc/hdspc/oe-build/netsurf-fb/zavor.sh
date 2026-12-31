#!/bin/bash
# zavor.sh: ia si da zavorul unui receptor de proba (R/ZAVOR-129.txt, R/ZAVOR-134.txt) cum cer regulile: il iei numai
# daca ultimul rand spune „liber”, scrii randul „ocupat”, astepti 15 s si verifici ca dupa randul tau n-a mai scris
# nimeni „ocupat”; altfel scrii „renunt” si iesi cu cod 1 (cel care chema NU continua). NSF0512A, 05.12.2026, dupa ce o
# proba a mea a rulat pe .100 fara zavor (scriptul nu se oprise cand zavorul era al altuia).
# Folosire:  zavor.sh ia <fisier> <AGENT> "<ce fac>"   (cod 0 = al meu)
#            zavor.sh da <fisier> <AGENT> "<ce am lasat>"
set -u
FEL="$1"; F="$2"; A="$3"; T="$4"
acum() { date -Iseconds; }
if [ "$FEL" = ia ]; then
  ultim=$(tail -1 "$F")
  case "$ultim" in
    *" liber "*|*" liber("*) ;;
    *) echo "zavor ocupat: $ultim"; exit 1 ;;
  esac
  rand="$(acum) $A ocupat ($T)"
  echo "$rand" >> "$F"
  sleep 15
  dupa=$(awk -v r="$rand" 'gasit {print} $0 == r {gasit=1}' "$F")
  if printf '%s\n' "$dupa" | grep -q " ocupat "; then
    echo "$(acum) $A renunt (a scris altcineva in acelasi timp)" >> "$F"
    echo "zavor luat de altcineva in acelasi timp"; exit 1
  fi
  echo "zavor luat"; exit 0
elif [ "$FEL" = da ]; then
  echo "$(acum) $A liber ($T)" >> "$F"
  echo "zavor dat"
else
  echo "fel necunoscut: $FEL"; exit 2
fi
