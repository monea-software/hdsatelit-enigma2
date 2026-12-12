# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Applied to the selected kernel, independently of the receiver brand.
HDS_BT_FILES = "${@os.path.join(os.path.dirname(bb.utils.which(d.getVar('BBPATH'), 'classes/hds-bluetooth-kernel.bbclass')), '../files/bluetooth')}"
HDS_BT_FRAGMENT = "${HDS_BT_FILES}/usb-hid.cfg"
HDS_BT_LEGACY_PATCH = "${HDS_BT_FILES}/btbcm-linux41.patch"

python hds_bt_patch() {
    import pathlib
    import subprocess
    source = pathlib.Path(d.getVar('S'))
    bcm = source / 'drivers/bluetooth/btbcm.c'
    # The vendor CYW4373 addition uses an API absent from its Linux 4.1 tree.
    if bcm.exists() and 'bt_dev_err(hdev, "BCM: poke arm32 failed!' in bcm.read_text():
        header = source / 'include/net/bluetooth/bluetooth.h'
        if 'bt_dev_err' not in header.read_text():
            subprocess.check_call(['patch', '-p1', '--batch', '--forward', '-i', d.getVar('HDS_BT_LEGACY_PATCH')], cwd=source)
}

python hds_bt_configure() {
    import pathlib
    import re
    import subprocess
    source = pathlib.Path(d.getVar('S'))
    config = pathlib.Path(d.getVar('B')) / '.config'
    values = dict(re.findall(r'^CONFIG_(\w+)=(.*)$', config.read_text(), re.M))
    if values.get('USB') not in ('y', 'm'):
        return
    symbols = set()
    for folder in ('net/bluetooth', 'drivers/bluetooth', 'drivers/hid'):
        for path in (source / folder).rglob('Kconfig*'):
            symbols.update(re.findall(r'^\s*(?:menu)?config\s+(\w+)', path.read_text(), re.M))
    options = []
    for name, value in re.findall(r'^CONFIG_(\w+)=(\w+)', pathlib.Path(d.getVar('HDS_BT_FRAGMENT')).read_text(), re.M):
        if name not in symbols:
            continue
        # Keep the base Bluetooth ABI when adding modules to an existing image.
        if name in ('BT', 'HID') and values.get(name) in ('y', 'm'):
            continue
        options += ['--module' if value == 'm' else '--enable', name]
    subprocess.check_call([str(source / 'scripts/config'), '--file', str(config)] + options)
    bb.build.exec_func('hds_bt_oldconfig', d)
    values = dict(re.findall(r'^CONFIG_(\w+)=(.*)$', config.read_text(), re.M))
    required = ['BT_HCIBTUSB', 'BT_HIDP', 'UHID']
    required += [name for name in ('BT_BCM', 'BT_INTEL', 'BT_RTL', 'BT_MTK', 'HID_GENERIC') if name in symbols]
    missing = [name for name in required if values.get(name) != 'm']
    if missing:
        bb.fatal('Bluetooth USB/HID: missing modules for %s: %s' % (d.getVar('MACHINE'), ', '.join(missing)))
    bb.note('Bluetooth USB/HID modules verified for %s' % d.getVar('MACHINE'))
}

hds_bt_oldconfig() {
    oe_runmake -C ${S} O=${B} olddefconfig
}

python __anonymous() {
    if bb.data.inherits_class('kernel', d):
        d.appendVarFlag('do_patch', 'postfuncs', ' hds_bt_patch')
        d.appendVarFlag('do_configure', 'postfuncs', ' hds_bt_configure')
        d.appendVarFlag('do_patch', 'file-checksums', ' %s:True' % d.getVar('HDS_BT_LEGACY_PATCH'))
        d.appendVarFlag('do_configure', 'file-checksums', ' %s:True' % d.getVar('HDS_BT_FRAGMENT'))
}
