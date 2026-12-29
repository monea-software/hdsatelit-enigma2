# Verificarea fisierelor producatorului

`hds-vendor.bbclass`, mostenita de imagine, verifica rootfs la fiecare
`do_image_complete`, dupa ambalare. Fara catalog aprobat si lista pachetelor
inchise constructia se opreste. Nu exista aprobare implicita pentru alta familie.
Raportul `.hds-vendor.json` leaga suma arhivei finale de catalog si manifest.
Un raport bun vechi se invalideaza inainte de orice incercare.

Se configureaza `HDS_VENDOR_CATALOG` si `HDS_VENDOR_REQUIRED_PACKAGES` pe model.
Catalogul JSON are `format:1`, `ready:true`, `model`, `packages` si `files`.
Fiecare pachet are `version` exact din IMAGE_MANIFEST si `source_sha256`
al arhivei originale fixate in reteta. Fiecare fisier are `path` absolut,
`package`, `algorithm` (md5 ori sha256), `hash`. Legaturile au `kind:symlink`
si `target` exact. Nu se genereaza referinta din rootfs pe care il verificam.

O exceptie este obiectul `exception` al randului: `reason`, `decision` cu
hotararea/comiterea verificabila, plus suma SHA256 a inlocuitorului sau
`kind:absent` pentru eliminare. Nu exista exceptii prin glob, doar explicite.
Fisierele modificate, lipsa sau reapariute blocheaza constructia.

Lista istorica `securitate-showiframe/dinobot-md5-referinta.txt` are 81 de
randuri. Nu este catalog aprobat pentru imaginile curente. Catalogul V20
trebuie sa lege randurile de versiunile reale ale pachetelor si arhivelor.
Exceptiile de inventariat sunt cel putin libc/libm curenta, timerTask propriu,
eliminarea tntfs, modificarea load si peticul hi_fb 2K. avdec nu se exclude
doar fiindca exista o cerere de inlocuire. Celelalte familii cer referinte
proprii. Nicio lista de sume nu a fost inventata in TDR6.

Proba PC executa aceeasi functie ca hook-ul, inclusiv modificare, lipsa,
revizie/model gresit, exceptie explicita si invalidarea unui raport vechi.
Primul rootfs complet si cataloagele reale pe revizii raman necesare la unire.

## Configurarea (PRT0212B, 03.12.2026)

Cataloagele stau in `meta-local/files/hds-vendor/<MACHINEBUILD>.json`. Le scrie
`oe-build/fa-catalog-vendor.py` din depozitul de unelte (ramura main), cu
specificatia scrisa de mana pe familie in `oe-build/hds-vendor-spec/`: sumele
din arhivele DL_DIR verificate cu SRC_URI[sha256sum] al retetei si din stratul
OE-Alliance, schimbarile retetelor refacute pe ele (clasele OE-Alliance rulate
cum sunt, patchelf-native, octetii, randurile, fisierele scoase de noi), cu
martorii md5/sha256 din bbappend-urile noastre. Radacina verificata nu se citeste.
Unealta opreste daca pkgdata are un pachet inchis (si redenumit) necatalogat si
neexclus cu motiv, sau daca lista fisierelor unui pachet difera de FILES_INFO.

In `hdsatelit-image.bb`, `HDS_VENDOR_PACHETE_INCHISE[<MACHINEBUILD>]` tine
pachetele inchise ale modelului; din ea vin `HDS_VENDOR_REQUIRED_PACKAGES` si
`HDS_VENDOR_CATALOG`. Un model fara rand ramane cu ambele goale: poarta opreste
imaginea lui intreaga. Au catalog sf8008, ustym4kpro, viper4k, gbtrio4k, ax51
(faza 1) si sf8008m, viper4kv20, viper4kv30, protek4kx2, viper4kv40, dm900, dm920,
gbquad4kpro, vusolo4k, vuultimo4k, vuuno4k, vuuno4kse, vuduo4k, vuduo4kse, vuzero4k,
vuduo4klite, vuduo2, vusolose (faza 2).

Sursele unui pachet (lista `sources` din catalog):
- `dl`: arhiva din DL_DIR, cu suma din reteta: SRC_URI[sha256sum] sau, la sursele cu
  `;name=<nume>`, SRC_URI[<nume>.sha256sum] (campul `sum_name`); se ia ultima
  atribuire din textul retetei cu fisierele cerute (require/include) puse la locul
  lor, ca la BitBake. Un pachet poate avea mai multe arhive (vuplus-tuner-turbo:
  driverul si bin_fw).
