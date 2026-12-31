# WEB0112B: intrarea rutelor vechi in Actualizarea 3

Cod strat: `c4cb09acfd7188d3460d742a41661bfbc90f52ba` si
`9dabb79a8e900ea37ddfc59bf802c48ef45dc2df`, ramura `web0112b-strat`.
Baza: `unelte-075` era `f770e781fb7386f37c39c1e558f25d0d1ded229e` la creare,
nu `3ff356f18` folosit la loturile de baza PUB3B.

## Hotararea

Se pastreaza Enigma2 din Actualizarea 3 la `eb7872284969257675361336096cd16ea73a4462`.
Se construiesc doua pachete all, o singura data:

- `enigma2-plugin-systemplugins-hdsrutevechi_0.1.0-r0_all.ipk`;
- `hdsatelit-jurnal_0.1.0-r8_all.ipk`.

Pluginul detine numai cele trei fisiere Python din
`/usr/lib/enigma2/python/Plugins/SystemPlugins/HdsRuteVechi/`.
Jurnalul detine numai semnul `.hds-imagine` din acel dosar, pe langa fisierele
lui vechi. Nu se modifica niciun fisier detinut de enigma2-hdsatelit.
Semnul permite politicii existente a modului sigur sa recunoasca pluginul
ca parte a imaginii, prin lista opkg a jurnalului original.

`hdsatelit-jurnal` r8 cere pluginul prin RDEPENDS. Jurnalul este cerut de
`meta-local/recipes-local/packagegroups/hdsatelit-base.bb`, linia 189, si este
deja instalat in toate cele 25 de manifeste publice verificate, inclusiv SoloSE USB.
Meniul foloseste `HdsActualizari.planul`: actualizeaza pachetele instalate,
verifica dependintele si executa `opkg install` pe arhivele verificate.
opkg aduce noua dependinta din indexul all. Simpla punere a pluginului in feed
nu ar fi suficienta; jurnalul r8 este obligatoriu.

AUTOSTART leaga in memorie constructorii resurselor si fabricii HTTP,
inainte de SESSIONSTART al HdsWebControl. Nu deschide un port separat.
Pe reparatia nativa `42bc23435` si pe continuarea optimizata `7f3376fbe`,
pluginul nu schimba nici constructorii, nici resursele. La recitire nu dubleaza legaturile.

## Comanda pentru PUB3B, neexecutata de WEB0112B

Numai dupa terminarea lotului activ, cu zavoarele si pragul de disc PUB3B.
Nu se schimba sursa Enigma2 pentru Actualizarea 3. Exemplul foloseste mediul SF8008:

```bash
export HDS_MASINA_60=sf8008 HDS_VARIANTA=nand
export HDS_IMAGINE_REPO=$HDS_RADACINA/hdsatelit-image-web0112a
OB=$HOME/oe/pub3b-ob075
bash "$OB/pregateste-strat-60.sh" \
  --unelte 9dabb79a8e900ea37ddfc59bf802c48ef45dc2df \
  --imagine eb7872284969257675361336096cd16ea73a4462 \
  --ramura imagine-mica-075 --versiune 0.8.0 --din-nou
bash "$OB/oe-60.sh" \
  'cd /oe/build-enviroment-60/builds/hds075/proba-pub3b/sf8008 && . ./env.source && bitbake enigma2-plugin-systemplugins-hdsrutevechi hdsatelit-jurnal'
```

Nu se repeta aceasta comanda manual pe cele 23 de chei. Ambele retete au
PACKAGE_ARCH=all si nu compileaza C/C++. Rezultatele se gasesc pe gazda in:

```text
$HOME/oe/build-enviroment-60/builds/hds075/proba-pub3b/sf8008/tmp/deploy/ipk/all/
```

Inainte de curatarea TMP, PUB3B pastreaza ambele IPK, pkgdata si provenienta,
cu SHA256, ca la celelalte loturi. In seria suplimentelor, fixeaza SU la
comiterea unita care include cele doua comiteri de mai sus. Lotul `surse` din
`PUB3B/construieste_ext.sh` cere DEJA hdsatelit-jurnal: restul modelelor pot
refolosi rezultatul all prin sstate, fara schimbarea sursei Enigma2.
Nu se sterge sstate-ul pachetelor all.

Colectorul `PUB3B/culege.py` foloseste catalogul/pkgdata al FIECARUI model.
De aceea nu ajunge sa existe IPK-ul numai in copia SF8008: dupa suplimente,
fiecare catalog trebuie sa vada jurnalul r8 si noua dependinta all. Se obtin
prin restaurarea all din sstate in lotul existent, nu prin 23 de reconstruiri
Enigma2. Daca se foloseste o colectare separata a celor doua all, ambele
trebuie adaugate explicit la intrarile candidatului cumulativ si verificate
pe toate manifestele, pastrand provenienta lor separata. Nu se falsifica
SURSA-sistem.txt si nu se modifica dovezile loturilor vechi.

