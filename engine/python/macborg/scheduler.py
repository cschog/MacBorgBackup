"""Calendar decisions and durable daily journal. Caller holds the engine flock."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from .status import atomic_json
from .system import CommandError
from .volumes import Deferred

UTC = timezone.utc
TRIGGERS = ('interval', 'calendar', 'wake', 'lid-open', 'login', 'resume', 'reviewed', 'manual-check')

def stamp(now): return now.astimezone(UTC).isoformat()
def instant(text):
    if not isinstance(text,str):raise CommandError('Invalid scheduler timestamp type')
    value = datetime.fromisoformat(text)
    if value.tzinfo is None: raise ValueError('Scheduler timestamp must include timezone')
    return value.astimezone(UTC)

def identity(config):
    return hashlib.sha256(json.dumps([config['host'], config['repository']['url'], config['repository']['id']]).encode()).hexdigest()

def blank(config):
    return {'schema_version': 1, 'identity': identity(config), 'attempts': [], 'last_success_at': None,
            'last_success_mode': None, 'warning_at': None, 'last_probe_at': None, 'last_observed_at': None,
            'active_run': None, 'last_decision': None, 'last_recovery': None}

def load_journal(path, config):
    if not Path(path).exists(): return blank(config)
    if Path(path).is_symlink(): raise CommandError('Scheduler journal must not be a symlink')
    data = json.loads(Path(path).read_text())
    if type(data) is not dict or set(data) != set(blank(config)) or data.get('schema_version') != 1 or data.get('identity') != identity(config):
        raise CommandError('Scheduler journal schema/identity mismatch; manual review required')
    for key in ('last_success_at', 'warning_at', 'last_probe_at', 'last_observed_at'):
        if data[key] is not None: instant(data[key])
    if not isinstance(data['attempts'], list): raise CommandError('Invalid scheduler attempt list')
    for item in data['attempts']:
        if not isinstance(item,dict) or set(item) != {'run_id','started_at','finished_at','result','recovered'}: raise CommandError('Invalid scheduler attempt record')
        instant(item['started_at'])
        if item['finished_at'] is not None: instant(item['finished_at'])
        if item['result'] is not None and type(item['result']) is not int: raise CommandError('Invalid scheduler result')
    active = data['active_run']
    if active is not None:
        if not isinstance(active,dict) or set(active) != {'run_id','stage','started_at'} or active['stage'] not in ('preflight','backup'):
            raise CommandError('Invalid scheduler active run')
        instant(active['started_at'])
    if data['last_decision'] is not None and not isinstance(data['last_decision'],dict):raise CommandError('Invalid scheduler decision')
    return data

def paused(control):
    if control is None: return False
    if type(control) is not dict or set(control) != {'schema_version','paused'} or type(control['paused']) is not bool or control['schema_version'] != 1:
        raise CommandError('Invalid automation control; refusing automatic backup')
    return control['paused']

def read_control(directory):
    path = Path(directory) / 'automation-control.json'
    if not path.exists(): return None
    if path.is_symlink(): raise CommandError('Automation control symlink rejected')
    value = json.loads(path.read_text()); paused(value); return value

def wall_slot(day, config, zone):
    schedule = config['schedule']
    value = datetime(day.year,day.month,day.day,schedule['hour'],schedule['minute'],tzinfo=zone)
    # Nonexistent local times move to the first real minute after the DST gap.
    for _ in range(181):
        if value == value.astimezone(UTC).astimezone(zone): return value
        value += timedelta(minutes=1)
    raise CommandError('Cannot resolve local scheduled time')

def decide(config, journal, now, conditions, control=None, *, ignore_cooldown=False):
    if now.tzinfo is None: raise ValueError('Aware scheduler clock required')
    schedule=config['schedule']; zone=ZoneInfo(schedule.get('timezone','Europe/Berlin'))
    now=now.astimezone(UTC); local=now.astimezone(zone); day=local.date()
    slot=wall_slot(day,config,zone)
    attempts=[a for a in journal['attempts'] if instant(a['started_at']).astimezone(zone).date()==day]
    result={'schema_version':1,'due':False,'reason':'','code':'','checked_at':stamp(now),
            'timezone':str(zone),'local_date':day.isoformat(),'attempts_today':len(attempts),
            'next_due_at':stamp(slot if now < slot.astimezone(UTC) else now),
            'last_success_at':journal['last_success_at']}
    def no(code,reason,next_at=None):
        result.update(code=code,reason=reason)
        if next_at is not None: result['next_due_at']=stamp(next_at)
        return result
    if not schedule['enabled']:
        result['next_due_at']=None
        return no('disabled','Automatik ist im geschützten Profil deaktiviert.')
    if paused(control):
        result['next_due_at']=None
        return no('paused','Automatik ist pausiert; ein laufendes Backup wird nicht abgebrochen.')
    observed=journal['last_observed_at']
    if observed and now < instant(observed): return no('clock-backward','Systemzeit wurde zurückgestellt; keine erneute Tagesfreigabe.',instant(observed))
    if journal['last_success_at'] and instant(journal['last_success_at']).astimezone(zone).date()==day:
        return no('already-successful','Heute wurde bereits erfolgreich gesichert.',wall_slot(day+timedelta(days=1),config,zone))
    if journal['warning_at'] and instant(journal['warning_at']).astimezone(zone).date()==day:
        return no('warning-review','Der automatische Lauf endete mit Warnung; heute keine automatische Wiederholung.',wall_slot(day+timedelta(days=1),config,zone))
    if now < slot.astimezone(UTC): return no('before-time','Der tägliche Startzeitpunkt ist noch nicht erreicht.',slot)
    if conditions.get('console_active') is not True: return no('no-session','Der konfigurierte Benutzer ist nicht an der Konsole angemeldet.',now+timedelta(seconds=schedule['check_interval_seconds']))
    portable=conditions.get('portable')
    if (schedule.get('require_open_lid',False) or portable is not False) and conditions.get('lid_open') is not True:
        return no('lid-closed' if conditions.get('lid_open') is False else 'lid-unknown','MacBook geschlossen oder Deckelstatus unbekannt.',now+timedelta(seconds=schedule['check_interval_seconds']))
    if len(attempts) >= config['retry']['max_daily_attempts']: return no('attempt-limit','Maximale automatische Tagesversuche erreicht.',wall_slot(day+timedelta(days=1),config,zone))
    if not ignore_cooldown:
        waits=[]
        if journal['last_probe_at']: waits.append(instant(journal['last_probe_at'])+timedelta(seconds=schedule['check_interval_seconds']))
        finished=[instant(a['finished_at']) for a in attempts if a['finished_at']]
        if finished: waits.append(max(finished)+timedelta(seconds=config['retry']['interval_seconds']))
        if waits and now < max(waits): return no('cooldown','Nächste Prüfung nach dem Wiederholungsabstand.',max(waits))
    result.update(due=True,code='due',reason='Automatisches Backup ist fällig.',next_due_at=stamp(now))
    return result

class AutomaticRun:
    def __init__(self,config,state_dir,*,clock=None,conditions=None,trigger='interval'):
        if trigger not in TRIGGERS: raise CommandError('Unknown scheduler trigger')
        self.config=config; self.directory=Path(state_dir); self.path=self.directory/'scheduler.json'
        self.clock=clock or (lambda:datetime.now(UTC));self.conditions=conditions;self.trigger=trigger
        self.journal=load_journal(self.path,config);self.run_id=None;self.attempted=False

    def save(self): atomic_json(self.path,self.journal)

    def recover(self,callback):
        active=self.journal['active_run']
        callback()  # Cleanup is legitimate even when new backups are paused/not yet due.
        status_path=self.directory/'status.json'
        status=None
        if status_path.is_file() and not status_path.is_symlink():
            value=json.loads(status_path.read_text())
            if value.get('schema_version')==1 and value.get('host')==self.config['host']:status=value
        if active is None:
            saved=(self.journal['last_decision'] or {}).get('status')
            if saved and status and saved['run_id']==status.get('run_id') and status.get('phase')!='finished':
                atomic_json(status_path,saved)
            elif status and status.get('phase')!='finished':
                status.update(phase='finished',exit_code=2,backup_exit_code=2,finished_at=stamp(self.clock()),error='Unterbrochener Lauf; Ergebnis nicht bestätigt. Wiederanlauf bereinigt.')
                atomic_json(status_path,status)
            return
        now=self.clock()
        for item in self.journal['attempts']:
            if item['run_id']==active['run_id'] and item['finished_at'] is None:
                item.update(finished_at=stamp(now),result=2,recovered=True)
        self.journal['active_run']=None
        self.journal['last_recovery']={'at':stamp(now),'run_id':active['run_id'],'result':'interrupted-run-reviewed'}
        if status and status.get('phase')!='finished':
            status.update(phase='finished',exit_code=2,backup_exit_code=2,finished_at=stamp(now),error='Unterbrochener Lauf; Ergebnis nicht bestätigt. Wiederanlauf bereinigt.')
            atomic_json(status_path,status)
        self.save()

    def flush_reports(self,callback):
        if not self.config['mail']['enabled'] or not self.config['schedule']['enabled'] or paused(read_control(self.directory)):return
        if not any((self.directory/'mail-outbox').glob('*.json')):return
        conditions=self.conditions()
        if conditions.get('console_active') is not True or ((self.config['schedule'].get('require_open_lid',False) or conditions.get('portable') is not False) and conditions.get('lid_open') is not True):return
        now=self.clock();path=self.directory/'scheduler-mail.json'
        if path.exists():
            previous=json.loads(path.read_text())
            if previous.get('schema_version')!=1:raise CommandError('Unknown scheduler mail state')
            if now < instant(previous['attempted_at'])+timedelta(seconds=self.config['schedule']['check_interval_seconds']):return
        atomic_json(path,{'schema_version':1,'attempted_at':stamp(now),'state':'pending'})
        try: result=callback()
        except Exception as exc:result={'state':'error','error':str(exc)}
        atomic_json(path,{'schema_version':1,'attempted_at':stamp(now),**result})

    def prepare(self,run_id):
        now=self.clock(); self.run_id=run_id
        decision=decide(self.config,self.journal,now,self.conditions(),read_control(self.directory))
        self.journal['last_decision']={**decision,'trigger':self.trigger}
        observed=self.journal['last_observed_at']
        if not observed or now >= instant(observed):self.journal['last_observed_at']=stamp(now)
        if decision['due']:
            self.journal['last_probe_at']=stamp(now)
            self.journal['active_run']={'run_id':run_id,'stage':'preflight','started_at':stamp(now)}
        self.save()
        return decision['due']

    def before_backup(self):
        # Re-read pause, lid and clock after network preflight, before Docker/snapshots.
        now=self.clock()
        decision=decide(self.config,self.journal,now,self.conditions(),read_control(self.directory),ignore_cooldown=True)
        if not decision['due']:raise Deferred(decision['reason'])
        self.attempted=True
        self.journal['attempts'].append({'run_id':self.run_id,'started_at':stamp(now),'finished_at':None,'result':None,'recovered':False})
        self.journal['active_run']['stage']='backup';self.save()

    def finish(self,status):
        now=self.clock(); result=status['backup_exit_code']
        for item in self.journal['attempts']:
            if item['run_id']==self.run_id:item.update(finished_at=stamp(now),result=result)
        if self.attempted and result==0:
            self.journal['last_success_at']=stamp(now);self.journal['last_success_mode']='run'
        elif self.attempted and result==1:self.journal['warning_at']=stamp(now)
        self.journal['active_run']=None
        self.journal['last_decision']={'schema_version':1,'due':False,'code':'finished' if self.attempted else 'preflight-deferred',
                                       'reason':(status.get('error') or ('Automatischer Lauf beendet.' if self.attempted else 'Vorprüfung zurückgestellt; kein Tagesversuch verbraucht.')),
                                       'checked_at':stamp(now),'trigger':self.trigger,'exit_code':status['exit_code'],'status':dict(status)}
        if not self.journal['last_observed_at'] or now >= instant(self.journal['last_observed_at']):self.journal['last_observed_at']=stamp(now)
        # Keep a rolling journal while preserving the success/warning/high-water timestamps.
        self.journal['attempts']=[a for a in self.journal['attempts'] if now-instant(a['started_at']) < timedelta(days=32)]
        self.save()

def note_manual_success(config,state_dir,status):
    if status['mode']!='--once' or status.get('backup_exit_code')!=0:return
    path=Path(state_dir)/'scheduler.json';journal=load_journal(path,config)
    journal['last_success_at']=status['finished_at'];journal['last_success_mode']='--once'
    if not journal['last_observed_at'] or instant(status['finished_at']) >= instant(journal['last_observed_at']):journal['last_observed_at']=status['finished_at']
    atomic_json(path,journal)
