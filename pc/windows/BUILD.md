# HD Satelit Windows: how to build

Version 0.8.2.1. The enigma2 source is in `enigma2/` (branch `win1112a`); the layer and the scripts that build and package the program are in `pc/windows/`. The local paths of the developer were replaced with `$HDS_RADACINA` (the folder where you put the repositories; the scripts read it from the environment).

Image commit: `332199b00af70fe5446351036e3cbf92018a823a`; tools commit: `ee9b0447d9662e6f43a5f3a8aa467ccfa45de3fc`.

HD Satelit Windows is built in MSYS2 UCRT64 with the scripts of pc/windows/win-build/ (their order is in CITESTE.md) and pc/windows/unelte-win/ (HDS_WIN_IMAGE = enigma2/, HDS_WIN_BUILD = the working folder), then Inno Setup with enigma2/win/instalator/hdsatelit.iss. 0.8.2.1: the compiled programs are the ones of 0.8.2 (enigma2 at commit c6dc1f4d85d1, the same C++ files); only Python files changed since then. They are taken from enigma2/, and the folder of the version is versiuni/0.8.2.1.
