# LCD4Linux separat in feed, Actualizarea 5

Pregatire LCD3011A, 30.11.2026. Document de predare, nimic publicat.

## Ce se construieste

Tinta `hdsatelit-feed-lcd4linux` selecteaza pachetul
`enigma2-plugin-extensions-lcd4linux` si dependintele lui. Nu este in
`IMAGE_INSTALL` sau `hdsatelit-base`. Eliminarea cererii implicite a masinii
face ca si imaginile noi Vu+ Duo2 sa foloseasca aceasta alegere optionala.
Un plugin deja instalat ramane instalat la actualizare.

Sursa pluginului este https://github.com/oe-alliance-plugins/LCD4linux,
ramura `main`, comiterea `9f3351763cd8e02f03f49e66ef24aaf7eb5db74a`, versiunea
5.0.43. Sursa dpflib este https://github.com/atvcaptain/dpf-ax, ramura
`dreamlayers`, comiterea `fcd1158129188354986b023fdfb4d107597d7661`.
Peticele Python 3.14 ale dpflib raman cele din OE-Alliance.
Daemonul C `lcd4linux` 0.11.0 este alt program si nu se construieste aici.

Feedul public 0.8.0 a8 nu contine pluginul. Manifestele celor 25 de modele
arata ca numai Duo2 il avea deja, cerut de configuratia masinii. Nu exista
o excludere a pluginului prin `oea-package-drop`: exemplul clasei pastreaza
numai pachetul sau `-src`. `packagegroup-oea-feed-core` il selecteaza, dar
constructia noastra foloseste tinte explicite, fara acel grup general.

Pillow 12.3.0, pyusb 1.3.1, mutagen 1.47.0, requests 2.33.1 si libusb1
1.0.30 sunt deja in imaginile de baza. Pentru celelalte modele lipsesc
dpflib, libusb compat, icalendar, dateutil, pytz, simplejson si SoCo.
Retetele lor exista. SoCo 0.30.14 mai cere, potrivit PKG-INFO, xmltodict,
ifaddr, appdirs si lxml. icalendar 7.0.3 cere tzdata >= 2025.3, iar reteta
disponibila este 2026.5. Cele doua bbappend-uri completeaza aceste cerinte.
`python3-subprocess` nu este un pachet distinct al acestei versiuni Python;
modulul este furnizat prin impartirea Python existenta, nu se adauga un
nume de pachet inexistent. Verificarea finala se face pe pkgdata real.

## Constructia ulterioara, numai dupa Actualizarile 3 si 4

Coordonatorul uneste comiterea LCD3011A in stratul Actualizarii 5 si pe cea
AFS in motorul imaginii. Foloseste pregatirea obisnuita a straturilor si
dosarelor Actualizarii 5, cu aceste doua comiteri fixate. Nu se ruleaza
comenzile de mai jos pe straturile deja inghetate ale Actualizarilor 3 sau 4.

Pe fiecare dosar pregatit, dupa zavoarele comune si paza discului:

```bash
OB=$HOME/oe/rel5-ob075
for model in sf8008 zgemmah82hplus u57 vuuno4kse ustym4kpro vusolo4k \
  vuduo4k gbtrio4k viper4k viper4kv40 sf8008m vusolose vuzero4k \
  vuduo4kse dm920 gbquad4kpro vuduo4klite vuultimo4k ax51 vuuno4k \
  dm900 vuduo2 zgemmah8se; do
  HDS_MASINA_60=$model HDS_VARIANTA=nand bash "$OB/oe-60.sh" \
    '. ./env.source && bitbake hdsatelit-feed-lcd4linux'
done
```

Aceasta este o lista seriala de 23 de chei, pentru cele 25 de modele ale
feedului. `u57` acopera Amiko Viper 4K V20, V30 si Protek 4K X2. Celelalte
22 chei acopera cate un model. Trei arhitecturi: cortexa15hf-neon-vfpv4,
cortexa7hf-vfp si mips32el. Radacina USB foloseste aceleasi IPK ale
procesorului; nu se construieste un dpflib cu alt ABI pentru USB.

Nu este suficienta construirea. Colectorul lotului 5 trebuie sa porneasca
explicit de la `enigma2-plugin-extensions-lcd4linux` pentru fiecare model,
chiar daca pluginul exista in manifestul vechi Duo2. Se strang recursiv
toate RDEPENDS care lipsesc din feedul viu si din manifestul acelui model.
Se includ si dependintele tranzitive ale SoCo, icalendar si dpflib.
`hdsatelit-feed-lcd4linux` este numai selectorul de constructie; utilizatorul
instaleaza pluginul. Niciun IPK nu se publica in aceasta etapa.

