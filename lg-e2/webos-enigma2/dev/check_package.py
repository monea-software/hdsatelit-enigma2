# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-only
"""The last look at a package before people get it: check_package.py FILE.ipk [WORD ...]
One number everywhere; no address of a home network, hardware address, account, path of a PC or journal in it (WORD: more to look for, for example the names of the receivers of the
house); no closed library of the maker of a board; nobody's settings. Prints what it finds, ends with 1 when something must not go out."""
import gzip
import io
import re
import sys
import tarfile
from collections import Counter

LOOK = {
    "home address": rb"(?<![\d.])(?:192\.168\.(?!0\.0|1\.(?:0|1|10|20|50|100|254|255)(?!\d)|0\.(?:1|10|100|254)(?!\d)|178\.1(?!\d))\d{1,3}\.\d{1,3})(?![\d.])",
    "path of a PC": rb"(?i)[a-z]:[/\\]+(?:users|programare|hds-g[p]t)|/mnt/[a-z]/(?:hds|programare|users)|/home/(?!root)[a-z]+/|hds-g[p]t",
    "token or password": rb"\"(?:jeton|AccessToken)\": ?\"[0-9A-Za-z-]{12,}|(?:api_key|X-Emby-Token)=[0-9a-f]{16,}",
}
CLOSED = re.compile(r"/(?:libhi_[^/]*|libhiaccel[^/]*|libmali[^/]*|hi_[a-z0-9_]+\.ko|[^/]+\.ko|libdreamboxauth[^/]*)$")
PERSON = re.compile(r"servere-media|hds_iptv/|state/.|\.log$|crash|lamedb$|hds-receptor|/ssh.*key|id_rsa")


def main():
    words = {w: re.compile(re.escape(w.encode()), re.I) for w in sys.argv[2:]}
    look = {k: re.compile(v) for k, v in LOOK.items()}
    found, closed, person, versions, size, count = Counter(), [], [], {}, 0, 0
    where = {}
    with open(sys.argv[1], "rb") as f:
        assert f.read(8) == b"!<arch>\n"
        while h := f.read(60):
            name, n = h[:16].decode().strip(), int(h[48:58])
            start = f.tell()
            if name.startswith(("control", "data")):
                with tarfile.open(fileobj=io.BytesIO(f.read(n)), mode="r:gz") as t:
                    for m in t:
                        count += 1
                        if CLOSED.search(m.name):
                            closed.append(m.name)
                        if PERSON.search(m.name):
                            person.append(m.name)
                        if not m.isfile():
                            continue
                        d = t.extractfile(m).read()
                        size += len(d)
                        base = m.name.split("/")[-1]
                        if m.name == "control" or base in ("appinfo.json", "package.json", "packageinfo.json", "steps.js") and "/root/" not in m.name or m.name.endswith(("root/etc/image-version", "root/usr/lib/enigma.info")):
                            versions[m.name.split("com.hdsatelit.")[-1]] = [x.decode() for x in re.findall(rb"(?m)(?:[Vv]ersion|VERSION)\W{1,6}([0-9][0-9.]+)", d[:4000])]
                        if d[:2] == b"\x1f\x8b":
                            try:
                                d += gzip.decompress(d)
                            except (OSError, EOFError):
                                pass
                        for k, r in list(look.items()) + list(words.items()):
                            for x in r.findall(d):
                                key = (k, x.decode("latin-1")[:60])
                                found[key] += 1
                                where.setdefault(key, []).append(m.name.split("/root/")[-1])
            f.seek(start + n + n % 2)
    print(count, "entries,", size, "bytes")
    print("numbers:", versions)
    print("closed:", closed or "none", "\nof a person:", person or "none")
    for (k, x), n in found.most_common():
        print("%s: %s x%d in %s" % (k, x, n, sorted(set(where[(k, x)]))[:4]))
    print("END", len(found))
    return bool(found or closed)


if __name__ == "__main__":
    sys.exit(main())
