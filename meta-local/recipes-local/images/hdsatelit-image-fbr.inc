# Build the feed package even when the client lives outside the root filesystem.
do_rootfs[depends] += "${@'hds-ftp-web:do_package_write_ipk' if 'hdsflashmic' in (d.getVar('OVERRIDES') or '').split(':') else ''}"
