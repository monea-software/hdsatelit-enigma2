# HD Satelit Linux: cum se construieste / how to build

Versiunea 0.8.2. Sursa enigma2 e in `enigma2/` (ramura imaginii `lnx1112a`), stratul si scripturile de construire si impachetare in `pc/linux/`. Caile locale ale dezvoltatorului au fost inlocuite cu `$HDS_RADACINA` (radacina in care ai pus depozitele; scripturile o citesc din mediu).

Imagine: `96c1cf796cef9d149a5f316b3b0b9e0daececafc`; unelte: `d3efa77bac85ba70a5f08528991835c17fa1f825`.

HD Satelit Linux din radacina HD Satelit OS a aceleiasi perechi: receptor/linux-desktop/fa_din_rootfs.sh, adauga_editor.sh, fa_deb.sh, fa_appimage.sh (PCL2412A/fa_linux_os_pcl.sh); radacina construita din c6dc1f4d85d1, cu fisierele Python ale comiterii 96c1cf796cef, singurele schimbate fata de ea (pune_python.sh).
