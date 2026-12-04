# HD Satelit 0.8.0: ServiceApp r20 în actualizările din meniu

Această etichetă (`v0.8.0-serviceapp-r20`) este sursa pachetului `enigma2-plugin-systemplugins-serviceapp`, versiunea
`1:0.5+git+hds0.8.00+485bb98ffc-r20.codec1`, publicat în actualizările din meniu ale imaginii 0.8.0. El înlocuiește
versiunea `r19.codec1` din sursa `v0.8.0-s2`.

Ce repară: după pornirea unui film, playerul cere din nou lungimea filmului (la 250 ms în primele 10 secunde, apoi la 2
secunde, până la aproximativ un minut) și trimite `evSeekableStatusChanged` o singură dată, când lungimea e cunoscută.
Interfața află astfel că filmul se poate derula, iar tastele de salt, `<<` `>>`, PAUZĂ și PLAY merg din nou în filme. Un
flux în direct, fără lungime, rămâne nederulabil, ca în `r19`.

Față de eticheta `v0.8.0-s2` se schimbă numai:

- `meta-local/recipes-local/enigma2-plugin-systemplugins-serviceapp/enigma2-plugin-systemplugins-serviceapp.bbappend`
  (`PR = "r20"` și comentariul reparației);
- `meta-local/recipes-local/enigma2-plugin-systemplugins-serviceapp/files/0007-serviceapp-hds-uri-live.patch` (peticul
  pus de bitbake peste ServiceApp);
- acest fișier.

Restul pachetului e cel din `v0.8.0-s2`. Pachetul există pentru 25 de arhitecturi ale receptoarelor (`PACKAGE_ARCH`):
`dm900`, `dm920`, `gb7252`, `gbmv200`, `h8`, `h8se`, `hd51`, `multiboxpro`, `multiboxse`, `sf8008`, `sf8008m`, `u57`,
`u571`, `ustym4kpro`, `viper4k`, `vuduo2`, `vuduo4k`, `vuduo4klite`, `vuduo4kse`, `vusolo4k`, `vusolose`, `vuultimo4k`,
`vuuno4k`, `vuuno4kse`, `vuzero4k`. Pentru `multiboxse` și `multiboxpro` (Novaler Multibox 4K SE și PRO), stratul
receptorului e în etichetele `v0.8.0-novaler4kse` și `v0.8.0-novaler4kpro`; cele două fișiere ale rețetei de aici se pun
peste el.

Construirea: pașii din `README.md` pentru receptorul ales (`make MACHINEBUILD=<numele imaginii> DISTRO=hdsatelit init`),
apoi `bitbake enigma2-plugin-systemplugins-serviceapp` în loc de `bitbake hdsatelit-image`. Rezultatul e în
`tmp/deploy/ipk/<arhitectura>/enigma2-plugin-systemplugins-serviceapp_0.5+git+hds0.8.00+485bb98ffc-r20.codec1_<arhitectura>.ipk`.

# HD Satelit 0.8.0: ServiceApp r20 in the menu updates

This tag (`v0.8.0-serviceapp-r20`) is the source of the `enigma2-plugin-systemplugins-serviceapp` package, version
`1:0.5+git+hds0.8.00+485bb98ffc-r20.codec1`, published in the menu updates of the 0.8.0 image. It replaces version
`r19.codec1` from the `v0.8.0-s2` source.

What it fixes: after a film starts, the player asks for the film length again (every 250 ms in the first 10 seconds,
then every 2 seconds, up to about one minute) and sends `evSeekableStatusChanged` once, as soon as the length is known.
The interface then learns that the film is seekable, so the skip keys, `<<` `>>`, PAUSE and PLAY work again in films.
A live stream, without a length, stays not seekable, as in `r19`.

Compared with the `v0.8.0-s2` tag only these change:

- `meta-local/recipes-local/enigma2-plugin-systemplugins-serviceapp/enigma2-plugin-systemplugins-serviceapp.bbappend`
  (`PR = "r20"` and the comment about the fix);
- `meta-local/recipes-local/enigma2-plugin-systemplugins-serviceapp/files/0007-serviceapp-hds-uri-live.patch` (the patch
  that bitbake applies on top of ServiceApp);
- this file.

The rest of the package is the one in `v0.8.0-s2`. The package exists for 25 receiver architectures (`PACKAGE_ARCH`):
`dm900`, `dm920`, `gb7252`, `gbmv200`, `h8`, `h8se`, `hd51`, `multiboxpro`, `multiboxse`, `sf8008`, `sf8008m`, `u57`,
`u571`, `ustym4kpro`, `viper4k`, `vuduo2`, `vuduo4k`, `vuduo4klite`, `vuduo4kse`, `vusolo4k`, `vusolose`, `vuultimo4k`,
`vuuno4k`, `vuuno4kse`, `vuzero4k`. For `multiboxse` and `multiboxpro` (Novaler Multibox 4K SE and PRO), the receiver
layer is in the `v0.8.0-novaler4kse` and `v0.8.0-novaler4kpro` tags; the two recipe files here go on top of it.

Building: the steps in `README.md` for the chosen receiver (`make MACHINEBUILD=<image name> DISTRO=hdsatelit init`), then
`bitbake enigma2-plugin-systemplugins-serviceapp` instead of `bitbake hdsatelit-image`. The result is in
`tmp/deploy/ipk/<architecture>/enigma2-plugin-systemplugins-serviceapp_0.5+git+hds0.8.00+485bb98ffc-r20.codec1_<architecture>.ipk`.
