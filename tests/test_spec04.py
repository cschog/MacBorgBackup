"""Pure clocks and simulated system/launchd commands only; no real registration."""
import copy
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime,timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine/python'))
from macborg.config import load,ConfigError
from macborg.scheduler import AutomaticRun,UTC,blank,decide,instant,load_journal,note_manual_success,wall_slot
from macborg.automation import launch_agent,manage,report,LABEL
from macborg.conditions import find_lid,read_conditions
from macborg.status import atomic_json,lock
from macborg.system import CommandError,Result

ZONE=ZoneInfo('Europe/Berlin')
def local(day=2,hour=8,minute=5,month=12,year=2026):return datetime(year,month,day,hour,minute,tzinfo=ZONE).astimezone(UTC)
OPEN={'console_active':True,'portable':True,'lid_open':True}
class Clock:
    def __init__(self,value):self.value=value
    def __call__(self):return self.value

class CalendarTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='mb04-',dir='/private/tmp');self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.c=load(ROOT/'config/examples/home-only/host.json');self.c['schedule']['enabled']=True;self.c['schedule']['require_open_lid']=False
        self.c.update(state_dir=str(self.root/'state'),log_dir=str(self.root/'logs'))
        self.j=blank(self.c);self.clock=Clock(local());self.conditions=dict(OPEN)
    def decision(self,**kwargs):return decide(self.c,self.j,self.clock(),self.conditions,**kwargs)
    def context(self):
        state=self.root/'state';state.mkdir(exist_ok=True,mode=0o700)
        return AutomaticRun(self.c,state,clock=self.clock,conditions=lambda:dict(self.conditions))
    def test_before_time(self):
        self.clock.value=local(hour=7,minute=59);d=self.decision();self.assertEqual(d['code'],'before-time');self.assertEqual(instant(d['next_due_at']),local(minute=0))
    def test_at_eight(self):self.clock.value=local(minute=0);self.assertTrue(self.decision()['due'])
    def test_disabled(self):self.c['schedule']['enabled']=False;self.assertEqual(self.decision()['code'],'disabled')
    def test_paused(self):self.assertEqual(self.decision(control={'schema_version':1,'paused':True})['code'],'paused')
    def test_no_console(self):self.conditions['console_active']=False;self.assertEqual(self.decision()['code'],'no-session')
    def test_closed_lid(self):self.conditions['lid_open']=False;self.assertEqual(self.decision()['code'],'lid-closed')
    def test_unknown_lid_portable(self):self.conditions['lid_open']=None;self.assertEqual(self.decision()['code'],'lid-unknown')
    def test_unknown_device_fails_closed(self):self.conditions.update(portable=None,lid_open=None);self.assertFalse(self.decision()['due'])
    def test_desktop_without_lid(self):self.conditions.update(portable=False,lid_open=None);self.assertTrue(self.decision()['due'])
    def test_known_notebook_requires_lid_even_if_sensor_missing(self):
        self.c['schedule']['require_open_lid']=True;self.conditions.update(portable=False,lid_open=None)
        self.assertEqual(self.decision()['code'],'lid-unknown')
    def test_success_quota(self):self.j['last_success_at']=local().isoformat();self.assertEqual(self.decision()['code'],'already-successful')
    def test_previous_day_success(self):self.j['last_success_at']=local(day=1).isoformat();self.assertTrue(self.decision()['due'])
    def test_warning_requires_review(self):self.j['warning_at']=local().isoformat();self.assertEqual(self.decision()['code'],'warning-review')
    def test_warning_not_success(self):
        a=self.context();self.assertTrue(a.prepare('warning'));a.before_backup();a.finish({'mode':'run','backup_exit_code':1,'exit_code':1})
        self.assertIsNone(a.journal['last_success_at']);self.assertIsNotNone(a.journal['warning_at'])
    def test_clock_rollback(self):self.j['last_observed_at']=local(hour=10).isoformat();self.assertEqual(self.decision()['code'],'clock-backward')
    def test_clock_catches_up(self):self.j['last_observed_at']=local(hour=10).isoformat();self.clock.value=local(hour=10);self.assertTrue(self.decision()['due'])
    def test_retry_cooldown(self):self.j['last_probe_at']=local().isoformat();self.clock.value+=timedelta(minutes=14);self.assertEqual(self.decision()['code'],'cooldown')
    def test_retry_due_after_interval(self):self.j['last_probe_at']=local().isoformat();self.clock.value+=timedelta(minutes=15);self.assertTrue(self.decision()['due'])
    def test_preflight_failure_not_attempt(self):
        a=self.context();self.assertTrue(a.prepare('preflight'));a.finish({'mode':'run','backup_exit_code':2,'exit_code':2})
        self.assertEqual(a.journal['attempts'],[]);self.assertEqual(a.journal['last_decision']['code'],'preflight-deferred')
    def test_real_attempt_counted(self):
        a=self.context();a.prepare('attempt');a.before_backup();a.finish({'mode':'run','backup_exit_code':2,'exit_code':2})
        self.assertEqual(len(a.journal['attempts']),1);self.assertEqual(a.journal['attempts'][0]['result'],2)
    def test_maximum_daily_attempts(self):
        a=self.context()
        for i in range(2):
            self.assertTrue(a.prepare(str(i)));a.before_backup();a.finish({'mode':'run','backup_exit_code':2,'exit_code':2});self.clock.value+=timedelta(minutes=15)
        self.assertFalse(a.prepare('third'));self.assertEqual(a.journal['last_decision']['code'],'attempt-limit')
    def test_lid_rechecked_after_network(self):
        a=self.context();a.prepare('lid');self.conditions['lid_open']=False
        with self.assertRaises(CommandError):a.before_backup()
        self.assertEqual(a.journal['attempts'],[])
    def test_pause_rechecked_after_network(self):
        a=self.context();a.prepare('pause');atomic_json(self.root/'state/automation-control.json',{'schema_version':1,'paused':True})
        with self.assertRaises(CommandError):a.before_backup()
    def test_failed_attempt_recovers(self):
        a=self.context();a.prepare('crash');a.before_backup();self.clock.value+=timedelta(minutes=3)
        b=self.context();calls=[];b.recover(lambda:calls.append('cleanup'))
        self.assertEqual(calls,['cleanup']);self.assertTrue(b.journal['attempts'][0]['recovered']);self.assertEqual(b.journal['attempts'][0]['result'],2)
        self.assertFalse(b.prepare('new'));self.assertEqual(b.journal['last_decision']['code'],'cooldown')
    def test_pending_cleanup_precedes_pause(self):
        a=self.context();atomic_json(self.root/'state/automation-control.json',{'schema_version':1,'paused':True});calls=[]
        a.recover(lambda:calls.append('restored'));self.assertFalse(a.prepare('p'));self.assertEqual(calls,['restored'])
    def test_invalid_journal_not_reset(self):
        state=self.root/'state';state.mkdir();path=state/'scheduler.json';path.write_text('{"schema_version":99}')
        with self.assertRaises(CommandError):load_journal(path,self.c)
        self.assertEqual(json.loads(path.read_text())['schema_version'],99)
    def test_repository_identity_change(self):
        a=self.context();a.prepare('before');other=copy.deepcopy(self.c);other['repository']['url']+='-other'
        with self.assertRaises(CommandError):load_journal(a.path,other)
    def test_unknown_control_not_ignored(self):
        with self.assertRaises(CommandError):self.decision(control={'schema_version':1,'paused':False,'unknown':True})
    def test_manual_success_satisfies_day(self):
        state=self.root/'state';state.mkdir();note_manual_success(self.c,state,{'mode':'--once','backup_exit_code':0,'finished_at':local().isoformat()})
        self.j=load_journal(state/'scheduler.json',self.c);self.assertEqual(self.decision()['code'],'already-successful')
    def test_manual_warning_does_not_consume_attempt(self):
        state=self.root/'state';state.mkdir();note_manual_success(self.c,state,{'mode':'--once','backup_exit_code':1,'finished_at':local().isoformat()})
        self.assertFalse((state/'scheduler.json').exists())
    def test_success_crosses_midnight(self):
        a=self.context();a.prepare('late');a.before_backup();self.clock.value=local(day=3,hour=1)
        a.finish({'mode':'run','backup_exit_code':0,'exit_code':0});self.clock.value=local(day=3)
        self.j=a.journal;self.assertEqual(self.decision()['code'],'already-successful')
    def test_mail_warning_keeps_backup_success(self):
        a=self.context();a.prepare('mail');a.before_backup();a.finish({'mode':'run','backup_exit_code':0,'exit_code':1})
        self.assertIsNotNone(a.journal['last_success_at']);self.assertIsNone(a.journal['warning_at'])
    def test_next_day_retry_limit_resets(self):
        a=self.context()
        for i in range(2):a.prepare(str(i));a.before_backup();a.finish({'mode':'run','backup_exit_code':2,'exit_code':2});self.clock.value+=timedelta(minutes=15)
        self.clock.value=local(day=3);self.j=a.journal;self.assertTrue(self.decision()['due'])
    def test_dst_spring(self):
        self.clock.value=local(day=29,month=3,hour=8,minute=0);self.assertTrue(self.decision()['due'])
        self.assertEqual(self.clock.value.hour,6)
    def test_dst_fall_repeated_hour_no_duplicate(self):
        self.c['schedule']['hour']=2;self.c['schedule']['minute']=15
        first=datetime(2026,10,25,2,30,tzinfo=ZONE,fold=0).astimezone(UTC);second=datetime(2026,10,25,2,30,tzinfo=ZONE,fold=1).astimezone(UTC)
        self.j['last_success_at']=first.isoformat();self.clock.value=second;self.assertEqual(self.decision()['code'],'already-successful')
    def test_dst_nonexistent_slot(self):
        self.c['schedule'].update(hour=2,minute=30);slot=wall_slot(local(day=29,month=3).astimezone(ZONE).date(),self.c,ZONE)
        self.assertEqual((slot.hour,slot.minute),(3,0))
    def test_aware_clock_required(self):
        with self.assertRaises(ValueError):decide(self.c,self.j,datetime(2026,12,2,8),OPEN)
    def test_journal_timestamp_without_timezone(self):
        a=self.context();a.journal['last_probe_at']='2026-12-02T08:00:00';a.save()
        with self.assertRaises(ValueError):self.context()
    def test_completed_journal_repairs_interrupted_status_write(self):
        a=self.context();a.prepare('commit');a.before_backup()
        status={'schema_version':1,'host':self.c['host'],'run_id':'commit','mode':'run','phase':'finished','backup_exit_code':0,'exit_code':0}
        a.finish(status);atomic_json(self.root/'state/status.json',{**status,'phase':'borg','exit_code':None})
        self.context().recover(lambda:None);self.assertEqual(json.loads((self.root/'state/status.json').read_text())['phase'],'finished')
    def test_queued_mail_flush_does_not_start_backup(self):
        a=self.context();out=self.root/'state/mail-outbox';out.mkdir();(out/'test.json').write_text('{}');self.c['mail']['enabled']=True
        calls=[];a.flush_reports(lambda:calls.append('sent') or {'state':'sent'});a.flush_reports(lambda:calls.append('again') or {})
        self.assertEqual(calls,['sent']);self.assertEqual(a.journal['attempts'],[])
    def test_pause_blocks_outbox_tick(self):
        a=self.context();out=self.root/'state/mail-outbox';out.mkdir();(out/'test.json').write_text('{}');self.c['mail']['enabled']=True
        atomic_json(self.root/'state/automation-control.json',{'schema_version':1,'paused':True});calls=[];a.flush_reports(lambda:calls.append('sent'))
        self.assertEqual(calls,[])

