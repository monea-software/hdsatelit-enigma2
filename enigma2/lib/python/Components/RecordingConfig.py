# Modified by moneasoftware.com and hdsatelit.com, 2026
from .config import ConfigNumber, ConfigYesNo, ConfigSubsection, ConfigSelection, ConfigInteger, config

def InitRecordingConfig():
	config.recording = ConfigSubsection();
	# actually this is "recordings always have priority". "Yes" does mean: don't ask. The RecordTimer will ask when value is 0.
	config.recording.asktozap = ConfigYesNo(default=True)
	config.recording.margin_before = ConfigNumber(default=0)
	config.recording.margin_after = ConfigNumber(default=0)
	config.recording.debug = ConfigYesNo(default = False)
	config.recording.ascii_filenames = ConfigYesNo(default = False)
	config.recording.filename_composition = ConfigSelection(default = "standard", choices = [
		("standard", _("standard")),
		("short", _("Short filenames")),
		("long", _("Long filenames")) ] )
	# HDSatelit: "Decode later" recordings (Components/HdsDecodare.py): default choice of a new timer, disabled
	# by factory, and local port (only 127.0.0.1) where the decoding program requests access module keys; 0
	# = unused. Both are shown only with the decoding program on the receiver (SystemInfo["HdsDecodare"]).
	from . import HdsDecodare
	config.recording.hds_decodare = ConfigSelection(default=HdsDecodare.ACUM, choices=[
		(HdsDecodare.ACUM, _(HdsDecodare.TXT_ACUM)),
		(HdsDecodare.MAI_TARZIU, _(HdsDecodare.TXT_MAI_TARZIU))])
	config.recording.hds_decodare_port = ConfigInteger(default=0, limits=(0, 65535))
