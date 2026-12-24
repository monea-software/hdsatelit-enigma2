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
    # BTF1512A: si controlerele (drivers/input/joystick: xpad) si receptoarele IR (drivers/media/rc: mceusb, imon)
    for folder in ('net/bluetooth', 'drivers/bluetooth', 'drivers/hid', 'drivers/input/joystick', 'drivers/media/rc'):
        for path in (source / folder).rglob('Kconfig*'):
            symbols.update(re.findall(r'^\s*(?:menu)?config\s+(\w+)', path.read_text(), re.M))
    options = []
    for name, value in re.findall(r'^CONFIG_(\w+)=(\w+)', pathlib.Path(d.getVar('HDS_BT_FRAGMENT')).read_text(), re.M):
        if name not in symbols:
            continue
        # Keep the base Bluetooth ABI when adding modules to an existing image.
        if name in ('BT', 'HID') and values.get(name) in ('y', 'm'):
            continue
        # BTF1512A: un driver incorporat (=y, ca hid-sony si xpad pe HiSilicon) ramane incorporat, nu trece pe modul
        if value == 'm' and values.get(name) == 'y':
            continue
        options += ['--module' if value == 'm' else '--enable', name]
    subprocess.check_call([str(source / 'scripts/config'), '--file', str(config)] + options)
    bb.build.exec_func('hds_bt_oldconfig', d)
    values = dict(re.findall(r'^CONFIG_(\w+)=(.*)$', config.read_text(), re.M))
    required = ['BT_HCIBTUSB', 'BT_HIDP', 'UHID']
    required += [name for name in ('BT_BCM', 'BT_INTEL', 'BT_RTL', 'BT_MTK', 'HID_GENERIC') if name in symbols]
    # a driver kept built in (=y, e.g. UHID and HID_GENERIC on the HiSilicon 4.4.176 kernels) is as good as a module
    missing = [name for name in required if values.get(name) not in ('y', 'm')]
    if missing:
        bb.fatal('Bluetooth USB/HID: missing modules for %s: %s' % (d.getVar('MACHINE'), ', '.join(missing)))
    bb.note('Bluetooth USB/HID modules verified for %s' % d.getVar('MACHINE'))
}

hds_bt_oldconfig() {
    if grep -q 'olddefconfig' "${S}/scripts/kconfig/Makefile"; then
        oe_runmake -C ${S} O=${B} olddefconfig
    else
        oe_runmake -C ${S} O=${B} oldnoconfig
    fi
}

# MOD0512A (05.12.2026): pentru nucleele < 3.7 (vezi __anonymous). oldnoconfig din 3.2 pune simbolurile noi pe valoarea
# implicita (redenumit olddefconfig in 3.7), deci acelasi efect; UHID (3.6), BT_BCM, BT_INTEL, BT_RTL, BT_MTK si HID_GENERIC
# se cer numai daca nucleul le are in Kconfig. Pe linux-dreambox 3.2 raman cerute BT_HCIBTUSB si BT_HIDP (proba pe .config-ul
# DM800SE: R/MOD0512A/proba_kconfig_32.sh).
python hds_bt_configure_vechi() {
    import pathlib
    import re
    import subprocess
    source = pathlib.Path(d.getVar('S'))
    config = pathlib.Path(d.getVar('B')) / '.config'
    values = dict(re.findall(r'^CONFIG_(\w+)=(.*)$', config.read_text(), re.M))
    if values.get('USB') not in ('y', 'm'):
        return
    symbols = set()
    # BTF1512A: si controlerele (drivers/input/joystick: xpad) si receptoarele IR (drivers/media/rc: mceusb, imon)
    for folder in ('net/bluetooth', 'drivers/bluetooth', 'drivers/hid', 'drivers/input/joystick', 'drivers/media/rc'):
        for path in (source / folder).rglob('Kconfig*'):
            symbols.update(re.findall(r'^\s*(?:menu)?config\s+(\w+)', path.read_text(), re.M))
    options = []
    for name, value in re.findall(r'^CONFIG_(\w+)=(\w+)', pathlib.Path(d.getVar('HDS_BT_FRAGMENT')).read_text(), re.M):
        if name not in symbols:
            continue
        if name in ('BT', 'HID') and values.get(name) in ('y', 'm'):
            continue
        # BTF1512A: un driver incorporat (=y, ca hid-sony si xpad pe HiSilicon) ramane incorporat, nu trece pe modul
        if value == 'm' and values.get(name) == 'y':
            continue
        options += ['--module' if value == 'm' else '--enable', name]
    subprocess.check_call([str(source / 'scripts/config'), '--file', str(config)] + options)
    bb.build.exec_func('hds_bt_oldconfig_vechi', d)
    values = dict(re.findall(r'^CONFIG_(\w+)=(.*)$', config.read_text(), re.M))
    required = ['BT_HCIBTUSB', 'BT_HIDP']
    required += [name for name in ('UHID', 'BT_BCM', 'BT_INTEL', 'BT_RTL', 'BT_MTK', 'HID_GENERIC') if name in symbols]
    # a driver kept built in (=y, e.g. UHID and HID_GENERIC on the HiSilicon 4.4.176 kernels) is as good as a module
    missing = [name for name in required if values.get(name) not in ('y', 'm')]
    if missing:
        bb.fatal('Bluetooth USB/HID: missing modules for %s: %s' % (d.getVar('MACHINE'), ', '.join(missing)))
    bb.note('Bluetooth USB/HID modules verified for %s (kernel < 3.7)' % d.getVar('MACHINE'))
}