class ConditionsTests(unittest.TestCase):
    def test_nested_lid(self):self.assertFalse(find_lid([{'IORegistryEntryChildren':[{'AppleClamshellState':True}]}]))
    def test_open_lid(self):self.assertTrue(find_lid({'AppleClamshellState':False}))
    def test_no_lid(self):self.assertIsNone(find_lid([]))
    def read(self,lid,battery,status=0):
        class Fake:
            def run(self,args,**kwargs):return Result(status,plistlib.dumps(battery if 'AppleSmartBattery' in args else lid).decode())
        config={'user':__import__('pwd').getpwuid(os.getuid()).pw_name}
        with patch('macborg.conditions.os.stat',return_value=type('S',(),{'st_uid':os.getuid()})()):return read_conditions(config,Fake())
    def test_desktop_classification(self):self.assertFalse(self.read([],[])['portable'])
    def test_portable_unknown_lid(self):value=self.read([],[{'BatteryInstalled':True}]);self.assertTrue(value['portable']);self.assertIsNone(value['lid_open'])
    def test_failed_probe_is_unknown(self):self.assertIsNone(self.read([],[],status=1)['portable'])

class AutomationIntegrationTests(unittest.TestCase):
    def case(self):
        from test_engine import EngineTests
        case=EngineTests('test_internal_only_backup');case.setUp();self.addCleanup(case.doCleanups)
        case.c['schedule']['enabled']=True;return case
    def run_auto(self,case,clock):
        from macborg.agent import execute
        from test_engine import FakeSnapshots
        import contextlib,io
        with contextlib.redirect_stdout(io.StringIO()):
            return execute(case.c,case.path,'run',case.r,snapshots_factory=FakeSnapshots,
                           automatic_factory=lambda directory:AutomaticRun(case.c,directory,clock=clock,conditions=lambda:dict(OPEN)))
    def test_one_success_no_second_archive(self):
        case=self.case();clock=Clock(local());self.assertEqual(self.run_auto(case,clock),0)
        creates=sum('create' in a for a in case.r.calls);clock.value+=timedelta(minutes=15)
        self.assertEqual(self.run_auto(case,clock),0);self.assertEqual(sum('create' in a for a in case.r.calls),creates)
    def test_preflight_offline_no_attempt(self):
        case=self.case();case.r.offline=True;clock=Clock(local());self.assertEqual(self.run_auto(case,clock),2)
        journal=load_journal(case.base/'state/scheduler.json',case.c);self.assertEqual(journal['attempts'],[])
    def test_warning_stays_warning_and_stops_day(self):
        case=self.case();case.r.code=1;clock=Clock(local());self.assertEqual(self.run_auto(case,clock),1)
        creates=sum('create' in a for a in case.r.calls);clock.value+=timedelta(minutes=15)
        self.assertEqual(self.run_auto(case,clock),0);self.assertEqual(sum('create' in a for a in case.r.calls),creates)
    def test_disabled_never_connects(self):
        case=self.case();case.c['schedule']['enabled']=False;self.assertEqual(self.run_auto(case,Clock(local())),0);self.assertFalse(case.r.calls)
    def test_paused_never_connects(self):
        case=self.case();state=case.base/'state';state.mkdir(mode=0o700);atomic_json(state/'automation-control.json',{'schema_version':1,'paused':True})
        self.assertEqual(self.run_auto(case,Clock(local())),0);self.assertFalse(case.r.calls)
    def test_parallel_auto_uses_engine_lock(self):
        case=self.case();state=case.base/'state';state.mkdir(mode=0o700)
        with lock(state):
            with self.assertRaises(CommandError):self.run_auto(case,Clock(local()))
    def test_mail_queue_warning_no_automatic_duplicate(self):
        case=self.case();case.c['mail']['enabled']=True;clock=Clock(local())
        with patch('macborg.agent.submit_mail',return_value={'state':'queued','pending':1}):self.assertEqual(self.run_auto(case,clock),1)
        journal=load_journal(case.base/'state/scheduler.json',case.c);self.assertIsNotNone(journal['last_success_at'])

class ManagementTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='mb04-manage-',dir='/private/tmp');self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.c=load(ROOT/'config/examples/home-only/host.json')
        self.c.update(user=__import__('pwd').getpwuid(os.getuid()).pw_name,home=str(Path.home()),state_dir=str(self.root/'state'),log_dir=str(self.root/'logs'))
        self.c['schedule']['enabled']=True;self.calls=[];self.profile=self.root/'host.json';self.profile.write_text('{}')
    def command(self,args):self.calls.append(args);return 0
    def manage(self,action,**kw):
        with patch('macborg.automation.load',return_value=self.c),patch('macborg.wake_schedule.configure'):return manage(self.profile,action,runner=self.command,readiness={'can_backup':True},home=self.root/'home',**kw)
    def agent_path(self):return self.root/'home/Library/LaunchAgents'/f'{LABEL}.plist'
    def test_wake_enable_failure_keeps_control_paused(self):
        self.manage('pause')
        with patch('macborg.automation.load',return_value=self.c),patch('macborg.wake_schedule.configure',side_effect=CommandError('foreign wake plan')):
            with self.assertRaises(CommandError):manage(self.profile,'resume',readiness={'can_backup':True})
        self.assertTrue(json.loads((self.root/'state/automation-control.json').read_text())['paused'])
    def test_wake_disable_failure_still_pauses_backups(self):
        with patch('macborg.automation.load',return_value=self.c),patch('macborg.wake_schedule.configure',side_effect=CommandError('foreign wake plan')):
            with self.assertRaises(CommandError):manage(self.profile,'pause',readiness={'can_backup':True})
        self.assertTrue(json.loads((self.root/'state/automation-control.json').read_text())['paused'])
    def test_definition_user_only(self):
        p=launch_agent(self.c);self.assertEqual(p['ProgramArguments'][-1],'/Library/Application Support/MacBorgBackup/engine/python/macborg-wake-dispatch.py');self.assertNotIn('UserName',p);self.assertEqual(p['StartInterval'],900);self.assertTrue(p['RunAtLoad'])
    def test_register_own_label_only(self):
        self.assertEqual(self.manage('register')['state'],'registered');self.assertTrue(self.agent_path().is_file());self.assertEqual(self.calls[0][1],'bootstrap')
    def test_idempotent_register_no_forced_restart(self):
        self.manage('register');self.manage('register');self.assertFalse(any('-k' in a for a in self.calls))
    def test_existing_agent_start_failure_is_reported(self):
        self.manage('register');self.command=lambda args:2 if 'kickstart' in args else 0
        with self.assertRaises(CommandError):self.manage('register')
        self.assertTrue(self.agent_path().is_file())
    def test_pause_does_not_take_engine_lock(self):
        self.manage('pause')
        with lock(self.root/'state'):self.assertEqual(self.manage('pause')['state'],'paused')
        self.assertEqual(self.calls,[])
    def test_unregister_only_own_file(self):
        self.manage('register');other=self.agent_path().parent/'existing-product.plist';other.write_text('leave alone')
        self.assertEqual(self.manage('unregister')['state'],'unregistered');self.assertTrue(other.is_file())
    def test_unknown_agent_not_overwritten(self):
        path=self.agent_path();path.parent.mkdir(parents=True);path.write_bytes(plistlib.dumps({'Label':'other'}))
        with self.assertRaises(CommandError):self.manage('register')
        self.assertEqual(self.calls,[])
    def test_symlink_not_overwritten(self):
        path=self.agent_path();path.parent.mkdir(parents=True);path.symlink_to(self.profile)
        with self.assertRaises(CommandError):self.manage('register')
    def test_bootstrap_failure_removes_new_definition(self):
        self.command=lambda args:2
        with self.assertRaises(CommandError):self.manage('register')
        self.assertFalse(self.agent_path().exists())
    def test_unregister_refuses_active_backup(self):
        self.manage('register')
        with lock(self.root/'state'):
            with self.assertRaises(CommandError):self.manage('unregister')
    def test_disabled_registration_refused(self):
        self.c['schedule']['enabled']=False
        with self.assertRaises(CommandError):self.manage('register')
        self.assertFalse(self.agent_path().exists())
    def test_no_real_management_from_project(self):
        p=subprocess.run([sys.executable,str(ROOT/'engine/python/macborg-schedule.py'),'--config',str(ROOT/'config/examples/home-only/host.json'),'--action','register'],capture_output=True)
        self.assertNotEqual(p.returncode,0)
    def test_offline_scenarios_do_not_write_state(self):
        for scenario,code in [('due','due'),('before-time','before-time'),('closed','lid-closed'),('successful','already-successful'),('paused','paused')]:
            value=report(ROOT/'config/examples/home-only/host.json',now=local(),scenario=scenario,deployment={'reasons':[]})
            self.assertEqual(value['decision']['code'],code);self.assertTrue(value['simulation']);self.assertFalse(value['can_manage'])
    def test_naive_plan_clock_rejected(self):
        with self.assertRaises(ValueError):report(ROOT/'config/examples/home-only/host.json',now=datetime(2026,12,2,8),scenario='due',deployment={})
    def test_corrupt_state_visible_in_read_only_plan(self):
        state=self.root/'state';state.mkdir();(state/'scheduler.json').write_text('{"schema_version":99}')
        with patch('macborg.automation.load',return_value=self.c):
            value=report(self.profile,now=local(),deployment={'can_backup':True,'reasons':[]})
        self.assertEqual(value['decision']['code'],'state-error');self.assertFalse(value['can_manage'])
    def test_background_error_visible_without_state_reset(self):
        state=self.root/'state';state.mkdir();error=state/'scheduler-error.json'
        error.write_text(json.dumps({'schema_version':1,'at':local().isoformat(),'error':'Synthetic registry error'}))
        with patch('macborg.automation.load',return_value=self.c):value=report(self.profile,now=local(),deployment={'reasons':[]})
        self.assertEqual(value['last_error'],'Synthetic registry error');self.assertTrue(error.is_file())
    def test_invalid_timezone_rejected(self):
        data=json.loads((ROOT/'config/examples/home-only/host.json').read_text());data['schedule']['timezone']='Unknown/Nowhere'
        self.profile.write_text(json.dumps(data))
        with self.assertRaises(ConfigError):load(self.profile)

if __name__=='__main__':unittest.main()
