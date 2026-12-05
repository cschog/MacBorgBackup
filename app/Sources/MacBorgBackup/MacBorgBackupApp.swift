import AppKit
import SwiftUI
import Carbon

@MainActor
final class BackupAppDelegate: NSObject, NSApplicationDelegate {
    static weak var model: AppModel?
    func applicationWillFinishLaunching(_ notification: Notification) {
        NSAppleEventManager.shared().setEventHandler(self, andSelector: #selector(openScheduledURL(_:withReplyEvent:)), forEventClass: AEEventClass(kInternetEventClass), andEventID: AEEventID(kAEGetURL))
    }
    @objc func openScheduledURL(_ event: NSAppleEventDescriptor, withReplyEvent reply: NSAppleEventDescriptor) {
        guard let text = event.paramDescriptor(forKeyword: AEKeyword(keyDirectObject))?.stringValue,
              let url = URL(string: text) else { return }
        Self.model?.handleScheduledURL(url)
    }
}


@main
struct MacBorgBackupApp: App {
    @NSApplicationDelegateAdaptor(BackupAppDelegate.self) private var appDelegate
    @StateObject private var model: AppModel
    init() {
        let model = AppModel(projectURL: AppModel.locateProject())
        _model = StateObject(wrappedValue: model)
        BackupAppDelegate.model = model
        // Explicit offscreen preview of the same SwiftUI view used by the app.
        let args = CommandLine.arguments
        // Local diagnostic entry points use the same permission identity as normal GUI actions.
        if args.contains("--run-connection-check") || args.contains("--run-snapshot-test") {
            let action: EngineAction = args.contains("--run-snapshot-test") ? .dryRun : .check
            Task { @MainActor in
                model.startEngine(action)
                await Task.yield()
                while model.busy || model.assessing {
                    try? await Task.sleep(for: .milliseconds(300))
                }
                NSApplication.shared.terminate(nil)
            }
        }
        if args.contains("--show-assistant") { model.section = .assistant }
        if args.contains("--show-setup") { model.section = .setup }
        if args.contains("--show-automation") { model.section = .automation }
        if let i = args.firstIndex(of: "--render-preview"), args.indices.contains(i + 1) {
            if args.contains("--setup") {
                model.section = .setup
                if let r = args.firstIndex(of: "--readiness"), args.indices.contains(r + 1),
                   let data = try? Data(contentsOf: URL(fileURLWithPath: args[r + 1])) {
                    model.readiness = try? JSONDecoder().decode(DeploymentReadiness.self, from: data)
                }
            }
            if let r = args.firstIndex(of: "--commission-report"), args.indices.contains(r + 1), let data = try? Data(contentsOf: URL(fileURLWithPath: args[r + 1])) {
                model.commissioning = try? JSONDecoder().decode(CommissioningReport.self, from: data)
            }
            if args.contains("--automation") {
                model.section = .automation
                if let r = args.firstIndex(of: "--schedule-report"), args.indices.contains(r + 1), let data = try? Data(contentsOf: URL(fileURLWithPath: args[r + 1])) {
                    model.automation = try? JSONDecoder().decode(AutomationReport.self, from: data)
                }
            }
            if args.contains("--assistant") {
                model.section = .assistant
                if let r = args.firstIndex(of: "--profile-report"), args.indices.contains(r + 1), let data = try? Data(contentsOf: URL(fileURLWithPath: args[r + 1])), let draft = try? JSONDecoder().decode(ProfileDraft.self, from: data) {
                    model.draft = draft; model.selectedHost = draft.host
                    model.editRepositoryID = draft.repositoryID; model.editKeyPath = draft.sshKeyPath
                    model.editRepositoryConfirmed = draft.repositoryConfirmed; model.editRepositoryReference = draft.repositoryReference
                    model.editGuardConfirmed = draft.guardConfirmed; model.editGuardReference = draft.guardReference
                    model.editVolumeUUID = draft.serverVolumeUUID
                }
            }
            if args.contains("--configuration") {
                model.section = .configuration
            }
            let renderer = ImageRenderer(content: DashboardView(model: model, export: true).frame(width: 1120, height: (args.contains("--setup") || args.contains("--automation") || args.contains("--assistant")) ? 1080 : 760).environment(\.colorScheme, .light))
            renderer.scale = 2
            if let image = renderer.nsImage, let tiff = image.tiffRepresentation,
               let bitmap = NSBitmapImageRep(data: tiff), let png = bitmap.representation(using: .png, properties: [:]) {
                do { try png.write(to: URL(fileURLWithPath: args[i + 1])); exit(0) }
                catch { print("Preview export failed"); exit(2) }
            }
            exit(2)
        }
    }
    var body: some Scene {
        Window("MacBorgBackup", id: "dashboard") {
            DashboardView(model: model).tint(Color(red: 0.12, green: 0.43, blue: 0.41))
                .onReceive(NotificationCenter.default.publisher(for: NSApplication.willTerminateNotification)) { _ in model.cancelDemo() }
        }
        .defaultSize(width: 1120, height: 760)
        .windowStyle(.hiddenTitleBar)
        MenuBarExtra("MacBorgBackup", systemImage: model.menuBusy ? "arrow.triangle.2.circlepath" : "externaldrive.badge.checkmark") {
            MenuView(model: model).onAppear { model.refreshStatus() }
        }.menuBarExtraStyle(.window)
    }
}
