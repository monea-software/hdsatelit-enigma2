# HD Satelit 0.8.0 alfa pentru Novaler Multibox 4K

Această etichetă (`v0.8.0-novaler4k`) este sursa primei imagini alfa HD Satelit 0.8.0 pentru receptorul Novaler Multibox
4K (mașina `multibox`, numele imaginii `novaler4k`, HiSilicon Hi3798MV200). Imaginea construită este arhiva
`hdsatelit-0.8.0-novaler4k-20261204_multi.zip`, cu sha256
`2e77389b515e7fe48d54691b94413fd43c44e6e995a8c24cbe323f52c490c3d1`; arhiva și pașii de instalare sunt pe pagina
receptorului: https://stb.hdsatelit.com/en/receptoare/novaler-multibox-4k/

Pe receptoarele Novaler, interfața folosește calea HiSilicon a codului (aceeași ca la celelalte receptoare HiSilicon din
`enigma2/configure.ac`), ca imaginile pentru Novaler Multibox 4K SE (`v0.8.0-novaler4kse-2`) și 4K PRO
(`v0.8.0-novaler4kpro`).

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `8247533badafb85778404560d217906d6357b6ae`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea
  `644834ff22f33d070e6a7385a4cb04fcb8667e69` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s2` (sursa celei de-a treia actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/`
și `README.md`, după cum arată diferența dintre cele două etichete. Imaginea Novaler e făcută pe linia următoare a
codului, nu numai cu un petic peste `v0.8.0-s2`. Stratul `meta-local/` de aici e cel al construcției Novaler, deci
lipsesc din el rețetele altor producători (Octagon, Air Digital, Dinobot, GigaBlue, Uclan, Amiko și altele); ele rămân în
`v0.8.0-s2`.

Pachetul ServiceApp `r20` pentru `multibox` din actualizările din meniu e făcut cu rețeta din eticheta
`v0.8.0-serviceapp-r20` (cele două fișiere ale rețetei ServiceApp de acolo, puse peste stratul de aici, care are `r19`).

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=novaler4k DISTRO=hdsatelit init` în locul lui
`MACHINEBUILD=viper4kv20`, apoi `bitbake hdsatelit-image`. Dosarul de construire e atunci
`builds/hdsatelit/release/multibox`. Rețetele producătorului (`maxytec-*`) cer stratul OE-Alliance al lui în
`bblayers.conf`; fișierele închise ale producătorului (drivere, biblioteci) se iau de pe serverele lui, ca la
construirea oricărei imagini pentru acest receptor.

Este o imagine alfa: prima pornire pe un Novaler Multibox 4K adevărat și părțile receptorului (tunere, telecomandă,
HDMI, sunet, așteptare, locurile de pornire) se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the Novaler Multibox 4K

This tag (`v0.8.0-novaler4k`) is the source of the first HD Satelit 0.8.0 alpha image for the Novaler Multibox 4K receiver
(machine `multibox`, image name `novaler4k`, HiSilicon Hi3798MV200). The built image is the archive
`hdsatelit-0.8.0-novaler4k-20261204_multi.zip`, sha256
`2e77389b515e7fe48d54691b94413fd43c44e6e995a8c24cbe323f52c490c3d1`; the archive and the installation steps are on the
receiver page: https://stb.hdsatelit.com/en/receptoare/novaler-multibox-4k/

On the Novaler receivers the interface uses the HiSilicon path of the code (the same as for the other HiSilicon receivers
in `enigma2/configure.ac`), like the images for the Novaler Multibox 4K SE (`v0.8.0-novaler4kse-2`) and 4K PRO
(`v0.8.0-novaler4kpro`).

The image is built from:

- `enigma2/`: the interface code at commit `8247533badafb85778404560d217906d6357b6ae`;
- `meta-local/`: the build layer exactly as used for this receiver, made from commit
  `644834ff22f33d070e6a7385a4cb04fcb8667e69` of our tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s2` tag (the source of the third 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and
`README.md` change, as the difference between the two tags shows. The Novaler image is built on the next line of the
code, not only with a patch on top of `v0.8.0-s2`. The `meta-local/` layer here is the one of the Novaler build, so the
recipes of other manufacturers (Octagon, Air Digital, Dinobot, GigaBlue, Uclan, Amiko and others) are not in it; they stay
in `v0.8.0-s2`.

The ServiceApp `r20` package for `multibox` in the menu updates is built with the recipe from the `v0.8.0-serviceapp-r20`
tag (the two ServiceApp recipe files there, put on top of the layer here, which has `r19`).

Building: the steps in `README.md`, with `make MACHINEBUILD=novaler4k DISTRO=hdsatelit init` instead of
`MACHINEBUILD=viper4kv20`, then `bitbake hdsatelit-image`. The build folder is then `builds/hdsatelit/release/multibox`.
The manufacturer recipes (`maxytec-*`) need its OE-Alliance layer in `bblayers.conf`; the manufacturer's closed files
(drivers, libraries) are fetched from its servers, as when building any image for this receiver.

This is an alpha image: the first start on a real Novaler Multibox 4K and the receiver parts (tuners, remote control,
HDMI, sound, standby, boot slots) are proven by testers.
