import Cocoa
import Foundation
import ImageIO
import UniformTypeIdentifiers

struct PositionSample: Decodable {
    let status: String
    let pid: Int?
    let sequence: UInt64?
    let unix_time: Double?
    let x: Double?
    let y: Double?
    let z: Double?
    let yaw: Double?
    let pawn: String?
    let root_component: String?
    let error: String?
}

private final class MapOverlayView: NSView {
    private let mapOriginWidth = 10240.0
    private let mapOriginHeight = 8192.0
    private let mapCenterX = 95852.1902
    private let mapCenterY = 75424.9497
    private let pixelSizeRate = 39.0625

    private var mapImage: NSImage?
    private var playerArrowImage: NSImage?
    private var playerYawDegrees: Double?
    private let arrowBaseOrientationOffsetDegrees = 270.0
    private var playerPoint: CGPoint?
    private var playerOutsideMap = false
    private(set) var zoomScale: CGFloat = 1.0

    override var isFlipped: Bool { true }

    func adjustZoom(by factor: CGFloat) {
        zoomScale = min(max(zoomScale * factor, 1.0), 8.0)
        needsDisplay = true
    }

    func resetZoom() {
        zoomScale = 1.0
        needsDisplay = true
    }

    override func scrollWheel(with event: NSEvent) {
        guard event.scrollingDeltaY != 0 else { return }
        adjustZoom(by: event.scrollingDeltaY > 0 ? 1.12 : (1.0 / 1.12))
    }

    func setMapImage(_ image: NSImage?) {
        mapImage = image
        needsDisplay = true
    }

    func setPlayerArrowImage(_ image: NSImage?) {
        playerArrowImage = image
        needsDisplay = true
    }

    func setWorldPosition(x: Double, y: Double, yaw: Double?) -> (Double, Double, Bool) {
        playerYawDegrees = yaw?.isFinite == true ? yaw : nil
        let pixelX = mapOriginWidth * 0.5 + (x - mapCenterX) / pixelSizeRate
        let pixelY = mapOriginHeight * 0.5 + (y - mapCenterY) / pixelSizeRate
        let normalizedX = pixelX / mapOriginWidth
        let normalizedY = pixelY / mapOriginHeight

        let valid = normalizedX.isFinite && normalizedY.isFinite
            && normalizedX >= 0.0 && normalizedX <= 1.0
            && normalizedY >= 0.0 && normalizedY <= 1.0

        playerOutsideMap = !valid
        playerPoint = valid
            ? CGPoint(x: CGFloat(normalizedX), y: CGFloat(normalizedY))
            : nil
        needsDisplay = true
        return (pixelX, pixelY, valid)
    }

    override func draw(_ dirtyRect: NSRect) {
        NSColor(calibratedWhite: 0.055, alpha: 0.97).setFill()
        dirtyRect.fill()

        guard let image = mapImage else {
            drawPlaceholder()
            return
        }

        let fittedRect = aspectFitRect(image.size, inside: bounds.insetBy(dx: 8, dy: 8))
        let zoomedWidth = fittedRect.width * zoomScale
        let zoomedHeight = fittedRect.height * zoomScale
        let imageOrigin: CGPoint
        if zoomScale > 1.001, let point = playerPoint {
            imageOrigin = CGPoint(
                x: bounds.midX - point.x * zoomedWidth,
                y: bounds.midY - point.y * zoomedHeight
            )
        } else {
            imageOrigin = fittedRect.origin
        }
        let imageRect = NSRect(
            origin: imageOrigin,
            size: NSSize(width: zoomedWidth, height: zoomedHeight)
        )
        let clipPath = NSBezierPath(rect: bounds)
        clipPath.addClip()
        NSGraphicsContext.current?.imageInterpolation = .high
        image.draw(
            in: imageRect,
            from: NSRect(origin: .zero, size: image.size),
            operation: .sourceOver,
            fraction: 1.0,
            respectFlipped: true,
            hints: nil
        )

        if zoomScale <= 1.001 {
            let border = NSBezierPath(roundedRect: imageRect, xRadius: 5, yRadius: 5)
            border.lineWidth = 1
            NSColor.white.withAlphaComponent(0.45).setStroke()
            border.stroke()
        }

        if let point = playerPoint {
            let center = CGPoint(
                x: imageRect.minX + point.x * imageRect.width,
                y: imageRect.minY + point.y * imageRect.height
            )
            drawPlayerMarker(at: center)
        } else if playerOutsideMap {
            let message = "PLAYER OUTSIDE MAP EXTENT"
            let attributes: [NSAttributedString.Key: Any] = [
                .font: NSFont.systemFont(ofSize: 10, weight: .bold),
                .foregroundColor: NSColor.systemOrange
            ]
            (message as NSString).draw(
                at: NSPoint(x: imageRect.minX + 8, y: imageRect.minY + 8),
                withAttributes: attributes
            )
        }
    }

