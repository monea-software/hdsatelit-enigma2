# MN88472: citirea dB si SNR in Enigma2

Acest dosar completeaza peticul driverului `../mn88472-dvbv5-statistici.patch`. Licenta: GPL-2.0-only, ca sursele originale. Autorii si licentele sunt pastrate in antete.

Driverul publica masuratorile prin FE_GET_PROPERTY: DTV_STAT_CNR, DTV_STAT_SIGNAL_STRENGTH si contoarele erorilor. Un frontend care foloseste numai FE_READ_SNR poate primi zero chiar daca driverul da CNR valid. dB si scara relativa sunt unitati diferite: FE_SCALE_DECIBEL exprima miimi de dB, nu procente.

## Integrare

1. Construieste driverul cu peticul de statistici pentru nucleul si configuratia propriei imagini. Numarul versiunii nucleului singur nu garanteaza ABI-ul modulului.
2. Pentru citirea Enigma2, `hdsstatdvb5.h` este implementarea autonoma, fara biblioteci externe. `0001` arata integrarea FE_GET_PROPERTY, scara dB, BER si includerea antetului in Makefile.am. `0002` da prioritate acestor statistici numai pe MN88472, chiar cand ioctl-ul vechi raspunde succes cu zero, si goleste memoria masuratorilor la acordare.
3. Peticele sunt exporturile complete ale comiterilor HD Satelit 569d5d079 si 95833a738, in aceasta ordine. Bazele lor exacte sunt in liniile `From` si `index`; nu sunt un petic universal care se aplica nemodificat pe orice Enigma2. Integrarea intr-o alta baza se face in sursa frontend.cpp/frontend.h si in sistemul ei de constructie. Nu copia fisierele frontend.cpp intregi peste alta baza.
4. `0002` include separat si corectia PLP implicit pentru MN88472, cu antetele proprii hdsterestru/hdsvtuner. Pentru portarea numai a masuratorilor, preia logica citirilor hdsCitesteBrut si a starii, pastrand acordarea bazei tale.
5. Verifica intai FE_GET_PROPERTY pe descriptorul frontendului USB real, nu pe un frontend virtual fara legatura. Cand scara este FE_SCALE_DECIBEL, 18000 inseamna 18.00 dB. FE_SCALE_NOT_AVAILABLE nu este o masuratoare de zero.

## Probe si limite

Probele native ale imaginii: test_jrn_xbd2_tuner_080.py, 3/3, cu ioctl simulat si functia reala hdsCitesteBrut: PLP implicit/explicit, DVB-T/T2, CNR, nivel, BER si memoria citirilor. Compilarea ARM a frontend.cpp a fost buna. Receptia fizica si aplicarea pe alta baza trebuie verificate pe acea baza; aici nu sunt declarate probate.

Surse complete HD Satelit: https://github.com/monea-software/hdsatelit-enigma2
Imagini: https://stb.hdsatelit.com/en/receptoare/
