# HD Satelit Linux: how to build

Version 0.8.2.3. The enigma2 source is in `enigma2/` (branch `lnx1112a`); the layer and the scripts that build and package the program are in `pc/linux/`. The local paths of the developer were replaced with `$HDS_RADACINA` (the folder where you put the repositories; the scripts read it from the environment).

Image commit: `10b836de16c8caa9950fbad2f01695536405e79c`; tools commit: `741ba122695f243c3d6da1e06292d095ab530509`.

HD Satelit Linux 0.8.2.3 is made of the root filesystem of HD Satelit OS 0.8.2.3 built from the same enigma2/ (MACHINE hdspc) and the files of receptor/linux-desktop/ (launcher, desktop entry, the path library, the SDL of the desktop), packed as .deb and as AppImage in the order of fa_din_rootfs.sh, adauga_editor.sh, fa_deb.sh, fa_appimage.sh. The path library, the SDL and the editor are the ones of the 0.8.2 package.
