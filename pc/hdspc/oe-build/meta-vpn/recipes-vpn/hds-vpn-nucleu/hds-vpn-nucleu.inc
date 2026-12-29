# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# hds-vpn-nucleu.inc: ce module de nucleu cere fiecare fel de VPN, comun pentru hds-vpn-nucleu.bb (pachetele-umbrela)
# si hds-vpn-module-ipsec.bb (modulele construite de noi din sursa ACELUIASI nucleu).
# Forma: OPTIUNE:modul (CONFIG_<OPTIUNE> din .config-ul nucleului construit; modul = numele fisierului .ko, deci
# pachetul nucleului kernel-module-<modul cu - in loc de _>-<KERNEL_VERSION>, numele dat de kernel-module-split;
# pachetele lui hds-vpn-module-ipsec au in fata "hds-": hds-kernel-module-<modul>-<KERNEL_VERSION>).
# OPTIUNE poate fi "A|B": conteaza prima care exista in .config (pe 4.4 crypto_null.o vine din CRYPTO_NULL2, pe 4.1
# si 3.x din CRYPTO_NULL).
# Algoritmii IPsec acoperiti: aes-cbc / aes-gcm / 3des, hmac-sha1 / hmac-sha256 / hmac-md5. SHA384/512 si
# chacha20poly1305 NU sunt in niciun nucleu al imaginii (CONFIG_CRYPTO_SHA512 si CHACHA20POLY1305 opriti), deci
# propunerile ESP din HdsVpn.py nu le folosesc (IKE le poate folosi: el e in OpenSSL).
#
# Nucleele "expuse" (11.11.2026, proba pe .122 si verifica-salturi-module.py): pe V20/V30/Protek 4K X2 (u57) si V40
# (u571) zona modulelor incepe la PAGE_OFFSET - 24 MB, codul nucleului se termina la 32,25 MB de ea, iar
# CONFIG_ARM_MODULE_PLTS e oprit: un modul pus la inceputul zonei nu poate sari (BL, +-32 MB) la functiile de la
# capatul nucleului (_raw_spin_lock_bh, mutex_lock). Acolo cad la insmod chiar si tun.ko, ppp_generic.ko si gcm.ko ale
# nucleului. Pe nucleele expuse hds-vpn-module-ipsec reface TOATE modulele VPN din lista de mai jos cu -mlong-calls
# (apel prin adresa intreaga, fara limita), in /lib/modules/<ver>/extra (au intaietate fata de kernel/ la depmod),
# iar umbrelele cer pachetele noastre in locul celor ale nucleului. Pe celelalte nuclee (distanta sub 32 MB) se fac
# numai modulele IPsec care lipsesc.

HDS_VPN_TUN = "TUN:tun"

# wg-quick full-tunnel rules and the plugin's firewall. Builtins need no package.
HDS_VPN_FIREWALL = "NETFILTER_XTABLES:x_tables IP_NF_IPTABLES:ip_tables IP_NF_FILTER:iptable_filter \
    NF_CONNTRACK:nf_conntrack NF_CONNTRACK_IPV4:nf_conntrack_ipv4 NF_CONNTRACK_IPV6:nf_conntrack_ipv6 \
    NF_DEFRAG_IPV4:nf_defrag_ipv4 NF_DEFRAG_IPV6:nf_defrag_ipv6 \
    IP_NF_RAW:iptable_raw IP_NF_MANGLE:iptable_mangle IP_NF_TARGET_REJECT:ipt_REJECT \
    IP6_NF_IPTABLES:ip6_tables IP6_NF_FILTER:ip6table_filter IP6_NF_RAW:ip6table_raw \
    IP6_NF_MANGLE:ip6table_mangle IP6_NF_TARGET_REJECT:ip6t_REJECT \
    NETFILTER_XT_MARK:xt_mark NETFILTER_XT_CONNMARK:xt_connmark \
    NETFILTER_XT_MATCH_ADDRTYPE:xt_addrtype NETFILTER_XT_MATCH_CONNTRACK:xt_conntrack \
    NETFILTER_XT_MATCH_COMMENT:xt_comment NETFILTER_XT_MATCH_MULTIPORT:xt_multiport"

# HD51's shipped kernel has these disabled; build from its own kernel sources.
HDS_VPN_FIREWALL_LIPSA = "IP_NF_RAW NETFILTER_XT_MATCH_ADDRTYPE IP6_NF_RAW IP6_NF_MANGLE"
HDS_VPN_SURSE:append:hd51 = " IP_NF_RAW:net/ipv4/netfilter/iptable_raw.c \
    NETFILTER_XT_MATCH_ADDRTYPE:net/netfilter/xt_addrtype.c \
    IP6_NF_RAW:net/ipv6/netfilter/ip6table_raw.c IP6_NF_MANGLE:net/ipv6/netfilter/ip6table_mangle.c"

