# SPDX-License-Identifier: GPL-2.0-only
"""Select the driver's existing backport paths only for the pinned SM1 tree."""
from pathlib import Path
import re,sys
source=Path(sys.argv[1])/'os_dep/linux/ioctl_cfg80211.c'
header=(Path(sys.argv[2])/'include/net/cfg80211.h').read_text()
assert 'unsigned int link_id, u16 punct_bitmap' in header
s=source.read_text()
# 16b721e exposes MLO callbacks, links[0] and puncture arguments on 5.15.196.
s,n=re.subn(r'KERNEL_VERSION\((?:6, [013], 0|5, *19, 2)\)', 'KERNEL_VERSION(5, 15, 196)', s)
if n!=13: raise ValueError(f'Unexpected cfg80211 version guards: {n}')
source.write_text(s)
# The vendor kernel namespaces its exported VFS functions.
entry=Path(sys.argv[1])/'os_dep/linux/os_intfs.c'
decl='MODULE_IMPORT_NS(VFS_internal_I_am_really_a_filesystem_and_am_NOT_a_driver);'
if decl not in entry.read_text():
    with entry.open('a') as f: f.write('\n'+decl+'\n')
