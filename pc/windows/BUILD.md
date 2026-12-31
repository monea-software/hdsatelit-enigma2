# HD Satelit Windows: how to build

Version 0.8.2.3. The enigma2 source is in `enigma2/` (branch `win1112a`); the layer and the scripts that build and package the program are in `pc/windows/`. The local paths of the developer were replaced with `$HDS_RADACINA` (the folder where you put the repositories; the scripts read it from the environment).

Image commit: `6efc77490ae6a9b5daf957fe031f19e672db7929`; tools commit: `ee9b0447d9662e6f43a5f3a8aa467ccfa45de3fc`.

HD Satelit Windows is built in MSYS2 UCRT64 with the scripts of pc/windows/win-build/ (their order is in CITESTE.md) and pc/windows/unelte-win/ (HDS_WIN_IMAGE = enigma2/, HDS_WIN_BUILD = the working folder), then Inno Setup with enigma2/win/instalator/hdsatelit.iss. 0.8.2.3: enigma2.exe was compiled again from enigma2/ (the C++ files of lib/base, lib/dvb and lib/service that changed for scrambled channels with a tuner of the computer); the libraries are the ones of 0.8.2. The Python files, the translations (po/), the launcher and the installer are taken from enigma2/: the launcher is made with windres and gcc -O1 -s -mwindows from win/launcher (texte.h comes from texte.py), the language packages with pc/windows/unelte-win/limbi_feed_windows.py. The folder of the version is versiuni/0.8.2.3; it also holds the launcher (lansator/HDSatelit.exe), for the update from the menu.
