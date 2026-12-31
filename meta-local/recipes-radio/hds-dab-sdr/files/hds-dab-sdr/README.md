# hds-dab-sdr

Receptor DAB/DAB+ fără interfață, peste nucleul welle.io, pentru pluginul „Radio DAB+ prin USB” din imaginea HD Satelit. Un proces pentru un stick RTL-SDR. Nu decodează sunetul: scoate cadrele comprimate, iar decodarea o face placa receptorului.

## Sursa

- `main.cpp`, `CMakeLists.txt`: Monea Software (Monea Eduard) și HD Satelit, 2026, GPL-3.0-or-later.
- welle.io, comiterea `512558d1f8ac4c524d3c63e97510ea36c1bd7a70`, https://github.com/AlbrechtL/welle.io: Albrecht Lohofener, Matthias P. Braendli, Jan van Katwijk și alții, GPL-2.0-or-later.
- `dabplus_decoder`, `pad_decoder`, `mot_manager`, `tools`, `subchannel_sink`: Stefan Pöschel (DABlin), GPL-3.0-or-later. De aceea programul întreg se distribuie GPL-3.0-or-later.
- `src/libs/fec`: Phil Karn, LGPL-2.1. `src/various/ringbuffer.h`: Ross Bencina și Phil Burk, licență de tip MIT.
- Peticul `0001-sunet-comprimat-fara-decodoare.patch`, aplicat peste welle.io: fără decodor AAC și fără mpg123, sunetul iese neatins; stickul se alege după serie sau număr.

Biblioteci legate: librtlsdr (GPL-2.0-or-later), FFTW 3 float (GPL-2.0-or-later), libusb (LGPL-2.1-or-later). Nu leagă faad2, mpg123, lame sau alsa.

## Contractul cu pluginul, versiunea 1

```
hds-dab-sdr --scanare 5A,5B,... [--gain auto|<index>] [--serial S | --index N] [--iq fisier --format u8 [--iute]]
hds-dab-sdr --canal 5C --sid 0xC221 [--gain auto|<index>] [--serial S | --index N] [--slide-dosar D] [--iq fisier --format u8 [--iute]]
```

- stderr: un eveniment JSON pe rând (`pornire`, `stick`, `bloc`, `semnal`, `ansamblu`, `post`, `bloc_gata`, `pornit`, `stare`, `dls`, `slide`, `eroare`, `gata`). Rândurile care nu încep cu `{` sunt jurnalul nucleului.
- stdout: numai cadre de sunet, cu antet de 6 octeți: `0xA5`, fel (1 = LOAS, DAB+; 2 = MP2, DAB), durata în ms, 0, lungimea pe 16 biți, big endian.
- stdin: `serviciu 0x<SId>` trece pe alt post din același ansamblu, fără altă acordare. Capătul intrării oprește programul, ca și SIGTERM.
- Coduri de ieșire: 0 bine, 2 argumente sau fișier, 3 stick lipsă, 4 stick scos în timpul lucrului, 5 stick ocupat.
