# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "HDSatelit: sursele opkg ale actualizarilor prin pachete"
DESCRIPTION = "Fisierul /etc/opkg/hdsatelit-feed.conf: canalul public al feedului de actualizari de pe \
stb.hdsatelit.com, legat de baza feedului (HDS_FEED_BAZA: versiunea imaginii sau feedul unic al liniei ei). Monea \
Software pentru HD Satelit."
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PV = "0.1.3"

# Cate o sursa src/gz pe fiecare arhitectura a imaginii (all, procesorul, masina, numele receptorului), toate sub
#   ${DISTRO_FEED_URI}/<arh>   = https://stb.hdsatelit.com/feed/public/<HDS_FEED_BAZA>/<arh>
# Feedul e legat de baza imaginii: o imagine noua nu ia niciodata pachetele facute pentru alta imagine. De la feedul
# unic (0.7.9, UNF9; HDS_FEED_UNIC in conf/distro/hdsatelit.conf) baza feedului e HDS_FEED_BAZA: pe linia x.y a feedului
# unic, de la el incoace, feedul unic, altfel versiunea imaginii (DISTRO_VERSION). Canalul de proba (numai receptoarele
# noastre) NU vine din imagine: /etc/opkg/hdsatelit-proba-feed.conf si parola il pune trusa
# (scripturi/pune-feed-proba.sh). Inainte de lansarea unei imagini cu o baza noua, pe server trebuie sa existe feedul ei
# public (macar gol: unelte/stb/publica_feed.py public-gol <baza>), altfel opkg update da eroare.
# Pachetul tine de masina (arhitecturile ei), nu numai de procesor. Fisierul e CONFFILES: o actualizare nu il calca daca
# omul l-a schimbat.
PACKAGE_ARCH = "${MACHINE_ARCH}"
INHIBIT_DEFAULT_DEPS = "1"
S = "${UNPACKDIR}"

do_configure[noexec] = "1"

HDS_FEED_ARHITECTURI = "all ${TUNE_PKGARCH} ${MACHINE_ARCH} ${MACHINEBUILD}"
# Set HDS_FEED_PROPRIU = "1" and DISTRO_FEED_URI in local.conf for a private build.
# The official feed remains the default; the custom feed has the same architecture subdirectories.
HDS_FEED_PROPRIU ?= "0"
do_compile[vardeps] += "DISTRO_FEED_URI HDS_FEED_ARHITECTURI HDS_FEED_BAZA HDS_FEED_PROPRIU"

do_compile() {
	case "${HDS_FEED_PROPRIU}" in
	0|1) ;;
	*) bbfatal "hdsatelit-feed: HDS_FEED_PROPRIU must be 0 or 1" ;;
	esac
	case "${DISTRO_FEED_URI}" in
	https://?*) ;;
	*) bbfatal "hdsatelit-feed: DISTRO_FEED_URI must use HTTPS" ;;
	esac
	if [ "${HDS_FEED_PROPRIU}" != "1" ]; then
	case "${DISTRO_FEED_URI}" in
	https://stb.hdsatelit.com/feed/public/${HDS_FEED_BAZA}) ;;
	*) bbfatal "hdsatelit-feed: DISTRO_FEED_URI trebuie sa fie https://stb.hdsatelit.com/feed/public/${HDS_FEED_BAZA}, nu '${DISTRO_FEED_URI}'" ;;
	esac
	fi
	echo "${HDS_FEED_BAZA}" | grep -Eq '^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$' || bbfatal "hdsatelit-feed: HDS_FEED_BAZA '${HDS_FEED_BAZA}' nu e x.y.z"
	f=${B}/hdsatelit-feed.conf
	printf '%s\n' "# HD Satelit: actualizarile prin pachete (Meniu > Setari > Software & Firmware > Actualizare software)." \
		"# Feedul e al bazei ${HDS_FEED_BAZA} (imaginea scrisa: ${DISTRO_VERSION})." > "$f"
	vazute=" "
	for arh in ${HDS_FEED_ARHITECTURI}; do
		case "$vazute" in *" $arh "*) continue ;; esac
		vazute="$vazute$arh "
		echo "src/gz hdsatelit-$arh ${DISTRO_FEED_URI}/$arh" >> "$f"
	done
	grep -q '@' "$f" && bbfatal "hdsatelit-feed: o adresa are nume sau parola"
	# Fisierul cu numele procesorului (0.7.5, TODO 13.11 19:15): imaginile OE-Alliance au /etc/opkg/<procesor>-feed.conf, iar
	# unele scripturi de instalare ale pluginurilor (IPAudioPro: ls /etc/opkg/ | grep cortexa15hf-neon-vfpv4) aleg pachetul dupa
	# numele lui. La noi sursa procesorului e in hdsatelit-feed.conf, deci fisierul are numai comentarii: opkg si uneltele
	# imaginii (HdsPachete, HdsPluginExtern, HdsAsistentaControl) citesc numai randurile src, nimic nu se dubleaza.
	printf '%s\n' "# HD Satelit: procesorul acestui receptor este ${TUNE_PKGARCH}." \
		"# Sursele de pachete sunt in hdsatelit-feed.conf; fisierul acesta are numai numele, pentru scripturile de instalare." \
		> ${B}/${TUNE_PKGARCH}-feed.conf
	true
}

do_install() {
	install -d ${D}${datadir}/hdsatelit
	install -m 0644 ${B}/hdsatelit-feed.conf ${D}${datadir}/hdsatelit/feed-public.conf
	install -d ${D}${sysconfdir}/opkg
	install -m 0644 ${B}/hdsatelit-feed.conf ${D}${sysconfdir}/opkg/hdsatelit-feed.conf
	install -m 0644 ${B}/${TUNE_PKGARCH}-feed.conf ${D}${sysconfdir}/opkg/${TUNE_PKGARCH}-feed.conf
}

FILES:${PN} = "${sysconfdir}/opkg/hdsatelit-feed.conf ${sysconfdir}/opkg/${TUNE_PKGARCH}-feed.conf ${datadir}/hdsatelit/feed-public.conf"
CONFFILES:${PN} = "${sysconfdir}/opkg/hdsatelit-feed.conf"
