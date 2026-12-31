# Novaler Multibox 4K SE: pregatire 0.8.0 A5

MBX0312A, 03.12.2026. **Imagine NECONSTRUITA, fara publicare.**

Baza imaginii este `94b15ae0fdc9f6ce13d89d2d9aa366c19f0d3b26`, stratul de pornire
`8f3efda2226c38932260b5dff1b3791ed3607f8c`. Ramura pregatita este `mbx0312a-strat`.
Imaginea adauga strict corectia `mtdrootfs=p23` pentru SE in datele comune TV/web
(baza A5 avea p20, care este linuxkernel2). Catalogul vendor si configurarea lui trebuie
incluse prin comiterea acestei ramuri, nu se construieste direct din stratul de baza.

## Identitate si BSP

Cheie constructie `multiboxse`, MACHINE `multiboxse`, MACHINEBUILD/public
`novaler4kse`, strat generat `meta-local-hds-multiboxse`, lucru
`~/oe/build-enviroment-60/builds/hds070/multiboxse`. Profilurile simplu si PRO
raman distincte. Catalogul site-ului pastreaza `stare=pregatire`.

Hi3798MV200, Cortex-A53, 1 GiB RAM, 8 GB eMMC, doua DVB-S2X, Mali-450,
telecomanda `novaler1`. ABI-ul imaginii este ARM de 32 de biti,
`cortexa15hf-neon-vfpv4`, nu aarch64. Date comerciale: pagina producatorului
<https://www.novaler.com/product/multibox-4k-se-ultra-hd>.

BSP OE-Alliance local `87fb81188909919291203c000561328eff2468ef`, meta-maxytec:
linux-maxytec 4.4.35, sursa kernel `20200219`, SHA256
`45ae717b966a74326fd7297d81b3a17fd5b3962b7704170682a615ca7cdec644`.
Drivere `multiboxse-drivers-4.4.35-20221213.zip`, SHA256
`bab1dba6a9dbbf579ba510c63f55ba5ab187f937ba3bc11a6c298095b7288be5`,
patru module `multiboxse_1..4.ko`, fara libreader/hihalt. Mali kernel este
compilat din sursa GPL, biblioteca Mali vine din arhiva OEM fixata.
NTFS foloseste ntfs-3g; tntfs.ko si incarcarea lui sunt explicit absente.
WireGuard este inclus in kernel, TUN este modul.

AS360 a vazut o imagine 0.8.0 construita de utilizator pe acest model, cu kernel
4.4.176. Aceasta confirma platforma si defectul pan al navigatorului, dar nu
valideaza perechea kernel/module a viitoarei constructii HDS. Reparatia pan si
citirea STARTUP_LINUX_N sunt deja in baza A5; nu se pune peticul Python de asistenta.

## Partitii si arhive

Bootargs OEM: p1 fastboot 1 MiB, p2 bootargs 1 MiB, p3 recovery 18 MiB,
p4 bootoptions 2 MiB, p5 deviceinfo 2 MiB, p6 baseparam 4 MiB,
p7 pqparam 4 MiB, p8 logo 4 MiB, p9 fastplay 40 MiB, p10 boot 20 MiB,
p11 trustedcore 20 MiB, p12 misc 4 MiB, p13 system 1024 MiB,
p14 vendor 150 MiB, p15 e2tv 306 MiB, p16 cache 256 MiB,
p17 dtbo 50 MiB, p18 securestore 8 MiB, p19-p22 linuxkernel1-4,
cate 16 MiB, p23 userdata pana la capatul discului.

Slotul 1: kernel p19, root p23/linuxrootfs1; sloturile 2-4 folosesc p20-p22
si p23/linuxrootfs2-4. Corectia HDS `MTD_ROOTFS=mmcblk0p23` este obligatorie:
valoarea p20 din conf-ul OEM este linuxkernel2, nu rootfs.
Profilul citeste chipset/cmdline si fara /proc/msp/sys, cu `confirmat=nu`.

