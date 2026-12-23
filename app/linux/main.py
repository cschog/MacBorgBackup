#!/usr/bin/env python3
"""Native GTK preview for the Linux port of the user's MacBorgBackup app."""
import json
from pathlib import Path
import sys
import threading
from datetime import datetime, timezone

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GLib, Gtk, Pango

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'engine/python'))
from macborg.linux_live import default_state, readiness, run_local_test
from macborg.linux_paths import LINUX_VERSION, INSTALLED
from macborg.linux_inventory import collect
from macborg.linux_remote import DEFAULT_PROFILE, load_profile, run_remote, dry_run_ready
from macborg.linux_progress import read_progress, archive_metrics, duration, headline, progress_display
from macborg.linux_diagnostics import scan_log, diagnostic_messages
from macborg.linux_automation import authorization, decision, engine_busy, read_private_json, JOURNAL
from macborg.linux_secret import available as secret_available, read as read_secret, save as save_secret, remove as remove_secret

CSS = b'''
window { background: #f5f6f2; color: #23373a; font-family: sans-serif; font-size: 13px; }
.sidebar { background: #eaf0eb; padding: 26px 18px; }
.brand { color: #213c3d; font-weight: bold; font-size: 24px; }
.kicker { color: #647773; font-weight: bold; font-size: 11px; }
.page { padding: 28px 32px; }
.heading { color: #203639; font-size: 28px; font-weight: bold; }
.subheading { color: #203639; font-size: 17px; font-weight: bold; }
.muted { color: #687571; }
.card { background: #ffffff; padding: 20px; border-radius: 12px; border: 1px solid #e6ebe6; }
.nav { background: transparent; border: none; box-shadow: none; color: #516762; padding: 12px; font-weight: bold; }
.nav.selected { background: #d7e5df; color: #176f65; }
.primary { background: #196e65; color: white; border-radius: 8px; border: none; text-shadow: none; box-shadow: none; padding: 11px 16px; }
.primary:disabled { background: #c9d4cd; color: #546962; }
.good { color: #176e63; font-weight: bold; }
.warning { color: #9c621a; font-weight: bold; }
.error { color: #a93535; font-weight: bold; }
progressbar.good progress { background-color: #196e65; background-image: none; }
progressbar.warning progress { background-color: #c0882a; background-image: none; }
progressbar.error progress { background-color: #a93535; background-image: none; }
'''


def label(text, style=None, wrap=False):
    widget = Gtk.Label(label=text, xalign=0)
    if style:
        widget.get_style_context().add_class(style)
    widget.set_line_wrap(wrap)
    if wrap:
        widget.set_max_width_chars(65)
    return widget


def column(spacing=10, style=None):
    widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    if style:
        widget.get_style_context().add_class(style)
    return widget


def pack(parent, child, expand=False):
    parent.pack_start(child, expand, expand, 0)
    return child


