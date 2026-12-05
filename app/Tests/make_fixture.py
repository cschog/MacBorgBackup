"""Synthetic project for native app tests; never read real status directories."""
import json
import shutil
import sys
from pathlib import Path
project,fixture=map(Path,sys.argv[1:])
shutil.copytree(project/'engine',fixture/'engine')
(fixture/'config').mkdir()
shutil.copyfile(project/'config/schema.json',fixture/'config/schema.json')
for source,name in [('multi-volume','DemoDesktop'),('home-only','DemoNotebook')]:
    dest=fixture/'config'/name
    shutil.copytree(project/'config/examples'/source,dest)
    path=dest/'host.json';config=json.loads(path.read_text())
    config.update(host=name,state_dir=str(fixture/'state'/name),log_dir=str(fixture/'logs'/name))
    path.write_text(json.dumps(config))
