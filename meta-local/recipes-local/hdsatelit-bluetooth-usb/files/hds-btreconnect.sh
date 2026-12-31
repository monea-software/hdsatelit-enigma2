#!/bin/sh
# HDSatelit: acelasi proces verifica legatura si remapeaza imediat evdev.
exec /usr/bin/python3 /usr/lib/hdsatelit/hds-bt-keyremap.py --reconnect
