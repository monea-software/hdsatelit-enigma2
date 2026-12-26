#!/bin/sh
# HD Satelit: pasii scriptului producatorului (rootfs-ul marit, /boot montat, libreader 720P_50), cu o singura
# deosebire: libreader porneste in fundal si pornirea il asteapta cel mult 60 de secunde sa devina demon (atunci
# programul pornit iese). Pe o placa a carei verificare de autorizare nu trece, libreader ramane in bucla lui, iar
# rcS merge mai departe (reteaua, accesul, urmarirea pornirii si diagnosticul), in loc sa stea la S05.

# GRD082 / SPX2512A (25.12.2026): the model guard first. This closed program is made for one board and is never started on another
# one: it was started here long before the guard in enigma2.sh. An older enigma2.sh does not know the word --paza.
hds_e2=${HDS_E2:-/usr/bin/enigma2.sh}
hds_st=${HDS_PAZA_STARE_PLACA:-/dev/.hds-paza-placa.stare}
hds_re=${HDS_PAZA_REGULI:-/etc/hdsatelit-model}
hds_g=0
hds_n=0
if grep -q HDS_PAZA_PLACA_V1 "$hds_e2" 2>/dev/null; then
	# 2 = nothing proven yet: the drivers may still be loading, at most 10 seconds
	while sh "$hds_e2" --paza; hds_g=$?; [ "$hds_g" = 2 ] && [ "$hds_n" -lt 10 ]; do
		sleep 1
		hds_n=$((hds_n + 1))
	done
fi
hds_jurnal() {
	echo "[hds-libreader] $*"
	mkdir -p "${HDS_LR_JURNAL_DOSAR:-/home/root/logs}" 2>/dev/null
	echo "$(date '+%Y-%m-%d %H:%M:%S') S05: $*" 2>/dev/null >> "${HDS_LR_JURNAL_DOSAR:-/home/root/logs}/hds-libreader.log"
}
# what the loader of the board says of itself (MODEL= in /proc/cmdline) and the machine of this image
hds_pl=$(sed -n 's/^placa=//p' "$hds_st" 2>/dev/null | head -n 1)
hds_im=$(sed -n 's/^machinebuild=//p' "$hds_re" 2>/dev/null | head -n 1)
if [ "$hds_g" = 1 ]; then
	hds_jurnal "alt receptor decat cel al imaginii (placa spune: ${hds_pl:-nimic}; imaginea: ${hds_im:-?}); programul de placa nu se porneste"
	exit 0
fi
# not proven to be another one: started as before, or a good receiver would have no picture at all; said in the journal
if [ "$hds_g" != 0 ]; then
	hds_jurnal "tipul placii nu s-a putut citi (garda: $hds_g); programul de placa porneste ca pana acum"
elif [ -n "$hds_im" ] && [ "$hds_pl" != "$hds_im" ] && { [ -n "$hds_pl" ] || grep -q '^alta_placa=' "$hds_re" 2>/dev/null; }; then
	hds_jurnal "placa spune: ${hds_pl:-nimic}; imaginea: $hds_im; nedovedit alt receptor, programul de placa porneste ca pana acum"
fi

# a guest of NeoBoot (/.multinfo) leaves the internal memory of its host alone
if [ ! -e /.multinfo ]; then
	echo extend rootfs to max size
	resize2fs /dev/mmcblk0p19
fi

echo "libreader start!!!"
[ -e /.multinfo ] || mount /dev/mmcblk0p7 /boot/
/usr/bin/libreader 720P_50 &
hds_p=$!
hds_t=0
while kill -0 "$hds_p" 2>/dev/null && [ "$hds_t" -lt 60 ]; do
	sleep 1
	hds_t=$((hds_t + 1))
done
if kill -0 "$hds_p" 2>/dev/null; then
	hds_jurnal "libreader nu a devenit demon in ${hds_t} s; pornirea a mers mai departe"
fi
sleep 2
