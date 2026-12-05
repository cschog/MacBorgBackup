"""Opt-in Borg integration: synthetic local repository only, never SSH/keychain.
MACBORG_TEST_LOCAL_BORG=/absolute/path/to/borg python3 -m unittest discover -s tests
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine/python'))
from macborg.backup import sources_and_excludes

@unittest.skipUnless(os.environ.get('MACBORG_TEST_LOCAL_BORG'),'Opt-in disposable local Borg integration')
class LocalBorgTests(unittest.TestCase):
    def test_paths_excludes_dedup_and_restore(self):
        binary=os.environ['MACBORG_TEST_LOCAL_BORG']
        self.assertTrue(Path(binary).is_absolute())
        with tempfile.TemporaryDirectory(prefix='mb-borg-',dir='/private/tmp') as directory:
            root=Path(directory)
            env={'PATH':'/usr/bin:/bin','LC_ALL':'C','HOME':str(root), 'BORG_BASE_DIR':str(root/'borg-state'),'BORG_EXIT_CODES':'legacy'}
            repo=root/'test-repository'
            def run(*args):
                return subprocess.run([binary,*args],env=env,capture_output=True,check=True,timeout=60)
            run('init','--encryption=none',str(repo))
            volume={'archive_path':'','sources':['Users/example']}
            extra={'archive_path':'Volumes/ExampleData','sources':['.']}
            excludes=['pp:Users/example/Library/Caches','sh:**/.DS_Store']
            for iteration in (1,2):
                base=root/f'snapshot-{iteration}'
                (base/'Users/example/Library/Caches').mkdir(parents=True)
                (base/'Users/example/hello.txt').write_text('Synthetic backup data\n'*1000)
                (base/'Users/example/Library/Caches/excluded.txt').write_text('cache')
                (base/'Users/example/.DS_Store').write_text('metadata')
                ext=root/f'extra-{iteration}'
                (ext/'Volumes/ExampleData').mkdir(parents=True)
                (ext/'Volumes/ExampleData/data.txt').write_text('Extra synthetic data')
                sources, rules=sources_and_excludes([(0,volume,{}),(1,extra,{})],{0:{'base':str(base)},1:{'base':str(ext)}},excludes)
                patterns=root/'patterns.txt';patterns.write_text('\n'.join(rules)+'\n')
                run('create','--files-cache','disabled','--compression','lz4','--exclude-from',str(patterns),f'{repo}::Test-{iteration}',*sources)
            data=run('list','--json-lines',f'{repo}::Test-2').stdout.decode().splitlines()
            paths={json.loads(x)['path'] for x in data}
            self.assertIn('Users/example/hello.txt',paths)
            self.assertIn('Volumes/ExampleData/data.txt',paths)
            self.assertFalse(any('snapshot-' in p or 'extra-' in p or '.DS_Store' in p or '/Caches' in p for p in paths))
            restored=run('extract','--stdout',f'{repo}::Test-2','Users/example/hello.txt').stdout
            self.assertEqual(restored,('Synthetic backup data\n'*1000).encode())
            # Real local supplemental archive, using only synthetic live files.
            from macborg.fallback import supplement
            from macborg.ssh import Connection
            from macborg.system import Runner
            live=root/'live/Documents'; live.mkdir(parents=True)
            file=live/'sample.txt';file.write_text('Live synthetic content')
            conf={'repository':{'url':str(repo)},'programs':{'borg':binary},
                  'fallback':{'allowed_roots':[str(live)],'max_file_bytes':1024,'max_total_bytes':2048}}
            snapshot=root/'failed-snapshot'
            error_log=root/'main-errors.log'
            error_log.write_text(json.dumps({'levelname':'WARNING','message':str(snapshot)+'/Volumes/Test/Documents/sample.txt: read: [Errno 60] Synthetic error'})+'\n')
            class LocalConnection:
                def __init__(self,stream):
                    self.c=conf;self.r=Runner(stream);self.env=env
                borg=Connection.borg
                digest=Connection.digest
            with (root/'fallback.log').open('w') as stream:
                result=supplement(LocalConnection(stream),conf,'Test-2',error_log,
                                  [(0,{'identity':'uuid','mountpoint':str(root/'live'),'archive_path':'Volumes/Test','sources':['.']},{})],
                                  {0:{'base':str(snapshot)}})
            self.assertEqual(result['state'],'verified',result)
            self.assertEqual(result['verified'],1)
            from macborg.restore import verify
            with (root/'restore.log').open('w') as stream:
                proof=verify(LocalConnection(stream),'Test-2-live',str(file).lstrip('/'),file)
            self.assertTrue(proof['verified'])
            self.assertEqual(proof['bytes'],len(b'Live synthetic content'))
            restored_live=run('extract','--stdout',str(repo)+'::Test-2-live',str(file).lstrip('/')).stdout
            self.assertEqual(restored_live,b'Live synthetic content')
            info=json.loads(run('info','--json',f'{repo}::Test-2').stdout)
            self.assertLess(info['cache']['stats']['unique_size'],info['cache']['stats']['total_size'])
