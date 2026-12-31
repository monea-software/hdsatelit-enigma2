# Vu MIPS: cercetare si predare VUM0112A

01.12.2026. Numai pregatire, parser real si probe PC. Fara bitbake executat, receptoare sau flash.

| Masina | Placa si memorie | Tunere, panou, telecomanda | Diferenta fata de modelul nostru apropiat |
|---|---|---|---|
| vusolo2 | BCM7356; familia de compilare OE-Alliance bcm7346; MIPS doua nuclee la 1,3 GHz; RAM 1 GiB; NAND 256 MiB | Doua DVB-S2 fixe; VFD 12 caractere; vu2 | Solo SE: acelasi ABI mips32el, nucleu 3.13.5 si tip UBI; Solo2 are tuner dublu fix, Ethernet gigabit, SATA intern si VFD |
| vusolo | BCM7325; MIPS 333 MHz, un nucleu; RAM 256 MiB; NAND 128 MiB | Un DVB-S2 fix; LED trei culori; vu1 | Solo SE: alta generatie, nucleu 3.9.6, fara GLES; numai 116 MiB rootfs si kernel mtd1 de 4 MiB; nu preluam geometria Solo SE |
| vuzero | BCM7362/73625, familia OE bcm73625; MIPS 742 MHz; RAM 512 MiB; NAND 256 MiB | Un DVB-S2 fix; LED, senzor IR extern; vu6 | Solo SE: acelasi nucleu 3.13.5 si UBI, dar driver monolitic fara proxy sau GLES. Zero4K este ARM, cu alt nucleu, alt tuner si alta stocare, deci nu este baza binara |

## Dovezi primare

- OE-Alliance local: 87fb81188909919291203c000561328eff2468ef, ramura 6.0; build-enviroment 1535ababccf743f9936117cee074ce1863fc829f.
- Configuratii: https://github.com/oe-alliance/oe-alliance-core/tree/87fb81188909919291203c000561328eff2468ef/meta-brands/meta-vuplus/conf/machine . Sunt fapte de placa si metadate de constructie; nu cod E2 preluat.
- Solo2: https://www.vuplus.de/en/solo-2 si manualul original https://vuplus-images.co.uk/Manuals/vusolo2/mainFeatures.html .
- Solo: fisa originala https://www.vuplus.de/en/_files/ugd/46aad9_8e6474e7e8614e82a823c94ea2282760.pdf confirma 333 MHz si LED trei culori. Textul comercial actual al paginii Solo contine eronat datele Solo2; nu il folosim pentru specificatiile Solo.
- Zero: https://www.vuplus.de/en/zero .
- Driver Solo original 20151124: SHA256 b8c74304eb0b497c3b49e18aa2d9c282251392b11649c86a085f49fc380dc291 verificat pe arhiva. dvb-bcm7325.ko contine chipset, 7325, vumodel, solo. Dovada driver-solo.json.
- Nucleu original: https://source.mynonpublic.com/vuplus/release/kernel/stblinux-3.9.6.tar.bz2 . arch/mips/brcmstb/board.c, CONFIG_BCM7325B0: mtd0 rootfs 116 MiB, mtd1 kernel 4 MiB, boot 4 MiB, cfe 1 MiB, mac/env cate 512 KiB, nvm 1 MiB. Copia consultata kernel-board.c, randurile 843-859. Suma sursei fixata de reteta OE: 47799db9e2658906e532981ec8111a915426b8453762561029733f2406c3e297; nu pretindem ca am recalculat suma arhivei integrale in citirea streaming.

## Suportul OE-Alliance si arhivele

Toate: meta-brands/meta-vuplus, mips32el little endian, UBI/UBIFS pe NAND, nu eMMC desi unele trasaturi istorice ale masinii se numesc emmc.

