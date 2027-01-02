HD Satelit X-CYBER 4K 0.8.2 guest slots only. PC-tested, hardware test pending.
Use a local console or Ethernet. Keep this folder for rollback.
As root, extract xc-radio-082.tar.gz on the running guest, then run

  cd xc-radio-082
  python3 -B install.py install

Restart the same slot normally. No automatic reboot, pairing or network changes.
Check the original XCONN remote, StarNet, Wi-Fi scan and Bluetooth pairing
with ACE800BT. Press a button to wake the remote if it sleeps.
Check ip link, hciconfig, ir-keytable -r and /run/xc-h5.log if needed.

To roll back before installing any other update, from the same directory run

  python3 -B install.py undo

Restart the same guest. Backups are under /home/root/xc-radio-082-backup.
The installer refuses slot 1, unknown slots, other models, other kernel releases,
custom gtx-wireless or unknown scan codes. Installed key assignments win. It does not write /boot,
kernel partitions or /lib/modules. The running kernel checks module versions.
This trial covers drivers, firmware, startup and keys. No Enigma2 replacement.