In feedul cumulativ intra cate O singura copie a fiecarui IPK sub `all/`,
in `Packages`, `Packages.gz` si `stare.json`. Adresa publica ramane
`https://stb.hdsatelit.com/feed/public/0.8.0/all/`. Numarul publicarii se
alege dupa recitirea starii vii; nu se fixeaza arbitrar a9. Pentru poduri
se pastreaza acelasi mecanism cumulativ si se verifica dependintele.
PUB3B ruleaza din nou portile candidatului, inclusiv toate modelele si
absenta conflictelor de fisiere, inainte de publicare.

## Proba pe .129 dupa actualizare, numai pentru PUB3B

WEB0112B nu a accesat receptorul. Dupa instalarea din meniu si repornirea
interfetei, PUB3B verifica cele doua pachete in opkg, apoi, din PC:

```bash
curl -sS -D - -o /dev/null 'http://192.168.1.129/traducere-subtitrari?limba=ro'
curl -sS -D - 'http://192.168.1.129/api/egalizator'
curl -sS -D - 'http://192.168.1.129/api/equalizer'
```

Prima cerere trebuie sa dea 301 si
`Location: /translation-subtitles?limba=ro`. Ultimele doua trebuie sa aiba
aceleasi campuri si valori in aceeasi stare a receptorului, fara Location
la API-ul vechi. Ruta noua trebuie sa ramana disponibila. In modul sigur
pluginul trebuie recunoscut prin semnul detinut de jurnal.

## Costul masurat si limitele

Dovezile complete, codul reproductibil, medianele si p95 sunt in
`runda-0013/WEB0112B/`, rezumate sus in `STADIU-WEB0112B.md`.
21.000 de cereri HTTP pentru fiecare caz si varianta, in 7 blocuri alternate,
Twisted real pe PC, fara socket si fara operatii hardware. API-ul este probat
prin poarta 401 reala, cu verdictul accesului controlat; pagina noua are
numai randarea finala inlocuita cu un corp constant. Toata parsarea HTTP,
limitele, dispecerul, arborele si serializarea raspunsului sunt reale.

Pe PC, API nou: 84,6 us inainte, 84,9 us cu reparatia nativa optimizata,
86,7 us cu pluginul all. p95: 130,6 / 124,4 / 125,8 us. Nu sustinem
egalitate matematica: diferenta observata a pluginului este 2,1 us, circa 2,5%,
iar variatia dintre blocuri este mai mare. Normalizarea costa 0,5 us.
Pagina veche da 301 in 73,25 us cu pluginul. API-ul vechi: 82,6 us, fara redirectare.
O pagina veche cere un drum HTTP suplimentar in browser; costul retelei se
adauga celui de pe server. Aplicatiile API nu fac acest drum in plus.

Memorie tracemalloc pe PC 64 biti: modulul tabelului 282.150 octeti,
legaturile in arbore 69.160 octeti, circa 343 KiB impreuna. Nu este o
masurare ARM. Pornirea masurata este construirea arborelui si fabricii dupa
import: 46,453 ms inainte, 47,176 ms cu pluginul, plus primul import al
tabelului, mediana 6,951 ms din sursa fara cache. Nu este timpul intregii
porniri Enigma2 sau al accesului la flash.

Nu exista aici o calibrare masurata PC/ARM pentru acest cod. Scenariul
5-20 ori mai lent este numai estimare: circa 7-28 us suplimentar pentru
cele doua normalizari si circa 0,37-1,47 ms CPU pentru raspunsul 301,
plus un RTT de retea. Nu se prezinta aceasta estimare drept proba pe receptor.

Jurnalele buildstats PUB3B gbquad4kpro, sesiunea `20261201073853`, arata
82,11 s pentru do_compile si 439,62 s pentru intervalul retetei Enigma2,
incluzand asteptarile. 23 x 439,62 = 10.111,26 s, circa 2 h 48 min 31 s,
daca toate modelele ar costa la fel. Aceasta inmultire este estimare,
nu durata masurata a 23 de reconstruiri. Durata reala a construirii celor
doua all ramane de masurat de PUB3B; WEB0112B nu a rulat bitbake.

Nu sunt texte sau setari noi pentru utilizator. Fara publicare, receptor
sau modificarea TODO.md in aceasta pregatire.
