# Modified by moneasoftware.com and hdsatelit.com, 2026
import sys
try:
	from enigma import ePythonOutput
except Exception:
	ePythonOutput = None

class EnigmaOutput:
	def write(self, data):
		# Python 3: the text is already str; SWIG passes it as const char* (UTF-8)
		if isinstance(data, bytes):
			data = data.decode("UTF-8", "replace")
		if ePythonOutput is not None:
			# enigma2.log must remain valid UTF-8: enigma2.sh passes it through grep and LogManager shows it.
			# Before, the const char * argument refused a str with surrogates and escaping was done on
			# the branch below; now the conversion succeeds, so escaping is done HERE, otherwise Latin-1 bytes
			# of a filename would enter the log raw and make it binary.
			if not data.isascii():
				try:
					data.encode("utf-8")
				except UnicodeEncodeError:
					data = data.encode("utf-8", "backslashreplace").decode("utf-8")
			try:
				ePythonOutput(data)
			except (TypeError, ValueError):
				# a str that cannot be encoded as UTF-8 (a file name with bytes that are not UTF-8 comes with
				# surrogates): the const char * argument refuses it, and print() would raise in whatever code
				# printed the name (Navigation.playService, for one). Logged with the bad characters as \udcxx.
				ePythonOutput(data.encode("utf-8", "backslashreplace").decode("utf-8"))
		else:
			sys.__stdout__.write(data)

	def flush(self):
		if ePythonOutput is None:
			try:
				sys.__stdout__.flush()
			except Exception:
				pass


def printException(kind, value, tb):
	"""Keep uncaught tracebacks in the native crash ring even after sys.stderr is replaced."""
	import traceback
	try:
		traceback.print_exception(kind, value, tb, file=EnigmaOutput())
	except Exception:
		from Components.HdsPaznic import exceptieRezerva
		EnigmaOutput().write(exceptieRezerva(kind, value, tb))

if ePythonOutput is not None:
	sys.stdout = sys.stderr = EnigmaOutput()

