# Includere de CONFIGURATIE, numai pentru un profil care ofera deja afisare
# X11 ori Wayland functionala. Nu se include dintr-o reteta: override-urile
# pn-* trebuie sa ajunga si la retetele GTK3/GI. Nu modifica DISTRO_FEATURES.
# Integrarea profilului/compozitorului/serverului ramane la constructor.
HDS_PCSC_GTK_BACKEND ?= "x11"
PACKAGECONFIG:append:pn-pcsc-tools = " gscriptor"
PACKAGECONFIG:append:pn-gtk+3 = " ${HDS_PCSC_GTK_BACKEND}"
# gscriptor.png si typelib HarfBuzz folosesc acesti provideri reali.
PACKAGECONFIG:append:pn-gdk-pixbuf = " png"
PACKAGECONFIG:append:pn-harfbuzz = " gobject"

# gobject-introspection1.86 genereaza cairo-1.0.typelib chiar cu
# -Dcairo=disabled: gir/meson.build il adauga neconditionat in gir_files.
# Conditia reala este build_introspection_data, controlata deja de OE prin
# gobject-introspection-data + qemu-usermode. Nu fortam optiunea Cairo de teste.
