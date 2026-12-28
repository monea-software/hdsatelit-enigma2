# SPDX-License-Identifier: GPL-2.0-only
"""record.py: what one start of Enigma2 uses, for start-list.py. Needed again when the image changes (new libraries, other modules): otherwise package.py stops at a library of
AHEAD that is no longer there, and a start only gets slower.

record.py make FOLDER       writes FOLDER/root/.../sitecustomize.py: send FOLDER with over.sh to a trial package (package.py --trial), start the application, wait a minute
record.py list RECORD OUT   makes start-list.py out of what it wrote on the television (state/start-record.txt)"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKIP = ("usr/lib/libavcodec.so", "usr/lib/libavfilter.so", "usr/lib/hds/")       # 19 MB of which a start needs little; ours

RECORDER = r'''
if "_enigma" in sys.builtin_module_names:
    import _thread, time
    main, T0, asked, made = _thread.get_ident(), time.monotonic(), [], []
    sys.meta_path[:] = [f for f in sys.meta_path if getattr(f, "__qualname__", "") != "_start.<locals>.Finder"]
    finished()

    class Asked:
        @staticmethod
        def find_spec(name, path=None, target=None):
            asked.append(name)
    sys.meta_path.insert(0, Asked)
    import re._compiler as compiler
    slow = compiler.compile

    def compile_(p, flags=0):
        if isinstance(p, (str, bytes)):
            made.append((int(flags), p))
        return slow(p, flags)
    compiler.compile = compile_

    def mapped():
        with open("/proc/self/maps") as f:
            return sorted({l.split(None, 5)[5].strip().split("/root/", 1)[1] for l in f if "/root/" in l and "(deleted)" not in l})

    def write():
        time.sleep(1)
        files = mapped()
        time.sleep(55)
        names = [n for n in dict.fromkeys(asked) if type(getattr(getattr(sys.modules.get(n), "__spec__", None), "loader", None)).__name__ == "SourcelessFileLoader"]
        out = os.path.dirname(CACHE) + "/start-record.txt"
        with open(out, "w") as f:
            f.write(repr((names, list(dict.fromkeys(made)), files)))
        os.chmod(out, 0o644)
    _thread.start_new_thread(write, ())
'''


def main():
    if sys.argv[1] == "make":
        f = Path(sys.argv[2]) / "root/usr/lib/python3.14/site-packages/sitecustomize.py"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text((HERE.parent / "sitecustomize.py").read_text(encoding="utf-8") + RECORDER, encoding="utf-8", newline="\n")
        return
    names, patterns, files = eval(Path(sys.argv[2]).read_text(encoding="utf-8"), {"__builtins__": {}})
    head = (HERE.parent / "start-list.py").read_text(encoding="utf-8").split("MODULES =")[0]
    names = [n for n in names if "HdsAndroid" not in n and n != "sitecustomize"]
    files = [f for f in files if not f.startswith(SKIP) and "orcexec" not in f]
    Path(sys.argv[3]).write_text(head + 'MODULES = """\n' + "\n".join(names) + '\n""".split()\nPATTERNS = [\n' + "".join("    %s,\n" % ascii(p) for p in patterns) + ']\nAHEAD = """\n'
        + "\n".join(files) + '\n""".split()\n', encoding="utf-8", newline="\n")
    print(len(names), "modules,", len(patterns), "patterns,", len(files), "files")


main()