Verificari obligatorii dupa constructie: licenta NPOSL in controlul IPK,
textele complete in `/usr/share/licenses/enigma2-plugin-extensions-lcd4linux/`,
dpflib pentru acelasi ABI Python 3.14, instalare fara dependinte nerezolvate
pe cele trei arhitecturi, import integral al pluginului si repornire E2.
Pe Duo2 versiunea pastreaza prefixul `V` si PR creste de la r1 la r2.hds1,
pentru a permite actualizarea instalarii existente.

AFS decide cine foloseste afisajul. Nu exista modificari LCD3011A in
HdsAfisaj, HdsAfisajCompat sau web. Nu se adauga un conflict opkg cu motorul
imaginii. Se verifica separat plugin oprit, rama USB, LCD intern, standby
si revenirea resurselor. Pe Duo2 TFT-ul color si VFD-ul sunt independente.

## Sursa publica si licentele, text pentru coordonator

In `monea-software/hdsatelit-enigma2`, revizia sursei pentru Actualizarea 5
trebuie sa includa bbappend-urile, selectorul de feed si configuratia
distributiei din acest lot. Codul LCD4Linux nu se pune in `enigma2/` si nu
se relicentiaza sub GPL. Se pastreaza separat, de exemplu in arhiva
`lcd4linux-5.0.43-9f3351763cd8e02f03f49e66ef24aaf7eb5db74a-sursa.tar.xz`,
cu intreaga sursa preferata pentru modificari, setup.py, traducerile,
datele, documentatia, LICENSE.txt original si textul integral NPOSL-3.0.
O legatura fixa si suma SHA256 ale acestei arhive intra in README si in
manifestul public al surselor. O legatura numai spre ramura main sau numai
fisierele .pyc nu reprezinta oferta completa a sursei.

Arhivatorul retetei include explicit NPOSL-3.0. Arhiva rezultata din
`tmp/deploy/sources/` trebuie verificata si publicata alaturi de pachet,
cu reteta exacta si eventualele petice. In acest lot pluginul nu este
modificat. Daca ulterior este modificat, se pastreaza notele autorului si
se adauga o nota vizibila cu modificarile si data, sub aceeasi licenta.
Autorul mentionat in plugin este joergm6. Nu se afirma ca autorul sustine
sau recomanda imaginea.

dpflib ramane separat sub GPL-2.0-or-later. Oferta lui de sursa contine
comiterea fixata si cele trei petice OE-Alliance pentru Python 3.14.
Sursele si textele LGPL ale libusb-compat/libusb1 se includ in oferta
componentelor efectiv distribuite. Pentru dependintele Python se pastreaza
licentele si atribuirile fiecarei surse. Nu se schimba licenta codului
propriu al imaginii. O arhiva comuna este o colectie de componente cu
licente distincte, lucru precizat explicit in README.

Atentie la unealta existenta `sursa_feed_extensii.py`: expresia COPYLEFT
nu recunoaste NPOSL. Nu se accepta clasificarea automata ca permisiva.
Pentru lotul 5, coordonatorul include arhiva NPOSL explicit in manifestul
public si verifica prezenta ei ca poarta obligatorie. Nu se publica fara
sursa si textele licentei. Fisierul comun nu a fost modificat de LCD3011A.

Text propus pentru pagina de licente:

> LCD4Linux 5.0.43 este un plugin optional pentru afisaje si rame foto.
> Autor: joergm6 si contributorii proiectului LCD4linux. Pluginul este
> distribuit separat sub Non-Profit Open Software License version 3.0
> (NPOSL-3.0). Nu face parte din codul propriu al imaginii HD Satelit.
> Pastram notele originale de licenta si atribuirea autorilor. Sursa
> completa corespunzatoare pachetului, reteta de constructie si textele
> licentei sunt disponibile in oferta de sursa a acestei versiuni.
> Pachetul nu include modificari ale codului pluginului. Se distribuie
> fara garantie, in conditiile licentei sale.

Sub text se pun legaturi catre arhiva proprie verificata, manifestul
SHA256, nota originala si licenta integrala. Adresele proprii se completeaza
numai dupa pregatirea arhivelor si nu se publica un substituent.
Sursa originala fixata:
https://github.com/oe-alliance-plugins/LCD4linux/tree/9f3351763cd8e02f03f49e66ef24aaf7eb5db74a
Licenta integrala: https://opensource.org/license/NPOSL-3.0
