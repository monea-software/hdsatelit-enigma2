# Modificat de moneasoftware.com si hdsatelit.com, 2026
AC_INIT([enigma2],[0.8.2],[https://hdsatelit.com])
AM_INIT_AUTOMAKE([dist-bzip2 no-define tar-pax -Wno-portability])
AC_CONFIG_HEADERS([enigma2_config.h])

# Silent rules are available since 1.11, but older versions
# are still in use. So don't use them unconditionally.
m4_ifdef([AM_SILENT_RULES], [AM_SILENT_RULES([yes])])

AC_USE_SYSTEM_EXTENSIONS
AC_SYS_LARGEFILE

AC_PROG_CC
AC_PROG_CXX
MM_AX_CXX_COMPILE_STDCXX([20], [noext], [mandatory])
m4_ifdef([LT_INIT], [LT_INIT], [AC_PROG_LIBTOOL])
AC_CONFIG_MACRO_DIR([m4])

AC_CHECK_HEADERS([dbox/fp.h dbox/lcd-ks0713.h])

AC_PATH_PROG(MSGFMT, msgfmt, AC_MSG_ERROR(Could not find msgfmt))

AM_PATH_PYTHON([3.11])
PKG_CHECK_MODULES(PYTHON, [python-$PYTHON_VERSION-embed], [], [PKG_CHECK_MODULES(PYTHON, [python3-embed])])
PYTHON_CPPFLAGS="$PYTHON_CFLAGS"
PYTHON_LDFLAGS="$PYTHON_LIBS"
AC_SUBST(PYTHON_CPPFLAGS)
AC_SUBST(PYTHON_LDFLAGS)
AX_PKG_SWIG([4.0.0], [], [AC_MSG_ERROR([SWIG 4 or newer is required])])
SWIG_PYTHON_OPT="-python"
AC_SUBST(SWIG_PYTHON_OPT)
AX_PTHREAD

TUXBOX_APPS_DVB

AM_CONDITIONAL(HAVE_GIT_DIR, test -d "$srcdir/.git")
AM_CONDITIONAL(HAVE_FAKE_GIT_DIR, test -f "$srcdir/.git/last_commit_info")

dnl libcrypto (OpenSSL 3): CI+ in lib/dvb_ci (din sursele GPL enigma2 (OE-Alliance), commitul
dnl 29d951a6ec2e019680741efdad5ca7e7902b20e4); fara certificatele aparatului in /etc/ciplus modulele lucreaza ca CI simplu
PKG_CHECK_MODULES(BASE, [freetype2 fribidi libdvbsi++ libpng libxml-2.0 sigc++-3.0 libcrypto libwebp])

AC_ARG_WITH(gstreamer,
	AS_HELP_STRING([--with-gstreamer],[media playback with GStreamer 1.0, yes or no]),
	[with_gstreamer=$withval],[with_gstreamer=no])
if test "$with_gstreamer" = "yes"; then
	PKG_CHECK_MODULES(GSTREAMER, [gstreamer-1.0 gstreamer-pbutils-1.0])
	AC_DEFINE([HAVE_GSTREAMER],[1],[Define to 1 to build GStreamer media playback])
fi
AM_CONDITIONAL(HAVE_GSTREAMER, test "$with_gstreamer" = "yes")

AC_CHECK_LIB([dl], [dlopen], [LIBDL_LIBS="-ldl"], [AC_MSG_ERROR([Could not find libdl])])
AC_SUBST(LIBDL_LIBS)
AC_CHECK_LIB([jpeg], [jpeg_set_defaults], [LIBJPEG_LIBS="-ljpeg"], [AC_MSG_ERROR([Could not find libjpeg])])
AC_SUBST(LIBJPEG_LIBS)
AC_CHECK_LIB([ungif], [DGifOpen], [LIBGIF_LIBS="-lungif"], [AC_CHECK_LIB([gif], [DGifOpen], [LIBGIF_LIBS="-lgif"], [AC_MSG_ERROR([Could not find libgif or libungif])])])
AC_SUBST(LIBGIF_LIBS)

AC_ARG_WITH(libsdl,
	AS_HELP_STRING([--with-libsdl],[use libsdl, yes or no]),
	[with_libsdl=$withval],[with_libsdl=no])
if test "$with_libsdl" = "yes"; then
	PKG_CHECK_MODULES(LIBSDL, sdl2)
	AC_DEFINE([HAVE_LIBSDL],[1],[Define to 1 to build the SDL2 display and input for PC])
fi
AM_CONDITIONAL(HAVE_LIBSDL, test "$with_libsdl" = "yes")

dnl HiSilicon 2D engine (TDE) on the u5x boxes, through libhiaccel from the dinobot-libs package.
dnl Only the code is built: lib/gdi/accel.cpp loads libhiaccel.so with dlopen at start, when the box has the engine
dnl and the setting is on; nothing is needed at build time and a box without the library draws with the CPU.
AC_ARG_WITH(libhiaccel,
	AS_HELP_STRING([--with-libhiaccel],[build the HiSilicon 2D engine (TDE) support, loaded at run time from libhiaccel.so, yes or no]),
	[with_libhiaccel=$withval],[with_libhiaccel=no])
if test "$with_libhiaccel" = "yes"; then
	AC_DEFINE([HAVE_HISILICON_ACCEL],[1],[Define to 1 to use the HiSilicon 2D engine (TDE) through libhiaccel.so, loaded with dlopen])
fi

dnl Machine name from the build recipe (MACHINE). On the HiSilicon boxes below video0 and audio0 of the first decoder
dnl drive the same player. lib/dvb/decoder.cpp then selects source 0xff for still pictures (radio background, RaSS),
dnl which puts them on the separate picture player: source MEMORY would rebuild the shared player without audio.
dnl "nobox" is the PC build. Any other value, or no value, defines nothing. --with-libhiaccel is only for HiSilicon
dnl boxes and the PC build, so together with any other value, or no value, configure stops: a HiSilicon image built
dnl without this path has no sound on radio channels.
dnl Novaler Multibox 4K, 4K SE and 4K PRO (multibox, multiboxse, multiboxpro: Hi3798MV200, meta-maxytec, no libreader)
dnl are HiSilicon boards like h8se; without this entry they were built on the generic path.
AC_ARG_WITH(boxtype,
	AS_HELP_STRING([--with-boxtype=NAME],[machine name (MACHINE), used to select the HiSilicon decoder path; nobox for a PC build]),
	[BOXTYPE="$withval"],[BOXTYPE="none"])
AC_SUBST([BOXTYPE])
dnl Only these boards install the model-specific remote module and key map.
AM_CONDITIONAL(HDS_ZGEMMA, test "$BOXTYPE" = "h8" || test "$BOXTYPE" = "h8se")
AC_MSG_CHECKING([whether boxtype $BOXTYPE uses the HiSilicon still picture path])
case "$BOXTYPE" in
dnl Zgemma H9.2H SE / H9S SE, H9 COMBO / H9 TWIN, H9 TWIN SE (h9se, h9combo, h9combose: Hi3798MV200, meta-airdigital, no
dnl libreader) are HiSilicon boards like h8se; without this entry they were built on the generic path (ZGA0412A, 04.12.2026).
	h9se|h9combo|h9combose|\
dnl Zgemma H11.S / H11.2H (h11: Hi3798MV310, meta-airdigital, no libreader), the same closed Airdigital driver (MDL2412A, 24.12.2026).
	h11|\
dnl AB-COM PULSe 4K and PULSe 4K MINI (pulse4k, pulse4kmini: Hi3798MV200, meta-abcom, no libreader) are HiSilicon boards
dnl like h9se and h8se; without this entry they were built on the generic path (PUB0512C, 05.12.2026).
	pulse4k|pulse4kmini|\
	u5|u5pvr|u51|u52|u54|u55|u56|u57|u571|u41|u42|u43|u45|u53|u532|u533|\
	sf8008|sf8008m|sx988|ip8|ustym4kpro|ustym4kottpremium|ustym4ks2ottx|gbmv200|beyonwizv2|viper4k|dagsmv200|og2ott4k|og2s4k|sfx6008|sx88v2|h8|h8se|\
	multibox|multiboxse|multiboxpro)
		AC_DEFINE([HAVE_HISILICON],[1],[Define to 1 on HiSilicon boxes where video0 and audio0 share one player])
		hds_hisilicon=yes
		AC_MSG_RESULT([yes])
		;;
	*)
		AC_MSG_RESULT([no])
		if test "$with_libhiaccel" = "yes" && test "$BOXTYPE" != "nobox"; then
			AC_MSG_ERROR([--with-libhiaccel needs --with-boxtype=MACHINE with a HiSilicon machine name, or --with-boxtype=nobox for a PC build (boxtype now: $BOXTYPE)])
		fi
		;;