    private func aspectFitRect(_ imageSize: NSSize, inside rect: NSRect) -> NSRect {
        guard imageSize.width > 0, imageSize.height > 0,
              rect.width > 0, rect.height > 0 else {
            return rect
        }

        let scale = min(rect.width / imageSize.width, rect.height / imageSize.height)
        let size = NSSize(width: imageSize.width * scale, height: imageSize.height * scale)
        return NSRect(
            x: rect.midX - size.width * 0.5,
            y: rect.midY - size.height * 0.5,
            width: size.width,
            height: size.height
        )
    }

    private func drawPlayerMarker(at center: CGPoint) {
        guard let image = playerArrowImage else { return }

        let markerSize = CGFloat(max(12.0, 26.0 / pow(Double(zoomScale), 0.25)))
        let angle = CGFloat((playerYawDegrees ?? 0.0) + arrowBaseOrientationOffsetDegrees)
        let markerRect = NSRect(
            x: -markerSize * 0.5,
            y: -markerSize * 0.5,
            width: markerSize,
            height: markerSize
        )

        NSGraphicsContext.saveGraphicsState()
        let transform = NSAffineTransform()
        transform.translateX(by: center.x, yBy: center.y)
        transform.rotate(byDegrees: angle)
        transform.concat()
        image.draw(
            in: markerRect,
            from: NSRect(origin: .zero, size: image.size),
            operation: .sourceOver,
            fraction: 1.0,
            respectFlipped: false,
            hints: nil
        )
        NSGraphicsContext.restoreGraphicsState()
    }

    private func drawPlaceholder() {
        let paragraph = NSMutableParagraphStyle()
        paragraph.alignment = .center
        let attributes: [NSAttributedString.Key: Any] = [
            .font: NSFont.systemFont(ofSize: 13, weight: .medium),
            .foregroundColor: NSColor.secondaryLabelColor,
            .paragraphStyle: paragraph
        ]
        let message = "Choose the existing full map image\nfrom the SP HUD menu"
        let textRect = bounds.insetBy(dx: 18, dy: 18)
        (message as NSString).draw(in: textRect, withAttributes: attributes)
    }
}

final class HUDAppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate {
    private let outputURL: URL
    private let arrowImageURL: URL
    private var arrowImageLoaded = false
    private let mapImageDefaultsKey = "SilverPalaceHUD.MapImagePath"
    private var panel: NSWindow!
    private let zoomLabel = NSTextField(labelWithString: "ZOOM 100%")
    private var timer: Timer?
    private var statusItem: NSStatusItem!
    private let xLabel = NSTextField(labelWithString: "X  —")
    private let yLabel = NSTextField(labelWithString: "Y  —")
    private let zLabel = NSTextField(labelWithString: "Z  —")
    private let infoLabel = NSTextField(labelWithString: "Waiting for reader…")
    private let stateLabel = NSTextField(labelWithString: "NO DATA")
    private let mapInfoLabel = NSTextField(labelWithString: "NO MAP IMAGE SELECTED")
    private let mapView = MapOverlayView(frame: .zero)
    private var selectedMapURL: URL?
    private var selectedMapPixelSize: NSSize?

