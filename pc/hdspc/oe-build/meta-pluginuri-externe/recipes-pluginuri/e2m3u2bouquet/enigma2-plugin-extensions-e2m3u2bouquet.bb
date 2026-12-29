# Impachetare HDSatelit din sursa upstream, fara scripturile control ale autorului.
# Pluginul, imaginile, setup.xml si licenta raman identice cu revizia fixata.
SUMMARY = "E2m3u2bouquet 0.9.1"
HOMEPAGE = "https://github.com/oe-mirrors/e2m3u2bouquet-plugin"
MAINTAINER = "Doug Mackay, Dave Sully, jbleyel"
SECTION = "extra"
LICENSE = "GPL-3.0-only"
LIC_FILES_CHKSUM = "file://LICENSE;md5=84dcc94da3adb52b53ae4fa38fe49e5d"

SRCREV = "7d0469119f53a377e25775a868ce85477360a960"
PV = "0.9.1+git7d046911"
PR = "r0.hds1"
SRC_URI = "https://codeload.github.com/oe-mirrors/e2m3u2bouquet-plugin/tar.gz/${SRCREV};downloadfilename=e2m3u2bouquet-${SRCREV}.tar.gz;unpack=0"
SRC_URI[sha256sum] = "f8eedece307ed3a54edd423ed4cdaf18be86e872a09f1a0888eccbfa7e35c733"
S = "${UNPACKDIR}/e2m3u2bouquet-plugin-${SRCREV}"
B = "${WORKDIR}/traduceri-e2m3u2bouquet"
HDS_E2M_ARCHIVE = "${DL_DIR}/e2m3u2bouquet-${SRCREV}.tar.gz"
HDS_E2M_PLUGIN = "${libdir}/enigma2/python/Plugins/Extensions/E2m3u2bouquet"

inherit python3native
DEPENDS = "gettext-native"
PACKAGE_ARCH = "${TUNE_PKGARCH}"
RDEPENDS:${PN} = "enigma2 python3-core python3-codecs python3-io \
    python3-datetime python3-xml python3-netclient \
    python3-threading python3-crypt python3-pillow python3-six python3-requests \
    python3-twisted-core"
RRECOMMENDS:${PN} = "enigma2-plugin-extensions-epgimport"
FILES:${PN} = "${HDS_E2M_PLUGIN} ${datadir}/licenses/${PN}/LICENSE"
do_configure[noexec] = "1"
do_unpack[cleandirs] = "${UNPACKDIR}"

# Verificam arhiva inaintea oricarei scrieri si nu urmam legaturi din ea.
def hds_e2m_source(d):
    import hashlib
    import io
    import pathlib
    import tarfile
    raw = pathlib.Path(d.getVar('HDS_E2M_ARCHIVE')).read_bytes()
    if hashlib.sha256(raw).hexdigest() != d.getVarFlag('SRC_URI', 'sha256sum'):
        bb.fatal('E2m3u2bouquet: amprenta sursei nu corespunde reviziei fixate')
    prefix = 'e2m3u2bouquet-plugin-' + d.getVar('SRCREV')
    files = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as archive:
        seen = set()
        for member in archive.getmembers():
            path = pathlib.PurePosixPath(member.name)
            if (path.is_absolute() or '..' in path.parts or '\\' in member.name
                    or not path.parts or path.parts[0] != prefix
                    or member.name in seen or not (member.isdir() or member.isfile())):
                bb.fatal('E2m3u2bouquet: structura arhivei nu este recunoscuta')
            seen.add(member.name)
            if member.isfile():
                files[pathlib.PurePosixPath(*path.parts[1:]).as_posix()] = archive.extractfile(member).read()
    expected = {'__init__.py', 'about.py', 'e2m3u2bouquet.py', 'log.py', 'menu.py',
                'plugin.py', 'providers.py', 'setup.xml', 'LICENSE', 'images/blank.png',
                'images/e2m3ubouquetlogo.png', 'po/de.po', 'po/e2m3u2bouquet.pot',
                'po/updatepot.sh', 'po/xml2po.py', 'control/control', 'control/preinst',
                'control/postrm', '.gitignore', 'README.md'}
    if set(files) != expected or hashlib.md5(files['LICENSE']).hexdigest() != '84dcc94da3adb52b53ae4fa38fe49e5d':
        bb.fatal('E2m3u2bouquet: fisierele sau licenta sursei nu corespund')
    return files

python do_unpack() {
    import pathlib
    files = hds_e2m_source(d)
    source = pathlib.Path(d.getVar('S'))
    # BitBake curata UNPACKDIR; refuzam o destinatie preexistenta in apeluri directe.
    if source.exists() or source.is_symlink():
        bb.fatal('E2m3u2bouquet: destinatia despachetarii nu este goala')
    source.mkdir(parents=True)
    for name, content in files.items():
        dest = source / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
        dest.chmod(0o644)
}

python do_compile() {
    import pathlib
    import subprocess
    build = pathlib.Path(d.getVar('B'))
    build.mkdir(parents=True, exist_ok=True)
    subprocess.check_call([d.getVar('STAGING_BINDIR_NATIVE') + '/msgfmt', '--check',
        '-o', str(build / 'E2m3u2bouquet.mo'), str(pathlib.Path(d.getVar('S')) / 'po/de.po')])
}

python do_install() {
    import pathlib
    import subprocess
    files = hds_e2m_source(d)
    source = pathlib.Path(d.getVar('S'))
    # Niciun fisier upstream nu se modifica intre unpack si impachetare.
    actual = {p.relative_to(source).as_posix(): p for p in source.rglob('*') if p.is_file()}
    if (set(actual) != set(files) or any(p.is_symlink() for p in source.rglob('*'))
            or any(actual[name].read_bytes() != content for name, content in files.items())):
        bb.fatal('E2m3u2bouquet: sursa despachetata a fost modificata')
    native = d.getVar('PYTHON')
    version = subprocess.check_output([native, '-c',
        'import sys; print("%d.%d" % sys.version_info[:2])'], text=True).strip()
    if version != '3.14' or d.getVar('PYTHON_BASEVERSION') != version:
        bb.fatal('E2m3u2bouquet: bytecode cere Python nativ si tinta 3.14')
    dest = pathlib.Path(d.getVar('D') + d.getVar('HDS_E2M_PLUGIN'))
    payload = [n for n in files if ('/' not in n and n.endswith('.py'))
               or n in ('setup.xml', 'LICENSE') or n.startswith('images/')]
    for name in payload:
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(files[name])
        target.chmod(0o755 if name == 'e2m3u2bouquet.py' else 0o644)
    locale = dest / 'locale/de/LC_MESSAGES/E2m3u2bouquet.mo'
    locale.parent.mkdir(parents=True, exist_ok=True)
    locale.write_bytes((pathlib.Path(d.getVar('B')) / 'E2m3u2bouquet.mo').read_bytes())
    locale.chmod(0o644)
    license_path = pathlib.Path(d.getVar('D') + d.getVar('datadir')) / 'licenses' / d.getVar('PN') / 'LICENSE'
    license_path.parent.mkdir(parents=True, exist_ok=True)
    license_path.write_bytes(files['LICENSE'])
    license_path.chmod(0o644)
    subprocess.check_call([native, '-m', 'compileall', '-q', '-b', '-f',
        '--invalidation-mode=checked-hash', '-d', d.getVar('HDS_E2M_PLUGIN'), str(dest)])
    for path in dest.rglob('*'):
        if path.is_dir():
            path.chmod(0o755)
        elif path.suffix == '.pyc':
            path.chmod(0o644)
    dest.chmod(0o755)
}
