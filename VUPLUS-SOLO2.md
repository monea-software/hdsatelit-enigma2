# HD Satelit 0.8.0 alfa pentru Vu+ Solo2

Această etichetă (`v0.8.0-vusolo2`) este sursa primei imagini alfa HD Satelit 0.8.0 pentru receptorul Vu+ Solo2 (mașina și
numele imaginii `vusolo2`, Broadcom BCM7356, memorie NAND de 256 MB). Imaginea construită este arhiva
`hdsatelit-0.8.0-vusolo2-20261205.zip`, cu sha256 `50b0ddd4c50f14bcf570ac4489df398e1c3b75598c8a08d6152ba42951c0e045`;
arhiva și pașii de instalare sunt pe pagina receptorului: https://stb.hdsatelit.com/en/receptoare/vu-solo2/

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `5a25726b523eb0307bcbf89107c176728d2ecddd`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea
  `f58e942ca4b4b730b4080201e181f3dc169b01b6` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/` și
`README.md`, după cum arată diferența dintre cele două etichete. Pentru Solo2, stratul are profilul gărzii de model
(`recipes-local/images/hdsatelit-modele/vusolo2`) și imaginea pentru memoria mică (în imagine numai limbile română și engleză;
celelalte, navigatorul și recunoașterea textului stau în feed), cu paza mărimii sistemului. Stratul `meta-local/` de aici e cel al
construcției Solo2, deci lipsesc din el rețetele altor producători; ele rămân în `v0.8.0-s3`.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=vusolo2 DISTRO=hdsatelit init` în locul lui `MACHINEBUILD=viper4kv20`,
apoi `bitbake hdsatelit-image`. Dosarul de construire e atunci `builds/hdsatelit/release/vusolo2`. Rețetele producătorului
(`vuplus-*`, nucleul `linux-vuplus`) cer stratul OE-Alliance al lui în `bblayers.conf`; fișierele închise ale producătorului
(drivere) se iau de pe serverele lui, ca la construirea oricărei imagini pentru acest receptor.

Este o imagine alfa: e verificată pe calculator (pornirea interfeței pe calculator și în QEMU, fișierele plăcii), nu încă pe un
Vu+ Solo2 adevărat; părțile receptorului se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the Vu+ Solo2

This tag (`v0.8.0-vusolo2`) is the source of the first HD Satelit 0.8.0 alpha image for the Vu+ Solo2 receiver (machine and
image name `vusolo2`, Broadcom BCM7356, 256 MB NAND memory). The built image is the archive
`hdsatelit-0.8.0-vusolo2-20261205.zip`, sha256 `50b0ddd4c50f14bcf570ac4489df398e1c3b75598c8a08d6152ba42951c0e045`;
the archive and the installation steps are on the receiver page: https://stb.hdsatelit.com/en/receptoare/vu-solo2/

The image is built from:

- `enigma2/`: the interface code at commit `5a25726b523eb0307bcbf89107c176728d2ecddd`;
- `meta-local/`: the build layer exactly as used for this receiver, made from commit
  `f58e942ca4b4b730b4080201e181f3dc169b01b6` of our tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s3` tag (the source of the fifth 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and `README.md`
change, as the difference between the two tags shows. For the Solo2 the layer has the model guard profile
(`recipes-local/images/hdsatelit-modele/vusolo2`) and the small-memory image (only Romanian and English in the image; the other
languages, the browser and text recognition are in the feed), with the system size guard. The `meta-local/` layer here is the one
of the Solo2 build, so the recipes of other manufacturers are not in it; they stay in `v0.8.0-s3`.

Building: the steps in `README.md`, with `make MACHINEBUILD=vusolo2 DISTRO=hdsatelit init` instead of `MACHINEBUILD=viper4kv20`,
then `bitbake hdsatelit-image`. The build folder is then `builds/hdsatelit/release/vusolo2`. The manufacturer recipes (`vuplus-*`,
the `linux-vuplus` kernel) need its OE-Alliance layer in `bblayers.conf`; the manufacturer's closed files (drivers) are fetched
from its servers, as when building any image for this receiver.

This is an alpha image: it is checked on a computer (the interface start on a PC and in QEMU, the board files), not yet on a real
Vu+ Solo2; the receiver parts are proven by testers.
