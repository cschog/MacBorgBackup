import Foundation

struct HostProfile: Decodable, Identifiable, Sendable {
    struct Volume: Decodable, Sendable {
        let id: String
        let mountpoint: String
        let required: Bool
        let sources: [String]
    }
    struct Repository: Decodable, Sendable {
        let url: String
        let id: String?
        let guardVerified: Bool
        enum CodingKeys: String, CodingKey { case url, id; case guardVerified = "guard_verified" }
    }
    let host: String
    let user: String
    let home: String
    let volumes: [Volume]
    let repository: Repository
    let stateDir: String
    let logDir: String
    var id: String { host }
    enum CodingKeys: String, CodingKey {
        case host, user, home, volumes, repository
        case stateDir = "state_dir", logDir = "log_dir"
    }
}

struct BackupStatus: Decodable, Sendable {
    let schemaVersion: Int
    let runID: String
    let host: String
    let mode: String
    let phase: String
    let releaseID: String?
    let configDigest: String?
    let resultStatus: String?
    let exitCode: Int?
    let startedAt: String?
    let finishedAt: String?
    let mainLog: String?
    let fallbackLog: String?
    let archive: String?
    let progress: Double?
    let simulation: Bool?
    let warnings: [String]?
    let error: String?
    let deferred: Bool?
    let summary: String?
    enum CodingKeys: String, CodingKey {
        case host, mode, phase, archive, progress, simulation, warnings, error, deferred, summary
        case releaseID = "release_id", configDigest = "config_digest"
        case resultStatus = "result_status"
        case schemaVersion = "schema_version", runID = "run_id", exitCode = "exit_code"
        case startedAt = "started_at", finishedAt = "finished_at", mainLog = "main_log", fallbackLog = "fallback_log"
    }
    static func decode(_ data: Data) throws -> Self {
        let value = try JSONDecoder().decode(Self.self, from: data)
        guard value.schemaVersion == 1 else { throw ModelError.unsupportedVersion }
        if let progress = value.progress, !(0...1).contains(progress) { throw ModelError.invalidProgress }
        return value
    }
    var resultLabel: String {
        guard phase == "finished" else { return phaseTitle }
        if deferred == true { return "Backup zurückgestellt" }
        if exitCode == 130 || exitCode == 143 { return "Abgebrochen" }
        if mode == "--check" { return exitCode == 0 ? "Verbindung geprüft" : exitCode == 1 ? "Prüfung mit Warnung" : "Verbindungsprüfung fehlgeschlagen" }
        if mode == "--dry-run" { return exitCode == 0 ? "Snapshot-Test bestätigt" : exitCode == 1 ? "Snapshot-Test mit Warnung" : "Snapshot-Test fehlgeschlagen" }
        if exitCode == 1 && resultStatus == "OK_NACHSICHERUNG" { return "OK – nachgesichert" }
        switch exitCode {
        case 0: return "Erfolgreich abgeschlossen"
        case 1: return "Mit Warnung abgeschlossen"
        case 130, 143: return "Abgebrochen"
        default: return "Fehler beim Backup"
        }
    }
    var phaseTitle: String {
        switch phase {
        case "preflight": return "Konfiguration prüfen"
        case "config-backup": return "Konfiguration sichern"
        case "docker-prepare": return "Anwendungen vorbereiten"
        case "snapshots": return "Snapshots erstellen"
        case "borg": return "Dateien sichern"
        case "fallback": return "Cloud-Dateien nachsichern"
        case "verification": return "SHA256 prüfen"
        case "cleanup": return "Aufräumen und Bericht erstellen"
        case "finished": return "Abgeschlossen"
        default: return "Backup vorbereiten"
        }
    }
}

enum ModelError: Error { case unsupportedVersion, invalidProgress }

struct Inspection: Decodable, Sendable {
    let valid: Bool
    let ready: Bool
    let issues: [String]
}

enum DemoScenario: String, CaseIterable, Identifiable {
    case success, warning, failure
    var id: String { rawValue }
    var title: String {
        switch self { case .success: "Erfolg"; case .warning: "Cloud-Warnung"; case .failure: "Verbindungsfehler" }
    }
}

enum AppSection: String, CaseIterable, Identifiable {
    case overview = "Übersicht", setup = "Einrichtung", assistant = "Assistent", automation = "Automatik", configuration = "Konfiguration", logs = "Protokolle"
    var id: String { rawValue }
    var symbol: String {
        switch self { case .overview: "square.grid.2x2"; case .setup: "checklist"; case .assistant: "wand.and.stars"; case .automation: "clock.arrow.circlepath"; case .configuration: "slider.horizontal.3"; case .logs: "doc.text" }
    }
}

enum LogSource: String, CaseIterable, Identifiable {
    case simulation = "Simulation", main = "Hauptbackup", fallback = "Nachsicherung"
    var id: String { rawValue }
}

struct DeploymentReadiness: Decodable, Sendable {
    struct Check: Decodable, Sendable, Identifiable {
        let id: String
        let label: String
        let passed: Bool
    }
    let schemaVersion: Int
    let profileValid: Bool
    let profileIssues: [String]
    let installed: Bool
    let integrity: Bool
    let canCheck: Bool
    let canDryRun: Bool
    let canBackup: Bool
    let releaseID: String?
    let configDigest: String?
    let activeHost: String?
    let stateDir: String?
    let logDir: String?
    let reasons: [String]
    let checks: [Check]
    enum CodingKeys: String, CodingKey {
        case installed, integrity, reasons, checks
        case schemaVersion = "schema_version", profileValid = "profile_valid", profileIssues = "profile_issues"
        case canCheck = "can_check", canDryRun = "can_dry_run", canBackup = "can_backup"
        case releaseID = "release_id", configDigest = "config_digest", activeHost = "active_host"
        case stateDir = "state_dir", logDir = "log_dir"
    }
    func permits(_ action: EngineAction) -> Bool {
        guard schemaVersion == 1, installed, integrity, canCheck,
              releaseID != nil, let digest = configDigest, digest.utf8.count == 64,
              digest.utf8.allSatisfy({ (48...57).contains($0) || (97...102).contains($0) }) else { return false }
        switch action { case .check: return true; case .dryRun: return canDryRun; case .backup: return canDryRun && canBackup }
    }
}

