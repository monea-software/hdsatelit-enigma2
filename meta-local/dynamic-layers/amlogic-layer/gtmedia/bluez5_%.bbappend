# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# XCONN X-CYBER (XCB1712A, 17.12.2026): the OE-A patch gtx-bluetooth-init.patch (meta-oe bluez5, on gtmedia-combo) makes
# /etc/init.d/bluetooth wait up to 15 s for hci0 and the D-Bus socket before bluetoothd, inside the boot sequence. On a
# receiver without a Bluetooth adapter the interface started 15 s later (one cause of the slow first start and of the
# E305 alarm seen on X-CYBER). On xcyber the wait and the start of bluetoothd go to a background subshell; the script
# returns at once.
python hds_xcyber_bluetooth_fundal() {
    import pathlib
    if d.getVar('MACHINE') != 'xcyber':
        return
    f = pathlib.Path(d.getVar('D') + d.getVar('sysconfdir') + '/init.d/bluetooth')
    if not f.is_file():
        return
    linii = f.read_text().split('\n')
    if any('HDS: waiting in the background' in l for l in linii):
        return
    try:
        inceput = next(i for i, l in enumerate(linii) if l.strip() == 'for attempt in $(seq 1 15); do')
        sfarsit = next(i for i in range(inceput, len(linii)) if linii[i].strip().startswith('start-stop-daemon --start --background'))
    except StopIteration:
        bb.fatal('xcyber: /etc/init.d/bluetooth nu mai are asteptarea de 15 s a peticului OE-A; de revazut')
    indent = linii[inceput][:len(linii[inceput]) - len(linii[inceput].lstrip())]
    bloc = linii[inceput:sfarsit + 1]
    nou = [indent + '# HDS: waiting in the background (XCB1712A), so the interface does not wait for the Bluetooth adapter', indent + '(']
    nou += bloc
    nou += [indent + ') </dev/null >/dev/null 2>&1 &']
    linii[inceput:sfarsit + 1] = nou
    f.write_text('\n'.join(linii))
}
do_install[postfuncs] += "${@'hds_xcyber_bluetooth_fundal' if d.getVar('MACHINE') == 'xcyber' else ''}"
