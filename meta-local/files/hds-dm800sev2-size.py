#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Limitele DM800SE V2 se aplica imaginilor comprimate, inainte de buildimage."""
import argparse
import json
from pathlib import Path

MIB = 1048576


def check_sizes(boot, root):
    if not 0 < boot <= 7 * MIB:
        raise ValueError('boot JFFS2 gol sau peste partitia de 7 MiB')
    if not 0 < root <= 330 * MIB:
        raise ValueError('rootfs UBIFS gol sau peste limita de 330 MiB')
    if root * 2 > 402 * MIB:
        raise ValueError('DM800SE V2: NAND root volume less than 50% free')
    return dict(format=1, model='dm800sev2', boot_bytes=boot, rootfs_bytes=root,
                boot_partition_bytes=7 * MIB, root_volume_bytes=402 * MIB,
                root_limit_bytes=330 * MIB, reserved_root_bytes=72 * MIB)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--boot', required=True, type=Path)
    ap.add_argument('--rootfs', required=True, type=Path)
    ap.add_argument('--report', required=True, type=Path)
    args = ap.parse_args()
    args.report.unlink(missing_ok=True)
    proof = check_sizes(args.boot.stat().st_size, args.rootfs.stat().st_size)
    args.report.write_text(json.dumps(proof, indent=1) + '\n', encoding='utf-8')