enum EngineAction: String, CaseIterable, Identifiable, Sendable {
    case check = "--check", dryRun = "--dry-run", backup = "--once"
    var id: String { rawValue }
    var title: String {
        switch self { case .check: "Verbindung prüfen"; case .dryRun: "Snapshot-Test"; case .backup: "Backup starten" }
    }
    var explanation: String {
        switch self {
        case .check: "Prüft Volumes, Schlüsselbund, SSH und Repository. Erstellt kein Archiv."
        case .dryRun: "Testet Snapshots und Quellen ohne Archiv. Docker kann dafür vorübergehend angehalten werden."
        case .backup: "Erstellt ein echtes Backup mit der geschützten Engine. Docker kann vorübergehend angehalten werden."
        }
    }
}

enum EngineCommandError: Error { case notAuthorized }

struct ScheduleDecision: Decodable, Sendable {
    let due: Bool
    let code: String
    let reason: String
    let checkedAt: String
    let nextDueAt: String?
    let attemptsToday: Int?
    enum CodingKeys: String, CodingKey {
        case due, code, reason
        case checkedAt = "checked_at", nextDueAt = "next_due_at", attemptsToday = "attempts_today"
    }
}
struct AutomationReport: Decodable, Sendable {
    let schemaVersion: Int
    let host: String
    let simulation: Bool
    let enabled: Bool
    let timezone: String
    let hour: Int
    let minute: Int
    let intervalSeconds: Int
    let maxDailyAttempts: Int
    let paused: Bool
    let registered: Bool
    let canManage: Bool
    let canPause: Bool
    let reasons: [String]
    let decision: ScheduleDecision
    let journalDecision: ScheduleDecision?
    let conditionsAssumed: Bool
    let lastError: String?
    let note: String
    enum CodingKeys: String, CodingKey {
        case host, simulation, enabled, timezone, hour, minute, paused, registered, reasons, decision, note
        case schemaVersion = "schema_version", intervalSeconds = "interval_seconds", maxDailyAttempts = "max_daily_attempts"
        case canManage = "can_manage", canPause = "can_pause", journalDecision = "journal_decision", conditionsAssumed = "conditions_assumed", lastError = "last_error"
    }
    var startTime: String { String(format: "%02d:%02d", hour, minute) }
    var label: String { simulation ? "Szenario-Vorschau" : !enabled ? "Vorbereitet, deaktiviert" : paused ? "Automatik pausiert" : registered ? "LaunchAgent-Datei vorhanden" : "Noch nicht eingerichtet" }
    var nextDueLabel: String {
        if !enabled { return "Nach Aktivierung" }
        if paused { return "Nach Fortsetzen" }
        guard let value = decision.nextDueAt else { return "Nach manueller Prüfung" }
        let parser = ISO8601DateFormatter()
        parser.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        var date = parser.date(from: value)
        if date == nil { parser.formatOptions = [.withInternetDateTime]; date = parser.date(from: value) }
        guard let date else { return value }
        let formatter = DateFormatter(); formatter.locale = Locale(identifier: "de_DE"); formatter.timeZone = TimeZone(identifier: timezone)
        formatter.dateFormat = "dd.MM., HH:mm 'Uhr'"
        return formatter.string(from: date)
    }
}

enum AutomationAction: String, Sendable { case register, unregister, pause, resume }

struct ProfileDraft: Codable, Sendable {
    struct Hint: Codable, Sendable, Identifiable {
        let value: String
        let source: String
        var id: String { value }
    }
    let schemaVersion: Int
    let ok: Bool
    let host: String
    let revision: String
    let repositoryURL: String
    let repositoryID: String
    let sshKeyPath: String
    let repositoryConfirmed: Bool
    let repositoryReference: String
    let guardConfirmed: Bool
    let guardReference: String
    let serverVolumeUUID: String
    let issues: [String]
    let hints: [Hint]
    let note: String
    enum CodingKeys: String, CodingKey {
        case ok, host, revision, issues, hints, note
        case schemaVersion = "schema_version", repositoryURL = "repository_url", repositoryID = "repository_id"
        case sshKeyPath = "ssh_key_path", repositoryConfirmed = "repository_confirmed", repositoryReference = "repository_reference"
        case guardConfirmed = "guard_confirmed", guardReference = "guard_reference", serverVolumeUUID = "server_volume_uuid"
    }
}

struct CommissioningReport: Decodable, Sendable {
    let schemaVersion: Int
    let canStart: Bool
    let issues: [String]
    let package: String?
    let releaseID: String?
    let launchPath: String?
    let checkedAt: String?
    let host: String?
    let appVersion: String?
    let engineVersion: String?
    let sha256: String?
    let profileMatch: Bool?
    let operationalReady: Bool?
    enum CodingKeys: String, CodingKey {
        case issues, package, host
        case checkedAt = "checked_at", appVersion = "app_version", engineVersion = "engine_version"
        case sha256, profileMatch = "profile_match", operationalReady = "operational_ready"
        case schemaVersion = "schema_version", canStart = "can_start", releaseID = "release_id", launchPath = "launch_path"
    }
}

struct LogEntry: Identifiable, Sendable {
    let url: URL
    let date: Date
    let category: String
    var id: String { url.path }
}
