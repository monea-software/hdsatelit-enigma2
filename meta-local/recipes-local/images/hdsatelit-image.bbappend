# Pachet optional la constructia completa. Nu intra in sistemul de baza.
require recipes-local/dmxcsa/dmxcsa-module.inc
do_build[depends] += "${@'dmxcsa:do_package_write_ipk' if d.getVarFlag('DMXCSA_MODULE', d.getVar('MACHINEBUILD') or d.getVar('MACHINE')) else ''}"
