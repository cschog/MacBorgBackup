// Unprivileged per-user watcher. All backup decisions remain in the locked Python engine.
import AppKit
import Foundation
import IOKit
import Darwin

@MainActor
final class EventWatcher {
    let root = URL(fileURLWithPath: "/Library/Application Support/MacBorgBackup")
    var child: Process?
    var timer: Timer?
    var observer: NSObjectProtocol?
    var signalSource: DispatchSourceSignal?
    var stopping = false
    var releaseID: String?
    var rules = EventRules()

    func dictionary(_ url: URL) -> [String: Any]? {
        guard let data = try? Data(contentsOf: url) else { return nil }
        return (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
    }
    func lidOpen() -> Bool? {
        let service = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("IOPMrootDomain"))
        guard service != 0 else { return nil }
        defer { IOObjectRelease(service) }
        guard let closed = IORegistryEntryCreateCFProperty(service, "AppleClamshellState" as CFString, kCFAllocatorDefault, 0)?.takeRetainedValue() as? Bool else { return nil }
        return !closed
    }
    func start() {
        guard getuid() != 0 else { exit(77) }
        releaseID = dictionary(root.appendingPathComponent("installation.json"))?["release_id"] as? String
        observer = NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didWakeNotification, object: nil, queue: .main) { [weak self] _ in
            Task { @MainActor in self?.fire("wake") }
        }
        signal(SIGTERM, SIG_IGN)
        let source = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
        source.setEventHandler { [weak self] in
            Task { @MainActor in
                self?.stopping = true
                if self?.child?.isRunning != true { exit(0) }
            }
        }
        source.resume(); signalSource = source
        rules.lastLid = lidOpen()
        fire("login")
        timer = Timer.scheduledTimer(withTimeInterval: 15, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.poll() }
        }
    }
    func policy() -> (config: [String: Any], schedule: [String: Any], ready: Bool, paused: Bool)? {
        if FileManager.default.fileExists(atPath: root.appendingPathComponent(".maintenance").path) { return nil }
        guard let config = dictionary(root.appendingPathComponent("config/host.json")),
              let schedule = config["schedule"] as? [String: Any] else { return nil }
        guard schedule["enabled"] as? Bool == true else { if child?.isRunning != true { exit(0) }; return nil }
        guard let receipt = dictionary(root.appendingPathComponent("installation.json")) else { return nil }
        if receipt["release_id"] as? String != releaseID {
            if child?.isRunning != true { exit(75) }
            return nil
        }
        let acceptance = dictionary(root.appendingPathComponent("acceptance.json"))
        let ready = acceptance?["backup_authorized"] as? Bool == true
            && acceptance?["release_id"] as? String == releaseID
            && acceptance?["config_digest"] as? String == receipt["config_digest"] as? String
        var paused = true
        if let state = config["state_dir"] as? String {
            let controlURL = URL(fileURLWithPath: state).appendingPathComponent("automation-control.json")
            if FileManager.default.fileExists(atPath: controlURL.path) {
                let control = dictionary(controlURL)
                paused = control?["schema_version"] as? Int != 1 || control?["paused"] as? Bool != false
            } else { paused = false }
        }
        return (config, schedule, ready, paused)
    }
    func fire(_ trigger: String) {
        guard !stopping, child?.isRunning != true, let policy = policy(), policy.ready, !policy.paused else { return }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/opt/homebrew/bin/python3")
        process.arguments = ["-I", root.appendingPathComponent("engine/python/macborg-agent.py").path,
                             "--config", root.appendingPathComponent("config/host.json").path, "run", "--trigger", trigger]
        process.standardOutput = FileHandle.nullDevice; process.standardError = FileHandle.nullDevice
        do { try process.run(); child = process; rules.launched(at: Date().timeIntervalSince1970) }
        catch { print("Scheduler child could not start: \(error.localizedDescription)") }
    }
    func poll() {
        if stopping { if child?.isRunning != true { exit(0) }; return }
        guard let policy = policy() else { return }
        var calendar = Calendar(identifier: .gregorian)
        guard let zone = TimeZone(identifier: policy.schedule["timezone"] as? String ?? "") else { return }
        calendar.timeZone = zone
        let now = Date(); let components = calendar.dateComponents([.year,.month,.day,.hour,.minute], from: now)
        let day = "\(components.year ?? 0)-\(components.month ?? 0)-\(components.day ?? 0)"
        let minute = (components.hour ?? 0) * 60 + (components.minute ?? 0)
        let start = (policy.schedule["hour"] as? Int ?? 8) * 60 + (policy.schedule["minute"] as? Int ?? 0)
        let interval = policy.schedule["check_interval_seconds"] as? Double ?? 900
        let events = rules.observe(now: now.timeIntervalSince1970, day: day, minute: minute, start: start,
                                   interval: interval, lid: lidOpen(), ready: policy.ready, paused: policy.paused)
        for event in events { fire(event) }

    }
}

@main
struct WatcherMain {
    @MainActor static func main() {
        let watcher = EventWatcher()
        watcher.start()
        withExtendedLifetime(watcher) { RunLoop.main.run() }
    }
}
