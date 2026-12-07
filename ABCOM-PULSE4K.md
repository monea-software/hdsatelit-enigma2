# HD Satelit 0.8.0 alfa pentru AB-COM PULSe 4K și PULSe 4K MINI

Această etichetă (`v0.8.0-pulse4k-pulse4kmini`) este sursa primelor imagini alfa HD Satelit 0.8.0 pentru receptoarele AB-COM PULSe 4K
și PULSe 4K MINI (mașinile și numele imaginilor `pulse4k` și `pulse4kmini`, HiSilicon Hi3798MV200, nucleul Linux 4.4.35). Arhivele
construite și pașii de instalare sunt pe paginile receptoarelor:

- `hdsatelit-0.8.0-pulse4k-20261207_mmc.zip`, sha256 `fd8227d68f0269ae0227d48775f9284da2ee93e1f4434635b5f9ad70e4364e49`:
  https://stb.hdsatelit.com/en/receptoare/ab-com-pulse-4k/
- `hdsatelit-0.8.0-pulse4kmini-20261207_mmc.zip`, sha256 `611a1f84077154251b11a6e637114a55c85adb0ebf35be9d0bb04c24bbca9d76`:
  https://stb.hdsatelit.com/en/receptoare/ab-com-pulse-4k-mini/

Fiecare arhivă are în dosarul mașinii `uImage`, `rootfs.tar.bz2`, `imageversion` și marcajul `hdsatelit-model`, plus
`unforce_<mașina>.txt` pentru meniul de recuperare; se scrie într-un loc de pornire (linuxkernel1-4).

Ambele imagini sunt făcute din aceeași sursă:

- `enigma2/`: codul interfeței la comiterea `e9be9f56881fbfff61d28c872125deb3f3930aa4` (calea de redare HiSilicon);
- `meta-local/`: stratul de construire așa cum a fost folosit pentru PULSe 4K, făcut din comiterea
  `0d24f9d13daa7a6560a46c5e73019418cadc8ed2` a uneltelor noastre; stratul construit pentru PULSe 4K MINI e identic (diferă numai
  fișierul `SURSA-60.txt`, cu ora construcției);
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/` și
`README.md`, după cum arată diferența dintre cele două etichete. Pentru PULSe, stratul are profilurile gărzii de model
(`recipes-local/images/hdsatelit-modele/pulse4k`, `pulse4kmini`), calea de redare HiSilicon și bibliotecile producătorului
`abcom-libs-3798mv200` cu stiva bibliotecii `libcrypto.so.1.0.0` reparată pentru sistemul imaginii. Stratul `meta-local/` de aici e cel
al construcției PULSe, deci lipsesc din el rețetele altor producători; ele rămân în `v0.8.0-s3`.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=pulse4k DISTRO=hdsatelit init` (sau `MACHINEBUILD=pulse4kmini`) în locul
lui `MACHINEBUILD=viper4kv20`, apoi `bitbake hdsatelit-image`. Rețetele producătorului cer stratul OE-Alliance al lui în
`bblayers.conf`; fișierele închise ale producătorului (drivere, biblioteci) se iau de pe serverele lui, ca la construirea oricărei
imagini pentru aceste receptoare.

Este o imagine alfa: e verificată pe calculator (pornirea interfeței pe calculator și în QEMU, fișierele plăcii), nu încă pe un
PULSe adevărat; părțile receptorului se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the AB-COM PULSe 4K and PULSe 4K MINI

This tag (`v0.8.0-pulse4k-pulse4kmini`) is the source of the first HD Satelit 0.8.0 alpha images for the AB-COM PULSe 4K and PULSe 4K
MINI receivers (machines and image names `pulse4k` and `pulse4kmini`, HiSilicon Hi3798MV200, Linux kernel 4.4.35). The built archives
and the installation steps are on the receiver pages:

- `hdsatelit-0.8.0-pulse4k-20261207_mmc.zip`, sha256 `fd8227d68f0269ae0227d48775f9284da2ee93e1f4434635b5f9ad70e4364e49`:
  https://stb.hdsatelit.com/en/receptoare/ab-com-pulse-4k/
- `hdsatelit-0.8.0-pulse4kmini-20261207_mmc.zip`, sha256 `611a1f84077154251b11a6e637114a55c85adb0ebf35be9d0bb04c24bbca9d76`:
  https://stb.hdsatelit.com/en/receptoare/ab-com-pulse-4k-mini/

Each archive has in the machine folder `uImage`, `rootfs.tar.bz2`, `imageversion` and the `hdsatelit-model` marker, plus
`unforce_<machine>.txt` for the recovery menu; it is written into a boot slot (linuxkernel1-4).

Both images are built from the same source:

- `enigma2/`: the interface code at commit `e9be9f56881fbfff61d28c872125deb3f3930aa4` (the HiSilicon playback path);
- `meta-local/`: the build layer exactly as used for the PULSe 4K, made from commit `0d24f9d13daa7a6560a46c5e73019418cadc8ed2` of our
  tools; the layer built for the PULSe 4K MINI is identical (only the `SURSA-60.txt` file, with the build time, differs);
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s3` tag (the source of the fifth 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and `README.md`
change, as the difference between the two tags shows. For the PULSe the layer has the model guard profiles
(`recipes-local/images/hdsatelit-modele/pulse4k`, `pulse4kmini`), the HiSilicon playback path and the manufacturer libraries
`abcom-libs-3798mv200` with the stack of `libcrypto.so.1.0.0` fixed for the image system. The `meta-local/` layer here is the one of
the PULSe build, so the recipes of other manufacturers are not in it; they stay in `v0.8.0-s3`.

Building: the steps in `README.md`, with `make MACHINEBUILD=pulse4k DISTRO=hdsatelit init` (or `MACHINEBUILD=pulse4kmini`) instead of
`MACHINEBUILD=viper4kv20`, then `bitbake hdsatelit-image`. The manufacturer recipes need its OE-Alliance layer in `bblayers.conf`; the
manufacturer's closed files (drivers, libraries) are fetched from its servers, as when building any image for these receivers.

This is an alpha image: it is checked on a computer (the interface start on a PC and in QEMU, the board files), not yet on a real
PULSe; the receiver parts are proven by testers.
