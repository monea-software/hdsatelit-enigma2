# HD Satelit 0.8.0 alfa pentru Dreambox Two (construcția din 08.12.2026)

Această etichetă (`v0.8.0-dreamtwo-20261208`) este sursa imaginii alfa HD Satelit 0.8.0 din 08.12.2026 pentru receptorul Dreambox Two
(mașina și numele imaginii `dreamtwo`, Amlogic S922X, familia `meson64`, aarch64, nucleul Linux 4.9). Ea înlocuiește imaginea alfa din
07.12.2026 (eticheta `v0.8.0-dreamtwo-dreamone`, care rămâne publică). Arhiva construită și pașii de instalare sunt pe pagina receptorului:

- `hdsatelit-0.8.0-dreamtwo-20261208_mmc.zip`, sha256 `3a84c3b713af2cacde0125c990cd27603371ed11923fb2cb102bc9bc81e30802`:
  https://stb.hdsatelit.com/en/receptoare/dreambox-dreamtwo/

Arhiva are în dosarul `dreamtwo` fișierele `kernel.bin`, `rootfs-two.tar.bz2`, `imageversion` și marcajul `hdsatelit-model`; în Rescue Mode
se încarcă fișierul `rootfs-two.tar.bz2`, care conține și nucleul.

Ce aduce față de imaginea din 07.12: pachetul `enigma2-plugin-systemplugins-hdsnucleudream` (în `meta-local/recipes-local/dream-meson64/`).
Când imaginea rulează ca oaspete dintr-un multiboot (rădăcina pe alt disc, memoria internă pe `/oldroot`), își leagă singură, la pornire,
driverele tunerului ale nucleului gazdei (`mount --bind`, apoi numai citire), fără să scrie nimic în memoria internă. Când rulează în
memoria internă cu alt nucleu decât cel din `/boot`, scrie o singură dată nucleul din `/boot` și repornește. Sunetul filmelor (`dreamaudio0`)
cere nucleul imaginii noastre: pornită dintr-un multiboot cu nucleul altei imagini, filmele nu au sunet.

Sursa:

- `enigma2/`: codul interfeței la comiterea `997c167d0e73fd9d039220782c647a52f7f10b8a`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru Dreambox Two, făcut din comiterea
  `5d743004a2a2c0697e6e1be5bd2b8d3f4c8b4ccc` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

În `meta-local/`, fișierul de probe pentru calculator `proba_nucleu_dream.py` (nu intră în imagine) are căile locale ale calculatorului nostru scrise fără dosarul de bază; altfel stratul e cel construit.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=dreamtwo DISTRO=hdsatelit init` în locul lui `MACHINEBUILD=viper4kv20`, apoi
`bitbake hdsatelit-image`. Stratul acestei etichete se citește numai pentru `dreamtwo` (și `dreamone`): are
`recipes-local/dream-meson64/linux-meson64_4.9.%.bbappend`, care cere stratul Dreambox al OE-Alliance în `bblayers.conf`; exemplul cu V20
din `README.md` nu se aplică acestei etichete (pentru alte receptoare folosește `v0.8.0-s3`). Fișierele închise ale producătorului
(drivere) se iau de pe serverele lui, ca la construirea oricărei imagini pentru acest receptor.

Este o imagine alfa: e verificată pe calculator (pornirea interfeței pe calculator și în QEMU, fișierele plăcii), nu încă pe un Dreambox Two
adevărat; părțile receptorului se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the Dreambox Two (the 08.12.2026 build)

This tag (`v0.8.0-dreamtwo-20261208`) is the source of the HD Satelit 0.8.0 alpha image of 08.12.2026 for the Dreambox Two receiver
(machine and image name `dreamtwo`, Amlogic S922X, `meson64` family, aarch64, Linux kernel 4.9). It replaces the alpha image of
07.12.2026 (tag `v0.8.0-dreamtwo-dreamone`, which stays public). The built archive and the installation steps are on the receiver page:

- `hdsatelit-0.8.0-dreamtwo-20261208_mmc.zip`, sha256 `3a84c3b713af2cacde0125c990cd27603371ed11923fb2cb102bc9bc81e30802`:
  https://stb.hdsatelit.com/en/receptoare/dreambox-dreamtwo/

The archive has in the `dreamtwo` folder `kernel.bin`, `rootfs-two.tar.bz2`, `imageversion` and the `hdsatelit-model` marker; in Rescue
Mode you upload `rootfs-two.tar.bz2`, which also contains the kernel.

What is new compared with the 07.12 image: the package `enigma2-plugin-systemplugins-hdsnucleudream` (in
`meta-local/recipes-local/dream-meson64/`). When the image runs as a guest from a multiboot (root on another disk, internal memory on
`/oldroot`), it links the host kernel's tuner drivers on its own at start (`mount --bind`, then read only) and writes nothing to internal
memory. When it runs in internal memory with a kernel other than the one in `/boot`, it writes the kernel from `/boot` once and restarts.
Sound for movies (`dreamaudio0`) needs the kernel of our image: started from a multiboot with another image's kernel, movies have no sound.

Source:

- `enigma2/`: the interface code at commit `997c167d0e73fd9d039220782c647a52f7f10b8a`;
- `meta-local/`: the build layer exactly as used for the Dreambox Two, made from commit `5d743004a2a2c0697e6e1be5bd2b8d3f4c8b4ccc` of
  our tools;
- `skin/usr/`: the theme, from the same tools commit.

In `meta-local/`, the PC test file `proba_nucleu_dream.py` (not part of the image) has the local paths of our computer written without the base folder; otherwise the layer is the one that was built.

Building: the steps in `README.md`, with `make MACHINEBUILD=dreamtwo DISTRO=hdsatelit init` instead of `MACHINEBUILD=viper4kv20`, then
`bitbake hdsatelit-image`. The layer of this tag is read only for `dreamtwo` (and `dreamone`): it has
`recipes-local/dream-meson64/linux-meson64_4.9.%.bbappend`, which needs the OE-Alliance Dreambox layer in `bblayers.conf`; the V20 example
in `README.md` does not apply to this tag (for other receivers use `v0.8.0-s3`). The manufacturer's closed files (drivers) are fetched from
its servers, as when building any image for this receiver.

This is an alpha image: it is checked on a computer (the interface start on a PC and in QEMU, the board files), not yet on a real
Dreambox Two; the receiver parts are proven by testers.
