import SwiftUI

private let ink = Color(red: 0.13, green: 0.20, blue: 0.24)
private let accent = Color(red: 0.12, green: 0.43, blue: 0.41)
private let canvas = Color(red: 0.97, green: 0.97, blue: 0.95)
private let muted = Color(red: 0.43, green: 0.48, blue: 0.49)

struct DashboardView: View {
    @ObservedObject var model: AppModel
    var export = false
    var body: some View {
        HStack(spacing: 0) {
            sidebar
            VStack(alignment: .leading, spacing: 0) {
                header
                if export { mainContent; Spacer(minLength: 0) }
                else { ScrollView { mainContent } }
            }.background(canvas)
        }
        .foregroundStyle(ink)
        .font(.system(size: 13))
        .frame(minWidth: 940, minHeight: 680)
        .onChange(of: model.logSource) { _, _ in model.refreshLogs() }
        .task {
            while !Task.isCancelled {
                model.refreshStatus()
                try? await Task.sleep(for: .seconds(2))
            }
        }
        .sheet(isPresented: $model.showBackupProgress) { BackupProgressView(model: model) }
        .onChange(of: model.selectedHost) { _, _ in model.profileChanged() }
    }

    private var mainContent: some View {
        VStack(alignment: .leading, spacing: 22) {
            HStack {
                if model.activityState == "Wird ausgeführt" { ProgressView().controlSize(.small) }
                Text(model.activityState).font(.callout)
            }
            if !model.hasPython { Text("Voraussetzung fehlt: Python unter /opt/homebrew/bin/python3.").font(.caption).foregroundStyle(.orange) }
            if let error = model.errorMessage {
                Label(error, systemImage: "exclamationmark.triangle").font(.callout).foregroundStyle(.orange).padding(14).frame(maxWidth: .infinity, alignment: .leading).background(.orange.opacity(0.08), in: RoundedRectangle(cornerRadius: 12))
            }
            switch model.section {
            case .overview: overview
            case .setup: setup
            case .automation: automationView
            case .assistant: assistant
            case .configuration: configuration
            case .logs: logs
            }
        }.padding(30)
    }

