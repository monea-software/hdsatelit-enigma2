# Modelul pentru care se face imaginea 0.6.0 (inclus cu "." de scripturile -060 din oe-build/ si scripturi/; nu se
# ruleaza singur). HDS_MODEL = MACHINEBUILD, implicit viper4kv20 (atunci toate numele raman cele ale lui 0.6.0 pentru
# V20: builds/hds060, meta-local-060, copii-receptor-161/imagine-060). Alt model primeste un sufix in toate numele
# (dosarul de build cu TMPDIR propriu, copia stratului, iesirea), ca nimic sa nu atinga lantul V20 (actualizarile 0.6.x
# pornesc din builds/hds060 si meta-local-060).
#   HDS_MODEL      viper4kv20 | viper4kv30 | viper4kv40 | viper4k (V10) | sf8008 (Octagon SF8008) | sf8008m (SF8008 MINI)
#   HDS_SUF        "" | -v30 | -v40 | -v10 | -sf8008 | -sf8008m     (sufixul numelor)
#   HDS_MASINA     u57 | u57 | u571 | viper4k | sf8008 | sf8008m     (MACHINE; dosarul de build e builds/hds060$HDS_SUF/$HDS_MASINA)
#   HDS_IMAGEFS    dinobotemmcmultiboot | dinobotemmcmultiboot | dinobotemmc   (tipul de imagine al masinii, din
#                  stratul ei: dinobot-emmc-multiboot.inc la u57, dinobot-emmc.inc la u571; jurnalul do_image_<tip>)
#   HDS_NUME       "Amiko Viper 4K V20" | "Amiko Viper 4K V30" | "Amiko Viper 4K V40"
#   HDS_CONFIRMAT  da | nu | nu         (nu = model neprobat pe aparat: imaginea e "alfa, doar pentru testeri")
#   HDS_VERSIUNE   versiunea imaginii (AC_INIT la --imagine, DISTRO_VERSION, PV-urile imaginii si al lui
#                  enigma2-hdsatelit): 0.6.0 la V20, V30, V40; la V10 versiunea publica a carei actualizare da codul
#   HDS_ACTUALIZARE numai la V10, SF8008 si SF8008 MINI: actualizarea din feed-060 (copii-receptor-161/feed-060/actualizare-<N>/stare.json) a
#                  versiunii HDS_VERSIUNE: --imagine trebuie sa fie sursa.hdsatelit-image a ei, iar skinul de la --unelte
#                  acelasi cu cel de la sursa.hdsatelit-unelte a ei (lantul o verifica)
# V10 (lotul imagine-060-v10, primul Amiko Viper 4K, masina viper4k din stratul meta-amiko): alt nucleu (linux-amiko),
# alte pachete ale producatorului (amiko-*), tipul de imagine amikoemmc. Codul care merge pe V10 exista numai de la 0.6.3
# (7946f00e), deci imaginea V10 nu e 0.6.0: e versiunea publica de azi (0.6.6: imaginea e2e4ab19 si skinul de la
# unelte 6be41f8a, ca actualizarea 6 din feed-060), cu stratul imaginii 0.6.0 si fisierele noi numai pentru viper4k.
# Baza ei (DISTRO_VERSION, /etc/hdsatelit-model version=) e chiar 0.6.6: feedul ei e feed/public/0.6.6, separat de cel al
# lui V20 (feed/public/0.6.0, unde pachetele pe arhitectura all ar ajunge si pe V10).
# Octagon SF8008 (lotul imagine-060-sf8008, masina sf8008 din stratul meta-octagon): geamanul lui V10 (meta-amiko e o
# copie a lui meta-octagon; aceleasi drivere in 115 din 131 de fisiere, aceeasi impartire a memoriei), deci acelasi
# drum: versiunea publica din ziua lotului (0.6.7, actualizarea 7: imaginea d3369d48 si uneltele 9b18bf32, cu pachetele
# ei de sistem, navigatorul r3 si paznicul r8, in stratul ei), alt nucleu (linux-octagon), alte pachete ale
# producatorului (octagon-*), tipul de imagine octagonemmc, feedul feed/public/0.6.7 cu arhitectura masinii sf8008.
# Octagon SF8008 MINI 4K (lotul imagine-060-sf8008m, masina sf8008m din acelasi strat meta-octagon): acelasi drum ca
# SF8008 (0.6.7, actualizarea 7), cu driverele Mini (119 din 130 de fisiere identice cu SF8008), alt defconfig al
# aceluiasi nucleu, eMMC de 4 GB; feedul feed/public/0.6.7 cu arhitectura masinii sf8008m.
# V40 (lotul imagine-060-v40) e alta masina (u571): alte pachete ale producatorului (20210727), alt tip de imagine, deci
# si sstate-ul pachetelor masinii e altul; ce nu tine de masina vine tot din sstate-ul comun.
HDS_MODEL=${HDS_MODEL:-viper4kv20}
case "$HDS_MODEL" in
  viper4kv20) HDS_SUF=; HDS_NUME="Amiko Viper 4K V20"; HDS_CONFIRMAT=da; HDS_MASINA=u57; HDS_IMAGEFS=dinobotemmcmultiboot ;;
  viper4kv30) HDS_SUF=-v30; HDS_NUME="Amiko Viper 4K V30"; HDS_CONFIRMAT=nu; HDS_MASINA=u57; HDS_IMAGEFS=dinobotemmcmultiboot ;;
  viper4kv40) HDS_SUF=-v40; HDS_NUME="Amiko Viper 4K V40"; HDS_CONFIRMAT=nu; HDS_MASINA=u571; HDS_IMAGEFS=dinobotemmc ;;
  viper4k) HDS_SUF=-v10; HDS_NUME="Amiko Viper 4K V10"; HDS_CONFIRMAT=nu; HDS_MASINA=viper4k; HDS_IMAGEFS=amikoemmc
    HDS_VERSIUNE=0.6.6; HDS_ACTUALIZARE=6 ;;
  sf8008) HDS_SUF=-sf8008; HDS_NUME="Octagon SF8008 4K UHD"; HDS_CONFIRMAT=nu; HDS_MASINA=sf8008; HDS_IMAGEFS=octagonemmc
    HDS_VERSIUNE=0.6.7; HDS_ACTUALIZARE=7 ;;
  sf8008m) HDS_SUF=-sf8008m; HDS_NUME="Octagon SF8008 MINI 4K"; HDS_CONFIRMAT=nu; HDS_MASINA=sf8008m; HDS_IMAGEFS=octagonemmc
    HDS_VERSIUNE=0.6.7; HDS_ACTUALIZARE=7 ;;
  *) echo "OPRIT: HDS_MODEL=$HDS_MODEL nu are lant -060 (numai viper4kv20, viper4kv30, viper4kv40, viper4k, sf8008 si sf8008m)"; exit 2 ;;