esac

dnl PCX1112A: the HD Satelit image for x86-64 PCs (machine hdspc, MACHINE_FEATURES hdspcdec): no decoder board, so the
dnl channel goes through the TS recorder into a GStreamer software (or VA-API) decoder and the picture is a layer of
dnl the SDL window (lib/dvb/hdspcsession.cpp, lib/gdi/sdl.cpp). Needs SDL and --with-gstreamer.
dnl RBX2012A: the HK1 RBOX R1 TV box (machine hk1rboxr1, Rockchip RK3318, mainline kernel, no Enigma2 decoder devices)
dnl takes the same path on aarch64.
hds_pcdec=no
if test "$BOXTYPE" = "hdspc" || test "$BOXTYPE" = "hk1rboxr1"; then
	if test "$with_libsdl" != "yes" || test "$with_gstreamer" != "yes"; then
		AC_MSG_ERROR([--with-boxtype=$BOXTYPE needs --with-libsdl=yes and --with-gstreamer=yes])
	fi
	PKG_CHECK_MODULES(GSTPC, [gstreamer-app-1.0 gstreamer-video-1.0])
	GSTREAMER_CFLAGS="$GSTREAMER_CFLAGS $GSTPC_CFLAGS"
	GSTREAMER_LIBS="$GSTREAMER_LIBS $GSTPC_LIBS"
	AC_DEFINE([HAVE_HDS_PCDEC],[1],[Define to 1 on the x86-64 PC image: decoding in software through GStreamer, picture in the SDL window])
	hds_pcdec=yes
