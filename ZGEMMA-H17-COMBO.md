# HD Satelit 0.8.0 alfa pentru Zgemma H17 COMBO

Această etichetă (`v0.8.0-zgemmah17combo`) este sursa primei imagini alfa HD Satelit 0.8.0 pentru receptorul Zgemma H17 COMBO
(mașina `h17`, numele imaginii `zgemmah17combo`, Broadcom BCM7251S). Imaginea construită este arhiva
`hdsatelit-0.8.0-zgemmah17combo-20261205_multi.zip`, cu sha256
`6f2b066493e44c932370cdfda1b2b06384a7b619dbcaec29c219666375b6c4ab`; arhiva și pașii de instalare sunt pe pagina
receptorului: https://stb.hdsatelit.com/en/receptoare/zgemma-h17-combo/

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `94b15ae0fdc9f6ce13d89d2d9aa366c19f0d3b26` (același cod ca în eticheta `v0.8.0-s3`);
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea
  `aa3dc32c5a13cb387bc29d4e72ac051ddce99131` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `meta-local/`, `skin/` și `README.md`,
după cum arată diferența dintre cele două etichete. Pentru H17 COMBO, stratul are: profilul gărzii de model
(`recipes-local/images/hdsatelit-modele/zgemmah17combo`), sistemul de fișiere ext4 de 1 GiB al locului 1 din partiția userdata
și mărimea imaginii de recuperare pe măsura lui (`IMAGE_ROOTFS_SIZE:h17`, `EMMC_IMAGE_SIZE:h17`), driverele tunerului USB
Xbox One în imagine (`HDS_XBOX_MASINI`, `HDS_XBOX_TDA_MODUL`) și verificarea rădăcinii la construirea pe clasele multiboot
(`classes/hds-smoke.bbclass`). Stratul `meta-local/` de aici e cel al construcției H17 COMBO, deci lipsesc din el rețetele
altor producători; ele rămân în `v0.8.0-s3`.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=zgemmah17combo DISTRO=hdsatelit init` în locul lui
`MACHINEBUILD=viper4kv20`, apoi `bitbake hdsatelit-image`. Dosarul de construire e atunci `builds/hdsatelit/release/h17`.
Rețetele producătorului (`airdigital-*`, nucleul `linux-airdigital`) cer stratul OE-Alliance al lui în `bblayers.conf`;
fișierele închise ale producătorului (drivere) se iau de pe serverele lui, ca la construirea oricărei imagini pentru acest
receptor.

Este o imagine alfa: e verificată pe calculator (pornirea interfeței pe calculator și în QEMU, fișierele plăcii), nu încă pe un
Zgemma H17 COMBO adevărat; părțile receptorului se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the Zgemma H17 COMBO

This tag (`v0.8.0-zgemmah17combo`) is the source of the first HD Satelit 0.8.0 alpha image for the Zgemma H17 COMBO receiver
(machine `h17`, image name `zgemmah17combo`, Broadcom BCM7251S). The built image is the archive
`hdsatelit-0.8.0-zgemmah17combo-20261205_multi.zip`, sha256
`6f2b066493e44c932370cdfda1b2b06384a7b619dbcaec29c219666375b6c4ab`; the archive and the installation steps are on the
receiver page: https://stb.hdsatelit.com/en/receptoare/zgemma-h17-combo/

The image is built from:

- `enigma2/`: the interface code at commit `94b15ae0fdc9f6ce13d89d2d9aa366c19f0d3b26` (the same code as in the `v0.8.0-s3` tag);
- `meta-local/`: the build layer exactly as used for this receiver, made from commit
  `aa3dc32c5a13cb387bc29d4e72ac051ddce99131` of our tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s3` tag (the source of the fifth 0.8.0 update), `meta-local/`, `skin/` and `README.md` change, as
the difference between the two tags shows. For the H17 COMBO the layer has: the model guard profile
(`recipes-local/images/hdsatelit-modele/zgemmah17combo`), the 1 GiB ext4 file system of slot 1 in the userdata partition and
the recovery image size to match it (`IMAGE_ROOTFS_SIZE:h17`, `EMMC_IMAGE_SIZE:h17`), the Xbox One USB tuner drivers in the
image (`HDS_XBOX_MASINI`, `HDS_XBOX_TDA_MODUL`) and the root check at build time on the multiboot classes
(`classes/hds-smoke.bbclass`). The `meta-local/` layer here is the one of the H17 COMBO build, so the recipes of other
manufacturers are not in it; they stay in `v0.8.0-s3`.

Building: the steps in `README.md`, with `make MACHINEBUILD=zgemmah17combo DISTRO=hdsatelit init` instead of
`MACHINEBUILD=viper4kv20`, then `bitbake hdsatelit-image`. The build folder is then `builds/hdsatelit/release/h17`.
The manufacturer recipes (`airdigital-*`, the `linux-airdigital` kernel) need its OE-Alliance layer in `bblayers.conf`; the
manufacturer's closed files (drivers) are fetched from its servers, as when building any image for this receiver.

This is an alpha image: it is checked on a computer (the interface start on a PC and in QEMU, the board files), not yet on a
real Zgemma H17 COMBO; the receiver parts are proven by testers.
