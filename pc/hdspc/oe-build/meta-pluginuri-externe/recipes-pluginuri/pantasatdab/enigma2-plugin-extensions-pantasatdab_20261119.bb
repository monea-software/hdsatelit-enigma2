SUMMARY = "PantaSat DAB and MPE satellite radio"
HOMEPAGE = "https://www.satellitescommunity.de/forum/index.php?postID=76227&thread/3724-enigma2-plugins-tools-for-dxing-and-feed-hunting/="
# Preserve the author's own notice; this is not relabelled as GPL/MIT.
LICENSE = "LicenseRef-PantaSat-Notice"
LIC_FILES_CHKSUM = "file://usr/lib/enigma2/python/Plugins/Extensions/PantaSatDAB/README.txt;beginline=1;endline=4;md5=dd3716b18960f8827abd2efbcff08b71"
NO_GENERIC_LICENSE[LicenseRef-PantaSat-Notice] = "usr/lib/enigma2/python/Plugins/Extensions/PantaSatDAB/README.txt"
# OE-Core 6.0 cauta steagul dupa numele fara prefixul LicenseRef- (oe.license.get_license_path, LicenseRef.name).
NO_GENERIC_LICENSE[PantaSat-Notice] = "usr/lib/enigma2/python/Plugins/Extensions/PantaSatDAB/README.txt"
SRC_URI = "https://drive.usercontent.google.com/download?id=1D5bp6-eooL0qjDnlLgsSY6FQcgaAGp8K&export=download&confirm=t;downloadfilename=pantasatdab-20261119.ipk;unpack=0"
SRC_URI[sha256sum] = "47cf0555a83542fbecd99c3ac6f3221148d3b62ab12c198fed219032089ca7d0"
S = "${@d.getVar('UNPACKDIR') or d.getVar('WORKDIR')}/pantasatdab"
inherit allarch

python do_unpack:append() {
    import io
    import os
    import tarfile
    folder = d.getVar('UNPACKDIR') or d.getVar('WORKDIR')
    archive = os.path.join(folder, 'pantasatdab-20261119.ipk')
    with open(archive, 'rb') as stream:
        data = stream.read(8 * 1024 * 1024)
    if not data.startswith(b'!<arch>\n'):
        bb.fatal('PantaSat DAB: expected an original ar package')
    pos, payload = 8, None
    while pos + 60 <= len(data):
        header = data[pos:pos + 60]
        size = int(header[48:58])
        name = header[:16].decode('ascii').strip().rstrip('/')
        body = data[pos + 60:pos + 60 + size]
        if len(body) != size:
            bb.fatal('PantaSat DAB: truncated package')
        if name.startswith('data.tar'):
            payload = body
        pos += 60 + size + size % 2
    if payload is None:
        bb.fatal('PantaSat DAB: missing payload')
    prefix = 'usr/lib/enigma2/python/Plugins/Extensions/PantaSatDAB/'
    target = d.getVar('S')
    with tarfile.open(fileobj=io.BytesIO(payload)) as source:
        for member in source.getmembers():
            if member.isdir():
                continue
            name = member.name[2:] if member.name.startswith('./') else member.name
            if not member.isfile() or not name.startswith(prefix) or '..' in name.split('/'):
                bb.fatal('PantaSat DAB: unexpected payload entry')
            path = os.path.join(target, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with source.extractfile(member) as stream, open(path, 'wb') as output:
                output.write(stream.read())
            os.chmod(path, member.mode & 0o777)
}

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    install -d ${D}${libdir}/enigma2/python/Plugins/Extensions
    cp -R ${S}/usr/lib/enigma2/python/Plugins/Extensions/PantaSatDAB ${D}${libdir}/enigma2/python/Plugins/Extensions/
}

# Original package hooks are not executed or copied: installation does not restart the running GUI.
FILES:${PN} = "${libdir}/enigma2/python/Plugins/Extensions/PantaSatDAB"
# Enigma2 imaginii se numeste enigma2-hdsatelit; nimic nu ofera "enigma2", deci pachetul nu s-ar fi putut nici construi,
# nici instala (ca la TVManager din acelasi strat).
RDEPENDS:${PN} = "enigma2-hdsatelit python3-core python3-crypt python3-ctypes python3-datetime python3-fcntl python3-io python3-json python3-threading libfaad2"
CONFFILES:${PN} = "${libdir}/enigma2/python/Plugins/Extensions/PantaSatDAB/transponder_dab.txt ${libdir}/enigma2/python/Plugins/Extensions/PantaSatDAB/radio_ip.txt ${libdir}/enigma2/python/Plugins/Extensions/PantaSatDAB/pid_noti.txt ${libdir}/enigma2/python/Plugins/Extensions/PantaSatDAB/elenchi/*.json"