fi
AM_CONDITIONAL(HDS_PCDEC, test "$hds_pcdec" = "yes")
dnl HDSatelit (CVD1312A, 13.12.2026): the dinobot1 remote of the Hi3798CV200 Dinobot boards (u53 = Vivant DINOBOT 4K mini,
dnl u532, u533) sends other codes for four keys: FAV sends KEY_F6, MOUSE sends KEY_CONTEXT_MENU, HOME sends KEY_WWW and
dnl SETTINGS sends KEY_HELP. The input reader (lib/driver/rcinput.cpp) turns them into the keys printed on the remote.
AC_MSG_CHECKING([whether boxtype $BOXTYPE has the dinobot1 remote with the four moved keys])
case "$BOXTYPE" in
	u53|u532|u533)
		AC_DEFINE([HDS_TASTE_DINOBOT_CV200],[1],[Define to 1 on the Hi3798CV200 Dinobot boards: FAV, MOUSE, HOME and SETTINGS of the remote come as KEY_F6, KEY_CONTEXT_MENU, KEY_WWW and KEY_HELP])
		AC_MSG_RESULT([yes])
		;;
	*)
		AC_MSG_RESULT([no])
		;;
esac

dnl The boards on which the platform daemon is libreader (Octagon SF8008 4K UHD, SF8008 MINI 4K, the first Amiko Viper
dnl 4K, Uclan Ustym 4K PRO, GigaBlue UHD TRIO 4K: machine gbmv200, the same showiframe archive; Octagon SX88V2 and SX988:
dnl machines sx88v2 and sx988, their showiframe archives have the same sha256 as the SF8008 one). Their showiframe is a plain program: it selects source MEMORY on video0, writes the picture and exits without
dnl selecting the demux again, so video0 stays on MEMORY after the backdrop. The images made for these boards select the
dnl demux source when a decoder is opened (lib/dvb/decoder.cpp). The Viper 4K V20, V30 and V40 (u5/u4, where showiframe
dnl is the daemon and one source serves all decoders) and every other machine define nothing.
dnl SoftCSA (lib/dvb/csaengine.cpp) runs on every receiver: the recorder descrambles and loops into a dvr on HiSilicon
dnl through its own path and on all other machines (Broadcom ARM and MIPS, and any machine added later) through the
dnl generic one (lib/dvb/demux.cpp, lib/base/filepush.cpp). data/softcsa, the marker after which the access modules switch
dnl to pmt_mode 6, is installed for every machine name; only the PC build (nobox, or no --with-boxtype) goes without it.
case "$BOXTYPE" in
	nobox|none|"")
		hds_softcsa=no
		;;
	*)
		hds_softcsa=yes
		;;
esac
AM_CONDITIONAL(HDS_SOFTCSA, test "$hds_softcsa" = "yes")

