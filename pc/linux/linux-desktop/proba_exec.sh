#!/bin/bash
# Proba wrapperului de exec din hdspath.so (mod rootfs): procesele copil din rootfs (binar ELF, script #!, system, popen)
# pornesc cu ld-linux-ul rootfs-ului. Foloseste radacina de proba din proba_rootfs.sh (~/lnx1112a/proxyroot).
H=$HOME/lnx1112a; R=$H/proxyroot
bash "$(dirname "$0")/construieste_linux.sh" >/dev/null 2>&1
cp "$H/shim/hdspath.so" "$R/hdspath.so"
printf '#!/usr/bin/python3\nimport sys;print("script ok",sys.version_info[:2])\n' > "$R/usr/bin/probascript"; chmod +x "$R/usr/bin/probascript"
docker run --rm -v "$H:/h" hdsatelit/lnx1112a:1 bash -c '
R=/h/proxyroot; LP=$R/usr/lib/x86_64-linux-gnu:$R/usr/lib:$R/lib/x86_64-linux-gnu
export HDS_ROOTFS=$R HDS_APP=$R HDS_DATA=/tmp/d HDS_LDSO=$R/lib64/ld-linux-x86-64.so.2 HDS_LIBPATH=$LP PYTHONHOME=$R/usr PATH=$R/usr/bin:$PATH
export LD_PRELOAD=$R/hdspath.so
$HDS_LDSO --library-path $LP $R/usr/bin/python3.13 -c "
import subprocess,os
print(\"elf:\", subprocess.check_output([\"/usr/bin/gst-inspect-1.0\",\"--version\"]).decode().splitlines()[0])
print(\"script:\", subprocess.check_output([\"/usr/bin/probascript\"]).decode().strip())
print(\"system rc:\", os.system(\"/usr/bin/gst-inspect-1.0 --version >/dev/null\"))
print(\"popen:\", os.popen(\"/usr/bin/gst-inspect-1.0 --version\").read().strip())
"'
