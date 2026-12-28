# The small corrections (hds-ceas-pornire 1.0-r0.corN)
A small correction brings only the changed files of the image to receivers that already have it; it is a new revision of this package.
- `hds-corectura.py`, `hds-corectura.sh`: run on the receiver (in the package, /usr/libexec).
- `fa_corectura.py`, `fa_corectura.sh`: make the package, from the one built by this recipe, between two commits of the image, with the Python of the build and `files/hds-nand-mica.py` of the layer.

0.8.2-6 (correction 5, 28.12.2026) is made by the same program from the image commit ba148f20861444cab6d81b45656511d984cbc1e4; 0.8.2-7 is its way back (6f754f593cf921f1ea78906667b3d2f0e6a64641).
