# Xbox One 045e:02d5: dib0700 + MN88472 + TDA18250.
# Lista este dupa defconfig si sursele nucleelor, nu dupa existenta portului USB.
HDS_XBOX_MASINI = "vuduo4k vuduo4kse vuuno4kse vuzero4k vuduo4klite gb7252 gb72604 hd51 \
    sf8008 sf8008m gbmv200 ustym4kpro viper4k multiboxpro multiboxse pulse4k pulse4kmini \
    h8 h8se h9combo h9combose h17 sh1 lc h3 osmini4k osmio4k osmio4kplus u57 u571 \
    dm900 dm920 vuduo2 vusolose vusolo4k vuultimo4k vuuno4k"
HDS_XBOX_TDA_MODUL = "h8 vuduo4k vuduo4kse vuuno4kse vuzero4k vuduo4klite gb7252 gb72604 hd51 \
    osmini4k osmio4k osmio4kplus u57 u571 dm900 dm920 vuduo2 vusolose vusolo4k vuultimo4k vuuno4k"
# ZHS0512A (05.12.2026): h7 si h9se lipseau din lista, desi defconfig-urile lor din meta-airdigital (recipes-linux/
# linux-airdigital-4.10.12/h7 si linux-airdigital-4.4.35/h9se) sunt identice cu ale lui h17 si h9combo, care sunt in lista
# (DVB_USB_DIB0700, DVB_USB_DVBSKY, DVB_MN88472, DIB* = m, MEDIA_TUNER_TDA18250 = y). Fara ele firmware-mn8847x din catalogul
# vendor nu intra in imagine si poarta vendor cadea ("revision/source pin differs", zgemmah7 05.12 05:48). Cu :append pe
# masina, ca valoarea listei sa nu se schimbe (nici semnaturile) pe celelalte masini.
HDS_XBOX_MASINI:append:h7 = " h7"
HDS_XBOX_MASINI:append:h9se = " h9se"
# multibox (Novaler Multibox 4K, MBX0412A) are acelasi defconfig linux-maxytec 4.4.35 ca multiboxse si multiboxpro (sha256
# identic). Tot cu :append pe masina (RZC0512A, la unirea in r10): in valoarea listei ar fi schimbat semnaturile tuturor
# masinilor (do_hds_xbox_config din hds-xbox-kernel.bbclass, hdsatelit-base, hdsatelit-drivere-feed), deci nucleele seriei r10.
HDS_XBOX_MASINI:append:multibox = " multibox"
HDS_XBOX_DISPONIBIL = "${@'1' if d.getVar('MACHINE') in (d.getVar('HDS_XBOX_MASINI') or '').split() else '0'}"
HDS_XBOX_IN_IMAGINE = "${@' hdsatelit-tunere-usb' if d.getVar('HDS_XBOX_DISPONIBIL') == '1' else ''}"
# ZHS0512A (05.12.2026, 08:20): pe nucleul linux-airdigital 4.10.12 (h7, h17) defconfig-ul are MEDIA_SUBDRV_AUTOSELECT=y, deci
# tunerele nu se aleg de mana: TDA18250 vine din select-ul lui DVB_USB_DIB0700=m si iese modul (.config rezolvat al h7:
# MEDIA_TUNER_TDA18250=m, desi defconfig-ul spune y), ca la hd51 (4.10.12, in lista de module). do_hds_xbox_config cerea =y si
# oprea nucleul (zgemmah7-vendor 08:11); in lista de module cere =m, iar hdsatelit-tunere-usb aduce kernel-module-tda18250.
# Pe 4.4.35 (h9se, h9combo, h9combose) AUTOSELECT nu e pus si TDA18250 ramane y: acolo nu se schimba nimic.
HDS_XBOX_TDA_MODUL:append:h7 = " h7"
HDS_XBOX_TDA_MODUL:append:h17 = " h17"
