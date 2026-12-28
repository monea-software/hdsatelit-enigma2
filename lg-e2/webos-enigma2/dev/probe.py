# SPDX-License-Identifier: GPL-2.0-only
"""probe.py WORK VERSION: the small trial application com.hdsatelit.probatuner from the same page, service and bridge as HD Satelit E2, without Enigma2. WORK/probe/samples
holds the .ts files."""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import ipk  # noqa: E402

work, version, src = Path(sys.argv[1]).resolve(), sys.argv[2], HERE.parent
app, svc, name = work / "probe/app", work / "probe/svc", "com.hdsatelit.probatuner"
for d in (app, svc):
    d.mkdir(parents=True, exist_ok=True)
    for f in d.iterdir():
        f.unlink()
page = (src / "web/index.html").read_text(encoding="utf-8").replace('<script src="steps.js"></script>\n', "").replace('<script src="app.js"></script>',
    '<script>window.HDS_SERVICE="%s.service";window.HDS_APP="%s";window.HDS_PROBE=1</script><script src="app.js"></script><script>E2.onended=function(){};E2.onopen=function(){E2.show();};E2.start({demo:true});</script>' % (name, name))
(app / "index.html").write_text(page, encoding="utf-8", newline="\n")
shutil.copyfile(src / "web/app.js", app / "app.js")
shutil.copyfile(src / "icon.png", app / "icon.png")
(app / "appinfo.json").write_text(json.dumps({"id": name, "version": version, "vendor": "Monea Software", "type": "web", "main": "index.html", "title": "HDS Tuner test", "icon": "icon.png", "resolution": "1920x1080", "disableBackHistoryAPI": True}))
shutil.copyfile(src / "service/index.js", svc / "main.js")
shutil.copyfile(HERE / "extra.js", svc / "extra.js")
(svc / "index.js").write_text("require('./main.js'); require('./extra.js');\n")
(svc / "package.json").write_text(json.dumps({"name": name + ".service", "version": version, "main": "index.js"}))
(svc / "services.json").write_text(json.dumps({"id": name + ".service", "description": "HDS test", "services": [{"name": name + ".service"}]}))
shutil.copyfile(work / "bridge", svc / "bridge")
for f in (work / "probe/samples").glob("*.ts"):
    shutil.copyfile(f, svc / f.name)
ipk.build(work / "probatuner.ipk", app, svc)
