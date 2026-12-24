# HD Satelit 0.8.2 beta pentru Amiko Viper 4K V20

Sursa imaginii Enigma2 HD Satelit 0.8.2 (beta) pentru receptorul de satelit Amiko Viper 4K V20, făcută de Monea
Software pentru HD Satelit. Interfața e enigma2 pe Python 3, cu skinul HDSatelit și interfața web proprie.

Imaginea gata construită și pașii de instalare de pe stick: https://stb.hdsatelit.com/receptoare/amiko-viper-4k-v20/

[English below](#hd-satelit-082-beta-for-the-amiko-viper-4k-v20)

## Ce e în depozit

| Dosarul | Ce conține |
|---|---|
| `enigma2/` | codul imaginii: enigma2 și modulele HD Satelit (rețeta `enigma2-hdsatelit`) |
| `meta-local/` | stratul OpenEmbedded HD Satelit: distribuția `hdsatelit`, imaginea `hdsatelit-image` și celelalte rețete |
| `skin/usr/` | skinul HDSatelit (rețeta `hdsatelit-skin`) |

Sunt fișierele din care s-a construit versiunea 0.8.2. Arborele git al dosarului `enigma2/` este
`a6476b33ce2e0ff64b6ecc0889ab6466a8712b92`, același cu cel construit (`git rev-parse HEAD:enigma2`). Depozitul are câte un comit pe versiune.

## Construirea

Pe Linux, Ubuntu 24.04 (sau un container cu el), cu pachetele de la sfârșitul secțiunii, cu localizarea
`en_US.UTF-8` și cu `/bin/sh` legat la `bash`. Receptorul: mașina `u57`, numele imaginii `viper4kv20`. Memoria:
navigatorul web (WPE WebKit) s-a compilat cu 8 fire în aproximativ 22 GB.

1. Mediul de construire OE-Alliance, ramura `6.0`, la comiterea folosită:

   ```
   git clone -b 6.0 https://github.com/oe-alliance/build-enviroment.git
   cd build-enviroment
   git checkout 1535ababccf743f9936117cee074ce1863fc829f
   git submodule update --init --recursive
   ```

   Comiterile submodulelor la construire:

   | Submodulul | Comiterea |
   |---|---|
   | `bitbake` | `1763256342ae4d7f8028e8222400c6fc8c24d4a3` |
   | `meta-oe-alliance` | `87fb81188909919291203c000561328eff2468ef` |
   | `meta-openembedded` | `533d0a63ac2a38e77746e32458e09461f12737b6` |
   | `meta-qt5.15` | `1da7e2dd0b88ad95e4e3bab84d765d4f7efdb6e9` |
   | `openembedded-core` | `ae5cafacec8e99c5a27fa5b3b378eefc595910ef` |

2. Stratul HD Satelit în locul lui `meta-local`, apoi dosarul de construire (`builds/hdsatelit/release/u57`):

   ```
   rm -rf meta-local
   cp -a /calea/spre/hdsatelit-enigma2/meta-local meta-local
   make MACHINEBUILD=viper4kv20 DISTRO=hdsatelit init
   ```

   Pentru alt receptor pui mașina lui în locul lui `MACHINEBUILD=viper4kv20`, de pildă `make MACHINE=dm820 DISTRO=hdsatelit init`
   (dosarul de construire e atunci `builds/hdsatelit/release/dm820`). Rețetele celorlalți producători din `meta-local/` le
   sare singur BBMASK-ul din `conf/distro/hdsatelit.conf`, când stratul lor OE-Alliance nu e în `bblayers.conf`.

   `make init` poate scrie „Remote branch HEAD not found” și „distro-versions repo not available, using fallback
   versions”: sunt fără urmări. El pune în `site.conf` (în rădăcina mediului) `BB_NUMBER_THREADS` și `PARALLEL_MAKE`
   cât numărul de procesoare; cu mai puțin de ~3 GB de memorie pe fir, coboară-le acolo (noi am construit cu 8).

3. Sursele locale cerute de rețete: `enigma2-hdsatelit` ia codul din depozitul git `/hds/hdsatelit-image`, ramura
   `main`, iar `hdsatelit-skin` ia skinul din `/hds/skin`:

   ```
   sudo mkdir -p /hds && sudo chown "$USER" /hds
   cp -a /calea/spre/hdsatelit-enigma2/skin/usr /hds/skin
   cp -a /calea/spre/hdsatelit-enigma2/enigma2 /hds/hdsatelit-image
   cd /hds/hdsatelit-image
   git init -b main
   git config user.name "HD Satelit"
   git config user.email build@hdsatelit.invalid
   git add -A -f
   GIT_COMMITTER_DATE="2026-12-24 01:15:59 +0200" git commit -m "HD Satelit 0.8.2"
   ```

   `-f` adaugă și fișierele pe care `.gitignore` din cod le-ar sări; `git config` e numai pentru `git commit` pe un
   sistem fără nume git (numele nu intră în imagine). Data comiterii intră în `/etc/image-version`
   (versiunea arătată pe receptor); cu data de mai sus iese la fel ca în imaginea publicată.

4. Construirea:

   ```
   cd /calea/spre/build-enviroment/builds/hdsatelit/release/u57
   source env.source
   bitbake hdsatelit-image
   ```

   Rezultatul: `tmp/deploy/images/u57/hdsatelit-0.8.2-viper4kv20-<data>_mmc.zip`.

Componentele fabricantului receptorului (driverele și bibliotecile Dinobot) sunt arhive binare închise. Le descarcă
rețetele OE-Alliance la construire; nu sunt în acest depozit.

Pachetele Ubuntu folosite pentru construire:

```
apt-get install -y python3-html5lib autoconf automake bison bzip2 chrpath cmake coreutils cpio curl cvs debianutils default-jre default-jre-headless diffstat flex g++ gawk gcc gcc-12 gcc-multilib g++-multilib gettext git gzip help2man info iputils-ping java-common libc6-dev libc6-dev-i386 libglib2.0-dev libncurses-dev libperl4-corelibs-perl libproc-processtable-perl libsdl1.2-dev libserf-dev libtool libxml2-utils make ncurses-bin patch perl pkg-config psmisc python3 python3-git python3-jinja2 python3-pexpect python3-pip python3-setuptools quilt socat sshpass subversion tar texi2html texinfo unzip wget xsltproc xterm xz-utils zip zlib1g-dev zstd fakeroot lz4 git-lfs file locales
```

## Licența

Codul din `enigma2/` are licența GNU GPL, versiunea 2 (GPL-2.0-only); textul licenței e în [LICENSE](LICENSE). El
pornește din sursa enigma2 publicată de Dream Multimedia în starea din 14 septembrie 2011, derivată sub GPLv2 așa cum
permite licența originală a acelei versiuni. Detalii în [enigma2/LICENSE](enigma2/LICENSE), textul original în
[enigma2/LICENSE.original-2011](enigma2/LICENSE.original-2011), autorii în [enigma2/AUTHORS](enigma2/AUTHORS) și
[enigma2/CREDITS](enigma2/CREDITS).

Fiecare rețetă din `meta-local/` are licența scrisă în ea (`LICENSE = ...`); programele altora aduse de rețete au
licența lor.
Componentele HD Satelit `hdsatelit-sigla-dreambox`, `hdsatelit-bootlogo`, `hdsatelit-netguard`, `hdsatelit-noduri`, `hdsatelit-opensubtitles`, `hdsatelit-partea-doua`, `hdsatelit-pornire-stick`, `hdsatelit-radacina-usb`, `hdsatelit-sigla-animata`, `hdsatelit-skin`, `hdsatelit-watchdog`, `ssv6051-firmware` și `hk1rboxr1-ddr` sunt publicate sub licența GPLv2, ca restul imaginii (hotărârea din
23.10.2026). În rețetele versiunii 0.8.2 scrie încă `LICENSE = "CLOSED"`; se corectează în versiunea următoare.
Tot așa, nota din [enigma2/README.md](enigma2/README.md) după care skinul HDSatelit e „declarat deocamdată închis” nu
mai e valabilă: skinul, din `skin/` și din `enigma2/HDSatelit/`, e sub GPLv2.

„Enigma” și „Dreambox” sunt mărci ale Dream Property GmbH. HD Satelit e un proiect independent, fără legătură cu
Dream Multimedia sau cu fabricantul receptorului.

## Contact

contact@hdsatelit.com

---

# HD Satelit 0.8.2 beta for the Amiko Viper 4K V20

Source code of the HD Satelit Enigma2 image 0.8.2 (beta) for the Amiko Viper 4K V20 satellite receiver, made by
Monea Software for HD Satelit. The user interface is enigma2 on Python 3, with the HDSatelit skin and its own web
interface.

The ready-built image and the steps to install it from a USB stick:
https://stb.hdsatelit.com/receptoare/amiko-viper-4k-v20/

## What is in this repository

| Folder | Contents |
|---|---|
| `enigma2/` | the image code: enigma2 and the HD Satelit modules (recipe `enigma2-hdsatelit`) |
| `meta-local/` | the HD Satelit OpenEmbedded layer: distro `hdsatelit`, image `hdsatelit-image` and the other recipes |
| `skin/usr/` | the HDSatelit skin (recipe `hdsatelit-skin`) |

These are the files version 0.8.2 was built from. The git tree of the `enigma2/` folder is `a6476b33ce2e0ff64b6ecc0889ab6466a8712b92`,
the same as the one that was built (`git rev-parse HEAD:enigma2`). The repository has one commit per version.

## Building

On Linux, Ubuntu 24.04 (or a container running it), with the packages listed at the end of this section, the
`en_US.UTF-8` locale and `/bin/sh` linked to `bash`. The receiver: machine `u57`, image name `viper4kv20`. Memory:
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
   GIT_COMMITTER_DATE="2026-12-24 01:15:59 +0200" git commit -m "HD Satelit 0.8.2"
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

The receiver manufacturer's components (the Dinobot drivers and libraries) are closed binary archives. The OE-Alliance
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
The HD Satelit components `hdsatelit-sigla-dreambox`, `hdsatelit-bootlogo`, `hdsatelit-netguard`, `hdsatelit-noduri`, `hdsatelit-opensubtitles`, `hdsatelit-partea-doua`, `hdsatelit-pornire-stick`, `hdsatelit-radacina-usb`, `hdsatelit-sigla-animata`, `hdsatelit-skin`, `hdsatelit-watchdog`, `ssv6051-firmware` and `hk1rboxr1-ddr` are published under the GPLv2 license, like the rest of the image
(decision of 23.10.2026). The recipes of version 0.8.2 still say `LICENSE = "CLOSED"`; this is corrected in the
next version. Likewise, the note in [enigma2/README.md](enigma2/README.md) that the HDSatelit skin is "declared closed
for now" no longer applies: the skin, in `skin/` and in `enigma2/HDSatelit/`, is under the GPLv2.

"Enigma" and "Dreambox" are trademarks of Dream Property GmbH. HD Satelit is an independent project, not affiliated
with Dream Multimedia or with the receiver manufacturer.

## Contact

contact@hdsatelit.com

<!-- HDS-MODELE:inceput -->

## Modele si variante publicate / Published models and variants

| Cheie / Key | Masina / Machine | Eticheta / Tag | Imagine / Image | Strat / Layer |
|---|---|---|---|---|
| `ax51` | `ax51` | `v0.8.1-strat-7d9b7017bb21` | `f378e3981e2e` | `7d9b7017bb21` |
| `dagsmv200` | `dagsmv200` | `v0.8.1-strat-e5a992c01241` | `f378e3981e2e` | `e5a992c01241` |
| `dm500hd` | `dm500hd` | `v0.8.1-strat-57be9cd1a693` | `f378e3981e2e` | `57be9cd1a693` |
| `dm500hd-nand` | `dm500hd-nand` | `v0.8.1-strat-57be9cd1a693` | `f378e3981e2e` | `57be9cd1a693` |
| `dm520` | `dm520` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `dm800` | `dm800` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `dm800se` | `dm800se` | `v0.8.1-strat-57be9cd1a693` | `f378e3981e2e` | `57be9cd1a693` |
| `dm800se-nand` | `dm800se-nand` | `v0.8.1-strat-57be9cd1a693` | `f378e3981e2e` | `57be9cd1a693` |
| `dm800sev2` | `dm800sev2` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `dm900` | `dm900` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `dm920` | `dm920` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `dreamone` | `dreamone` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `dreamtwo` | `dreamtwo` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `et1x000` | `et1x000` | `v0.8.1-strat-21c4f8bb8394` | `f378e3981e2e` | `21c4f8bb8394` |
| `gb7252` | `gb7252` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `gb72604` | `gb72604` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `gbmv200` | `gbmv200` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `gbquad4kpro` | `gbquad4kpro` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `gbtrio4k` | `gbtrio4k` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `gbx34k` | `gbx34k` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `gi11000` | `gi11000` | `v0.8.1-strat-21c4f8bb8394` | `f378e3981e2e` | `21c4f8bb8394` |
| `gis8120` | `gis8120` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `gtcombo` | `gtcombo` | `v0.8.2-gtcombo-r2` | `c90c7a7051ce` | `b7bfce284605` |
| `h17` | `h17` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `h7` | `h7` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `h8` | `h8` | `v0.8.2-u57` | `c90c7a7051ce` | `b69c082661d7` |
| `h8se` | `h8se` | `v0.8.2-h8se` | `c90c7a7051ce` | `1058141e4b1b` |
| `h9combo` | `h9combo` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `h9combose` | `h9combose` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `h9se` | `h9se` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `hd51` | `hd51` | `v0.8.1-strat-7d9b7017bb21` | `f378e3981e2e` | `7d9b7017bb21` |
| `hds-ceas-pornire` | `hds-ceas-pornire` | `v0.8.2-corectura1` | `b99e8ff27831` | `b45ed574c8d9` |
| `multibox` | `multibox` | `v0.8.1-strat-0d46d39453ad` | `f378e3981e2e` | `0d46d39453ad` |
| `multiboxpro` | `multiboxpro` | `v0.8.1-strat-2156a1c69741` | `f378e3981e2e` | `2156a1c69741` |
| `multiboxse` | `multiboxse` | `v0.8.1-strat-0d46d39453ad` | `f378e3981e2e` | `0d46d39453ad` |
| `mutant51` | `mutant51` | `v0.8.1-strat-7d9b7017bb21` | `f378e3981e2e` | `7d9b7017bb21` |
| `novaler4k` | `novaler4k` | `v0.8.1-strat-0d46d39453ad` | `f378e3981e2e` | `0d46d39453ad` |
| `novaler4kpro` | `novaler4kpro` | `v0.8.1-strat-2156a1c69741` | `f378e3981e2e` | `2156a1c69741` |
| `novaler4kse` | `novaler4kse` | `v0.8.1-strat-0d46d39453ad` | `f378e3981e2e` | `0d46d39453ad` |
| `protek4kx2` | `protek4kx2` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `pulse4k` | `pulse4k` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `pulse4kmini` | `pulse4kmini` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `sf8008` | `sf8008` | `v0.8.1-strat-7d9b7017bb21` | `f378e3981e2e` | `7d9b7017bb21` |
| `sf8008m` | `sf8008m` | `v0.8.1-strat-7d9b7017bb21` | `f378e3981e2e` | `7d9b7017bb21` |
| `spark` | `spark` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `starnet-twin4000` | `starnet-twin4000` | `v0.8.2-starnet-twin4000-r2` | `c90c7a7051ce` | `6925a2fc1489` |
| `starnet_twin4000` | `starnet_twin4000` | `v0.8.2-starnet-twin4000-r2` | `c90c7a7051ce` | `6925a2fc1489` |
| `u53` | `u53` | `v0.8.1-strat-c7a27b94ba42` | `f378e3981e2e` | `c7a27b94ba42` |
| `u57` | `u57` | `v0.8.2-u57` | `c90c7a7051ce` | `b69c082661d7` |
| `u571` | `u571` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `ustym4kpro` | `ustym4kpro` | `v0.8.1-strat-7d9b7017bb21` | `f378e3981e2e` | `7d9b7017bb21` |
| `viper4k` | `viper4k` | `v0.8.1-strat-7d9b7017bb21` | `f378e3981e2e` | `7d9b7017bb21` |
| `viper4kv20` | `viper4kv20` | `v0.8.2-u57` | `c90c7a7051ce` | `b69c082661d7` |
| `viper4kv30` | `viper4kv30` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `viper4kv40` | `viper4kv40` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `vuduo2` | `vuduo2` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `vuduo4k` | `vuduo4k` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `vuduo4klite` | `vuduo4klite` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `vuduo4kse` | `vuduo4kse` | `v0.8.1-strat-b00ecc7e92ee` | `f378e3981e2e` | `b00ecc7e92ee` |
| `vusolo` | `vusolo` | `v0.8.1-strat-a042d4300cff` | `f378e3981e2e` | `a042d4300cff` |
| `vusolo-nand` | `vusolo-nand` | `v0.8.1-strat-a042d4300cff` | `f378e3981e2e` | `a042d4300cff` |
| `vusolo2` | `vusolo2` | `v0.8.1-strat-d6276012a99c` | `f378e3981e2e` | `d6276012a99c` |
| `vusolo4k` | `vusolo4k` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `vusolose` | `vusolose` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `vusolose-usb` | `vusolose-usb` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `vuultimo4k` | `vuultimo4k` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `vuuno4k` | `vuuno4k` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `vuuno4kse` | `vuuno4kse` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `vuzero` | `vuzero` | `v0.8.1-strat-d6276012a99c` | `f378e3981e2e` | `d6276012a99c` |
| `vuzero4k` | `vuzero4k` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `xcyber` | `xcyber` | `v0.8.2-xcyber` | `c90c7a7051ce` | `e04f8b54ed55` |
| `zgemmah17combo` | `zgemmah17combo` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `zgemmah7` | `zgemmah7` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `zgemmah82hplus` | `zgemmah82hplus` | `v0.8.2-u57` | `c90c7a7051ce` | `b69c082661d7` |
| `zgemmah8se` | `zgemmah8se` | `v0.8.2-h8se` | `c90c7a7051ce` | `1058141e4b1b` |
| `zgemmah92hse` | `zgemmah92hse` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `zgemmah9combo` | `zgemmah9combo` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |
| `zgemmah9twinse` | `zgemmah9twinse` | `v0.8.1-strat-3dc99e4dd792` | `f378e3981e2e` | `3dc99e4dd792` |

<!-- HDS-MODELE:sfarsit -->

<!-- HDS-ARBORI:inceput -->

## Arbori publicati / Published trees

| Dosar / Directory | Arbore git / Git tree |
|---|---|
| `enigma2` | `a6476b33ce2e0ff64b6ecc0889ab6466a8712b92` |
| `meta-local` | `5324faab5953525c16d96d851d916c5bcdae57c7` |
| `skin/usr` | `b33199b01111dfbaa4c47c74e856a092a3134782` |

`git rev-parse HEAD:enigma2`

<!-- HDS-ARBORI:sfarsit -->
