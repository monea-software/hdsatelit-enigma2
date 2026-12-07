# HD Satelit 0.8.0 alfa pentru Vu+ Solo

Această etichetă (`v0.8.0-vusolo`) este sursa primei imagini alfa HD Satelit 0.8.0 pentru receptorul Vu+ Solo (prima versiune a
modelului, nu Solo², Solo SE sau Solo 4K; mașina și numele imaginii `vusolo`, Broadcom BCM7325, memorie NAND de 128 MB, nucleul
Linux 3.9.6). Imaginea are două arhive; amândouă și pașii de instalare sunt pe pagina receptorului:
https://stb.hdsatelit.com/en/receptoare/vu-solo/

- `hdsatelit-0.8.0-vusolo-20261207_vuplus.zip`, sha256 `70aba41f53d5d808f443b92cecf355eaa1906d82d38592ec40bdde152645363d`:
  sistemul întreg rulează de pe un stick USB. În memoria internă se scrie numai pornirea mică (`vuplus/solo`, scrisă de
  încărcătorul receptorului), care la prima pornire face pe stick fișierul sistemului și fișierul de memorie, apoi pornește
  sistemul de pe el (`hdsatelit-vusolo/rootfs.tar.bz2`).
- `hdsatelit-0.8.0-vusolo-20261207.zip`, sha256 `34d73de44f06c1329591257535a47ee3f20873c133a6e6a3cc2bdb02bcdf543a`: tot
  sistemul în memoria internă (`vuplus/solo`), o imagine micșorată ca să încapă în cei 116 MB ai partiției (fără filme, IPTV și
  DVD, fără Bluetooth, Wi-Fi și tunere USB, fără VPN; în imagine sunt limbile română și engleză).

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `ac4e51de363c5e3de01d88143b7cc87426446c01` (ambele arhive);
- `meta-local/`: stratul de construire așa cum a fost folosit pentru arhiva de pe stick (`HDS_VARIANTA=usb`), făcut din comiterea
  `d1609ebf35ba56d6a15a8504319be6acdde29e7e` a uneltelor noastre. Arhiva pentru memoria internă e construită din comiterea
  `52164d6ae90a4d1ff0452c5e8c8e3a6a1a7dc67f`, părintele ei: cele două diferă numai prin
  `recipes-local/images/hdsatelit-pornire-stick-image.bb` și `recipes-vusolo/images/hdsatelit-pornire-stick-image.bbappend`
  (pornirea mică), pe care arhiva pentru memoria internă nu le folosește;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/` și
`README.md`, după cum arată diferența dintre cele două etichete. Pentru Vu+ Solo, stratul are profilul gărzii de model
(`recipes-local/images/hdsatelit-modele/vusolo`), pornirea mică (`hdsatelit-pornire-stick`, `recipes-vusolo`) și lista
micșorării pentru memoria internă (`files/hds-nand-mica-vusolo.txt`). Stratul `meta-local/` de aici e cel al construcției
Vu+ Solo, deci lipsesc din el rețetele altor producători; ele rămân în `v0.8.0-s3`.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=vusolo DISTRO=hdsatelit init` în locul lui `MACHINEBUILD=viper4kv20`,
apoi `bitbake hdsatelit-image` (pentru arhiva de pe stick, cu `HDS_VARIANTA=usb` și apoi `bitbake hdsatelit-pornire-stick-image`).
Rețetele producătorului (`vuplus-*`, nucleul `linux-vuplus`) cer stratul OE-Alliance al lui în `bblayers.conf`; fișierele închise
ale producătorului (drivere) se iau de pe serverele lui, ca la construirea oricărei imagini pentru acest receptor.

Este o imagine alfa: e verificată pe calculator (pornirea interfeței pe calculator și în QEMU, fișierele plăcii), nu încă pe un
Vu+ Solo adevărat; părțile receptorului se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the Vu+ Solo

This tag (`v0.8.0-vusolo`) is the source of the first HD Satelit 0.8.0 alpha image for the Vu+ Solo receiver (the first version of
the model, not the Solo², Solo SE or Solo 4K; machine and image name `vusolo`, Broadcom BCM7325, 128 MB NAND memory, Linux
kernel 3.9.6). The image has two archives; both and the installation steps are on the receiver page:
https://stb.hdsatelit.com/en/receptoare/vu-solo/

- `hdsatelit-0.8.0-vusolo-20261207_vuplus.zip`, sha256 `70aba41f53d5d808f443b92cecf355eaa1906d82d38592ec40bdde152645363d`:
  the full system runs from a USB stick. Only the small starter (`vuplus/solo`, written by the receiver's loader) goes to the
  internal memory; at the first start it creates the system file and the memory file on the stick, then starts the system from
  it (`hdsatelit-vusolo/rootfs.tar.bz2`).
- `hdsatelit-0.8.0-vusolo-20261207.zip`, sha256 `34d73de44f06c1329591257535a47ee3f20873c133a6e6a3cc2bdb02bcdf543a`: the whole
  system in the internal memory (`vuplus/solo`), a reduced image so that it fits in the 116 MB partition (no films, IPTV or DVD,
  no Bluetooth, Wi-Fi or USB tuners, no VPN; Romanian and English are in the image).

The image is built from:

- `enigma2/`: the interface code at commit `ac4e51de363c5e3de01d88143b7cc87426446c01` (both archives);
- `meta-local/`: the build layer exactly as used for the USB stick archive (`HDS_VARIANTA=usb`), made from commit
  `d1609ebf35ba56d6a15a8504319be6acdde29e7e` of our tools. The internal memory archive is built from commit
  `52164d6ae90a4d1ff0452c5e8c8e3a6a1a7dc67f`, its parent: the two differ only in
  `recipes-local/images/hdsatelit-pornire-stick-image.bb` and `recipes-vusolo/images/hdsatelit-pornire-stick-image.bbappend`
  (the small starter), which the internal memory archive does not use;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s3` tag (the source of the fifth 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and `README.md`
change, as the difference between the two tags shows. For the Vu+ Solo the layer has the model guard profile
(`recipes-local/images/hdsatelit-modele/vusolo`), the small starter (`hdsatelit-pornire-stick`, `recipes-vusolo`) and the
reduction list for the internal memory (`files/hds-nand-mica-vusolo.txt`). The `meta-local/` layer here is the one of the Vu+ Solo
build, so the recipes of other manufacturers are not in it; they stay in `v0.8.0-s3`.

Building: the steps in `README.md`, with `make MACHINEBUILD=vusolo DISTRO=hdsatelit init` instead of `MACHINEBUILD=viper4kv20`,
then `bitbake hdsatelit-image` (for the USB stick archive, with `HDS_VARIANTA=usb` and then `bitbake hdsatelit-pornire-stick-image`).
The manufacturer recipes (`vuplus-*`, the `linux-vuplus` kernel) need its OE-Alliance layer in `bblayers.conf`; the manufacturer's
closed files (drivers) are fetched from its servers, as when building any image for this receiver.

This is an alpha image: it is checked on a computer (the interface start on a PC and in QEMU, the board files), not yet on a real
Vu+ Solo; the receiver parts are proven by testers.
