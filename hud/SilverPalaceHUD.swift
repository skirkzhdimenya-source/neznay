import Cocoa
import Foundation

struct PositionSample: Decodable {
    let status: String
    let pid: Int?
    let sequence: UInt64?
    let unix_time: Double?
    let x: Double?
    let y: Double?
    let z: Double?
    let pawn: String?
    let root_component: String?
    let error: String?
}

final class HUDAppDelegate: NSObject, NSApplicationDelegate {
    private let outputURL: URL
    private var panel: NSPanel!
    private var timer: Timer?
    private var statusItem: NSStatusItem!
    private var xLabel = NSTextField(labelWithString: "X  —")
    private var yLabel = NSTextField(labelWithString: "Y  —")
    private var zLabel = NSTextField(labelWithString: "Z  —")
    private var infoLabel = NSTextField(labelWithString: "Waiting for reader…")
    private var stateLabel = NSTextField(labelWithString: "NO DATA")

    init(outputPath: String) {
        self.outputURL = URL(fileURLWithPath: outputPath)
        super.init()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        buildPanel()
        buildMenuBarItem()
        refresh()
        timer = Timer.scheduledTimer(withTimeInterval: 0.2, repeats: true) { [weak self] _ in
            self?.refresh()
        }
    }

    func applicationWillTerminate(_ notification: Notification) {
        timer?.invalidate()
    }

    private func buildPanel() {
        let size = NSSize(width: 336, height: 158)
        panel = NSPanel(
            contentRect: NSRect(origin: .zero, size: size),
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.level = .screenSaver
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
        panel.hidesOnDeactivate = false
        panel.ignoresMouseEvents = true

        let effect = NSVisualEffectView(frame: NSRect(origin: .zero, size: size))
        effect.material = .hudWindow
        effect.blendingMode = .behindWindow
        effect.state = .active
        effect.wantsLayer = true
        effect.layer?.cornerRadius = 13
        effect.layer?.masksToBounds = true
        panel.contentView = effect

        let title = NSTextField(labelWithString: "SILVER PALACE  /  LIVE POSITION")
        title.font = NSFont.systemFont(ofSize: 11, weight: .bold)
        title.textColor = .secondaryLabelColor

        configureCoordinateLabel(xLabel)
        configureCoordinateLabel(yLabel)
        configureCoordinateLabel(zLabel)

        infoLabel.font = NSFont.monospacedSystemFont(ofSize: 9, weight: .regular)
        infoLabel.textColor = .secondaryLabelColor
        stateLabel.font = NSFont.systemFont(ofSize: 9, weight: .semibold)
        stateLabel.textColor = .systemOrange

        let stack = NSStackView(views: [title, xLabel, yLabel, zLabel, infoLabel, stateLabel])
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.distribution = .fill
        stack.spacing = 4
        stack.translatesAutoresizingMaskIntoConstraints = false
        effect.addSubview(stack)

        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: effect.leadingAnchor, constant: 15),
            stack.trailingAnchor.constraint(lessThanOrEqualTo: effect.trailingAnchor, constant: -12),
            stack.topAnchor.constraint(equalTo: effect.topAnchor, constant: 12),
            stack.bottomAnchor.constraint(lessThanOrEqualTo: effect.bottomAnchor, constant: -10)
        ])

        if let frame = NSScreen.main?.visibleFrame {
            panel.setFrameOrigin(NSPoint(
                x: frame.maxX - size.width - 22,
                y: frame.maxY - size.height - 28
            ))
        }
        panel.orderFrontRegardless()
    }

    private func configureCoordinateLabel(_ label: NSTextField) {
        label.font = NSFont.monospacedSystemFont(ofSize: 15, weight: .medium)
        label.textColor = .labelColor
        label.lineBreakMode = .byClipping
    }

    private func buildMenuBarItem() {
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        statusItem.button?.title = "SP HUD"

        let menu = NSMenu()
        let toggle = NSMenuItem(title: "Hide / Show HUD", action: #selector(togglePanel), keyEquivalent: "")
        toggle.target = self
        menu.addItem(toggle)
        menu.addItem(NSMenuItem.separator())
        let quit = NSMenuItem(title: "Quit HUD", action: #selector(quitHUD), keyEquivalent: "")
        quit.target = self
        menu.addItem(quit)
        statusItem.menu = menu
    }

    @objc private func togglePanel() {
        if panel.isVisible {
            panel.orderOut(nil)
        } else {
            panel.orderFrontRegardless()
        }
    }

    @objc private func quitHUD() {
        NSApplication.shared.terminate(nil)
    }

    private func refresh() {
        guard let data = try? Data(contentsOf: outputURL),
              let sample = try? JSONDecoder().decode(PositionSample.self, from: data) else {
            stateLabel.stringValue = "WAITING FOR ROOT READER"
            stateLabel.textColor = .systemOrange
            infoLabel.stringValue = outputURL.path
            return
        }

        if sample.status != "ok" {
            stateLabel.stringValue = sample.error ?? "READ ERROR"
            stateLabel.textColor = .systemRed
            infoLabel.stringValue = "PID \(sample.pid ?? 0)"
            return
        }

        guard let timestamp = sample.unix_time,
              Date().timeIntervalSince1970 - timestamp < 2.0,
              let x = sample.x, let y = sample.y, let z = sample.z else {
            stateLabel.stringValue = "STALE DATA"
            stateLabel.textColor = .systemOrange
            infoLabel.stringValue = "Reader is not updating"
            return
        }

        xLabel.stringValue = String(format: "X  %14.3f", x)
        yLabel.stringValue = String(format: "Y  %14.3f", y)
        zLabel.stringValue = String(format: "Z  %14.3f", z)

        let pawn = sample.pawn ?? "unknown"
        infoLabel.stringValue = "PID \(sample.pid ?? 0)   Pawn \(pawn)"
        stateLabel.stringValue = "LIVE  •  sample #\(sample.sequence ?? 0)"
        stateLabel.textColor = .systemGreen
    }
}

let outputPath = CommandLine.arguments.count > 1
    ? CommandLine.arguments[1]
    : "/tmp/sp_live_position.json"

let app = NSApplication.shared
let delegate = HUDAppDelegate(outputPath: outputPath)
app.setActivationPolicy(.accessory)
app.delegate = delegate
app.run()