dnl CI+ on Vu+: the descrambler key goes to the CI slot through the Vu+ ioctl (second FBC tuner, slots 8-15), as in
dnl the GPL enigma2 sources (OE-Alliance), commit 29d951a6ec2e019680741efdad5ca7e7902b20e4 (same machine list).
AC_MSG_CHECKING([whether boxtype $BOXTYPE uses the Vu+ CI+ descrambler ioctl])
case "$BOXTYPE" in
	vuduo|vusolo|vuduo2|vusolo2|vuuno|vuultimo|vusolose|vuzero|vusolo4k|vuuno4k|vuuno4kse|vuultimo4k|vuzero4k|vuduo4k|vuduo4kse)
		AC_DEFINE([DESCRAMBLER_VU],[1],[Define to 1 on Vu+ boxes: CI+ descrambler key through the Vu+ ioctl for FBC tuners 8-16])
		AC_MSG_RESULT([yes])
		;;
	*)
		AC_MSG_RESULT([no])
		;;
esac

dnl CI+ (HD Satelit, lib/dvb_ci/hdscica.h): the /dev/dvb/adapter0/caN tried first for the CI+ key on the board; the
dnl receiver still tries the others by itself ("Auto") and keeps the one that takes the key. hd51 (AX HD51, Mut@nt HD51):
dnl the driver refused the key and the PIDs on ca<demux> 5 times out of 5 (forum 479, 13.11.2026), so ca<demux+1> first.
AC_MSG_CHECKING([which CA device boxtype $BOXTYPE tries first for the CI+ key])
case "$BOXTYPE" in
	hd51)
		AC_DEFINE([HDS_CI_CA_INTAI],[1],[CI+ key: try ca<demux+1> first on this board])
		AC_MSG_RESULT([ca<demux+1>])
		;;
	*)
		AC_MSG_RESULT([ca<demux>])
		;;
esac

dnl Dreambox with the Dream framebuffer driver and ION in the kernel (CONFIG_ION=y in the five defconfigs of meta-dream):
dnl - HAVE_DREAMBOX_ION: lib/gdi/fb.cpp grows the screen memory before the one mapping (every start) and takes the 2D
dnl   engine memory from /dev/ion only when the option of Components/HdsDreamboxIon.py is on (off from the factory);
dnl - HAVE_DREAMBOX_AV: lib/dvb/decoder.cpp uses the numbers of the Dream audio/video driver: H.265 is 22 for
dnl   VIDEO_SET_STREAMTYPE (7 on every other receiver) and E-AC-3 is 7 for AUDIO_SET_BYPASS_MODE (0x22 elsewhere).
dnl Every other machine: nothing.
dnl Playback from dvr<N> into demux<N> (DVR1, 26.11.2026): on GigaBlue gb7252 (UHD Quad 4K Pro; MACHINE gb7252, the
dnl same machine as gbquad4k and gbue4k) the Broadcom driver gives demux<N> the data written into dvr<N> only with the
dnl source DMX_SOURCE_DVR0 + N, so recordings and timeshift stayed on the last live picture with DVR0 (proved on the
dnl receiver: demux4 + DVR0 + dvr4 = 0 bytes, demux4 + DVR4 + dvr4 = 8.4 MB in 0.4 s). lib/dvb/dvb.cpp then selects
dnl DVR0 + N for a playback demux. Every other machine keeps DVR0, as in the OE-Alliance sources.
AC_MSG_CHECKING([whether boxtype $BOXTYPE feeds a playback demux from the dvr with its own number])
case "$BOXTYPE" in
	gb7252)
		AC_DEFINE([HDS_PVR_DVR_PE_DEMUX],[1],[Define to 1 on GigaBlue gb7252: a playback demux N gets the source DMX_SOURCE_DVR0 + N, not DVR0])
		AC_MSG_RESULT([yes])
		;;
	*)
		AC_MSG_RESULT([no])
		;;
esac

AC_MSG_CHECKING([whether boxtype $BOXTYPE is a Dreambox with ION memory])
case "$BOXTYPE" in
	dm7080|dm820|dm900|dm920|dm520)
		AC_DEFINE([HAVE_DREAMBOX_ION],[1],[Define to 1 on Dreambox DM7080, DM820, DM900, DM920 and DM520: optional ION memory for the 2D engine])
		AC_DEFINE([HAVE_DREAMBOX_AV],[1],[Define to 1 on Dreambox DM7080, DM820, DM900, DM920 and DM520: H.265 is stream type 22 and E-AC-3 bypass 7 for the Dream driver])
		AC_MSG_RESULT([yes])
		;;
	*)
		AC_MSG_RESULT([no])
		;;
