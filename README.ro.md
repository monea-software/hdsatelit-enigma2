[English](README.md) · **Română** · [Italiano](README.it.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md)

# HD Satelit: Enigma2 pentru receptoare, media playere, Windows, Linux, sistem de sine stătător și televizoare

**Versiunea 0.8.2 beta**

HD Satelit e o imagine Enigma2 gratuită, adică programul cu care merge un receptor de satelit, de cablu sau terestru. O
instalezi pe receptor și ai la un loc canalele în direct, ghidul TV, înregistrările, subtitrările, radioul și aplicațiile,
pe televizor și în navigatorul de pe telefon sau de pe calculator. Aceeași interfață merge și pe media playere, și pe
calculatoare. HD Satelit e făcut de Monea Software.

| Unde | Acum |
|---|---|
| Receptoare de satelit, de cablu și terestre | zeci de modele de la Vu+, Dreambox, Zgemma, Octagon, Amiko, GigaBlue, Qviart, AB-COM și de la alți producători: beta la cele mai multe, alfa la celelalte ([lista receptoarelor](https://stb.hdsatelit.com/receptoare/)) |
| Media playere și cutii TV | alfa: GT Media GT Combo C20, STARNET Twin 4000, XConn X-Cyber; în lucru: HK1 BOX S905X3, HK1 RBOX R1, Mecool K5 |
| Windows | alfa ([HD Satelit pentru PC](https://stb.hdsatelit.com/pc/)) |
| Linux | alfa ([HD Satelit pentru PC](https://stb.hdsatelit.com/pc/)) |
| HD Satelit OS, sistemul de sine stătător pentru calculatoare | în lucru |
| Televizoare | în lucru; deocamdată, un televizor smart cu o aplicație IPTV poate reda canalele receptorului tău ([cum se face](https://stb.hdsatelit.com/ajutor/12-telefonul-si-interfata-web/playlisturi-pentru-playerele-din-casa/)) |

Beta: merge și testele continuă, deci pot fi încă greșeli. Alfa: numai pentru testeri, fiindcă testele sunt la început.
În lucru: nu e încă nimic de descărcat.

## Descărcare

- **Pentru receptorul tău:** caută modelul în [lista receptoarelor](https://stb.hdsatelit.com/receptoare/). Acolo vezi
  în ce stadiu e fiecare, iar pagina modelului are imaginea și pașii de instalare.
- **Pentru Windows și Linux:** [HD Satelit pentru PC](https://stb.hdsatelit.com/pc/).
- **Ce modele au deja versiunea nouă:** [lista lansării](https://stb.hdsatelit.com/lansare/).
- **Tot ce ține de imagine:** site-ul, [stb.hdsatelit.com](https://stb.hdsatelit.com/).

## Ajutor și forum

- [Ajutorul online](https://stb.hdsatelit.com/ajutor/) explică fiecare ecran al receptorului și fiecare pagină a
  interfeței web.
- Pe [forum](https://stb.hdsatelit.com/forum/) pui întrebări, spui ce nu merge și propui schimbări. Scrii în limba ta,
  ceilalți citesc în limba lor. Spune și modelul receptorului, și versiunea imaginii.

---

## Pentru dezvoltatori

De aici încolo, pagina e despre codul sursă: ce e în acest depozit și cum se construiește imaginea.

## Ce e în depozit

| Dosarul | Ce conține |
|---|---|
| `enigma2/` | codul imaginii: enigma2 și modulele HD Satelit (rețeta `enigma2-hdsatelit`) |
| `meta-local/` | stratul OpenEmbedded HD Satelit: distribuția `hdsatelit`, imaginea `hdsatelit-image` și celelalte rețete |
| `skin/usr/` | skinul HDSatelit (rețeta `hdsatelit-skin`) |
| `pc/` | numai la etichetele programelor pentru calculator: cum se construiesc și componentele lor de la alții |
| `android-mirror/` | HD Satelit Mirror, aplicația pentru Android TV și Google TV: sursa ei și cum se compilează ([README](android-mirror/README.md)) |

Ramura `main` are codul cel mai nou publicat al imaginii și, în `meta-local/`, straturile de construire ale tuturor modelelor
publicate la un loc, fiecare fișier la versiunea lui cea mai nouă. Arborele git al dosarului `enigma2/` este
`3f92f225e0fe516a1605efe6f53e0da297ea9669`, același cu cel construit (`git rev-parse HEAD:enigma2`). Fiecare construcție publicată are eticheta ei,
cu exact fișierele din care a ieșit. Tabelul [Published models and variants](README.md#published-models-and-variants),
de la sfârșitul paginii în engleză, spune ce etichetă are fiecare model: ca să construiești un model exact cum a
fost publicat, pornești de la eticheta lui și de la README-ul de acolo.

## Construirea

Pe Linux, Ubuntu 24.04 (sau un container cu el), cu pachetele de la sfârșitul secțiunii, cu localizarea
`en_US.UTF-8` și cu `/bin/sh` legat la `bash`. Exemplul de mai jos e pentru Amiko Viper 4K V20: mașina
`u57`, numele imaginii `viper4kv20`; la pasul 2 scrie cum alegi alt receptor. Memoria:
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
   GIT_COMMITTER_DATE="2026-12-24 23:41:51 +0200" git commit -m "HD Satelit 0.8.2"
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

Componentele fabricantului receptorului (în exemplu, driverele și bibliotecile Dinobot) sunt arhive binare închise. Le descarcă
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
Componentele HD Satelit `hdsatelit-sigla-dreambox`, `hdsatelit-bootlogo`, `hdsatelit-netguard`, `hdsatelit-noduri`, `hdsatelit-opensubtitles`, `hdsatelit-partea-doua`, `hdsatelit-pornire-stick`, `hdsatelit-radacina-usb`, `hdsatelit-sigla-animata`, `hdsatelit-skin` și `hdsatelit-watchdog` sunt publicate sub licența GPLv2, ca restul imaginii (hotărârea din
23.10.2026). În rețetele versiunii 0.8.2 scrie încă `LICENSE = "CLOSED"`; se corectează în versiunea următoare.
Tot așa, nota din [enigma2/README.md](enigma2/README.md) după care skinul HDSatelit e „declarat deocamdată închis” nu
mai e valabilă: skinul, din `skin/` și din `enigma2/HDSatelit/`, e sub GPLv2.
Fișierele închise aduse de `ssv6051-firmware` și `hk1rboxr1-ddr` sunt ale fabricanților cipurilor. Nu sunt sub GPLv2: se
folosesc așa cum sunt, fără cod sursă.

„Enigma” și „Dreambox” sunt mărci ale Dream Property GmbH. HD Satelit e un proiect independent, fără legătură cu
Dream Multimedia sau cu fabricanții receptoarelor.

## Contact

contact@hdsatelit.com
