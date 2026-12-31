#!/bin/bash
# WIN1112D: proba HD Satelit Windows (enigma2.exe real) cu TUNERUL DIN RETEA al unui receptor real (HdsTunerRetea, port 39715), pe .132.
# Cere: cheie.json de la imperechere_receptor.py (receptor/linux-desktop), receptorul in standby (tunerul liber), lista de canale a
# receptorului in dosarul liste/ (lamedb, lamedb5, bouquets.*, userbouquet.*). Pastreaza setarile programului si le pune la loc la sfarsit.
# Folosire: proba_tuner_receptor.sh DOSAR_PROBA IP [secunde]   (nu reporneste interfata receptorului; nu scrie nimic pe el)
B=/d/Programare/tools/win-build; D=${1:?dosar}; IP=${2:-192.168.1.132}; E=$B/vroot/etc/enigma2
export PATH=/d/Programare/tools/msys64/ucrt64/bin:$B/vroot/usr/bin:$PATH
mkdir -p $D/inainte; [ -f $D/inainte/gata ] || { cp -r $E/. $D/inainte/ && touch $D/inainte/gata; }
cp $D/liste/* $E/; cp $D/inainte/settings $E/settings
grep -v '^config.tv.last\|^config.Nims.0' $E/settings > $E/s2; mv $E/s2 $E/settings
cat >> $E/settings <<S2
config.Nims.0.configMode=simple
config.Nims.0.diseqcMode=single
config.Nims.0.diseqcA=192
config.Nims.0.simpleDiSEqCOnlyOnSatChange=false
config.Nims.0.simpleDiSEqCSetVoltageTone=true
config.Nims.0.simpleSingleSendDiSEqC=false
S2
rm -f $B/vroot/proc/bus/nim_sockets
cp $D/cheie.json $B/vroot/tmp/cheie132.json
export prefix=W:/usr sysconfdir=W:/etc localstatedir=W:/var PYTHONHOME=$HDS_RADACINA/tools/msys64/ucrt64 PYTHONPATH="W:/usr/lib/enigma2/python" PYTHONUNBUFFERED=1 ENIGMA_DEBUG_LVL=4
export HDS_FEREASTRA_POZITIE=-30000,-30000 HDS_DLL_DIR=$HDS_RADACINA/tools/msys64/ucrt64/bin
export HDS_TUNER=$IP:39715 HDS_TUNER_CHEIE_FISIER=W:/tmp/cheie132.json HDS_TUNER_SLOTURI=0 HDS_TUNER_JURNAL=$(cygpath -w $D)\\dvbfals.log HDS_TUNER_CACHE=W:/tmp/hdstunerretea-info132.json
cd /w
timeout ${3:-1500} $B/fara_dialoguri.exe W:/usr/bin/enigma2.exe > $D/enigma2.log 2>&1