HDS_VPN_PPP = "PPP:ppp_generic PPP_ASYNC:ppp_async PPP_SYNC_TTY:ppp_synctty PPP_MPPE:ppp_mppe \
    PPP_DEFLATE:ppp_deflate PPP_BSDCOMP:bsd_comp SLHC:slhc CRYPTO_ARC4:arc4 CRYPTO_ECB:ecb CRYPTO_SHA1:sha1_generic \
    ZLIB_DEFLATE:zlib_deflate ZLIB_INFLATE:zlib_inflate"

HDS_VPN_IPSEC = "XFRM_ALGO:xfrm_algo XFRM_USER:xfrm_user INET_ESP:esp4 INET_XFRM_MODE_TUNNEL:xfrm4_mode_tunnel \
    INET_XFRM_MODE_TRANSPORT:xfrm4_mode_transport CRYPTO_AUTHENC:authenc CRYPTO_ECHAINIV:echainiv CRYPTO_SEQIV:seqiv \
    CRYPTO_NULL2|CRYPTO_NULL:crypto_null CRYPTO_GCM:gcm CRYPTO_GHASH:ghash_generic CRYPTO_GF128MUL:gf128mul \
    CRYPTO_CTR:ctr CRYPTO_CBC:cbc CRYPTO_AES:aes_generic CRYPTO_DES:des_generic CRYPTO_SHA1:sha1_generic \
    CRYPTO_SHA256:sha256_generic CRYPTO_HMAC:hmac CRYPTO_MD5:md5 CRYPTO_DRBG:drbg CRYPTO_JITTERENTROPY:jitterentropy_rng"

# Modulele pe care hds-vpn-module-ipsec le stie construi din sursa nucleului: OPTIUNE:fisierul sursa (numele
# modulului = numele fisierului) sau OPTIUNE:modul=sursa1+sursa2 (modul din mai multe fisiere, ca jitterentropy_rng).
# Ordinea conteaza pentru citit (cele folosite inaintea celor care le folosesc).
# drbg si jitterentropy_rng: echainiv si seqiv (IV-ul ESP) cer generatorul "stdrng"; pe u57/u571 sunt module (=m) in
# pericol, iar fara ele `ip xfrm state add` cade cu ENOENT (vazut pe .122 la 19:15).
HDS_VPN_SURSE = "IP_NF_FILTER:net/ipv4/netfilter/iptable_filter.c IP_NF_MANGLE:net/ipv4/netfilter/iptable_mangle.c \
    TUN:drivers/net/tun.c SLHC:drivers/net/slip/slhc.c PPP:drivers/net/ppp/ppp_generic.c \
    PPP_ASYNC:drivers/net/ppp/ppp_async.c PPP_SYNC_TTY:drivers/net/ppp/ppp_synctty.c PPP_MPPE:drivers/net/ppp/ppp_mppe.c \
    PPP_DEFLATE:drivers/net/ppp/ppp_deflate.c PPP_BSDCOMP:drivers/net/ppp/bsd_comp.c \
    CRYPTO_GF128MUL:crypto/gf128mul.c CRYPTO_GHASH:crypto/ghash-generic.c CRYPTO_GCM:crypto/gcm.c CRYPTO_CTR:crypto/ctr.c \
    CRYPTO_CBC:crypto/cbc.c CRYPTO_SEQIV:crypto/seqiv.c CRYPTO_ECHAINIV:crypto/echainiv.c CRYPTO_AUTHENC:crypto/authenc.c \
    CRYPTO_JITTERENTROPY:jitterentropy_rng=crypto/jitterentropy.c+crypto/jitterentropy-kcapi.c CRYPTO_DRBG:crypto/drbg.c \
    XFRM_ALGO:net/xfrm/xfrm_algo.c XFRM_USER:net/xfrm/xfrm_user.c INET_ESP:net/ipv4/esp4.c \
    INET_XFRM_MODE_TUNNEL:net/ipv4/xfrm4_mode_tunnel.c INET_XFRM_MODE_TRANSPORT:net/ipv4/xfrm4_mode_transport.c"

# Fara de ele ESP nu merge deloc: se fac din sursa pe ORICE nucleu unde lipsesc (n sau nevazute).
HDS_VPN_IPSEC_LIPSA = "XFRM_ALGO XFRM_USER INET_ESP INET_XFRM_MODE_TUNNEL INET_XFRM_MODE_TRANSPORT CRYPTO_AUTHENC"


