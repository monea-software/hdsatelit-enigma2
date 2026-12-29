# GigaBlue UHD Broadcom, pregatire GBX0112A, 01.12.2026

Cererea 01.12 08:43: inceperea imaginilor cerute de utilizatori. Sunt pregatite X3 4K (locul 15), QUAD 4K si UE 4K (locurile 42-43). Sunt doua masini OE, cu trei identitati MACHINEBUILD. Grupul acesta este Broadcom. Modelele IP 4K si TRIO 4K PRO sunt deja in pregatire in catalog si apartin masinii HiSilicon gbmv200; nu primesc driverele sau profilurile Broadcom.

## Placa si diferentele

| Model / MACHINEBUILD | Masina, SoC, procesor | RAM / flash | Tunere si fata | Telecomanda |
| --- | --- | --- | --- | --- |
| UHD X3 4K / gbx34k | gb72604, BCM72604, ARM cu 2 nuclee, 1,5 GHz | 1 GB DDR4, 4 GB eMMC; FLASHSIZE 1024 MB pentru o imagine | Doua intrari FBC DVB-S2X; 1 CI, 1 cititor; LED si Power, fara panou grafic | RCNAME gb3, RCTYPE 502 |
| UHD QUAD 4K / gbquad4k | gb7252, BCM7252S, ARM cu 2 nuclee | 2 GB DDR4, 4 GB eMMC; FLASHSIZE 1024 MB pentru o imagine | Doua intrari FBC, 8 demodulatoare DVB-S2 si slot PnP; 2 CI si 2 cititoare; TFT 3 inch | gb3, 502 |
| UHD UE 4K / gbue4k | gb7252, BCM7252S, ARM cu 2 nuclee, 1,7 GHz | 2 GB DDR4, 4 GB eMMC; FLASHSIZE 1024 MB pentru o imagine | FBC DVB-S2 si slot PnP, variante de tuner dupa placa; 1 CI, 2 cititoare; TFT 2,2 inch | gb4, 502 |

