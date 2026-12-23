"""Build a separate UBI staging tree. Keep the original root for QA and vendor checks."""
from pathlib import Path
import subprocess
import sys

# Keep writable parents for stick packages, plugins, opkg and local settings.
TREES = {
    'usr/share/zoneinfo', 'usr/share/alsa', 'usr/share/hdsatelit/licente',
    'lib/security', 'lib/udev',
    *('usr/lib/python3.14/' + p for p in ('encodings', 'lib-dynload', 'asyncio', 'ctypes', 'email', 'xml', 'urllib')),
    *('usr/lib/enigma2/python/' + p for p in ('Components', 'Screens', 'Tools')),
}
EARLY = ('libc.', 'ld.', 'libm.', 'libresolv.', 'busybox', 'init.', 'bash.', 'libtinfo',
         'libncurses', 'libcrypt.', 'libreadline')


def pack(root, store):
    store.mkdir()
    def descend(parent):
        for child in sorted(parent.iterdir()):
            if child.is_symlink() or child.name.startswith(EARLY):
                continue
            rel = child.relative_to(root).as_posix()
            if rel.startswith(('usr/share/hdsatelit/enigma-source', 'usr/lib/opkg', 'usr/softcams', 'usr/lib/package.lst')):
                continue
            if child.is_dir():
                if rel not in TREES and not rel.startswith('usr/lib/python3.14/site-packages/'):
                    descend(child)
                    continue
            elif not child.is_file() or child.stat().st_size < 2048 or child.name in ('plugin.py', 'plugin.pyc'):
                continue
            dest = store / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            child.rename(dest)
            child.symlink_to('/hds/base/' + rel)

    for name in ('usr', 'lib', 'sbin', 'bin'):
        descend(root / name)
    (root/'hds/base').mkdir(parents=True)
    table = root/'etc/inittab'
    data = table.read_text()
    anchor = 'si::sysinit:/etc/init.d/rcS'
    if data.count(anchor) != 1:
        raise ValueError('unexpected sysinit entry')
    # Keep /sbin/init as a symlink for the CFE initramfs. SysV waits for
    # sysinit entries in order. All tools for the mount stay on UBIFS.
    hook = root/'etc/hds-base'
    hook.write_text("""#!/bin/ash
bb=/bin/busybox.nosuid
[ -e /proc/mounts ] || $bb mount -t proc proc /proc
[ -b /dev/loop0 ] || $bb mount -t devtmpfs devtmpfs /dev
$bb mount -t squashfs -o loop,ro /hds/base.sqsh /hds/base || {
    echo 'HD Satelit: squashfs mount failed' >/dev/console
    exit 1
}
""")
    hook.chmod(0o755)
    table.write_text(data.replace(anchor, 'hs::sysinit:/etc/hds-base\n' + anchor))
    subprocess.run(['mksquashfs', str(store), str(root/'hds/base.sqsh'), '-noappend',
                    '-comp', 'xz', '-b', '1M', '-processors', '4', '-no-progress'], check=True)


if __name__ == '__main__':
    pack(*map(Path, sys.argv[1:]))
