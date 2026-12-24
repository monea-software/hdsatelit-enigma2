# Verifica dupa configurare ca modulele cerute de pachet exista in nucleu.
HDS_XBOX_CONFIG_FRAGMENT ?= ""

kernel_do_configure:append() {
    if [ -n "${HDS_XBOX_CONFIG_FRAGMENT}" ]; then
        cat ${UNPACKDIR}/${HDS_XBOX_CONFIG_FRAGMENT} >> ${B}/.config
        if grep -q 'olddefconfig' "${S}/scripts/kconfig/Makefile"; then
            oe_runmake -C ${S} O=${B} olddefconfig
        else
            oe_runmake -C ${S} O=${B} oldnoconfig
        fi
    fi
}

python do_hds_xbox_config() {
    import pathlib
    import re
    if d.getVar('HDS_XBOX_DISPONIBIL') != '1':
        return
    config = pathlib.Path(d.getVar('B')) / '.config'
    values = dict(re.findall(r'^CONFIG_(\w+)=(.*)$', config.read_text(), re.M))
    modules = ('DVB_USB_DIB0700', 'DVB_USB_DVBSKY', 'DVB_MN88472',
               'DVB_DIB3000MC', 'DVB_DIB7000M', 'DVB_DIB7000P',
               'DVB_TUNER_DIB0070', 'DVB_TUNER_DIB0090')
    missing = [name for name in modules if values.get(name) != 'm']
    tda = 'm' if d.getVar('MACHINE') in d.getVar('HDS_XBOX_TDA_MODUL').split() else 'y'
    if values.get('MEDIA_TUNER_TDA18250') != tda:
        missing.append('MEDIA_TUNER_TDA18250=' + tda)
    if values.get('DVB_CORE') not in ('y', 'm'):
        missing.append('DVB_CORE')
    if missing:
        bb.fatal('Xbox USB: configuratie incompleta pentru %s: %s' % (d.getVar('MACHINE'), ', '.join(missing)))
}
addtask hds_xbox_config after do_configure before do_compile
