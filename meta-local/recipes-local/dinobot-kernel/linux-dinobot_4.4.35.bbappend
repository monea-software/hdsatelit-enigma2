# Xbox One pe u57/u571: surse Linux, aceeasi serie DVB ca nucleele 4.4.35.
inherit hds-xbox-kernel
FILESEXTRAPATHS:prepend := "${THISDIR}/files:${THISDIR}/../hdsatelit-tunere-usb/files:${THISDIR}/../linux-vuplus/files:"

HDS_XBOX_DINOBOT_PATCHES = "${KERNEL_PATCH_DVB_RESERVE} ${KERNEL_PATCH_DVB_XBOX_44} ${KERNEL_PATCHES_DVB_TDA18250} \
    ${KERNEL_PATCH_DVB_MN88472_STAGING} ${KERNEL_PATCH_DVB_MN88472_STREAMID} \
    file://mn88472-dvbv5-statistici.patch file://xbox-usb-dinobot-44.cfg"
SRC_URI:append:u57 = " ${HDS_XBOX_DINOBOT_PATCHES}"
SRC_URI:append:u571 = " ${HDS_XBOX_DINOBOT_PATCHES}"
HDS_XBOX_CONFIG_FRAGMENT:u57 = "xbox-usb-dinobot-44.cfg"
HDS_XBOX_CONFIG_FRAGMENT:u571 = "xbox-usb-dinobot-44.cfg"
MACHINE_KERNEL_PR:append:u57 = ".xbd3"
MACHINE_KERNEL_PR:append:u571 = ".xbd3"

python do_hds_dinobot_ir() {
    import pathlib
    import re
    if d.getVar('MACHINE') not in ('u57', 'u571'):
        return
    config = (pathlib.Path(d.getVar('B')) / '.config').read_text()
    values = dict(re.findall(r'^CONFIG_(\w+)=(.*)$', config, re.M))
    unused = ('IR_NEC_2HDR_40BIT_DECODER', 'IR_NEC_FULL_40BIT_DECODER', 'IR_NEC_FULL_48BIT_DECODER')
    if values.get('HISI_IR') in ('y', 'm'):
        bb.fatal('Dinobot: native HISI_IR selected; preserve its decoders before proceeding')
    if any(values.get(name) in ('y', 'm') for name in unused):
        bb.fatal('Dinobot: unused OEM NEC extensions selected without their native IR provider')
    if values.get('RC_CORE') not in ('y', 'm') or values.get('IR_NEC_DECODER') not in ('y', 'm'):
        bb.fatal('Dinobot: generic USB remote control and NEC decoder must remain enabled')
}
addtask hds_dinobot_ir after do_configure before do_compile
