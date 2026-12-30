# SPDX-License-Identifier: GPL-2.0-only
# Never run the Octagon recovery builder or its IMAGE_CMD append on this board.
IMAGE_FSTYPES:remove:spiderx4k = "octagonemmc"
IMAGE_FSTYPES:append:spiderx4k = " spxslot"
# The recovery menu of some of these receivers lists only archives with the text "sf8008m" in the file name (27.12.2026, read on a real one), so EVERY archive of the
# Spider X carries both names. The name decides nothing: the model is the marker inside (e2/update/hdsatelit-model, machinebuild=spiderx4k) and the guard.
HDS_MARCAJ_ZIP:spiderx4k = "${@d.getVar('IMAGE_NAME').replace('-spiderx4k-', '-spiderx4k-sf8008m-')}_mmc.zip"
do_image_spxslot[depends] += "virtual/kernel:do_deploy zip-native:do_populate_sysroot unzip-native:do_populate_sysroot bzip2-native:do_populate_sysroot"

IMAGE_CMD:spxslot() {
    stage=$(mktemp -d "${WORKDIR}/spxslot.XXXXXX")
    install -d "$stage/${IMAGEDIR}"
    tar -cf "$stage/rootfs.tar" -C "${IMAGE_ROOTFS}" .
    bzip2 -c "$stage/rootfs.tar" > "$stage/${IMAGEDIR}/${ROOTFS_FILE}"
    cp "${DEPLOY_DIR_IMAGE}/uImage" "$stage/${IMAGEDIR}/${KERNEL_FILE}"
    echo "${IMAGE_VER_STRING}" > "$stage/${IMAGEDIR}/imageversion"
    (cd "$stage" && zip -q -X slot.zip "${IMAGEDIR}/${KERNEL_FILE}" "${IMAGEDIR}/${ROOTFS_FILE}" "${IMAGEDIR}/imageversion")
    mv "$stage/slot.zip" "${DEPLOY_DIR_IMAGE}/${HDS_MARCAJ_ZIP}"
    cp "${IMGDEPLOYDIR}/${IMAGE_NAME}.manifest" "${DEPLOY_DIR_IMAGE}/${HDS_MARCAJ_ZIP}.manifest"
    nume="${HDS_MARCAJ_ZIP}"
    cp "${IMGDEPLOYDIR}/${IMAGE_NAME}.manifest" "${DEPLOY_DIR_IMAGE}/${nume%_mmc.zip}.manifest"
    hds_marcaj_model_zip
    rm -f "$stage/rootfs.tar" "$stage/${IMAGEDIR}/${ROOTFS_FILE}" "$stage/${IMAGEDIR}/${KERNEL_FILE}" "$stage/${IMAGEDIR}/imageversion"
}

