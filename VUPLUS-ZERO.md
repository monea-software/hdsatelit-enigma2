# HD Satelit 0.8.0 alfa pentru Vu+ Zero

Această etichetă (`v0.8.0-vuzero`) este sursa primei imagini alfa HD Satelit 0.8.0 pentru receptorul Vu+ Zero (mașina și
numele imaginii `vuzero`, memorie NAND de 256 MB, nucleul Linux 3.13.5). Imaginea construită este arhiva
`hdsatelit-0.8.0-vuzero-20261206.zip`, cu sha256 `94e6f83a4797111a04b02a258be640dca6f07449a0515383032e4da86421876f`;
arhiva și pașii de instalare sunt pe pagina receptorului: https://stb.hdsatelit.com/en/receptoare/vu-zero/

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `5a25726b523eb0307bcbf89107c176728d2ecddd`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea
  `f58e942ca4b4b730b4080201e181f3dc169b01b6` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/` și
`README.md`, după cum arată diferența dintre cele două etichete. Pentru Zero, stratul are profilul gărzii de model
(`recipes-local/images/hdsatelit-modele/vuzero`) și imaginea pentru memoria mică (în imagine numai limbile română și engleză;
celelalte, navigatorul și recunoașterea textului stau în feed), cu paza mărimii sistemului. Stratul `meta-local/` de aici e cel al
construcției Zero, deci lipsesc din el rețetele altor producători; ele rămân în `v0.8.0-s3`.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=vuzero DISTRO=hdsatelit init` în locul lui `MACHINEBUILD=viper4kv20`,
apoi `bitbake hdsatelit-image`. Dosarul de construire e atunci `builds/hdsatelit/release/vuzero`. Rețetele producătorului
(`vuplus-*`, nucleul `linux-vuplus`) cer stratul OE-Alliance al lui în `bblayers.conf`; fișierele închise ale producătorului
(drivere) se iau de pe serverele lui, ca la construirea oricărei imagini pentru acest receptor.

Este o imagine alfa: e verificată pe calculator (pornirea interfeței pe calculator și în QEMU, fișierele plăcii), nu încă pe un
Vu+ Zero adevărat; părțile receptorului se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the Vu+ Zero

This tag (`v0.8.0-vuzero`) is the source of the first HD Satelit 0.8.0 alpha image for the Vu+ Zero receiver (machine and image
name `vuzero`, 256 MB NAND memory, Linux kernel 3.13.5). The built image is the archive `hdsatelit-0.8.0-vuzero-20261206.zip`,
sha256 `94e6f83a4797111a04b02a258be640dca6f07449a0515383032e4da86421876f`; the archive and the installation steps are on the
receiver page: https://stb.hdsatelit.com/en/receptoare/vu-zero/

The image is built from:

- `enigma2/`: the interface code at commit `5a25726b523eb0307bcbf89107c176728d2ecddd`;
- `meta-local/`: the build layer exactly as used for this receiver, made from commit
  `f58e942ca4b4b730b4080201e181f3dc169b01b6` of our tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s3` tag (the source of the fifth 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and `README.md`
change, as the difference between the two tags shows. For the Zero the layer has the model guard profile
(`recipes-local/images/hdsatelit-modele/vuzero`) and the small-memory image (only Romanian and English in the image; the other
languages, the browser and text recognition are in the feed), with the system size guard. The `meta-local/` layer here is the one
of the Zero build, so the recipes of other manufacturers are not in it; they stay in `v0.8.0-s3`.

Building: the steps in `README.md`, with `make MACHINEBUILD=vuzero DISTRO=hdsatelit init` instead of `MACHINEBUILD=viper4kv20`,
then `bitbake hdsatelit-image`. The build folder is then `builds/hdsatelit/release/vuzero`. The manufacturer recipes (`vuplus-*`,
the `linux-vuplus` kernel) need its OE-Alliance layer in `bblayers.conf`; the manufacturer's closed files (drivers) are fetched
from its servers, as when building any image for this receiver.

This is an alpha image: it is checked on a computer (the interface start on a PC and in QEMU, the board files), not yet on a real
Vu+ Zero; the receiver parts are proven by testers.
