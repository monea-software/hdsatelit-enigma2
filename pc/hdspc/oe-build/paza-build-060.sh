# paza-build-060.sh: paza comuna a constructiilor 0.6.x, citita cu "." din oe-060.sh, construieste-060.sh,
# construieste-pachete.sh (--baza 0.6.0) si construieste-pluginuri-externe.sh.
#
# Hotarat 26.10.2026 (coordonatorul, pe pilot; WSL are 48 GB si doua zavoare BitBake din 26.10 10:54): cel mult DOUA
# constructii odata pe PC, niciodata doua in acelasi dosar de build. Inainte era „un singur build pe PC”, iar al doilea
# zavor nu folosea la nimic. Doua containere au cate 22 GB (OE_MEM) si 16 procesoare: incap in 48 GB si 32 de fire.
# Descarcarile (DL_DIR) si sstate-cache sunt comune; bitbake le apara singur cu fisierele lui de blocare.
#
# alt_build_in <dosarul de build din container, ca la docker run -w>
#   intoarce 0 (ocupat) cand:
#   - un container hdsatelit/oe-build:5.6 lucreaza deja in acelasi dosar;
#   - ruleaza deja HDS_MAX_BUILDURI containere (implicit 2);
#   - ruleaza bitbake fara niciun container (pornit de mana in WSL: nu stim in ce dosar).
#   altfel 1 (liber).
HDS_MAX_BUILDURI=${HDS_MAX_BUILDURI:-2}
alt_build_in() {
  local c n=0 wd
  for c in $(docker ps -q --filter ancestor=hdsatelit/oe-build:5.6 2>/dev/null); do
    n=$((n + 1))
    wd=$(docker inspect -f '{{.Config.WorkingDir}}' "$c" 2>/dev/null)
    [ "$wd" = "$1" ] && return 0
  done
  [ "$n" -ge "$HDS_MAX_BUILDURI" ] && return 0
  if [ "$n" -eq 0 ] && pgrep -f 'bin/bitbake|bitbake-server|bitbake-worker' > /dev/null 2>&1; then
    return 0
  fi
  return 1
}

# dosar_build_060: dosarul de build din container pentru modelul din mediu (HDS_MODEL, HDS_SUF_FORTAT), ca in oe-060.sh
dosar_build_060() {
  ( . "$(dirname "${BASH_SOURCE[0]}")/model-060.sh" > /dev/null && echo "/oe/build-enviroment/builds/hds060$HDS_SUF/$HDS_MASINA" )
}
