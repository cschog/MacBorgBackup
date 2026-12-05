"""Bounded read-only restoration to a hash stream; never extract to a filesystem."""
import argparse
import json
import os
import pwd
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path,PurePosixPath
from .deployment import require_runtime,sha256
from .fallback import checksum
from .legacy import ensure_quiet
from .config import load
from .ssh import Connection
from .status import private_directory,lock,atomic_json,now
from .system import CommandError,Runner

LIMIT=16*1024*1024

def verify(connection,archive,member,reference):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,200}',archive):raise ValueError('Invalid archive name')
    if not member or len(member)>4096 or member.startswith('/') or str(PurePosixPath(member))!=member or '..' in PurePosixPath(member).parts or any(ord(c)<32 or ord(c)==127 for c in member) or ':' in member:
        raise ValueError('Canonical archive member required')
    reference=Path(reference)
    expected,size,identity=checksum(reference,LIMIT)
    metadata=connection.r.capture_stdout([connection.c['programs']['borg'],'list','--json-lines',connection.c['repository']['url']+'::'+archive,'pf:'+member],env=connection.env)
    entries=[json.loads(line) for line in metadata.splitlines() if line.strip()]
    if len(entries)!=1 or entries[0].get('path')!=member or entries[0].get('type')!='-' or entries[0].get('size')!=size:
        raise CommandError('Restore requires exactly one matching regular file of the expected size')
    actual,total=connection.digest(archive,member,size)
    after=checksum(reference,LIMIT)
    if after!=(expected,size,identity):raise CommandError('Reference changed during restore verification')
    if actual!=expected or total!=size:raise CommandError('Restore SHA256 mismatch')
    return {'schema_version':1,'verified':True,'archive':archive,'member':member,'reference':str(reference),
            'sha256':actual,'bytes':size,'checked_at':now(),'method':'borg extract --stdout; SHA256; no filesystem extraction'}

def execute(config,config_path,archive,member,reference):
    release=require_runtime(config_path,'--check')
    state=private_directory(config['state_dir']);logs=private_directory(config['log_dir'])
    runner=Runner()
    with lock(state) as fd:
        current=require_runtime(config_path,'--check')
        if current['release_id']!=release['release_id'] or current['config_digest']!=release['config_digest']:raise CommandError('Installation changed')
        runner.lock_fd=fd;ensure_quiet(config,runner)
        with open(logs/'restore-check.log','a') as log,tempfile.TemporaryDirectory(prefix='restore-',dir=state) as work:
            runner.log=log
            connection=Connection(config,runner,Path(work)/'s')
            try:
                connection.open()
                if archive is None:
                    text=runner.capture_stdout([config['programs']['borg'],'list','--json','--last','1',config['repository']['url']],env=connection.env)
                    archives=json.loads(text)['archives']
                    if len(archives)!=1:raise CommandError('No existing archive available')
                    archive=archives[0]['name']
                result=verify(connection,archive,member,reference)
                result.update(host=config['host'],release_id=release['release_id'],config_digest=release['config_digest'])
            finally:connection.close()
        atomic_json(state/'restore-check.json',result)
        return result

def main(argv=None):
    parser=argparse.ArgumentParser(description='Read-only SHA256 restoration check')
    parser.add_argument('--config',type=Path,default=Path('/Library/Application Support/MacBorgBackup/config/host.json'))
    parser.add_argument('--archive');parser.add_argument('--member');parser.add_argument('--reference',type=Path)
    args=parser.parse_args(argv)
    try:
        config=load(args.config)
        if os.getuid()==0 or pwd.getpwuid(os.getuid()).pw_name!=config['user'] or str(Path.home())!=config['home']:raise CommandError('Configured standard user required')
        values=config.get('commissioning',{})
        member=args.member or values.get('restore_member');reference=args.reference or values.get('restore_reference')
        if not member or not reference:raise CommandError('Archive member and reference file required')
        signal.signal(signal.SIGTERM,lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
        print(json.dumps(execute(config,args.config,args.archive,member,reference),ensure_ascii=False));return 0
    except (OSError,ValueError,KeyError,CommandError,subprocess.SubprocessError) as exc:print(str(exc),file=sys.stderr);return 2
    except KeyboardInterrupt:return 130
