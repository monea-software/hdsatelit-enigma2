# HD Satelit 0.8.0 alfa pentru Novaler Multibox 4K SE

Această etichetă (`v0.8.0-novaler4kse`) este sursa imaginii alfa HD Satelit 0.8.0 pentru receptorul Novaler Multibox 4K SE
(mașina `multiboxse`, numele imaginii `novaler4kse`, HiSilicon Hi3798MV200). Imaginea publicată este arhiva
`hdsatelit-0.8.0-novaler4kse-20261204_multi.zip`, cu sha256
`cc7a493b3ed8281d964bfbc2b6da628742c6886e2c143520ef200fb35876a363`.

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `e924153ce374847708e9f7e97c38ad4a54d8629f`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea
  `86d50b0dd9eb85885e74eab195d3894836f78540` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s2` (sursa celei de-a treia actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/`
și `README.md`, după cum arată diferența dintre cele două etichete. Imaginea Novaler e făcută pe linia următoare a
codului, nu numai cu un petic peste `v0.8.0-s2`. Stratul `meta-local/` de aici e cel al construcției Novaler, deci
lipsesc din el rețetele altor producători (Octagon, Air Digital, Dinobot, GigaBlue, Uclan, Amiko și altele); ele rămân în
`v0.8.0-s2`.

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=novaler4kse DISTRO=hdsatelit init` în locul lui
`MACHINEBUILD=viper4kv20`, apoi `bitbake hdsatelit-image`. Dosarul de construire e atunci
`builds/hdsatelit/release/multiboxse`. Rețetele producătorului (`maxytec-*`) cer stratul OE-Alliance al lui în
`bblayers.conf`; fișierele închise ale producătorului (drivere, biblioteci) se iau de pe serverele lui, ca la
construirea oricărei imagini pentru acest receptor.

Este o imagine alfa: prima pornire pe un Novaler Multibox 4K SE adevărat și părțile receptorului (tunere, telecomandă,
HDMI, sunet, așteptare, locurile de pornire) se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the Novaler Multibox 4K SE

This tag (`v0.8.0-novaler4kse`) is the source of the HD Satelit 0.8.0 alpha image for the Novaler Multibox 4K SE receiver
(machine `multiboxse`, image name `novaler4kse`, HiSilicon Hi3798MV200). The published image is the archive
`hdsatelit-0.8.0-novaler4kse-20261204_multi.zip`, sha256
`cc7a493b3ed8281d964bfbc2b6da628742c6886e2c143520ef200fb35876a363`.

The image is built from:

- `enigma2/`: the interface code at commit `e924153ce374847708e9f7e97c38ad4a54d8629f`;
- `meta-local/`: the build layer exactly as used for this receiver, made from commit
  `86d50b0dd9eb85885e74eab195d3894836f78540` of our tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s2` tag (the source of the third 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and
`README.md` change, as the difference between the two tags shows. The Novaler image is built on the next line of the
code, not only with a patch on top of `v0.8.0-s2`. The `meta-local/` layer here is the one of the Novaler build, so the
recipes of other manufacturers (Octagon, Air Digital, Dinobot, GigaBlue, Uclan, Amiko and others) are not in it; they stay
in `v0.8.0-s2`.

Building: the steps in `README.md`, with `make MACHINEBUILD=novaler4kse DISTRO=hdsatelit init` instead of
`MACHINEBUILD=viper4kv20`, then `bitbake hdsatelit-image`. The build folder is then `builds/hdsatelit/release/multiboxse`.
The manufacturer recipes (`maxytec-*`) need its OE-Alliance layer in `bblayers.conf`; the manufacturer's closed files
(drivers, libraries) are fetched from its servers, as when building any image for this receiver.

This is an alpha image: the first start on a real Novaler Multibox 4K SE and the receiver parts (tuners, remote control,
HDMI, sound, standby, boot slots) are proven by testers.
