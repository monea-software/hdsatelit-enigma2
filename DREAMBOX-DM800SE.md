# HD Satelit 0.8.0 alfa pentru Dreambox DM800SE

Această etichetă (`v0.8.0-dm800se`) este sursa primei imagini alfa HD Satelit 0.8.0 pentru receptorul Dreambox DM800SE (prima
versiune a modelului, nu DM800SE v2; mașina și numele imaginii `dm800se`, Broadcom BCM7405, memorie NAND de 64 MB, nucleul Linux
3.2). Imaginea construită este arhiva `hdsatelit-0.8.0-dm800se-20261206_dreambox.zip`, cu sha256
`7ff886b49aeb145714f564361313fa8af7e2a02774bae9ae3478e7a82dd812fc`; arhiva și pașii de instalare sunt pe pagina receptorului:
https://stb.hdsatelit.com/en/receptoare/dreambox-dm800se/

Arhiva are două părți: pornirea mică (`hdsatelit-pornire-dm800se.nfi`, scrisă în memoria internă din modul de salvare Dreambox)
și sistemul întreg (`hdsatelit-dm800se/rootfs.tar.bz2`), care rulează de pe un stick USB. Pornirea mică face la prima pornire, pe
stick, fișierul sistemului și fișierul de memorie, apoi pornește sistemul de pe el.

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `c133672c36820f18594bba6f744c3eea6384f1b2`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor (varianta pe stick, `HDS_VARIANTA=usb`),
  făcut din comiterea `b6771a791656806c7b96df28e33e601a22f3ea5b` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/` și
`README.md`, după cum arată diferența dintre cele două etichete. Pentru DM800SE, stratul are profilul gărzii de model
(`recipes-local/images/hdsatelit-modele/dm800se`), rețetele plăcii (`recipes-dm800se/`, împreună cu `recipes-dm500hd/`, de la care
le moștenește), pornirea mică de pe stick (`recipes-local/hdsatelit-pornire-stick/` și imaginea
`hdsatelit-pornire-stick-image`) și clasa variantei pentru memoria internă (`classes/hds-nand-mica.bbclass`, nefolosită de
această arhivă). Stratul `meta-local/` de aici e cel al construcției DM800SE, deci lipsesc din el rețetele altor producători; ele
rămân în `v0.8.0-s3`.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=dm800se DISTRO=hdsatelit init` în locul lui `MACHINEBUILD=viper4kv20`,
apoi `HDS_VARIANTA = "usb"` în `conf/local.conf` al dosarului de construire și `bitbake hdsatelit-image`. Rețetele producătorului (driverele
`dreambox-dvb-modules-dm800se`, `tpmd`, `wdog`, nucleul `linux-dreambox` 3.2) cer stratul OE-Alliance al lui în `bblayers.conf`;
fișierele închise ale producătorului (drivere) se iau de pe serverele lui, ca la construirea oricărei imagini pentru acest
receptor.

Este o imagine alfa: e verificată pe calculator (pornirea interfeței pe calculator și în QEMU, fișierele plăcii), nu încă pe un
Dreambox DM800SE adevărat; părțile receptorului se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the Dreambox DM800SE

This tag (`v0.8.0-dm800se`) is the source of the first HD Satelit 0.8.0 alpha image for the Dreambox DM800SE receiver (the first
version of the model, not the DM800SE v2; machine and image name `dm800se`, Broadcom BCM7405, 64 MB NAND memory, Linux kernel 3.2).
The built image is the archive `hdsatelit-0.8.0-dm800se-20261206_dreambox.zip`, sha256
`7ff886b49aeb145714f564361313fa8af7e2a02774bae9ae3478e7a82dd812fc`; the archive and the installation steps are on the receiver
page: https://stb.hdsatelit.com/en/receptoare/dreambox-dm800se/

The archive has two parts: the small starter (`hdsatelit-pornire-dm800se.nfi`, written to the internal memory from the Dreambox
rescue mode) and the whole system (`hdsatelit-dm800se/rootfs.tar.bz2`), which runs from a USB stick. At the first start the small
starter makes the system file and the memory file on the stick, then starts the system from it.

The image is built from:

- `enigma2/`: the interface code at commit `c133672c36820f18594bba6f744c3eea6384f1b2`;
- `meta-local/`: the build layer exactly as used for this receiver (the stick variant, `HDS_VARIANTA=usb`), made from commit
  `b6771a791656806c7b96df28e33e601a22f3ea5b` of our tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s3` tag (the source of the fifth 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and `README.md`
change, as the difference between the two tags shows. For the DM800SE the layer has the model guard profile
(`recipes-local/images/hdsatelit-modele/dm800se`), the board recipes (`recipes-dm800se/`, together with `recipes-dm500hd/`, which
they inherit from), the small starter for the stick (`recipes-local/hdsatelit-pornire-stick/` and the
`hdsatelit-pornire-stick-image` image) and the class of the internal memory variant (`classes/hds-nand-mica.bbclass`, not used by
this archive). The `meta-local/` layer here is the one of the DM800SE build, so the recipes of other manufacturers are not in it;
they stay in `v0.8.0-s3`.

Building: the steps in `README.md`, with `make MACHINEBUILD=dm800se DISTRO=hdsatelit init` instead of `MACHINEBUILD=viper4kv20`,
then `HDS_VARIANTA = "usb"` in `conf/local.conf` of the build folder and `bitbake hdsatelit-image`. The manufacturer recipes (the
`dreambox-dvb-modules-dm800se` drivers, `tpmd`, `wdog`, the `linux-dreambox` 3.2 kernel) need its OE-Alliance layer in
`bblayers.conf`; the manufacturer's closed files (drivers) are fetched from its servers, as when building any image for this
receiver.

This is an alpha image: it is checked on a computer (the interface start on a PC and in QEMU, the board files), not yet on a real
Dreambox DM800SE; the receiver parts are proven by testers.
