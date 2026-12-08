# HD Satelit 0.8.0 alfa pentru Dreambox DM520

Această etichetă (`v0.8.0-dm520`) este sursa primei imagini alfa HD Satelit 0.8.0 pentru receptorul Dreambox DM520 (mașina și numele
imaginii `dm520`, Broadcom BCM73625, MIPS, memorie NAND, nucleul Linux 3.4). Imaginea construită este arhiva
`hdsatelit-0.8.0-dm520-20261208_flash.zip` (publicată pe site ca `hdsatelit-0.8.0-dm520-20261208.zip`), cu sha256
`fe1ef1ba1c190023d4285f1ebb0343ad756ee4677cb3033d50c3dfe9eb6d7860`; arhiva și lămuririle de instalare sunt pe pagina receptorului:
https://stb.hdsatelit.com/en/receptoare/dreambox-dm520/

Arhiva are în dosarul `dm520/` fișierele `kernel.bin`, `rootfs.bin` (imaginea UBI a sistemului), `imageversion` și marcajul
`hdsatelit-model`; este forma „Flash Online Image” a mașinii `dm520` din OE-Alliance.

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `9a3ff4d033bd37dd5d428d673c805d71d9081e82`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea
  `cdf0a7358fd7cf14dafbe594863cda804d4d6d07` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/` și
`README.md`, după cum arată diferența dintre cele două etichete. Pentru DM520, stratul are profilul gărzii de model
(`recipes-local/images/hdsatelit-modele/dm520`), limitele memoriei NAND (nucleul în `mtd2`, sistemul UBI în `mtd0`) și catalogul
fișierelor închise ale producătorului. Stratul `meta-local/` de aici e cel al construcției DM520, deci lipsesc din el rețetele
altor producători; ele rămân în `v0.8.0-s3`.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=dm520 DISTRO=hdsatelit init` în locul lui `MACHINEBUILD=viper4kv20`, apoi
`bitbake hdsatelit-image`. Rețetele producătorului (nucleul `linux-dreambox`, driverele DVB) cer stratul OE-Alliance al lui în
`bblayers.conf`; fișierele închise ale producătorului (drivere, secondstage, `libvc5dream`) se iau de pe serverele lui, ca la
construirea oricărei imagini pentru acest receptor.

Este o imagine alfa: e verificată pe calculator (pornirea interfeței pe calculator și în QEMU, fișierele plăcii), nu încă pe un
DM520 adevărat; părțile receptorului se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the Dreambox DM520

This tag (`v0.8.0-dm520`) is the source of the first HD Satelit 0.8.0 alpha image for the Dreambox DM520 receiver (machine and image
name `dm520`, Broadcom BCM73625, MIPS, NAND memory, Linux kernel 3.4). The built image is the archive
`hdsatelit-0.8.0-dm520-20261208_flash.zip` (published on the site as `hdsatelit-0.8.0-dm520-20261208.zip`), sha256
`fe1ef1ba1c190023d4285f1ebb0343ad756ee4677cb3033d50c3dfe9eb6d7860`; the archive and the installation notes are on the receiver page:
https://stb.hdsatelit.com/en/receptoare/dreambox-dm520/

The archive has, in the `dm520/` folder, the files `kernel.bin`, `rootfs.bin` (the UBI image of the system), `imageversion` and the
`hdsatelit-model` mark; it is the "Flash Online Image" form of the OE-Alliance `dm520` machine.

The image is built from:

- `enigma2/`: the interface code at commit `9a3ff4d033bd37dd5d428d673c805d71d9081e82`;
- `meta-local/`: the build layer exactly as used for this receiver, made from commit `cdf0a7358fd7cf14dafbe594863cda804d4d6d07` of our
  tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s3` tag (the source of the fifth 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and `README.md`
change, as the difference between the two tags shows. For the DM520 the layer has the model guard profile
(`recipes-local/images/hdsatelit-modele/dm520`), the NAND memory limits (kernel in `mtd2`, UBI system in `mtd0`) and the catalogue of
the manufacturer's closed files. The `meta-local/` layer here is the one of the DM520 build, so the recipes of other manufacturers are
not in it; they stay in `v0.8.0-s3`.

Building: the steps in `README.md`, with `make MACHINEBUILD=dm520 DISTRO=hdsatelit init` instead of `MACHINEBUILD=viper4kv20`, then
`bitbake hdsatelit-image`. The manufacturer recipes (the `linux-dreambox` kernel, the DVB drivers) need its OE-Alliance layer in
`bblayers.conf`; the manufacturer's closed files (drivers, secondstage, `libvc5dream`) are fetched from its servers, as when building
any image for this receiver.

This is an alpha image: it is checked on a computer (the interface start on a PC and in QEMU, the board files), not yet on a real
DM520; the receiver parts are proven by testers.
