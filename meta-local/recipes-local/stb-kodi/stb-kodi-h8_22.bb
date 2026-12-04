require recipes-mediacenter/kodi/stb-kodi_${PV}.bb
FILESEXTRAPATHS:prepend := "${@os.path.dirname(bb.utils.which(d.getVar('BBPATH'), 'recipes-mediacenter/kodi/stb-kodi_22.bb'))}/stb-kodi-22:"
FILESEXTRAPATHS:prepend := "${THISDIR}/../hds-kodi-fb/files:"
SRC_URI += "file://hds-kodi-size.h file://hds-fb-video-rect.patch;apply=no file://hds-fb-platform.patch file://EGLNativeTypeHdsFB.h file://EGLNativeTypeHdsFB.cpp file://hds-h8-skin.py file://hds-h8-home.xml"

COMPATIBLE_MACHINE = "^h8$"
PROVIDES += "virtual/kodi kodi"
RPROVIDES:${PN} += "virtual-kodi kodi"
RDEPENDS:${PN} += "hds-kodi-fb libegl-mesa libgallium"
PR:append = ".kod9"
PACKAGECONFIG:remove = "opengl"
PACKAGECONFIG:append = " openglesv2"

# Keep the Cortex-A7/VFP tune from OE and do not select a Mali/A15 CPU profile.
EXTRA_OECMAKE += "-DWITH_PLATFORM=hds-fb -DWITH_ARCH=arm -DENABLE_OPENGL=OFF -DENABLE_GLES=ON -DOPENGLES_FORCE_GLES2=ON"

do_configure:prepend() {
    install -m 0644 ${UNPACKDIR}/hds-kodi-size.h ${S}/xbmc/windowing/egl/
    install -m 0644 ${UNPACKDIR}/EGLNativeTypeHdsFB.h ${S}/xbmc/windowing/egl/
    install -m 0644 ${UNPACKDIR}/EGLNativeTypeHdsFB.cpp ${S}/xbmc/windowing/egl/
}

do_install:append() {
    w=${D}${bindir}/kodi
    grep -q '^\. /usr/lib/kodi/kodi-stb-runtime.sh$' $w || bbfatal "Media Center runtime entry missing"
    sed -i '/^\. \/usr\/lib\/kodi\/kodi-stb-runtime.sh$/i export LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe EGL_PLATFORM=surfaceless\nexport LP_NUM_THREADS=2 HDS_KODI_GUI_MAX_WIDTH=640 HDS_KODI_HIGO=1 HDS_KODI_FB_BPP=32 HDS_KODI_FB_DAMAGE=1\nexport __EGL_VENDOR_LIBRARY_FILENAMES=/usr/lib/kodi/egl_vendor.d/50_mesa.json\nexport LD_PRELOAD="/usr/lib/kodi/libhds-kodi-fb.so${LD_PRELOAD:+:$LD_PRELOAD}"' $w
    sed -i '/^[[:space:]]*#.*boot logo/d' $w
    install -d ${D}${datadir}/kodi/system
    ${PYTHON} ${UNPACKDIR}/hds-h8-skin.py ${D}${datadir}/kodi/addons/skin.estuary
    install -m 0644 ${UNPACKDIR}/hds-h8-home.xml ${D}${datadir}/kodi/addons/skin.estuary/xml/Home.xml
    cat > ${D}${datadir}/kodi/system/advancedsettings.xml <<'EOF'
<advancedsettings>
  <gui>
    <algorithmdirtyregions>2</algorithmdirtyregions>
    <smartredraw>true</smartredraw>
  </gui>
</advancedsettings>
EOF
}

# The BSP appends more video-backend patches after the machine recipe URI.
# Apply our coordinate adaptation only after that complete patch series.
python do_patch:append() {
    import subprocess
    path = d.getVar('UNPACKDIR') + '/hds-fb-video-rect.patch'
    reverse = subprocess.run(['patch', '-p1', '--dry-run', '--reverse', '--input', path],
                             cwd=d.getVar('S'), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if reverse.returncode:
        bb.process.run(['patch', '-p1', '--input', path], cwd=d.getVar('S'))
}
