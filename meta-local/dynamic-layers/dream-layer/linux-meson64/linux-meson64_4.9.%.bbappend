# Freeze the BSP source independently of future upstream branch changes.
SRCREV:meson64 = "ac3985d620457c7608434cb26c0527c556dadc17"

# DTU1812A (18.12.2026): Xbox One USB tuner (dib0700 + MN88472 + TDA18250) on Dreambox One/Two, like the other receivers
# (the feed gate asks hdsatelit-tunere-usb on every receiver). The 4.9.269 tree has no DVB_USB/DVB_USB_V2, no Xbox One IDs
# and no TDA18250 driver: xbox-linux-49-meson64.patch brings them (H8 backport + OE-Alliance 4.10 dib0700 part, stream-ID
# fix and DVBv5 statistics for mn88472). The fragment only adds modules: DVB_CORE and RC_CORE stay built in (MODVERSIONS=y,
# the Dreambox DVB modules are binaries); checked with olddefconfig, 21 new =m options, no changed option.
inherit hds-xbox-kernel
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append = " file://xbox-linux-49-meson64.patch file://xbox-usb-meson64.cfg"
HDS_XBOX_CONFIG_FRAGMENT = "xbox-usb-meson64.cfg"
MACHINE_KERNEL_PR:append = ".xbd2"

# RTL2012A (20.12.2026): the fragment also turns on the Realtek RTL2832U sticks (DVB_USB_RTL28XXU and its demodulators and
# tuners as modules, see xbox-usb-meson64.cfg); hdsatelit-tunere-rtl asks these packages. Stop the kernel here when one
# of them does not come out as a module (an option renamed or a select lost), not later in the image or the feed.
HDS_RTL_MODULE = "DVB_USB_RTL28XXU DVB_RTL2832 DVB_RTL2830 MEDIA_TUNER_R820T MEDIA_TUNER_E4000 MEDIA_TUNER_FC0012 \
    MEDIA_TUNER_FC0013 MEDIA_TUNER_FC2580"
python do_hds_rtl_config() {
    import pathlib
    import re
    config = pathlib.Path(d.getVar('B')) / '.config'
    values = dict(re.findall(r'^CONFIG_(\w+)=(.*)$', config.read_text(), re.M))
    missing = [name for name in d.getVar('HDS_RTL_MODULE').split() if values.get(name) != 'm']
    if values.get('DVB_CORE') != 'y' or values.get('RC_CORE') != 'y':
        missing.append('DVB_CORE/RC_CORE=y')
    if missing:
        bb.fatal('RTL2832U: incomplete kernel configuration for %s: %s' % (d.getVar('MACHINE'), ', '.join(missing)))
}
addtask hds_rtl_config after do_configure before do_compile
