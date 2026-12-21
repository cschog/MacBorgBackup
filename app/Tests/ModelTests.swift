import Foundation

enum TestError: Error { case failed(String) }

@main
struct ModelTests {
    @MainActor static func main() async throws {
        var count = 0
        func expect(_ condition: @autoclosure () throws -> Bool, _ message: String) throws {
            guard try condition() else { throw TestError.failed(message) }
            count += 1
        }
        let root = URL(fileURLWithPath: CommandLine.arguments[1])
        func status(_ version: Int = 1, code: Int? = 0, phase: String = "finished", progress: Double = 1, mode: String = "simulation", result: String? = nil) throws -> BackupStatus {
            var object: [String: Any] = ["schema_version": version, "run_id": "test", "host": "TestMac", "mode": mode, "phase": phase, "progress": progress, "simulation": true]
            if let code { object["exit_code"] = code }
            if let result { object["result_status"] = result }
            return try BackupStatus.decode(JSONSerialization.data(withJSONObject: object))
        }
        try expect(try status().resultLabel == "Erfolgreich abgeschlossen", "success label")
        try expect(try status(code: 1).resultLabel == "Mit Warnung abgeschlossen", "warning label")
        try expect(try status(code: 1, mode: "run", result: "OK_NACHSICHERUNG").resultLabel == "OK – nachgesichert", "compensated result")
        try expect(try status(code: 1, result: "UNKNOWN").resultLabel == "Mit Warnung abgeschlossen", "unknown status remains warning")
        try expect(try status(code: 2).resultLabel == "Fehler beim Backup", "error label")
        try expect(try status(code: 130).resultLabel == "Abgebrochen", "cancel label")
        try expect(try status(code: nil, phase: "borg", progress: 0.5).phaseTitle == "Dateien sichern", "phase mapping")
        do { _ = try status(9); throw TestError.failed("schema accepted") } catch ModelError.unsupportedVersion { count += 1 }
        do { _ = try status(progress: 2); throw TestError.failed("progress accepted") } catch ModelError.invalidProgress { count += 1 }
        try expect(try status(mode: "--check").resultLabel == "Verbindung geprüft", "check is not a backup success")
        try expect(try status(mode: "--dry-run").resultLabel == "Snapshot-Test bestätigt", "dry run is not an archive")
        let mountFailure = AppModel.engineFailureMessage(code: 77, diagnostic: "", logTail: "mount_apfs: volume could not be mounted: Operation not permitted")
        try expect(mountFailure.contains("Festplattenvollzugriff") && mountFailure.contains("Code 77"), "snapshot permission guidance")
        try expect(AppModel.engineFailureMessage(code: 77, diagnostic: "", logTail: "different failure").contains("Hauptprotokoll"), "code alone does not imply privacy error")
        try expect(AppModel.engineFailureMessage(code: 2, diagnostic: "specific error", logTail: "") == "specific error", "preserve other diagnostic")
        let model = AppModel(projectURL: root)
        try expect(model.logSource == .main, "real logs are the default")
        model.refreshLogs()
        try expect(model.entries.isEmpty, "no invented production logs")
        try expect(model.logText.contains("Keine realen"), "honest empty state")
        try expect(model.profiles.count == 2, "both local profiles loaded")
        try expect(model.profile != nil, "profile selection")
        try expect(model.demoStatus?.simulation != false, "simulation isolated")
        model.section = .assistant
        model.profileAction("read")
        while model.editingProfile { try await Task.sleep(for: .milliseconds(50)) }
        try expect(model.draft?.host == model.selectedHost, "assistant loads selected profile: \(model.errorMessage ?? "none"), selected \(model.selectedHost)")
        try expect(model.draft?.repositoryConfirmed == false, "assistant does not invent verification")
        model.editRepositoryID = "invalid"
        model.profileAction("save")
        while model.editingProfile { try await Task.sleep(for: .milliseconds(50)) }
        try expect(model.errorMessage != nil, "assistant surfaces failed validation")
        try expect(model.editRepositoryID == "invalid", "failed save preserves typed draft")
        model.editRepositoryID = String(repeating: "a", count: 64)
        model.profileAction("save")
        while model.editingProfile { try await Task.sleep(for: .milliseconds(50)) }
        try expect(model.draft?.repositoryID == String(repeating: "a", count: 64), "assistant saves disposable profile")
        try expect(model.errorMessage == nil, "valid assistant save accepted")
        try expect(model.profile?.repository.guardVerified == false, "candidate never approves guard")
        model.section = .overview
        model.inspectConfiguration()
        while model.inspecting { try await Task.sleep(for: .milliseconds(50)) }
        try expect(model.inspection?.valid == true, "Python config inspection")
        try expect(model.inspection?.ready == false, "open operational values")
        for (scenario, code) in [(DemoScenario.success, 0), (.warning, 1), (.failure, 2)] {
            model.scenario = scenario; model.startDemo()
            try expect(model.busy, "simulation started: \(model.errorMessage ?? "unknown")")
            while model.busy { try await Task.sleep(for: .milliseconds(50)) }
            try expect(model.demoStatus?.exitCode == code, "simulation result \(scenario)")
            try expect(model.demoStatus?.simulation == true, "simulation marker")
            try expect(model.logText.contains("SIMULATION"), "real child log read")
        }
        model.scenario = .success; model.startDemo()
        try await Task.sleep(for: .milliseconds(800))
        model.cancelDemo()
        while model.busy { try await Task.sleep(for: .milliseconds(50)) }
        try expect(model.demoStatus?.exitCode == 130, "simulation cancellation")
        try expect(model.actualStatus == nil, "no production status synthesized")
        if let profile = model.profile {
            let stateURL = URL(fileURLWithPath: profile.stateDir)
            let logURL = URL(fileURLWithPath: profile.logDir)
            try FileManager.default.createDirectory(at: stateURL, withIntermediateDirectories: true)
            try FileManager.default.createDirectory(at: logURL, withIntermediateDirectories: true)
            let mainLog = logURL.appendingPathComponent("synthetic-main.log")
            try "Synthetic actual engine log".write(to: mainLog, atomically: true, encoding: .utf8)
            let object: [String: Any] = ["schema_version": 1, "run_id": "synthetic-real", "host": profile.host,
                "mode": "--once", "phase": "finished", "exit_code": 0, "main_log": mainLog.path, "simulation": false]
            try JSONSerialization.data(withJSONObject: object).write(to: stateURL.appendingPathComponent("status.json"))
            model.logSource = .main; model.refreshStatus()
            try expect(model.actualStatus?.exitCode == 0, "synthetic real status read")
            try expect(model.demoStatus?.exitCode == 130, "simulation result remains separate")
            try expect(model.logText.contains("Synthetic actual engine log"), "real log selection")
            model.logSource = .simulation; model.refreshStatus()
            try expect(model.logText.contains("SIMULATION"), "switch back to simulation log")
        }
        model.refreshCommissioning()
        while model.preparingManual { try await Task.sleep(for: .milliseconds(50)) }
        try expect(model.commissioning?.canStart == false, "commissioning refuses a fixture without reviewed package")
        try expect(model.commissioning?.issues.isEmpty == false, "commissioning explains missing package")
        try expect(model.manualNotice.hasPrefix("Fehlgeschlagen"), "package failure is visible")
        model.logSource = .main; model.refreshLogs()
        try expect(model.entries.contains(where: { $0.category == "Paketprüfung" }), "package failure persisted")
        model.logCategory = "Paketprüfung"
        model.selectedLog = model.filteredLogs.first?.id ?? ""
        model.readSelectedLog()
        try expect(model.logText.contains("checked_at"), "inspection date displayed in log")
        model.logCategory = "Restore-Test"
        try expect(model.filteredLogs.isEmpty, "category filter excludes unrelated logs")
        model.logCategory = "Alle"
        model.filterLogDate = true; model.logDate = .distantPast
        try expect(model.filteredLogs.isEmpty, "date filter excludes other days")
        model.filterLogDate = false
        await model.updateReadiness()
        try expect(model.readiness?.profileValid == true, "offline deployment inspection")
        try expect(model.readiness?.canBackup == false, "no installed fixture backup authorization")
        var readinessObject: [String: Any] = ["schema_version": 1, "profile_valid": true, "profile_issues": [],
            "installed": true, "integrity": true, "can_check": true, "can_dry_run": true, "can_backup": false,
            "release_id": "test-release", "config_digest": String(repeating: "a", count: 64), "reasons": [], "checks": []]
        func decodeReadiness() throws -> DeploymentReadiness {
            try JSONDecoder().decode(DeploymentReadiness.self, from: JSONSerialization.data(withJSONObject: readinessObject))
        }
        if let profile = model.profile {
            readinessObject["active_host"] = profile.host
            model.readiness = try decodeReadiness()
            let stateURL = URL(fileURLWithPath: profile.stateDir).appendingPathComponent("status.json")
            let log = URL(fileURLWithPath: profile.logDir).appendingPathComponent("snapshot-permission.log")
            try "mount_apfs: volume could not be mounted: Operation not permitted".write(to: log, atomically: true, encoding: .utf8)
            var snapshot: [String: Any] = ["schema_version": 1, "run_id": "snapshot-pass", "host": profile.host,
                "mode": "--dry-run", "phase": "finished", "exit_code": 0, "warnings": [],
                "release_id": "test-release", "config_digest": String(repeating: "a", count: 64),
                "main_log": log.path, "finished_at": "2026-12-15T10:00:00Z"]
            func writeSnapshot() throws {
                try JSONSerialization.data(withJSONObject: snapshot).write(to: stateURL)
                model.refreshStatus()
            }
            try writeSnapshot()
            try expect(model.snapshotTestPassed && model.snapshotTestTitle == "Snapshot-Test bestanden", "completed snapshot appears as passed")
            try expect(model.readiness?.canBackup == false, "technical pass does not authorize backup")
            snapshot["mode"] = "--check"; snapshot["run_id"] = "later-connection-check"
            try writeSnapshot()
            let reopened = AppModel(projectURL: root)
            reopened.selectedHost = profile.host; reopened.readiness = try decodeReadiness(); reopened.refreshStatus()
            try expect(reopened.snapshotTestPassed, "snapshot receipt survives restart and subsequent check")
            readinessObject["release_id"] = "new-release"
            reopened.readiness = try decodeReadiness()
            try expect(!reopened.snapshotTestPassed && reopened.currentSnapshotTest == nil, "old release receipt does not pass")
            readinessObject["release_id"] = "test-release"
            snapshot["mode"] = "--dry-run"; snapshot["run_id"] = "snapshot-failed"; snapshot["exit_code"] = 77
            try writeSnapshot()
            for _ in 0..<40 {
                if model.snapshotTestDiagnostic.contains("Festplattenvollzugriff") { break }
                try await Task.sleep(for: .milliseconds(50))
            }
            try expect(!model.snapshotTestPassed && model.snapshotTestTitle.contains("Code 77"), "failed snapshot stays unchecked")
            try expect(model.snapshotTestDiagnostic.contains("Festplattenvollzugriff"), "failure cause loaded from snapshot log")
            try "Snapshot/path: scandir: [Errno 60] Operation timed out".write(to: log, atomically: true, encoding: .utf8)
            snapshot["run_id"] = "snapshot-borg-warning"; snapshot["exit_code"] = 1; snapshot["warnings"] = ["Borg: WARNUNGEN"]
            try writeSnapshot()
            for _ in 0..<40 {
                if model.snapshotTestDiagnostic.contains("scandir") { break }
                try await Task.sleep(for: .milliseconds(50))
            }
            try expect(model.snapshotTestTitle == "Snapshot-Test mit Warnungen (Code 1)" && !model.snapshotTestPassed, "Borg warnings shown without green checkpoint")
            try expect(model.snapshotTestDiagnostic.contains("scandir") && model.snapshotTestDiagnostic.contains("Errno 60"), "warning cause shown beside checkpoint")
            snapshot["run_id"] = "snapshot-warning"; snapshot["exit_code"] = 0; snapshot["warnings"] = ["warning"]
            try writeSnapshot()
            try expect(!model.snapshotTestPassed, "warnings prevent green checkpoint")
            snapshot["run_id"] = "snapshot-deferred"; snapshot["warnings"] = []; snapshot["deferred"] = true
            try writeSnapshot()
            try expect(!model.snapshotTestPassed, "deferred snapshot is not a pass")
            snapshot["run_id"] = "snapshot-running"; snapshot["phase"] = "snapshots"; snapshot.removeValue(forKey: "exit_code")
            try writeSnapshot()
            try expect(model.snapshotTestStatus?.runID == "snapshot-deferred", "unfinished run cannot complete checkpoint")
        }
        let staged = try decodeReadiness()
        try expect(staged.permits(.check), "installed check allowed")
        try expect(staged.permits(.dryRun), "snapshot test allowed")
        try expect(!staged.permits(.backup), "unreviewed backup refused")
        let command = try AppModel.engineArguments(for: .dryRun, readiness: staged)
        try expect(command[1] == "/Library/Application Support/MacBorgBackup/engine/python/macborg-agent.py", "fixed installed entry point")
        try expect(command.last == "--dry-run", "bounded engine mode")
        do { _ = try AppModel.engineArguments(for: .backup, readiness: staged); throw TestError.failed("backup command accepted") }
        catch EngineCommandError.notAuthorized { count += 1 }
        readinessObject["can_backup"] = true
        try expect(try decodeReadiness().permits(.backup), "reviewed backup permitted")
        readinessObject["integrity"] = false
        try expect(try !decodeReadiness().permits(.backup), "tampered installation refused")
        readinessObject["integrity"] = true; readinessObject["can_check"] = false
        try expect(try !decodeReadiness().permits(.backup), "inconsistent gates refused")
        model.errorMessage = nil; model.startEngine(.backup)
        try await Task.sleep(for: .milliseconds(300))
        while model.assessing { try await Task.sleep(for: .milliseconds(50)) }
        try expect(!model.busy && model.errorMessage != nil, "missing installation never launches engine")
        await model.updateAutomation()
        try expect(model.automation?.enabled == false, "automation stays disabled in fixture")
        try expect(model.automation?.canManage == false, "no service registration without root release")
        try expect(model.automation?.conditionsAssumed == true, "offline plan is labelled as assumed")
        for (scenario, code) in [("due","due"),("before-time","before-time"),("closed","lid-closed"),("successful","already-successful"),("paused","paused")] {
            model.automationScenario = scenario; await model.updateAutomation()
            try expect(model.automation?.simulation == true, "plan scenario labelled")
            try expect(model.automation?.decision.code == code, "plan decision \(scenario)")
            if let report = model.automation {
                do { _ = try AppModel.automationArguments(.register, report: report); throw TestError.failed("scenario permitted registration") }
                catch EngineCommandError.notAuthorized { count += 1 }
            }
        }
        model.automationScenario = ""; await model.updateAutomation()
        if let report = model.automation {
            do { _ = try AppModel.automationArguments(.register, report: report); throw TestError.failed("disabled plan permitted registration") }
            catch EngineCommandError.notAuthorized { count += 1 }
        }
        try expect(AppModel.isScheduledURL(URL(string: "macborgbackup://scheduled-check")!), "scheduled URL accepted")
        for raw in ["https://scheduled-check", "macborgbackup://other", "macborgbackup://scheduled-check/backup", "macborgbackup://scheduled-check?mode=--once", "macborgbackup://user@scheduled-check"] {
            try expect(!AppModel.isScheduledURL(URL(string: raw)!), "unrelated or parameterized URL rejected")
        }
        var scheduled: [String: Any] = ["schema_version":1,"host":"TestMac","simulation":false,"enabled":true,"timezone":"Europe/Berlin","hour":5,"minute":0,"interval_seconds":900,"max_daily_attempts":2,"paused":false,"registered":true,"can_manage":true,"can_pause":true,"reasons":[],"decision":["due":true,"code":"due","reason":"test","checked_at":"2026-12-05T05:00:00Z"],"conditions_assumed":true,"note":"test"]
        func scheduledPlan() throws -> AutomationReport { try JSONDecoder().decode(AutomationReport.self, from: JSONSerialization.data(withJSONObject: scheduled)) }
        try expect(try AppModel.permitsScheduledCheck(scheduledPlan()), "registered authorized plan permits scheduled checks")
        for (field, value) in [("simulation",true),("enabled",false),("registered",false),("paused",true),("can_manage",false)] {
            let original = scheduled[field]; scheduled[field] = value
            try expect(try !AppModel.permitsScheduledCheck(scheduledPlan()), "scheduled check refuses \(field)")
            scheduled[field] = original
        }
        var rules = EventRules(); rules.lastInterval = 0
        var events = rules.observe(now: 100, day: "2026-12-02", minute: 479, start: 480, interval: 900, lid: false, ready: false, paused: false)
        try expect(!events.contains("calendar"), "not before daily hour")
        events = rules.observe(now: 110, day: "2026-12-02", minute: 480, start: 480, interval: 900, lid: true, ready: true, paused: false)
        try expect(events.contains("calendar"), "eight oclock event")
        try expect(events.contains("lid-open"), "opening lid event")
        try expect(events.contains("reviewed"), "new authorization event")
        rules.launched(at: 110)
        events = rules.observe(now: 125, day: "2026-12-02", minute: 481, start: 480, interval: 900, lid: true, ready: true, paused: true)
        try expect(!events.contains("calendar") && !events.contains("lid-open"), "no duplicate steady events")
        events = rules.observe(now: 130, day: "2026-12-02", minute: 481, start: 480, interval: 900, lid: true, ready: true, paused: false)
        try expect(events.contains("resume"), "resume event")
        events = rules.observe(now: 1010, day: "2026-12-02", minute: 496, start: 480, interval: 900, lid: true, ready: true, paused: false)
        try expect(events.contains("interval"), "fifteen minute event")
        events = rules.observe(now: 2000, day: "2026-12-03", minute: 480, start: 480, interval: 900, lid: nil, ready: true, paused: false)
        try expect(events.contains("calendar"), "new day event")
        print("Swift model/app integration: \(count) checks passed")
    }
}
