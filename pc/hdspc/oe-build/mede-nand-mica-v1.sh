#!/bin/bash
# NFV1112A (11.12.2026): masoara pe PC (WSL, fara bitbake) cat iese radacina JFFS2 a variantei nand-mica pentru Dreambox V1,
# cu ACELASI cod ca reteta (hds-nand-mica.py: scoate, fisiere, root). Pornind de la radacina unei constructii care a cazut la
# poarta de 52 MiB: sistem.sqsh din <constructie>/tmp/work/<masina>-oe-linux/hdsatelit-image/0.8.0/hdsnfi/etapa/hds/.
# Folosire: mede-nand-mica-v1.sh dm800se|dm500hd SISTEM.SQSH [LISTA]   (rezultatul: ultimul rand, root_mib si blocul ales)
set -e
model=$1; sqsh=$2
aici=$(cd "$(dirname "$0")" && pwd)
lista=${3:-$aici/meta-local/files/hds-nand-mica-$model.txt}
w=$(mktemp -d "${TMPDIR:-/tmp}/nfv-mede.XXXXXX")
trap 'rm -rf "$w"' EXIT
unsquashfs -no-progress -d "$w/r" "$sqsh" > /dev/null
cp "$aici/meta-local/files/hds-nand-mica.py" "$aici/meta-local/files/hds-pornire-nand" "$lista" "$w/"
sed -i 's/\r$//' "$w"/hds-nand-mica.py "$w"/hds-pornire-nand "$w/$(basename "$lista")"
python3 "$w/hds-nand-mica.py" scoate "$w/r" "$w/$(basename "$lista")" | tail -1 | cut -c1-200
python3 "$w/hds-nand-mica.py" fisiere --fara-cerere "$w/r" "$w/$(basename "$lista")" | tail -1 | cut -c1-300
# DNM1312A (13.12.2026): .mo fara intrarile identice si .pyc fara coloane; cere Python-ul de aceeasi versiune cu imaginea
# (PYNATIV=oe-build/python-nativ-oe.sh <dosarul de constructie>); fara el pasul se sare si masura iese mai mare
if [ -n "$PYNATIV" ]; then $PYNATIV "$w/hds-nand-mica.py" compacteaza "$w/r" | tail -1 | cut -c1-300; else echo "compacteaza sarit (PYNATIV gol)"; fi
python3 "$w/hds-nand-mica.py" root "$w/r" "$w/e" "$w/o.jffs2" --init "$w/hds-pornire-nand" --toti-root --blocuri-kib 256,512,1024 | tail -1 | cut -c1-200
