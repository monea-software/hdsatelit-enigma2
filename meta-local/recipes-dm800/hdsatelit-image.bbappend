# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# DMC0812A (08.12.2026): pachetul inchis al DM800HD e numai driverul DVB (reteta recipes-dm800/dreambox-dvb-modules), cu toate
# fisierele in catalogul files/hds-vendor/dm800.json. tpmd nu (n-are reteta pentru dm800), deci nici wdog (il porneste numai
# /etc/init.d/tpmd); dreambox-secondstage-dm800 e gol (bbappend-ul V21B), deci in catalog la excluderi. --acoperire ramane
# obligatoriu dupa prima constructie. Portile smoke/vendor nu se schimba si nu se permite substituirea DM800SE.
HDS_VENDOR_CATALOG:dm800 = "${HDS_VENDOR_DIR}/dm800.json"
HDS_VENDOR_REQUIRED_PACKAGES:dm800 = "dreambox-dvb-modules-dm800"
# DHD0412A (04.12.2026): DM800HD numai cu sistemul pe stick/disc USB (HDS_VARIANTA=usb); in NAND sta pornirea mica.
python () {
    if d.getVar('MACHINE') == 'dm800' and (d.getVar('HDS_VARIANTA') or 'nand') != 'usb':
        raise bb.parse.SkipRecipe('DM800: imaginea se construieste numai cu HDS_VARIANTA=usb (sistemul pe stick sau disc USB); '
                                  'in NAND intra numai pornirea mica (hdsatelit-pornire-stick-image)')
}
# portile smoke si vendor leaga raportul de arhiva sistemului, _stick.zip (classes/hds-usb-image.bbclass)
HDS_MARCAJ_ZIP:dm800 = "${IMAGE_NAME}_stick.zip"
