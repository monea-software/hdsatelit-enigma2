"""Additional exact byte guard for final NAND payloads, independent of the estimate.

CAN2112A (coordinator, 21.12.2026; Eduard 20.12 20:22): the 400-505 MiB models (HDS_UBI_LARGE) stay WHOLE when, with everything of
the version inside, at least 20% of the root partition and at least 80 MiB stay free. Only below that they keep the essentials and
the rest installs itself on the stick; 60% used is then the target (a warning above it) and the build stops only when less than
80 MiB stay free. The smaller models keep the 50% rule.
The SH4 receivers (JFFS2 root of 119 MiB, form "jffs2") have their own list and the gate of 104 MiB written in recipes-spark/hdsatelit-image.bbappend.
  hds-nand-budget.py forma ROOTFS CAPACITY_MIB FACTOR EXTRA_MIB auto|da|nu SIZE_TOOL     prints "intreg ..." or "jumatate ..."
  hds-nand-budget.py SIZE CAPACITY_MIB PREVIOUS_LIMIT_MIB [FORMA_FILE] [TOLERANCE]       the exact check of the final payload; TOLERANCE = percent over
                                                                                        the 50% rule, for a model that has a word for it
"""
import importlib.util
import os
import sys

MIB = 1048576
FREE_PERCENT, FREE_MIB, HALF_LARGE_PERCENT, TOLERANCE_PERCENT = 20, 80, 60, 2
FREE_JFFS2_MIB = 15          # SH4, 119 MiB root (STU2112A): the packages of hds-nand-mica-spark.txt go to the stick, about 77 MiB stay; the gate is 104


def form(estimate, capacity, choice='auto'):
    """'intreg' or 'jumatate' from the estimated MiB; choice da / nu (HDS_NAND_JUMATATE) decides without the threshold"""
    if choice not in ('auto', 'da', 'nu') or min(estimate, capacity) <= 0:
        raise ValueError('bad NAND form input: %s %s %s' % (estimate, capacity, choice))
    if choice != 'auto':
        return 'jumatate' if choice == 'da' else 'intreg'
    return 'intreg' if capacity - estimate >= max(capacity * FREE_PERCENT / 100, FREE_MIB) else 'jumatate'


def check(size, capacity, previous_limit, name='', tolerance=0):
    if min(size, capacity, previous_limit) <= 0:
        raise ValueError('missing NAND size')
    if name == 'intreg':
        # the form was chosen from an estimate (2-3% off), so the exact guard gives it a small tolerance
        room = max(capacity * (FREE_PERCENT - TOLERANCE_PERCENT) / 100, FREE_MIB - 8)
        budget = int((capacity - room) * MIB)
    elif name == 'jumatate':
        budget = (capacity - FREE_MIB) * MIB
    elif name == 'jffs2':
        budget = (capacity - FREE_JFFS2_MIB) * MIB
    else:
        budget = capacity * MIB * (50 + tolerance) // 100
    budget = min(budget, (previous_limit - 4) * MIB)
    if size > budget:
        raise ValueError('NAND: %d bytes > %d (form %s of %d MiB, and 4 MiB below previous limit)' % (size, budget, name or '%d%%' % (50 + tolerance), capacity))
    return budget - size


def main(a):
    if a[0] == 'forma':
        spec = importlib.util.spec_from_file_location('hds_poarta_marime', a[6])
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        estimate = tool.ubifs_estimat(a[1]) * float(a[3]) / MIB + float(a[4])
        capacity = int(a[2])
        name = form(estimate, capacity, a[5])
        print('%s: whole system %.1f MiB of %d, %.1f MiB (%.0f%%) free; threshold 20%% and 80 MiB; choice %s' % (
            name, estimate, capacity, capacity - estimate, 100 * (capacity - estimate) / capacity, a[5]))
        return
    name = ''
    if len(a) > 3 and os.path.isfile(a[3]):
        with open(a[3], encoding='utf-8') as f:
            name = f.read().split(':')[0].strip()
    print('NAND margin in bytes:', check(int(a[0]), int(a[1]), int(a[2]), name, int(a[4]) if len(a) > 4 else 0))
    if name == 'jumatate' and int(a[0]) * 100 > int(a[1]) * MIB * HALF_LARGE_PERCENT:
        with open(a[3], 'a', encoding='utf-8') as f:
            f.write('ATENTIE: the reduced system has %.1f MiB of %s, over the target of %d%%\n' % (int(a[0]) / MIB, a[1], HALF_LARGE_PERCENT))


if __name__ == '__main__':
    main(sys.argv[1:])
