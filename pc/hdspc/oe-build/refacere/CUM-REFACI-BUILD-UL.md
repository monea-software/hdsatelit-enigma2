# Cum refaci build-ul imaginii HD Satelit de la zero (pe alt PC)

Scris 25.09.2026, dupa 0.1.2/0.1.3. Tot ce e aici e in depozitele private dragonlexus/hdsatelit-image (codul enigma2 al
imaginii) si dragonlexus/hdsatelit-unelte (retetele, scripturile, probele, notele).

1. Windows cu WSL2 (Ubuntu) si Docker in WSL. Clonezi ambele depozite in $HDS_RADACINA/ (caile din oe.sh presupun
   $HDS_RADACINA/hdsatelit-image si $HDS_RADACINA/hdsatelit-unelte).
2. Imaginea Docker de build: `docker build -t hdsatelit/oe-build:5.6 receptor/imagine-hdsatelit/oe-build` (Dockerfile).
   Emulatorul: receptor/emulator/Dockerfile (hdsatelit/e2emu:5).
3. Arborele OE in WSL, in ~/oe: clonezi build-enviroment-ul OE-Alliance si straturile la reviziile exacte din
   REVIZII-STRATURI.txt (acelasi dosar), apoi copiezi meta-local din receptor/imagine-hdsatelit/oe-build/meta-local in
   ~/oe/build-enviroment/meta-local si conf-u57/* in ~/oe/build-enviroment/builds/openatv/release/u57/conf/.
4. Build: `bash oe.sh "cd build-enviroment/builds/openatv/release/u57 && . ./env.source && bitbake hdsatelit-image"`
   (din receptor/imagine-hdsatelit/oe-build). Reteta enigma2-hdsatelit ia codul din /hds/hdsatelit-image, ramura main,
   ultimul COMIT (ce nu e comis nu intra). Prima rulare descarca sursele (~23 GB in ~/oe/build-enviroment/sources) si
   dureaza ore; urmatoarele cateva minute.
5. Versiunea: AC_INIT in configure.ac (hdsatelit-image), DISTRO_VERSION in meta-local/conf/distro/hdsatelit.conf, PV
   in recipes-local/images/hdsatelit-image.bb si PV in recipes-local/enigma2-hdsatelit/enigma2-hdsatelit.bb; atentie ca
   meta-local din ~/oe e o COPIE: se schimba in ambele locuri.
6. Dupa build: REGULI-FLASH-RECEPTOR.md, sectiunea 2 (md5, arhiva citita intreaga, ofgwrite -n), imaginea pe stick in
   amiko/viper4kv20/, scrierea din Maintenance Mode (MENU, apoi VERDE).

RISC: sursele driverelor inchise ale placii (dinobot-*, hisi3798mv200-*, 18 fisiere in ~/oe/build-enviroment/sources)
vin de pe serverele producatorului si ale OE-Alliance; daca dispar de acolo, build-ul nu mai merge. Ele NU se pun pe
GitHub (nu avem voie sa le redistribuim); se pastreaza intr-o copie privata (disc extern), impreuna cu tot dosarul
sources (23 GB) daca se poate.
