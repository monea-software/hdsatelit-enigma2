# TODO 02.12 22:35: CiefpYouTube foloseste biblioteca instalata de imagine.
# Versiune stabila verificata, aceeasi pentru toate arhitecturile si reconstruirile.
SRCREV = "6f73a8d1664a58cdef8c25f01ffb5ab9cf730408"
PV = "2026.11.23"
PKGV = "${PV}"
PR = "r4.hds1"

FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += "file://0001-hds-runtime-de-rezerva.patch"
