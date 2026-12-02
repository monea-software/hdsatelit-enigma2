# Generatorul foloseste size_t pentru distanta nenegativa in lista de conversii.
# Pastreaza Werror pentru legarea Python pe ARM pe 32 de biti.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += "file://0001-runtime-distanta-cast-size-t.patch"
