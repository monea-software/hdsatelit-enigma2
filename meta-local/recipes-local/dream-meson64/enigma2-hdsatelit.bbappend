# The native Dream ALSA service is already required by the BSP.
RDEPENDS:${PN}:append:meson64 = " dreamaudiod"
