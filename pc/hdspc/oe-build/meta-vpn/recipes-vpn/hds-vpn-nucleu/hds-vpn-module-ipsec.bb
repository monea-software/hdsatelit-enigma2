# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# hds-vpn-module-ipsec: module VPN construite de noi ca module separate din sursa ACELUIASI nucleu
# (work-shared/<masina>/kernel-source, .config si Module.symvers din kernel-build-artifacts). Nucleul instalat NU se
# schimba: reteta nu atinge linux-*, deci sarcinile nucleului au acelasi hash ca in imagine (paza in
# construieste-vpn-60.sh). Doua cazuri (hds-vpn-nucleu.inc, hds_vpn_din_sursa):
#  1. modulele IPsec care LIPSESC din nucleu (xfrm_algo, xfrm_user, esp4, xfrm4_mode_tunnel/transport, authenc):
#     u57 (V20, V30, Protek 4K X2) si u571 (V40): xfrm_algo, xfrm_user, esp4; vuduo4k: toate sase;
#  2. pe nucleele "expuse" (u57, u571: zona modulelor la 32,25 MB de capatul nucleului, fara ARM_MODULE_PLTS) TOATE
#     modulele VPN ale nucleului (tun, ppp_*, slhc, bsd_comp, crypto: authenc, cbc, ctr, echainiv, seqiv, gcm,
#     ghash-generic, gf128mul, drbg, jitterentropy_rng) se fac din nou cu -mlong-calls: altfel cad la insmod cu
#     "relocation 28 out of range"
#     cand nimeresc la inceputul zonei (vazut pe .122 la 11.11.2026 cu xfrm_user, esp4 si ppp_generic.ko al
#     nucleului).
# Pachetele: hds-kernel-module-<modul>-<ver> (KERNEL_MODULE_PACKAGE_PREFIX = "hds-"), ca sa nu se bata cu
# kernel-module-<modul>-<ver> ale nucleului; fisierele in /lib/modules/<ver>/extra, care la depmod (kmod 34) are
# intaietate fata de kernel/ cand acelasi modul e in amandoua (incercat pe PC).
# La compilare: CONFIG_<OPTIUNE>_MODULE=1 pentru modulele cu optiunea oprita in nucleu (sursa vede ce ar vedea intr-un
# nucleu cu optiunea =m; singura folosire, in xfrm_algo.c, e includerea lui net/esp.h; nicio parte din nucleul
# construit nu verifica aceste optiuni) si -mlong-calls pe nucleele expuse.
# Verificarea: vermagic, depmod -e -F System.map si verifica-salturi-module.py (construieste-vpn-60.sh); proba
# adevarata: insmod pe receptor (teste/proba_vpn_module_ipsec.sh).
SUMMARY = "Modulele VPN construite din sursa nucleului acestui receptor"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PV = "1.0"
PR = "r5"

require hds-vpn-nucleu.inc

inherit module

SRC_URI = "file://Makefile"
S = "${UNPACKDIR}"

KERNEL_MODULE_PACKAGE_PREFIX = "hds-"

# OE applies the output prefix to all modinfo dependencies. Only modules
# actually split from this recipe belong to that namespace; the rest are
# supplied by virtual/kernel. Run after the inherited module split function.
PACKAGESPLITFUNCS:append = " hds_vpn_module_dependencies"

python hds_vpn_module_dependencies () {
    prefix = d.getVar('KERNEL_MODULE_PACKAGE_PREFIX') or ''
    if not prefix:
        return
    pattern = prefix + (d.getVar('KERNEL_PACKAGE_NAME') or 'kernel') + '-module-'
    packages = set((d.getVar('PACKAGES') or '').split())
    for package in sorted(packages):
        if not package.startswith(pattern):
            continue
        dependencies = bb.utils.explode_dep_versions2(d.getVar('RDEPENDS:' + package) or '')
        corrected = {}
        for dependency, versions in dependencies.items():
            if dependency.startswith(pattern) and dependency not in packages:
                dependency = dependency[len(prefix):]
            constraints = corrected.setdefault(dependency, [])
            for version in versions:
                if version not in constraints:
                    constraints.append(version)
        d.setVar('RDEPENDS:' + package, bb.utils.join_deps(corrected, commasep=False))
}

