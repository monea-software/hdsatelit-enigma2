# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "HDSatelit: sursele opkg ale actualizarilor prin pachete"
DESCRIPTION = "Fisierul /etc/opkg/hdsatelit-feed.conf: canalul public al feedului de actualizari de pe \
stb.hdsatelit.com, legat de baza feedului (HDS_FEED_BAZA: versiunea imaginii sau feedul unic al liniei ei). Monea \
Software pentru HD Satelit."
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PV = "0.1.7"

# 0.1.7 (PUB2112A): from 0.8.2 on the images use the bases of the waves, public/0.8.1 or public/0.8.2 (HDS_FEED_UNIC in hdsatelit.conf).
# 0.1.5: imaginile 0.8.1 si urmatoarele folosesc feedul comun 0.8.0.
# Pe receptoarele actualizate version= din hdsatelit-model ramane imaginea scrisa initial.

# 0.1.4 (PUB0312A, 03.12.2026, TODO 03.12 03:55 AS379): pachetul se construieste o data, pentru imaginea noua, dar ajunge si pe
# puntile bazelor vechi (feedul unei imagini scrise mai vechi, cu actualizarea ei). Acolo sablonul si fisierul de configurare
# cu HDS_FEED_BAZA ar muta sursele receptorului pe feedul imaginii noi, iar cautarea ar spune „imagine noua” (0.1.3 in
# Actualizarea 3 pe puntile 0.7.0-0.7.8). La instalarea pe receptor, cand imaginea scrisa (version= din
# /etc/hdsatelit-model) e pe alta linie x.y decat HDS_FEED_BAZA, adresele feedului public din sablon si din fisierul de
# configurare trec pe baza scrisa; pe aceeasi linie (imaginea scrisa sau feedul unic al liniei ei) nu se schimba nimic.
# La fel face si Components/HdsFeedMigratie.py la fiecare cautare (si pentru cei mutati deja).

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
# The Spider X 4K has the machine of the Octagon SX88 V2 but not its kernel (another early start), nor its drivers and board
# program: nothing from the folder of that machine may reach it, only from its own.
HDS_FEED_ARHITECTURI:spiderx4k = "all ${TUNE_PKGARCH} ${MACHINEBUILD}"
# Set HDS_FEED_PROPRIU = "1" and DISTRO_FEED_URI in local.conf for a private build.
# The official feed remains the default; the custom feed has the same architecture subdirectories.
HDS_FEED_PROPRIU ?= "0"
# Un index suplimentar, fara subdosare de arhitectura, alaturi de sursele de mai sus.
# In local.conf: HDS_FEED_SUPLIMENTAR_URI = "https://example.invalid/feed/"
# HDS_FEED_SUPLIMENTAR_NUME = "propriu" alege numele sursei opkg.
HDS_FEED_SUPLIMENTAR_URI ?= ""
HDS_FEED_SUPLIMENTAR_NUME ?= "propriu"
do_compile[vardeps] += "DISTRO_FEED_URI HDS_FEED_ARHITECTURI HDS_FEED_BAZA HDS_FEED_PROPRIU HDS_FEED_SUPLIMENTAR_URI HDS_FEED_SUPLIMENTAR_NUME"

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
	if [ -n "${HDS_FEED_SUPLIMENTAR_URI}" ]; then
		printf 'src/gz %s %s\n' "${HDS_FEED_SUPLIMENTAR_NUME}" "${HDS_FEED_SUPLIMENTAR_URI}" >> "$f"
	fi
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

pkg_postinst:${PN}() {
	# 0.1.4 (vezi sus): pe o punte, sursele raman pe baza imaginii scrise. La facerea imaginii ($D) nu e nimic de facut
	# (imaginea si pachetul sunt pe aceeasi linie) si nu se amana nimic pentru prima pornire (stratul nu are postinst-uri
	# amanate, ca vsftpd_%.bbappend).
	if [ -n "$D" ]; then
		exit 0
	fi
	b="${HDS_FEED_BAZA}"
	w=$(sed -n 's/^version=//p' /etc/hdsatelit-model 2>/dev/null | head -n 1 | tr -d ' \r')
	echo "$w" | grep -Eq '^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$' || exit 0
	[ "$(echo "$w" | cut -d. -f1-2)" = "$(echo "$b" | cut -d. -f1-2)" ] && exit 0
	be=$(echo "$b" | sed 's/\./\\./g')
	for f in ${datadir}/hdsatelit/feed-public.conf ${sysconfdir}/opkg/hdsatelit-feed.conf; do
		[ -f "$f" ] || continue
		grep -q "https://stb\.hdsatelit\.com/feed/public/$be/" "$f" || continue
		if sed "s#https://stb\.hdsatelit\.com/feed/public/$be/#https://stb.hdsatelit.com/feed/public/$w/#g" "$f" > "$f.hds-nou"; then
			chmod 0644 "$f.hds-nou" || true
			mv -f "$f.hds-nou" "$f" || rm -f "$f.hds-nou" || true
		else
			rm -f "$f.hds-nou" || true
		fi
	done
	exit 0
}

FILES:${PN} = "${sysconfdir}/opkg/hdsatelit-feed.conf ${sysconfdir}/opkg/${TUNE_PKGARCH}-feed.conf ${datadir}/hdsatelit/feed-public.conf"
CONFFILES:${PN} = "${sysconfdir}/opkg/hdsatelit-feed.conf"
