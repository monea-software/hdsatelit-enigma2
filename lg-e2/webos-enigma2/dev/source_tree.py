# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-only
"""All the sources of the package in one folder, as one commit of its own, without touching the working tree: source_tree.py [COMMIT]
The publisher sends out one folder (unelte/stb/aplicatie_lg.py sursa), and the package is made from three that stand side by side here: webos-enigma2, android-enigma2 and
tuner-retea/pc/dvbfals. Prints the new commit; its only folder is `lg-e2`, with README.md, LICENSE and LICENCES.md at its top and the three folders with the paths they have here."""
import os
import re
import subprocess
import sys
import tempfile

FOLDERS = ("webos-enigma2", "android-enigma2", "tuner-retea/pc/dvbfals")
TOP = "lg-e2"
# the Android application and its trials: nothing of them is in the package for LG
APART = re.compile(r"receptor/android-enigma2/(app-proba/|voie-proba/|proba-planuri/|proba-[^/]*$|emulator-tinut\.sh$|PROBE-TV\.md$)")
README = """# HD Satelit E2 for LG televisions: the sources of the package

Version %s, made from commit %s.

- `webos-enigma2/`: the application for webOS. Its README.md says how the package is built from the beginning; start there.
- `android-enigma2/`: how the system of Enigma2 is made from a finished image of a receiver (shared with the application for Android, whose own part is not here).
- `tuner-retea/pc/dvbfals/`: the sources of `tuner.so`.

The image whose Enigma2 is in the package, and its build environment, are the parent of this commit: the tag of the image %s (`usr/share/hdsatelit/application-origin.json` in the package).

Licence: GPL-2.0-only (LICENSE). The licences of the other components: LICENCES.md.
"""


def git(*a, text=None, env=None):
    return subprocess.run(["git", *a], input=text, capture_output=True, check=True, env=env).stdout.decode("utf-8")


def main():
    import json
    sha = git("rev-parse", (sys.argv[1] if sys.argv[1:] else "HEAD") + "^{commit}").strip()
    version = json.loads(git("show", sha + ":receptor/webos-enigma2/web/appinfo.json"))["version"]
    rows = []
    for folder in FOLDERS:
        for l in git("ls-tree", "-r", sha, "receptor/" + folder + "/").splitlines():
            head, path = l.split("\t", 1)
            mode, _kind, blob = head.split()
            if not APART.match(path):
                rows.append((mode, blob, TOP + path[len("receptor"):]))
    assert {TOP + "/" + f.split("/")[0] for f in FOLDERS} == {"/".join(r[2].split("/")[:2]) for r in rows}
    for name in ("LICENSE", "LICENCES.md"):
        rows.append(next((m, b, TOP + "/" + name) for m, b, p in rows if p == "%s/webos-enigma2/%s" % (TOP, name)))
    rows.append(("100644", git("hash-object", "-w", "--stdin", text=(README % (version, sha[:12], os.environ.get("HDS_IMAGE_TAG", "named there"))).encode()).strip(), TOP + "/README.md"))
    with tempfile.TemporaryDirectory() as d:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(d, "index"))
        git("update-index", "--add", "--index-info", text="".join("%s %s\t%s\n" % r for r in rows).encode(), env=env)
        tree = git("write-tree", env=env).strip()
    print(git("commit-tree", tree, "-m", "HD Satelit E2 %s for LG televisions: all the sources of the package, from %s" % (version, sha[:12])).strip())


if __name__ == "__main__":
    main()
