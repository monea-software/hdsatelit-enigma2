# H8: provide compressed swap as modules; loading and activation remain explicit.
SRC_URI:append:h8 = " file://zram-h8.cfg"
MACHINE_KERNEL_PR:append:h8 = ".zram1"

kernel_do_configure:append:h8() {
    cat ${UNPACKDIR}/zram-h8.cfg >> ${B}/.config
    oe_runmake -C ${S} O=${B} olddefconfig
}

python do_hds_zram_config() {
    if d.getVar('MACHINE') != 'h8':
        return
    import pathlib
    import re
    text = (pathlib.Path(d.getVar('B')) / '.config').read_text()
    values = dict(re.findall(r'^CONFIG_(\w+)=(.*)$', text, re.M))
    required = {'SWAP': 'y', 'ZSMALLOC': 'm', 'ZRAM': 'm', 'LZO_COMPRESS': 'y', 'LZO_DECOMPRESS': 'y'}
    missing = [key for key, value in required.items() if values.get(key) != value]
    if missing:
        bb.fatal('H8 compressed swap: missing kernel configuration: ' + ', '.join(missing))
}
addtask hds_zram_config after do_configure before do_compile
