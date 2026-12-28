# HD Satelit E2 for LG televisions (webOS)

Enigma2 of the HD Satelit image, running inside the television in a web application of its own. No receiver, no other application and no root are needed. The television shows the pictures with its own decoder; everything on the screen is Enigma2.

Application id `com.hdsatelit.e2`, name on the television `HD Satelit E2`. The version is the one of the image it belongs to.

## What it is made of
- **web/**: the page. `<video>` below, the screen of Enigma2 above it (WebGL), the keys back. Channels of the internet are played by their address, those of the television's own tuner with `tv://`, the rest from the stream made by the bridge.
- **service/index.js**: the service of the application: starts and ends the bridge and Enigma2, tells the steps of the start, reads the guide of the television's own tuner.
- **bridge.c**: one static program. Takes from `ecran.so` (../android-enigma2/sistem/ecran.c) the picture, the commands and the packets for the decoder; sends the page only what changed and makes from the packets a stream for `<video>`. The messages are described in its head.
- **webos.py, lgtuner.py, captions.py**: what is added to the plugin HdsAndroid: the language asked once, the list of the television's own tuner (cable, terrestrial, one list for each satellite), WebVTT subtitles of HLS channels, the notice of a new version.
- **seek.c** (`webos.so`), **oldfilm.c** (GStreamer plugin for DivX 3 and WMV, which the television cannot decode), **voice.c** (`aplay`: the voice of Enigma2, played by the page).
- **sitecustomize.py, bundle.py, patterns.py, start-list.py**: the start. The modules and regular expressions it needs stand ready in one file.
- **pieces/**: `retea.py` (finds the receivers of the house) and what is taken from the image before its archive has it: `HdsIptvSubtitrari.py`, `HdsCautaSetari.py`, `HdsFilmAsteapta.py` (a film waits before a line whose translation or voice is not ready) and `language/` (all the languages on one screen).
- **../android-enigma2**: how the system of Enigma2 is made from a finished image (its README.md); **../tuner-retea/pc/dvbfals**: the sources of `tuner.so`.

What the television does by itself: searching for channels, LNB, DiSEqC and motor are in its own menu; the application takes the channels found there.

## Building the package from the beginning
You need: a PC with Linux or Windows with WSL, Python 3.12 and 3.14, Pillow, FFmpeg, `qemu-arm`, the openlgtv toolchain `arm-webos-linux-gnueabi` (2026.11), and the compiler and the libraries of the image (its build environment, see the source of the image below). WORK is a folder of yours.

1. **The system.** Follow `../android-enigma2/README.md`, steps 1 to 5, with the published archive of the image named in `usr/share/hdsatelit/application-origin.json` of the package. The result is `WORK/sistem.tar.gz`. `sistem/inchise.py` leaves out the closed programs of the maker of the board and stops if one is left.
2. **tuner.so:** `HDS_USER=you wsl -u root -e bash ../android-enigma2/sistem/cu-oe.sh bash ../android-enigma2/sistem/compileaza-tuner.sh WORK`
3. **webos.so, ecran.so, aplay, libgsthdsoldfilm.so:** `HDS_USER=you wsl -u root -e bash ../android-enigma2/sistem/cu-oe.sh bash lib.sh WORK`
4. **bridge:** `arm-webos-linux-gnueabi-gcc -std=gnu11 -static -O3 -mcpu=cortex-a53 -mfpu=neon-fp-armv8 -mfloat-abi=softfp -s bridge.c -o WORK/bridge`
5. Copy the files of `pieces/` into WORK (`language/` stays where it is), and into `WORK/stage/` the files named in `prepare.NEEDED`, `prepare.ONLY_SOURCE` and `usr/share/fonts/HdsRegular.ttf`, taken from `sistem.tar.gz`.
6. `python3.12 package.py WORK` makes `WORK/com.hdsatelit.e2_VERSION_all.ipk`. `python3.12 package.py WORK --small VERSION` makes the small one, without the system: a television without room for two whole copies takes it first, then the whole one; the folder `state` with the person's settings stays.
7. `python3.12 dev/check_package.py FILE.ipk` looks through the finished package: the version everywhere the same, no closed library, nothing of the PC or the network where it was made.

`dev/` holds our trials: `test_*.py` run without a television; `tv.py` installs, starts and captures on a television in Developer Mode (LGTV_IP, LGTV_TOOLS).

## Measured (55UR78003LK, webOS SDK 10.3.2, Developer Mode)
- From the page to the interface 15-17 s; back from another application within 5 minutes: about 3 s.
- `<video>` takes a continuous TS with H.264, HEVC or MPEG-2 and MP2, AAC, AC-3, E-AC-3 or LPCM. DTS is decoded by libdca of the image, because the television has no decoder for it. DivX 3 and WMV 7/8 are decoded by us and given as MPEG-2. Everything else is decoded by the television's hardware.

## Licences
Our files here: GPL-2.0-only (LICENSE), Copyright (C) 2026 moneasoftware.com & hdsatelit.com. The other components: LICENCES.md.
