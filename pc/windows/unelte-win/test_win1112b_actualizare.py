# WIN1112B: proba actualizarii singure (win/python/HdsActualizareWindows.py) de la o versiune la alta, servita local pe 127.0.0.1.
import hashlib, http.server, json, os, shutil, sys, tempfile, threading, zipfile
sys.path.insert(0, r"$HDS_RADACINA/hdsatelit-image-win1112a\win\python")
srv_dir = tempfile.mkdtemp(); prog = tempfile.mkdtemp()
# versiunea 0.8.1 instalata
os.makedirs(os.path.join(prog, "versiuni", "0.8.1", "bin")); open(os.path.join(prog, "versiuni", "0.8.1", "bin", "enigma2.exe"), "w").write("v1")
open(os.path.join(prog, "versiuni", "curent.txt"), "w").write("0.8.1")
# pachetul 0.8.2 pe server
pz = os.path.join(srv_dir, "HDSatelit-0.8.2-Windows-x64-versiune.zip")
with zipfile.ZipFile(pz, "w") as z: z.writestr("bin/enigma2.exe", "v2"); z.writestr("usr/x.txt", "x")
sha = hashlib.sha256(open(pz, "rb").read()).hexdigest()
json.dump({"versiune": "0.8.2", "pachet": os.path.basename(pz), "sha256": sha, "note": {"ro": "proba"}}, open(os.path.join(srv_dir, "versiune.json"), "w"))
os.chdir(srv_dir)
h = http.server.ThreadingHTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler); threading.Thread(target=h.serve_forever, daemon=True).start()
os.environ["HDS_PROGRAM"] = prog; os.environ["HDS_ACTUALIZARE_URL"] = "http://127.0.0.1:%d" % h.server_address[1]
import HdsActualizareWindows as A
ok = True
def verifica(c, t):
    global ok
    print(("OK    " if c else "ESUAT ") + t); ok = ok and c
info = A.verifica(); verifica(info and info["versiune"] == "0.8.2", "serverul anunta 0.8.2 fata de 0.8.1")
cale = A.descarca(info); verifica(os.path.isfile(cale), "pachetul descarcat, suma verificata")
A.instaleaza(info, cale)
verifica(A.versiune_curenta() == "0.8.2" and A._citeste("precedent.txt") == "0.8.1" and A._citeste("incercare.txt") == "0.8.2", "0.8.2 curenta pe incercare, 0.8.1 pastrata ca precedent")
verifica(A.versiuni_instalate() == ["0.8.1", "0.8.2"], "ambele versiuni pe disc")
verifica(A.verifica() is None, "dupa instalare nu mai e nimic nou")
verifica(A.revino() == "0.8.1" and A.versiune_curenta() == "0.8.1", "intoarcere la versiunea de dinainte")
# pachet cu suma gresita
info2 = dict(info); info2["sha256"] = "00" * 32
try: A.descarca(info2); verifica(False, "suma gresita refuzata")
except ValueError: verifica(True, "suma gresita refuzata")
h.shutdown(); os.chdir(tempfile.gettempdir()); shutil.rmtree(srv_dir, True); shutil.rmtree(prog, True)
print("TOATE OK" if ok else "ESUAT"); sys.exit(0 if ok else 1)