esac

case "$BOXTYPE" in
	dm7080)
		AC_DEFINE([HAVE_HDS_DM7080_OLED],[1],[Enable the native monochrome OLED on Dreambox DM7080 without legacy dbox headers])
		;;
esac

case "$BOXTYPE" in
	dm7080|dm820|dm900|dm920)
		AC_DEFINE([HAVE_HDS_DREAM_CADRU],[1],[Replace the retained frame when stopping the main Dream decoder])
		;;
esac

dnl Dreambox One and Two (machines dreamone and dreamtwo: Amlogic S922X, SOC_FAMILY meson64; MES0412A, 04.12.2026). The
dnl only place with their machine names. The SoC has no audio decoder: the kernel offers /dev/dvb/adapter0/dreamaudio0
dnl with the DVB audio API and the dreamaudiod service of the BSP decodes for it, paced by the kernel tsync clock, with
dnl the volume of the ALSA control "Master"; the meson64 video driver has its own stream type numbers, refuses PES
dnl writes on video0 (a still picture goes in with VIDEO_SET_FRAME) and sends no reliable size events; there is no
dnl /proc/stb/video/videomode (the output mode is /sys/class/display/mode). HAVE_DREAMBOX_MESON selects all of that in
dnl lib/dvb/decoder.cpp, lib/dvb/volume.cpp, lib/driver/avswitch.cpp and lib/gui/evideo.cpp (lib/dvb/hdsdreammeson.h),
dnl with H.265 as 22 and E-AC-3 bypass 7 as on the other Dreambox (HAVE_DREAMBOX_AV itself stays defined only in the
dnl list above). No ION and no retained frame: those are the Broadcom Dream drivers. Every other machine: nothing.
AC_MSG_CHECKING([whether boxtype $BOXTYPE is a Dreambox with the Amlogic meson64 decoder])
case "$BOXTYPE" in
	dreamone|dreamtwo)
		AC_DEFINE([HAVE_DREAMBOX_MESON],[1],[Define to 1 on Dreambox One and Two (dreamone, dreamtwo; meson64): dreamaudio sound, tsync clock, ALSA volume, meson64 stream types, VIDEO_SET_FRAME pictures, sysfs video output])
		AC_DEFINE([HAVE_HDS_DREAM_VTUNER],[1],[Define to 1 on Dreambox One and Two only: the aml_vtuner of the Dream BSP takes the plain vtuner commands 1..8 (lib/dvb/hdsvtuner.h, RTL2012A); not on the GT Media boards, which also define HAVE_DREAMBOX_MESON])
		AC_MSG_RESULT([yes])
		;;
	*)
		AC_MSG_RESULT([no])
		;;
esac

dnl GT Media GT Combo (C20) and GTX Combo (C21): Amlogic S905X3, SOC_FAMILY amlogic-sm1 (GTX1312A, 13.12.2026). The BSP of
dnl OE-Alliance gives them the same sound service as the Dreambox One/Two (dreamaudiod on /dev/dvb/adapter0/dreamaudio0,
dnl the tsync clock, the ALSA control "Master", /sys/class/display/mode), so HAVE_DREAMBOX_MESON is defined for them too.
dnl Their video0 is only a player of file frames: the picture of a channel goes frame by frame into the Amlogic frame
dnl device (/dev/amstream_vframe, /dev/amstream_hevc_frame), fed from the demux by lib/dvb/hdsamlogicvideo.cpp
dnl (HAVE_HDS_AMLOGIC; numbers and arithmetic in lib/dvb/hdsamlogicframe.h). Every other machine: nothing.
dnl xcyber = XCONN X-CYBER, a GTX Combo board with its own device tree and the same BSP (AML1312A, 13.12.2026).
dnl hk1box = HK1 BOX S905X3, an Android TV box without tuner on the GT Combo kernel and media modules, booted from
dnl an SD card or USB stick (AML1312A, 13.12.2026); USB and network tuners feed the same decoder path.
dnl mecoolk5 = Mecool K5 (S905X3), an Android TV box with a built-in AVL6862 + R848 tuner on the Amlogic demux, same
dnl kernel, media modules and SD/USB start as hk1box (MCK1312A, 13.12.2026).
dnl starnet-twin4000 = STARNET Twin 4000 (S905X3), a GT Combo C20 board with the M88RS6060 satellite tuner and our device
dnl tree, booted only from a USB stick like hk1box, same kernel and media modules (TWF1712A, 17.12.2026).
AC_MSG_CHECKING([whether boxtype $BOXTYPE is a GT Media board with the Amlogic frame decoder])
case "$BOXTYPE" in
	gtcombo|gtxcombo|xcyber|hk1box|mecoolk5|starnet-twin4000)
		AC_DEFINE([HAVE_DREAMBOX_MESON],[1],[Define to 1 on Dreambox One and Two (dreamone, dreamtwo; meson64): dreamaudio sound, tsync clock, ALSA volume, meson64 stream types, VIDEO_SET_FRAME pictures, sysfs video output])
		AC_DEFINE([HAVE_HDS_AMLOGIC],[1],[Define to 1 on GT Media GT Combo and GTX Combo (gtcombo, gtxcombo; Amlogic SM1): the live picture of the main decoder through the Amlogic frame device])
		AC_MSG_RESULT([yes])
		;;
	*)
		AC_MSG_RESULT([no])
		;;
