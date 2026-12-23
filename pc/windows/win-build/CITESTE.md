# HD Satelit Windows 0.8.2: how this program was built / cum s-a construit

The scripts of this folder, in order, in MSYS2 UCRT64 (`$HDS_RADACINA` = the folder with the repositories):

1. `avs3_windows.sh`: uavs3d and ffmpeg 9.1 with libuavs3d, from their own sources (addresses and commits inside).
2. `pregateste_build_082.py`, `sincronizeaza_date.py`: the build folder and the data of the program.
3. `construieste_windows_082.sh`: compiles, links and packs, with the scripts of `../unelte-win/`; `asezare-ap.sh` is the last part of it, as it ran for this installer.
4. `compileaza_rapid_windows.sh`: only for one changed C++ file.

`hds-csa-version.c` is the one function added to libdvbcsa.dll; `../unelte-win/compileaza_csa.sh` builds that library from its source.
