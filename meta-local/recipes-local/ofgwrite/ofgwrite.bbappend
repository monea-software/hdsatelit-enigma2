# ofgwrite pornit din sistem (ecranul de actualizare) de pe un stick cu spatiu in eticheta golea radacina: dosarul de
# montare se cerea fara ghilimele (REGULI-FLASH-RECEPTOR.md, Regula 1b; 03.11.2026). Peticul se aplica pe ramurile 5.0
# (OE-Alliance 6.0) si master (5.6).
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
# Al doilea petic: daca arhiva nu se mai vede dupa mutarea montarii, oprire si repornire inainte de orice stergere. Pe
# ramura master e oprire-fara-arhiva.patch: mesajele au alte functii acolo.
# 04.11.2026: textele ferestrei in limba omului (numai afisarea; enigma2 da tabela in OFGWRITE_TEXTS, fara ea engleza) si fontul cu ș, ț, greaca, chirilica.
# Sursa e fixata pe 5.0.4: peticele sunt probate pe aceasta comitere, iar un program care scrie in memoria interna nu se schimba singur.
SRCREV = "9ef59e0a50d4ad37db1fbbeeb0c6e11be64f5108"
SRC_URI += "file://cale-cu-spatiu.patch file://oprire-fara-arhiva-50.patch file://ofgwrite-texte-5.0.4.patch file://ofgwrite-font-5.0.4.patch"
# 14.11.2026 (NEO): imaginea pornita din NeoBoot (/.multinfo) nu scrie memoria interna, care e a imaginii gazda (scriptul ofgwrite).
SRC_URI += "file://neoboot-oaspete.patch"
# 27.11.2026: pe ZGEMMA H8.2H Plus / H8SE (NAND, radacina ubifs) scrierea pornita din sistem cadea la "Error remounting
# root ro": scriptul ofgwrite pregateste acum radacina inainte (swapoff, telinit u, nivelul 2, killall5 -9 pana trece
# proba remount ro) si nu se mai intoarce dupa desprinderea programului. Numai acele modele; programul e neschimbat.
SRC_URI += "file://pregatire-radacina-ubi.patch"
# Aceeasi versiune de sursa: fara asta, feedul nu ar aduce pachetul reparat pe receptoarele care il au deja.
PR:append = ".hds4"
SRC_URI += "file://jurnal-fara-buffer.patch"
PR:append = ".bts1"

# Keep the actual package path reachable across pivot_root on multi-mounted USB drives.
SRC_URI += "file://montare-pachet.patch"
PR:append = ".ofg1"
