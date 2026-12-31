# ZTT2112A (21.12.2026): the two packages are built with every image, also where the image itself does not contain them (small NAND:
# hdsatelit-base.bb, HDS_COMPLETARI_AUTOMATE_STICK), so the feed always has them. Both stay off until the user turns them on.
# Only where the recipes are built: not on SH4 and not on hdspc.
EXTRA_IMAGEDEPENDS:append = "${@' hdsatelit-zerotier hdsatelit-tailscale' if d.getVar('TARGET_ARCH') in ('arm', 'aarch64', 'mipsel') else ''}"