- `layer`: o arhiva sau un fisier din stratul OE-Alliance (file://), cu suma lui;
  un pachet fara arhiva (vuplus-pau, coldboot) are o sursa pe fisier.
- `git`: nume `<depozitul din DL_DIR/git2>@<revizia de 40>`, suma = sha256 al
  obiectului commit; revizia e SRCREV fixat in reteta sau, la SRCREV = ${AUTOREV}
  (firmware-aic8800d80), hash-ul din versiunea pachetului din manifest (campul
  `srcrev` spune care). Un catalog cu AUTOREV se invecheste la o comitere noua din
  amonte: versiunea se schimba si poarta opreste pana la catalogul refacut.

`source_sha256` al pachetului = suma sursei retetei, cand e una; altfel sha256
peste randurile „fel nume suma” (fiecare incheiat cu un salt de rand) ale
surselor lui, in ordinea din `sources`. O
sursa adaugata de o schimbare a familiei (libm-2.27.so.zip din stratul OE-Alliance
la Dinobot) sta in `sources`, dar nu intra in `source_sha256`.

Fisierele pe care OE le compileaza din sursa producatorului, in acelasi pachet cu
fisiere ale producatorului (flash-scripts: to-the-rescue si writespi), stau in
lista `compiled` (cale, pachet, motiv, `built_from`): unealta cere ca sursele lor
sa existe la revizia fixata si ca fisierul sa nu existe ca atare in sursa; poarta
nu le verifica, iar unealta si `--acoperire` le cer in FILES_INFO. Excluderile au
lista cailor din pkgdata (`files`, goala la un pachet gol), verificata la fel.
La Dinobot exista o exceptie in plus fata de lista de mai sus: `/usr/bin/showiframe`
(g_authOk din reteta OE-Alliance si peticul Kodi patch-dinobot-showiframe.py).

Un pachet allarch pe care A5 il aduce unei chei, dar care lipseste din manifestul
dupa care s-a facut catalogul (firmware-mn8847x pe u57/u571, adus de
hdsatelit-tunere-usb), ia versiunea si FILES_INFO din manifestul si pkgdata ale
altei imagini A5 (`--a5-manifest`, `--a5-pkgdata`, numai pentru pachetele din
`din_a5_allarch` ale specificatiei si numai daca sunt allarch acolo). Pin-ul
pachetului scrie de unde vine versiunea (`version_source`). Un asemenea catalog e
pregatit, nu dovedit pe A5: poarta (versiunea exacta) si `--acoperire` (pachetele
si FILES_INFO) il verifica pe constructia cheii si opresc daca nu se potriveste.

Poarta rezolva fiecare legatura din radacina IN radacina (PRT0212B): o tinta
absoluta porneste din radacina imaginii (`/usr/lib/hisilicon/ld-linux.so` ->
`/lib/ld-linux-armhf.so.3` pe Zgemma H8), una relativa din dosarul legaturii;
o tinta care incepe cu `//` e tot din radacina imaginii; gazda nu se citeste prin
legaturi, iar o legatura care urca peste radacina ramane
„vendor path escapes rootfs”. Zgemma H8 Plus si H8 SE au catalog de la aceasta
schimbare.

O schimbare de reteta, bbappend sau arhiva a unui pachet inchis cere catalogul
refacut cu unealta, in aceeasi comitere; altfel poarta refuza versiunea sau suma.

„Pachet inchis” inseamna (hotararea PRT0212A/PRT0212B, in fa-catalog-vendor.py)
LICENSE cu CLOSED sau Proprietary in pkgdata (si pentru pachetele redenumite,
prin runtime-reverse), fara pachetele noastre hdsatelit-*. Firmware-urile cu licenta de redistribuire din
linux-firmware (Realtek, MediaTek, dib0700) nu sunt pachete inchise si nu intra.
Poarta verifica numai pachetele din lista ceruta, deci dupa bitbake
`fa-imagine-070-model.sh` ruleaza `fa-catalog-vendor.py --acoperire` pe
constructia proaspata: orice pachet inchis din pkgdata si manifest care nu e
fixat sau exclus in catalog opreste rezultatul (CAZUT), la fel o versiune
diferita de cea fixata si orice fisier in plus sau lipsa fata de FILES_INFO, si
la pachetele fixate, si la cele excluse (lista lor `files` din catalog).
