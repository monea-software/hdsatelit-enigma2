# Reuse fragment application and keep the generic USB remote on u57/u571.
# The OEM loader owns DVB. Never link a second implementation into Linux.
inherit hds-xbox-kernel
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:u57 = " file://xbox-usb-dinobot-44.cfg"
SRC_URI:append:u571 = " file://xbox-usb-dinobot-44.cfg"
HDS_XBOX_CONFIG_FRAGMENT:u57 = "xbox-usb-dinobot-44.cfg"
HDS_XBOX_CONFIG_FRAGMENT:u571 = "xbox-usb-dinobot-44.cfg"
MACHINE_KERNEL_PR:append:u57 = ".xbd4"
MACHINE_KERNEL_PR:append:u571 = ".xbd4"

python do_hds_dinobot_ir() {
    import pathlib
    import re
    # HTB1912A (19.12.2026): u55 (Hitube 4K) gets the "OEM DVB only" part too: a DVB core in the kernel keeps the maker's
    # dvbmodule from loading (V20, 16.12); the IR part below stays on u57/u571, where it was measured
    if d.getVar('MACHINE') not in ('u57', 'u571', 'u55'):
        return
    config = (pathlib.Path(d.getVar('B')) / '.config').read_text()
    values = dict(re.findall(r'^CONFIG_(\w+)=(.*)$', config, re.M))
    forbidden = ('MEDIA_DIGITAL_TV_SUPPORT', 'DVB_CORE', 'DVB_NET', 'DVB_USB')
    conflicts = [name for name in forbidden if values.get(name) in ('y', 'm')]
    if conflicts or values.get('MEDIA_SUPPORT') != 'y':
        bb.fatal('Dinobot: expected MEDIA_SUPPORT=y and OEM DVB only, conflicts: %s' % ', '.join(conflicts))
    if d.getVar('MACHINE') == 'u55':
        return
    unused = ('IR_NEC_2HDR_40BIT_DECODER', 'IR_NEC_FULL_40BIT_DECODER', 'IR_NEC_FULL_48BIT_DECODER')
    if values.get('HISI_IR') in ('y', 'm'):
        bb.fatal('Dinobot: native HISI_IR selected; preserve its decoders before proceeding')
    if any(values.get(name) in ('y', 'm') for name in unused):
        bb.fatal('Dinobot: unused OEM NEC extensions selected without their native IR provider')
    if values.get('RC_CORE') not in ('y', 'm') or values.get('IR_NEC_DECODER') not in ('y', 'm'):
        bb.fatal('Dinobot: generic USB remote control and NEC decoder must remain enabled')
}
addtask hds_dinobot_ir after do_configure before do_compile