- `hdsatelit-0.8.0-novaler4kse-<data>_multi.zip` este arhiva normala.
  Se pune pe stick pentru instalarea intr-un slot din memoria eMMC. Contine
  `multiboxse/uImage`, `rootfs.tar.bz2`, `imageversion`, marcajul HDS si
  `unforce_multiboxse.txt` la radacina. Nu contine bootloader.
- `_recovery_emmc.zip` este arhiva separata a mecanismului OEM de recuperare,
  cu fastboot/bootargs/bootoptions/dtbo si alte componente de pornire. Nu se
  livreaza ca procedura normala de instalare. Copierea ei locala este activata
  pentru SE, dar necesita verificare separata inainte de o eventuala publicare.
- O imagine autonoma cu rootfs pe USB nu exista pentru Novaler in acest lot.
  `HDS_VARIANTA=usb` si HdsPornireStick nu accepta modelul. Arhiva normala de
  pe stick nu trebuie descrisa drept pornire directa de pe USB.

## Portile si referinta initiala

`files/hds-vendor/novaler4kse.json`: 6 pachete, 87 randuri, surse OEM
verificate cu sumele din retete. Generatorul propriu din main,
`pregateste-vendor-multiboxse.py`, foloseste parserul BitBake ca biblioteca
pentru versiuni. Nu citeste rootfs, manifest sau pkgdata. `ready=true`
inseamna referinta de surse revizuita, nu imagine gata de livrare.
Inventarele goale de deploy si scriptul ethwol generat sunt excluse explicit,
cu lista de fisiere, nu cu exceptii generale.

Poarta vendor verifica fisierele si versiunile in rootfs real.
`fa-catalog-vendor.py --acoperire`, obligatoriu dupa constructie si inainte
de copierea rezultatului, verifica si toate pachetele inchise si FILES_INFO,
inclusiv excluderile. Orice diferenta opreste rezultatul; nu se regenereaza
automat referinta din radacina care trebuie verificata.
Clasele smoke/vendor si verificatoarele lor sunt neschimbate.
Smoke cere binarul PC din exact comiterea imaginii si proba ARM prin QEMU.
Rapoartele celor doua porti atesta suma arhivei normale `_multi.zip`, nu recovery.

## Constructie dupa seria A5

Nu se iau zavoarele cat seria A5 ruleaza. Se verifica intai
`UNI-R7/constructie/serie/SERIE.md`, `cod-serie.txt=0` pentru sursele A5,
23 de marcaje `bun-*-complet.txt`, absenta procesului seriei si ambele
zavoare libere. D: si E: trebuie sa ramana peste 12 GiB; o prima masina
poate cere peste 25 GiB temporar, mai mult daca se reface WebKit.

Comanda exacta cu hash-ul comis al stratului este in `R/STADIU-MBX0312A.md`.
Forma este:

```bash
OB=$HDS_RADACINA/hdsatelit-unelte/receptor/imagine-hdsatelit/oe-build
HDS_VERSIUNE_IMAGINE=0.8.0 HDS_PRAG_D=12 HDS_FA_DESPRINS=1 \
HDS_IMAGINE_REPO=$HDS_RADACINA/hdsatelit-image-mbx0312a \
bash "$OB/fa-imagine-070-model.sh" multiboxse <SHA_STRAT_MBX0312A> \
  <SHA_IMAGINE_MBX0312A> mbx0312a
```

Tinta optionala pentru feed, in acelasi rand serial prin zavor:
`HDS_MASINA_60=multiboxse bash "$OB/oe-60.sh" '. ./env.source && bitbake hdsatelit-feed-novaler'`.
Nu se instaleaza selectorul feedului in imagine. Se culeg dependintele,
limbile, completarile si arhitecturile modelului prin uneltele standard.

Dupa constructie: smoke/vendor si acoperire reale; verifica-model-airdigital
cu `novaler4kse`; uImage <= 16 MiB; continut strict si sume; rootfs si
manifest; opkg in emulator; pornire completa, navigator/HbbTV si Media Center
pe PC. Recuperarea se verifica separat. Numai dupa aceste probe se pregateste
publicarea, apoi invitarea testerilor pentru tunere, HDMI/sunet, IR, Wi-Fi,
standby si pornirea din sloturi. Nicio proba PC nu confirma hardware-ul.
