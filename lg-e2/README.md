# HD Satelit E2 for LG televisions: the sources of the package

Version 0.8.3, made from commit 4710e13dd125.

- `webos-enigma2/`: the application for webOS. Its README.md says how the package is built from the beginning; start there.
- `android-enigma2/`: how the system of Enigma2 is made from a finished image of a receiver (shared with the application for Android, whose own part is not here).
- `tuner-retea/pc/dvbfals/`: the sources of `tuner.so`.

The image whose Enigma2 is in the package, and its build environment, are the parent of this commit: the tag of the image v0.8.2-u57 (`usr/share/hdsatelit/application-origin.json` in the package).

Licence: GPL-2.0-only (LICENSE). The licences of the other components: LICENCES.md.
