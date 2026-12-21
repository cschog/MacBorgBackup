import AppKit
import Foundation
import Combine

@MainActor
final class AppModel: ObservableObject {
    @Published var draft: ProfileDraft?
    @Published var editingProfile = false
    @Published var editRepositoryID = ""
    @Published var editKeyPath = ""
    @Published var editRepositoryConfirmed = false
    @Published var editRepositoryReference = ""
    @Published var editGuardConfirmed = false
    @Published var editGuardReference = ""
    @Published var editVolumeUUID = ""
    @Published var profileNotice = ""
    @Published var confirmProfileSave = false
    @Published var commissioning: CommissioningReport?
    @Published var preparingManual = false
    @Published var manualNotice = ""
    @Published var wakeChecksEnabled = UserDefaults.standard.bool(forKey: "wakeChecksEnabled") {
        didSet { UserDefaults.standard.set(wakeChecksEnabled, forKey: "wakeChecksEnabled") }
    }
    @Published var showBackupAuthorization = false
    @Published var showBackupProgress = false
    @Published var backupStartedAt: Date?
    @Published var backupFinishedAt: Date?
    private var backupPreviousRunID: String?
    var backupProgressStatus: BackupStatus? {
        guard let status = actualStatus, status.runID != backupPreviousRunID, status.mode == "--once" else { return nil }
        return status
    }
    var backupProgressDetail: String {
        guard backupProgressStatus != nil else { return errorMessage ?? "Backup wird gestartet …" }
        return logText.replacingOccurrences(of: "\r", with: "\n").split(separator: "\n")
            .filter { !$0.hasPrefix("{") }.suffix(4).joined(separator: "\n")
    }
    let projectURL: URL
    @Published var automation: AutomationReport?
    @Published var planning = false
    @Published var automationScenario = ""
    @Published var pendingAutomationAction: AutomationAction?
    @Published var pendingAction: EngineAction?
    @Published var readiness: DeploymentReadiness?
    @Published var assessing = false
    @Published var engineAction: EngineAction?
    @Published var profiles: [HostProfile] = []
    @Published var selectedHost = ""
    @Published var section: AppSection = .overview
    @Published var scenario: DemoScenario = .success
    @Published var demoStatus: BackupStatus?
    @Published var snapshotTestStatus: BackupStatus?
    @Published var snapshotTestDiagnostic = ""
    @Published var actualStatus: BackupStatus?
    @Published var inspection: Inspection?
    @Published var busy = false
    @Published var inspecting = false
    @Published var errorMessage: String?
    @Published var logSource: LogSource = .main
    @Published var logText = "Starte einen Testlauf, um das Protokoll hier zu sehen."
    @Published var entries: [LogEntry] = []
    @Published var logCategory = "Alle"
    @Published var logDate = Date()
    @Published var filterLogDate = false
    @Published var selectedLog: String = ""
    @Published var logNotice = "Bereit"
    let logCategories = ["Alle", "Paketprüfung", "Einrichtung", "Verbindungstest", "Snapshot-Test", "Restore-Test", "Backup-Läufe", "System- und Engine-Meldungen"]
    var filteredLogs: [LogEntry] {
        entries.filter { (logCategory == "Alle" || $0.category == logCategory) && (!filterLogDate || Calendar.current.isDate($0.date, inSameDayAs: logDate)) }
    }
    func refreshLogs() {
        logNotice = "Wird ausgeführt"
        entries = []
        let roots = logSource == .simulation ? [previewURL.appendingPathComponent(selectedHost)] : [projectURL.appendingPathComponent("app/Logs"), activeLogRoot, URL(fileURLWithPath: profile?.stateDir ?? "/nonexistent")]
        for root in roots {
            guard let files = try? FileManager.default.contentsOfDirectory(at: root, includingPropertiesForKeys: [.contentModificationDateKey, .isRegularFileKey, .isSymbolicLinkKey]) else { continue }
            for url in files where ["log", "json", "txt"].contains(url.pathExtension) {
                guard let info = try? url.resourceValues(forKeys: [.contentModificationDateKey, .isRegularFileKey, .isSymbolicLinkKey]), info.isRegularFile == true, info.isSymbolicLink != true else { continue }
                let name = url.lastPathComponent.lowercased()

                var category = "System- und Engine-Meldungen"
                if name.hasPrefix("package-") { category = "Paketprüfung" }
                else if name.contains("restore") { category = "Restore-Test" }
                else if name.contains("commission") || name.contains("legacy") { category = "Einrichtung" }
                guard let handle = try? FileHandle(forReadingFrom: url) else { continue }
                let size = (try? handle.seekToEnd()) ?? 0
                try? handle.seek(toOffset: 0)
                let header = (try? handle.read(upToCount: 4096)) ?? Data()
                try? handle.seek(toOffset: size > 131_072 ? size - 131_072 : 0)
                let data = try? handle.read(upToCount: 131_072)
                try? handle.close()
                if logSource != .simulation && String(decoding: header, as: UTF8.self).contains("SIMULATION") { continue }
                let content = data.map { String(decoding: $0, as: UTF8.self) } ?? ""
                if logSource != .simulation && content.contains("SIMULATION") { continue }
                let lastLine = content.split(separator: "\n").last.map(String.init) ?? ""
                let object = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
                    ?? (try? JSONSerialization.jsonObject(with: Data(lastLine.utf8)) as? [String: Any])
                if let object {
                    if logSource != .simulation && object["simulation"] as? Bool == true { continue }
                    if let host = object["host"] as? String, host != selectedHost { continue }
                    switch object["mode"] as? String {
                    case "--check": category = "Verbindungstest"
                    case "--dry-run": category = "Snapshot-Test"
                    case "--once", "run": category = "Backup-Läufe"
                    default: break
                    }
                }
                entries.append(LogEntry(url: url, date: info.contentModificationDate ?? .distantPast, category: category))
            }
        }
        entries.sort { $0.date > $1.date }
        if !entries.contains(where: { $0.id == selectedLog }) { selectedLog = "" }
        logNotice = entries.isEmpty ? (logSource == .simulation ? "Keine Simulationsprotokolle vorhanden." : "Keine realen Protokolle vorhanden.") : "Erfolgreich abgeschlossen"
        readSelectedLog()
    }
    func readSelectedLog() {
        guard let entry = filteredLogs.first(where: { $0.id == selectedLog }) else {
            logText = logSource == .simulation ? "Simulation: Protokoll auswählen." : "Keine realen Protokolle ausgewählt oder vorhanden."
            return
        }
        loadLog(entry.url.path, under: entry.url.deletingLastPathComponent())
    }
    func copyLog() {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(logText, forType: .string)
        logNotice = "Erfolgreich abgeschlossen: Protokoll kopiert"
    }
    private var wakeObserver: AnyCancellable?
    private var child: Process?
    private var demoTask: Task<Void, Never>?

