# HD Satelit 0.8.0 alfa pentru Novaler Multibox 4K PRO

Această etichetă (`v0.8.0-novaler4kpro`) este sursa imaginii alfa HD Satelit 0.8.0 pentru receptorul Novaler Multibox 4K
PRO (mașina `multiboxpro`, numele imaginii `novaler4kpro`, HiSilicon Hi3798MV200). Imaginea construită este arhiva
`hdsatelit-0.8.0-novaler4kpro-20261204_multi.zip`, cu sha256
`a1d9e529d080099812071407817eace0bbcbcba73cc9ebec85dabc3516658c79`; arhiva și pașii de instalare sunt pe pagina
receptorului: https://stb.hdsatelit.com/en/receptoare/novaler-multibox-4k-pro/

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `8247533badafb85778404560d217906d6357b6ae`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea
  `596593199769a631717fb77db3ce38e254027849` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s2` (sursa celei de-a treia actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/`
și `README.md`, după cum arată diferența dintre cele două etichete. Imaginea Novaler e făcută pe linia următoare a
codului, nu numai cu un petic peste `v0.8.0-s2`. Stratul `meta-local/` de aici e cel al construcției Novaler, deci
lipsesc din el rețetele altor producători (Octagon, Air Digital, Dinobot, GigaBlue, Uclan, Amiko și altele); ele rămân în
`v0.8.0-s2`. Pe receptoarele Novaler, interfața folosește calea HiSilicon a codului (aceeași ca la celelalte receptoare
HiSilicon din `enigma2/configure.ac`).

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=novaler4kpro DISTRO=hdsatelit init` în locul lui
`MACHINEBUILD=viper4kv20`, apoi `bitbake hdsatelit-image`. Dosarul de construire e atunci
`builds/hdsatelit/release/multiboxpro`. Rețetele producătorului (`maxytec-*`) cer stratul OE-Alliance al lui în
`bblayers.conf`; fișierele închise ale producătorului (drivere, biblioteci) se iau de pe serverele lui, ca la
construirea oricărei imagini pentru acest receptor.

Este o imagine alfa: prima pornire pe un Novaler Multibox 4K PRO adevărat și părțile receptorului (tunere, telecomandă,
HDMI, sunet, așteptare, locurile de pornire) se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the Novaler Multibox 4K PRO

This tag (`v0.8.0-novaler4kpro`) is the source of the HD Satelit 0.8.0 alpha image for the Novaler Multibox 4K PRO
receiver (machine `multiboxpro`, image name `novaler4kpro`, HiSilicon Hi3798MV200). The built image is the archive
`hdsatelit-0.8.0-novaler4kpro-20261204_multi.zip`, sha256
`a1d9e529d080099812071407817eace0bbcbcba73cc9ebec85dabc3516658c79`; the archive and the installation steps are on the
receiver page: https://stb.hdsatelit.com/en/receptoare/novaler-multibox-4k-pro/

The image is built from:

- `enigma2/`: the interface code at commit `8247533badafb85778404560d217906d6357b6ae`;
- `meta-local/`: the build layer exactly as used for this receiver, made from commit
  `596593199769a631717fb77db3ce38e254027849` of our tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s2` tag (the source of the third 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and
`README.md` change, as the difference between the two tags shows. The Novaler image is built on the next line of the
code, not only with a patch on top of `v0.8.0-s2`. The `meta-local/` layer here is the one of the Novaler build, so the
recipes of other manufacturers (Octagon, Air Digital, Dinobot, GigaBlue, Uclan, Amiko and others) are not in it; they stay
in `v0.8.0-s2`. On the Novaler receivers the interface uses the HiSilicon path of the code (the same as for the other
HiSilicon receivers in `enigma2/configure.ac`).

Building: the steps in `README.md`, with `make MACHINEBUILD=novaler4kpro DISTRO=hdsatelit init` instead of
`MACHINEBUILD=viper4kv20`, then `bitbake hdsatelit-image`. The build folder is then `builds/hdsatelit/release/multiboxpro`.
The manufacturer recipes (`maxytec-*`) need its OE-Alliance layer in `bblayers.conf`; the manufacturer's closed files
(drivers, libraries) are fetched from its servers, as when building any image for this receiver.

This is an alpha image: the first start on a real Novaler Multibox 4K PRO and the receiver parts (tuners, remote control,
HDMI, sound, standby, boot slots) are proven by testers.
