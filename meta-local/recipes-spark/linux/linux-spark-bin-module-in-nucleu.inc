# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# SPK0712A (07.12.2026): modulele COMPILATE IN nucleul binar 2.6.32.81_stm24_0217 al placii spark (nu sunt fisiere .ko), exact
# lista din lib/modules/2.6.32.81_stm24_0217/modules.builtin a receptorului testerului (copia NAND, aceeasi suma ca in
# files/hds-spark/gis8120-binare.sha256: 17994036b4054c63943688d0d73ffca0cb4a9ffe00b193eb7f327c5e1eb2b483), in ordinea ei,
# fara cale si fara .ko. linux-spark-bin_2.6.32.81.bb face din ele RPROVIDES kernel-module-<nume> pe spark-bin-drivere.
# Teste: teste/test_spk0712a_parsare_spark.py (lista = modules.builtin al testerului).
HDS_SPARK_MODULE_IN_NUCLEU = "\
    mbcache autofs4 cifs exportfs ext2 ext3 ext4 fat vfat msdos fuse isofs jbd jbd2 jffs2 jfs lockd nfs nfs_acl \
    nfsd nls_base nls_cp437 nls_ascii nls_iso8859-1 nls_iso8859-15 nls_utf8 ntfs udf crypto crypto_wq \
    crypto_algapi aead crypto_blkcipher chainiv eseqiv crypto_hash pcompress cryptomgr deflate lzo rng krng \
    as-iosched cfq-iosched firmware_class brd loop cdrom rng-core lirc_dev lirc_stm hid usbhid i2c-core i2c-dev \
    i2c-stm input-core evdev uinput serio serport dvb-core videodev v4l2-int-device v4l2-common mtd mtdchar \
    mtd_blkdevs mtdblock chipreg cfi_probe cfi_util cfi_cmdset_0020 cfi_cmdset_0002 cfi_cmdset_0001 gen_probe \
    jedec_probe physmap nand nand_ecc nand_ids plat_nand stm_nand_emi mii libphy stmmac rtc-lib rtc-core \
    rtc-generic scsi_mod sd_mod sr_mod serial_core stm-asc spi_bitbang spi_stm usbcore ehci-hcd ohci-hcd hcd-stm \
    usb-storage fb cfbfillrect cfbcopyarea cfbimgblt soundcore snd snd-timer snd-pcm snd-page-alloc snd-pcm-oss \
    snd-stm-core snd-stm-pcm-player snd-stm-pcm-reader snd-stm-spdif-player snd-stm-conv-i2sspdif \
    snd-stm-conv-dac-mem snd-stm-stx7111 tcp_cubic ipv6 inet6_hashtables af_packet rfkill sunrpc unix cfg80211 \
    lib80211 bitrev crc16 crc-itu-t crc32 lzo_compress lzo_decompress zlib_deflate zlib_inflate \
    "
# MDE1912B (19.12.2026): the other SH4 boards (kernel 2.6.32.81_stm24_0218 of the Open Vision 7.7 r435 images): modules.builtin
# of each image, in its order, followed by the modules shipped as files in lib/modules/<kv>/kernel (ipv6, fuse, autofs4 ...,
# which spark has built in), so that the same kernel-module-<name> requests are satisfied on these boards too. The enigma.ko
# of Open Vision is not ours and is never loaded.
HDS_SPARK_MODULE_IN_NUCLEU:spark7162 = "\
    configs ext4 fat vfat jbd2 jffs2 jfs lockd nfs nls_base nls_cp437 nls_iso8859-1 nls_utf8 crypto crypto_wq \
    crypto_algapi aead crypto_blkcipher chainiv eseqiv crypto_hash pcompress cryptomgr md5 cbc des_generic deflate \
    lzo rng krng as-iosched cfq-iosched libata sata_stm firmware_class brd loop cdrom rng-core lirc_dev lirc_stm \
    i2c-core i2c-dev i2c-stm input-core evdev uinput serio serport dvb-core videodev v4l2-int-device v4l2-common \
    mtd mtdchar mtd_blkdevs mtdblock chipreg cfi_probe cfi_util cfi_cmdset_0020 cfi_cmdset_0002 cfi_cmdset_0001 \
    gen_probe jedec_probe m25p80 physmap nand nand_ecc nand_ids plat_nand stm_nand_emi stm_nand_flex stm_nand_ecc \
    mii libphy stmmac rtc-lib rtc-core rtc-generic scsi_mod sd_mod sr_mod sg serial_core stm-asc spi_bitbang \
    spi_stm usbcore ehci-hcd ohci-hcd hcd-stm usb-storage fb cfbfillrect cfbcopyarea cfbimgblt soundcore snd \
    snd-timer snd-pcm snd-page-alloc snd-pcm-oss snd-stm-core snd-stm-pcm-player snd-stm-pcm-reader \
    snd-stm-spdif-player snd-stm-conv-i2sspdif snd-stm-conv-dac-mem snd-stm-stx7105 tcp_cubic af_packet rfkill \
    sunrpc auth_rpcgss rpcsec_gss_krb5 unix cfg80211 lib80211 bitrev crc16 crc-itu-t crc32 lzo_compress \
    lzo_decompress zlib_deflate zlib_inflate block2mtd nfsd cifs fuse exportfs autofs4 yaffs ntfs ipv6 \
    "
HDS_SPARK_MODULE_IN_NUCLEU:atevio7500 = "\
    configs mbcache ext4 fat vfat jbd2 jffs2 jfs lockd nfs nls_base nls_cp437 nls_iso8859-1 nls_utf8 crypto \
    crypto_wq crypto_algapi aead crypto_blkcipher chainiv eseqiv crypto_hash pcompress cryptomgr md5 cbc \
    des_generic rng krng as-iosched libata sata_stm firmware_class brd loop cdrom rng-core hid usbhid i2c-core \
    i2c-dev i2c-stm input-core evdev uinput psmouse serio serport libps2 dvb-core videodev v4l2-int-device \
    v4l2-common eeprom_93cx6 mtd mtdconcat mtdchar mtd_blkdevs mtdblock chipreg cfi_probe cfi_util cfi_cmdset_0020 \
    cfi_cmdset_0002 cfi_cmdset_0001 gen_probe jedec_probe physmap nand nand_ecc nand_ids plat_nand stm_nand_emi \
    mii libphy stmmac rtc-lib scsi_mod sd_mod sr_mod sg serial_core stm-asc spi_bitbang spi_stm usbcore ehci-hcd \
    ohci-hcd hcd-stm usb-storage fb cfbfillrect cfbcopyarea cfbimgblt soundcore snd snd-timer snd-pcm \
    snd-page-alloc snd-pcm-oss snd-stm-core snd-stm-pcm-player snd-stm-pcm-reader snd-stm-spdif-player \
    snd-stm-conv-i2sspdif snd-stm-conv-dac-mem snd-stm-stx7105 tcp_cubic af_packet rfkill sunrpc auth_rpcgss \
    rpcsec_gss_krb5 unix cfg80211 lib80211 bitrev crc16 crc-itu-t crc32 lzo_compress lzo_decompress zlib_deflate \
    zlib_inflate block2mtd fuse autofs4 ipv6 \
    "
