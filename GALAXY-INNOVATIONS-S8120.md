# HD Satelit 0.8.0 alfa pentru Galaxy Innovations S 8120 (a doua alfa)

Această etichetă (`v0.8.0-gis8120-2`) este sursa celei de-a doua imagini alfa HD Satelit 0.8.0 pentru receptorul Galaxy Innovations S 8120 (placa Spark, mașina `spark`, `MACHINEBUILD=gis8120`, procesor STMicroelectronics STi7111, arhitectura SH4, memorie NAND, nucleul Linux 2.6.32.81 al producătorului). Ea înlocuiește prima alfa (eticheta `v0.8.0-gis8120`), cu care receptorul nu trecea de pornire. Imaginea construită este arhiva `hdsatelit-0.8.0-gis8120-20261209_usb.zip` (publicată pe site ca `hdsatelit-0.8.0-gis8120-20261209.zip`), cu sha256 `340e2d74c5ac2e02eda1d17999eb080d52b45e26061278ed7825128bbc75a3fb`; arhiva și lămuririle de instalare sunt pe pagina receptorului: https://stb.hdsatelit.com/en/receptoare/galaxy-innovations-s-8120/

Arhiva are dosarul `enigma2/` cu `uImage` (nucleul), `e2jffs2.img` (sistemul, imagine JFFS2 pentru partiția Enigma2 de 119 MB), `imageversion` și marcajul `hdsatelit-model`. Se scrie de pe un stick USB.

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `93e5cc43c4387e6aceade387f90f743d745d67f2`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea `97e8fba269cf750a4ec89f6af1845dfe17437cc4` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de prima alfa se schimbă numai stratul, în `meta-local/recipes-spark/`:

- `musl/`: un petic pentru biblioteca de sistem musl, care păstrează operațiile atomice gUSA pe SH4. Pe nucleul STLinux 2.6.32 bitul de procesor după care musl alegea instrucțiunea `cas.l` înseamnă altceva, iar procesorul nu o are, deci programele se blocau sau cădeau la pornire;
- `enigma2-hdsatelit/`: două petice pentru enigma2 pe musl: încărcarea bibliotecilor șterge mai întâi eroarea veche a lui `dlerror`, iar căile din `eEnv` se fac fără `wordexp`;
- `spark-incarca-module/`: pornirea plăcii în două trepte (`devinit`, `devinit-start.c`), cu fiecare pas scris pe consolă.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/` și `README.md`, după cum arată diferența dintre cele două etichete. Pentru S 8120, stratul are profilul gărzii de model (`recipes-local/images/hdsatelit-modele/gis8120`), limitele memoriei NAND (nucleul în `mtd5`, sistemul în `mtd6`) și catalogul fișierelor închise ale producătorului (nucleul binar, modulele, firmware-ul video și audio, luate din receptorul unui tester). Nucleul și driverele rămân cele binare ale producătorului; tot restul sistemului este construit cu musl pentru SH4, fără Rust (pentru acest procesor nu există), fără browser web și fără Kodi, ca să încapă în 104 MiB. Stratul `meta-local/` de aici e cel al construcției S 8120, deci lipsesc din el rețetele altor producători; ele rămân în `v0.8.0-s3`. Două comentarii din `meta-local/conf/machine/spark.conf` și din `meta-local/recipes-spark/gstreamer/gstreamer1.0-plugin-dvbmediasink.bbappend` sunt scrise în această copie fără numele altor imagini; sunt numai comentarii, imaginea construită nu depinde de ele.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=gis8120 DISTRO=hdsatelit init` în locul lui `MACHINEBUILD=viper4kv20`, apoi `bitbake hdsatelit-image`. Rețetele producătorului (driverele DVB, programele ST) cer stratul OE-Alliance al lui în `bblayers.conf`; fișierele închise ale producătorului se iau de pe receptor, cu uneltele din `meta-local/`, ca la construirea oricărei imagini pentru acest receptor.

