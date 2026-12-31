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
# DTU1812A (18.12.2026): Dreambox One/Two (linux-dreambox-meson64 4.9.269). The kernel gets the Xbox modules from
# xbox-linux-49-meson64.patch and xbox-usb-meson64.cfg (dynamic-layers/dream-layer/linux-meson64); with
# MEDIA_SUBDRV_AUTOSELECT=y TDA18250 comes out as a module from the select of DVB_USB_DIB0700, so both machines are in
# HDS_XBOX_TDA_MODUL too. With :append on the machine, so the list value and the signatures of the other machines stay.
HDS_XBOX_MASINI:append:dreamone = " dreamone"
HDS_XBOX_MASINI:append:dreamtwo = " dreamtwo"
HDS_XBOX_TDA_MODUL:append:dreamone = " dreamone"
HDS_XBOX_TDA_MODUL:append:dreamtwo = " dreamtwo"
HDS_XBOX_DISPONIBIL = "${@'1' if d.getVar('MACHINE') in (d.getVar('HDS_XBOX_MASINI') or '').split() else '0'}"
HDS_XBOX_IN_IMAGINE = "${@' hdsatelit-tunere-usb' if d.getVar('HDS_XBOX_DISPONIBIL') == '1' else ''}"
# ZHS0512A (05.12.2026, 08:20): pe nucleul linux-airdigital 4.10.12 (h7, h17) defconfig-ul are MEDIA_SUBDRV_AUTOSELECT=y, deci
# tunerele nu se aleg de mana: TDA18250 vine din select-ul lui DVB_USB_DIB0700=m si iese modul (.config rezolvat al h7:
# MEDIA_TUNER_TDA18250=m, desi defconfig-ul spune y), ca la hd51 (4.10.12, in lista de module). do_hds_xbox_config cerea =y si
# oprea nucleul (zgemmah7-vendor 08:11); in lista de module cere =m, iar hdsatelit-tunere-usb aduce kernel-module-tda18250.
# Pe 4.4.35 (h9se, h9combo, h9combose) AUTOSELECT nu e pus si TDA18250 ramane y: acolo nu se schimba nimic.
HDS_XBOX_TDA_MODUL:append:h7 = " h7"
HDS_XBOX_TDA_MODUL:append:h17 = " h17"
# VAL2712A (29.12.2026): the boards of the old Zgemma receivers (sh1: Star S, 2S, H1, H2; lc: Star LC; h3: H.S, H.2S, H.2H, H3 AC) are on the same linux-airdigital 4.10.12 as h7 and h17, with the
# same defconfig lines (MEDIA_SUBDRV_AUTOSELECT=y, DVB_USB_DIB0700=m, MEDIA_TUNER_TDA18250=y), so TDA18250 comes out as a module there too;
# do_hds_xbox_config asked for =y and stopped zgemmass on 29.12 at 05:00.
HDS_XBOX_TDA_MODUL:append:sh1 = " sh1"
HDS_XBOX_TDA_MODUL:append:lc = " lc"
HDS_XBOX_TDA_MODUL:append:h3 = " h3"
# FCP1412A (14.12.2026, feedul complet 0.8.1): vusolo2 si vuzero (linux-vuplus 3.13.5), dagsmv200 (linux-dags 4.4.35) si et1x000
# (linux-etxx00 4.1.37) lipseau din lista, desi defconfig-urile lor din meta-oe-alliance au DVB_USB_DIB0700=m si DVB_USB_V2=m:
# vusolo2/vuzero identice cu vuduo2/vusolose (care sunt in lista, cu TDA18250 modul) la toate optiunile tunerului Xbox
# (MEDIA_SUBDRV_AUTOSELECT nesetat, DIB3000MC/DIB7000P=m); dagsmv200 ca h9combo (4.4.35, DVB_MN88472=m, TDA18250=y, AUTOSELECT
# nesetat); et1x000 ca h7 (MEDIA_SUBDRV_AUTOSELECT=y si TDA18250=y in defconfig, deci TDA18250 iese modul din select-ul lui
# DIB0700). Fara ele hdsatelit-tunere-usb nu se face pe aceste masini (COMPATIBLE_MACHINE) si feedul lor nu e complet (poarta
# feedului). Tot cu :append pe masina, ca valoarea listei si semnaturile sa ramana neschimbate pe celelalte masini.
# ATENTIE: schimba nucleul (do_hds_xbox_config) si imaginea (HDS_XBOX_IN_IMAGINE) acestor patru masini; NAND-ul Solo2 e la
# limita (153,8 din 150 MiB in verifica-model): hotararea o ia FIN1312A (agent:FCP1412A:strat).
# FIN1412A 16.12 (0.8.1): vusolo2 si vuzero SCOASE din liste: linux-vuplus_3.13.5.bbappend pune peticul Xbox (xbox-linux-3x.patch,
# xbox-usb-3x.cfg) numai pe vuduo2 si vusolose, deci do_hds_xbox_config cadea (DVB_MN88472, TDA18250 lipsa); ca in 0.8.0. In 0.8.2: peticul
# si pe ele (atentie la NAND-ul Solo2, 153,8 din 150 MiB).
HDS_XBOX_MASINI:append:dagsmv200 = " dagsmv200"
HDS_XBOX_MASINI:append:et1x000 = " et1x000"
HDS_XBOX_TDA_MODUL:append:et1x000 = " et1x000"
# ZGK1612A: the 4.4.176 airdigital kernels get TDA18250 as a module from the H8 tuner patch (linux-airdigital_4.4.176.bbappend).
HDS_XBOX_TDA_MODUL:append:h8se = " h8se"
HDS_XBOX_TDA_MODUL:append:h9se = " h9se"
HDS_XBOX_TDA_MODUL:append:h9combo = " h9combo"
HDS_XBOX_TDA_MODUL:append:h9combose = " h9combose"
# MDL2412A (24.12.2026): Zgemma H11.S / H11.2H (h11), the same 4.4.176 airdigital source as h8, h8se and h9se. Its defconfig (OE-Alliance,
# linux-airdigital-4.4.176/h11) has DVB_USB_DIB0700, DVB_USB_DVBSKY, DVB_MN88472 and the DiBcom parts =m and MEDIA_SUBDRV_AUTOSELECT not
# set, like h9se; TDA18250 is a module from the same H8 tuner patch. With :append on the machine, so the others keep their signatures.
HDS_XBOX_MASINI:append:h11 = " h11"
HDS_XBOX_TDA_MODUL:append:h11 = " h11"
# PXB2012: the abcom 4.4.176 kernel (pulse4k, pulse4kmini, also moved by ZGK1612A) gets TDA18250 as a module from the same
# H8 tuner patch (recipes-local/abcom-kernel/linux-abcom_4.4.176.bb).
HDS_XBOX_TDA_MODUL:append:pulse4k = " pulse4k"
HDS_XBOX_TDA_MODUL:append:pulse4kmini = " pulse4kmini"

# Dinobot loads a private DVB stack. Keep the firmware package required by
# the image catalog and feed, without claiming Linux Xbox driver support.
HDS_XBOX_MASINI:remove:u57 = "u57"
HDS_XBOX_MASINI:remove:u571 = "u571"
HDS_XBOX_TDA_MODUL:remove:u57 = "u57"
HDS_XBOX_TDA_MODUL:remove:u571 = "u571"
HDS_XBOX_IN_IMAGINE:u57 = " hdsatelit-tunere-usb"
HDS_XBOX_IN_IMAGINE:u571 = " hdsatelit-tunere-usb"

# DTU1812A (18.12.2026): Qviart OG 2S 4K (linux-qviart 4.4.176). The kernel gets the H8 tuner patch and fragment
# (recipes-local/qviart-kernel), so TDA18250 is a module and the machine joins both lists, instead of the feed-only
# COMPATIBLE_MACHINE:og2s4k of hdsatelit-tunere-usb (OGS1712A). With :append on the machine, so the list value and the
# signatures of the other machines stay.
HDS_XBOX_MASINI:append:og2s4k = " og2s4k"
HDS_XBOX_TDA_MODUL:append:og2s4k = " og2s4k"