# Vu+ Solo/Uno/Ultimo 4K (linux-vuplus 3.14.28): nucleul nu pune -std in KBUILD_CFLAGS, iar gcc-ul din 6.0 compileaza implicit
# C23 (bool si false sunt cuvinte cheie: "'bool' cannot be defined via 'typedef'" in include/linux/types.h). Reteta nucleului
# OE-Alliance le da prin KCFLAGS (-std=gnu17 si avertismentele lasate ne-erori); modulele de aici, la fel (B78, 18.11.2026,
# constructia 0.7.8 pe vuultimo4k). Pe celelalte nuclee KCFLAGS ramane gol, deci nimic schimbat.
KCFLAGS_HDS_314 = "-std=gnu17 -Wno-error=incompatible-pointer-types -Wno-error=int-conversion"
export KCFLAGS = ""
KCFLAGS:vuultimo4k = "${KCFLAGS_HDS_314}"
KCFLAGS:vusolo4k = "${KCFLAGS_HDS_314}"
KCFLAGS:vuuno4k = "${KCFLAGS_HDS_314}"

do_configure[depends] += "virtual/kernel:do_shared_workdir"

python do_configure () {
    import os, re, shutil
    cfg = hds_vpn_config(d)
    expus, de_facut = hds_vpn_din_sursa(d, cfg)
    s = d.getVar('S')
    sursa = d.getVar('STAGING_KERNEL_DIR')
    obj = []
    compuse = []
    flags = ['-mlong-calls'] if expus else []
    for o, m, surse, noua in de_facut:
        fisiere = surse.split('+')
        for f in fisiere:
            tinta = os.path.basename(f) if len(fisiere) > 1 else m + '.c'
            shutil.copy(os.path.join(sursa, f), os.path.join(s, tinta))
            # antetele locale (#include "x.h") din dosarul sursei: ppp_mppe.h, crypto/internal.h
            with open(os.path.join(sursa, f), errors='replace') as c:
                for h in re.findall(r'^\s*#\s*include\s+"([^"/]+)"', c.read(), re.M):
                    ch = os.path.join(sursa, os.path.dirname(f), h)
                    if os.path.exists(ch) and not os.path.exists(os.path.join(s, h)):
                        shutil.copy(ch, os.path.join(s, h))
        if len(fisiere) > 1:
            compuse.append('%s-y := %s' % (m, ' '.join(os.path.basename(f)[:-2] + '.o' for f in fisiere)))
        obj.append(m + '.o')
        if noua:
            flags.append('-DCONFIG_%s_MODULE=1' % o)
    with open(os.path.join(s, 'Kbuild'), 'w') as k:
        k.write('# scris de hds-vpn-module-ipsec do_configure din .config-ul nucleului (expus: %s)\n' % expus)
        k.write('obj-m := %s\n' % ' '.join(obj))
        for c in compuse:
            k.write(c + '\n')
        k.write('ccflags-y := %s\n' % ' '.join(flags))
        # ca in crypto/Makefile al nucleului: generatorul jitter refuza sa fie compilat cu optimizari
        k.write('CFLAGS_jitterentropy.o := -O0\n')
    bb.note('hds-vpn-module-ipsec: nucleul %s; %s' % ('EXPUS, toate cu -mlong-calls' if expus else 'sigur',
        ' '.join('%s%s' % (m, '(nou)' if n else '') for (_o, m, _f, n) in de_facut) or 'nimic de facut'))
}

# dosarul de lucru ramane (cativa MB): construieste-vpn-60.sh verifica vermagic, depmod si salturile pe .ko-urile din
# image/
RM_WORK_EXCLUDE += "${PN}"

# fara module de facut (nucleul le are pe toate si nu e expus), pachetul-umbrela al retetei ramane gol
ALLOW_EMPTY:${PN} = "1"
