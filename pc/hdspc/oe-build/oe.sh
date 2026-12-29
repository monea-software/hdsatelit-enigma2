#!/bin/bash
# Ruleaza o comanda in containerul de build OE-Alliance; arborele /oe e ~/oe din WSL (ext4 in D:\WSL), nu /mnt/d.
# Depozitul imaginii HDSatelit se vede doar-citire in /hds/hdsatelit-image (sursa retetei enigma2-hdsatelit),
# iar skinul HDSatelit (hdsatelit-unelte/receptor/skin/src/usr) in /hds/skin (sursa retetei hdsatelit-skin).
# Compilarea e limitata ca PC-ul sa ramana folosibil pentru celelalte sesiuni (Claude, Unity, emulatoare):
#   OE_CPUS fire pentru container (implicit 16 din 32), OE_MEM memorie (implicit 20g din ~31 GB ai WSL),
#   BB_NUMBER_THREADS si PARALLEL_MAKE mici (implicit 8 si -j 8), prioritate mica (nice 19, ionice idle).
# Exemple: bash oe.sh "cd build-enviroment && MACHINE=viper4kv20 DISTRO=openatv DISTRO_TYPE=release make enigma2-image"
#          bash oe.sh "cd build-enviroment/builds/openatv/release/u57 && . ./env.source && bitbake enigma2-hdsatelit"
set -u
mkdir -p "$HOME/oe"
docker run --rm --name "hds-oe-$$" -u 1000:1000 \
  --cpus="${OE_CPUS:-16}" --memory="${OE_MEM:-20g}" --memory-swap="${OE_MEM:-20g}" \
  -e BB_NUMBER_THREADS="${BB_NUMBER_THREADS:-8}" -e PARALLEL_MAKE="${PARALLEL_MAKE:--j 8}" \
  -v "$HOME/oe":/oe -v $HDS_RADACINA/hdsatelit-image:/hds/hdsatelit-image:ro -v $HDS_RADACINA/hdsatelit-unelte/receptor/skin/src/usr:/hds/skin:ro -w /oe hdsatelit/oe-build:5.6 \
  nice -n 19 ionice -c 3 bash -lc "$*"
