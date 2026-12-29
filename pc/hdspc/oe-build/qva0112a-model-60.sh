# Modelele QVA0112A. Citit numai de copia izolata a uneltelor de constructie.
HDS_MASINA_60=${HDS_MASINA_60:?}
HDS_VARIANTA=${HDS_VARIANTA:-nand}
[ "$HDS_VARIANTA" = nand ] || { echo "OPRIT: varianta ceruta nu este pregatita"; return 1; }
HDS_60_RECUPERARE=0
HDS_60_RECUPERARE_ZIP=0
HDS_60_STOCARE=emmc
HDS_60_ZIP=_mmc.zip
HDS_60_ALTI="amiko octagon dinobot uclan gigablue airdigital maxytec vuplus"
case "$HDS_MASINA_60" in
 dagsmv200|dual)
  HDS_MASINA_60=dagsmv200; HDS_60_MASINA=dagsmv200; HDS_60_MODEL=dual
  HDS_60_BRAND=meta-dags; HDS_60_FAMILIE=dags
  HDS_60_ALTI="$HDS_60_ALTI abcom"; HDS_60_DOSAR=dual ;;
 pulse4k|pulse4kmini)
  HDS_60_MASINA=$HDS_MASINA_60; HDS_60_MODEL=$HDS_MASINA_60
  HDS_60_BRAND=meta-abcom; HDS_60_FAMILIE=airdigital
  HDS_60_ALTI="$HDS_60_ALTI dags"; HDS_60_DOSAR=$HDS_MASINA_60 ;;
 *) echo "OPRIT: modelul nu este in grupul QVA0112A"; return 1 ;;
esac
HDS_60_STRAT=meta-local-hds-$HDS_MASINA_60
HDS_60_CHEIE=$HDS_MASINA_60