Sursa memoriei si tunerelor X3: [manualul producatorului, tabelul tehnic pagina 75](https://store.gigablue.de/media/pdf/2c/a9/93/Handbuch_ger_UHD_X3_4K.pdf). Introducerea manualului incurca RAM-ul cu flash-ul, iar tabelul enumera kernel 4.4.35. Se foloseste 1 GB RAM / 4 GB eMMC din tabel si kernelul real 4.1.20 din reteta OE-Alliance, fara a declara o masuratoare pe aparat.

QUAD: [pagina producatorului](https://wiki.gigablue.de/index.php?title=GigaBlue_UHD_Quad_4K_(2016)). UE: [pagina producatorului](https://wiki.gigablue.de/index.php?title=GigaBlue_UHD_UE_4K_(2017)) si [manualul producatorului](https://store.gigablue.de/media/pdf/c8/58/24/Handbuch_ger_UHD_UE4K_Cable_11042018.pdf). Unele tabele scriu BCM7352S; configuratia software reala gb7252 spune bcm7252s. Nu transform aceasta neconcordanta intr-un identificator nou al pazei.

Cel mai apropiat model HDS este gbquad4kpro: aceeasi familie de retete GigaBlue ARM, arhiva USB, interfata si infrastructura NEXUS. X3 are alt SoC si alte drivere. QUAD si UE folosesc sursa legacy si platform-util-gb7252; PRO foloseste sursa pro si platform-util-gb7252pro, cu rootfs p13. TRIO 4K este HiSilicon, cu alta grafica si alta harta de partitii, deci nu este baza driverelor acestui grup. Vu+ Zero4K este o comparatie de SoC pentru X3, nu o sursa de cod.

## OE-Alliance si imaginea

Stratul OEM este meta-oe-alliance/meta-brands/meta-gigablue. Referinta locala: 87fb81188909919291203c000561328eff2468ef, plus fisierele locale existente; probele parserului pastreaza valorile efectiv citite.

- gb72604.conf si gb7252.conf cer linux-gigablue 4.1.20, tune cortexa15hf-neon-vfpv4, fisierele de configurare gb72604/defconfig si gb7252/defconfig. Sursa legacy: 20180206. PRO are exceptia 20250410 si defconfig_initrd; nu se mosteneste aici.
- Drivere: gigablue-platform-util-gb72604 sau gigablue-platform-util-gb7252, 4.1.20+20261016.r0, PR r7; nexus.ko, dvb.ko, bibliotecile platformei si initializarea nativa. EGL/GLES: gb-v3ddriver-${MACHINE_DRIVER}. gigablue-ddbootup publica identitatea modelului.
- Format: gigablue-arm.inc, _usb.zip, kernel.bin si rootfs.tar.bz2. Dosarele sunt gigablue/x34k, gigablue/quad4k, gigablue/ue4k. Partitiile de baza: nucleu mmcblk0p4, sistem mmcblk0p5. PRO are p13, deci ramane separat.
- Suport multiboot declarat de masina: omb, mountboot, eMMC. Paza recunoaste pornirea din alt slot si verifica identitatea placii; nu inventeaza numarul sloturilor sau tabela aparatului. BOLT 20190926 pentru X3, 20181120 pentru QUAD/UE, 20250625 pentru PRO. X3 nu are trasatura bolt in lista imaginii; QUAD/UE o au.
- Clasa OEM pune si fisiere de pornire in arhiva (boot.bin, gpt.bin, rescue.bin, iar unde se cere bolt). Acestea raman de verificat in arhiva construita, impreuna cu calea de revenire. Nu s-a scris nimic pe receptor.
- Navigatorul si HbbTV folosesc hds-navigator si WPE WebKit ale HDS. Flagul BROADCOM_PLATFORM este explicit pentru cele trei identitati, cu furnizorul EGL al fiecarei placi. Suportul Kodi 22 vine prin stb-kodi-gb72604 sau stb-kodi-gb7252, platforma GB-cortexa15. Aceste pachete sunt pregatite in tinta optionala hdsatelit-feed-gigablue-uhd, alaturi de ServiceApp si driverele de feed; nu sunt declarate construite sau probate pe hardware.

Profilurile de model sunt stricte pe model_id, deoarece boxtype=gigablue este comun si QUAD/UE au acelasi SoC si aceleasi partitii de baza. Codul shell si Python accepta aceleasi identitati. Datele BoxInfo provin din generatorul HDS existent si sunt comparate cu parserul real, inclusiv RCNAME si DISPLAY_TYPE. Pagina web foloseste acelasi verdict. Nu sunt meniuri sau setari noi.

## Afisajele

Datele de configuratie sunt colorlcd400 pe QUAD si colorlcd220 pe UE. Geometria s-a confirmat in driverul nativ distribuit de OEM, nu intr-un skin: platform-util-gb7252-4.1.20-20261016.r0.zip, SHA256 e25efb68e0749ba5a322a7972c9ff67123b5bae6b57643e6a6eb39bbd2671cdd. Functia dev_lcd_init seteaza 400x240x16 pentru panoul mare si 220x176x16 pentru controllerul 0x9226; get_xres/get_yres/get_bpp citesc aceleasi campuri. Dovezile sunt in R/GBX0112A/lcd-driver-disassembly.txt. Nu s-a copiat cod nativ in modulele Python. Detectorii HDS primesc dimensiunile ca date, iar datele citite de la driver au prioritate. X3 nu primeste panou grafic.

## Probe si constructie ulterioara

Parserul BitBake REAL a citit configuratiile masinilor si cate 7 metadate pentru fiecare identitate. Validarea anonima reala din reteta imaginii a verificat profilul complet si partitiile. Aceeasi proba a trecut si pe cele trei straturi OE generate. Nu s-au apelat comanda BitBake, serverul sau sarcini. Aceste probe nu rezolva intregul graf de dependinte si nu reprezinta o compilare.

Probe PC: test_gbx0112a_modele_080.py, HDS_IMAGINE si HDS_STRAT aleg arborii. Sunt verificate modelele corecte, refuzurile intre placi, diferenta QUAD/UE la acelasi SoC, slotul alternativ, cipul cunoscut diferit, citirea de partitii lipsa, pagina web, telecomenzile si ambii detectori LCD. Pentru profilul neconfirmat, lipsa unei citiri ramane avertisment conform politicii existente. Nu se inventeaza o confirmare hardware.

Comenzile sunt in R/COADA-CONSTRUCTII.md. Lansatorul construieste imaginea si tinta feedului sub acelasi zavor, cu o copie privata a uneltelor comune luata din HEAD-ul COMIS la lansare. Completeaza numai cele trei selectoare, fara a pierde modelele altor grupuri si fara a modifica scripturile folosite de constructia activa. Varianta --pregateste a fost probata si nu porneste sarcini. Fisierele model-60.sh si fa-imagine-070-model.sh de pe ramura aceasta sunt copii ale uneltelor existente la pornire; la unire se pastreaza si completarile paralele. Lansatorul evita aceasta suprapunere.

Dupa constructie raman obligatorii: controlul arhivei si surselor, incadrarea rootfs in slot, pachetele/IPK si feedul cu dependintele rezolvate, pornirea completa in emulatorul PC si apoi proba tunerelor, telecomenzii, HDMI, standby, CI si multiboot pe modelul fizic. Nimic din aceasta lista nu este declarat facut aici. Jalil a fost anuntat pe forumul 602, mesajul 5236, in engleza, fara data promisa. Pentru QUAD/UE nu sunt testeri declarati in lista din 01.12 07:00.
