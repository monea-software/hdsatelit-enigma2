# The small corrections (hds-ceas-pornire 1.0-r0.corN)
A small correction brings only the changed files of the image to receivers that already have it; it is a new revision of this package.
- `hds-corectura.py`, `hds-corectura.sh`: run on the receiver (in the package, /usr/libexec).
- `fa_corectura.py`, `fa_corectura.sh`: make the package, from the one built by this recipe, between two commits of the image, with the Python of the build and `files/hds-nand-mica.py` of the layer.