Este o imagine alfa: la un tester, pe 9 decembrie 2026, receptorul a pornit cu ea până la meniul principal (scrisă de pe stick, cu dosarul `enigma2/`). Canalele, rețeaua și restul receptorului nu sunt încă probate.

# HD Satelit 0.8.0 alpha for the Galaxy Innovations S 8120 (the second alpha)

This tag (`v0.8.0-gis8120-2`) is the source of the second HD Satelit 0.8.0 alpha image for the Galaxy Innovations S 8120 receiver (Spark board, machine `spark`, `MACHINEBUILD=gis8120`, STMicroelectronics STi7111 processor, SH4 architecture, NAND memory, the manufacturer's Linux 2.6.32.81 kernel). It replaces the first alpha (tag `v0.8.0-gis8120`), with which the receiver failed to boot. The built image is the archive `hdsatelit-0.8.0-gis8120-20261209_usb.zip` (published on the site as `hdsatelit-0.8.0-gis8120-20261209.zip`), with sha256 `340e2d74c5ac2e02eda1d17999eb080d52b45e26061278ed7825128bbc75a3fb`; the archive and the install notes are on the receiver page: https://stb.hdsatelit.com/en/receptoare/galaxy-innovations-s-8120/

The archive has the `enigma2/` folder with `uImage` (the kernel), `e2jffs2.img` (the system, a JFFS2 image for the 119 MB Enigma2 partition), `imageversion` and the `hdsatelit-model` marker. It is written from a USB stick.

The image is made from:

- `enigma2/`: the interface code at commit `93e5cc43c4387e6aceade387f90f743d745d67f2`;
- `meta-local/`: the build layer as used for this receiver, made from commit `97e8fba269cf750a4ec89f6af1845dfe17437cc4` of our tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the first alpha, only the layer changes, in `meta-local/recipes-spark/`:

- `musl/`: a patch for the musl system library that keeps the gUSA atomic operations on SH4. On the STLinux 2.6.32 kernel, the processor bit that musl used to select the `cas.l` instruction means something else, and the processor does not have it, so programs hung or crashed at startup;
- `enigma2-hdsatelit/`: two patches for enigma2 on musl: library loading clears the old `dlerror` first, and the paths in `eEnv` are generated without `wordexp`;
- `spark-incarca-module/`: board startup in two steps (`devinit`, `devinit-start.c`), with each step written to the console.

Compared with the tag `v0.8.0-s3` (the source of the fifth 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and `README.md` change, as the difference between the two tags shows. For the S 8120, the layer has the model guard profile (`recipes-local/images/hdsatelit-modele/gis8120`), the NAND memory limits (the kernel in `mtd5`, the system in `mtd6`) and the catalog of the manufacturer's closed files (the binary kernel, the modules, the video and audio firmware, taken from a tester's receiver). The kernel and the drivers remain the manufacturer's binaries; the rest of the system is built with musl for SH4, without Rust (there is none for this processor), without a web browser and without Kodi, so it fits in 104 MiB. The `meta-local/` layer here is the one from the S 8120 build, so the recipes of other manufacturers are not included; they remain in `v0.8.0-s3`. Two comments in `meta-local/conf/machine/spark.conf` and in `meta-local/recipes-spark/gstreamer/gstreamer1.0-plugin-dvbmediasink.bbappend` are written in this copy without the names of other images; they are only comments, and the built image does not depend on them.

Building: the steps in `README.md`, with `make MACHINEBUILD=gis8120 DISTRO=hdsatelit init` instead of `MACHINEBUILD=viper4kv20`, then `bitbake hdsatelit-image`. The manufacturer's recipes (the DVB drivers, the ST programs) need its OE-Alliance layer in `bblayers.conf`; the manufacturer's closed files are taken from the receiver, with the tools in `meta-local/`, as when building any image for this receiver.

It is an alpha image: in testing by a tester, on 9 December 2026, the receiver booted with it up to the main menu (written from a stick, with the `enigma2/` folder). The channels, the network, and the rest of the receiver have not been tested yet.
