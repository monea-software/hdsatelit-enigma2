SUMMARY = "PantaSat SDR Radio original, cu dependintele pentru DAB si FM"
HOMEPAGE = "https://www.satellitescommunity.de/forum/index.php?thread/3724-enigma2-plugins-tools-for-dxing-and-feed-hunting/&pageNo=5"
LICENSE = "LicenseRef-PantaSat-SDR-Notice"
LIC_FILES_CHKSUM = "file://PANTASAT-NOTICE;md5=529e1ae3bb48d40875d4e5fdccddf611"
NO_GENERIC_LICENSE[LicenseRef-PantaSat-SDR-Notice] = "PANTASAT-NOTICE"
NO_GENERIC_LICENSE[PantaSat-SDR-Notice] = "PANTASAT-NOTICE"
PV = "1.9.1"
PR = "r0"

# Sursa autorului, postarea 87 din 08.12.2026. Gazda intoarce o pagina de
# descarcare, de aceea rezolvam legatura si verificam arhiva, nu HTML-ul.
PANTASAT_ARCHIVE = "pantasatsdr-1.9.1.zip"
SRC_URI = "https://www.mediafire.com/file/8uf8rltvk8psoe5/enigma2-plugin-extensions-pantasatsdr_1.9.1_all.zip/file;downloadfilename=${PANTASAT_ARCHIVE};unpack=0"
SRC_URI[sha256sum] = "7922ea765b37b5332e77917af1eefd32e4e0cce58849b8225ed48827b2eb8663"
S = "${UNPACKDIR}/pantasatsdr"
inherit allarch

python do_fetch() {
    import hashlib
    import html
    import os
    import re
    import urllib.parse
    import urllib.request
    target = os.path.join(d.getVar('DL_DIR'), d.getVar('PANTASAT_ARCHIVE'))
    wanted = d.getVarFlag('SRC_URI', 'sha256sum')
    if os.path.isfile(target):
        with open(target, 'rb') as stream:
            if hashlib.sha256(stream.read()).hexdigest() == wanted:
                return
        bb.fatal('PantaSat SDR: arhiva locala are alta amprenta')
    if d.getVar('BB_NO_NETWORK') == '1':
        bb.fatal('PantaSat SDR: arhiva verificata lipseste din DL_DIR')
    url = d.getVar('SRC_URI').split(';', 1)[0]
    with urllib.request.urlopen(url, timeout=60) as response:
        page = response.read(2 * 1024 * 1024).decode('utf-8')
    links = re.findall(r'href="(https://download[^\"]+)"', page)
    if not links:
        bb.fatal('PantaSat SDR: lipseste legatura originala de descarcare')
    link = html.unescape(links[0])
    host = urllib.parse.urlsplit(link).hostname or ''
    if not host.endswith('.mediafire.com'):
        bb.fatal('PantaSat SDR: gazda de descarcare neasteptata')
    with urllib.request.urlopen(link, timeout=60) as response:
        data = response.read(4 * 1024 * 1024)
    if hashlib.sha256(data).hexdigest() != wanted:
        bb.fatal('PantaSat SDR: sursa autorului are alta amprenta')
    os.makedirs(os.path.dirname(target), exist_ok=True)
    temporary = target + '.psr-download'
    with open(temporary, 'wb') as stream:
        stream.write(data)
    os.replace(temporary, target)
}
do_fetch[network] = "1"

python do_unpack() {
    import io
    import os
    import tarfile
    import zipfile
    archive = os.path.join(d.getVar('DL_DIR'), d.getVar('PANTASAT_ARCHIVE'))
    with zipfile.ZipFile(archive) as source:
        names = source.namelist()
        expected = 'enigma2-plugin-extensions-pantasatsdr_1.9.1_all.ipk'
        if names != [expected] or source.getinfo(expected).file_size > 4 * 1024 * 1024:
            bb.fatal('PantaSat SDR: continut ZIP neasteptat')
        data = source.read(expected)
    if not data.startswith(b'!<arch>\n'):
        bb.fatal('PantaSat SDR: format IPK neasteptat')
    pos, entries = 8, {}
    while pos < len(data):
        header = data[pos:pos + 60]
        if len(header) != 60 or header[58:60] != b'`\n':
            bb.fatal('PantaSat SDR: antet IPK nevalid')
        size = int(header[48:58])
        name = header[:16].decode('ascii').strip().rstrip('/')
        body = data[pos + 60:pos + 60 + size]
        if size < 0 or len(body) != size or name in entries:
            bb.fatal('PantaSat SDR: IPK trunchiat sau repetat')
        entries[name] = body
        pos += 60 + size + size % 2
    prefix = 'usr/lib/enigma2/python/Plugins/Extensions/PantaSatSDR/'
    target = d.getVar('S')
    for kind in ('data', 'control'):
        matches = [body for name, body in entries.items() if name.startswith(kind + '.tar')]
        if len(matches) != 1:
            bb.fatal('PantaSat SDR: lipseste continutul IPK')
        with tarfile.open(fileobj=io.BytesIO(matches[0])) as source:
            for member in source.getmembers():
                name = member.name.removeprefix('./')
                if member.isdir():
                    continue
                if not member.isfile() or '..' in name.split('/') or name.startswith('/'):
                    bb.fatal('PantaSat SDR: cale nepermisa')
                if kind == 'control':
                    if name != 'control':
                        continue
                    name = 'PANTASAT-NOTICE'
                elif not name.startswith(prefix):
                    bb.fatal('PantaSat SDR: fisier in afara pluginului')
                if member.size > 2 * 1024 * 1024:
                    bb.fatal('PantaSat SDR: fisier prea mare')
                path = os.path.join(target, name)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with source.extractfile(member) as stream, open(path, 'wb') as output:
                    output.write(stream.read())
                os.chmod(path, member.mode & 0o777)
}

do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install() {
    install -d ${D}${libdir}/enigma2/python/Plugins/Extensions ${D}${datadir}/licenses/${PN}
    cp -R ${S}/usr/lib/enigma2/python/Plugins/Extensions/PantaSatSDR ${D}${libdir}/enigma2/python/Plugins/Extensions/
    install -m 0644 ${S}/PANTASAT-NOTICE ${D}${datadir}/licenses/${PN}/PANTASAT-NOTICE
}

FILES:${PN} = "${libdir}/enigma2/python/Plugins/Extensions/PantaSatSDR ${datadir}/licenses/${PN}"
RDEPENDS:${PN} = "enigma2-hdsatelit hds-pantasat-sdr redsea rtl-sdr gstreamer1.0 gstreamer1.0-plugins-base-audioresample gstreamer1.0-plugin-dvbmediasink python3-core python3-json python3-threading python3-math python3-fcntl python3-terminal python3-netclient python3-netserver"
RRECOMMENDS:${PN} = "enigma2-plugin-systemplugins-serviceapp exteplayer3"
CONFFILES:${PN} = "${libdir}/enigma2/python/Plugins/Extensions/PantaSatSDR/data/stations_dab.json ${libdir}/enigma2/python/Plugins/Extensions/PantaSatSDR/data/stations_fm.json ${libdir}/enigma2/python/Plugins/Extensions/PantaSatSDR/data/settings.json"
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'
