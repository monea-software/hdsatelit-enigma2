[English](README.md) · [Română](README.ro.md) · [Italiano](README.it.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md)· **Slovensky**

# HD Satelit: Enigma2 pre prijímače, media prehrávače, Windows, Linux a televízory, a tiež samostatný systém

**Verzia 0.8.2 beta**

HD Satelit je bezplatný Enigma2 obraz(image), je to aplikácia, ktorá pracuje v satelitných, káblových
alebo pozemných prijímačoch(boxoch). Inštalujete ho do prijímača a možete sledovať televíziu, programového sprievodcu, nahrávky,
titulky, rádiá a doplnky na TV a v prehliadači telfónu alebo počítača. Тo samé rozhranie pracuje aj na
media prehrávačoch, aj na počítačoch. HD Satelit vytvára Monea Software.

| Kde | Teraz |
|---|---|
| Satelitné, káblové a pozemné prijímače | mnoho modelov od Vu+, Dreambox, Zgemma, Octagon, Amiko, GigaBlue, Qviart, AB-COM a iných výrobcov: väčšinou beta, alfa pre ostatné ([zoznam prijímačov](https://stb.hdsatelit.com/en/receptoare/)) |
| Media prehrávače a TV-boxy | alfa: GT Media GT Combo C20, STARNET Twin 4000, XConn X-Cyber; v príprave: HK1 BOX S905X3, HK1 RBOX R1, Mecool K5 |
| Windows | alfa ([HD Satelit pre PC](https://stb.hdsatelit.com/en/pc/)) |
| Linux | alfa ([HD Satelit pre PC](https://stb.hdsatelit.com/en/pc/)) |
| HD Satelit OS, samostatný systém pre počítače | v príprave |
| Тelevízory (Android TV, Google TV) | [HD Satelit Mirror](https://stb.hdsatelit.com/en/televizor/), alfa; plný HD Satelit pre televízory, v príprave |

Beta: pracuje, testovanie pokračuje, preto sú možné chyby/nedostatky. Alfa: iba pre testerov, testovanie začalo. V príprave: nič na stiahnutie.

## Stiahnutie

Stránky pre tieto súbory sú v angličtine.

- **Pre váš prijímač:** nájdite model v [zoznam prijímačov](https://stb.hdsatelit.com/en/receptoare/). Tam vidno v akom štádiu je každý z nich,
  а na stránke modelu je obraz a inštalačné kroky.
- **Pre Windows a Linux:** [HD Satelit pre PC](https://stb.hdsatelit.com/en/pc/).
- **Ktoré modely majú novú verziu:** [zoznam vydaní](https://stb.hdsatelit.com/en/lansare/).
- **Všetko o obraze:** webstránka [stb.hdsatelit.com](https://stb.hdsatelit.com/en/).

## Pomoc a fórum

- [OnLine pomoc](https://stb.hdsatelit.com/en/ajutor/) (anglicky) objasňuje káždý obrázok prijímača a každú stránku webinterfejsu.
- Na [fórume](https://stb.hdsatelit.com/forum/) je možné položiť otázku, opísať problémy a ponúknuť zmeny. Píšete vo svojom jazyku, a ostaný
  čítajú vo svojom. Prosím uvádajte tiež model prijímača a verziu obrazu.

## Pre vývojárov

Čo sa nachádza v tomto repozitáry, ako sa vytvára obraz a aká je u neho licencia (GNU GPL, verzia 2), je napísané po
[anglicky](README.md#for-developers). Kontakt: contact@hdsatelit.com

## What is in this repository

| Folder | Contents |
|---|---|
| `enigma2/` | the image code: enigma2 and the HD Satelit modules (recipe `enigma2-hdsatelit`) |
| `meta-local/` | the HD Satelit OpenEmbedded layer: distro `hdsatelit`, image `hdsatelit-image` and the other recipes |
| `skin/usr/` | the HDSatelit skin (recipe `hdsatelit-skin`) |
| `pc/` | only on the tags of the programs for computers: how they are built and their third-party components |
| `android-mirror/` | HD Satelit Mirror, the app for Android TV and Google TV: its source and how to build it ([README](android-mirror/README.md)) |

The branch `main` has the newest published code of the image and, in `meta-local/`, the build layers of all the published
models together, each file at its newest version. The git tree of the `enigma2/` folder is `fabd12322f1e2238c340c3cbcff74fc21c34c1fb`,
the same as the one that was built (`git rev-parse HEAD:enigma2`). Every published build has its own tag, with exactly
the files it was made from. The table [Published models and variants](#published-models-and-variants),
at the end of this page, says which tag belongs to which model: to build a model exactly as it was published, start from its tag and from the README there.

## Building

On Linux, Ubuntu 24.04 (or a container running it), with the packages listed at the end of this section, the
`en_US.UTF-8` locale and `/bin/sh` linked to `bash`. The example below is for the Amiko Viper 4K V20:
machine `u57`, image name `viper4kv20`; step 2 says how to choose another receiver. Memory:
the web browser (WPE WebKit) was compiled with 8 threads in about 22 GB.

1. The OE-Alliance build environment, branch `6.0`, at the commit that was used:

   ```
   git clone -b 6.0 https://github.com/oe-alliance/build-enviroment.git
   cd build-enviroment
   git checkout 1535ababccf743f9936117cee074ce1863fc829f
   git submodule update --init --recursive
   ```

   The submodule commits used for the build:

   | Submodule | Commit |
   |---|---|
   | `bitbake` | `1763256342ae4d7f8028e8222400c6fc8c24d4a3` |
   | `meta-oe-alliance` | `87fb81188909919291203c000561328eff2468ef` |
   | `meta-openembedded` | `533d0a63ac2a38e77746e32458e09461f12737b6` |
   | `meta-qt5.15` | `1da7e2dd0b88ad95e4e3bab84d765d4f7efdb6e9` |
   | `openembedded-core` | `ae5cafacec8e99c5a27fa5b3b378eefc595910ef` |

2. The HD Satelit layer in place of `meta-local`, then the build folder (`builds/hdsatelit/release/u57`):

   ```
   rm -rf meta-local
   cp -a /path/to/hdsatelit-enigma2/meta-local meta-local
   make MACHINEBUILD=viper4kv20 DISTRO=hdsatelit init
   ```

   For another receiver, use its machine instead of `MACHINEBUILD=viper4kv20`, for example `make MACHINE=dm820 DISTRO=hdsatelit init`
   (the build folder is then `builds/hdsatelit/release/dm820`). The recipes of the other manufacturers in `meta-local/` are
   skipped by the BBMASK in `conf/distro/hdsatelit.conf` when their OE-Alliance layer is not in `bblayers.conf`.

   `make init` may print "Remote branch HEAD not found" and "distro-versions repo not available, using fallback
   versions": both are harmless. It sets `BB_NUMBER_THREADS` and `PARALLEL_MAKE` in `site.conf` (in the root of the
   environment) to the number of processors; with less than ~3 GB of memory per thread, lower them there (we built
   with 8).

3. The local sources the recipes expect: `enigma2-hdsatelit` takes the code from the git repository
   `/hds/hdsatelit-image`, branch `main`, and `hdsatelit-skin` takes the skin from `/hds/skin`:

   ```
   sudo mkdir -p /hds && sudo chown "$USER" /hds
   cp -a /path/to/hdsatelit-enigma2/skin/usr /hds/skin
   cp -a /path/to/hdsatelit-enigma2/enigma2 /hds/hdsatelit-image
   cd /hds/hdsatelit-image
   git init -b main
   git config user.name "HD Satelit"
   git config user.email build@hdsatelit.invalid
   git add -A -f
   GIT_COMMITTER_DATE="2027-01-01 07:07:34 +0200" git commit -m "HD Satelit 0.8.2"
   ```

   `-f` also adds the files that the code's `.gitignore` would skip; `git config` is only there so that `git commit`
   works on a system without a git identity (the name does not go into the image). The commit date goes into `/etc/image-version`
   (the version shown on the receiver); with the date above it comes out the same as in the published image.

4. The build:

   ```
   cd /path/to/build-enviroment/builds/hdsatelit/release/u57
   source env.source
   bitbake hdsatelit-image
   ```

   The result: `tmp/deploy/images/u57/hdsatelit-0.8.2-viper4kv20-<date>_mmc.zip`.

The receiver manufacturer's components (in the example, the Dinobot drivers and libraries) are closed binary archives. The OE-Alliance
recipes download them during the build; they are not in this repository.

The Ubuntu packages used for the build:

```
apt-get install -y python3-html5lib autoconf automake bison bzip2 chrpath cmake coreutils cpio curl cvs debianutils default-jre default-jre-headless diffstat flex g++ gawk gcc gcc-12 gcc-multilib g++-multilib gettext git gzip help2man info iputils-ping java-common libc6-dev libc6-dev-i386 libglib2.0-dev libncurses-dev libperl4-corelibs-perl libproc-processtable-perl libsdl1.2-dev libserf-dev libtool libxml2-utils make ncurses-bin patch perl pkg-config psmisc python3 python3-git python3-jinja2 python3-pexpect python3-pip python3-setuptools quilt socat sshpass subversion tar texi2html texinfo unzip wget xsltproc xterm xz-utils zip zlib1g-dev zstd fakeroot lz4 git-lfs file locales
```

## License

The code in `enigma2/` is licensed under the GNU GPL, version 2 (GPL-2.0-only); the license text is in
[LICENSE](LICENSE). It starts from the enigma2 source code published by Dream Multimedia at the state of
14 September 2011, derived under the GPLv2 as the original license of that version allows. Details in
[enigma2/LICENSE](enigma2/LICENSE), the original text in [enigma2/LICENSE.original-2011](enigma2/LICENSE.original-2011),
the authors in [enigma2/AUTHORS](enigma2/AUTHORS) and [enigma2/CREDITS](enigma2/CREDITS).

Each recipe in `meta-local/` states its license (`LICENSE = ...`); the third-party programs brought in by the recipes
keep their own licenses.
The HD Satelit components `hdsatelit-sigla-dreambox`, `hdsatelit-bootlogo`, `hdsatelit-netguard`, `hdsatelit-noduri`, `hdsatelit-opensubtitles`, `hdsatelit-partea-doua`, `hdsatelit-pornire-stick`, `hdsatelit-radacina-usb`, `hdsatelit-sigla-animata`, `hdsatelit-skin` and `hdsatelit-watchdog` are published under the GPLv2 license, like the rest of the image
(decision of 23.10.2026). The recipes of version 0.8.2 still say `LICENSE = "CLOSED"`; this is corrected in the
next version. Likewise, the note in [enigma2/README.md](enigma2/README.md) that the HDSatelit skin is "declared closed
for now" no longer applies: the skin, in `skin/` and in `enigma2/HDSatelit/`, is under the GPLv2.
The closed files brought in by `ssv6051-firmware` and `hk1rboxr1-ddr` belong to the chip manufacturers. They are not under the
GPLv2: they are used as they are, without source code.

"Enigma" and "Dreambox" are trademarks of Dream Property GmbH. HD Satelit is an independent project, not affiliated
with Dream Multimedia or with the receiver manufacturers.

## Contact

contact@hdsatelit.com

<!-- HDS-MODELE:inceput -->

## Published models and variants

| Key | Machine | Tag | Image | Layer |
|---|---|---|---|---|
| `8100s` | `8100s` | `v0.8.2-mbmini-r2` | `90f38edf1eb7` | `6282c6fada45` |
| `amikoalien` | `amikoalien` | `v0.8.2-amikoalien` | `90f38edf1eb7` | `c785eb1b8e10` |
| `atevio7500` | `atevio7500` | `v0.8.2-skylink7111-usb` | `90f38edf1eb7` | `62c36d1802d2` |
| `atevio7500-usb` | `atevio7500-usb` | `v0.8.2-skylink7111-usb` | `90f38edf1eb7` | `62c36d1802d2` |
| `ax51` | `ax51` | `v0.8.2-mbmini-r2` | `90f38edf1eb7` | `6282c6fada45` |
| `bre2ze4k` | `bre2ze4k` | `v0.8.2-mbmini-r2` | `90f38edf1eb7` | `6282c6fada45` |
| `dagsmv200` | `dagsmv200` | `v0.8.2-dagsmv200` | `aab6d9be0841` | `a931953073fb` |
| `dinobot4kmini` | `dinobot4kmini` | `v0.8.2-u53` | `9f291fee2986` | `06197866e049` |
| `dm500hd` | `dm500hd` | `v0.8.2-dm800-usb` | `90f38edf1eb7` | `cbe3700d461c` |
| `dm500hd-nand` | `dm500hd-nand` | `v0.8.1-strat-57be9cd1a693` | `f378e3981e2e` | `57be9cd1a693` |
| `dm520` | `dm520` | `v0.8.2-dm800-usb` | `90f38edf1eb7` | `cbe3700d461c` |
| `dm7080` | `dm7080` | `v0.8.2-dm7080` | `90f38edf1eb7` | `4a096ab67ab1` |
| `dm800` | `dm800` | `v0.8.2-dm800-usb` | `90f38edf1eb7` | `cbe3700d461c` |
| `dm8000` | `dm8000` | `v0.8.2-dm800-usb` | `90f38edf1eb7` | `cbe3700d461c` |
| `dm800se` | `dm800se` | `v0.8.2-dm800-usb` | `90f38edf1eb7` | `cbe3700d461c` |
| `dm800se-nand` | `dm800se-nand` | `v0.8.1-strat-57be9cd1a693` | `f378e3981e2e` | `57be9cd1a693` |
| `dm800sev2` | `dm800sev2` | `v0.8.2-dm800sev2-r2` | `90f38edf1eb7` | `d4f97102eb94` |
| `dm820` | `dm820` | `v0.8.2-dm7080` | `90f38edf1eb7` | `4a096ab67ab1` |
| `dm900` | `dm900` | `v0.8.2-strat-f3c3282ba853` | `90f38edf1eb7` | `f3c3282ba853` |
| `dm920` | `dm920` | `v0.8.2-strat-f3c3282ba853` | `90f38edf1eb7` | `f3c3282ba853` |
| `dreamone` | `dreamone` | `v0.8.2-vuzero4k` | `c90c7a7051ce` | `ad9d9f4d4980` |
| `dreamtwo` | `dreamtwo` | `v0.8.2-vuzero4k` | `c90c7a7051ce` | `ad9d9f4d4980` |
| `dual` | `dual` | `v0.8.2-dagsmv200` | `aab6d9be0841` | `a931953073fb` |
| `e4hdultra` | `e4hdultra` | `v0.8.2-mbmini-r2` | `90f38edf1eb7` | `6282c6fada45` |
| `enigma2-plugin-systemplugins-serviceapp` | `enigma2-plugin-systemplugins-serviceapp` | `v0.8.2-serviceapp-vuduo2` | `c90c7a7051ce` | `8b287fbd2782` |
| `et1x000` | `et1x000` | `v0.8.2-gi11000` | `90f38edf1eb7` | `34546d6c3dc9` |
| `formuler1` | `formuler1` | `v0.8.2-formuler1` | `90f38edf1eb7` | `401a370fa99d` |
| `fulanspark` | `fulanspark` | `v0.8.2-fulanspark` | `90f38edf1eb7` | `33174d2e2bf9` |
| `gb7252` | `gb7252` | `v0.8.2-dm800-usb` | `90f38edf1eb7` | `cbe3700d461c` |
| `gb72604` | `gb72604` | `v0.8.2-dm800-usb` | `90f38edf1eb7` | `cbe3700d461c` |
| `gbmv200` | `gbmv200` | `v0.8.2-gbtrio4kpro` | `aab6d9be0841` | `79318b0041d9` |
| `gbquad4k` | `gbquad4k` | `v0.8.2-gbquad4k` | `90f38edf1eb7` | `770d8820949b` |
| `gbquad4kpro` | `gbquad4kpro` | `v0.8.2-dm800-usb` | `90f38edf1eb7` | `cbe3700d461c` |
| `gbtrio4k` | `gbtrio4k` | `v0.8.2-gbtrio4k` | `aab6d9be0841` | `c5421963893a` |
| `gbtrio4kpro` | `gbtrio4kpro` | `v0.8.2-gbtrio4kpro` | `aab6d9be0841` | `79318b0041d9` |
| `gbue4k` | `gbue4k` | `v0.8.2-gbquad4k` | `90f38edf1eb7` | `770d8820949b` |
| `gbx34k` | `gbx34k` | `v0.8.2-dm800-usb` | `90f38edf1eb7` | `cbe3700d461c` |
| `gi11000` | `gi11000` | `v0.8.2-gi11000` | `90f38edf1eb7` | `34546d6c3dc9` |
| `gis8120` | `gis8120` | `v0.8.2-amikoalien` | `90f38edf1eb7` | `c785eb1b8e10` |
| `gtcombo` | `gtcombo` | `v0.8.2-gtcombo-r2` | `c90c7a7051ce` | `b7bfce284605` |
| `gtx-rc-keymap` | `gtx-rc-keymap` | `v0.8.2-strat-75561a9cddc8-r2` | `6c607da92e6c` | `75561a9cddc8` |
| `gtx-unisoc` | `gtx-unisoc` | `v0.8.2-strat-75561a9cddc8-r2` | `6c607da92e6c` | `75561a9cddc8` |
| `gtxcombo` | `gtxcombo` | `v0.8.2-gtxcombo` | `90f38edf1eb7` | `606168eedb77` |
| `h11` | `h11` | `v0.8.2-h11-r2` | `41fa2e8f09cd` | `753205cf1594` |
| `h17` | `h17` | `v0.8.2-dm800-usb` | `90f38edf1eb7` | `cbe3700d461c` |
| `h3` | `h3` | `v0.8.2-zgemmah2s` | `90f38edf1eb7` | `19f9a703ca4f` |
| `h7` | `h7` | `v0.8.2-vuzero4k` | `c90c7a7051ce` | `ad9d9f4d4980` |
| `h8` | `h8` | `v0.8.2-viper4kv20-r2` | `9f291fee2986` | `b69c082661d7` |
| `h8se` | `h8se` | `v0.8.2-zgemmah8se-r2` | `9f291fee2986` | `1058141e4b1b` |
| `h9combo` | `h9combo` | `v0.8.2-protek4kx2` | `9f291fee2986` | `b67c6fb831f0` |
| `h9combose` | `h9combose` | `v0.8.2-protek4kx2` | `9f291fee2986` | `b67c6fb831f0` |
| `h9se` | `h9se` | `v0.8.2-protek4kx2` | `9f291fee2986` | `b67c6fb831f0` |
| `hd51` | `hd51` | `v0.8.2-mbmini-r2` | `90f38edf1eb7` | `6282c6fada45` |
| `hds-ceas-pornire` | `hds-ceas-pornire` | `v0.8.2-strat-75561a9cddc8-r2` | `6c607da92e6c` | `75561a9cddc8` |
| `hds-xcyber-radio` | `hds-xcyber-radio` | `v0.8.2-strat-75561a9cddc8-r2` | `6c607da92e6c` | `75561a9cddc8` |
| `hitube4k` | `hitube4k` | `v0.8.2-hitube4k` | `9f291fee2986` | `c54b96892114` |
| `hitube4kplus` | `hitube4kplus` | `v0.8.2-hitube4kplus` | `9f291fee2986` | `6282c6fada45` |
| `hitube4kpro` | `hitube4kpro` | `v0.8.2-hitube4kplus` | `9f291fee2986` | `6282c6fada45` |
| `hk1rboxr1` | `hk1rboxr1` | `v0.8.2-hk1rboxr1` | `3aec6f7ce6f8` | `36fbf28e7f28` |
| `inihde` | `inihde` | `v0.8.2-mbmini-r2` | `90f38edf1eb7` | `6282c6fada45` |
| `lc` | `lc` | `v0.8.2-zgemmah2s` | `90f38edf1eb7` | `19f9a703ca4f` |
| `mbmini` | `mbmini` | `v0.8.2-mbmini-r2` | `90f38edf1eb7` | `6282c6fada45` |
| `multibox` | `multibox` | `v0.8.2-strat-c50f6f02cd85` | `1ddd1a3f7375` | `c50f6f02cd85` |
| `multiboxpro` | `multiboxpro` | `v0.8.2-novaler4kpro-r2` | `1ddd1a3f7375` | `1dc7efe29df5` |
| `multiboxse` | `multiboxse` | `v0.8.2-strat-c50f6f02cd85` | `1ddd1a3f7375` | `c50f6f02cd85` |
| `mutant51` | `mutant51` | `v0.8.2-mbmini-r2` | `90f38edf1eb7` | `6282c6fada45` |
| `novaler4k` | `novaler4k` | `v0.8.2-strat-c50f6f02cd85` | `1ddd1a3f7375` | `c50f6f02cd85` |
| `novaler4kpro` | `novaler4kpro` | `v0.8.2-novaler4kpro-r2` | `1ddd1a3f7375` | `1dc7efe29df5` |
| `novaler4kse` | `novaler4kse` | `v0.8.2-strat-c50f6f02cd85` | `1ddd1a3f7375` | `c50f6f02cd85` |
| `og2s4k` | `og2s4k` | `v0.8.2-og2s4k` | `aab6d9be0841` | `6a544e28e10f` |
| `osmini4k` | `osmini4k` | `v0.8.2-osmini4k` | `90f38edf1eb7` | `e4a93c378871` |
| `osmio4k` | `osmio4k` | `v0.8.2-osmini4k` | `90f38edf1eb7` | `e4a93c378871` |
| `osmio4kplus` | `osmio4kplus` | `v0.8.2-osmini4k` | `90f38edf1eb7` | `e4a93c378871` |
| `protek4kx2` | `protek4kx2` | `v0.8.2-protek4kx2` | `9f291fee2986` | `b67c6fb831f0` |
| `pulse4k` | `pulse4k` | `v0.8.2-pulse4kmini` | `9f291fee2986` | `5cc59aed7f93` |
| `pulse4kmini` | `pulse4kmini` | `v0.8.2-pulse4kmini` | `9f291fee2986` | `5cc59aed7f93` |
| `sf8008` | `sf8008` | `v0.8.2-strat-51544cb2eb13` | `aab6d9be0841` | `51544cb2eb13` |
| `sf8008m` | `sf8008m` | `v0.8.2-strat-51544cb2eb13` | `aab6d9be0841` | `51544cb2eb13` |
| `sh1` | `sh1` | `v0.8.2-zgemmah2s` | `90f38edf1eb7` | `19f9a703ca4f` |
| `skylink7111` | `skylink7111` | `v0.8.2-skylink7111-usb` | `90f38edf1eb7` | `62c36d1802d2` |
| `skylink7111-usb` | `skylink7111-usb` | `v0.8.2-skylink7111-usb` | `90f38edf1eb7` | `62c36d1802d2` |
| `spark` | `spark` | `v0.8.2-fulanspark` | `90f38edf1eb7` | `33174d2e2bf9` |
| `spark7162` | `spark7162` | `v0.8.2-amikoalien` | `90f38edf1eb7` | `c785eb1b8e10` |
| `spiderx4k` | `spiderx4k` | `v0.8.2-spiderx4k` | `559032092613` | `cdaf945d56a1` |
| `starnet-twin4000` | `starnet-twin4000` | `v0.8.2-starnet-twin4000-r2` | `c90c7a7051ce` | `6925a2fc1489` |
| `starnet_twin4000` | `starnet_twin4000` | `v0.8.2-starnet-twin4000-r2` | `c90c7a7051ce` | `6925a2fc1489` |
| `u53` | `u53` | `v0.8.2-u53` | `9f291fee2986` | `06197866e049` |
| `u55` | `u55` | `v0.8.2-hitube4k` | `9f291fee2986` | `c54b96892114` |
| `u57` | `u57` | `v0.8.2-hitube4kplus` | `9f291fee2986` | `6282c6fada45` |
| `u571` | `u571` | `v0.8.2-zgemmah9combo` | `9f291fee2986` | `cbe3700d461c` |
| `ustym4kpro` | `ustym4kpro` | `v0.8.2-strat-51544cb2eb13` | `aab6d9be0841` | `51544cb2eb13` |
| `ustym4ks2ottx` | `ustym4ks2ottx` | `v0.8.2-ustym4ks2ottx` | `aab6d9be0841` | `bc150b2806f8` |
| `viper4k` | `viper4k` | `v0.8.2-viper4k` | `aab6d9be0841` | `019910b61160` |
| `viper4kv20` | `viper4kv20` | `v0.8.2-viper4kv20-r2` | `9f291fee2986` | `b69c082661d7` |
| `viper4kv30` | `viper4kv30` | `v0.8.2-viper4kv30` | `9f291fee2986` | `9f03c99bb820` |
| `viper4kv40` | `viper4kv40` | `v0.8.2-zgemmah9combo` | `9f291fee2986` | `cbe3700d461c` |
| `vuduo2` | `vuduo2` | `v0.8.2-vuzero4k` | `c90c7a7051ce` | `ad9d9f4d4980` |
| `vuduo4k` | `vuduo4k` | `v0.8.2-vuzero4k` | `c90c7a7051ce` | `ad9d9f4d4980` |
| `vuduo4klite` | `vuduo4klite` | `v0.8.2-dm800-usb` | `90f38edf1eb7` | `cbe3700d461c` |
| `vuduo4kse` | `vuduo4kse` | `v0.8.2-sf8008` | `c90c7a7051ce` | `6fef39070d3c` |
| `vusolo` | `vusolo` | `v0.8.2-dm800-usb` | `90f38edf1eb7` | `cbe3700d461c` |
| `vusolo-nand` | `vusolo-nand` | `v0.8.2-vusolo` | `90f38edf1eb7` | `06875734021d` |
| `vusolo2` | `vusolo2` | `v0.8.2-vusolo2` | `90f38edf1eb7` | `7cf221030d2e` |
| `vusolo2-usb` | `vusolo2-usb` | `v0.8.2-vusolo2` | `90f38edf1eb7` | `7cf221030d2e` |
| `vusolo4k` | `vusolo4k` | `v0.8.2-vuzero4k` | `c90c7a7051ce` | `ad9d9f4d4980` |
| `vusolose` | `vusolose` | `v0.8.2-dm800-usb` | `90f38edf1eb7` | `cbe3700d461c` |
| `vusolose-usb` | `vusolose-usb` | `v0.8.2-dm800-usb` | `90f38edf1eb7` | `cbe3700d461c` |
| `vuultimo4k` | `vuultimo4k` | `v0.8.2-vuzero4k` | `c90c7a7051ce` | `ad9d9f4d4980` |
| `vuuno4k` | `vuuno4k` | `v0.8.2-dm800-usb` | `90f38edf1eb7` | `cbe3700d461c` |
| `vuuno4kse` | `vuuno4kse` | `v0.8.2-vuzero4k` | `c90c7a7051ce` | `ad9d9f4d4980` |
| `vuzero` | `vuzero` | `v0.8.2-vusolo2` | `90f38edf1eb7` | `7cf221030d2e` |
| `vuzero-usb` | `vuzero-usb` | `v0.8.2-vusolo2` | `90f38edf1eb7` | `7cf221030d2e` |
| `vuzero4k` | `vuzero4k` | `v0.8.2-vuzero4k` | `c90c7a7051ce` | `ad9d9f4d4980` |
| `x96mini` | `x96mini` | `v0.8.2-x96mini` | `56336ac3658b` | `eb5147f04d04` |
| `xcyber` | `xcyber` | `v0.8.2-xcyber` | `c90c7a7051ce` | `e04f8b54ed55` |
| `zgemmah11s` | `zgemmah11s` | `v0.8.2-h11-r2` | `41fa2e8f09cd` | `753205cf1594` |
| `zgemmah17combo` | `zgemmah17combo` | `v0.8.2-dm800-usb` | `90f38edf1eb7` | `cbe3700d461c` |
| `zgemmah17twin` | `zgemmah17twin` | `v0.8.2-dm800-usb` | `90f38edf1eb7` | `cbe3700d461c` |
| `zgemmah2s` | `zgemmah2s` | `v0.8.2-zgemmah2s` | `90f38edf1eb7` | `19f9a703ca4f` |
| `zgemmah7` | `zgemmah7` | `v0.8.2-vuzero4k` | `c90c7a7051ce` | `ad9d9f4d4980` |
| `zgemmah82hplus` | `zgemmah82hplus` | `v0.8.2-viper4kv20-r2` | `9f291fee2986` | `b69c082661d7` |
| `zgemmah8se` | `zgemmah8se` | `v0.8.2-zgemmah8se-r2` | `9f291fee2986` | `1058141e4b1b` |
| `zgemmah92hse` | `zgemmah92hse` | `v0.8.2-protek4kx2` | `9f291fee2986` | `b67c6fb831f0` |
| `zgemmah9combo` | `zgemmah9combo` | `v0.8.2-protek4kx2` | `9f291fee2986` | `b67c6fb831f0` |
| `zgemmah9twinse` | `zgemmah9twinse` | `v0.8.2-protek4kx2` | `9f291fee2986` | `b67c6fb831f0` |
| `zgemmaslc` | `zgemmaslc` | `v0.8.2-zgemmah2s` | `90f38edf1eb7` | `19f9a703ca4f` |
| `zgemmass` | `zgemmass` | `v0.8.2-zgemmah2s` | `90f38edf1eb7` | `19f9a703ca4f` |

<!-- HDS-MODELE:sfarsit -->

<!-- HDS-ARBORI:inceput -->

## Published trees

| Directory | Git tree |
|---|---|
| `enigma2` | `fabd12322f1e2238c340c3cbcff74fc21c34c1fb` |
| `meta-local` | `cfab85cde6ad99b44c0e26d9eb69c3b6df3b0e2f` |
| `skin/usr` | `b33199b01111dfbaa4c47c74e856a092a3134782` |

`git rev-parse HEAD:enigma2`

<!-- HDS-ARBORI:sfarsit -->
