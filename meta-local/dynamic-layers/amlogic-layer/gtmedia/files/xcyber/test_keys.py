# SPDX-License-Identifier: GPL-2.0-only
"""Run against the 75, 183 and 379 key reference tables, in that order."""
from pathlib import Path
import sys
import tempfile
from xc_keys import KEY, values, merge, restore

def check(new, references):
    current = values(new)
    assert len(current) == len(KEY.findall(new)) == 452
    assert current[0x449b02] == 'KEY_MICMUTE'
    assert current[0x449b1f] == 'KEY_SEARCH'
    assert len(references) == 3
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / 'xcyber.toml'
        backup = Path(work) / 'previous'
        for expected, src in zip((75,183,379), references):
            original = src.read_text()
            old = values(original)
            assert len(old) == expected
            result = merge(original, new)
            assert values(result) == {**current, **old}
            assert merge(result, new) == result
            path.write_text(new)
            backup.write_text(original)
            restore(path, backup)
            assert path.read_text() == result and not backup.exists()
            print(expected, '->', len(values(result)), 'lost 0, local overrides',
                  sum(current[k] != v for k,v in old.items()))
        custom = new + '\n0x12345678 = "KEY_ENTER"\n'
        path.write_text(new)
        backup.write_text(custom)
        restore(path, backup)
        assert path.read_text() == custom
        print('Unknown layout retained')

if __name__ == '__main__':
    check(Path(sys.argv[1]).read_text(), [Path(p) for p in sys.argv[2:]])
