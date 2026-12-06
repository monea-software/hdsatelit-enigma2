# Aceeasi politica MIPS ca pe celelalte modele cu nuclee vechi.
# Navigatorul MIPS pregatit ramane; OCR asteapta portarea comuna.
# Driverul extern rt8188fu din baza cere nucleu 4.x; driverele BSP raman.
RDEPENDS:${PN}:remove:dm800sev2 = "rt8188fu firmware-rt8188fu ${@' '.join(p for p in (d.getVar('HDS_FUNCTII_MIPS_IN_ASTEPTARE') or '').split() if p not in (d.getVar('HDS_FUNCTII_MIPS_PREGATITE') or '').split())}"