class BackupProgressWindow(Gtk.Window):
    """A read-only, non-modal view. Hiding this window never touches the worker."""
    def __init__(self, parent):
        super().__init__(title='MacBorgBackup – Backup-Fortschritt', transient_for=parent)
        self.set_default_size(660, 680)
        self.set_destroy_with_parent(True)
        self.connect('delete-event', lambda *_: self.hide_on_delete())
        self.metrics = {}
        self.run_id = None
        self.diagnostic_report = None
        page = column(15, 'page')
        self.add(page)
        self.heading = pack(page, label('Manuelles Backup · Frodo', 'heading'))
        pack(page, label('Ziel: Legolas · Live-Sicherung', 'muted'))
        self.phase = pack(page, label('Backup vorbereiten', 'subheading', True))
        self.bar = pack(page, Gtk.ProgressBar(show_text=True))
        self.elapsed = pack(page, label('Laufzeit: –', 'muted'))
        card = pack(page, column(12, 'card'))
        grid = Gtk.Grid(column_spacing=28, row_spacing=12, column_homogeneous=True)
        pack(card, grid)
        self.values = {}
        for index, (key, title) in enumerate((
            ('original', 'Originaldaten'), ('compressed', 'Komprimiert'),
            ('deduplicated', 'Dedupliziert'), ('files', 'Dateien')
        )):
            cell = column(4)
            pack(cell, label(title, 'muted'))
            self.values[key] = pack(cell, label('–', 'subheading'))
            grid.attach(cell, index % 2, index // 2, 1, 1)
        self.archive = pack(page, label('', 'muted', True))
        self.path = pack(page, label('', 'muted', True))
        self.path.set_ellipsize(Pango.EllipsizeMode.END)
        self.path.set_max_width_chars(65)
        self.path.set_no_show_all(True)
        self.detail = Gtk.TextView(editable=False, cursor_visible=False,
                                   wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self.detail.set_left_margin(8)
        self.detail.set_right_margin(8)
        self.detail.set_top_margin(8)
        self.detail.set_bottom_margin(8)
        self.detail_text = ''
        self.detail_scroll = Gtk.ScrolledWindow()
        self.detail_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.detail_scroll.set_min_content_height(150)
        self.detail_scroll.set_no_show_all(True)
        self.detail_scroll.add(self.detail)
        self.detail.show()
        pack(page, self.detail_scroll, True)
        pack(page, label('Das Fenster kann geschlossen werden. Ein laufendes Backup wird dabei nicht unterbrochen.', 'muted', True))
        close = pack(page, Gtk.Button(label='Fenster schließen'))
        close.connect('clicked', lambda *_: self.hide())

    def update_status(self, state, status, active=False, failure=''):
        run_id = status.get('run_id')
        if run_id != self.run_id:
            self.metrics = {}
            self.diagnostic_report = None
            self.run_id = run_id
        if status.get('phase') == 'borg' and active:
            self.metrics.update(read_progress(state, status))
        self.metrics.update(archive_metrics(status))
        self.heading.set_text(('Automatisches' if status.get('automatic') else 'Manuelles')+' Backup · Frodo')
        title, style = headline(status, active, failure)
        Window.decorate(self.phase, title, style)
        for key, widget in self.values.items():
            widget.set_text(self.metrics.get(key, '–'))
        self.elapsed.set_text('Laufzeit: ' + (duration(status) if active or status.get('finished_at') else '–'))
        archive = status.get('archive') or status.get('planned_archive')
        self.archive.set_text('Archiv: ' + (archive or 'noch nicht vergeben'))
        path = self.metrics.get('path', '') if active and status.get('phase') == 'borg' else ''
        self.path.set_text('Aktuell: ' + path if path else '')
        self.path.set_tooltip_text(path or None)
        self.path.set_visible(bool(path))
        messages = []
        if status.get('restore_verified'):
            messages.append('SHA256-Wiederherstellungsstichprobe bestätigt.')
        onedrive = status.get('onedrive_backup', {})
        if onedrive.get('service_resumed'):
            messages.append('OneDrive-Benutzerdienst nach der Datenbankkopie wieder aktiv.')
        if onedrive.get('archive_verified'):
            messages.append('OneDrive: konsistente SQLite-Kopie und SHA256-Archivvergleich bestätigt.')
        elif onedrive.get('sqlite_verified'):
            messages.append('OneDrive: SQLite-Kopie geprüft; Archivvergleich noch nicht bestätigt.')
        if failure or status.get('error'):
            messages.append(failure or str(status['error']))
        messages.extend(str(w) for w in status.get('warnings', []))
        if status.get('phase') == 'finished' and status.get('exit_code') != 0:
            report = status.get('linux_diagnostics')
            if report is None:  # Older completed runs: read once, do not rewrite history.
                if self.diagnostic_report is None:
                    self.diagnostic_report = scan_log(state, status)
                report = self.diagnostic_report
            messages.extend(diagnostic_messages(report, status.get('borg_exit_code')))
        detail = '\n'.join(messages)
        if detail != self.detail_text:
            self.detail.get_buffer().set_text(detail)
            self.detail_text = detail
            self.detail_scroll.get_vadjustment().set_value(0)
        self.detail_scroll.set_visible(bool(detail))
        fraction, bar_text, bar_style = progress_display(status, active, failure)
        context = self.bar.get_style_context()
        for tag in ('good', 'warning', 'error', 'muted'):
            context.remove_class(tag)
        context.add_class(bar_style)
        self.bar.set_text(bar_text)
        if fraction is None:
            self.bar.pulse()
        else:
            self.bar.set_fraction(fraction)


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title='MacBorgBackup – Frodo')
        self.set_default_size(1120, 760)
        self.set_icon_name('macborgbackup' if INSTALLED else 'drive-harddisk')
        self.set_size_request(760, 500)
        self.state = default_state()
        self.running = False
        self.failure = ''
        self.inventory_running = False
        self.inventory_failure = ''
        self.remote_running = False
        self.engine_locked = False
        self.external_backup = False
        self.remote_failure = ''
        self.previous_remote_run = None
        self.remote_mode = None
        self.backup_started_at = None
        self.backup_failure = ''
        self.progress_window = None
        self.progress_status = {}
        self.last_log = None
        self.previous_run = None
        self.nav = []

        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.add(root)
        sidebar = column(13, 'sidebar')
        sidebar.set_size_request(220, -1)
        pack(root, sidebar)
        brand_row = Gtk.Box(spacing=9)
        icon = Gtk.Image.new_from_icon_name('drive-harddisk-symbolic', Gtk.IconSize.DIALOG)
        pack(brand_row, icon)
        pack(brand_row, label('MacBorg', 'brand'))
        pack(sidebar, brand_row)
        pack(sidebar, label('BACKUP', 'kicker'))
        pack(sidebar, Gtk.Separator())
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE,
                               transition_duration=180)
        pack(root, self.stack, True)
        for name, title in [('overview', 'Übersicht'), ('setup', 'Einrichtung'), ('remote', 'Legolas'), ('automatic', 'Automatik'), ('logs', 'Protokolle')]:
            button = Gtk.Button(label=title)
            button.get_style_context().add_class('nav')
            button.connect('clicked', self.navigate, name)
            pack(sidebar, button)
            self.nav.append((name, button))
        sidebar.pack_end(label('Linux Mint · Frodo\nVersion '+LINUX_VERSION+('' if INSTALLED else ' · Vorschau'), 'muted', True), False, False, 0)

        overview = self.page('Übersicht', 'Lokale Backup- und Wiederherstellungsprüfung')
        overview_card = pack(overview, column(12, 'card'))
        pack(overview_card, label('Letzter Testlauf', 'subheading'))
        self.result_label = pack(overview_card, label('Noch kein Test ausgeführt', 'warning', True))
        self.detail_label = pack(overview_card, label('Keine Archive bestätigt.', 'muted', True))
        info = pack(overview, column(9, 'card'))
        pack(info, label('Sicherungsziel', 'subheading'))
        pack(info, label('Legolas – separates Frodo-Repository vorgesehen', wrap=True))
        self.target_status = pack(info, label('Noch nicht verbunden. Automatik ist gesperrt.', 'muted', True))
        self.last_backup_label=pack(info,label('Noch kein manuelles Home-Backup.', 'muted', True))
        self.overview_progress = pack(info, Gtk.Button(label='Backup-Fortschritt anzeigen'))
        self.overview_progress.connect('clicked', self.show_backup_progress)
        inventory_card = pack(overview, column(9, 'card'))
        pack(inventory_card, label('Systeminventar', 'subheading'))
        pack(inventory_card, label('Installierte Pakete, Flatpaks, Dienste und Datenträger zur späteren Wiederherstellung erfassen. Keine Konfigurationsdateien oder Passwörter werden kopiert.', 'muted', True))
        self.inventory_label = pack(inventory_card, label('Noch kein Inventar erstellt', 'muted', True))
        self.inventory_button = pack(inventory_card, Gtk.Button(label='Systeminventar erfassen'))
        self.inventory_button.connect('clicked', self.start_inventory)
        self.open_setup = pack(overview, Gtk.Button(label='Einrichtung öffnen'))
        self.open_setup.get_style_context().add_class('primary')
        self.open_setup.connect('clicked', lambda *_: self.select('setup'))
        self.stack.add_named(self.scroll(overview), 'overview')

        setup = self.page('Einrichtung', 'Vor der produktiven Sicherung die lokale Funktion überprüfen.')
        ready_card = pack(setup, column(11, 'card'))
        pack(ready_card, label('Borg und Testumgebung', 'subheading'))
        self.borg_label = pack(ready_card, label('Borg prüfen …', 'muted'))
        self.refresh_button = pack(ready_card, Gtk.Button(label='Voraussetzungen erneut prüfen'))
        self.refresh_button.connect('clicked', lambda *_: self.refresh())
        test_card = pack(setup, column(11, 'card'))
        pack(test_card, label('Lokaler Backup- und Restore-Test', 'subheading'))
        pack(test_card, label('Der Test erzeugt ausschließlich synthetische Dateien und ein temporäres lokales Borg-Repository. Es werden keine persönlichen Dateien oder Server angesprochen.', 'muted', True))
        self.test_button = pack(test_card, Gtk.Button(label='Lokalen Test starten'))
        self.test_button.get_style_context().add_class('primary')
        self.test_button.connect('clicked', self.start_test)
        self.test_state = pack(test_card, label('Warte auf Test', 'muted', True))
        steps = pack(setup, column(9, 'card'))
        pack(steps, label('Prüfschritte', 'subheading'))
        self.step_labels = [pack(steps, label('○  ' + title, 'muted', True)) for title in
                            ('Dry-Run ohne Archiv', 'Testarchiv erzeugt und bestätigt', 'Wiederherstellung mit SHA256 verglichen')]
        pack(steps, label('Live-Sicherung unter ext4 – keine Snapshot-Abnahme.', 'muted', True))
        self.stack.add_named(self.scroll(setup), 'setup')

        remote = self.page('Legolas', 'Verbindung und Home-Sicherung vorbereiten.')
        target = pack(remote, column(12, 'card'))
        pack(target, label('Frodo-Repository', 'subheading'))
        self.profile_label = pack(target, label('Profil prüfen …', 'muted', True))
        self.remote_check = pack(target, Gtk.Button(label='Verbindung prüfen'))
        self.remote_check.get_style_context().add_class('primary')
        self.remote_check.connect('clicked', self.start_remote, 'check')
        self.remote_status_label = pack(target, label('Noch keine Verbindungsprüfung', 'muted', True))
        self.credential_label=pack(target,label('Passphrase: bei Bedarf eingeben', 'muted', True))
        credential_buttons=Gtk.Box(spacing=8)
        self.save_credential=pack(credential_buttons,Gtk.Button(label='Passphrase hinterlegen'))
        self.save_credential.connect('clicked',self.start_remote,'check',True)
        self.remove_credential=pack(credential_buttons,Gtk.Button(label='Entfernen'))
        self.remove_credential.connect('clicked',self.forget_credential)
        pack(target,credential_buttons)
        dry = pack(remote, column(11, 'card'))
        pack(dry, label('Home-Dry-Run', 'subheading'))
        pack(dry, label('Live-Sicherung vorbereiten: Home-Verzeichnis und Ausschlüsse prüfen. Ein Dry-Run legt kein Archiv an und ist kein Nachweis vollständiger Dateilesbarkeit. Systemdateien sind noch nicht Bestandteil.', 'muted', True))
        self.remote_dry = pack(dry, Gtk.Button(label='Home-Dry-Run starten'))
        self.remote_dry.get_style_context().add_class('primary')
        self.remote_dry.connect('clicked', self.start_remote, 'dry-run')
        self.remote_dry_label = pack(dry, label('Noch kein Dry-Run', 'muted', True))
        backup=pack(remote,column(11,'card'))
        pack(backup,label('Manuelles Home-Backup', 'subheading'))
        pack(backup,label('Sichert das Home-Verzeichnis und ein Wiederherstellungsinventar verschlüsselt auf Legolas. Kein Snapshot und keine vollständige Systemwiederherstellung.', 'muted', True))
        self.backup_button=pack(backup,Gtk.Button(label='Manuelles Backup starten'))
        self.backup_button.get_style_context().add_class('primary')
        self.backup_button.connect('clicked',self.confirm_backup)
        self.backup_label=pack(backup,label('Nach erfolgreichem Dry-Run verfügbar.', 'muted', True))
        self.progress_button = pack(backup, Gtk.Button(label='Backup-Fortschritt anzeigen'))
        self.progress_button.connect('clicked', self.show_backup_progress)
        self.stack.add_named(self.scroll(remote), 'remote')

        automatic = self.page('Automatik', 'Tägliche Home-Sicherung um 06:00 Uhr')
        schedule = pack(automatic,column(12,'card'))
        pack(schedule,label('Sicherung nach Zeitplan', 'subheading'))
        pack(schedule,label('06:00 Uhr · Europe/Berlin · Netzbetrieb', 'good'))
        pack(schedule,label('Nach dem Einschalten und der Benutzeranmeldung wird eine fällige Sicherung nachgeholt. Bei fehlender Verbindung wird frühestens nach 30 Minuten erneut versucht. Keine automatische Aufweckung aus Standby oder ausgeschaltetem Zustand.', 'muted', True))
        self.automation_label = pack(schedule,label('Automatik nicht freigegeben.', 'muted', True))
        self.automation_detail = pack(schedule,label('', 'muted', True))
        pack(schedule,label('E-Mail-Berichte', 'subheading'))
        self.mail_status = pack(schedule,label('Mailversand nicht freigegeben.', 'muted', True))
        self.auto_progress=pack(schedule,Gtk.Button(label='Backup-Fortschritt anzeigen'))
        self.auto_progress.connect('clicked',self.show_backup_progress)
        self.stack.add_named(self.scroll(automatic),'automatic')

        logs = self.page('Protokolle', 'Ausgabe der zuletzt gestarteten Backup-Prüfung.')
        self.log_text = Gtk.TextView(editable=False, cursor_visible=False, monospace=True,
                                     wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self.log_text.set_left_margin(12)
        self.log_text.set_right_margin(12)
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroller.add(self.log_text)
        pack(logs, scroller, True)
        self.stack.add_named(logs, 'logs')
        self.connect('delete-event', self.on_close)
        self.select('overview')
        self.refresh()
        GLib.timeout_add(800, self.refresh)

    def page(self, heading, subtitle):
        page = column(16, 'page')
        pack(page, label(heading, 'heading'))
        pack(page, label(subtitle, 'muted', True))
        return page

    @staticmethod
    def scroll(widget):
        scroll = Gtk.ScrolledWindow()
        scroll.add(widget)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        return scroll

    def navigate(self, button, name):
        self.select(name)

    def select(self, name):
        self.stack.set_visible_child_name(name)
        for key, button in self.nav:
            ctx = button.get_style_context()
            if key == name:
                ctx.add_class('selected')
            else:
                ctx.remove_class('selected')

    @staticmethod
    def decorate(widget, text, style):
        widget.set_text(text)
        ctx = widget.get_style_context()
        for tag in ('good', 'warning', 'error', 'muted'):
            ctx.remove_class(tag)
        ctx.add_class(style)

    def read_status(self):
        try:
            data = json.loads((self.state / 'status.json').read_text())
            return data if isinstance(data, dict) and data.get('test_only') is True else {}
        except (OSError, ValueError):
            return {}

    def refresh(self):
        self.engine_locked = engine_busy(self.state)
        ready = readiness()
        self.decorate(self.borg_label, 'Borg verfügbar: ' + ready['borg'] if ready['borg'] else
                      'Borg fehlt. Vor dem Test muss Borg installiert werden.', 'good' if ready['ready'] else 'warning')
        self.test_button.set_sensitive(ready['ready'] and not self.running and not self.inventory_running and not self.remote_running and not self.engine_locked)
        self.inventory_button.set_sensitive(not self.inventory_running and not self.running and not self.remote_running and not self.engine_locked)
        self.refresh_inventory()
        remote_status = self.refresh_remote()
        status = self.read_status()
        if self.running and status.get('run_id') == self.previous_run:
            status = {}
        if self.failure:
            self.decorate(self.test_state, self.failure, 'error')
            self.decorate(self.result_label, 'Test konnte nicht gestartet werden', 'error')
            self.detail_label.set_text(self.failure)
        elif self.running:
            message = 'Test läuft: ' + str(status.get('phase', 'Vorbereitung'))
            self.decorate(self.test_state, message, 'warning')
            self.decorate(self.result_label, message, 'warning')
            self.detail_label.set_text('Ein Ergebnis ist noch nicht bestätigt.')
        elif status:
            code = status.get('exit_code')
            text = ('Lokaler Test erfolgreich' if code == 0 and status.get('restore_verified') else
                    'Mit Warnung abgeschlossen' if code == 1 else 'Test nicht erfolgreich abgeschlossen')
            style = 'good' if code == 0 and status.get('restore_verified') else 'warning' if code == 1 else 'error'
            self.decorate(self.result_label, text, style)
            self.decorate(self.test_state, text + (' – ' + str(status['error']) if status.get('error') else ''), style)
            self.detail_label.set_text('Testarchiv: ' + str(status.get('archive') or 'nicht bestätigt') +
                                       '\nRestore: ' + ('SHA256 bestätigt' if status.get('restore_verified') else 'nicht bestätigt'))
        for widget, title, flag in zip(self.step_labels,
                    ('Dry-Run ohne Archiv', 'Testarchiv erzeugt und bestätigt', 'Wiederherstellung mit SHA256 verglichen'),
                    ('dry_run_passed', 'archive_created', 'restore_verified')):
            done = status.get(flag) is True
            self.decorate(widget, ('✓  ' if done else '○  ') + title, 'good' if done else 'muted')
        try:
            log_status = remote_status if remote_status.get('started_at','') > status.get('started_at','') else status
            path = Path(log_status['main_log'])
            logs = (self.state / 'logs').resolve()
            if path.resolve().parent == logs and not path.is_symlink() and path.is_file():
                with path.open('rb') as stream:
                    stream.seek(max(0, path.stat().st_size - 65536))
                    text = stream.read(65536).decode('utf-8', errors='replace')
                if text != self.last_log:
                    self.log_text.get_buffer().set_text(text)
                    self.last_log = text
        except (KeyError, OSError, TypeError):
            pass
        return True

    def refresh_inventory(self):
        if self.inventory_running:
            self.decorate(self.inventory_label, 'Systeminventar wird erfasst …', 'warning')
            return
        if self.inventory_failure:
            self.decorate(self.inventory_label, self.inventory_failure, 'error')
            return
        try:
            result = json.loads((self.state / 'recovery-inventory.json').read_text())
            sections = result['sections']
            ok = sum(v['status'] == 'ok' for v in sections.values())
            missing = [k for k, v in sections.items() if v['status'] == 'unavailable']
            text = f'{ok}/{len(sections)} Bereiche erfasst'
            if missing:
                text += ' – nicht verfügbar: ' + ', '.join(missing)
            self.decorate(self.inventory_label, text, 'good' if result['complete'] else 'warning')
        except (OSError, ValueError, KeyError, TypeError):
            self.decorate(self.inventory_label, 'Noch kein Inventar erstellt', 'muted')

    def start_inventory(self, _button):
        if self.inventory_running or self.running or self.remote_running or engine_busy(self.state):
            return
        self.inventory_running, self.inventory_failure = True, ''
        self.refresh()

        def work():
            failure = ''
            try:
                collect(self.state)
            except Exception as exc:
                failure = str(exc)
            GLib.idle_add(self.inventory_finished, failure)

        threading.Thread(target=work, daemon=False).start()

    def inventory_finished(self, failure):
        self.inventory_running, self.inventory_failure = False, failure
        self.refresh()
        return False

    def read_remote(self):
        try:
            data = json.loads((self.state / 'remote-status.json').read_text())
            return data if isinstance(data, dict) and data.get('remote') is True else {}
        except (OSError, ValueError):
            return {}

    def refresh_remote(self):
        try:
            profile = load_profile()
            self.decorate(self.profile_label, 'SSH-Hostschlüssel lokal geprüft · repokey-blake2\n' + profile['repository']['url'], 'good')
            valid = True
        except (OSError, ValueError, TypeError, KeyError) as exc:
            self.decorate(self.profile_label, 'Profil noch nicht bereit: ' + str(exc), 'warning')
            valid = False
        status = self.read_remote()
        if self.remote_running and status.get('run_id') == self.previous_remote_run:
            status = {}
        busy = self.running or self.inventory_running or self.remote_running or self.engine_locked
        available = valid and readiness()['ready'] and not busy
        self.remote_check.set_sensitive(available)
        self.save_credential.set_sensitive(available)
        try:
            stored=secret_available()
            self.decorate(self.credential_label,'Passphrase lokal gespeichert (0600)' if stored else 'Passphrase: bei Bedarf eingeben','good' if stored else 'muted')
            self.remove_credential.set_sensitive(stored and not busy)
        except (OSError,ValueError) as exc:
            self.decorate(self.credential_label,'Passwortdatei nicht nutzbar: '+str(exc),'error')
            self.remove_credential.set_sensitive(False)
        verified = status.get('repository_verified') is True
        finished = status.get('phase') == 'finished'
        self.remote_dry.set_sensitive(available and verified and finished)
        proof_ready=valid and dry_run_ready(profile,self.state)
        self.backup_button.set_sensitive(available and proof_ready)
        if self.remote_failure:
            self.decorate(self.remote_status_label, self.remote_failure, 'error')
        elif self.remote_running:
            self.decorate(self.remote_status_label, 'Prüfung läuft … ' + str(status.get('phase','Vorbereitung')), 'warning')
        elif verified:
            self.decorate(self.remote_status_label, 'Repository-ID und Verschlüsselung bestätigt.', 'good')
        elif status:
            self.decorate(self.remote_status_label, str(status.get('error','Verbindung nicht bestätigt.')), 'error')
        else:
            self.decorate(self.remote_status_label, 'Noch keine Verbindungsprüfung', 'muted')
        try:
            approved = valid and bool(authorization(profile,self.state))
            reason = decision(profile,self.state) if approved else 'nicht-freigegeben'
            journal = read_private_json(self.state/JOURNAL)
            reason_text = {'nicht-freigegeben':'Automatik nicht freigegeben','heute-erledigt':'Sicherungszeitraum bereits erfolgreich gesichert',
                           'kein-netzbetrieb':'Warte auf Netzbetrieb','wiederholung-wartet':'Wiederholung wartet','faellig':'Sicherung fällig'}
            self.decorate(self.automation_label, reason_text.get(reason,reason), 'good' if reason=='heute-erledigt' else 'muted')
            self.automation_detail.set_text(('Freigabe vorhanden; Timerzustand separat in systemd.\n' if approved else 'Freigabe und Timer müssen ausdrücklich eingerichtet werden.\n') +
                                            ('Letzte Timerprüfung: '+str(journal['checked_at']) if journal.get('checked_at') else 'Noch keine Timerprüfung.'))
        except (OSError,ValueError,TypeError,KeyError) as exc:
            approved = False
            self.decorate(self.automation_label,'Automatikstatus nicht lesbar: '+str(exc),'error')
        try:
            from macborg.linux_mail import enabled
            mail_enabled = valid and enabled(profile,DEFAULT_PROFILE,self.state)
            mail = read_private_json(self.state/'mail-status.json')
            message = 'Mailversand nicht freigegeben.'
            if mail_enabled:
                message = 'Mailversand freigegeben. ' + ('Berichte warten lokal: '+str(mail.get('pending',0)) if mail.get('pending') else
                           'Versandfehler; Protokoll prüfen.' if mail.get('state')=='error' else
                           'Letzter Transport bestätigt.' if mail.get('state')=='sent' else 'Noch kein Versand.')
            self.decorate(self.mail_status,message,'warning' if mail_enabled and mail.get('state') in ('queued','error') else 'good' if mail_enabled else 'muted')
        except (OSError,ValueError,TypeError,KeyError):
            self.decorate(self.mail_status,'Mailstatus nicht verfügbar.','warning')
        self.decorate(self.target_status, ('Legolas geprüft' if verified else 'Legolas nicht aktuell geprüft')+' · '+('Automatik freigegeben' if approved else 'Automatik gesperrt'), 'good' if verified else 'muted')
        if status.get('mode') == 'dry-run':
            if not finished:
                self.decorate(self.remote_dry_label, 'Home-Dry-Run läuft …', 'warning')
            elif status.get('dry_run_passed'):
                self.decorate(self.remote_dry_label, 'Dry-Run erfolgreich, kein Archiv erstellt.', 'good')
            else:
                self.decorate(self.remote_dry_label, 'Dry-Run nicht fehlerfrei. Protokoll prüfen (Code '+str(status.get('exit_code'))+').', 'warning')
        else:
            self.decorate(self.remote_dry_label, 'Noch kein bestätigter Dry-Run in dieser Prüfung', 'muted')
        try:
            last=json.loads((self.state/'last-backup.json').read_text())
        except (OSError,ValueError):last={}
        if not isinstance(last, dict):
            last = {}
        self.external_backup = (self.engine_locked and not self.remote_running and
                                status.get('automatic') is True and status.get('mode') == 'backup' and not finished)
        active_backup = (self.remote_running and self.remote_mode == 'backup') or self.external_backup
        if self.external_backup:
            self.backup_failure = ''
        if active_backup:
            self.progress_status = status if status.get('mode') == 'backup' else {
                'run_id': None, 'started_at': self.backup_started_at, 'phase': 'preflight'}
        elif not self.backup_failure:
            self.progress_status = status if status.get('mode') == 'backup' else last
        for button in (self.progress_button, self.overview_progress, self.auto_progress):
            button.set_sensitive(bool(self.progress_status) or active_backup or bool(self.backup_failure))
        if self.progress_window is not None:
            self.progress_window.update_status(self.state, self.progress_status, active_backup, self.backup_failure)
        if active_backup and self.progress_status.get('phase') != 'finished':
            message = 'Backup läuft: ' + headline(self.progress_status, True)[0]
            self.decorate(self.backup_label, message, 'warning')
            self.decorate(self.last_backup_label, message, 'warning')
        elif self.backup_failure:
            self.decorate(self.backup_label, self.backup_failure, 'error')
            self.decorate(self.last_backup_label, self.backup_failure, 'error')
        elif self.progress_status and self.progress_status.get('phase') != 'finished':
            self.decorate(self.backup_label, 'Letzter Lauf: Abschluss nicht bestätigt', 'warning')
            self.decorate(self.last_backup_label, 'Letzter Lauf: Abschluss nicht bestätigt', 'warning')
        elif last:
            code=last.get('exit_code');ok=code==0 and last.get('restore_verified')
            text=('Letztes Backup erfolgreich' if ok else 'Letztes Backup mit Warnung' if code==1 else 'Letztes Backup nicht fehlerfrei')+' · '+str(last.get('archive') or 'kein bestätigtes Archiv')
            if last.get('restore_verified'):text+=' · SHA256-Stichprobe bestätigt'
            self.decorate(self.backup_label,text,'good' if ok else 'warning' if code==1 else 'error')
            self.decorate(self.last_backup_label,text,'good' if ok else 'warning' if code==1 else 'error')
        else:
            self.decorate(self.backup_label,'Manueller Start verfügbar' if proof_ready else 'Erneuter erfolgreicher Dry-Run erforderlich.','muted')
        return status

    def show_backup_progress(self, *_):
        if self.progress_window is None:
            self.progress_window = BackupProgressWindow(self)
        self.progress_window.update_status(self.state, self.progress_status,
                                           (self.remote_running and self.remote_mode == 'backup') or self.external_backup,
                                           self.backup_failure)
        self.progress_window.show_all()
        self.progress_window.present()

    def confirm_backup(self,_button):
        dialog=Gtk.MessageDialog(transient_for=self,modal=True,message_type=Gtk.MessageType.QUESTION,buttons=Gtk.ButtonsType.OK_CANCEL,text='Manuelles Home-Backup starten?')
        dialog.format_secondary_text('Borg schreibt jetzt ein verschlüsseltes Archiv deines Home-Verzeichnisses auf Legolas. OneDrive wird für seine Datenbankkopie kurzzeitig angehalten und anschließend wieder gestartet. Es werden keine Archive gelöscht. Systemkonfigurationsdateien außerhalb Home und vollständige Snapshots sind noch nicht enthalten.')
        response=dialog.run();dialog.destroy()
        if response==Gtk.ResponseType.OK:self.start_remote(None,'backup',False,True)

    def forget_credential(self,_button):
        dialog=Gtk.MessageDialog(transient_for=self,modal=True,message_type=Gtk.MessageType.QUESTION,
                                 buttons=Gtk.ButtonsType.OK_CANCEL,text='Lokale Passphrase entfernen?')
        dialog.format_secondary_text('Die Repository-Passphrase selbst ändert sich nicht. Bei der nächsten Prüfung wird sie erneut abgefragt.')
        response=dialog.run();dialog.destroy()
        if response==Gtk.ResponseType.OK:
            try:remove_secret();self.remote_failure=''
            except (OSError,ValueError) as exc:self.remote_failure=str(exc)
            self.refresh()

    def start_remote(self, _button, mode, force_prompt=False, manual_confirm=False):
        if self.running or self.inventory_running or self.remote_running or engine_busy(self.state):
            return
        save_requested=False
        try:password=None if force_prompt else read_secret()
        except (OSError,ValueError) as exc:
            self.remote_failure=str(exc);self.refresh();return
        if password is None:
            dialog=Gtk.Dialog(title='Borg-Passphrase',transient_for=self,modal=True)
            dialog.add_button('Abbrechen',Gtk.ResponseType.CANCEL)
            dialog.add_button('Prüfung starten',Gtk.ResponseType.OK)
            dialog.set_default_response(Gtk.ResponseType.OK)
            content=dialog.get_content_area();content.set_border_width(18);content.set_spacing(10)
            pack(content,label('Passphrase für das verschlüsselte Frodo-Repository.',wrap=True))
            entry=pack(content,Gtk.Entry());entry.set_visibility(False);entry.set_input_purpose(Gtk.InputPurpose.PASSWORD);entry.set_activates_default(True)
            remember=pack(content,Gtk.CheckButton(label='Nach erfolgreicher Verbindungsprüfung lokal speichern'))
            remember.set_active(force_prompt)
            pack(content,label('Die Datei enthält die Passphrase im Klartext und ist nur für deinen Benutzer lesbar. Root und Programme unter deinem Konto können darauf zugreifen.', 'muted', True))
            dialog.show_all();response=dialog.run();password=entry.get_text();save_requested=remember.get_active();entry.set_text('');dialog.destroy()
            if response!=Gtk.ResponseType.OK or not password:return
        self.previous_remote_run=self.read_remote().get('run_id')
        self.remote_running,self.remote_failure=True,''
        self.remote_mode = mode
        if mode == 'backup':
            self.backup_failure = ''
            self.backup_started_at = datetime.now(timezone.utc).isoformat()
        self.refresh()
        if mode == 'backup':
            self.show_backup_progress()

        def work():
            failure=''
            try:
                result=run_remote(mode,password,manual_confirm=manual_confirm)
                if save_requested and result.get('repository_verified'):
                    save_secret(password)
            except Exception as exc:failure=str(exc)
            GLib.idle_add(self.remote_finished,failure)
        threading.Thread(target=work,daemon=False).start()

    def remote_finished(self,failure):
        if self.remote_mode == 'backup' and failure:
            self.backup_failure = failure
            if self.progress_status.get('phase') != 'finished':
                self.progress_status = dict(self.progress_status, finished_at=datetime.now(timezone.utc).isoformat())
        self.remote_running,self.remote_failure=False,failure
        self.remote_mode = None
        self.refresh()
        return False

    def start_test(self, _button):
        if self.running or self.inventory_running or self.remote_running or engine_busy(self.state) or not readiness()['ready']:
            return
        self.previous_run = self.read_status().get('run_id')
        self.running, self.failure = True, ''
        self.log_text.get_buffer().set_text('')
        self.last_log = None
        self.refresh()

        def work():
            failure = ''
            try:
                run_local_test(self.state)
            except Exception as exc:
                failure = str(exc)
            GLib.idle_add(self.finished, failure)

        threading.Thread(target=work, daemon=False).start()

    def finished(self, failure):
        self.running, self.failure = False, failure
        self.refresh()
        return False

    def on_close(self, *_):
        if not self.running and not self.inventory_running and not self.remote_running:
            return False
        dialog = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.INFO,
                                   buttons=Gtk.ButtonsType.OK, text='Eine Sicherung oder Prüfung läuft noch.')
        dialog.format_secondary_text('Bitte warte auf den Abschluss. Das Hauptfenster kann minimiert werden; das Fortschrittsfenster darf geschlossen werden.')
        dialog.run()
        dialog.destroy()
        return True


class Application(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='de.macborgbackup.linux.preview')

    def do_activate(self):
        window = self.get_active_window() or Window(self)
        window.show_all()
        window.present()


if __name__ == '__main__':
    sys.exit(Application().run(sys.argv))