esac

AC_MSG_CHECKING([whether boxtype $BOXTYPE is a board with libreader])
case "$BOXTYPE" in
	viper4k|sf8008|sf8008m|ustym4kpro|gbmv200|sx88v2|sx988|og2s4k|ustym4ks2ottx)
		AC_DEFINE([HAVE_HISILICON_LIBREADER],[1],[Define to 1 on the HiSilicon boards with libreader (viper4k, sf8008, sf8008m, ustym4kpro, gbmv200, sx88v2, sx988, og2s4k, ustym4ks2ottx; the Qviart OG 2S 4K and Uclan Ustym 4K S2 OTT X showiframe archives are the SF8008 one, sha256 8c691126): a decoder selects the demux source when it is opened])
		AC_MSG_RESULT([yes])
		;;
	*)
		AC_MSG_RESULT([no])
		;;
esac

AC_ARG_WITH(debug,
	AS_HELP_STRING([--without-debug],[disable debugging code]),
	[with_debug="$withval"],[with_debug="yes"])
if test "$with_debug" = "yes"; then
	DEBUG_CFLAGS="-ggdb3"
	AC_DEFINE([DEBUG],[1],[Define to 1 to enable debugging code])
fi

AC_ARG_WITH(memcheck,
	AS_HELP_STRING([--with-memcheck],[enable memory leak checks]),
	[with_memcheck="$withval"],[with_memcheck="no"])
if test "$with_memcheck" = "yes"; then
	AC_DEFINE([MEMLEAK_CHECK],[1],[Define to 1 to enable memory leak checks])
fi

AC_ARG_WITH(po,
	AS_HELP_STRING([--with-po],[enable updating of po files]),
	[with_po="$withval"],[with_po="no"])
if test "$with_po" = "yes"; then
	AC_PATH_PROG(MSGINIT, msginit)
	AC_PATH_PROG(MSGMERGE, msgmerge)
	AC_PATH_PROG(MSGUNIQ, msguniq)
	AC_PATH_PROG(XGETTEXT, xgettext)
	if test -z "$MSGINIT" -o -z "$MSGMERGE" -o -z "$MSGUNIQ" -o -z "$XGETTEXT"; then
		AC_MSG_ERROR([Could not find required gettext tools])
	fi
fi
AM_CONDITIONAL(UPDATE_PO, test "$with_po" = "yes")

ENIGMA2_CFLAGS="-fno-rtti -fno-exceptions"
AC_SUBST(ENIGMA2_CFLAGS)

CPPFLAGS="$CPPFLAGS $PYTHON_CPPFLAGS"
CFLAGS="$CFLAGS $DEBUG_CFLAGS -Wall"
# Keep the locked reference-count fallback and compatibility APIs visible as warnings.
# volatile reference counts predate C++20; OpenSSL/shared_ptr APIs remain ABI compatible.
CXXFLAGS="$CXXFLAGS $DEBUG_CFLAGS -Wall -Werror -Wno-error=cpp -Wno-error=volatile -Wno-error=deprecated-declarations $BASE_CFLAGS $GSTREAMER_CFLAGS $ENIGMA2_CFLAGS $PTHREAD_CFLAGS"

AC_CONFIG_FILES([
Makefile
lib/base/eenv.cpp
tools/enigma2.sh
tools/hds-rezerva.sh
tools/hds-raport.sh
enigma2.pc
])
AC_OUTPUT