esac
# versiunea nu vine din mediu: V20, V30 si V40 sunt mereu 0.6.0, fara actualizare
case "$HDS_MODEL" in viper4k|sf8008|sf8008m) ;; *) HDS_VERSIUNE=0.6.0; HDS_ACTUALIZARE= ;; esac
# HDS_REVIZIE=r1 (echipa octagon-r1): arhiva r1 pentru Octagon SF8008 4K UHD si SF8008 MINI 4K = codul versiunii 0.6.8
# (actualizarea 8: stratul si skinul ei) cu reparatiile r1, de pe ramura alfa-r1 din hdsatelit-image (--imagine e un
# urmas al comiterii actualizarii 8, nu chiar ea); dosare proprii (sufixul -<model>-r1), deci imaginile 0.6.7 SF8008 si
# MINI, cu dosarele si stratul lor, raman neatinse. Nesetat: totul ca inainte, ramura imaginii e cea principala.
HDS_REVIZIE=${HDS_REVIZIE:-}
HDS_RAMURA_IMAGINE=claude/happy-ramanujan-83flww
HDS_ARHIVA_MMC=
if [ -n "$HDS_REVIZIE" ]; then
  case "$HDS_MODEL:$HDS_REVIZIE" in
    sf8008:r1|sf8008m:r1) HDS_VERSIUNE=0.6.8; HDS_ACTUALIZARE=8; HDS_SUF=$HDS_SUF-r1; HDS_RAMURA_IMAGINE=alfa-r1 ;;
    # V10 (primul Amiko Viper 4K, aceeasi familie libreader): aceeasi revizie, dupa confirmarea unui tester
    viper4k:r1) HDS_VERSIUNE=0.6.8; HDS_ACTUALIZARE=8; HDS_SUF=$HDS_SUF-r1; HDS_RAMURA_IMAGINE=alfa-r1 ;;
    # r2: reparatiile pornirii pe Octagon (libreader, S05, butoanele din fata, firmware-ul 8822C) si arhiva in forma
    # imaginilor pentru aceste masini (*_mmc.zip cu un singur dosar, HDS_ARHIVA_MMC), de pe ramura alfa-r2
    viper4k:r2|sf8008:r2|sf8008m:r2) HDS_VERSIUNE=0.6.8; HDS_ACTUALIZARE=8; HDS_SUF=$HDS_SUF-r2; HDS_RAMURA_IMAGINE=alfa-r2
      HDS_ARHIVA_MMC=1 ;;
    # r3 (lotul alfa-r3): r2 cu tastele telecomenzii familiei libreader legate numai de ea, decodorul care isi alege
    # sursa demux la deschidere (numai pe aceste masini), discul SATA; ramura alfa-r3, aceeasi forma de arhiva
    viper4k:r3|sf8008:r3|sf8008m:r3) HDS_VERSIUNE=0.6.8; HDS_ACTUALIZARE=8; HDS_SUF=$HDS_SUF-r3; HDS_RAMURA_IMAGINE=alfa-r3
      HDS_ARHIVA_MMC=1 ;;
    # r4 (lotul r4): codul versiunii 0.6.11 (actualizarea 11, chiar comiterea ei, de pe ramura principala) cu stratul ei
    # (vsftpd, dropbear .hds1, hdsatelit-ssh r2, hdsatelit-jurnal r2) si fisierele modelului; aceeasi forma de arhiva
    viper4k:r4|sf8008:r4|sf8008m:r4) HDS_VERSIUNE=0.6.11; HDS_ACTUALIZARE=11; HDS_SUF=$HDS_SUF-r4
      HDS_RAMURA_IMAGINE=claude/happy-ramanujan-83flww; HDS_ARHIVA_MMC=1 ;;
    # r5 (lotul wifi-sf8008): r4 (codul 0.6.11, acelasi strat al actualizarii 11) cu pornirea r2 pe Octagon adusa inapoi
    # (libreader repornit in fundal si asteptat cel mult 60 s, pasul pornirii pe afisaj si pe ecran) si citirea CEC
    # fara zgomot in dmesg, de pe ramura alfa-r5; in stratul modelului Wi-Fi-ul USB, networking-ul din fundal si
    # licentele firmware-urilor. Numai SF8008 si MINI (V10 nu se schimba)
    sf8008:r5|sf8008m:r5) HDS_VERSIUNE=0.6.11; HDS_ACTUALIZARE=11; HDS_SUF=$HDS_SUF-r5; HDS_RAMURA_IMAGINE=alfa-r5
      HDS_ARHIVA_MMC=1 ;;
    # o13 (lotul octagon-0613): imaginea completa 0.6.13 pentru SF8008 si MINI, fara actualizare 13 publicata. Stratul si
    # retetele de sistem sunt ale actualizarii 12 (0.6.12, aceleasi pachete de sistem ca V20 la 0.6.12; meta-local nu s-a
    # schimbat de atunci), codul e ramura octagon-0613 (urmasul comiterii actualizarii 12, cu AC_INIT 0.6.13), iar
    # stratul modelului aduce Wi-Fi-ul USB, networking-ul din fundal si licentele firmware-urilor. HDS_VERSIUNE_ACTUALIZARE
    # = versiunea actualizarii al carei strat se ia (altfel trebuie sa fie chiar HDS_VERSIUNE). Arhiva fara eticheta de
    # revizie in nume (hdsatelit-0.6.13-sf8008-<data>_mmc.zip): HDS_ETICHETA_ARHIVA gol
    sf8008:o13|sf8008m:o13) HDS_VERSIUNE=0.6.13; HDS_ACTUALIZARE=12; HDS_VERSIUNE_ACTUALIZARE=0.6.12; HDS_SUF=$HDS_SUF-o13
      HDS_RAMURA_IMAGINE=octagon-0613; HDS_ARHIVA_MMC=1; HDS_ETICHETA_ARHIVA= ;;
    # diag (lotul raport-v3): imaginea de DIAGNOZA pentru Octagon SF8008 din 2024 (1.2V-20240104), pe care enigma2 nu
    # bate niciodata: codul 0.6.18 de pe ramura diag-v3 (raport-v3, adica raportul pornirii fara citirile din /proc/stb
    # care opresc nucleul si cu stivele enigma2, plus jurnalul de depanare al enigma2 pornit, HDS_DEPANARE=1), cu stratul
    # actualizarii 12, ca o13. Numai SF8008; dosare proprii (-sf8008-diag), deci lantul o13 (hds060-sf8008-r2 si stratul
    # lui, din care se fac actualizarile bazei 0.6.13) ramane neatins. Arhiva hdsatelit-0.6.18-diag-sf8008-<data>_mmc.zip
    sf8008:diag) HDS_VERSIUNE=0.6.18; HDS_ACTUALIZARE=12; HDS_VERSIUNE_ACTUALIZARE=0.6.12; HDS_SUF=$HDS_SUF-diag
      HDS_RAMURA_IMAGINE=diag-v3; HDS_ARHIVA_MMC=1 ;;
    *) echo "OPRIT: HDS_REVIZIE=$HDS_REVIZIE nu are lant pe $HDS_MODEL (r1-r4 pe sf8008, sf8008m si viper4k; r5 si o13 numai pe sf8008 si sf8008m; diag numai pe sf8008)"; exit 2 ;;
  esac
