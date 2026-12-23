# HD Satelit Windows: cum se construieste / how to build

Versiunea 0.8.2. Sursa enigma2 e in `enigma2/` (ramura imaginii `win1112a`), stratul si scripturile de construire si impachetare in `pc/windows/`. Caile locale ale dezvoltatorului au fost inlocuite cu `$HDS_RADACINA` (radacina in care ai pus depozitele; scripturile o citesc din mediu).

Imagine: `c6dc1f4d85d1d8a47e3418a3d19264eb29681fd7`; unelte: `ee9b0447d9662e6f43a5f3a8aa467ccfa45de3fc`.

HD Satelit Windows se construieste in MSYS2 UCRT64 cu scripturile din pc/windows/win-build/ (ordinea in CITESTE.md) si pc/windows/unelte-win/ (HDS_WIN_IMAGE = enigma2/, HDS_WIN_BUILD = dosarul de lucru), apoi Inno Setup cu enigma2/win/instalator/hdsatelit.iss.
