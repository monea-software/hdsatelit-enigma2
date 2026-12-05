# HD Satelit 0.8.0 alfa pentru Novaler Multibox 4K PRO

Această etichetă (`v0.8.0-novaler4kpro-2`) este sursa celei de-a doua imagini alfa HD Satelit 0.8.0 pentru receptorul Novaler Multibox 4K PRO
(mașina `multiboxpro`, numele imaginii `novaler4kpro`, HiSilicon Hi3798MV200). Imaginea construită este arhiva
`hdsatelit-0.8.0-novaler4kpro-20261205_multi.zip`, cu sha256
`b9bbae59ea756bb7dd26f63c3281e26b4468ded28730813273d9e77dbba95554`; arhiva și pașii de instalare sunt pe pagina
receptorului: https://stb.hdsatelit.com/en/receptoare/novaler-multibox-4k-pro/

Față de alfa de dinainte (`v0.8.0-novaler4kpro`), imaginea aceasta repară sunetul Dolby (AC3 și AC3+) pe canalele TV: decodorul
Dolby al plăcii (`libHA.AUDIO.MULTI.decode.so`, din bibliotecile producătorului) cere `libssl.so.1.0.0` și
`libcrypto.so.1.0.0`, pe care rețeta OE-Alliance `maxytec-libs` le scotea din `/usr/lib/hisilicon`. Fișierul
`meta-local/recipes-local/maxytec-libs/maxytec-libs-3798mv200.bbappend` le pune la loc, neschimbate, în același dosar
(pachetul `maxytec-libs-3798mv200` versiunea `1.0-20200622.r1.hds1`; același pachet e și în actualizările din meniu,
pentru receptoarele care au deja alfa de dinainte). Interfața ține cont de asta când alege singură pista de sunet
(`enigma2/lib/python/Components/HdsSunet.py`).

Imaginea e făcută din:

- `enigma2/`: codul interfeței la comiterea `e03891e4b149f603c54a59a5f95b1e77bb1b72cd`;
- `meta-local/`: stratul de construire așa cum a fost folosit pentru acest receptor, făcut din comiterea
  `d9ca9a048ec9f07089b5e4b59013881ef614cf46` a uneltelor noastre;
- `skin/usr/`: tema, din aceeași comitere a uneltelor.

Față de eticheta `v0.8.0-s3` (sursa celei de-a cincea actualizări 0.8.0) se schimbă `enigma2/`, `meta-local/`, `skin/`
și `README.md`, după cum arată diferența dintre cele două etichete. Stratul `meta-local/` de aici e cel al construcției
Novaler, deci lipsesc din el rețetele altor producători; ele rămân în `v0.8.0-s3`.

Pachetul ServiceApp `r20` pentru `multiboxpro` din actualizările din meniu e făcut cu rețeta din eticheta
`v0.8.0-serviceapp-r20` (cele două fișiere ale rețetei ServiceApp de acolo, puse peste stratul de aici, care are `r19`).

Construirea: pașii din `README.md`, cu `make MACHINEBUILD=novaler4kpro DISTRO=hdsatelit init` în locul lui
`MACHINEBUILD=viper4kv20`, apoi `bitbake hdsatelit-image`. Dosarul de construire e atunci
`builds/hdsatelit/release/multiboxpro`. Rețetele producătorului (`maxytec-*`) cer stratul OE-Alliance al lui în
`bblayers.conf`; fișierele închise ale producătorului (drivere, biblioteci) se iau de pe serverele lui, ca la
construirea oricărei imagini pentru acest receptor.

Este o imagine alfa: sunetul Dolby reparat e verificat pe calculator (bibliotecile și legăturile lor), nu încă pe un
Novaler Multibox 4K PRO adevărat; părțile receptorului se dovedesc la testeri.

# HD Satelit 0.8.0 alpha for the Novaler Multibox 4K PRO

This tag (`v0.8.0-novaler4kpro-2`) is the source of the second HD Satelit 0.8.0 alpha image for the Novaler Multibox 4K PRO receiver
(machine `multiboxpro`, image name `novaler4kpro`, HiSilicon Hi3798MV200). The built image is the archive
`hdsatelit-0.8.0-novaler4kpro-20261205_multi.zip`, sha256
`b9bbae59ea756bb7dd26f63c3281e26b4468ded28730813273d9e77dbba95554`; the archive and the installation steps are on the
receiver page: https://stb.hdsatelit.com/en/receptoare/novaler-multibox-4k-pro/

