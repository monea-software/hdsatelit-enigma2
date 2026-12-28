# E2A2412A, inside proba-masina.sh: do the programs of the image start under the filter of an Android application, and does each find its root?
L="$R/lib/ld-linux-armhf.so.3"; LP="$R/usr/lib:$R/lib:$R/usr/lib/pulseaudio"; B=/bin/busybox
export HDS_RAD=$R HDS_LIBP="$LP" PATH=/usr/bin:/bin:/usr/sbin:/sbin HOME=/home/root LANG=C.UTF-8 FILTRU_PRELOAD=$R/usr/lib/hds/radacina.so
p() { n=$1; shift; $F $L --library-path "$LP" --argv0 "$n" "$@" 2>&1 | $B grep -v "calls allowed"; }
for F in /bin/filtru-android /bin/filtru-android-9; do
	$B echo "######## $F"
	$B echo "--- mici"; p /usr/bin/mici $R/usr/bin/mici
	$B echo "--- shell"; p sh $R/bin/busybox.nosuid -c 'echo shell; id; pwd; cd /etc; pwd; ls -la /etc/image-version; readlink -f /hdd; head -3 /etc/image-version; ls / | tr "\n" " "; echo; readlink /proc/self/exe'
	$B echo "--- files and scripts"; p sh $R/bin/busybox.nosuid -c 'cd /tmp; mkdir -p a/b; echo x > a/f; chmod 600 a/f; ln -s /etc/image-version a/l; readlink a/l; head -1 a/l; rm -r a; ls -d a; printf "#!/bin/sh\necho script \$0 \$1; exit 7\n" > s.sh; chmod 755 s.sh; ./s.sh p1; echo "code $?"; /tmp/s.sh p2; rm s.sh; wget -q -O - http://stb.hdsatelit.com/robots.txt | head -2'
done
$B echo "--- python"; p python3 $R/usr/bin/python3 -c '
import os, sys, socket, subprocess, threading, tempfile, time
t0 = time.time()
print(sys.version.split()[0], sys.executable, os.getcwd(), os.path.realpath("/usr/bin/python3"))
print("subprocess", subprocess.run(["uname","-m"],capture_output=True,text=True).stdout.strip(), subprocess.run("echo $0; ls /usr/bin | wc -l",shell=True,capture_output=True,text=True).stdout.split())
print("popen", os.popen("cat /etc/hostname").read().strip(), "system", os.waitstatus_to_exitcode(os.system("exit 3")))
t=[threading.Thread(target=time.sleep,args=(0.1,)) for _ in range(20)]; [x.start() for x in t]; [x.join(5) for x in t]; print("threads")
u=socket.socket(socket.AF_UNIX); u.bind("/tmp/u.sock"); print("unix", os.path.exists("/tmp/u.sock"), u.getsockname())
with tempfile.TemporaryDirectory() as d: open(d+"/x","w").write("1"); os.chmod(d+"/x",0o644); os.rename(d+"/x",d+"/y"); os.symlink("/usr",d+"/z"); print("files", d, sorted(os.listdir(d)), os.readlink(d+"/z"), len(os.listdir(d+"/z")))
import urllib.request
try: print("https", len(urllib.request.urlopen("https://stb.hdsatelit.com/robots.txt",timeout=30).read()) > 0)
except Exception as e: print("https", repr(e))
print("%.1f s" % (time.time() - t0))
'
