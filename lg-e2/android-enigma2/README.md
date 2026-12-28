# HD Satelit Enigma2 inside an Android TV application: the system part

The application (com.hdsatelit.tv) is a receiver without a board: Enigma2 runs in it, on the Linux system of the image, and Android gives the screen, the
remote control, the decoder and the sound. This folder holds the system part and the trials. The Android part and the contract between the two:
`CONTRACT-APLICATIA-ENIGMA2.md` of account 3. No root, no driver of the maker, no library in the application.

## How it works
- `libld.so` in the application is the dynamic loader of the image. It is the only file Android starts; everything else is mapped from the application's folder.
- `sistem/repara_libc.py`: the C library and the loader without the system calls Android's filter kills.
- `sistem/radacina.c`: `/usr`, `/etc`, `/media`, `/tmp` ... are the folder of the application; children and scripts are started with the same loader.
- `sistem/ecran.c`: `/dev/fb0`, `/dev/input/event0`, `/dev/dvb/adapter0/video0` and `audio0` are connections to the application. The messages are described in its head.

## Making the packages (WORK = a folder with ~2 GB free, not in WSL)
1. The lists of allowed calls: from `https://android.googlesource.com/platform/bionic`, one tag of each Android from 8 to 16, `libc/SECCOMP_*.TXT` and `SYSCALLS.TXT` into `WORK/aosp-toate/TAG`;
   `unistd-eabi.h` from the kernel headers of the image; `py -3.12 sistem/permise.py WORK/unistd-eabi.h WORK/gen WORK/aosp-toate/*`.
2. `py -3.12 -I sistem/din_imagine.py IMAGE_FOLDER WORK`: the system from the archive of a finished ARM image, and `WORK/imagine.json`: its sums and the commits of the image and of its layer.
   It stops when something does not match, also when the image has another C library than the one changed in step 3. (An image only as .ext4: `sistem/01-scoate-rootfs.sh`, without the record.)
3. `objdump -d` of the unstripped `libc.so.6` and `ld-linux-armhf.so.3` of the same build (through `sistem/cu-oe.sh`), then `sistem/repara_libc.py WORK/gen/permise-toate.txt ...` for each, into `WORK/ale-noastre/lib`.
4. `wsl -u root -e bash sistem/cu-oe.sh bash sistem/compileaza.sh WORK/bin WORK/gen`: our C pieces; `sistem/fara-upx.sh`: the programs that were packed.
   `py -3.12 -I sistem/lista_canalelor.py WORK`: our own package of free official channels, the newest one of the feed; from it a new installation makes its first list (`plugin-proba/canale.py`).
5. `bash fa-tot.sh WORK`: our newest files and `seminte/` (first settings, two public test channels) over the system, the archive (`sistem/fa_pachet.py`) and the trial
   application under a name with its sum. It stops when a closed file is left. `assets/origin.json` of the application says from which image and commits it was made; with
   `application_changed: true` it must not be published. `sistem/functii_cale.py` says which functions with a path are still not covered.

Start: `am start -n com.hdsatelit.tv.proba/.Ecran`, with `--ez taste true` (presses keys by itself and writes KEYS DONE) and `--ez plin true` (everything the image loads;
without it the short variant: no web server, none of the board's extensions, empty lists of satellites). The journal has the tag E2A, what Enigma2 writes has E2.

## Tests
- `voie-proba`: what an Android lets an application do, and the C library of the image in it; for the emulator and for real televisions.
- `sistem/proba-masina.sh`: a real ARM kernel in a virtual machine, with the filter of Android on; `sistem/proba-2-enigma2.sh` runs Enigma2 there with `aplicatia-proba.py` as the application.
- `proba-emulator.sh`: Google's emulator.  Both are heavy: only through the common lock.
- `sistem/proba-enigma2.sh`: the whole Enigma2 with qemu-arm, no Android: channels (`plugin-proba/proba-canal.py`), or with `PROBA=proba-meniu.py` the menus of the tuners and the page of the application, or with `PROBA=proba-minute.py` one channel left on for minutes. Heavy.
- Light, on the PC: `py -3.12 -B proba-tunere.py PYTHON_FOLDER_OF_THE_IMAGE` (the tuner menus while a tuner comes and goes, with the code of the image);
  `py -3.12 proba-bara.py` (the channel bar, with the real converters of the image), `bash app-proba/proba-gazda.sh TIMEZONE.XML` (clock and language of the television).
- Reading a journal from the television: `py -3.12 -I masoara/goluri.py JOURNAL` (where the start loses its time); the lines `[timpi]` (modules, threads), `LAYER`, `MEMORY`, `KEY TO PICTURE`.
  What the package is made of: `masoara/marimea.py`.

## Texts
What our own part says to a person stands in `plugin-proba/texte.json`, {key: {language: text}}; a language that is missing gets the English text. The name of a menu in a text is the one the image shows in that language: the key in `data/menu.xml`, then its `msgstr` in `po/LANGUAGE.po` (0.8.3: in English "Standby and restart", "Full shutdown"). In `tunere_ce` each of the two lines has at most 75 letters: the list of Enigma2 does not break lines. The texts shown by the application itself (before Enigma2 draws, the notification) go from there into `app-proba/res/values*/strings.xml` by `app-proba/texte.py`, at each build. Everything else a person reads is Enigma2's own, already translated.

## Licences
radacina.c, ecran.c, the scripts and the Java code: GPL-2.0-only, ours. Enigma2: GPL-2.0. glibc: LGPL-2.1 or later (the change is made by `repara_libc.py`, published with it).
The closed programs of the maker of the receiver's board are left out by `sistem/inchise.py`, after the image's own list of licences and the files of its packages; it stops at a package without a known licence. `py -3.12 -I sistem/inchise.py WORK/rootfs.tar WORK/sistem.tar.gz` checks the finished archive by another way, and `sistem/proba-inchise.py` checks these checks. Any finished ARM image gives the system of the application this way, nothing is built again.