Compared with the previous alpha (`v0.8.0-novaler4kpro`), this image fixes the Dolby sound (AC3 and AC3+) on TV channels: the board
Dolby decoder (`libHA.AUDIO.MULTI.decode.so`, from the manufacturer libraries) needs `libssl.so.1.0.0` and
`libcrypto.so.1.0.0`, which the OE-Alliance `maxytec-libs` recipe removed from `/usr/lib/hisilicon`. The file
`meta-local/recipes-local/maxytec-libs/maxytec-libs-3798mv200.bbappend` puts them back, unchanged, in the same folder (package
`maxytec-libs-3798mv200` version `1.0-20200622.r1.hds1`; the same package is also in the menu updates, for receivers that
already run the previous alpha). The interface takes this into account when it picks the audio track by itself
(`enigma2/lib/python/Components/HdsSunet.py`).

The image is built from:

- `enigma2/`: the interface code at commit `e03891e4b149f603c54a59a5f95b1e77bb1b72cd`;
- `meta-local/`: the build layer exactly as used for this receiver, made from commit
  `d9ca9a048ec9f07089b5e4b59013881ef614cf46` of our tools;
- `skin/usr/`: the theme, from the same tools commit.

Compared with the `v0.8.0-s3` tag (the source of the fifth 0.8.0 update), `enigma2/`, `meta-local/`, `skin/` and
`README.md` change, as the difference between the two tags shows. The `meta-local/` layer here is the one of the Novaler
build, so the recipes of other manufacturers are not in it; they stay in `v0.8.0-s3`.

The ServiceApp `r20` package for `multiboxpro` in the menu updates is built with the recipe from the `v0.8.0-serviceapp-r20`
tag (the two ServiceApp recipe files there, put on top of the layer here, which has `r19`).

Building: the steps in `README.md`, with `make MACHINEBUILD=novaler4kpro DISTRO=hdsatelit init` instead of
`MACHINEBUILD=viper4kv20`, then `bitbake hdsatelit-image`. The build folder is then `builds/hdsatelit/release/multiboxpro`.
The manufacturer recipes (`maxytec-*`) need its OE-Alliance layer in `bblayers.conf`; the manufacturer's closed files
(drivers, libraries) are fetched from its servers, as when building any image for this receiver.

This is an alpha image: the Dolby sound fix is checked on a computer (the libraries and their links), not yet on a real
Novaler Multibox 4K PRO; the receiver parts are proven by testers.

## Actualizarea din 05.12.2026: feedul 0.8.0, a19 (parseFont)

Pachetele enigma2-hdsatelit, enigma2-hdsatelit-oaweather-compat si enigma2-hdsatelit-youtube cu versiunea
0.8.0+git59+pf1+64fc9a5223-r6, pentru multibox, multiboxse si multiboxpro, sunt facute din pachetele imaginii alfa din
05.12.2026 (imaginea e03891e4b, stratul d9ca9a048), cu o singura schimbare in cod: in enigma2/skin.py functia parseFont
primeste scala implicita ((1, 1), (1, 1)), ca pluginurile care o cheama cu un singur argument (de pilda Novaler Store) sa
mearga. In enigma2-hdsatelit se schimba numai skin.py si skin.pyc (compilat din skin.py cu Python 3.14, optimize=1); restul
fisierelor raman octet cu octet cele din constructie. In preinst si postinst se adauga doua blocuri de shell: primul pastreaza
peste actualizare fisierele .py/.js/.xml/.json schimbate de mana pe receptor, al doilea cere repornirea completa a receptorului
cand decodorul AC-3 al placii (libHA.AUDIO.MULTI.decode.so) nu e inca incarcat. oaweather-compat si youtube primesc numai
versiunea noua in control. Uneltele cu care s-au facut pachetele sunt in actualizari/0.8.0-pf1/ (fa_pf1.py, nov_petice.py,
petice_control.py).

## Update of 05.12.2026: 0.8.0 feed, a19 (parseFont)

The packages enigma2-hdsatelit, enigma2-hdsatelit-oaweather-compat and enigma2-hdsatelit-youtube with version
0.8.0+git59+pf1+64fc9a5223-r6, for multibox, multiboxse and multiboxpro, are made from the packages of the alpha image of
05.12.2026 (image e03891e4b, build layer d9ca9a048), with a single code change: in enigma2/skin.py the parseFont function gets
a default scale ((1, 1), (1, 1)), so plugins that call it with one argument (for example Novaler Store) work. In
enigma2-hdsatelit only skin.py and skin.pyc change (skin.pyc is compiled from skin.py with Python 3.14, optimize=1); all other
files are byte for byte those of the build. Two shell blocks are added to preinst and postinst: the first keeps files changed
by hand on the receiver (.py/.js/.xml/.json) across the update, the second asks for a full restart of the receiver when the
board's AC-3 decoder (libHA.AUDIO.MULTI.decode.so) is not loaded yet. oaweather-compat and youtube only get the new version in
their control file. The tools used to make the packages are in actualizari/0.8.0-pf1/ (fa_pf1.py, nov_petice.py,
petice_control.py).
