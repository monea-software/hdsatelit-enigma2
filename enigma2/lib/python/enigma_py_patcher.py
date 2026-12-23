# Modified by moneasoftware.com and hdsatelit.com, 2026
#read the comment to this file in lib/service/iservice.h !!
# Portat la Python 3.

import os

os.rename("enigma.py", "enigma.py.org")

with open("enigma.py.org", "r") as source, open("enigma.py", "w") as dest:
	line = 1
	for text in source:
		oldstr = text
		text = text.replace('_ENUMS)', ')')

		pos = text.find('_ENUMS')
		if pos != -1:
			spacepos = pos
			while spacepos > 0 and text[spacepos] != ' ':
				spacepos -= 1
			tmpstr = text[spacepos:pos]
			if tmpstr.find('_enigma.') == -1:
				text = text[:pos] + text[pos + 6:]

		if oldstr != text:
			print("!!! Patch enigma.py line %d\n%s\n%s" % (line, oldstr[:len(oldstr) - 1], text))

		dest.write(text)
		line += 1

	# HDSatelit: at the end, the compatibility layer for plugins written for the common interface enigma2
	# (lib/python/HdsEnigmaCompat.py): puts only missing names; a mistake in it does not stop enigma
	dest.write("""

# HDSatelit: stratul de compatibilitate al pluginurilor (HdsEnigmaCompat.py)
try:
	import HdsEnigmaCompat as _hdsCompat
	_hdsCompat.aplica(globals())
	del _hdsCompat
except Exception as _hdsEroare:
	print("[enigma] HdsEnigmaCompat: %s" % _hdsEroare)
""")

os.remove("enigma.py.org")

# SWIG_PropagateClientData starts cast at head and increments it. The difference
# is non-negative; explicit conversion keeps the comparison with the unsigned
# number of entries including on MIPS32, where ptrdiff_t is int and -Werror rejects
# it. Only the generated source is corrected; compiler warnings remain active.
if os.path.isfile("enigma_python.cpp"):
	with open("enigma_python.cpp", "r") as source:
		code = source.read()
	old = "(cast - head) <= head->value"
	if old in code:
		code = code.replace(old, "static_cast<size_t>(cast - head) <= head->value")
		with open("enigma_python.cpp", "w") as dest:
			dest.write(code)
