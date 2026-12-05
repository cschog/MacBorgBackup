"""Read-only presentation of the original shell agent's daily marker files."""
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

def decision(config, now, control=None):
    local=now.astimezone(ZoneInfo(config['schedule']['timezone']))
    today=local.date().isoformat();directory=Path(config['state_dir'])/'original-agent'
    def marked(name):
        path=directory/name
        return path.is_file() and path.read_text().strip()==today
    attempted=marked('last-attempt-date');retried=marked('retry-date')
    slot=local.replace(hour=config['schedule']['hour'],minute=config['schedule']['minute'],second=0,microsecond=0)
    code='due';reason='Original-Shell-Agent prüft Anmeldung, Volume, Schlüsselbund und Repository.'
    due=True;next_time=max(slot,local)
    if not config['schedule']['enabled']:code='disabled';reason='Automatik im Profil deaktiviert.';due=False;next_time=None
    elif control and control['paused']:code='paused';reason='Automatik pausiert.';due=False;next_time=None
    elif attempted:code='attempted';reason='Heute bereits versucht; Original-Tageslimit erreicht.';due=False;next_time=slot+timedelta(days=1)
    elif local<slot:code='before-time';reason='Vor konfigurierter Startzeit.';due=False;next_time=slot
    elif retried:reason='Einmaliger Wiederholungsversuch nach schwerem Fehler steht an.'
    return dict(schema_version=1,due=due,code=code,reason=reason,checked_at=now.isoformat(),
                next_due_at=next_time.isoformat() if next_time else None,attempts_today=(2 if retried else 1) if attempted else int(retried))
