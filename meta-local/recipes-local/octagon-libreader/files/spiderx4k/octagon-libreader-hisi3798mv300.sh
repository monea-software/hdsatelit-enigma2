#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# No partition or board program operations. The player starts after the model guard.
[ "$1" = start ] || exit 0
exec /usr/bin/hds-spiderx4k mediu
