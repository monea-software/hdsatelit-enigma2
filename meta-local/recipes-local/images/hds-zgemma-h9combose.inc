# Zgemma H9 TWIN SE si H9 COMBO SE (masina h9combose, MACHINEBUILD zgemmah9twinse; HiSilicon Hi3798MV200, linux-airdigital 4.4.35) in 0.8.0 A5
# (ZGA0412A, 04.12.2026, din pregatirea ZGN0112A din 01.12 adusa pe stratul A5). Citit de hdsatelit-image.bb prin
# "include recipes-local/images/hds-zgemma-${MACHINE}.inc". O singura imagine pentru H9 TWIN SE si H9 COMBO SE (h9combose.conf: MACHINEBUILDS zgemmah9twinse zgemmah9combose).
# Restul e deja in A5: IMAGEDIR h9combose, HDS_MARCAJ_ZIP _multi.zip, hds_reguli_model:h9combose, WireGuard, IMAGE_ROOTFS_SIZE
# si Wi-Fi/retea USB (MHS, 12.11.2026); profilul hdsatelit-modele/zgemmah9twinse e adus la forma V4 (13.11: chip=-,
# familie=broadcom, sursele boxtype), cea pe care o asteapta verifica-model-airdigital.py.

# Poarta vendor (PRT0212B): files/hds-vendor/zgemmah9twinse.json, facut de oe-build/pregateste-vendor-zgemma.py NUMAI din arhivele
# fixate in retete (driverele h9combose 20210727, bibliotecile SDK 20200625 fara libcrypto/libssl, Mali 20211026 cu patchelf,
# bootargs/fastboot pentru h9combose, tntfs scos de bbappend-ul nostru, firmware-mn8847x din A5). resizerootfs ramane ca in
# OE-Alliance: userdata tine toate locurile si e montata, iar swap nu e trasatura masinii.
# ZHS0512A (05.12.2026): driverele <masina>_1..4.ko sunt in pachetele kernel-module-<masina>-N-4.4.35 (inherit module din
# airdigital-dvb-himodules.inc); fara ele acoperirea vendor oprea H9 SE la 08:25. Catalogul refacut cu fa-catalog-vendor.py.
HDS_VENDOR_PACHETE_INCHISE[zgemmah9twinse] = "airdigital-bootargs-3798mv200 airdigital-dvb-modules-h9combose airdigital-fastboot-3798mv200 airdigital-libs-3798mv200 airdigital-mali-3798mv200 airdigital-tntfs-3798mv200 firmware-mn8847x kernel-module-h9combose-1-4.4.35 kernel-module-h9combose-2-4.4.35 kernel-module-h9combose-3-4.4.35 kernel-module-h9combose-4-4.4.35"
