# HD Satelit OS: how to build

Version 0.8.2.3. The enigma2 source is in `enigma2/` (branch `pcx1112a`); the layer and the scripts that build and package the program are in `pc/hdspc/`. The local paths of the developer were replaced with `$HDS_RADACINA` (the folder where you put the repositories; the scripts read it from the environment).

Image commit: `10b836de16c8caa9950fbad2f01695536405e79c`; tools commit: `741ba122695f243c3d6da1e06292d095ab530509`.

HD Satelit OS 0.8.2.3 x64, MACHINE hdspc. OE-Alliance, meta-local and oe-build. Build hdsatelit-image, then compress the WIC file with xz.
