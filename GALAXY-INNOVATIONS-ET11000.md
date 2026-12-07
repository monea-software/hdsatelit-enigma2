# HD Satelit 0.8.0 alfa pentru Galaxy Innovations ET11000

Această etichetă (`v0.8.0-gi11000`) este sursa primei imagini alfa HD Satelit 0.8.0 pentru receptorul Galaxy Innovations ET11000
(mașina `et1x000`, numele imaginii `MACHINEBUILD=gi11000`, Broadcom BCM7251S, memorie eMMC, nucleul Linux 4.1.37). Imaginea construită
este arhiva `hdsatelit-0.8.0-gi11000-20261207_usb.zip`, cu sha256 `3479a6c17425defffa209f6a7d26e27ca74ea11b22933effab64bed3c978a54c`;
arhiva și pașii de instalare sunt pe pagina receptorului: https://stb.hdsatelit.com/en/receptoare/galaxy-innovations-et11000/

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `07130458cf7f26a51586c4a4065ba13af98f577b`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea
  `cb0dcdd2896fb640f6c7c5ae5ddd4dda0ed0000d` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/` și
`README.md`, după cum arată diferența dintre cele două etichete. Pentru ET11000, stratul are profilul gărzii de model
(`recipes-local/images/hdsatelit-modele/gi11000`) și setările mașinii `et1x000` (arhiva `_usb.zip` cu dosarul `et1x000`, WireGuard din
afara nucleului 4.1.37). Stratul `meta-local/` de aici e cel al construcției ET11000, deci lipsesc din el rețetele altor producători;
ele rămân în `v0.8.0-s3`.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=gi11000 DISTRO=hdsatelit init` în locul lui `MACHINEBUILD=viper4kv20`, apoi
`bitbake hdsatelit-image`. Rețetele producătorului (`et-*`, nucleul `linux-etxx00`) cer stratul OE-Alliance al lui în `bblayers.conf`;
fișierele închise ale producătorului (drivere) se iau de pe serverele lui, ca la construirea oricărei imagini pentru acest receptor.

Este o imagine alfa: e verificată pe calculator (pornirea interfeței pe calculator și în QEMU, fișierele plăcii), nu încă pe un
ET11000 adevărat; părțile receptorului se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the Galaxy Innovations ET11000

This tag (`v0.8.0-gi11000`) is the source of the first HD Satelit 0.8.0 alpha image for the Galaxy Innovations ET11000 receiver
(machine `et1x000`, image name `MACHINEBUILD=gi11000`, Broadcom BCM7251S, eMMC memory, Linux kernel 4.1.37). The built image is the
archive `hdsatelit-0.8.0-gi11000-20261207_usb.zip`, sha256 `3479a6c17425defffa209f6a7d26e27ca74ea11b22933effab64bed3c978a54c`; the
archive and the installation steps are on the receiver page: https://stb.hdsatelit.com/en/receptoare/galaxy-innovations-et11000/

The image is built from:

- `enigma2/`: the interface code at commit `07130458cf7f26a51586c4a4065ba13af98f577b`;
- `meta-local/`: the build layer exactly as used for this receiver, made from commit `cb0dcdd2896fb640f6c7c5ae5ddd4dda0ed0000d` of our
  tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s3` tag (the source of the fifth 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and `README.md`
change, as the difference between the two tags shows. For the ET11000 the layer has the model guard profile
(`recipes-local/images/hdsatelit-modele/gi11000`) and the `et1x000` machine settings (the `_usb.zip` archive with the `et1x000` folder,
WireGuard outside the 4.1.37 kernel). The `meta-local/` layer here is the one of the ET11000 build, so the recipes of other
manufacturers are not in it; they stay in `v0.8.0-s3`.

Building: the steps in `README.md`, with `make MACHINEBUILD=gi11000 DISTRO=hdsatelit init` instead of `MACHINEBUILD=viper4kv20`, then
`bitbake hdsatelit-image`. The manufacturer recipes (`et-*`, the `linux-etxx00` kernel) need its OE-Alliance layer in `bblayers.conf`;
the manufacturer's closed files (drivers) are fetched from its servers, as when building any image for this receiver.

This is an alpha image: it is checked on a computer (the interface start on a PC and in QEMU, the board files), not yet on a real
ET11000; the receiver parts are proven by testers.
