# HD Satelit 0.8.0 alfa pentru Dreambox DM800HD (a doua alfa)

Această etichetă (`v0.8.0-dm800-2`) este sursa celei de-a doua imagini alfa HD Satelit 0.8.0 pentru receptorul Dreambox DM800HD (mașina și numele imaginii `dm800`, Broadcom BCM7401, MIPS fără unitate de virgulă mobilă, memorie NAND de 64 MB, nucleul Linux 2.6.18 al producătorului). Ea înlocuiește prima alfa (eticheta `v0.8.0-dm800`). Imaginea construită are trei arhive: `hdsatelit-0.8.0-dm800-20261209_stick.zip` (sistemul, atestat de porțile de construire), apoi `hdsatelit-0.8.0-dm800-20261209_dreambox.zip`, cu sha256 `696ca764f052dc06c1162904577f11deb67eaa815f5cad08629049196a76f349` (arhiva pentru om: pornirea mică `.nfi`, sistemul și `CITESTE.txt`), și `hdsatelit-pornire-0.8.0-dm800-20261209_web.zip` (numai pornirea mică, pentru pagina web a bootloaderului). Arhiva și lămuririle de instalare sunt pe pagina receptorului: https://stb.hdsatelit.com/en/receptoare/dreambox-dm800hd/

Sistemul nu încape în memoria internă, deci rulează de pe un stick USB; în memoria internă se scrie numai pornirea mică, din modul de salvare al Dreambox.

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `93e5cc43c4387e6aceade387f90f743d745d67f2`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea `f051223af5b9a91bec7e7bd1d048039d5ac880a3` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de prima alfa se schimbă numai stratul, în `meta-local/recipes-dm800/`: `enigma2-hdsatelit/` are aceleași două petice pentru enigma2 pe musl ca imaginea pentru Galaxy Innovations S 8120 (încărcarea bibliotecilor șterge mai întâi eroarea veche a lui `dlerror`, iar căile din `eEnv` se fac fără `wordexp`), iar `gstplayer/` folosește `fileno(stdin)` în locul câmpului intern al lui `stdin`, ca playerul să se construiască pe musl.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/` și `README.md`, după cum arată diferența dintre cele două etichete. Pentru DM800HD, nucleul rămâne cel binar al producătorului (2.6.18-7.4, scos din imaginea lui oficială, cu driverele DVB închise `dreambox-dvb-modules-dm800` 2.6.18-7.4-20131228a), iar tot restul sistemului este construit cu musl, fără unitate de virgulă mobilă (arhitectura `mips32el-nf`); Mesa softpipe ține locul furnizorului grafic. Stratul `meta-local/` de aici e cel al construcției DM800HD, deci lipsesc din el rețetele altor producători; ele rămân în `v0.8.0-s3`. Un comentariu din `meta-local/conf/machine/dm800.conf` (despre DirectFB) e scris în această copie fără numele altei imagini; e numai comentariu, imaginea construită nu depinde de el.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=dm800 DISTRO=hdsatelit init` în locul lui `MACHINEBUILD=viper4kv20`, apoi `bitbake hdsatelit-image` (varianta pe stick, `HDS_VARIANTA=usb`). Rețetele producătorului (nucleul binar, driverele DVB) cer stratul OE-Alliance al lui în `bblayers.conf`; fișierele închise ale producătorului se iau de pe serverele lui, ca la construirea oricărei imagini pentru acest receptor.

Este o imagine alfa, neprobată încă pe un DM800HD adevărat. Peticele pentru enigma2 pe musl sunt dovedite pe Galaxy Innovations S 8120, care folosește aceeași bibliotecă: acolo imaginea pornește până la meniul principal. Calea de instalare (pornirea mică din modul de salvare, apoi stickul) e aceeași cu a imaginii pentru Dreambox DM800SE și nu e dovedită încă pe receptor.

# HD Satelit 0.8.0 alpha for the Dreambox DM800HD (the second alpha)

This tag (`v0.8.0-dm800-2`) is the source of the second HD Satelit 0.8.0 alpha image for the Dreambox DM800HD receiver (machine and image name `dm800`, Broadcom BCM7401, MIPS without a floating point unit, 64 MB NAND memory, the manufacturer's Linux 2.6.18 kernel). It replaces the first alpha (tag `v0.8.0-dm800`). The built image has three archives: `hdsatelit-0.8.0-dm800-20261209_stick.zip` (the system, attested by the build gates), then `hdsatelit-0.8.0-dm800-20261209_dreambox.zip`, with sha256 `696ca764f052dc06c1162904577f11deb67eaa815f5cad08629049196a76f349` (the user archive: the small boot `.nfi`, the system and `CITESTE.txt`), and `hdsatelit-pornire-0.8.0-dm800-20261209_web.zip` (only the small boot, for the bootloader web page). The archive and the install notes are on the receiver page: https://stb.hdsatelit.com/en/receptoare/dreambox-dm800hd/

The system does not fit in the internal memory, so it runs from a USB stick; only the small boot is written to the internal memory, from the Dreambox rescue mode.

The image is made from:

- `enigma2/`: the interface code at commit `93e5cc43c4387e6aceade387f90f743d745d67f2`;
- `meta-local/`: the build layer as it was used for this receiver, made from commit `f051223af5b9a91bec7e7bd1d048039d5ac880a3` of our tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the first alpha, only the layer changes, in `meta-local/recipes-dm800/`: `enigma2-hdsatelit/` has the same two patches for enigma2 on musl as the image for the Galaxy Innovations S 8120 (library loading clears the old `dlerror` error first, and the paths in `eEnv` are made without `wordexp`), and `gstplayer/` uses `fileno(stdin)` instead of the internal field of `stdin`, so the player builds on musl.

Compared with the tag `v0.8.0-s3` (the source of the fifth 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and `README.md` change, as the difference between the two tags shows. For the DM800HD, the kernel stays the manufacturer's binary (2.6.18-7.4, taken from the manufacturer's official image, with the closed DVB drivers `dreambox-dvb-modules-dm800` 2.6.18-7.4-20131228a), and the rest of the system is built with musl, without a floating point unit (architecture `mips32el-nf`); Mesa softpipe takes the place of the graphics provider. The `meta-local/` layer here is the one from the DM800HD build, so the recipes of other manufacturers are missing from it; they stay in `v0.8.0-s3`. A comment in `meta-local/conf/machine/dm800.conf` (about DirectFB) is written in this copy without the name of another image; it is only a comment, the built image does not depend on it.

Building: the steps in `README.md`, with `make MACHINEBUILD=dm800 DISTRO=hdsatelit init` instead of `MACHINEBUILD=viper4kv20`, then `bitbake hdsatelit-image` (the stick variant, `HDS_VARIANTA=usb`). The manufacturer's recipes (the binary kernel, the DVB drivers) require the manufacturer's OE-Alliance layer in `bblayers.conf`; the manufacturer's closed files are taken from the manufacturer's servers, as when building any image for this receiver.

It is an alpha image, not yet proven on a real DM800HD. The patches for enigma2 on musl have been proven on the Galaxy Innovations S 8120, which uses the same library: there the image boots to the main menu. The installation path (the small boot from rescue mode, then the stick) is the same as for the Dreambox DM800SE image and has not yet been proven on the receiver.
