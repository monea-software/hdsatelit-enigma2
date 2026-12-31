"""Verifica offline backendul HTTPS folosit de GStreamer in pachetul Windows, cu DLL-urile proprii."""
import ctypes
import os
from pathlib import Path
import sys

def verifica(root):
    root = Path(root).resolve()
    modules = root / 'lib/gio/modules'
    if not (modules / 'libgioopenssl.dll').is_file():
        raise RuntimeError('Modulul TLS GIO lipseste din pachet')
    os.environ['GIO_EXTRA_MODULES'] = str(modules)
    with os.add_dll_directory(str(root / 'bin')):
        gio = ctypes.CDLL(str(root / 'bin/libgio-2.0-0.dll'))
        gio.g_tls_backend_get_default.argtypes = []
        gio.g_tls_backend_get_default.restype = ctypes.c_void_p
        gio.g_tls_backend_supports_tls.argtypes = [ctypes.c_void_p]
        gio.g_tls_backend_supports_tls.restype = ctypes.c_int
        backend = gio.g_tls_backend_get_default()
        if not backend or not gio.g_tls_backend_supports_tls(backend):
            raise RuntimeError('Backendul GIO nu ofera TLS')
    print('GIO TLS BUN: backend incarcat din pachet, fara retea')

if __name__ == '__main__':
    verifica(sys.argv[1])
