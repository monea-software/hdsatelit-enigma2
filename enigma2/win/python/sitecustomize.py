# HD Satelit Windows: incarca stratul de compatibilitate Python (HdsWindowsCompat) la pornire; erorile netratate merg intr-un fisier
import sys, traceback, os
def _h(t, v, tb):
    with open(os.environ.get("HDS_PY_ERR", "/tmp/py-err.txt"), "a", encoding="utf-8") as f:
        traceback.print_exception(t, v, tb, file=f)
sys.excepthook = _h
try:
    import HdsWindowsCompat
    from Components.HdsOpkgWindows import restore
    if not os.environ.get('HDS_OPKG_CLI'):
        restore()
        if "_enigma" in sys.builtin_module_names:   # the program itself, not one of its separate Python processes
            from HdsActualizareWindows import lansatorul_nou
            lansatorul_nou()
except Exception:
    _h(*sys.exc_info())