fi
# HDS_SUF_FORTAT: alt sufix, numai pentru probe (de pilda -v20p: V20 construit din alt strat, in dosare separate, ca sa
# se arate ca iese aceeasi imagine 0.6.0 fara sa se atinga hds060 si meta-local-060)
if [ -n "${HDS_SUF_FORTAT:-}" ]; then
  case "$HDS_SUF_FORTAT" in -[a-z0-9]*) HDS_SUF=$HDS_SUF_FORTAT ;; *) echo "OPRIT: HDS_SUF_FORTAT trebuie sa inceapa cu -"; exit 2 ;; esac
fi
export HDS_MODEL HDS_SUF HDS_MASINA HDS_IMAGEFS HDS_NUME HDS_CONFIRMAT HDS_VERSIUNE HDS_ACTUALIZARE HDS_REVIZIE HDS_RAMURA_IMAGINE HDS_ARHIVA_MMC
# numai cand sunt date (o13): versiunea actualizarii stratului si eticheta din numele arhivei (gol = fara eticheta)
# (cu if, nu cu &&: un test fals la sfarsit ar face ". model-060.sh" sa intoarca 1 si ar opri scripturile cu set -e)
if [ -n "${HDS_VERSIUNE_ACTUALIZARE+x}" ]; then export HDS_VERSIUNE_ACTUALIZARE; fi
if [ -n "${HDS_ETICHETA_ARHIVA+x}" ]; then export HDS_ETICHETA_ARHIVA; fi
