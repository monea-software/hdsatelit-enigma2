# WIN1112A: citeste pachetele .ipk ale feedului si spune, pentru fiecare, cate fisiere Python, cate binare ELF/.so si ce depinde de sistem.
# Folosire: py -3.12 lista_pluginuri.py DOSAR_FEED [DOSAR_FEED...] > tabel.md
import sys, os, io, tarfile, gzip, lzma
def ar_members(data):
    assert data[:8] == b"!<arch>\n"
    p = 8
    while p < len(data):
        h = data[p:p+60]; name = h[:16].decode().strip().rstrip("/"); size = int(h[48:58]); p += 60
        yield name, data[p:p+size]; p += size + (size & 1)
def data_tar(ipk):
    raw = open(ipk, "rb").read()
    if raw[:2] == b"\x1f\x8b":  # ipk vechi: tar.gz cu pachete
        outer = tarfile.open(fileobj=io.BytesIO(gzip.decompress(raw)))
        for m in outer.getmembers():
            if m.name.endswith("data.tar.gz"):
                return tarfile.open(fileobj=io.BytesIO(gzip.decompress(outer.extractfile(m).read())))
    for n, d in ar_members(raw):
        if n.startswith("data.tar"):
            if n.endswith(".xz"): d = lzma.decompress(d)
            elif n.endswith(".gz"): d = gzip.decompress(d)
            elif n.endswith(".zst"):
                import zstandard; d = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(d)).read()
            return tarfile.open(fileobj=io.BytesIO(d))
def main():
    print("| pachet | versiune | py/pyc | ELF/.so | binare principale | mai multe |")
    print("|---|---|---|---|---|---|")
    for dr in sys.argv[1:]:
        for f in sorted(os.listdir(dr)):
            if not f.endswith(".ipk"): continue
            try:
                t = data_tar(os.path.join(dr, f))
                py = elf = 0; bins = []
                for m in t.getmembers():
                    if not m.isfile(): continue
                    if m.name.endswith((".py", ".pyc")): py += 1
                    else:
                        head = t.extractfile(m).read(4)
                        if head == b"\x7fELF":
                            elf += 1
                            if "/bin/" in m.name or "/sbin/" in m.name: bins.append(os.path.basename(m.name))
                n = f[:-4].rsplit("_", 2)
                print(f"| {n[0]} | {n[1] if len(n)>1 else ''} | {py} | {elf} | {', '.join(bins[:6])} | |")
            except Exception as e:
                print(f"| {f} | | ? | ? | EROARE {e} | |")
main()