    private var sidebar: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 10) {
                Image(systemName: "externaldrive.fill.badge.checkmark").font(.system(size: 27)).foregroundStyle(accent)
                VStack(alignment: .leading, spacing: 2) {
                    Text("MacBorg").font(.system(size: 18, weight: .bold))
                    Text("BACKUP").font(.system(size: 9, weight: .semibold)).tracking(3).foregroundStyle(muted)
                }
            }.padding(.top, 42).padding(.bottom, 40)
            Text("ARBEITSBEREICH").font(.system(size: 9, weight: .semibold)).tracking(1.6).foregroundStyle(muted).padding(.bottom, 14)
            ForEach(AppSection.allCases) { section in
                Button { model.section = section } label: {
                    HStack(spacing: 11) {
                        Image(systemName: section.symbol).font(.system(size: 15)).frame(width: 20)
                        Text(section.rawValue).lineLimit(1).fontWeight(model.section == section ? .semibold : .regular)
                        Spacer()
                    }.padding(.horizontal, 12).padding(.vertical, 12)
                    .foregroundStyle(model.section == section ? accent : muted)
                    .background(model.section == section ? accent.opacity(0.09) : .clear, in: RoundedRectangle(cornerRadius: 9))
                }.buttonStyle(.plain).padding(.bottom, 4)
            }
            Spacer()
            VStack(alignment: .leading, spacing: 11) {
                Label("Native macOS-Vorschau", systemImage: "sparkles").font(.system(size: 11, weight: .medium)).foregroundStyle(accent)
                Text("Ein erster Blick auf deine neue Backup-App.").font(.system(size: 11)).foregroundStyle(muted).lineSpacing(4)
                Text("VERSION \(Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "unbekannt")").font(.system(size: 9, weight: .medium)).tracking(0.7).foregroundStyle(muted)
            }.padding(14).background(.white.opacity(0.75), in: RoundedRectangle(cornerRadius: 12)).padding(.bottom, 22)
            Button { model.showProject() } label: { Label("Projekt im Finder", systemImage: "folder").font(.system(size: 11)).foregroundStyle(muted) }.buttonStyle(.plain)
        }
        .padding(.horizontal, 20).padding(.bottom, 24)
        .frame(width: 210)
        .background(Color(red: 0.93, green: 0.95, blue: 0.93))
    }

    private var header: some View {
        HStack {
            Text(model.section.rawValue).font(.system(size: 13, weight: .semibold))
            Spacer()
            Circle().fill(accent).frame(width: 6, height: 6)
            Text(model.readiness?.canCheck == true ? "ENGINE VERBUNDEN" : "ENTWICKLUNG").font(.system(size: 9, weight: .semibold)).tracking(1.2).foregroundStyle(accent)
            Divider().frame(height: 17).padding(.horizontal, 10)
            Image(systemName: "desktopcomputer").foregroundStyle(muted)
            Picker("Rechner", selection: $model.selectedHost) {
                ForEach(model.profiles) { profile in Text(profile.host).tag(profile.host) }
            }.labelsHidden().frame(width: 130).disabled(model.busy || model.inspecting || model.assessing || model.planning || model.editingProfile || model.preparingManual)
        }.padding(.horizontal, 30).frame(height: 68).background(.white.opacity(0.8))
    }

    private var overview: some View {
        VStack(alignment: .leading, spacing: 22) {
            VStack(alignment: .leading, spacing: 8) {
                Text("Deine Backups im Blick.").font(.system(size: 30, weight: .semibold, design: .rounded)).tracking(-0.7)
                Text("Ein gemeinsamer Ablauf. Jeder Mac gut aufgehoben.").font(.system(size: 13)).foregroundStyle(muted)
            }.padding(.bottom, 2)
            HStack(alignment: .top, spacing: 16) {
                VStack(alignment: .leading, spacing: 16) {
                    HStack {
                        Label("TESTLAUF", systemImage: "play.circle").font(.system(size: 10, weight: .semibold)).tracking(1)
                        Spacer()
                        Text(model.isSimulating ? "LÄUFT" : model.demoStatus == nil ? "BEREIT" : "BEENDET")
                            .font(.system(size: 9, weight: .semibold)).padding(.horizontal, 9).padding(.vertical, 5).background(.white.opacity(0.65), in: Capsule())
                    }.foregroundStyle(accent)
                    Image(systemName: model.statusSymbol).font(.system(size: 36, weight: .light)).foregroundStyle(accent).padding(.top, 2)
                    Text(model.statusTitle).font(.system(size: 20, weight: .semibold)).fixedSize(horizontal: false, vertical: true)
                    Text(model.isSimulating ? "Der Ablauf wird mit Beispieldaten simuliert." : "Erlebe den Ablauf von der Prüfung bis zum Bericht.").foregroundStyle(muted).lineSpacing(4)
                    if model.isSimulating {
                        ProgressView(value: model.demoStatus?.progress ?? 0).tint(accent)
                        Button("Testlauf abbrechen") { model.cancelDemo() }.buttonStyle(.bordered)
                    } else {
                        HStack {
                            Picker("Szenario", selection: $model.scenario) { ForEach(DemoScenario.allCases) { Text($0.title).tag($0) } }.labelsHidden().frame(maxWidth: 150)
                            Spacer(minLength: 4)
                            Button { model.startDemo() } label: { Label("Simulation starten", systemImage: "play.fill").fontWeight(.semibold) }
                                .buttonStyle(.borderedProminent).tint(accent).controlSize(.large).disabled(model.busy || model.assessing || !model.hasPython || model.profiles.isEmpty)
                        }
                    }
                }.padding(24).frame(maxWidth: .infinity, alignment: .leading).frame(minHeight: 270).background(accent.opacity(0.07), in: RoundedRectangle(cornerRadius: 18))
                VStack(alignment: .leading, spacing: 18) {
                    Label("ENGINE-STATUS", systemImage: "lock").font(.system(size: 10, weight: .semibold)).tracking(1).foregroundStyle(muted)
                    Text(model.actualStatus?.resultLabel ?? "Noch nicht verbunden").font(.system(size: 18, weight: .semibold))
                    if let archive = model.actualStatus?.archive {
                        Text(archive).font(.caption).foregroundStyle(muted).lineLimit(2).textSelection(.enabled)
                    } else {
                        Text("Die Vorschau verändert keine bestehenden Sicherungen.").foregroundStyle(muted).lineSpacing(4)
                    }
                    Divider()
                    Label("Vorhandene Engine", systemImage: "checkmark.circle.fill").foregroundStyle(accent)
                    Label(model.readiness?.canBackup == true ? "Manuelle Backups freigegeben" : "Freigabe in Einrichtung prüfen", systemImage: "lock.circle").foregroundStyle(muted)
                    Button("Einrichtung ansehen →") { model.section = .setup }.buttonStyle(.plain).foregroundStyle(accent).fontWeight(.medium)
                }.padding(24).frame(width: 220, alignment: .leading).frame(minHeight: 270).background(.white, in: RoundedRectangle(cornerRadius: 18))
            }
            HStack(alignment: .top, spacing: 16) {
                infoCard("SICHERUNGSQUELLEN", symbol: "externaldrive", value: "\(model.profile?.volumes.count ?? 0) APFS-Volume\((model.profile?.volumes.count ?? 0) == 1 ? "" : "s")", detail: "Snapshots · schreibgeschützt")
                infoCard("CLOUD-NACHSICHERUNG", symbol: "icloud", value: "Prüfen statt vermuten", detail: "Live-Ergänzung mit SHA256")
                infoCard("BERICHTE", symbol: "envelope", value: "Alles in einem Bericht", detail: "Hauptlauf · Nachsicherung · Ergebnis")
            }
            HStack(alignment: .top, spacing: 10) {
                Image(systemName: "info.circle").foregroundStyle(accent)
                Text("Die Simulation verwendet ausschließlich Beispieldaten. Es werden keine Volumes eingehängt, Container gestoppt oder E-Mails versendet.").font(.system(size: 11)).foregroundStyle(muted).lineSpacing(4)
            }.padding(.top, 2)
        }
    }

    private func infoCard(_ title: String, symbol: String, value: String, detail: String) -> some View {
        VStack(alignment: .leading, spacing: 13) {
            Image(systemName: symbol).font(.system(size: 20, weight: .light)).foregroundStyle(accent)
            Text(title).font(.system(size: 8, weight: .semibold)).tracking(0.9).foregroundStyle(muted)
            Text(value).font(.system(size: 14, weight: .semibold))
            Text(detail).font(.system(size: 10)).foregroundStyle(muted)
        }.padding(19).frame(maxWidth: .infinity, alignment: .leading).frame(minHeight: 120).background(.white, in: RoundedRectangle(cornerRadius: 14))
    }

    static func inspectionDate(_ raw: String) -> Date? {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let date = formatter.date(from: raw) { return date }
        formatter.formatOptions = [.withInternetDateTime]
        return formatter.date(from: raw)
    }

    private var setup: some View {
        VStack(alignment: .leading, spacing: 20) {
            Text("Schritt für Schritt zum Backup.").font(.system(size: 28, weight: .semibold, design: .rounded))
            Text("Die App prüft die geschützte Installation. Jeder Schritt wird erst nach seinen Voraussetzungen freigegeben.").foregroundStyle(muted)
            VStack(alignment: .leading, spacing: 12) {
                Label("Engine installieren oder aktualisieren", systemImage: "play.circle").font(.headline).foregroundStyle(accent)
                Text("Installiert und aktiviert das geprüfte Paket. Verbindungstest, Snapshot-Test und manuellen Backup-Start führst du anschließend einzeln in dieser Ansicht aus.").font(.callout).foregroundStyle(muted)
                HStack {
                    Button("Paket installieren …") { model.refreshCommissioning(open: true) }
                        .buttonStyle(.borderedProminent).tint(accent)
                        .disabled(model.commissioning?.canStart != true || model.preparingManual || model.busy || model.assessing || model.editingProfile)
                    Button(model.preparingManual ? "Wird geprüft …" : "Paket prüfen") { model.refreshCommissioning() }.disabled(model.preparingManual || model.busy)
                }
                Text("Installation über den macOS-Passwortdialog. Keine Tests oder Backups starten automatisch. Die Backup-Abnahme bleibt separat.").font(.caption).foregroundStyle(muted)
                if model.preparingManual { ProgressView("Paketprüfung wird ausgeführt …") }
                if model.commissioning?.canStart != true { Text("Voraussetzung für den Start: erfolgreich geprüftes Paket und passende Rechner-/Benutzerzuordnung.").font(.caption) }
                if let report = model.commissioning {
                    Text("Paket-App: \(report.appVersion ?? "unbekannt") · Engine: \(report.engineVersion ?? "unbekannt")")
                    Text("Rechnerprofil: \(report.host ?? model.selectedHost)")
                    Text("SHA256: \(report.sha256 ?? "nicht ermittelt")").font(.caption.monospaced()).textSelection(.enabled)
                    Text("Paket-Profilbindung: \(report.profileMatch == true ? "bestätigt" : "nicht bestätigt") · Operational Ready: \(report.operationalReady == true ? "Ja" : "Nein")")
                    if let raw = report.checkedAt, let date = Self.inspectionDate(raw) { Text("Geprüft: " + date.formatted(date: .numeric, time: .standard)) }
                    if let package = report.package { Text(package).font(.caption.monospaced()).textSelection(.enabled) }
                    ForEach(report.issues, id: \.self) { Text("• " + $0).font(.caption).foregroundStyle(.orange) }
                }
                if !model.manualNotice.isEmpty { Text(model.manualNotice).font(.caption).foregroundStyle(accent) }
            }.padding(22).background(.white, in: RoundedRectangle(cornerRadius: 16))
            HStack {
                Button { model.refreshReadiness() } label: { Label(model.assessing ? "Wird geprüft …" : "Einrichtung prüfen", systemImage: "checkmark.shield") }
                    .buttonStyle(.borderedProminent).tint(accent).disabled(model.busy || model.assessing || !model.hasPython)
                Text("Lokal · ohne SSH oder Administratorabfrage").font(.caption).foregroundStyle(muted)
            }
            if let readiness = model.readiness {
                VStack(alignment: .leading, spacing: 15) {
                    readinessRow("Projektprofil gültig", passed: readiness.profileValid)
                    readinessRow("Geschützte Engine aktiviert", passed: readiness.installed)
                    readinessRow("Dateien und Prüfsummen bestätigt", passed: readiness.integrity)
                    readinessRow(model.snapshotTestTitle, passed: model.snapshotTestPassed)
                    if let test = model.currentSnapshotTest, let date = test.finishedAt {
                        Text("Letzter Snapshot-Test: " + date).font(.caption.monospaced()).foregroundStyle(muted)
                    }
                    if model.currentSnapshotTest != nil && !model.snapshotTestPassed && !model.snapshotTestDiagnostic.isEmpty {
                        Text(model.snapshotTestDiagnostic).font(.callout).foregroundStyle(.orange).textSelection(.enabled)
                    }
                    ForEach(readiness.checks) { check in
                        readinessRow(check.id == "hardware_reviewed" ? "Persönliche Hardware-/Snapshot-Abnahme" : check.label, passed: check.passed)
                    }
                    if let release = readiness.releaseID { Text("Aktive Version: " + release).font(.caption.monospaced()).foregroundStyle(muted) }
                    ForEach(readiness.profileIssues + readiness.reasons, id: \.self) { Text("• " + $0).font(.callout).foregroundStyle(muted) }
                }.padding(22).frame(maxWidth: .infinity, alignment: .leading).background(.white, in: RoundedRectangle(cornerRadius: 16))
                if readiness.canDryRun && !readiness.canBackup {
                    VStack(alignment: .leading, spacing: 10) {
                        Text("Manuelle Backup-Abnahme fehlt").font(.headline)
                        Text("Ein erfolgreicher Snapshot-Test ersetzt die persönliche Prüfung von Protokollen, Wiederherstellungsvergleich und bisheriger Automatik nicht. Die Freigabe gilt für die aktive Engine-Version.").font(.callout).foregroundStyle(muted)
                        Button("Manuelles Backup freigeben …") { model.showBackupAuthorization = true }
                            .buttonStyle(.borderedProminent).tint(accent)
                            .disabled(model.busy || model.assessing || model.preparingManual || model.editingProfile)
                        Text("Benötigt einen erfolgreichen Snapshot-Test der aktiven Version. macOS fragt bei Bedarf nach dem Administratorpasswort. Die Ansicht aktualisiert sich anschließend automatisch.").font(.caption).foregroundStyle(muted)
                    }.padding(18).background(.white, in: RoundedRectangle(cornerRadius: 12))
                }
                ForEach(EngineAction.allCases) { action in
                    HStack(alignment: .center, spacing: 18) {
                        VStack(alignment: .leading, spacing: 6) {
                            Text(action.title).fontWeight(.semibold)
                            Text(action.explanation).font(.caption).foregroundStyle(muted)
                        }
                        Spacer()
                        Button(model.engineAction == action ? "Läuft …" : action.title) {
                            if action == .check { model.startEngine(action) } else { model.pendingAction = action }
                        }.disabled(!readiness.permits(action) || model.busy || model.assessing)
                        if !readiness.permits(action) { Text("Voraussetzung fehlt: Einrichtung und erforderliche Abnahmen abschließen (Details oben).").font(.caption).foregroundStyle(muted) }
                    }.padding(18).background(.white, in: RoundedRectangle(cornerRadius: 12))
                }
                if model.busy && model.engineAction != nil {
                    HStack {
                        ProgressView().controlSize(.small)
                        Text(model.actualStatus?.phaseTitle ?? "Engine startet …")
                        Spacer()
                        if model.engineAction == .backup { Button("Fortschritt anzeigen") { model.showBackupProgress = true } }
                        Button("Kontrolliert abbrechen") { model.cancelDemo() }
                    }
                }
            } else {
                Text("Noch keine Einrichtungsprüfung durchgeführt.").foregroundStyle(muted)
            }
            Text("Die Installation benötigt eine macOS-Administratorbestätigung. Vorhandene Backup-Dienste werden dabei nicht verändert.").font(.caption).foregroundStyle(muted).lineSpacing(4)
        }
        .onAppear { if !export { model.refreshReadiness(); model.refreshCommissioning() } }
        .confirmationDialog("Manuelles Backup freigeben?", isPresented: $model.showBackupAuthorization) {
            Button("Prüfungen bestätigen und freigeben") { model.openBackupAuthorization() }
            Button("Abbrechen", role: .cancel) { }
        } message: {
            Text("Ich bestätige die persönliche Hardware-/Snapshot-Prüfung einschließlich Quellabdeckung, Docker und Cleanup, den erfolgreichen Wiederherstellungsvergleich und die Prüfung der bisherigen Backup-Automatik. Bei Warnungen oder fehlenden Daten nicht freigeben. Es wird kein Backup gestartet und keine Automatik aktiviert.")
        }
        .confirmationDialog(model.pendingAction?.title ?? "Engine starten", isPresented: Binding(get: { model.pendingAction != nil }, set: { if !$0 { model.pendingAction = nil } })) {
            if let action = model.pendingAction { Button(action.title) { model.startEngine(action); model.pendingAction = nil } }
            Button("Abbrechen", role: .cancel) { model.pendingAction = nil }
        } message: { Text(model.pendingAction?.explanation ?? "") }
    }

    private func readinessRow(_ title: String, passed: Bool) -> some View {
        Label(title, systemImage: passed ? "checkmark.circle.fill" : "circle")
            .foregroundStyle(passed ? accent : muted)
    }

    private var automationView: some View {
        VStack(alignment: .leading, spacing: 22) {
            Text("Einmal am Tag. Gut gesichert.").font(.system(size: 28, weight: .semibold, design: .rounded))
            Text("Prüfen beim Aufwachen und Aufklappen. Sichern, wenn dein Mac bereit ist.").foregroundStyle(muted)
            HStack {
                Picker("Ansicht", selection: $model.automationScenario) {
                    Text("Konfigurierter Zeitplan").tag("")
                    Text("Szenario: offen ab 08:00").tag("due")
                    Text("Szenario: vor 08:00").tag("before-time")
                    Text("Szenario: zugeklappt").tag("closed")
                    Text("Szenario: heute gesichert").tag("successful")
                }.frame(maxWidth: 310).disabled(model.planning || model.busy)
                Spacer()
                Button { model.refreshAutomation() } label: { Label("Aktualisieren", systemImage: "arrow.clockwise") }.disabled(model.planning || model.busy)
            }
            if let report = model.automation {
                VStack(alignment: .leading, spacing: 18) {
                    HStack {
                        Image(systemName: "clock.arrow.circlepath").font(.system(size: 30, weight: .light)).foregroundStyle(accent)
                        Spacer()
                        Text(report.label).font(.system(size: 11, weight: .semibold)).foregroundStyle(accent).padding(8).background(accent.opacity(0.08), in: Capsule())
                    }
                    Text("Täglich ab \(report.startTime) Uhr").font(.system(size: 25, weight: .semibold))
                    Text("\(report.timezone) · Prüfung alle \(report.intervalSeconds / 60) Minuten").foregroundStyle(muted)
                    Divider()
                    Text(report.simulation ? "Szenarioentscheidung" : "Zeitplan-Vorschau").font(.caption).foregroundStyle(muted)
                    Text(report.decision.reason).fontWeight(.medium)
                    Text("Nächste planmäßige Freigabe: \(report.nextDueLabel)").font(.caption).foregroundStyle(muted)
                    if !report.enabled { Text("Der Zeitplan startet erst nach vollständiger Einrichtung und ausdrücklicher Aktivierung.").font(.caption).foregroundStyle(muted) }
                }.padding(24).frame(maxWidth: .infinity, alignment: .leading).background(.white, in: RoundedRectangle(cornerRadius: 16))
                HStack(spacing: 16) {
                    infoCard("TAGESLIMIT", symbol: "checkmark.circle", value: "Ein erfolgreicher Lauf", detail: "Manuelle Backups bleiben separat")
                    infoCard("WIEDERHOLUNGEN", symbol: "arrow.clockwise", value: "Max. \(report.maxDailyAttempts) Versuche", detail: "Keine Wiederholung bei Warnungen")
                    infoCard("RUHEZUSTAND", symbol: "moon", value: "Beim Aufwachen prüfen", detail: "Keine dauerhaften Energieänderungen")
                }
                if report.simulation {
                    Label("Reine Szenario-Vorschau. Keine Hardwareprüfung und kein Backupstart.", systemImage: "sparkles").font(.caption).foregroundStyle(accent)
                } else {
                    VStack(alignment: .leading, spacing: 12) {
                        HStack {
                            Button("Automatik einrichten …") { model.pendingAutomationAction = .register }.disabled(!report.canManage || model.busy || model.planning)
                            Button(report.paused ? "Fortsetzen …" : "Pausieren") {
                                if report.paused { model.pendingAutomationAction = .resume } else { model.manageAutomation(.pause) }
                            }.disabled(!(report.paused ? report.canManage : report.canPause) || (model.busy && report.paused) || model.planning)
                            Spacer()
                            Text(!report.canManage ? "Voraussetzung fehlt: geschützte Installation und vollständige Abnahme (Details unten)." : report.registered ? "Eigene LaunchAgent-Datei vorhanden" : "Kein eigener LaunchAgent eingerichtet").font(.caption).foregroundStyle(muted)
                        }
                        if let last = report.journalDecision { Text("Letzte Automatikentscheidung: \(last.reason)").font(.caption).foregroundStyle(muted) }
                        ForEach(report.reasons, id: \.self) { Text("• " + $0).font(.caption).foregroundStyle(muted) }
                    }
                    Toggle("Beim Aufwachen zusätzlich auf fälliges Backup prüfen", isOn: $model.wakeChecksEnabled)
                        .disabled(model.busy || model.planning)
                    Text("Gilt, solange die Menüleisten-App läuft. Uhrzeit, Pause und Tageslimit gelten auch beim Aufwachen; der 15-Minuten-Takt bleibt unabhängig davon aktiv.").font(.caption).foregroundStyle(muted)
                    Button("Jetzt auf fälliges Backup prüfen") { model.startEngine(.backup, scheduled: true) }
                        .disabled(!report.canManage || !report.registered || report.paused || model.busy || model.planning)
                    if let error = report.lastError { Label("Letzter Automatikfehler: " + error, systemImage: "exclamationmark.triangle").font(.caption).foregroundStyle(.orange) }
                    Text(report.note).font(.caption).foregroundStyle(muted).lineSpacing(4)
                }
            } else {
                ProgressView("Zeitplan wird gelesen …").padding(.vertical, 30)
            }
        }
        .onAppear { if !export { model.refreshAutomation() } }
        .onChange(of: model.automationScenario) { _, _ in model.refreshAutomation() }
        .confirmationDialog("Automatische Backups aktivieren?", isPresented: Binding(get: { model.pendingAutomationAction != nil }, set: { if !$0 { model.pendingAutomationAction = nil } })) {
            if let action = model.pendingAutomationAction { Button(action == .register ? "Eigenen LaunchAgent einrichten" : "Automatik fortsetzen") { model.manageAutomation(action); model.pendingAutomationAction = nil } }
            Button("Abbrechen", role: .cancel) { model.pendingAutomationAction = nil }
        } message: { Text("Nach Freigabe kann die Engine selbständig Backups starten und Docker dafür kurz anhalten. Die bisherigen Backup-Agenten werden nicht verändert.") }
    }

    @ViewBuilder private func profileField(_ title: String, text: Binding<String>) -> some View {
        // ImageRenderer cannot render AppKit-backed editable text fields.
        if export {
            Text(text.wrappedValue.isEmpty ? title : text.wrappedValue)
                .foregroundStyle(text.wrappedValue.isEmpty ? muted : ink)
                .frame(maxWidth: .infinity, alignment: .leading).padding(6)
                .background(canvas, in: RoundedRectangle(cornerRadius: 5))
                .overlay(RoundedRectangle(cornerRadius: 5).stroke(muted.opacity(0.25)))
        } else { TextField(title, text: text) }
    }

    private var assistant: some View {
        VStack(alignment: .leading, spacing: 18) {
            Text("Zugänge vervollständigen.").font(.system(size: 28, weight: .semibold, design: .rounded))
            Text("Bearbeite das lokale Projektprofil. Unabhängige Nachweise machen die nächsten Schritte überprüfbar.").foregroundStyle(muted)
            HStack {
                Button("Profil neu laden") { model.profileAction("read") }
                Button("Lokale Borg-Hinweise suchen") { model.profileAction("discover") }.disabled(model.draft == nil).help("Zuerst das Rechnerprofil laden.")
                if model.editingProfile { ProgressView().controlSize(.small) }
            }.disabled(model.editingProfile || model.busy || model.assessing || model.planning || model.inspecting)
            if let draft = model.draft {
                VStack(alignment: .leading, spacing: 15) {
                    Text(draft.repositoryURL).font(.caption.monospaced()).textSelection(.enabled)
                    profileField("Repository-ID · 64 Hex-Zeichen", text: Binding(get: { model.editRepositoryID }, set: {
                        if model.editRepositoryID != $0 {
                            model.editRepositoryConfirmed = false; model.editGuardConfirmed = false
                            model.editRepositoryReference = ""; model.editGuardReference = ""
                        }
                        model.editRepositoryID = $0
                    }))
                    HStack {
                        profileField("Pfad zum bestehenden SSH-Schlüssel", text: $model.editKeyPath)
                        Button("Auswählen …") { model.chooseKey() }
                    }
                    Toggle("Repository-ID unabhängig geprüft", isOn: $model.editRepositoryConfirmed)
                    profileField("Nachweis zur Repository-ID · Quelle / Prüfdatum", text: $model.editRepositoryReference)
                    Divider()
                    profileField("UUID des serverseitigen Backup-Datenträgers", text: Binding(get: { model.editVolumeUUID }, set: {
                        if model.editVolumeUUID != $0 { model.editGuardConfirmed = false; model.editGuardReference = "" }
                        model.editVolumeUUID = $0
                    }))
                    Toggle("Serverseitigen Datenträger- und Repository-Guard unabhängig geprüft", isOn: $model.editGuardConfirmed)
                    profileField("Guard-Nachweis · Quelle / Prüfdatum", text: $model.editGuardReference)
                    Text("Keine Passwörter oder Schlüsselinhalte eintragen. Ein lokaler Historieneintrag bestätigt weder die aktuelle Repository-Identität noch den Server-Guard.").font(.caption).foregroundStyle(muted)
                }.textFieldStyle(.roundedBorder).padding(22).background(.white, in: RoundedRectangle(cornerRadius: 16))
                    .disabled(model.editingProfile || model.busy)
                if !draft.hints.isEmpty {
                    VStack(alignment: .leading, spacing: 10) {
                        Text("Lokale Hinweise · unbestätigt").fontWeight(.semibold)
                        ForEach(draft.hints) { hint in
                            HStack {
                                VStack(alignment: .leading) {
                                    Text(hint.value).font(.caption.monospaced()).textSelection(.enabled)
                                    Text(hint.source).font(.caption2).foregroundStyle(muted)
                                }
                                Spacer()
                                Button("ID übernehmen") {
                                    model.editRepositoryID = hint.value
                                    model.editRepositoryConfirmed = false; model.editGuardConfirmed = false
                                    model.editRepositoryReference = ""; model.editGuardReference = ""
                                }.disabled(model.editingProfile || model.busy)
                            }
                        }
                    }.padding(18).background(.white, in: RoundedRectangle(cornerRadius: 12))
                }
                Text(draft.note).font(.caption).foregroundStyle(muted)
                HStack {
                    Button("Projektprofil speichern …") { model.confirmProfileSave = true }
                        .buttonStyle(.borderedProminent).tint(accent)
                        .disabled(model.editingProfile || model.busy || model.assessing || model.planning || model.inspecting)
                    Text(model.profileNotice).font(.caption).foregroundStyle(accent)
                }
                VStack(alignment: .leading, spacing: 9) {
                    Text("Danach: Paket und Abnahme").fontWeight(.semibold)
                    Text("1. Neues Installationspaket aus dem geprüften Profil bauen.\n2. Geschützte Installation und Verbindung prüfen.\n3. APFS, Docker, Berechtigungen und Wiederherstellung am Zielrechner testen.\n4. Bisherige Automatik prüfen und die neue Automatik ausdrücklich freigeben.")
                        .font(.caption).foregroundStyle(muted).lineSpacing(5)
                    Button("Einrichtungsstatus ansehen →") { model.section = .setup }.buttonStyle(.plain).foregroundStyle(accent)
                }.padding(20).frame(maxWidth: .infinity, alignment: .leading).background(.white, in: RoundedRectangle(cornerRadius: 12))
            }
        }
        .onAppear { if !export && model.draft == nil { model.profileAction("read") } }
        .confirmationDialog("Projektprofil speichern?", isPresented: $model.confirmProfileSave) {
            Button("Validieren und lokal speichern") { model.profileAction("save") }
            Button("Abbrechen", role: .cancel) { }
        } message: { Text("Die Angaben ersetzen das lokale Rechnerprofil im Projekt. Die aktive Installation wird erst durch ein neu gebautes und ausdrücklich aktiviertes Paket geändert.") }
    }

    private var configuration: some View {
        VStack(alignment: .leading, spacing: 22) {
            Text("Ein Profil für jeden Mac.").font(.system(size: 29, weight: .semibold, design: .rounded))
            Text("Die Struktur kann bereits geprüft werden. Zugangsdaten werden hier nicht gespeichert.").foregroundStyle(muted)
            if let profile = model.profile {
                VStack(alignment: .leading, spacing: 16) {
                    LabeledContent("Rechner", value: profile.host)
                    LabeledContent("Benutzer", value: profile.user)
                    LabeledContent("Benutzerverzeichnis", value: profile.home)
                    Divider()
                    Text("APFS-Volumes").fontWeight(.semibold)
                    ForEach(profile.volumes, id: \.id) { volume in
                        HStack {
                            Image(systemName: "externaldrive").foregroundStyle(accent)
                            Text(volume.mountpoint).textSelection(.enabled)
                            Spacer()
                            Text(volume.required ? "Pflichtvolume" : "Optional").font(.caption).foregroundStyle(muted)
                        }
                    }
                }.padding(24).background(.white, in: RoundedRectangle(cornerRadius: 16))
            }
            HStack {
                Button { model.inspectConfiguration() } label: { Label(model.inspecting ? "Wird geprüft …" : "Konfiguration prüfen", systemImage: "checkmark.shield") }.buttonStyle(.borderedProminent).tint(accent).disabled(model.busy || model.inspecting || !model.hasPython)
                Text("Lokal · ohne Netzwerkzugriff").font(.caption).foregroundStyle(muted)
            }
            if let inspection = model.inspection {
                VStack(alignment: .leading, spacing: 13) {
                    Label(inspection.valid ? "Konfigurationsstruktur gültig" : "Konfiguration benötigt eine Korrektur", systemImage: inspection.valid ? "checkmark.circle" : "exclamationmark.triangle").fontWeight(.semibold).foregroundStyle(inspection.valid ? accent : .orange)
                    ForEach(inspection.issues, id: \.self) { Text("• " + $0).foregroundStyle(muted) }
                    Text(inspection.ready ? "Technische Parameter vollständig. Der Produktivstart bleibt in dieser Vorschau gesperrt." : "Für echte Backups müssen diese Angaben noch ergänzt werden.").font(.caption).foregroundStyle(muted)
                }.padding(24).frame(maxWidth: .infinity, alignment: .leading).background(.white, in: RoundedRectangle(cornerRadius: 16))
            }
        }
    }

    private var logs: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack {
                VStack(alignment: .leading, spacing: 7) {
                    Text("Jeder Schritt nachvollziehbar.").font(.system(size: 27, weight: .semibold, design: .rounded))
                    Text("\(model.logSource.rawValue) · \(model.selectedHost)").foregroundStyle(muted)
                }
                Spacer()
                Button("Aktualisieren") { model.refreshLogs() }
                Button("Kopieren") { model.copyLog() }.disabled(model.selectedLog.isEmpty)
                Button("Im Finder zeigen") { model.showSelectedLog() }.disabled(model.selectedLog.isEmpty)
            }
            Picker("Quelle", selection: $model.logSource) {
                Text("Produktive Protokolle").tag(LogSource.main)
                Text("Simulation · getrennte Vorschau").tag(LogSource.simulation)
            }
            HStack {
                Picker("Kategorie", selection: $model.logCategory) {
                    ForEach(model.logCategories, id: \.self) { Text($0).tag($0) }
                }
                Toggle("Datum filtern", isOn: $model.filterLogDate)
                DatePicker("Datum", selection: $model.logDate, displayedComponents: .date)
            }
            Text(model.logNotice).font(.caption)
            Picker("Datei (lokale Zeit)", selection: $model.selectedLog) {
                Text("Protokoll auswählen").tag("")
                ForEach(model.filteredLogs) { entry in
                    Text(entry.date.formatted(date: .numeric, time: .standard) + " · " + entry.category + " · " + entry.url.lastPathComponent).tag(entry.id)
                }
            }
            ScrollView([.horizontal, .vertical]) {
                Text(model.logText).font(.system(size: 12, design: .monospaced)).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .topLeading).padding(22)
            }.frame(minHeight: 430).background(.white, in: RoundedRectangle(cornerRadius: 14))
        }
        .onAppear { model.refreshLogs() }
        .onChange(of: model.selectedLog) { _, _ in model.readSelectedLog() }
        .onChange(of: model.logCategory) { _, _ in model.selectedLog = ""; model.readSelectedLog() }
        .onChange(of: model.logDate) { _, _ in model.selectedLog = ""; model.readSelectedLog() }
        .onChange(of: model.filterLogDate) { _, _ in model.selectedLog = ""; model.readSelectedLog() }
    }
}