- Solo2: linux-vuplus 3.13.5, defconfig_proxy; vuplus-dvb-proxy-vusolo2 20190429, SHA256 babe10ec849928fbbd40a07a557b5cd70d314755c66a7fdeca2ccaac454d5e02. LibGLES si platform-util ale masinii. ZIP _usb cu vuplus/solo2, kernel_cfe_auto.bin gzip, root_cfe_auto.bin UBI, initrd_cfe_auto.bin, splash_cfe_auto.bin, imageversion, reboot.update, marcajul nostru.
- Solo: linux-vuplus 3.9.6; vuplus-dvb-modules-vusolo 20151124. ZIP _usb cu vuplus/solo, kernel_cfe_auto.bin gzip si root_cfe_auto.jffs2 UBI. Extensia jffs2 este ceruta de CFE; nu inseamna continut JFFS2. Fara initrd separat, cu reboot.update, sigla si marcajul nostru. Compresia OEM favor_lzo ramane, fara suprapunere zlib. Plafon HDS 80 MiB rootfs; kernel maximum 4 MiB.
- Zero: linux-vuplus 3.13.5, defconfig fara proxy; vuplus-dvb-modules-vuzero 20190715, SHA256 99132a0f1321970efc726e6c4fd71fc237865347d9dd4bf3e365e817226b0349. ZIP _usb cu vuplus/zero si aceleasi nume bin ca Solo SE, initrd si force.update.

Toate conf-urile anunta ubimb/chkrootmb/omb. Aceste etichete nu dovedesc pornire multipla testata. Noi pregatim NAND; nu activam varianta HDS_VARIANTA=usb, kexec sau rescrierea incarcatorului. Radacina USB si partea a doua sunt componentele proprii deja existente, de probat dupa constructie. Nu includem CFE sau firmware de boot in arhive.

## Functii si feed

Baza compacta: romana/engleza in NAND, restul limbilor in partea a doua, WebKit/HbbTV prin hds-navigator in feed; memorie USB recomandata pentru extensiile mari. WPE are deja port MIPS, desen pe procesor si decodare prin placa. Pe Solo si Zero, antetele EGL/GLES pentru compilare vin din Mesa, nu dintr-un furnizor de placa inexistent. Aceasta este pregatire de metadate, nu masuratoare de performanta pe hardware.

Kodi: exista furnizor stb-kodi-vusolo2_22 si libvupl-vusolo2 in OE. Selectorul feedului il cere numai pe Solo2, prin Media Center, cu rebrandingul nostru existent; transtreamproxy tot pentru Solo2. Solo si Zero nu au furnizor Kodi al placii; se pastreaza playerul imaginii. Nu inventam un pachet Kodi incompatibil.

Tinta explicita pentru fiecare feed, dupa imagine, in acelasi dosar pregatit:

HDS_MASINA_60=<masina din tabel> HDS_VARIANTA=nand bash $HDS_RADACINA/hdsatelit-unelte/receptor/imagine-hdsatelit/oe-build/oe-60.sh '. ./env.source && bitbake hdsatelit-feed-vu-mips'

Aceasta comanda este documentata, NU executata. Culegerea feedului trebuie sa selecteze recursiv tinta si dependintele; nu se publica selectorul ca extensie pentru utilizator.

## Ce urmeaza la randul de constructie

Comenzile exacte pe fiecare masina sunt in COADA-CONSTRUCTII.md. Se asteapta PUB3B, compactarea WSL si Actualizarea 4. Bugete de planificare, nu masurate: 25-40 GiB temporar pe masina, plus 15-25 GiB WebKit/Kodi fara sstate. Nu se suprapun, D/E raman peste 10 GiB; azi E are numai 14,93 GiB, deci compactarea din coada conteaza.

Dupa constructie: verificator NAND, manifeste si toate dependintele, suma si tipul arhivei, marimile reale UBI si gzip, paza din sistemul rezultat, emulator MIPS cu rootfs real, zero importuri straine. La Solo, baza poate depasi 80 MiB: limita ramane, se muta continut suplimentar in partea a doua dupa masurare. Nu declaram imagine construibila sau livrabila doar din parser.

Hardware ramas pentru coordonator/testeri dupa validarea PC: pornire, telecomanda fizica si senzorul IR, VFD/LED, scanare si receptie fiecare tuner, HDMI/sunet, inregistrare, standby si recuperare prin USB. Tabela Solo vine din nucleu, iar Solo2/Zero au inca valori de tabela informative mostenite; confirmat=nu ramane pe toate.
