# SPDX-License-Identifier: GPL-2.0-only
# Spider X loads the board API dynamically. Require an ordinary non-executable
# stack for the catalogued ARM build. Never change the SX88 V2 package.
PR:append:spiderx4k = ".spx1"
DEPENDS:append:spiderx4k = " python3-native"

do_install:append:spiderx4k() {
    ${STAGING_BINDIR_NATIVE}/python3-native/python3 - "${D}${libdir}/libhi_msp.so" <<'PYEOF'
from pathlib import Path
import hashlib, struct, sys
f = Path(sys.argv[1])
if f.is_symlink() or not f.is_file():
    raise SystemExit("Spider X: expected a regular board library")
data = bytearray(f.read_bytes())
if hashlib.sha256(data).hexdigest() != '60d440b15867b732664174b1619e300b586efdcc0d4ff2b400033b0bf87712f5':
    raise SystemExit("Spider X: unexpected original libhi_msp.so")
off, = struct.unpack_from('<I', data, 28)
size, count = struct.unpack_from('<HH', data, 42)
stacks = [p for p in range(off, off+count*size, size) if struct.unpack_from('<I', data, p)[0] == 0x6474e551]
if len(stacks) != 1 or struct.unpack_from('<I', data, stacks[0]+24)[0] != 7:
    raise SystemExit("Spider X: unexpected PT_GNU_STACK")
struct.pack_into('<I', data, stacks[0]+24, 6)
if hashlib.sha256(data).hexdigest() != '29937402c6e7e44757068abd871366078a6df8eceecd3db15d510d440385ccd9':
    raise SystemExit("Spider X: unexpected hardened libhi_msp.so")
f.write_bytes(data)
PYEOF
}
