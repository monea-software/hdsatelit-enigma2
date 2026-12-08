# HD Satelit 0.8.0 alfa pentru Galaxy Innovations S 8120

Această etichetă (`v0.8.0-gis8120`) este sursa primei imagini alfa HD Satelit 0.8.0 pentru receptorul Galaxy Innovations S 8120 (placa
Spark, mașina `spark`, `MACHINEBUILD=gis8120`, procesor STMicroelectronics STi7111, arhitectura SH4, memorie NAND, nucleul Linux 2.6.32.81 al
producătorului). Este prima noastră imagine pentru un receptor SH4. Imaginea construită este arhiva
`hdsatelit-0.8.0-gis8120-20261208_usb.zip` (publicată pe site ca `hdsatelit-0.8.0-gis8120-20261208.zip`), cu sha256
`3541209da20a8953b955afa66b2d22e7171237c8fe964b8b93b9cfbe52074545`; arhiva și lămuririle de instalare sunt pe pagina receptorului:
https://stb.hdsatelit.com/en/receptoare/galaxy-innovations-s-8120/

Arhiva are dosarul `enigma2/` cu `uImage` (nucleul), `e2jffs2.img` (sistemul, imagine JFFS2 pentru partiția Enigma2 de 119 MB),
`imageversion` și marcajul `hdsatelit-model`. Se scrie de pe un stick USB.

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `93e5cc43c4387e6aceade387f90f743d745d67f2`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea
  `60e938fa7b4eb880244e71303fc89b7b443ce05f` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/` și
`README.md`, după cum arată diferența dintre cele două etichete. Pentru S 8120, stratul are profilul gărzii de model
(`recipes-local/images/hdsatelit-modele/gis8120`), limitele memoriei NAND (nucleul în `mtd5`, sistemul în `mtd6`) și catalogul
fișierelor închise ale producătorului (nucleul binar, modulele, firmware-ul video și audio, luate din receptorul unui tester). Nucleul și
driverele rămân cele binare ale producătorului; tot restul sistemului este construit cu musl pentru SH4, fără Rust (pentru acest
procesor nu există), fără browser web și fără Kodi, ca să încapă în 104 MiB. Stratul `meta-local/` de aici e cel al construcției
S 8120, deci lipsesc din el rețetele altor producători; ele rămân în `v0.8.0-s3`. Două comentarii din
`meta-local/conf/machine/spark.conf` și din `meta-local/recipes-spark/gstreamer/gstreamer1.0-plugin-dvbmediasink.bbappend` sunt scrise în
această copie fără numele altor imagini; sunt numai comentarii, imaginea construită nu depinde de ele.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=gis8120 DISTRO=hdsatelit init` în locul lui `MACHINEBUILD=viper4kv20`, apoi
`bitbake hdsatelit-image`. Rețetele producătorului (driverele DVB, programele ST) cer stratul OE-Alliance al lui în `bblayers.conf`;
fișierele închise ale producătorului se iau de pe receptor, cu uneltele din `meta-local/`, ca la construirea oricărei imagini pentru
acest receptor.

Este o imagine alfa: e verificată pe calculator (pornirea interfeței pe calculator și în QEMU SH4, fișierele plăcii), nu încă pe un
S 8120 adevărat; părțile receptorului se dovedesc la testeri. Calea de scriere (stick USB, dosarul `enigma2/`) nu e dovedită încă pe
receptor.

# HD Satelit 0.8.0 alpha for the Galaxy Innovations S 8120

This tag (`v0.8.0-gis8120`) is the source of the first HD Satelit 0.8.0 alpha image for the Galaxy Innovations S 8120 receiver (Spark
board, machine `spark`, `MACHINEBUILD=gis8120`, STMicroelectronics STi7111 processor, SH4 architecture, NAND memory, the manufacturer's
Linux 2.6.32.81 kernel). It is our first image for an SH4 receiver. The built image is the archive
`hdsatelit-0.8.0-gis8120-20261208_usb.zip` (published on the site as `hdsatelit-0.8.0-gis8120-20261208.zip`), sha256
`3541209da20a8953b955afa66b2d22e7171237c8fe964b8b93b9cfbe52074545`; the archive and the installation notes are on the receiver page:
https://stb.hdsatelit.com/en/receptoare/galaxy-innovations-s-8120/

The archive has the `enigma2/` folder with `uImage` (the kernel), `e2jffs2.img` (the system, a JFFS2 image for the 119 MB Enigma2
partition), `imageversion` and the `hdsatelit-model` mark. It is written from a USB stick.

The image is built from:

- `enigma2/`: the interface code at commit `93e5cc43c4387e6aceade387f90f743d745d67f2`;
- `meta-local/`: the build layer exactly as used for this receiver, made from commit `60e938fa7b4eb880244e71303fc89b7b443ce05f` of our
  tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s3` tag (the source of the fifth 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and `README.md`
change, as the difference between the two tags shows. For the S 8120 the layer has the model guard profile
(`recipes-local/images/hdsatelit-modele/gis8120`), the NAND memory limits (kernel in `mtd5`, system in `mtd6`) and the catalogue of the
manufacturer's closed files (the binary kernel, the modules, the video and audio firmware, taken from a tester's receiver). The kernel
and the drivers stay the manufacturer's binary ones; the rest of the system is built with musl for SH4, without Rust (there is none for
this processor), without a web browser and without Kodi, so that it fits in 104 MiB. The `meta-local/` layer here is the one of the S 8120
build, so the recipes of other manufacturers are not in it; they stay in `v0.8.0-s3`. Two comments, in
`meta-local/conf/machine/spark.conf` and in `meta-local/recipes-spark/gstreamer/gstreamer1.0-plugin-dvbmediasink.bbappend`, are written in
this copy without the names of other images; they are only comments, the built image does not depend on them.

Building: the steps in `README.md`, with `make MACHINEBUILD=gis8120 DISTRO=hdsatelit init` instead of `MACHINEBUILD=viper4kv20`, then
`bitbake hdsatelit-image`. The manufacturer recipes (the DVB drivers, the ST programs) need its OE-Alliance layer in `bblayers.conf`; the
manufacturer's closed files are taken from the receiver, with the tools in `meta-local/`, as when building any image for this
receiver.

This is an alpha image: it is checked on a computer (the interface start on a PC and in SH4 QEMU, the board files), not yet on a real
S 8120; the receiver parts are proven by testers. The write path (USB stick, the `enigma2/` folder) is not proven on a receiver yet.
