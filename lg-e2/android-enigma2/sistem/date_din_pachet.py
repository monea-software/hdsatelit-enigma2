# -*- coding: utf-8 -*-
"""E2A2412A: is there anything personal in a package of the system? Lists the settings files in it and every e-mail address, home network address, MAC and
account found in its text files.   py -3.12 -I date_din_pachet.py sistem.tar.gz > list.txt"""
import tarfile, re, sys
ad = {}
for sursa in sys.argv[1:]:
    print("==", sursa)
    with tarfile.open(sursa) as t:
        for m in t:
            n = m.name.lstrip("./")
            if re.match(r"(etc/(enigma2|tuxbox|vpn|openvpn|wpa|network|NetworkManager|ncam|oscam|passwd|shadow|hostname|wireguard|samba|dropbear|ssh|hdsatelit)|home|root|media|var/lib|tmp|usr/keys)", n) and m.isfile():
                print("%8d %s" % (m.size, n))
            if m.isfile() and m.size < 3_000_000 and re.search(r"\.(conf|cfg|xml|json|txt|tv|radio|ini|sh|server|user|cwf|list|key|m3u8?|yml)$|^etc/", n):
                d = t.extractfile(m).read()
                for x in set(re.findall(rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,6}|192\.168\.\d+\.\d+|username=[^&\s\"']{3,}|password=[^&\s\"']{3,}|(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", d)):
                    ad.setdefault(x.decode("latin1"), set()).add(n)
print("\naddresses, accounts, MACs in text files:")
for k, v in sorted(ad.items()):
    print("  %-45s %s" % (k[:45], ", ".join(sorted(v))[:150]))
