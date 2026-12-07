# HD Satelit 0.8.0 alfa pentru Dreambox Two și Dreambox One

Această etichetă (`v0.8.0-dreamtwo-dreamone`) este sursa primelor imagini alfa HD Satelit 0.8.0 pentru receptoarele Dreambox Two
și Dreambox One (mașinile și numele imaginilor `dreamtwo` și `dreamone`, Amlogic S922X, familia `meson64`, aarch64, nucleul Linux
4.9). Arhivele construite și pașii de instalare sunt pe paginile receptoarelor:

- `hdsatelit-0.8.0-dreamtwo-20261207_mmc.zip`, sha256 `ce82f7a3fd90241c0ee9b6a28f82f56a0cc096ad485e860d1c3b351f191f99e7`:
  https://stb.hdsatelit.com/en/receptoare/dreambox-dreamtwo/
- `hdsatelit-0.8.0-dreamone-20261207_mmc.zip`, sha256 `b0f05c03fef96338fce69501f0a66aea83506534d26053168575a9d377061295`:
  https://stb.hdsatelit.com/en/receptoare/dreambox-dreamone/

Fiecare arhivă are în dosarul mașinii `kernel.bin`, `rootfs-two.tar.bz2` (sau `rootfs-one.tar.bz2`), `imageversion` și marcajul
`hdsatelit-model`; în Rescue Mode se încarcă fișierul `rootfs-*.tar.bz2`, care conține și nucleul.

Ambele imagini sunt făcute din aceeași sursă:

- `enigma2/`: codul interfeței la comiterea `997c167d0e73fd9d039220782c647a52f7f10b8a`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru Dreambox Two, făcut din comiterea
  `bd0dedec98dd423645862e7cd51ad994a4e6842a` a uneltelor noastre; stratul construit pentru Dreambox One e identic (diferă numai
  fișierul `SURSA-60.txt`, cu ora construcției);
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/` și
`README.md`, după cum arată diferența dintre cele două etichete. Pentru Dreambox Two și One, stratul are profilurile gărzii de model
(`recipes-local/images/hdsatelit-modele/dreamtwo`, `dreamone`), nucleul fixat, rețetele Dreambox `meson64` și redarea prin
decodorul Amlogic (sunetul prin `dreamaudiod`). Stratul `meta-local/` de aici e cel al construcției Dreambox, deci lipsesc din el
rețetele altor producători; ele rămân în `v0.8.0-s3`.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=dreamtwo DISTRO=hdsatelit init` (sau `MACHINEBUILD=dreamone`) în locul
lui `MACHINEBUILD=viper4kv20`, apoi `bitbake hdsatelit-image`. Stratul acestei etichete se citește numai pentru `dreamtwo` și
`dreamone`: are `recipes-local/dream-meson64/linux-meson64_4.9.%.bbappend`, care cere stratul Dreambox al OE-Alliance în
`bblayers.conf`; exemplul cu V20 din `README.md` nu se aplică acestei etichete (pentru alte receptoare folosește `v0.8.0-s3`).
Rețetele producătorului (`dreambox-*`, nucleul `linux-meson64`) cer stratul OE-Alliance al lui în `bblayers.conf`; fișierele închise ale producătorului (drivere) se iau de pe serverele lui, ca la
construirea oricărei imagini pentru aceste receptoare.

Este o imagine alfa: e verificată pe calculator (pornirea interfeței pe calculator și în QEMU, fișierele plăcii), nu încă pe un
Dreambox Two sau One adevărat; părțile receptorului se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the Dreambox Two and Dreambox One

This tag (`v0.8.0-dreamtwo-dreamone`) is the source of the first HD Satelit 0.8.0 alpha images for the Dreambox Two and Dreambox One
receivers (machines and image names `dreamtwo` and `dreamone`, Amlogic S922X, `meson64` family, aarch64, Linux kernel 4.9). The
built archives and the installation steps are on the receiver pages:

- `hdsatelit-0.8.0-dreamtwo-20261207_mmc.zip`, sha256 `ce82f7a3fd90241c0ee9b6a28f82f56a0cc096ad485e860d1c3b351f191f99e7`:
  https://stb.hdsatelit.com/en/receptoare/dreambox-dreamtwo/
- `hdsatelit-0.8.0-dreamone-20261207_mmc.zip`, sha256 `b0f05c03fef96338fce69501f0a66aea83506534d26053168575a9d377061295`:
  https://stb.hdsatelit.com/en/receptoare/dreambox-dreamone/

Each archive has in the machine folder `kernel.bin`, `rootfs-two.tar.bz2` (or `rootfs-one.tar.bz2`), `imageversion` and the
`hdsatelit-model` marker; in Rescue Mode you upload the `rootfs-*.tar.bz2` file, which also contains the kernel.

Both images are built from the same source:

- `enigma2/`: the interface code at commit `997c167d0e73fd9d039220782c647a52f7f10b8a`;
- `meta-local/`: the build layer exactly as used for the Dreambox Two, made from commit `bd0dedec98dd423645862e7cd51ad994a4e6842a`
  of our tools; the layer built for the Dreambox One is identical (only the `SURSA-60.txt` file, with the build time, differs);
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s3` tag (the source of the fifth 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and `README.md`
change, as the difference between the two tags shows. For the Dreambox Two and One the layer has the model guard profiles
(`recipes-local/images/hdsatelit-modele/dreamtwo`, `dreamone`), the pinned kernel, the Dreambox `meson64` recipes and playback
through the Amlogic decoder (sound through `dreamaudiod`). The `meta-local/` layer here is the one of the Dreambox build, so the
recipes of other manufacturers are not in it; they stay in `v0.8.0-s3`.

Building: the steps in `README.md`, with `make MACHINEBUILD=dreamtwo DISTRO=hdsatelit init` (or `MACHINEBUILD=dreamone`) instead of
`MACHINEBUILD=viper4kv20`, then `bitbake hdsatelit-image`. The layer of this tag is read only for `dreamtwo` and `dreamone`: it
has `recipes-local/dream-meson64/linux-meson64_4.9.%.bbappend`, which needs the OE-Alliance Dreambox layer in `bblayers.conf`;
the V20 example in `README.md` does not apply to this tag (for other receivers use `v0.8.0-s3`). The manufacturer recipes
(`dreambox-*`, the `linux-meson64` kernel) need its OE-Alliance layer in `bblayers.conf`; the manufacturer's closed files (drivers) are fetched from its servers, as when building
any image for these receivers.

This is an alpha image: it is checked on a computer (the interface start on a PC and in QEMU, the board files), not yet on a real
Dreambox Two or One; the receiver parts are proven by testers.
