# SPDX-License-Identifier: GPL-2.0-only
"""patterns.py START-LIST OUT: run with the Python of the image (32 bits: its limits are written in the compiled patterns)."""
import marshal
import re._compiler as c
import re._parser as p
import sys

known, made = {}, {}
with open(sys.argv[1], encoding="utf-8") as f:
    exec(f.read(), known)
for flags, text in known["PATTERNS"]:
    t = p.parse(text, flags)
    code = c._code(t, flags)
    names = t.state.groupdict
    index = [None] * t.state.groups
    for k, i in names.items():
        index[i] = k
    made[flags, text] = flags | t.state.flags, b"".join(x.to_bytes(4, "little") for x in code), t.state.groups - 1, dict(names), tuple(index)
with open(sys.argv[2], "wb") as f:
    f.write(marshal.dumps(made))
print("patterns", len(made))
