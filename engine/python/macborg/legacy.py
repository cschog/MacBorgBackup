"""Read-only exclusion of configured legacy backup services. No implicit migration."""
import os
import re
from pathlib import Path
from .system import CommandError

def domain(service):
    return 'system' if service['domain']=='system' else 'gui/'+str(os.getuid())

def inventory(config, runner):
    result=[]
    for service in config.get('legacy',{}).get('services',[]):
        target=domain(service)+'/'+service['label']
        state=runner.run(['/bin/launchctl','print',target])
        if state.returncode and 'Could not find service' not in state.stderr:
            raise CommandError('Legacy-Dienstzustand nicht lesbar: '+target)
        disabled=runner.run(['/bin/launchctl','print-disabled',domain(service)])
        if disabled.returncode:raise CommandError('Legacy-Deaktivierungszustand nicht lesbar: '+target)
        match=re.search(r'"'+re.escape(service['label'])+r'"\s*=>\s*(disabled|enabled|true|false)',disabled.stdout)
        result.append({'target':target,'domain':service['domain'],'label':service['label'],
                       'loaded':state.returncode==0,'disabled':bool(match and match[1] in ('disabled','true')),
                       'running':bool(re.search(r'^\s*(?:pid\s*=\s*[1-9]|state\s*=\s*running)',state.stdout,re.M))})
    locks=[p for p in config.get('legacy',{}).get('lock_paths',[]) if Path(p).exists() or Path(p).is_symlink()]
    return {'services':result,'locks':locks,'quiet':not locks and all(not x['loaded'] and x['disabled'] for x in result)}

def ensure_quiet(config,runner):
    report=inventory(config,runner)
    if not report['quiet']:raise CommandError('Bisherige Backup-Automatik noch aktiv oder Sperre vorhanden. Inbetriebnahme durchführen; laufende Sicherungen niemals abbrechen.')
    return report
