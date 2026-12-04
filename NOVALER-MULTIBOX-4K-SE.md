# HD Satelit 0.8.0 alfa pentru Novaler Multibox 4K SE, a doua imagine

Această etichetă (`v0.8.0-novaler4kse-2`) este sursa celei de-a doua imagini alfa HD Satelit 0.8.0 pentru receptorul
Novaler Multibox 4K SE (mașina `multiboxse`, numele imaginii `novaler4kse`, HiSilicon Hi3798MV200). Imaginea construită
este arhiva `hdsatelit-0.8.0-novaler4kse-20261204_multi.zip`, cu sha256
`54e6624e601e90da3caa6368387f5bb230f7a665f853f1d8f27e1aae1cf08595`; arhiva și pașii de instalare sunt pe pagina
receptorului: https://stb.hdsatelit.com/en/receptoare/novaler-multibox-4k-se/

Față de prima imagine alfa SE (eticheta `v0.8.0-novaler4kse`, care rămâne pentru ea), interfața folosește pe receptoarele
Novaler calea HiSilicon a codului (aceeași ca la celelalte receptoare HiSilicon din `enigma2/configure.ac`), la fel ca
imaginea pentru Novaler Multibox 4K PRO (`v0.8.0-novaler4kpro`).

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `8247533badafb85778404560d217906d6357b6ae`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea
  `596593199769a631717fb77db3ce38e254027849` a uneltelor noastre;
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

# HD Satelit 0.8.0 alpha for the Novaler Multibox 4K SE, second image

This tag (`v0.8.0-novaler4kse-2`) is the source of the second HD Satelit 0.8.0 alpha image for the Novaler Multibox 4K SE
receiver (machine `multiboxse`, image name `novaler4kse`, HiSilicon Hi3798MV200). The built image is the archive
`hdsatelit-0.8.0-novaler4kse-20261204_multi.zip`, sha256
`54e6624e601e90da3caa6368387f5bb230f7a665f853f1d8f27e1aae1cf08595`; the archive and the installation steps are on the
receiver page: https://stb.hdsatelit.com/en/receptoare/novaler-multibox-4k-se/

Compared with the first SE alpha image (the `v0.8.0-novaler4kse` tag, which stays for it), on the Novaler receivers the
interface uses the HiSilicon path of the code (the same as for the other HiSilicon receivers in `enigma2/configure.ac`),
like the image for the Novaler Multibox 4K PRO (`v0.8.0-novaler4kpro`).

The image is built from:

- `enigma2/`: the interface code at commit `8247533badafb85778404560d217906d6357b6ae`;
- `meta-local/`: the build layer exactly as used for this receiver, made from commit
  `596593199769a631717fb77db3ce38e254027849` of our tools;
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
