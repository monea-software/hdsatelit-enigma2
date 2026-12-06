# HD Satelit 0.8.0 alfa pentru Zgemma H9 TWIN SE și H9 COMBO SE

Această etichetă (`v0.8.0-zgemmah9twinse`) este sursa primei imagini alfa HD Satelit 0.8.0 pentru receptoarele Zgemma H9 TWIN SE
și H9 COMBO SE (aceeași placă: mașina `h9combose`, numele imaginii `zgemmah9twinse`, HiSilicon Hi3798MV200). Imaginea construită
este arhiva `hdsatelit-0.8.0-zgemmah9twinse-20261206_multi.zip`, cu sha256
`59f95d9fd5760ee6269517610d0d1b6b6c531072f46dde3fca607a62f9f2e0ef`; arhiva și pașii de instalare sunt pe pagina
receptorului: https://stb.hdsatelit.com/en/receptoare/zgemma-h9-twin-se/

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `dad40e19f43986fa2a034d76aeb8227b0dba72b1` (codul din eticheta `v0.8.0-s3`, plus
  calea HiSilicon a interfeței pentru familia Zgemma H9 și recunoașterea tipurilor de placă H9 în garda de model);
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea
  `0c53b1f11e8af67033135ee405133e16f7b1caae` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/` și
`README.md`, după cum arată diferența dintre cele două etichete. Pentru H9 TWIN SE, stratul are: profilul gărzii de model
(`recipes-local/images/hdsatelit-modele/zgemmah9twinse`), rețeta imaginii pentru mașina `h9combose`
(`recipes-local/images/hds-zgemma-h9combose.inc`), bibliotecile producătorului cu `libssl.so.1.0.0` și `libcrypto.so.1.0.0`
puse înapoi în `/usr/lib/hisilicon`, ca decodorul Dolby al plăcii să se poată încărca
(`recipes-local/airdigital-libs/airdigital-libs-3798mv200.bbappend`, pachetul `airdigital-libs-3798mv200` cu `.hds1`),
driverele tunerului USB Xbox One în imagine (`HDS_XBOX_MASINI`) și verificarea rădăcinii la construirea pe clasele multiboot
(`classes/hds-smoke.bbclass`). Stratul `meta-local/` de aici e cel al construcției H9 TWIN SE, deci lipsesc din el rețetele
altor producători; ele rămân în `v0.8.0-s3`. În profilul gărzii de model, un comentariu despre sursa valorilor e scurtat aici
(fără adresa unui forum); valorile profilului sunt exact cele din construcție.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=zgemmah9twinse DISTRO=hdsatelit init` în locul lui
`MACHINEBUILD=viper4kv20`, apoi `bitbake hdsatelit-image`. Dosarul de construire e atunci `builds/hdsatelit/release/h9combose`.
Rețetele producătorului (`airdigital-*`, nucleul `linux-airdigital`) cer stratul OE-Alliance al lui în `bblayers.conf`;
fișierele închise ale producătorului (drivere și biblioteci) se iau de pe serverele lui, ca la construirea oricărei imagini
pentru acest receptor.

Este o imagine alfa: e verificată pe calculator (pornirea interfeței pe calculator și în QEMU, fișierele plăcii), nu încă pe un
Zgemma H9 TWIN SE sau H9 COMBO SE adevărat; părțile receptorului se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the Zgemma H9 TWIN SE and H9 COMBO SE

This tag (`v0.8.0-zgemmah9twinse`) is the source of the first HD Satelit 0.8.0 alpha image for the Zgemma H9 TWIN SE and
H9 COMBO SE receivers (the same board: machine `h9combose`, image name `zgemmah9twinse`, HiSilicon Hi3798MV200). The built image
is the archive `hdsatelit-0.8.0-zgemmah9twinse-20261206_multi.zip`, sha256
`59f95d9fd5760ee6269517610d0d1b6b6c531072f46dde3fca607a62f9f2e0ef`; the archive and the installation steps are on the
receiver page: https://stb.hdsatelit.com/en/receptoare/zgemma-h9-twin-se/

The image is built from:

- `enigma2/`: the interface code at commit `dad40e19f43986fa2a034d76aeb8227b0dba72b1` (the code of the `v0.8.0-s3` tag, plus the
  HiSilicon path of the interface for the Zgemma H9 family and the H9 board types in the model guard);
- `meta-local/`: the build layer exactly as used for this receiver, made from commit
  `0c53b1f11e8af67033135ee405133e16f7b1caae` of our tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s3` tag (the source of the fifth 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and `README.md`
change, as the difference between the two tags shows. For the H9 TWIN SE the layer has: the model guard profile
(`recipes-local/images/hdsatelit-modele/zgemmah9twinse`), the image recipe for the `h9combose` machine
(`recipes-local/images/hds-zgemma-h9combose.inc`), the manufacturer libraries with `libssl.so.1.0.0` and `libcrypto.so.1.0.0`
put back in `/usr/lib/hisilicon`, so that the board's Dolby decoder can load
(`recipes-local/airdigital-libs/airdigital-libs-3798mv200.bbappend`, package `airdigital-libs-3798mv200` with `.hds1`), the
Xbox One USB tuner drivers in the image (`HDS_XBOX_MASINI`) and the root check at build time on the multiboot classes
(`classes/hds-smoke.bbclass`). The `meta-local/` layer here is the one of the H9 TWIN SE build, so the recipes of other
manufacturers are not in it; they stay in `v0.8.0-s3`. In the model guard profile, one comment about the source of the values is shortened
here (without the address of a forum); the profile values are exactly those of the build.

Building: the steps in `README.md`, with `make MACHINEBUILD=zgemmah9twinse DISTRO=hdsatelit init` instead of
`MACHINEBUILD=viper4kv20`, then `bitbake hdsatelit-image`. The build folder is then `builds/hdsatelit/release/h9combose`.
The manufacturer recipes (`airdigital-*`, the `linux-airdigital` kernel) need its OE-Alliance layer in `bblayers.conf`; the
manufacturer's closed files (drivers and libraries) are fetched from its servers, as when building any image for this receiver.

This is an alpha image: it is checked on a computer (the interface start on a PC and in QEMU, the board files), not yet on a
real Zgemma H9 TWIN SE or H9 COMBO SE; the receiver parts are proven by testers.
