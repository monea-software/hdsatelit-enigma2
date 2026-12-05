# HD Satelit 0.8.0 alfa pentru GigaBlue UHD X3 4K

Această etichetă (`v0.8.0-gbx34k`) este sursa primei imagini alfa HD Satelit 0.8.0 pentru receptorul GigaBlue UHD X3 4K (mașina
`gb72604`, numele imaginii `gbx34k`, Broadcom 72604). Imaginea construită este arhiva `hdsatelit-0.8.0-gbx34k-20261205.zip`, cu
sha256 `cbc7ce7050869d166abfed3884f4ce4fb7a04d28b2a6c747967884310fa4b375`; arhiva și pașii de instalare sunt pe pagina receptorului: https://stb.hdsatelit.com/en/receptoare/gigablue-uhd-x3-4k/

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `8e90a1af124a527b2473d2776efd59fadbc8256e`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea
  `d6f72030a8c3562ed1a9d91f376c6ab9659c943a` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/` și
`README.md`, după cum arată diferența dintre cele două etichete. Pentru UHD X3 4K, stratul are profilul gărzii de model
(`recipes-local/images/hdsatelit-modele/gbx34k`) și catalogul fișierelor producătorului (`files/hds-vendor/gbx34k.json`). Stratul
`meta-local/` de aici e cel al construcției UHD X3 4K, deci lipsesc din el rețetele altor producători; ele rămân în `v0.8.0-s3`.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=gbx34k DISTRO=hdsatelit init` în locul lui `MACHINEBUILD=viper4kv20`,
apoi `bitbake hdsatelit-image`. Dosarul de construire e atunci `builds/hdsatelit/release/gb72604`. Rețetele producătorului
(`gigablue-*`, cu nucleul lor) cer stratul OE-Alliance al lui în `bblayers.conf`; fișierele închise ale producătorului
(drivere) se iau de pe serverele lui, ca la construirea oricărei imagini pentru acest receptor.

Este o imagine alfa: e verificată pe calculator (pornirea interfeței pe calculator și în QEMU, fișierele plăcii), nu încă pe un
GigaBlue UHD X3 4K adevărat; părțile receptorului se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the GigaBlue UHD X3 4K

This tag (`v0.8.0-gbx34k`) is the source of the first HD Satelit 0.8.0 alpha image for the GigaBlue UHD X3 4K receiver (machine
`gb72604`, image name `gbx34k`, Broadcom 72604). The built image is the archive `hdsatelit-0.8.0-gbx34k-20261205.zip`, sha256
`cbc7ce7050869d166abfed3884f4ce4fb7a04d28b2a6c747967884310fa4b375`; the archive and the installation steps are on the receiver page: https://stb.hdsatelit.com/en/receptoare/gigablue-uhd-x3-4k/

The image is built from:

- `enigma2/`: the interface code at commit `8e90a1af124a527b2473d2776efd59fadbc8256e`;
- `meta-local/`: the build layer exactly as used for this receiver, made from commit
  `d6f72030a8c3562ed1a9d91f376c6ab9659c943a` of our tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s3` tag (the source of the fifth 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and `README.md`
change, as the difference between the two tags shows. For the UHD X3 4K the layer has the model guard profile
(`recipes-local/images/hdsatelit-modele/gbx34k`) and the catalog of the manufacturer files (`files/hds-vendor/gbx34k.json`). The
`meta-local/` layer here is the one of the UHD X3 4K build, so the recipes of other manufacturers are not in it; they stay in
`v0.8.0-s3`.

Building: the steps in `README.md`, with `make MACHINEBUILD=gbx34k DISTRO=hdsatelit init` instead of `MACHINEBUILD=viper4kv20`,
then `bitbake hdsatelit-image`. The build folder is then `builds/hdsatelit/release/gb72604`. The manufacturer recipes
(`gigablue-*`, with their kernel) need its OE-Alliance layer in `bblayers.conf`; the manufacturer's closed files
(drivers) are fetched from its servers, as when building any image for this receiver.

This is an alpha image: it is checked on a computer (the interface start on a PC and in QEMU, the board files), not yet on a real
GigaBlue UHD X3 4K; the receiver parts are proven by testers.
