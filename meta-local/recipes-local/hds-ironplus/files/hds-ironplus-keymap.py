#!/usr/bin/env python3
# HD Satelit (ICP2012A, 20.12.2026): adds the Icone Iron Plus remote to the hisi-ir.ko input device of the sf8008 drivers.
# hisi-ir.ko is an rc-core driver with its own scancode table (Octagon/Dreambox remotes); rc-core accepts new entries
# through EVIOCSKEYCODE, so the Icone keys (NEC address 0x02F9) are added next to the existing ones, nothing is removed.
# The table is /usr/share/hds-ironplus/ironplus.keys; the key codes below are the
# values of linux/input-event-codes.h (generated from it). Writes nothing to disk; messages go to /dev/kmsg (dmesg | grep hds-ironplus).
import fcntl, glob, os, struct, sys, time

TABLE = '/usr/share/hds-ironplus/ironplus.keys'
EVIOCSKEYCODE = 0x40084504  # _IOW('E', 0x04, unsigned int[2])
CODES = {
    'KEY_SLEEP': 142, 'KEY_WAKEUP': 143, 'KEY_UP': 103, 'KEY_DOWN': 108, 'KEY_RIGHT': 106, 'KEY_LEFT': 105,
    'KEY_OK': 352, 'KEY_EXIT': 174, 'KEY_MENU': 139, 'KEY_POWER': 116, 'KEY_VOLUMEUP': 115, 'KEY_VOLUMEDOWN': 114,
    'KEY_MUTE': 113, 'KEY_1': 2, 'KEY_2': 3, 'KEY_3': 4, 'KEY_4': 5, 'KEY_5': 6, 'KEY_6': 7, 'KEY_7': 8, 'KEY_8': 9,
    'KEY_9': 10, 'KEY_0': 11, 'KEY_RED': 398, 'KEY_GREEN': 399, 'KEY_YELLOW': 400, 'KEY_BLUE': 401,
    'KEY_REWIND': 168, 'KEY_FORWARD': 159, 'KEY_PREVIOUSSONG': 165, 'KEY_NEXTSONG': 163, 'KEY_STOP': 128,
    'KEY_INFO': 358, 'KEY_PLAYPAUSE': 164, 'KEY_FAVORITES': 364, 'KEY_CHANNELUP': 402, 'KEY_CHANNELDOWN': 403,
    'KEY_PAGEUP': 104, 'KEY_PAGEDOWN': 109, 'KEY_PLAY': 207, 'KEY_RECORD': 167, 'KEY_PVR': 366, 'KEY_F5': 63,
    'KEY_F6': 64, 'KEY_TV': 377, 'KEY_F7': 65, 'KEY_F8': 66, 'KEY_F9': 67, 'KEY_F10': 68, 'KEY_F11': 87,
    'KEY_F12': 88, 'KEY_FN_F': 482, 'KEY_FN_S': 483, 'KEY_F15': 185, 'KEY_F16': 186, 'KEY_EPG': 365, 'KEY_F17': 187,
    'KEY_F18': 188, 'KEY_HOME': 102, 'KEY_F22': 192, 'KEY_F23': 193, 'KEY_FILE': 144, 'KEY_SENDFILE': 145,
    'KEY_DELETEFILE': 146, 'KEY_TAPE': 384, 'KEY_SAT': 381, 'KEY_SAT2': 382, 'KEY_VCR': 379, 'KEY_VCR2': 380,
    'KEY_CD': 383, 'KEY_TAB': 15, 'KEY_BACKSPACE': 14, 'KEY_F24': 194, 'KEY_FN_F1': 466, 'KEY_FN_F2': 467,
    'KEY_F19': 189, 'KEY_ESC': 1,
}


def log(text):
    try:
        with open('/dev/kmsg', 'w') as k:
            k.write('hds-ironplus: %s\n' % text)
    except OSError:
        pass


def read_table(path):
    rows = []
    with open(path) as f:
        for line in f:
            line = line.split('#', 1)[0].split()
            if len(line) == 2 and line[1] in CODES:
                rows.append((int(line[0], 16), CODES[line[1]]))
    return rows


def find_device():
    # The hisi-ir input device has phys "hisiir/input0" (string in hisi-ir.ko of sf8008-hiko-20240104).
    for ev in sorted(glob.glob('/sys/class/input/event*')):
        try:
            phys = open(os.path.join(ev, 'device', 'phys')).read().strip()
        except OSError:
            continue
        if phys.startswith('hisiir'):
            return '/dev/input/' + os.path.basename(ev)
    return None


def main(wait=60):
    rows = read_table(sys.argv[1] if len(sys.argv) > 1 else TABLE)
    dev = None
    for _ in range(wait):
        dev = find_device()
        if dev and os.path.exists(dev):
            break
        time.sleep(1)
    if not dev:
        log('no hisiir input device, remote table not loaded')
        return 1
    ok = 0
    with open(dev, 'rb') as fd:
        for scancode, code in rows:
            try:
                fcntl.ioctl(fd, EVIOCSKEYCODE, struct.pack('II', scancode, code))
                ok += 1
            except OSError as e:
                log('0x%08x: %s' % (scancode, e))
    log('%d of %d Icone keys added to %s' % (ok, len(rows), dev))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
