# Xbox One 045e:02d5: dib0700 + MN88472 + TDA18250.
# Lista este dupa defconfig si sursele nucleelor, nu dupa existenta portului USB.
# multibox (Novaler Multibox 4K) are acelasi defconfig linux-maxytec 4.4.35 ca multiboxse si multiboxpro (sha256 identic).
HDS_XBOX_MASINI = "vuduo4k vuduo4kse vuuno4kse vuzero4k vuduo4klite gb7252 gb72604 hd51 \
    sf8008 sf8008m gbmv200 ustym4kpro viper4k multibox multiboxpro multiboxse pulse4k pulse4kmini \
    h8 h8se h9combo h9combose h17 sh1 osmini4k osmio4k osmio4kplus u57 u571 \
    dm900 dm920 vuduo2 vusolose vusolo4k vuultimo4k vuuno4k"
HDS_XBOX_TDA_MODUL = "h8 vuduo4k vuduo4kse vuuno4kse vuzero4k vuduo4klite gb7252 gb72604 hd51 \
    osmini4k osmio4k osmio4kplus u57 u571 dm900 dm920 vuduo2 vusolose vusolo4k vuultimo4k vuuno4k"
HDS_XBOX_DISPONIBIL = "${@'1' if d.getVar('MACHINE') in (d.getVar('HDS_XBOX_MASINI') or '').split() else '0'}"
HDS_XBOX_IN_IMAGINE = "${@' hdsatelit-tunere-usb' if d.getVar('HDS_XBOX_DISPONIBIL') == '1' else ''}"