    init(outputPath: String, arrowPath: String) {
        self.outputURL = URL(fileURLWithPath: outputPath)
        self.arrowImageURL = URL(fileURLWithPath: arrowPath)
        super.init()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        buildPanel()
        buildMenuBarItem()
        restoreMapImage()
        restorePlayerArrowImage()
        refresh()
        timer = Timer.scheduledTimer(withTimeInterval: 0.2, repeats: true) { [weak self] _ in
            self?.refresh()
        }
    }

    func applicationWillTerminate(_ notification: Notification) {
        timer?.invalidate()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        true
    }

    private func buildPanel() {
        let size = NSSize(width: 560, height: 650)
        panel = NSWindow(
            contentRect: NSRect(origin: .zero, size: size),
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        panel.title = "Silver Palace Live Map"
        panel.minSize = NSSize(width: 390, height: 470)
        panel.maxSize = NSSize(width: 1600, height: 1400)
        panel.isReleasedWhenClosed = false
        panel.delegate = self
        panel.isMovableByWindowBackground = true
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.level = .screenSaver
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
        panel.hidesOnDeactivate = false
        panel.ignoresMouseEvents = false

        let effect = NSVisualEffectView(frame: NSRect(origin: .zero, size: size))
        effect.autoresizingMask = [.width, .height]
        effect.material = .hudWindow
        effect.blendingMode = .behindWindow
        effect.state = .active
        effect.wantsLayer = true
        effect.layer?.cornerRadius = 13
        effect.layer?.masksToBounds = true
        panel.contentView = effect

        let title = NSTextField(labelWithString: "SILVER PALACE  /  LIVE MAP")
        title.font = NSFont.systemFont(ofSize: 11, weight: .bold)
        title.textColor = .secondaryLabelColor

        configureCoordinateLabel(xLabel)
        configureCoordinateLabel(yLabel)
        configureCoordinateLabel(zLabel)

        mapInfoLabel.font = NSFont.monospacedSystemFont(ofSize: 8.5, weight: .regular)
        mapInfoLabel.textColor = .secondaryLabelColor
        mapInfoLabel.lineBreakMode = .byTruncatingMiddle

        infoLabel.font = NSFont.monospacedSystemFont(ofSize: 9, weight: .regular)
        infoLabel.textColor = .secondaryLabelColor
        infoLabel.lineBreakMode = .byTruncatingMiddle

        stateLabel.font = NSFont.systemFont(ofSize: 9, weight: .semibold)
        stateLabel.textColor = .systemOrange

        mapView.wantsLayer = true
        mapView.layer?.cornerRadius = 8
        mapView.layer?.masksToBounds = true
        mapView.translatesAutoresizingMaskIntoConstraints = false
        mapView.heightAnchor.constraint(equalTo: mapView.widthAnchor, multiplier: 0.8).isActive = true

        let coordinateStack = NSStackView(views: [xLabel, yLabel, zLabel])
        coordinateStack.orientation = .horizontal
        coordinateStack.alignment = .centerY
        coordinateStack.distribution = .fillEqually
        coordinateStack.spacing = 8

        zoomLabel.font = NSFont.monospacedSystemFont(ofSize: 10, weight: .semibold)
        zoomLabel.textColor = .secondaryLabelColor
        zoomLabel.alignment = .center
        let zoomOutButton = NSButton(title: "−", target: self, action: #selector(zoomOut))
        let zoomInButton = NSButton(title: "+", target: self, action: #selector(zoomIn))
        let zoomResetButton = NSButton(title: "Reset", target: self, action: #selector(resetZoom))
        for button in [zoomOutButton, zoomInButton, zoomResetButton] {
            button.bezelStyle = .rounded
            button.controlSize = .small
        }
        let zoomStack = NSStackView(views: [zoomOutButton, zoomLabel, zoomInButton, zoomResetButton])
        zoomStack.orientation = .horizontal
        zoomStack.alignment = .centerY
        zoomStack.spacing = 6

        let stack = NSStackView(views: [
            title,
            coordinateStack,
            zoomStack,
            mapView,
            mapInfoLabel,
            infoLabel,
            stateLabel
        ])
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.distribution = .fill
        stack.spacing = 6
        stack.translatesAutoresizingMaskIntoConstraints = false
        effect.addSubview(stack)

        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: effect.leadingAnchor, constant: 14),
            stack.trailingAnchor.constraint(equalTo: effect.trailingAnchor, constant: -14),
            stack.topAnchor.constraint(equalTo: effect.topAnchor, constant: 12),
            stack.bottomAnchor.constraint(lessThanOrEqualTo: effect.bottomAnchor, constant: -10),
            mapView.widthAnchor.constraint(equalTo: stack.widthAnchor)
        ])

        if let frame = NSScreen.main?.visibleFrame {
            panel.setFrameOrigin(NSPoint(
                x: frame.maxX - size.width - 22,
                y: frame.maxY - size.height - 28
            ))
        }
        panel.orderFrontRegardless()
        updateZoomLabel()
    }

    private func configureCoordinateLabel(_ label: NSTextField) {
        label.font = NSFont.monospacedSystemFont(ofSize: 12, weight: .medium)
        label.textColor = .labelColor
        label.lineBreakMode = .byClipping
    }

    private func buildMenuBarItem() {
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        statusItem.button?.title = "SP HUD"

        let menu = NSMenu()

        let chooseMap = NSMenuItem(
            title: "Choose Map Image…",
            action: #selector(chooseMapImage),
            keyEquivalent: ""
        )
        chooseMap.target = self
        menu.addItem(chooseMap)

        let toggle = NSMenuItem(
            title: "Hide / Show HUD",
            action: #selector(togglePanel),
            keyEquivalent: ""
        )
        toggle.target = self
        menu.addItem(toggle)

        menu.addItem(NSMenuItem.separator())

        let quit = NSMenuItem(title: "Quit HUD", action: #selector(quitHUD), keyEquivalent: "")
        quit.target = self
        menu.addItem(quit)
        statusItem.menu = menu
    }

    @objc private func chooseMapImage() {
        let app = NSApplication.shared
        let previousPolicy = app.activationPolicy()
        app.setActivationPolicy(.regular)
        app.activate(ignoringOtherApps: true)

        defer {
            app.setActivationPolicy(previousPolicy)
        }

        let chooser = NSOpenPanel()
        chooser.title = "Select the existing Silver Palace map image"
        chooser.message = "Select the already assembled full map image. No map files will be modified."
        chooser.allowedContentTypes = [UTType.image]
        chooser.canChooseFiles = true
        chooser.canChooseDirectories = false
        chooser.allowsMultipleSelection = false
        chooser.level = .modalPanel

        let response = chooser.runModal()
        guard response == .OK, let url = chooser.url else { return }
        loadMapImage(from: url, savePath: true)
    }

    private func restorePlayerArrowImage() {
        guard let source = CGImageSourceCreateWithURL(arrowImageURL as CFURL, nil),
              let cgImage = CGImageSourceCreateImageAtIndex(source, 0, nil),
              cgImage.width > 0, cgImage.height > 0 else {
            arrowImageLoaded = false
            mapView.setPlayerArrowImage(nil)
            return
        }

        let image = NSImage(
            cgImage: cgImage,
            size: NSSize(width: cgImage.width, height: cgImage.height)
        )
        mapView.setPlayerArrowImage(image)
        arrowImageLoaded = true
    }

    private func restoreMapImage() {
        guard let path = UserDefaults.standard.string(forKey: mapImageDefaultsKey) else {
            return
        }
        loadMapImage(from: URL(fileURLWithPath: path), savePath: false)
    }

    private func loadMapImage(from url: URL, savePath: Bool) {
        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
              let cgImage = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
            mapInfoLabel.stringValue = "FAILED TO LOAD MAP IMAGE: \(url.lastPathComponent)"
            mapInfoLabel.textColor = .systemRed
            return
        }

        let pixelWidth = cgImage.width
        let pixelHeight = cgImage.height
        guard pixelWidth > 0, pixelHeight > 0 else {
            mapInfoLabel.stringValue = "MAP IMAGE HAS INVALID PIXEL DIMENSIONS"
            mapInfoLabel.textColor = .systemRed
            return
        }

        let image = NSImage(
            cgImage: cgImage,
            size: NSSize(width: pixelWidth, height: pixelHeight)
        )
        selectedMapURL = url
        selectedMapPixelSize = NSSize(width: pixelWidth, height: pixelHeight)
        mapView.setMapImage(image)

        if savePath {
            UserDefaults.standard.set(url.path, forKey: mapImageDefaultsKey)
        }

        updateMapImageStatus()
    }

    private func updateMapImageStatus() {
        guard let url = selectedMapURL,
              let pixelSize = selectedMapPixelSize else {
            mapInfoLabel.stringValue = "NO MAP IMAGE SELECTED — choose one from SP HUD menu"
            mapInfoLabel.textColor = .systemOrange
            return
        }

        let actualAspect = pixelSize.width / pixelSize.height
        let expectedAspect = 10240.0 / 8192.0
        let relativeDifference = abs(actualAspect / expectedAspect - 1.0)
        if relativeDifference <= 0.01 {
            mapInfoLabel.stringValue = String(
                format: "%@ • %.0f×%.0f px • aspect matches; full extent assumed",
                url.lastPathComponent,
                pixelSize.width,
                pixelSize.height
            )
            mapInfoLabel.textColor = .secondaryLabelColor
        } else {
            mapInfoLabel.stringValue = String(
                format: "%@ • %.0f×%.0f px • ASPECT MISMATCH; alignment unverified",
                url.lastPathComponent,
                pixelSize.width,
                pixelSize.height
            )
            mapInfoLabel.textColor = .systemOrange
        }
    }

    @objc private func zoomIn() {
        mapView.adjustZoom(by: 1.25)
        updateZoomLabel()
    }

    @objc private func zoomOut() {
        mapView.adjustZoom(by: 1.0 / 1.25)
        updateZoomLabel()
    }

    @objc private func resetZoom() {
        mapView.resetZoom()
        updateZoomLabel()
    }

    private func updateZoomLabel() {
        zoomLabel.stringValue = "ZOOM \(Int((mapView.zoomScale * 100.0).rounded()))%"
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

        xLabel.stringValue = String(format: "X %12.3f", x)
        yLabel.stringValue = String(format: "Y %12.3f", y)
        zLabel.stringValue = String(format: "Z %12.3f", z)

        let mapPosition = mapView.setWorldPosition(x: x, y: y, yaw: sample.yaw)
        updateZoomLabel()
        updateMapImageStatus()

        let pawn = sample.pawn ?? "unknown"
        infoLabel.stringValue = "PID \(sample.pid ?? 0)   Pawn \(pawn)"
        if !arrowImageLoaded {
            stateLabel.stringValue = "LIVE  •  ORIGINAL img_map_arrow.png NOT LOADED"
            stateLabel.textColor = .systemOrange
        } else if mapPosition.2 {
            if let yaw = sample.yaw {
                stateLabel.stringValue = "LIVE  •  map px \(Int(mapPosition.0.rounded())), \(Int(mapPosition.1.rounded()))  •  yaw \(Int(yaw.rounded()))°"
                stateLabel.textColor = .systemGreen
            } else {
                stateLabel.stringValue = "LIVE  •  map position valid  •  HEADING UNAVAILABLE"
                stateLabel.textColor = .systemOrange
            }
        } else {
            stateLabel.stringValue = "LIVE  •  PLAYER OUTSIDE MAP EXTENT"
            stateLabel.textColor = .systemOrange
        }
    }
}

let outputPath = CommandLine.arguments.count > 1
    ? CommandLine.arguments[1]
    : "/tmp/sp_live_position.json"

let app = NSApplication.shared
let arrowPath = CommandLine.arguments.count > 2
    ? CommandLine.arguments[2]
    : URL(fileURLWithPath: CommandLine.arguments[0]).deletingLastPathComponent().appendingPathComponent("img_map_arrow.png").path
let delegate = HUDAppDelegate(outputPath: outputPath, arrowPath: arrowPath)
app.setActivationPolicy(.accessory)
app.delegate = delegate
app.run()