ROOTFS_POSTPROCESS_COMMAND:append:spiderx4k = " hds_spx_verifica"
python hds_spx_verifica() {
    import os, re
    from pathlib import Path
    root = Path(d.getVar("IMAGE_ROOTFS"))
    forbidden = {"fastboot.bin", "apploader.bin", "bootargs.bin", "usb_update.bin", "gx1133.ko",
                 "libreader", "showiframe", "hds-program-placa", "hds-eticheta-fixed", "flash-apploader"}
    writers = re.compile(rb"(?:\bof=|>{1,2}\s*)[\x22\x27]*/dev/(?:mmcblk|mtd|boot|kernel)|\b(?:flash_erase|nandwrite|flashcp|fw_setenv)\b")
    for folder, dirs, names in os.walk(root):
        for name in names + dirs:
            f = Path(folder) / name
            if name.lower() in forbidden or "apploader" in name.lower() or "eticheta-fixed" in name.lower():
                bb.fatal("Spider X: " + str(f))
            if f.is_symlink() or not f.is_file():
                continue
            hook = f.parent == root / "var/lib/opkg/info" and f.suffix in (".postinst", ".preinst")
            if hook or f.parent == root / "etc/init.d" or f.parent.name.startswith("rc") and f.parent.name.endswith(".d"):
                if writers.search(f.read_bytes()):
                    bb.fatal("Spider X: possible boot writer " + str(f))
    for folder in ("etc/init.d", "etc/rcS.d"):
        for f in (root / folder).glob("*"):
            if f.is_symlink() and ("apploader" in os.readlink(f) or "eticheta-fixed" in os.readlink(f)):
                bb.fatal("Spider X: " + str(f))
    for name in ("etc/spiderx4k.conf", "usr/bin/hds-spiderx4k", "usr/lib/hds-b0/hds-play", "usr/lib/hds-b0/bridge.py", "usr/lib/hds-b0/phi.py", "usr/lib/hds-b0/run.py", "lib/firmware/wcnmodem.bin"):
        if not (root / name).is_file():
            bb.fatal("Spider X: missing " + name)
    for path, marker in (("etc/init.d/octagon-libreader", b"exec /usr/bin/hds-spiderx4k mediu"),
                         ("usr/bin/enigma2.sh", b'"$hds_spx" porneste')):
        if marker not in (root / path).read_bytes():
            bb.fatal("Spider X: incompatible startup script " + path)
    launcher = (root / "usr/bin/enigma2.sh").read_bytes()
    if b"STARTUP.hds-nou" in launcher or b"hds_startup_loc" in launcher:
        bb.fatal("Spider X: verifică scrierile din enigma2.sh")
    for name in ("hds_gx1133", "hi-dvb", "hi_keyled", "oled", "hisi-ir", "hisi_sci", "cfg80211",
                 "uwe5621_bsp_sdio", "uwe5621_wifi"):
        if len(list((root / "lib/modules/4.4.176").rglob(name + ".ko"))) != 1:
            bb.fatal("Spider X: missing or duplicate " + name)
}

# Snapshot the final rootfs immediately before tar, after all package and image hooks.
HDS_SPX_PREVIEW ?= "0"
HDS_SPX_INTEGRITY := "${THISDIR}/../hds-spiderx4k/files/hds-play/integrity.py"
do_image_spxslot[file-checksums] += "${HDS_SPX_INTEGRITY}:True"
do_image_spxslot[prefuncs] += "hds_spx_inventar"
python hds_spx_inventar() {
    import json, runpy
    from pathlib import Path
    root = Path(d.getVar("IMAGE_ROOTFS"))
    source = Path(d.getVar("HDS_SPX_INTEGRITY"))
    guard = runpy.run_path(str(source))
    if (root / "usr/lib/hds-b0/integrity.py").read_bytes() != source.read_bytes():
        bb.fatal("Spider X: unexpected early boot verifier")
    if b"/usr/bin/python3 -I -S -B /usr/lib/hds-b0/integrity.py" not in (root / "etc/init.d/octagon-loadmodules").read_bytes():
        bb.fatal("Spider X: missing S04 verification")
    record = root / guard["RECORD"]
    guard["real_directory"](root, "usr/share")
    record.parent.mkdir(exist_ok=True)
    guard["real_directory"](root, "usr/share/hds-spiderx4k")
    if record.is_symlink() or (record.exists() and not record.is_file()):
        bb.fatal("Spider X: invalid components record")
    marker = record.parent / "preview"
    if marker.is_symlink() or marker.exists() and not marker.is_file():
        bb.fatal("Spider X: invalid preview marker")
    if d.getVar("HDS_SPX_PREVIEW") == "1":
        if d.getVar("DISTRO_VERSION") != "0.8.3":
            bb.fatal("Spider X: preview version mismatch")
        marker.write_bytes(b"spiderx4k 0.8.3 preview\n")
    elif d.getVar("HDS_SPX_PREVIEW") == "0":
        if marker.exists():
            marker.unlink()
    else:
        bb.fatal("Spider X: invalid preview setting")
    state = {"model": "spiderx4k", "kernel": guard["KERNEL"], "files": guard["inventory"](root)}
    record.write_text(json.dumps(state, sort_keys=True, indent=1) + "\n", encoding="utf-8")
    guard["verify"](root, d.getVar("KERNEL_VERSION"))
}