    var activityState: String {
        if preparingManual || editingProfile || assessing || inspecting || planning || busy { return "Wird ausgeführt" }
        if errorMessage != nil { return "Fehlgeschlagen" }
        switch section {
        case .setup:
            if let report = commissioning { return report.canStart ? "Erfolgreich abgeschlossen" : "Fehlgeschlagen" }
            if let report = readiness { return report.reasons.isEmpty ? "Erfolgreich abgeschlossen" : "Mit Warnungen abgeschlossen" }
        case .configuration:
            if let value = inspection { return value.valid ? (value.ready ? "Erfolgreich abgeschlossen" : "Mit Warnungen abgeschlossen") : "Fehlgeschlagen" }
        case .assistant:
            if draft != nil { return profileNotice.isEmpty ? "Bereit" : "Erfolgreich abgeschlossen" }
        case .automation:
            if let report = automation { return report.reasons.isEmpty ? "Erfolgreich abgeschlossen" : "Mit Warnungen abgeschlossen" }
        case .logs: return logNotice
        case .overview:
            if let value = demoStatus { return "Simulation: " + value.resultLabel }
        }
        return "Bereit"
    }
    var profile: HostProfile? { profiles.first { $0.host == selectedHost } }
    var previewURL: URL { projectURL.appendingPathComponent("app/PreviewData", isDirectory: true) }
    var configURL: URL { projectURL.appendingPathComponent("config/\(selectedHost)/host.json") }
    var pythonURL: URL { URL(fileURLWithPath: "/opt/homebrew/bin/python3") }
    var hasPython: Bool { FileManager.default.isExecutableFile(atPath: pythonURL.path) }
    var isSimulating: Bool { busy && engineAction == nil }
    var engineIsActive: Bool { actualStatus != nil && actualStatus?.phase != "finished" && actualStatus?.simulation != true }
    var menuBusy: Bool { busy || engineIsActive }
    var statusTitle: String { demoStatus?.resultLabel ?? "Bereit für den ersten Testlauf" }
    var menuStatusTitle: String {
        if engineAction != nil || engineIsActive { return actualStatus?.phaseTitle ?? "Engine wird gestartet" }
        return actualStatus?.resultLabel ?? statusTitle
    }
    var activeLogRoot: URL {
        URL(fileURLWithPath: readiness?.activeHost == selectedHost ? (readiness?.logDir ?? profile?.logDir ?? "/nonexistent") : (profile?.logDir ?? "/nonexistent"))
    }
    var statusSymbol: String {
        if isSimulating { return "arrow.triangle.2.circlepath" }
        guard let code = demoStatus?.exitCode else { return "externaldrive.badge.checkmark" }
        return code == 0 ? "checkmark.shield" : code == 1 ? "exclamationmark.triangle" : "xmark.octagon"
    }