struct MenuView: View {
    @ObservedObject var model: AppModel
    @Environment(\.openWindow) private var openWindow
    var body: some View {
        VStack(alignment: .leading, spacing: 15) {
            HStack { Image(systemName: "externaldrive.fill.badge.checkmark").foregroundStyle(accent); Text("MacBorgBackup").fontWeight(.semibold); Spacer(); Text("VORSCHAU").font(.system(size: 8, weight: .bold)).foregroundStyle(accent) }
            Divider()
            Text(model.selectedHost).font(.title3).fontWeight(.semibold)
            Text(model.menuStatusTitle).font(.callout).foregroundStyle(.secondary)
            if model.isSimulating { ProgressView(value: model.demoStatus?.progress ?? 0).tint(accent) } else if model.menuBusy { ProgressView().controlSize(.small) }
            Button("Übersicht öffnen") { openWindow(id: "dashboard"); NSApp.activate(ignoringOtherApps: true) }.buttonStyle(.borderedProminent).tint(accent)
            Divider()
            Button("Beenden") { model.cancelDemo(); NSApplication.shared.terminate(nil) }.buttonStyle(.plain).font(.caption).foregroundStyle(.secondary)
        }.padding(22).frame(width: 280)
    }
}


struct BackupProgressView: View {
    @ObservedObject var model: AppModel
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack {
                Image(systemName: "externaldrive.badge.checkmark").foregroundStyle(accent)
                Text("Manuelles Backup").font(.title2.bold())
                Spacer()
                if let started = model.backupStartedAt {
                    TimelineView(.periodic(from: started, by: 1)) { context in
                        Text("\(Int(max(0, (model.backupFinishedAt ?? context.date).timeIntervalSince(started)))) s").font(.caption.monospacedDigit()).foregroundStyle(muted)
                    }
                }
            }
            if model.busy {
                ProgressView().controlSize(.small)
                Text(model.backupProgressStatus?.phaseTitle ?? "Backup wird gestartet …").font(.headline)
            } else {
                Text(model.errorMessage ?? model.backupProgressStatus?.resultLabel ?? "Backup-Aufruf beendet").font(.headline)
            }
            if let archive = model.backupProgressStatus?.archive { Text(archive).font(.caption.monospaced()).textSelection(.enabled) }
            Text(model.backupProgressStatus?.summary ?? model.backupProgressDetail)
                .font(.system(size: 11, design: .monospaced)).foregroundStyle(muted)
                .lineLimit(6).frame(maxWidth: .infinity, minHeight: 76, alignment: .topLeading).textSelection(.enabled)
            HStack {
                if model.busy { Button("Kontrolliert abbrechen") { model.cancelDemo() } }
                Spacer()
                Button(model.busy ? "Fenster schließen" : "Schließen") { model.showBackupProgress = false }
            }
            if model.busy { Text("Schließen lässt das Backup weiterlaufen.").font(.caption).foregroundStyle(muted) }
        }.padding(24).frame(width: 520)
    }
}
