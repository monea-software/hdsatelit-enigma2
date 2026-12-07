# HD Satelit 0.8.0 alfa pentru Dreambox DM800SE V2

Această etichetă (`v0.8.0-dm800sev2`) este sursa primei imagini alfa HD Satelit 0.8.0 pentru receptorul Dreambox DM800SE V2
(mașina și numele imaginii `dm800sev2`, Broadcom BCM7405, memorie NAND de 1 GB, nucleul Linux 3.2). Imaginea construită este
arhiva `hdsatelit-0.8.0-dm800sev2-20261206_web.zip`, cu sha256
`5625d578d7804c8a70c17195a965f4066ab82dd295a896b914d5edf30730404f`; arhiva și pașii de instalare sunt pe pagina receptorului:
https://stb.hdsatelit.com/en/receptoare/dreambox-dm800sev2/

Arhiva are fișierul `hdsatelit-0.8.0-dm800sev2-20261206.nfi`, care se scrie din modul de salvare Dreambox (pagina web a
încărcătorului) și pune tot sistemul în memoria internă: nucleul în partiția boot, sistemul într-un volum UBI în partiția root.

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `37e3797fb1857a33a333cf55d9688518435c3849`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea
  `94b96599271a4a7078fe926a5ab5c42569c37cac` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/` și
`README.md`, după cum arată diferența dintre cele două etichete. Pentru DM800SE V2, stratul are profilul gărzii de model
(`recipes-local/images/hdsatelit-modele/dm800sev2`, care refuză prima versiune DM800SE) și rețetele plăcii (`recipes-dm800sev2/`:
imaginea NFI, Mesa pentru navigator, pachetele plăcii). Stratul `meta-local/` de aici e cel al construcției DM800SE V2, deci
lipsesc din el rețetele altor producători; ele rămân în `v0.8.0-s3`.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=dm800sev2 DISTRO=hdsatelit init` în locul lui
`MACHINEBUILD=viper4kv20`, apoi `bitbake hdsatelit-image`. Rețetele producătorului (driverele `dreambox-dvb-modules-dm800sev2`,
`dreambox-secondstage-dm800sev2`, `tpmd`, `wdog`, nucleul `linux-dreambox` 3.2) cer stratul OE-Alliance al lui în
`bblayers.conf`; fișierele închise ale producătorului (drivere) se iau de pe serverele lui, ca la construirea oricărei imagini
pentru acest receptor.

Este o imagine alfa: e verificată pe calculator (pornirea interfeței pe calculator și în QEMU, fișierele plăcii, fișierul NFI),
nu încă pe un Dreambox DM800SE V2 adevărat; părțile receptorului se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the Dreambox DM800SE V2

This tag (`v0.8.0-dm800sev2`) is the source of the first HD Satelit 0.8.0 alpha image for the Dreambox DM800SE V2 receiver
(machine and image name `dm800sev2`, Broadcom BCM7405, 1 GB NAND memory, Linux kernel 3.2). The built image is the archive
`hdsatelit-0.8.0-dm800sev2-20261206_web.zip`, sha256 `5625d578d7804c8a70c17195a965f4066ab82dd295a896b914d5edf30730404f`; the
archive and the installation steps are on the receiver page: https://stb.hdsatelit.com/en/receptoare/dreambox-dm800sev2/

The archive has the file `hdsatelit-0.8.0-dm800sev2-20261206.nfi`, which is written from the Dreambox rescue mode (the boot
loader's web page) and puts the whole system in the internal memory: the kernel in the boot partition, the system in a UBI volume
in the root partition.

The image is built from:

- `enigma2/`: the interface code at commit `37e3797fb1857a33a333cf55d9688518435c3849`;
- `meta-local/`: the build layer exactly as used for this receiver, made from commit
  `94b96599271a4a7078fe926a5ab5c42569c37cac` of our tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s3` tag (the source of the fifth 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and `README.md`
change, as the difference between the two tags shows. For the DM800SE V2 the layer has the model guard profile
(`recipes-local/images/hdsatelit-modele/dm800sev2`, which refuses the first DM800SE version) and the board recipes
(`recipes-dm800sev2/`: the NFI image, Mesa for the browser, the board packages). The `meta-local/` layer here is the one of the
DM800SE V2 build, so the recipes of other manufacturers are not in it; they stay in `v0.8.0-s3`.

Building: the steps in `README.md`, with `make MACHINEBUILD=dm800sev2 DISTRO=hdsatelit init` instead of
`MACHINEBUILD=viper4kv20`, then `bitbake hdsatelit-image`. The manufacturer recipes (the `dreambox-dvb-modules-dm800sev2` drivers,
`dreambox-secondstage-dm800sev2`, `tpmd`, `wdog`, the `linux-dreambox` 3.2 kernel) need its OE-Alliance layer in `bblayers.conf`;
the manufacturer's closed files (drivers) are fetched from its servers, as when building any image for this receiver.

This is an alpha image: it is checked on a computer (the interface start on a PC and in QEMU, the board files, the NFI file), not
yet on a real Dreambox DM800SE V2; the receiver parts are proven by testers.