hds_bt_oldconfig_vechi() {
    if grep -qw olddefconfig ${S}/scripts/kconfig/Makefile; then
        oe_runmake -C ${S} O=${B} olddefconfig
    else
        oe_runmake -C ${S} O=${B} oldnoconfig
    fi
}

# MOD0512A (05.12.2026): pentru nucleele < 3.7 (vezi __anonymous). oldnoconfig din 3.2 pune simbolurile noi pe valoarea
# implicita (redenumit olddefconfig in 3.7), deci acelasi efect; UHID (3.6), BT_BCM, BT_INTEL, BT_RTL, BT_MTK si HID_GENERIC
# se cer numai daca nucleul le are in Kconfig. Pe linux-dreambox 3.2 raman cerute BT_HCIBTUSB si BT_HIDP (proba pe .config-ul
# DM800SE: R/MOD0512A/proba_kconfig_32.sh).
python hds_bt_configure_vechi() {
    import pathlib
    import re
    import subprocess
    source = pathlib.Path(d.getVar('S'))
    config = pathlib.Path(d.getVar('B')) / '.config'
    values = dict(re.findall(r'^CONFIG_(\w+)=(.*)$', config.read_text(), re.M))
    if values.get('USB') not in ('y', 'm'):
        return
    symbols = set()
    # BTF1512A: si controlerele (drivers/input/joystick: xpad) si receptoarele IR (drivers/media/rc: mceusb, imon)
    for folder in ('net/bluetooth', 'drivers/bluetooth', 'drivers/hid', 'drivers/input/joystick', 'drivers/media/rc'):
        for path in (source / folder).rglob('Kconfig*'):
            symbols.update(re.findall(r'^\s*(?:menu)?config\s+(\w+)', path.read_text(), re.M))
    options = []
    for name, value in re.findall(r'^CONFIG_(\w+)=(\w+)', pathlib.Path(d.getVar('HDS_BT_FRAGMENT')).read_text(), re.M):
        if name not in symbols:
            continue
        if name in ('BT', 'HID') and values.get(name) in ('y', 'm'):
            continue
        # BTF1512A: un driver incorporat (=y, ca hid-sony si xpad pe HiSilicon) ramane incorporat, nu trece pe modul
        if value == 'm' and values.get(name) == 'y':
            continue
        options += ['--module' if value == 'm' else '--enable', name]
    subprocess.check_call([str(source / 'scripts/config'), '--file', str(config)] + options)
    bb.build.exec_func('hds_bt_oldconfig_vechi', d)
    values = dict(re.findall(r'^CONFIG_(\w+)=(.*)$', config.read_text(), re.M))
    required = ['BT_HCIBTUSB', 'BT_HIDP']
    required += [name for name in ('UHID', 'BT_BCM', 'BT_INTEL', 'BT_RTL', 'BT_MTK', 'HID_GENERIC') if name in symbols]
    # a driver kept built in (=y, e.g. UHID and HID_GENERIC on the HiSilicon 4.4.176 kernels) is as good as a module
    missing = [name for name in required if values.get(name) not in ('y', 'm')]
    if missing:
        bb.fatal('Bluetooth USB/HID: missing modules for %s: %s' % (d.getVar('MACHINE'), ', '.join(missing)))
    bb.note('Bluetooth USB/HID modules verified for %s (kernel < 3.7)' % d.getVar('MACHINE'))
}

hds_bt_oldconfig_vechi() {
    if grep -qw olddefconfig ${S}/scripts/kconfig/Makefile; then
        oe_runmake -C ${S} O=${B} olddefconfig
    else
        oe_runmake -C ${S} O=${B} oldnoconfig
    fi
}

python __anonymous() {
    if bb.data.inherits_class('kernel', d):
        d.appendVarFlag('do_patch', 'postfuncs', ' hds_bt_patch')
        # MOD0512A (05.12.2026): nucleele mai vechi de 3.7 (Dreambox DM800SE, DM500HD, DM800, DM800SE V2: linux-dreambox 3.2)
        # nu au tinta olddefconfig si nici UHID (3.6): acolo ruleaza hds_bt_configure_vechi. Alegerea se face aici, nu in
        # hds_bt_configure, ca semnatura configurarii nucleului sa ramana aceeasi pe toate celelalte modele.
        import re
        m = re.match(r'(\d+)\.(\d+)', d.getVar('PV') or '')
        vechi = bool(m) and (int(m.group(1)), int(m.group(2))) < (3, 7)
        d.appendVarFlag('do_configure', 'postfuncs', ' hds_bt_configure_vechi' if vechi else ' hds_bt_configure')
        d.appendVarFlag('do_patch', 'file-checksums', ' %s:True' % d.getVar('HDS_BT_LEGACY_PATCH'))
        d.appendVarFlag('do_configure', 'file-checksums', ' %s:True' % d.getVar('HDS_BT_FRAGMENT'))
}
