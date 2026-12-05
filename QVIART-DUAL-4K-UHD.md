# HD Satelit 0.8.0 alfa pentru Qviart DUAL 4K UHD

Această etichetă (`v0.8.0-dual`) este sursa primei imagini alfa HD Satelit 0.8.0 pentru receptorul Qviart DUAL 4K UHD (mașina
`dagsmv200`, numele imaginii `dual`, HiSilicon Hi3798MV200). Imaginea construită este arhiva `hdsatelit-0.8.0-dual-20261205_mmc.zip`, cu
sha256 `c352917ebee990c9ef25c2493d52f58b154acda5a6f65caf848c557479e786ca`; arhiva și pașii de instalare sunt pe pagina receptorului: https://stb.hdsatelit.com/en/receptoare/qviart-dual-4k-uhd/

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `a2aafe0517e63dea8861df2767f2692a277fd426`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea
  `36705cbb4117ebb02e9e4099389ff1173325d862` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/` și
`README.md`, după cum arată diferența dintre cele două etichete. Pentru DUAL 4K UHD, stratul are profilul gărzii de model
(`recipes-local/images/hdsatelit-modele/dual`) și catalogul fișierelor producătorului (`files/hds-vendor/dual.json`). Stratul
`meta-local/` de aici e cel al construcției DUAL 4K UHD, deci lipsesc din el rețetele altor producători; ele rămân în `v0.8.0-s3`.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=dual DISTRO=hdsatelit init` în locul lui `MACHINEBUILD=viper4kv20`,
apoi `bitbake hdsatelit-image`. Dosarul de construire e atunci `builds/hdsatelit/release/dagsmv200`. Rețetele producătorului
(`dags-*`, cu nucleul lor) cer stratul OE-Alliance al lui în `bblayers.conf`; fișierele închise ale producătorului
(drivere) se iau de pe serverele lui, ca la construirea oricărei imagini pentru acest receptor.

Este o imagine alfa: e verificată pe calculator (pornirea interfeței pe calculator și în QEMU, fișierele plăcii), nu încă pe un
Qviart DUAL 4K UHD adevărat; părțile receptorului se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the Qviart DUAL 4K UHD

This tag (`v0.8.0-dual`) is the source of the first HD Satelit 0.8.0 alpha image for the Qviart DUAL 4K UHD receiver (machine
`dagsmv200`, image name `dual`, HiSilicon Hi3798MV200). The built image is the archive `hdsatelit-0.8.0-dual-20261205_mmc.zip`, sha256
`c352917ebee990c9ef25c2493d52f58b154acda5a6f65caf848c557479e786ca`; the archive and the installation steps are on the receiver page: https://stb.hdsatelit.com/en/receptoare/qviart-dual-4k-uhd/

The image is built from:

- `enigma2/`: the interface code at commit `a2aafe0517e63dea8861df2767f2692a277fd426`;
- `meta-local/`: the build layer exactly as used for this receiver, made from commit
  `36705cbb4117ebb02e9e4099389ff1173325d862` of our tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s3` tag (the source of the fifth 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and `README.md`
change, as the difference between the two tags shows. For the DUAL 4K UHD the layer has the model guard profile
(`recipes-local/images/hdsatelit-modele/dual`) and the catalog of the manufacturer files (`files/hds-vendor/dual.json`). The
`meta-local/` layer here is the one of the DUAL 4K UHD build, so the recipes of other manufacturers are not in it; they stay in
`v0.8.0-s3`.

Building: the steps in `README.md`, with `make MACHINEBUILD=dual DISTRO=hdsatelit init` instead of `MACHINEBUILD=viper4kv20`,
then `bitbake hdsatelit-image`. The build folder is then `builds/hdsatelit/release/dagsmv200`. The manufacturer recipes
(`dags-*`, with their kernel) need its OE-Alliance layer in `bblayers.conf`; the manufacturer's closed files
(drivers) are fetched from its servers, as when building any image for this receiver.

This is an alpha image: it is checked on a computer (the interface start on a PC and in QEMU, the board files), not yet on a real
Qviart DUAL 4K UHD; the receiver parts are proven by testers.
