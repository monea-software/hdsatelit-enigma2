# SPDX-License-Identifier: GPL-2.0-only
"""compile_pyc.py ROOT FILE.py ...: modules compiled as those of the image are, beside the source and never checked against it. Needs a Python 3.14 (the format of the
image); on Windows prepare.py starts it in WSL."""
import importlib.util
import os
import py_compile
import sys

assert importlib.util.MAGIC_NUMBER.hex() == "2b0e0d0a", "another format of Python: " + sys.version
os.chdir(sys.argv[1])
for f in sys.argv[2:]:
    py_compile.compile(f, f + "c", "/" + f, True, invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
print("compiled", len(sys.argv) - 2)