def hds_vpn_config(d):
    """dict CONFIG_* -> valoare din .config-ul nucleului construit (work-shared/<masina>/kernel-build-artifacts)"""
    import os
    cale = os.path.join(d.getVar('STAGING_KERNEL_BUILDDIR'), '.config')
    cfg = {}
    with open(cale) as f:
        for rand in f:
            rand = rand.strip()
            if rand.startswith('CONFIG_') and '=' in rand:
                k, v = rand.split('=', 1)
                cfg[k[7:]] = v
    return cfg

def hds_vpn_optiune(cfg, o):
    """valoarea optiunii "A|B": a primei care exista in .config (sau None)"""
    for x in o.split('|'):
        if x in cfg:
            return cfg[x]
    return None

def hds_vpn_kver(d):
    import os
    with open(os.path.join(d.getVar('STAGING_KERNEL_BUILDDIR'), 'kernel-abiversion')) as f:
        return f.read().strip()

def hds_vpn_pachet(modul, kver, al_nostru=False):
    return '%skernel-module-%s-%s' % ('hds-' if al_nostru else '', modul.replace('_', '-').lower(), kver)


def hds_vpn_wireguard(cfg, kver):
    """Kernel ABI dependencies; external WireGuard is needed unless builtin."""
    if cfg.get('WIREGUARD') == 'y':
        return []
    dep = [hds_vpn_pachet('wireguard', kver)]
    if cfg.get('IPV6') == 'm':
        dep.append(hds_vpn_pachet('ipv6', kver))
    if cfg.get('NET_UDP_TUNNEL') == 'm':
        dep.append(hds_vpn_pachet('udp_tunnel', kver))
        if cfg.get('IPV6') in ('y', 'm'):
            dep.append(hds_vpn_pachet('ip6_udp_tunnel', kver))
    return dep

def hds_vpn_expus(d, cfg):
    """True pe nucleele ARM unde codul nucleului se termina la >= 32 MB de inceputul zonei de module, fara
    ARM_MODULE_PLTS (acelasi calcul ca oe-build/verifica-salturi-module.py)"""
    import os, re
    if cfg.get('ARM') != 'y' or cfg.get('ARM_MODULE_PLTS') == 'y':
        return False
    po = int(cfg.get('PAGE_OFFSET', '0xC0000000'), 16)
    mv = None
    with open(os.path.join(d.getVar('STAGING_KERNEL_DIR'), 'arch', 'arm', 'include', 'asm', 'memory.h')) as f:
        for rand in f:
            x = re.match(r'\s*#define\s+MODULES_VADDR\s+\(PAGE_OFFSET\s*-\s*(?:(\d+)\s*\*\s*1024\s*\*\s*1024|SZ_(\d+)M)\)', rand)
            if x:
                mv = po - int(x.group(1) or x.group(2)) * 1024 * 1024
                break
    etext = 0
    with open(os.path.join(d.getVar('STAGING_KERNEL_BUILDDIR'), 'System.map-%s' % hds_vpn_kver(d))) as f:
        for rand in f:
            if rand.rstrip().endswith(' _etext'):
                etext = int(rand.split()[0], 16)
                break
    if mv is None or not etext:
        bb.fatal('hds-vpn: nu stiu MODULES_VADDR sau _etext pentru nucleul %s' % hds_vpn_kver(d))
    return etext - mv >= 32 * 1024 * 1024 - 65536

def hds_vpn_din_sursa(d, cfg):
    """(expus, [(optiune, modul, surse "a.c+b.c", optiune_noua)]) de construit de hds-vpn-module-ipsec"""
    import os
    sursa = d.getVar('STAGING_KERNEL_DIR')
    lipsa = d.getVar('HDS_VPN_IPSEC_LIPSA').split()
    # Kconfig selects NETFILTER_XTABLES for the IPv4 iptables core.
    # A missing core cannot be fixed by building just the table modules.
    if cfg.get('IP_NF_IPTABLES') in ('y', 'm'):
        lipsa += ['IP_NF_FILTER', 'IP_NF_MANGLE']
    if d.getVar('MACHINE') == 'hd51':
        lipsa += d.getVar('HDS_VPN_FIREWALL_LIPSA').split()
    expus = hds_vpn_expus(d, cfg)
    r = []
    for x in d.getVar('HDS_VPN_SURSE').split():
        o, f = x.split(':', 1)
        if '=' in f:
            m, f = f.split('=', 1)
        else:
            m = os.path.basename(f)[:-2]
        if not all(os.path.exists(os.path.join(sursa, y)) for y in f.split('+')):
            continue
        v = cfg.get(o)
        if o in lipsa and v not in ('y', 'm'):
            r.append((o, m, f, True))
        elif expus and v == 'm':
            r.append((o, m, f, False))
    return expus, r
