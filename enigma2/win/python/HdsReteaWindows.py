# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Adaptoarele locale Windows, prin API-ul sistemului, fara ruta VPN."""
import ctypes as C
import socket


def adaptorLocal(nume, descriere, tip, stare, ip):
    text = (nume + " " + descriere).lower()
    virtuale = ("vpn", "hma", "tap-", "tap ", "tun ", "tunnel", "wireguard",
                "hyper-v", "vethernet", "virtual", "vmware", "bluetooth", "loopback")
    try:
        a = tuple(int(p) for p in ip.split("."))
    except ValueError:
        return False
    privat = len(a) == 4 and (a[0] == 10 or a[:2] == (192, 168) or
                             (a[0] == 172 and 16 <= a[1] <= 31))
    return stare == 1 and tip in (6, 71) and privat and not any(v in text for v in virtuale)


def adaptoare():
    """[{nume, descriere, ip, prefix, index}], numai Ethernet/Wi-Fi active."""
    from ctypes import wintypes as W

    class AdresaSoclu(C.Structure):
        _fields_ = [("pointer", C.c_void_p), ("lungime", C.c_int)]

    class Unicast(C.Structure):
        pass
    Unicast._fields_ = [("aliniere", C.c_ulonglong), ("urmator", C.POINTER(Unicast)),
        ("adresa", AdresaSoclu), ("originePrefix", C.c_int), ("origineSufix", C.c_int),
        ("dad", C.c_int), ("valid", W.ULONG), ("preferat", W.ULONG),
        ("lease", W.ULONG), ("prefix", C.c_ubyte)]

    class Adaptor(C.Structure):
        pass
    Adaptor._fields_ = [("aliniere", C.c_ulonglong), ("urmator", C.POINTER(Adaptor)),
        ("id", C.c_char_p), ("unicast", C.POINTER(Unicast)),
        ("anycast", C.c_void_p), ("multicast", C.c_void_p), ("dns", C.c_void_p),
        ("sufix", C.c_wchar_p), ("descriere", C.c_wchar_p), ("nume", C.c_wchar_p),
        ("mac", C.c_ubyte * 8), ("lungMac", W.ULONG), ("flags", W.ULONG),
        ("mtu", W.ULONG), ("tip", W.ULONG), ("stare", C.c_int)]

    api = C.WinDLL("iphlpapi").GetAdaptersAddresses
    api.argtypes = [W.ULONG, W.ULONG, C.c_void_p, C.POINTER(Adaptor), C.POINTER(W.ULONG)]
    api.restype = W.ULONG
    size = W.ULONG(16384)
    for _ in range(3):
        buf = C.create_string_buffer(size.value)
        p = C.cast(buf, C.POINTER(Adaptor))
        result = api(socket.AF_INET, 0x0e, None, p, C.byref(size))
        if result == 111:
            continue
        if result == 232:
            return []
        if result:
            raise OSError(result, "GetAdaptersAddresses")
        break
    else:
        raise OSError(111, "GetAdaptersAddresses")
    rez = []
    while p:
        a = p.contents
        u = a.unicast
        while u:
            v = u.contents
            if v.adresa.pointer and v.adresa.lungime >= 8:
                raw = C.string_at(v.adresa.pointer, v.adresa.lungime)
                if int.from_bytes(raw[:2], "little") == socket.AF_INET:
                    ip = socket.inet_ntoa(raw[4:8])
                    if adaptorLocal(a.nume or "", a.descriere or "", a.tip, a.stare, ip):
                        rez.append({"nume": a.nume or "", "descriere": a.descriere or "",
                            "ip": ip, "prefix": int(v.prefix),
                            "index": int(a.aliniere >> 32)})
            u = v.urmator
        p = a.urmator
    return rez
