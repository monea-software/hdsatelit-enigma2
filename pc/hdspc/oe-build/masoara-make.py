# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Measure the real configured native build and its unchanged incremental passes."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import time


def measure(directory, revision, jobs, runs, output):
    directory, output = Path(directory).resolve(), Path(output).resolve()
    if not (directory / 'TDR6-OWNED').is_file():
        raise ValueError('use an isolated owned build copy')
    if not re.fullmatch('[a-f0-9]{40}', revision) or not 1 <= jobs <= 32 or not 2 <= runs <= 10:
        raise ValueError('invalid revision, jobs or number of passes')
    if (directory / 'TDR6-OWNED').read_text().strip() != revision:
        raise ValueError('owned source copy revision differs from the requested revision')
    output.parent.mkdir(parents=True, exist_ok=True)
    report = dict(revision=revision, jobs=jobs, passes=[], nonrecursive_migrated=False)
    env = dict(os.environ, LC_ALL='C')
    env.pop('MAKEFLAGS', None)
    env.pop('MFLAGS', None)
    for index in range(runs):
        log = output.with_suffix('.pass%d.log' % index)
        command = ['make', '-j%d' % jobs, '-w', 'all', 'ENIGMA2_REV=' + revision[:10]]
        started = time.monotonic()
        with log.open('wb') as stream:
            result = subprocess.run(command, cwd=directory, env=env, stdout=stream, stderr=subprocess.STDOUT)
        elapsed = time.monotonic() - started
        lines = log.read_text(errors='replace').splitlines()
        report['passes'].append(dict(index=index, kind='build' if index == 0 else 'unchanged',
                                     seconds=elapsed, exit=result.returncode,
                                     recursive_entries=sum(bool(re.match(r"make\[\d+\]: Entering directory", l)) for l in lines)))
        output.write_text(json.dumps(report, indent=2) + '\n')
        if result.returncode:
            raise RuntimeError('build failed; retain its log and fix it before benchmarking')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', required=True)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--jobs', type=int, default=4)
    parser.add_argument('--runs', type=int, default=4)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    print(json.dumps(measure(args.directory, args.revision, args.jobs, args.runs, args.output), indent=2))
