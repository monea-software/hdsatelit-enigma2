# Zgemma H9 COMBO si H9 TWIN (masina h9combo, MACHINEBUILD zgemmah9combo; HiSilicon Hi3798MV200) in 0.8.0 A5
# (ZGA0412A, 04.12.2026, din pregatirea ZGN0112A din 01.12 adusa pe stratul A5). Citit de hdsatelit-image.bb prin
# "include recipes-local/images/hds-zgemma-${MACHINE}.inc". O singura imagine pentru H9 COMBO si H9 TWIN (h9combo.conf: MACHINEBUILDS zgemmah9combo zgemmah9twin).
# Restul e deja in A5: profilul hdsatelit-modele/zgemmah9combo (boxtype H9Combo si H9Twin), IMAGEDIR h9combo, HDS_MARCAJ_ZIP _multi.zip,
# hds_reguli_model:h9combo, WireGuard, IMAGE_ROOTFS_SIZE si Wi-Fi/retea USB (MH9, 12.11.2026).

# DVB inchis impartit in patru module cu ABI-ul nucleului.
HDS_VENDOR_PACHETE_INCHISE[zgemmah9combo] = "airdigital-bootargs-3798mv200 airdigital-dvb-modules-h9combo airdigital-fastboot-3798mv200 airdigital-libs-3798mv200 airdigital-mali-3798mv200 airdigital-tntfs-3798mv200 firmware-mn8847x kernel-module-h9combo-1-4.4.176 kernel-module-h9combo-2-4.4.176 kernel-module-h9combo-3-4.4.176 kernel-module-h9combo-4-4.4.176"
