# libepoxy o cere WPE WebKit 2.54 (navigatorul web, in imagine din 0.2.6 prin hds-navigator); altceva din imagine nu
# o foloseste. Distributia nu are "opengl" in DISTRO_FEATURES, iar EGL/GLES vin din dinobot-opengl (virtual/egl);
# libepoxy incarca libEGL.so.1 si libGLESv2.so.2 la rulare (dlopen), deci nu cere nimic din distributie.
# Numele are versiunea exacta din oe-core (1.5.10), nu %: la o versiune noua parsarea se opreste ("No recipes
# available for bbappend") si schimbarea se verifica din nou, in loc sa se aplice tacut.
REQUIRED_DISTRO_FEATURES:remove = "opengl"
# Vu+ Solo 4K, Uno 4K SE, Duo 4K (lotul vuplus4k, 06.11.2026): EGL vine din vuplus-libgles-<masina>, al carui eglplatform.h
# include X11/Xlib.h daca nu e definit BROADCOM_PLATFORM (randurile 100-120 ale fisierului din recipe-sysroot); cu el
# tipurile native sunt void *, ca la imaginile altor echipe pe Vu+. Prima constructie Solo 4K a cazut aici (06.11, 10:00).
CFLAGS:append:vusolo4k = " -DBROADCOM_PLATFORM"
CFLAGS:append:vuuno4k = " -DBROADCOM_PLATFORM"
CFLAGS:append:vuultimo4k = " -DBROADCOM_PLATFORM"
CFLAGS:append:vuuno4kse = " -DBROADCOM_PLATFORM"
CFLAGS:append:vuzero4k = " -DBROADCOM_PLATFORM"
CFLAGS:append:vuduo4klite = " -DBROADCOM_PLATFORM"
# GigaBlue UHD Quad 4K Pro (ALFA): EGL din gb-v3ddriver-gb7252pro (Broadcom); macro-ul nu strica daca antetul nu-l cere
CFLAGS:append:gbquad4kpro = " -DBROADCOM_PLATFORM"
# GigaBlue UHD X3 4K (MGX): EGL din gb-v3ddriver-gb72604 (Broadcom)
CFLAGS:append:gbx34k = " -DBROADCOM_PLATFORM"
# AX HD51 (MHD): EGL din hd-v3ddriver-hd51 (Broadcom v3d-nxpl, gfutures-arm.inc)
CFLAGS:append:ax51 = " -DBROADCOM_PLATFORM"
CFLAGS:append:bre2ze4k = " -DBROADCOM_PLATFORM"
# Axas E4HD Ultra 4K (MDA1912B): EGL from ceryon-v3ddriver-8100s (Broadcom v3d-nxpl, ceryon-arm.inc)
CFLAGS:append:e4hdultra = " -DBROADCOM_PLATFORM"
# Galaxy Innovations ET11000 (ETX0412A, 04.12.2026; masina et1x000): EGL din et-v3ddriver-et1x000 (Broadcom v3d-nxpl, antetele
# et-v3ddriver-headers); macro-ul nu strica daca antetul nu-l cere
CFLAGS:append:et1x000 = " -DBROADCOM_PLATFORM"
# Edision (MED): EGL din edision-libv3d (V3D Broadcom al producatorului)
CFLAGS:append:osmio4kplus = " -DBROADCOM_PLATFORM"
CFLAGS:append:osmini4k = " -DBROADCOM_PLATFORM"
CFLAGS:append:osmio4k = " -DBROADCOM_PLATFORM"
# Zgemma H17 COMBO (MH7): EGL din airdigital-v3ddriver-h17 (Broadcom v3d-nxpl, airdigital-arm.inc)
CFLAGS:append:zgemmah17combo = " -DBROADCOM_PLATFORM"
CFLAGS:append:zgemmah17twin = " -DBROADCOM_PLATFORM"
# Formuler F1 (MDC1912B): EGL from formuler-v3ddriver-formuler1 (Broadcom v3d-nxpl, headers formuler-v3ddriver-headers)
CFLAGS:append:formuler1 = " -DBROADCOM_PLATFORM"
# Dreambox DM900 si DM920 (MDM dm900 egl): EGL din libvc5dream (Dream, Broadcom VC5); antetul nu e citit inca (arhiva
# nedescarcata), definitia e ca pe celelalte Broadcom si nu strica daca antetul nu o foloseste. Se vede la constructie.
CFLAGS:append:dm900 = " -DBROADCOM_PLATFORM"
CFLAGS:append:dm920 = " -DBROADCOM_PLATFORM"
CFLAGS:append:vuduo4k = " -DBROADCOM_PLATFORM"
CFLAGS:append:vuduo4kse = " -DBROADCOM_PLATFORM"

# H7: acelasi defconfig ca H17, verificat din nou pentru portul V13.
CFLAGS:append:zgemmah7 = " -DBROADCOM_PLATFORM"

# GigaBlue UHD QUAD 4K si UE 4K: platforma Broadcom legacy.
CFLAGS:append:gbquad4k = " -DBROADCOM_PLATFORM"
CFLAGS:append:gbue4k = " -DBROADCOM_PLATFORM"