    init(projectURL: URL) {
        self.projectURL = projectURL.resolvingSymlinksInPath()
        reloadProfiles()
        refreshStatus()
        wakeObserver = NSWorkspace.shared.notificationCenter.publisher(for: NSWorkspace.didWakeNotification)
            .sink { [weak self] _ in
                Task { @MainActor [weak self] in self?.checkAutomaticBackupOnWake() }
            }
    }

    static func locateProject() -> URL {
        let args = CommandLine.arguments
        if let i = args.firstIndex(of: "--project"), args.indices.contains(i + 1) {
            return URL(fileURLWithPath: args[i + 1]).standardizedFileURL
        }
        return Bundle.main.bundleURL.deletingLastPathComponent().deletingLastPathComponent()
    }

    func reloadProfiles() {
        let directory = projectURL.appendingPathComponent("config")
        do {
            let entries = try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)
            profiles = entries.compactMap { folder in
                guard let data = try? Data(contentsOf: folder.appendingPathComponent("host.json")) else { return nil }
                return try? JSONDecoder().decode(HostProfile.self, from: data)
            }.sorted { $0.host < $1.host }
            if !profiles.contains(where: { $0.host == selectedHost }) {
                selectedHost = profiles.first(where: { $0.host == Host.current().localizedName })?.host ?? profiles.first?.host ?? ""
            }
            if profiles.isEmpty { errorMessage = "Keine Rechnerprofile gefunden. Bitte die App aus dem Projektordner starten." }
        } catch { errorMessage = error.localizedDescription }
    }

    func profileChanged() {
        commissioning = nil; manualNotice = ""; draft = nil; profileNotice = ""; inspection = nil; automation = nil; readiness = nil; actualStatus = nil; demoStatus = nil
        logText = "Noch kein Testlauf für dieses Profil."
        refreshStatus()
        if section == .logs { refreshLogs() }
        if section == .setup { refreshReadiness(); refreshCommissioning() }
        if section == .automation { refreshAutomation() }
        if section == .assistant { profileAction("read") }
    }

    var snapshotTestReceiptURL: URL {
        let safeHost = selectedHost.replacingOccurrences(of: "/", with: "_")
        return projectURL.appendingPathComponent("app/Logs/SnapshotTests").appendingPathComponent(safeHost + ".json")
    }

    static func snapshotTestPassed(_ status: BackupStatus, release: String?, digest: String?) -> Bool {
        status.mode == "--dry-run" && status.phase == "finished" && status.exitCode == 0
            && status.simulation != true && status.deferred != true && (status.warnings ?? []).isEmpty
            && release != nil && digest != nil && status.releaseID == release && status.configDigest == digest
    }

    var currentSnapshotTest: BackupStatus? {
        guard let status = snapshotTestStatus, status.host == selectedHost,
              let readiness, readiness.integrity, readiness.activeHost == selectedHost,
              let release = readiness.releaseID, let digest = readiness.configDigest,
              status.releaseID == release, status.configDigest == digest else { return nil }
        return status
    }

    var snapshotTestPassed: Bool {
        guard let status = currentSnapshotTest else { return false }
        return Self.snapshotTestPassed(status, release: readiness?.releaseID, digest: readiness?.configDigest)
    }

    var snapshotTestTitle: String {
        guard let status = currentSnapshotTest else { return "Snapshot-Test für die aktive Version steht aus" }
        if snapshotTestPassed { return "Snapshot-Test bestanden" }
        if status.exitCode == 0 { return "Snapshot-Test nicht bestätigt: Warnungen oder zurückgestellt" }
        if status.exitCode == 1 { return "Snapshot-Test mit Warnungen (Code 1)" }
        return "Snapshot-Test fehlgeschlagen (Code \(status.exitCode.map(String.init) ?? "unbekannt"))"
    }

    func updateSnapshotTest(_ status: BackupStatus) {
        guard status.host == selectedHost, status.mode == "--dry-run", status.phase == "finished",
              status.simulation != true, snapshotTestStatus?.runID != status.runID else { return }
        snapshotTestStatus = status; snapshotTestDiagnostic = ""
        guard status.exitCode != 0, let path = status.mainLog else { return }
        let url = URL(fileURLWithPath: path).resolvingSymlinksInPath()
        guard url.path.hasPrefix(activeLogRoot.resolvingSymlinksInPath().path + "/") else { return }
        Task {
            let tail = await Self.diagnosticTail(url)
            guard snapshotTestStatus?.runID == status.runID else { return }
            snapshotTestDiagnostic = Self.engineFailureMessage(code: Int32(clamping: status.exitCode ?? 2), diagnostic: "", logTail: tail)
        }
    }

    func refreshStatus() {
        if snapshotTestStatus?.host != selectedHost {
            snapshotTestStatus = nil; snapshotTestDiagnostic = ""
            if let data = try? Data(contentsOf: snapshotTestReceiptURL), let status = try? BackupStatus.decode(data) {
                updateSnapshotTest(status)
            }
        }
        if let data = try? Data(contentsOf: previewURL.appendingPathComponent("\(selectedHost)/status.json")),
           let value = try? BackupStatus.decode(data), value.simulation == true, value.host == selectedHost {
            demoStatus = value
            if section != .logs, logSource == .simulation, let path = value.mainLog { loadLog(path, under: previewURL) }
        }
        if let profile,
           let data = try? Data(contentsOf: URL(fileURLWithPath: readiness?.activeHost == selectedHost ? (readiness?.stateDir ?? profile.stateDir) : profile.stateDir).appendingPathComponent("status.json")),
           let value = try? BackupStatus.decode(data), value.host == profile.host, value.simulation != true {
            actualStatus = value
            if value.mode == "--dry-run", value.phase == "finished", snapshotTestStatus?.runID != value.runID {
                updateSnapshotTest(value)
                let receipt = snapshotTestReceiptURL
                do {
                    try FileManager.default.createDirectory(at: receipt.deletingLastPathComponent(), withIntermediateDirectories: true)
                    try data.write(to: receipt, options: .atomic)
                } catch { snapshotTestDiagnostic = "Testergebnis konnte nicht dauerhaft gespeichert werden: " + error.localizedDescription }
            }
        }
        if section == .logs { return }
        if logSource != .simulation {
            logText = "Für dieses Profil liegt noch kein \(logSource.rawValue)-Protokoll vor."
            if let status = actualStatus,
               let path = logSource == .main ? status.mainLog : status.fallbackLog {
                loadLog(path, under: activeLogRoot)
            }
        }
    }

    func loadLog(_ path: String, under root: URL) {
        let url = URL(fileURLWithPath: path).resolvingSymlinksInPath()
        let prefix = root.resolvingSymlinksInPath().path + "/"
        guard url.path.hasPrefix(prefix),
              let attributes = try? FileManager.default.attributesOfItem(atPath: url.path),
              attributes[.type] as? FileAttributeType == .typeRegular,
              let handle = try? FileHandle(forReadingFrom: url) else { return }
        defer { try? handle.close() }
        guard let size = try? handle.seekToEnd() else { return }
        try? handle.seek(toOffset: size > 131_072 ? size - 131_072 : 0)
        if let bytes = try? handle.read(upToCount: 131_072) { logText = String(decoding: bytes, as: UTF8.self) }
    }

    func inspectConfiguration() {
        guard !preparingManual, !editingProfile, !inspecting, !busy else { return }
        inspecting = true; errorMessage = nil
        let executable = pythonURL
        let arguments = ["-I", projectURL.appendingPathComponent("engine/python/macborg-config.py").path,
                         "--config", configURL.path, "--json"]
        Task {
            do {
                let result = try await Self.runUtility(executable: executable, arguments: arguments)
                inspection = try JSONDecoder().decode(Inspection.self, from: Data(result.utf8))
            } catch { errorMessage = "Konfiguration konnte nicht geprüft werden: \(error.localizedDescription)" }
            inspecting = false
        }
    }

    nonisolated static func runUtility(executable: URL, arguments: [String], input: Data? = nil) async throws -> String {
        try await Task.detached {
            let process = Process(); process.executableURL = executable; process.arguments = arguments
            let pipe = Pipe(); process.standardOutput = pipe
            let diagnosticURL = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
            FileManager.default.createFile(atPath: diagnosticURL.path, contents: nil)
            let diagnostic = try FileHandle(forWritingTo: diagnosticURL)
            defer { try? diagnostic.close(); try? FileManager.default.removeItem(at: diagnosticURL) }
            process.standardError = diagnostic
            let stdin = Pipe()
            process.standardInput = input == nil ? FileHandle.nullDevice : stdin.fileHandleForReading
            try process.run()
            if let input { stdin.fileHandleForWriting.write(input); try? stdin.fileHandleForWriting.close() }
            let data = pipe.fileHandleForReading.readDataToEndOfFile()
            process.waitUntilExit()
            if data.isEmpty && process.terminationStatus != 0 {
                let details = (try? String(contentsOf: diagnosticURL, encoding: .utf8)) ?? ""
                throw NSError(domain: "MacBorgBackup", code: Int(process.terminationStatus), userInfo: [NSLocalizedDescriptionKey: "Prozess beendet (Code \(process.terminationStatus)): " + details])
            }
            return String(decoding: data, as: UTF8.self)
        }.value
    }

    func chooseKey() {
        let picker = NSOpenPanel(); picker.canChooseDirectories = false; picker.allowsMultipleSelection = false
        picker.message = "Bestehenden SSH-Schlüssel auswählen. Die App speichert ausschließlich den Pfad."
        picker.showsHiddenFiles = true
        if picker.runModal() == .OK, let url = picker.url { editKeyPath = url.path }
    }

    func profileAction(_ action: String) {
        guard !preparingManual, !editingProfile, !busy, !assessing, !planning, !inspecting else { return }
        let host = selectedHost
        let config = configURL
        var input: Data?
        if action == "save" {
            guard let draft, draft.host == host else { return }
            let object: [String: Any] = ["revision": draft.revision, "repository_id": editRepositoryID,
                "ssh_key_path": editKeyPath, "repository_confirmed": editRepositoryConfirmed,
                "repository_reference": editRepositoryReference, "guard_confirmed": editGuardConfirmed,
                "guard_reference": editGuardReference, "server_volume_uuid": editVolumeUUID]
            do { input = try JSONSerialization.data(withJSONObject: object) }
            catch { errorMessage = error.localizedDescription; return }
        }
        editingProfile = true; errorMessage = nil; profileNotice = ""
        let payload = input
        Task {
            defer { editingProfile = false }
            do {
                let text = try await Self.runUtility(executable: pythonURL, arguments: ["-I",
                    projectURL.appendingPathComponent("engine/python/macborg-onboarding.py").path,
                    "--project", projectURL.path, "--config", config.path, "--action", action], input: payload)
                let data = Data(text.utf8)
                if let object = try JSONSerialization.jsonObject(with: data) as? [String: Any], let error = object["error"] as? String {
                    errorMessage = error; return
                }
                let value = try JSONDecoder().decode(ProfileDraft.self, from: data)
                guard value.schemaVersion == 1, value.ok, value.host == host else { throw ModelError.unsupportedVersion }
                guard selectedHost == host else { return }
                if action == "discover", let previous = draft, previous.revision != value.revision {
                    errorMessage = "Profil wurde inzwischen geändert. Bitte neu laden, bevor du Hinweise übernimmst."
                    return
                }
                draft = value
                if action != "discover" {
                    editRepositoryID = value.repositoryID; editKeyPath = value.sshKeyPath
                    editRepositoryConfirmed = value.repositoryConfirmed; editRepositoryReference = value.repositoryReference
                    editGuardConfirmed = value.guardConfirmed; editGuardReference = value.guardReference
                    editVolumeUUID = value.serverVolumeUUID
                }
                profileNotice = action == "discover" ? "Erfolgreich abgeschlossen: lokale Hinweise gelesen (unbestätigt)." : "Erfolgreich abgeschlossen: Profil geladen."
                if action == "save" {
                    reloadProfiles(); inspection = nil; readiness = nil; automation = nil
                    profileNotice = "Projektprofil gespeichert und vollständig validiert. Ein neues Paket ist erforderlich."
                }
            } catch { errorMessage = "Profil konnte nicht bearbeitet werden: \(error.localizedDescription)" }
        }
    }

    func refreshCommissioning(open: Bool = false) {
        guard !preparingManual, !busy, !editingProfile else { return }
        preparingManual = true; commissioning = nil; manualNotice = "Wird ausgeführt"; errorMessage = nil
        let host = selectedHost
        let path = configURL.path
        Task {
            defer { preparingManual = false }
            do {
                let text = try await Self.runUtility(executable: pythonURL, arguments: ["-I",
                    projectURL.appendingPathComponent("engine/python/macborg-commission.py").path,
                    "--project", projectURL.path, "--config", path])
                let value = try JSONDecoder().decode(CommissioningReport.self, from: Data(text.utf8))
                guard value.schemaVersion == 1 else { throw ModelError.unsupportedVersion }
                guard selectedHost == host else { return }
                commissioning = value
                manualNotice = value.canStart ? "Erfolgreich abgeschlossen" : "Fehlgeschlagen: " + value.issues.joined(separator: "; ")
                if open {
                    guard value.canStart else { throw EngineCommandError.notAuthorized }
                    manualNotice = try await Self.runUtility(executable: pythonURL, arguments: ["-I", projectURL.appendingPathComponent("installer/install-package.py").path, "--host", host])
                    await updateReadiness()
                }
            } catch { manualNotice = "Fehlgeschlagen"; errorMessage = "Manuelle Inbetriebnahme: \(error.localizedDescription)" }
        }
    }

    func openBackupAuthorization() {
        guard !busy, !preparingManual, !assessing, !editingProfile,
              readiness?.activeHost == selectedHost, readiness?.canDryRun == true else { return }
        preparingManual = true; errorMessage = nil
        manualNotice = "Backup-Freigabe wird geprüft …"
        Task {
            defer { preparingManual = false }
            do {
                manualNotice = try await Self.runUtility(executable: pythonURL, arguments: ["-I", projectURL.appendingPathComponent("installer/authorize-backup.py").path])
                await updateReadiness()
            } catch { errorMessage = "Backup-Freigabe: \(error.localizedDescription)" }
        }
    }

    func refreshReadiness() {
        guard !preparingManual, !editingProfile, !assessing, !busy else { return }
        Task { await updateReadiness() }
    }

    func updateReadiness() async {
        readiness = nil
        assessing = true
        defer { assessing = false }
        let host = selectedHost
        do {
            let text = try await Self.runUtility(executable: pythonURL, arguments: ["-I", projectURL.appendingPathComponent("engine/python/macborg-readiness.py").path,
                "--config", configURL.path])
            let value = try JSONDecoder().decode(DeploymentReadiness.self, from: Data(text.utf8))
            guard value.schemaVersion == 1 else { throw ModelError.unsupportedVersion }
            if selectedHost == host { readiness = value }
        } catch { errorMessage = "Einrichtungsprüfung fehlgeschlagen: \(error.localizedDescription)" }
    }

    static func engineArguments(for action: EngineAction, readiness: DeploymentReadiness) throws -> [String] {
        guard readiness.permits(action) else { throw EngineCommandError.notAuthorized }
        return ["-I", "/Library/Application Support/MacBorgBackup/engine/python/macborg-agent.py",
                "--config", "/Library/Application Support/MacBorgBackup/config/host.json", action.rawValue]
    }

    static func isScheduledURL(_ url: URL) -> Bool {
        url.scheme?.lowercased() == "macborgbackup" && url.host?.lowercased() == "scheduled-check"
            && (url.path.isEmpty || url.path == "/") && url.query == nil && url.fragment == nil
            && url.user == nil && url.password == nil && url.port == nil
    }

    func handleScheduledURL(_ url: URL) {
        guard Self.isScheduledURL(url) else { return }
        startEngine(.backup, scheduled: true)
    }

    static func permitsScheduledCheck(_ plan: AutomationReport) -> Bool {
        !plan.simulation && plan.enabled && plan.registered && !plan.paused && plan.canManage
    }

    func checkAutomaticBackupOnWake() {
        guard wakeChecksEnabled else { return }
        startEngine(.backup, scheduled: true)
    }

    static func engineFailureMessage(code: Int32, diagnostic: String, logTail: String) -> String {
        if code == 1 {
            let causes = logTail.components(separatedBy: .newlines).filter {
                !$0.hasPrefix("{") && ($0.contains(": [Errno ") || $0.contains("file changed while we backed it up"))
            }
            return "Snapshot-Test mit Warnungen; keine Freigabe. " + (causes.isEmpty ? "Bitte das Hauptprotokoll prüfen." : causes.prefix(3).joined(separator: "\n"))
        }
        if logTail.contains("mount_apfs: volume could not be mounted: Operation not permitted") {
            return "Snapshot konnte nicht eingebunden werden (Code \(code)): macOS verweigert den Zugriff. Bitte den Festplattenvollzugriff für diese App unter Systemeinstellungen → Datenschutz & Sicherheit erneuern, die App neu starten und den Snapshot-Test wiederholen."
        }
        return diagnostic.isEmpty ? "Engine beendet mit Code \(code). Bitte das Hauptprotokoll prüfen." : diagnostic
    }

    nonisolated static func diagnosticTail(_ url: URL) async -> String {
        await Task.detached {
            guard let handle = try? FileHandle(forReadingFrom: url) else { return "" }
            defer { try? handle.close() }
            do {
                let size = try handle.seekToEnd()
                try handle.seek(toOffset: size > 65536 ? size - 65536 : 0)
                return String(decoding: try handle.readToEnd() ?? Data(), as: UTF8.self)
            } catch { return "" }
        }.value
    }

    func startEngine(_ action: EngineAction, scheduled: Bool = false) {
        guard !preparingManual, !editingProfile, !busy, !assessing else { return }
        Task {
            guard !preparingManual, !editingProfile, !busy, !assessing else { return }
            errorMessage = nil
            await updateReadiness()
            guard !busy, let readiness, readiness.activeHost == selectedHost, readiness.permits(action) else {
                errorMessage = "Dieser Schritt ist noch nicht freigegeben. Bitte die Einrichtung prüfen."
                return
            }
            do {
                let process = Process(); process.executableURL = pythonURL
                if scheduled {
                    await updateAutomation()
                    guard let plan = automation, Self.permitsScheduledCheck(plan) else { return }
                }
                var arguments = try Self.engineArguments(for: action, readiness: readiness)
                if scheduled { arguments[arguments.count - 1] = "run" }
                process.arguments = arguments
                process.standardOutput = FileHandle.nullDevice
                let pipe = Pipe(); process.standardError = pipe
                try process.run()
                child = process; busy = true; engineAction = action
                if action == .backup && !scheduled {
                    backupPreviousRunID = actualStatus?.runID
                    backupStartedAt = Date(); backupFinishedAt = nil; showBackupProgress = true
                }
                logSource = .main
                let errors = Task.detached {
                    var data = Data()
                    while let chunk = try? pipe.fileHandleForReading.read(upToCount: 4096), !chunk.isEmpty {
                        if data.count < 16384 { data.append(chunk.prefix(16384 - data.count)) }
                    }
                    return String(decoding: data, as: UTF8.self)
                }
                while process.isRunning {
                    refreshStatus()
                    if action != .check, actualStatus?.phase == "snapshots" || actualStatus?.phase == "borg" {
                        for app in NSRunningApplication.runningApplications(withBundleIdentifier: "com.docker.docker") {
                            if !app.isHidden { app.hide() }
                        }
                    }
                    try? await Task.sleep(for: .milliseconds(300))
                }
                refreshStatus()
                let diagnostic = await errors.value
                if process.terminationStatus >= 2 {
                    var tail = ""
                    if let status = actualStatus, status.phase == "finished",
                       status.exitCode == Int(process.terminationStatus), let path = status.mainLog {
                        let url = URL(fileURLWithPath: path).resolvingSymlinksInPath()
                        if url.path.hasPrefix(activeLogRoot.resolvingSymlinksInPath().path + "/") {
                            tail = await Self.diagnosticTail(url)
                        }
                    }
                    errorMessage = Self.engineFailureMessage(code: process.terminationStatus, diagnostic: diagnostic, logTail: tail)
                }
                if action == .backup { backupFinishedAt = Date() }
                busy = false; engineAction = nil; child = nil
            } catch { errorMessage = "Engine konnte nicht starten: \(error.localizedDescription)"; busy = false; engineAction = nil }
        }
    }

    func refreshAutomation() {
        guard !preparingManual, !editingProfile, !planning, !busy else { return }
        planning = true
        Task { await updateAutomation() }
    }

    func updateAutomation() async {
        automation = nil; planning = true
        defer { planning = false }
        let host = selectedHost
        var arguments = ["-I", projectURL.appendingPathComponent("engine/python/macborg-schedule.py").path,
                         "--config", configURL.path]
        if !automationScenario.isEmpty { arguments += ["--scenario", automationScenario] }
        do {
            let text = try await Self.runUtility(executable: pythonURL, arguments: arguments)
            let value = try JSONDecoder().decode(AutomationReport.self, from: Data(text.utf8))
            guard value.schemaVersion == 1, value.host == host else { throw ModelError.unsupportedVersion }
            if selectedHost == host { automation = value }
        } catch { errorMessage = "Zeitplanprüfung fehlgeschlagen: \(error.localizedDescription)" }
    }

    static func automationArguments(_ action: AutomationAction, report: AutomationReport) throws -> [String] {
        guard !report.simulation, report.schemaVersion == 1,
              (action == .pause || action == .unregister ? report.canPause : report.canManage) else { throw EngineCommandError.notAuthorized }
        return ["-I", "/Library/Application Support/MacBorgBackup/engine/python/macborg-schedule.py",
                "--config", "/Library/Application Support/MacBorgBackup/config/host.json", "--action", action.rawValue]
    }

    func manageAutomation(_ action: AutomationAction) {
        guard !planning, (action == .pause || !busy), automationScenario.isEmpty else { return }
        Task {
            guard !planning, (action == .pause || !busy) else { return }
            await updateAutomation()
            guard let report = automation, (action == .pause || !busy) else { return }
            do {
                let arguments = try Self.automationArguments(action, report: report)
                planning = true
                let text = try await Self.runUtility(executable: pythonURL, arguments: arguments)
                guard let object = try JSONSerialization.jsonObject(with: Data(text.utf8)) as? [String: Any], object["state"] != nil else {
                    throw EngineCommandError.notAuthorized
                }
            } catch { errorMessage = "Automatik konnte nicht geändert werden: \(error.localizedDescription)" }
            planning = false
            await updateAutomation()
        }
    }

    func startDemo() {
        logSource = .simulation
        guard !preparingManual, !editingProfile, !busy, !assessing, profile != nil else { return }
        errorMessage = nil
        do {
            // Preview writes are confined to the project. No engine backup modes are exposed.
            let root = previewURL.resolvingSymlinksInPath()
            guard root.path.hasPrefix(projectURL.resolvingSymlinksInPath().path + "/") else {
                throw NSError(domain: "PreviewPath", code: 1, userInfo: [NSLocalizedDescriptionKey: "Vorschaupfad außerhalb des Projekts: \(root.path) / \(projectURL.resolvingSymlinksInPath().path)"])
            }
            try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
            let previousRunID = demoStatus?.runID
            let process = Process(); process.executableURL = pythonURL
            process.arguments = ["-I", projectURL.appendingPathComponent("engine/python/macborg-preview.py").path,
                                 "--output-dir", root.path, "--host", selectedHost, "--scenario", scenario.rawValue]
            process.standardOutput = FileHandle.nullDevice; process.standardError = FileHandle.nullDevice
            try process.run()
            child = process; busy = true
            demoTask = Task {
                while process.isRunning {
                    refreshStatus()
                    try? await Task.sleep(for: .milliseconds(200))
                }
                refreshStatus()
                if demoStatus?.phase != "finished" || demoStatus?.runID == previousRunID {
                    errorMessage = "Die Simulation wurde beendet (Code \(process.terminationStatus)). Bitte erneut starten."
                }
                busy = false; child = nil
            }
        } catch { errorMessage = "Simulation konnte nicht starten: \(error.localizedDescription)" }
    }

    func cancelDemo() { child?.terminate() }
    func showProject() { NSWorkspace.shared.open(projectURL) }
    func showSelectedLog() {
        guard let entry = filteredLogs.first(where: { $0.id == selectedLog }) else { return }
        NSWorkspace.shared.activateFileViewerSelecting([entry.url])
        logNotice = "Erfolgreich abgeschlossen: Datei im Finder angezeigt"
    }
}
