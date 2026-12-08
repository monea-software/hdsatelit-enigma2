# HD Satelit 0.8.0 alfa pentru Dreambox DM800HD

Această etichetă (`v0.8.0-dm800`) este sursa primei imagini alfa HD Satelit 0.8.0 pentru receptorul Dreambox DM800HD (mașina și numele
imaginii `dm800`, Broadcom BCM7401, MIPS fără unitate de virgulă mobilă, memorie NAND de 64 MB, nucleul Linux 2.6.18 al producătorului).
Imaginea construită are trei arhive: `hdsatelit-0.8.0-dm800-20261208_stick.zip` (sistemul, atestat de porțile de construire), apoi
`hdsatelit-0.8.0-dm800-20261208_dreambox.zip`, cu sha256 `364dc80805dd62a455c58261702de67744e649d72409835070169c3c7fe343df`
(arhiva pentru om: pornirea mică `.nfi`, sistemul și `CITESTE.txt`), și `hdsatelit-pornire-0.8.0-dm800-20261208_web.zip` (numai pornirea
mică, pentru pagina web a bootloaderului). Arhiva și lămuririle de instalare sunt pe pagina receptorului:
https://stb.hdsatelit.com/en/receptoare/dreambox-dm800hd/

Sistemul nu încape în memoria internă, deci rulează de pe un stick USB; în memoria internă se scrie numai pornirea mică, din modul de
salvare al Dreambox.

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `93e5cc43c4387e6aceade387f90f743d745d67f2`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea
  `7fa944e1773bbc9b205db1e8cf6a1bc4369f048c` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/` și
`README.md`, după cum arată diferența dintre cele două etichete. Pentru DM800HD, nucleul rămâne cel binar al producătorului
(2.6.18-7.4, scos din imaginea lui oficială, cu driverele DVB închise `dreambox-dvb-modules-dm800` 2.6.18-7.4-20131228a), iar tot
restul sistemului este construit cu musl, fără unitate de virgulă mobilă (arhitectura `mips32el-nf`); Mesa softpipe ține locul
furnizorului grafic. Stratul `meta-local/` de aici e cel al construcției DM800HD, deci lipsesc din el rețetele altor producători; ele
rămân în `v0.8.0-s3`. Un comentariu din `meta-local/conf/machine/dm800.conf` (despre DirectFB) e scris în această copie fără numele altei imagini; e numai comentariu, imaginea construită nu depinde de el. Un comentariu din `meta-local/conf/machine/dm800.conf` (despre DirectFB) e scris în această copie fără numele altei imagini; e numai comentariu, imaginea construită nu depinde de el.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=dm800 DISTRO=hdsatelit init` în locul lui `MACHINEBUILD=viper4kv20`, apoi
`bitbake hdsatelit-image` (varianta pe stick, `HDS_VARIANTA=usb`). Rețetele producătorului (nucleul binar, driverele DVB) cer stratul
OE-Alliance al lui în `bblayers.conf`; fișierele închise ale producătorului se iau de pe serverele lui, ca la construirea oricărei
imagini pentru acest receptor.

Este o imagine alfa: e verificată pe calculator (pornirea interfeței pe calculator și în QEMU, fișierele plăcii), nu încă pe un
DM800HD adevărat; părțile receptorului se dovedesc la testeri. Calea de instalare (pornirea mică din modul de salvare, apoi stickul) e
aceeași cu a imaginii pentru Dreambox DM800SE și nu e dovedită încă pe receptor.

# HD Satelit 0.8.0 alpha for the Dreambox DM800HD

This tag (`v0.8.0-dm800`) is the source of the first HD Satelit 0.8.0 alpha image for the Dreambox DM800HD receiver (machine and image
name `dm800`, Broadcom BCM7401, MIPS without a floating point unit, 64 MB NAND memory, the manufacturer's Linux 2.6.18 kernel).
The built image has three archives: `hdsatelit-0.8.0-dm800-20261208_stick.zip` (the system, attested by the build gates), then
`hdsatelit-0.8.0-dm800-20261208_dreambox.zip`, sha256 `364dc80805dd62a455c58261702de67744e649d72409835070169c3c7fe343df` (the archive for
people: the `.nfi` small starter, the system and `CITESTE.txt`), and `hdsatelit-pornire-0.8.0-dm800-20261208_web.zip` (the small starter
only, for the bootloader web page). The archive and the installation notes are on the receiver page:
https://stb.hdsatelit.com/en/receptoare/dreambox-dm800hd/

The system does not fit in the internal memory, so it runs from a USB stick; only the small starter is written to the internal memory,
from the Dreambox rescue mode.

The image is built from:

- `enigma2/`: the interface code at commit `93e5cc43c4387e6aceade387f90f743d745d67f2`;
- `meta-local/`: the build layer exactly as used for this receiver, made from commit `7fa944e1773bbc9b205db1e8cf6a1bc4369f048c` of our
  tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s3` tag (the source of the fifth 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and `README.md`
change, as the difference between the two tags shows. For the DM800HD the kernel stays the manufacturer's binary one (2.6.18-7.4,
taken from its official image, with the closed DVB drivers `dreambox-dvb-modules-dm800` 2.6.18-7.4-20131228a), and the rest of the
system is built with musl, without a floating point unit (the `mips32el-nf` architecture); Mesa softpipe stands in for the graphics
provider. The `meta-local/` layer here is the one of the DM800HD build, so the recipes of other manufacturers are not in it; they stay
in `v0.8.0-s3`. A comment in `meta-local/conf/machine/dm800.conf` (about DirectFB) is written in this copy without the name of another image; it is only a comment, the built image does not depend on it. A comment in `meta-local/conf/machine/dm800.conf` (about DirectFB) is written in this copy without the name of another image; it is only a comment, the built image does not depend on it.

Building: the steps in `README.md`, with `make MACHINEBUILD=dm800 DISTRO=hdsatelit init` instead of `MACHINEBUILD=viper4kv20`, then
`bitbake hdsatelit-image` (the stick variant, `HDS_VARIANTA=usb`). The manufacturer recipes (the binary kernel, the DVB drivers) need
its OE-Alliance layer in `bblayers.conf`; the manufacturer's closed files are fetched from its servers, as when building any image for
this receiver.

This is an alpha image: it is checked on a computer (the interface start on a PC and in QEMU, the board files), not yet on a real
DM800HD; the receiver parts are proven by testers. The installation path (the small starter from rescue mode, then the stick) is the
same as for the Dreambox DM800SE image and is not yet proven on a receiver.
