SUMMARY = "elFinder web FTP client for HD Satelit"
HOMEPAGE = "https://github.com/Studio-42/elFinder"
LICENSE = "BSD-3-Clause & MIT"
LIC_FILES_CHKSUM = "file://../ftputil-5.2.0/LICENSE;md5=0ed28111ae86ff1dd5458c877d8391af \
                    file://../rjsmin-1.2.4/LICENSE;md5=86d3f3a95c324c9479bd8986968f4327 \
                    file://LICENSE.md;md5=b7a2caf6f6266ae440b96f9cc5854b54 \
                    file://../jq/package/LICENSE.txt;md5=de877aa6d744cc160ff41c26a8e4811f \
                    file://../ui/package/LICENSE.txt;md5=c43692f7b18388dbe40eb34dae75d165"

# OE 6.0 refuses GitHub archive tarballs (src-uri-bad): the same release, fetched by git and pinned to the commit of its tag.
SRC_URI = "git://github.com/Studio-42/elFinder.git;protocol=https;nobranch=1;tag=${PV};destsuffix=elFinder-${PV} \
           https://registry.npmjs.org/jquery/-/jquery-3.7.1.tgz;subdir=jq;name=jq \
           https://registry.npmjs.org/jquery-ui-dist/-/jquery-ui-dist-1.13.3.tgz;subdir=ui;name=ui \
           https://files.pythonhosted.org/packages/source/f/ftputil/ftputil-5.2.0.tar.gz;name=ftp \
           https://files.pythonhosted.org/packages/source/r/rjsmin/rjsmin-1.2.4.tar.gz;name=min"
SRC_URI[ftp.sha256sum] = "d882ba51c5035cf8a8fb33240836075606d7629e456ac4bd0e80c0da381eef6d"
SRC_URI[min.sha256sum] = "ffcbe04e0dfac39cea8fbbcb41c38b2e07235ce2188bca15e998da1d348a7860"
SRCREV = "e7ea668fd569fc9903fb1c431d47d58f2daad2f2"
SRC_URI[jq.sha256sum] = "68a9f787516da47c680e09c187bcbac4536b6f85d90eb882844e12919e583f53"
SRC_URI[ui.sha256sum] = "8b41fb4fc5bc8ebace9a353f917bebccf307cd16f67e3d771441b03d29ef7b52"
S = "${UNPACKDIR}/elFinder-${PV}"
inherit python3native
# rJSmin is only a build tool, no part of it is distributed.
RDEPENDS:${PN} = "python3-netclient python3-misc vsftpd"

do_compile() {
    ${PYTHON} ${UNPACKDIR}/rjsmin-1.2.4/rjsmin.py < ${S}/js/elfinder.full.js > ${B}/client.js
}

do_install() {
    dest=${D}${datadir}/hds-ftp-web
    pkg=${D}${PYTHON_SITEPACKAGES_DIR}/ftputil
    public=$dest/public
    install -d $pkg $public/js/i18n $public/img $public/css $public/ui/images
    install -m 0644 ${UNPACKDIR}/ftputil-5.2.0/ftputil/*.py $pkg/
    install -m 0644 ${UNPACKDIR}/ftputil-5.2.0/LICENSE $dest/LICENSE.ftputil
    install -m 0644 ${S}/LICENSE.md $dest/
    install -m 0644 ${UNPACKDIR}/jq/package/LICENSE.txt $dest/LICENSE.jquery
    install -m 0644 ${UNPACKDIR}/ui/package/LICENSE.txt $dest/LICENSE.jquery-ui
    install -m 0644 ${UNPACKDIR}/jq/package/dist/jquery.min.js $public/js/
    install -m 0644 ${UNPACKDIR}/ui/package/jquery-ui.min.js ${UNPACKDIR}/ui/package/jquery-ui.min.css $public/ui/
    install -m 0644 ${UNPACKDIR}/ui/package/images/*.png $public/ui/images/
    install -m 0644 ${B}/client.js $public/js/elfinder.min.js
    install -m 0644 ${S}/css/elfinder.min.css ${S}/css/theme.css $public/css/
    install -m 0644 ${S}/img/*.* $public/img/
    install -m 0644 ${S}/js/i18n/*.js $public/js/i18n/
}

FILES:${PN} = "${PYTHON_SITEPACKAGES_DIR}/ftputil ${datadir}/hds-ftp-web"
