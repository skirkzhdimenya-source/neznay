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
    private var mapFocusPoint = CGPoint(x: 0.5, y: 0.5)
    private var followsPlayer = true
    private var lastDragPoint: CGPoint?
    private var edgeIndicatorTargetVisible = false
    private var edgeIndicatorFromOpacity: CGFloat = 0.0
    private var edgeIndicatorTransitionStart = ProcessInfo.processInfo.systemUptime
    private var edgeIndicatorHasState = false

    override var isFlipped: Bool { true }

    func adjustZoom(by factor: CGFloat, around anchorPoint: CGPoint? = nil) {
        let oldScale = zoomScale
        let newScale = min(max(oldScale * factor, 1.0), 8.0)
        guard abs(newScale - oldScale) > 0.0001 else { return }

        if let image = mapImage {
            let baseRect = aspectFitRect(image.size, inside: bounds)
            let oldRect = displayedImageRect(imageSize: image.size)
            let anchorMapPoint: CGPoint? = {
                guard let anchorPoint, oldRect.width > 0, oldRect.height > 0 else { return nil }
                return CGPoint(
                    x: (anchorPoint.x - oldRect.minX) / oldRect.width,
                    y: (anchorPoint.y - oldRect.minY) / oldRect.height
                )
            }()

            zoomScale = newScale
            if let anchorMapPoint, let anchorPoint {
                let newWidth = baseRect.width * newScale
                let newHeight = baseRect.height * newScale
                let desiredOriginX = anchorPoint.x - anchorMapPoint.x * newWidth
                let desiredOriginY = anchorPoint.y - anchorMapPoint.y * newHeight
                mapFocusPoint = CGPoint(
                    x: (baseRect.midX - desiredOriginX) / newWidth,
                    y: (baseRect.midY - desiredOriginY) / newHeight
                )
                followsPlayer = false
            } else if oldScale <= 1.001 && newScale > 1.001 {
                followsPlayer = true
                mapFocusPoint = playerPoint ?? CGPoint(x: 0.5, y: 0.5)
            }

            if newScale <= 1.001 {
                zoomScale = 1.0
                mapFocusPoint = CGPoint(x: 0.5, y: 0.5)
                followsPlayer = true
            } else {
                mapFocusPoint = boundedFocusPoint(mapFocusPoint, zoom: zoomScale)
            }
        } else {
            zoomScale = newScale
        }

        needsDisplay = true
    }

    func resetZoom() {
        zoomScale = 1.0
        mapFocusPoint = CGPoint(x: 0.5, y: 0.5)
        followsPlayer = true
        needsDisplay = true
    }

    func centerOnPlayer() {
        followsPlayer = true
        if let playerPoint {
            mapFocusPoint = boundedFocusPoint(playerPoint, zoom: zoomScale)
        }
        needsDisplay = true
    }

    func animateFrame() {
        needsDisplay = true
    }

    override func scrollWheel(with event: NSEvent) {
        guard event.scrollingDeltaY != 0 else { return }
        let anchor = convert(event.locationInWindow, from: nil)
        let factor: CGFloat = event.scrollingDeltaY > 0 ? 1.12 : (1.0 / 1.12)
        adjustZoom(by: factor, around: anchor)
    }

    override func magnify(with event: NSEvent) {
        let anchor = convert(event.locationInWindow, from: nil)
        adjustZoom(by: 1.0 + event.magnification, around: anchor)
    }

    override func mouseDown(with event: NSEvent) {
        lastDragPoint = convert(event.locationInWindow, from: nil)
        NSCursor.closedHand.set()
    }

    override func mouseDragged(with event: NSEvent) {
        guard let previous = lastDragPoint,
              let image = mapImage,
              zoomScale > 1.001 else { return }
        let current = convert(event.locationInWindow, from: nil)
        let deltaX = current.x - previous.x
        let deltaY = current.y - previous.y
        lastDragPoint = current

        let baseRect = aspectFitRect(image.size, inside: bounds)
        let imageWidth = baseRect.width * zoomScale
        let imageHeight = baseRect.height * zoomScale
        guard imageWidth > 0, imageHeight > 0 else { return }

        followsPlayer = false
        mapFocusPoint.x -= deltaX / imageWidth
        mapFocusPoint.y -= deltaY / imageHeight
        mapFocusPoint = boundedFocusPoint(mapFocusPoint, zoom: zoomScale)
        needsDisplay = true
    }

    override func mouseUp(with event: NSEvent) {
        lastDragPoint = nil
        NSCursor.openHand.set()
    }

    override func resetCursorRects() {
        addCursorRect(bounds, cursor: .openHand)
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

        let finite = normalizedX.isFinite && normalizedY.isFinite
        let valid = finite
            && normalizedX >= 0.0 && normalizedX <= 1.0
            && normalizedY >= 0.0 && normalizedY <= 1.0

        playerOutsideMap = !valid
        playerPoint = finite
            ? CGPoint(x: CGFloat(normalizedX), y: CGFloat(normalizedY))
            : nil

        if zoomScale > 1.001, followsPlayer, let playerPoint, valid {
            mapFocusPoint = boundedFocusPoint(playerPoint, zoom: zoomScale)
        }

        needsDisplay = true
        return (pixelX, pixelY, valid)
    }

    override func draw(_ dirtyRect: NSRect) {
        NSColor(calibratedWhite: 0.045, alpha: 1.0).setFill()
        bounds.fill()

        guard let image = mapImage else {
            drawPlaceholder()
            return
        }

        let imageRect = displayedImageRect(imageSize: image.size)
        NSGraphicsContext.saveGraphicsState()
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
            let border = NSBezierPath(rect: bounds.insetBy(dx: 0.5, dy: 0.5))
            border.lineWidth = 1
            NSColor.white.withAlphaComponent(0.13).setStroke()
            border.stroke()
        }

        var projectedPlayerPoint: CGPoint?
        if let point = playerPoint {
            let center = CGPoint(
                x: imageRect.minX + point.x * imageRect.width,
                y: imageRect.minY + point.y * imageRect.height
            )
            projectedPlayerPoint = center
            drawPlayerMarker(at: center)
        }
        NSGraphicsContext.restoreGraphicsState()

        if let projectedPlayerPoint {
            drawOffscreenIndicator(toward: projectedPlayerPoint)
        }
    }

    private func drawOffscreenIndicator(toward target: CGPoint) {
        let margin: CGFloat = 25
        let visibleRect = bounds.insetBy(dx: margin, dy: margin)
        let shouldShow = !bounds.contains(target)
        let now = ProcessInfo.processInfo.systemUptime

        let elapsed = min(max((now - edgeIndicatorTransitionStart) / 0.25, 0.0), 1.0)
        let previousTargetOpacity: CGFloat = edgeIndicatorTargetVisible ? 1.0 : 0.0
        let currentOpacity = edgeIndicatorFromOpacity
            + (previousTargetOpacity - edgeIndicatorFromOpacity) * CGFloat(elapsed)

        if !edgeIndicatorHasState {
            edgeIndicatorHasState = true
            edgeIndicatorFromOpacity = 0.0
            edgeIndicatorTargetVisible = shouldShow
            edgeIndicatorTransitionStart = now
        } else if shouldShow != edgeIndicatorTargetVisible {
            edgeIndicatorFromOpacity = currentOpacity
            edgeIndicatorTargetVisible = shouldShow
            edgeIndicatorTransitionStart = now
        }

        let transition = min(max((now - edgeIndicatorTransitionStart) / 0.25, 0.0), 1.0)
        let targetOpacity: CGFloat = edgeIndicatorTargetVisible ? 1.0 : 0.0
        let opacity = edgeIndicatorFromOpacity
            + (targetOpacity - edgeIndicatorFromOpacity) * CGFloat(transition)
        guard opacity > 0.01 else { return }

        let center = CGPoint(x: bounds.midX, y: bounds.midY)
        let dx = target.x - center.x
        let dy = target.y - center.y
        guard dx.isFinite, dy.isFinite, abs(dx) + abs(dy) > 0.001 else { return }

        let availableX = max(1, bounds.width * 0.5 - margin)
        let availableY = max(1, bounds.height * 0.5 - margin)
        let scaleX = abs(dx) > 0.001 ? availableX / abs(dx) : CGFloat.greatestFiniteMagnitude
        let scaleY = abs(dy) > 0.001 ? availableY / abs(dy) : CGFloat.greatestFiniteMagnitude
        let rayScale = min(scaleX, scaleY)
        let indicatorCenter = CGPoint(
            x: center.x + dx * rayScale,
            y: center.y + dy * rayScale
        )

        let pulse = (now.truncatingRemainder(dividingBy: 2.0)) / 2.0
        let pulseRadius = CGFloat(10.0 + pulse * 12.0)
        let pulseAlpha = CGFloat((1.0 - pulse) * 0.58) * opacity

        NSGraphicsContext.saveGraphicsState()

        let pulseRing = NSBezierPath(ovalIn: NSRect(
            x: indicatorCenter.x - pulseRadius,
            y: indicatorCenter.y - pulseRadius,
            width: pulseRadius * 2,
            height: pulseRadius * 2
        ))
        pulseRing.lineWidth = 1.8
        NSColor(calibratedRed: 0.98, green: 0.78, blue: 0.38, alpha: pulseAlpha).setStroke()
        pulseRing.stroke()

        let halo = NSBezierPath(ovalIn: NSRect(
            x: indicatorCenter.x - 12,
            y: indicatorCenter.y - 12,
            width: 24,
            height: 24
        ))
        NSColor(calibratedWhite: 0.035, alpha: 0.86 * opacity).setFill()
        halo.fill()
        NSColor(calibratedRed: 0.96, green: 0.78, blue: 0.43, alpha: 0.9 * opacity).setStroke()
        halo.lineWidth = 1
        halo.stroke()

        if let image = playerArrowImage {
            let angle = CGFloat(atan2(Double(dy), Double(dx)) * 180.0 / Double.pi + arrowBaseOrientationOffsetDegrees)
            drawRotatedArrow(image, at: indicatorCenter, angle: angle, size: 19.0, opacity: opacity)
        } else {
            drawFallbackDirectionArrow(at: indicatorCenter, dx: dx, dy: dy, opacity: opacity)
        }

        NSGraphicsContext.restoreGraphicsState()
    }

    private func drawFallbackDirectionArrow(at center: CGPoint, dx: CGFloat, dy: CGFloat, opacity: CGFloat) {
        let angle = atan2(dy, dx)
        let transform = NSAffineTransform()
        transform.translateX(by: center.x, yBy: center.y)
        transform.rotate(byDegrees: CGFloat(angle * 180.0 / .pi))
        transform.concat()

        let arrow = NSBezierPath()
        arrow.move(to: NSPoint(x: 10, y: 0))
        arrow.line(to: NSPoint(x: -5, y: 6))
        arrow.line(to: NSPoint(x: -2, y: 0))
        arrow.line(to: NSPoint(x: -5, y: -6))
        arrow.close()
        NSColor(calibratedRed: 0.98, green: 0.80, blue: 0.48, alpha: opacity).setFill()
        arrow.fill()
    }

    private func displayedImageRect(imageSize: NSSize) -> NSRect {
        let baseRect = aspectFitRect(imageSize, inside: bounds)
        guard zoomScale > 1.001 else { return baseRect }

        let width = baseRect.width * zoomScale
        let height = baseRect.height * zoomScale
        let focus = boundedFocusPoint(mapFocusPoint, zoom: zoomScale)
        return NSRect(
            x: baseRect.midX - focus.x * width,
            y: baseRect.midY - focus.y * height,
            width: width,
            height: height
        )
    }

    private func boundedFocusPoint(_ point: CGPoint, zoom: CGFloat) -> CGPoint {
        let halfVisible = CGFloat(0.5 / Double(max(zoom, 1.0)))
        return CGPoint(
            x: min(max(point.x, halfVisible), 1.0 - halfVisible),
            y: min(max(point.y, halfVisible), 1.0 - halfVisible)
        )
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
        let markerSize = CGFloat(max(21.0, 23.0 / pow(Double(zoomScale), 0.045)))
        let angle = CGFloat((playerYawDegrees ?? 0.0) + arrowBaseOrientationOffsetDegrees)
        drawRotatedArrow(image, at: center, angle: angle, size: markerSize, opacity: 1.0)
    }

    private func drawRotatedArrow(_ image: NSImage, at center: CGPoint, angle: CGFloat, size: CGFloat, opacity: CGFloat) {
        let markerRect = NSRect(
            x: -size * 0.5,
            y: -size * 0.5,
            width: size,
            height: size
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
            fraction: opacity,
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

private final class HUDWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

private final class WindowDragView: NSView {
    override var mouseDownCanMoveWindow: Bool { true }

    override func draw(_ dirtyRect: NSRect) {
        let attributes: [NSAttributedString.Key: Any] = [
            .font: NSFont.systemFont(ofSize: 10, weight: .semibold),
            .foregroundColor: NSColor.secondaryLabelColor
        ]
        ("SILVER PALACE  /  LIVE MAP" as NSString).draw(
            at: NSPoint(x: 13, y: 8),
            withAttributes: attributes
        )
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
    private var animationTimer: Timer?
    private var statusItem: NSStatusItem!
    private var mapAspectConstraint: NSLayoutConstraint?
    private var hasSizedWindowForMap = false
    private var restoreWindowFrame: NSRect?
    private let coordinateLabel = NSTextField(labelWithString: "X —   Y —   Z —")
    private let stateLabel = NSTextField(labelWithString: "WAITING")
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
        animationTimer = Timer.scheduledTimer(withTimeInterval: 1.0 / 30.0, repeats: true) { [weak self] _ in
            self?.mapView.animateFrame()
        }
    }

    func applicationWillTerminate(_ notification: Notification) {
        timer?.invalidate()
        animationTimer?.invalidate()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        true
    }

    private func buildPanel() {
        let size = NSSize(width: 560, height: 500)
        panel = HUDWindow(
            contentRect: NSRect(origin: .zero, size: size),
            styleMask: [.borderless, .resizable],
            backing: .buffered,
            defer: false
        )
        panel.title = "Silver Palace Live Map"
        panel.minSize = NSSize(width: 420, height: 400)
        panel.maxSize = NSSize(width: 1600, height: 1400)
        panel.isReleasedWhenClosed = false
        panel.delegate = self
        panel.isMovableByWindowBackground = false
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
        effect.layer?.borderWidth = 1
        effect.layer?.borderColor = NSColor.white.withAlphaComponent(0.12).cgColor
        panel.contentView = effect

        let header = WindowDragView(frame: .zero)
        header.wantsLayer = true
        header.layer?.backgroundColor = NSColor.clear.cgColor
        header.translatesAutoresizingMaskIntoConstraints = false
        effect.addSubview(header)

        let zoomButton = makeWindowButton(
            symbol: "plus",
            color: NSColor.systemGreen.withAlphaComponent(0.95),
            action: #selector(toggleZoomState)
        )
        let minimizeButton = makeWindowButton(
            symbol: "minus",
            color: NSColor.systemYellow.withAlphaComponent(0.95),
            action: #selector(hidePanel)
        )
        let closeButton = makeWindowButton(
            symbol: "xmark",
            color: NSColor.systemRed.withAlphaComponent(0.95),
            action: #selector(quitHUD)
        )
        header.addSubview(zoomButton)
        header.addSubview(minimizeButton)
        header.addSubview(closeButton)

        NSLayoutConstraint.activate([
            header.leadingAnchor.constraint(equalTo: effect.leadingAnchor, constant: 7),
            header.trailingAnchor.constraint(equalTo: effect.trailingAnchor, constant: -7),
            header.topAnchor.constraint(equalTo: effect.topAnchor, constant: 4),
            header.heightAnchor.constraint(equalToConstant: 28),

            closeButton.trailingAnchor.constraint(equalTo: header.trailingAnchor, constant: -5),
            closeButton.centerYAnchor.constraint(equalTo: header.centerYAnchor),
            closeButton.widthAnchor.constraint(equalToConstant: 14),
            closeButton.heightAnchor.constraint(equalToConstant: 14),

            minimizeButton.trailingAnchor.constraint(equalTo: closeButton.leadingAnchor, constant: -7),
            minimizeButton.centerYAnchor.constraint(equalTo: header.centerYAnchor),
            minimizeButton.widthAnchor.constraint(equalToConstant: 14),
            minimizeButton.heightAnchor.constraint(equalToConstant: 14),

            zoomButton.trailingAnchor.constraint(equalTo: minimizeButton.leadingAnchor, constant: -7),
            zoomButton.centerYAnchor.constraint(equalTo: header.centerYAnchor),
            zoomButton.widthAnchor.constraint(equalToConstant: 14),
            zoomButton.heightAnchor.constraint(equalToConstant: 14)
        ])

        stateLabel.font = NSFont.systemFont(ofSize: 10, weight: .semibold)
        stateLabel.textColor = .systemOrange
        stateLabel.lineBreakMode = .byTruncatingTail
        stateLabel.setContentHuggingPriority(.required, for: .horizontal)

        coordinateLabel.font = NSFont.monospacedSystemFont(ofSize: 9, weight: .medium)
        coordinateLabel.textColor = .secondaryLabelColor
        coordinateLabel.lineBreakMode = .byTruncatingTail
        coordinateLabel.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)

        mapInfoLabel.font = NSFont.monospacedSystemFont(ofSize: 8, weight: .regular)
        mapInfoLabel.textColor = .secondaryLabelColor
        mapInfoLabel.lineBreakMode = .byTruncatingMiddle

        mapView.wantsLayer = true
        mapView.layer?.cornerRadius = 0
        mapView.layer?.masksToBounds = true
        mapView.translatesAutoresizingMaskIntoConstraints = false
        mapView.toolTip = "Scroll to zoom. Hold the left mouse button and drag to move the map."

        mapAspectConstraint = mapView.heightAnchor.constraint(equalTo: mapView.widthAnchor, multiplier: 0.8)
        mapAspectConstraint?.isActive = true

        zoomLabel.font = NSFont.monospacedSystemFont(ofSize: 9, weight: .semibold)
        zoomLabel.textColor = .secondaryLabelColor
        zoomLabel.alignment = .center
        zoomLabel.setContentHuggingPriority(.required, for: .horizontal)

        let zoomOutButton = NSButton(title: "−", target: self, action: #selector(zoomOut))
        let zoomInButton = NSButton(title: "+", target: self, action: #selector(zoomIn))
        let centerButton = NSButton(title: "Center", target: self, action: #selector(centerOnPlayer))
        let resetButton = NSButton(title: "1:1", target: self, action: #selector(resetZoom))
        for button in [zoomOutButton, zoomInButton, centerButton, resetButton] {
            button.bezelStyle = .rounded
            button.controlSize = .small
        }
        zoomOutButton.toolTip = "Zoom out"
        zoomInButton.toolTip = "Zoom in"
        centerButton.toolTip = "Follow the player again"
        resetButton.toolTip = "Reset zoom to 100%"

        let zoomStack = NSStackView(views: [zoomOutButton, zoomLabel, zoomInButton, centerButton, resetButton])
        zoomStack.orientation = .horizontal
        zoomStack.alignment = .centerY
        zoomStack.spacing = 4
        zoomStack.setContentHuggingPriority(.required, for: .horizontal)

        let spacer = NSView()
        spacer.setContentHuggingPriority(.defaultLow, for: .horizontal)

        let footer = NSStackView(views: [stateLabel, coordinateLabel, spacer, zoomStack])
        footer.orientation = .horizontal
        footer.alignment = .centerY
        footer.distribution = .fill
        footer.spacing = 8
        footer.translatesAutoresizingMaskIntoConstraints = false

        let stack = NSStackView(views: [mapView, footer])
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.distribution = .fill
        stack.spacing = 6
        stack.translatesAutoresizingMaskIntoConstraints = false
        effect.addSubview(stack)

        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: effect.leadingAnchor, constant: 8),
            stack.trailingAnchor.constraint(equalTo: effect.trailingAnchor, constant: -8),
            stack.topAnchor.constraint(equalTo: header.bottomAnchor, constant: 4),
            stack.bottomAnchor.constraint(equalTo: effect.bottomAnchor, constant: -8),
            mapView.widthAnchor.constraint(equalTo: stack.widthAnchor),
            footer.widthAnchor.constraint(equalTo: stack.widthAnchor),
            footer.heightAnchor.constraint(equalToConstant: 28)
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

    private func makeWindowButton(symbol: String, color: NSColor, action: Selector) -> NSButton {
        let button = NSButton(title: "", target: self, action: action)
        button.bezelStyle = .regularSquare
        button.isBordered = false
        button.image = NSImage(systemSymbolName: symbol, accessibilityDescription: nil)
        button.image?.isTemplate = true
        button.imagePosition = .imageOnly
        button.imageScaling = .scaleProportionallyDown
        button.contentTintColor = .white
        button.wantsLayer = true
        button.layer?.cornerRadius = 7
        button.layer?.backgroundColor = color.cgColor
        button.translatesAutoresizingMaskIntoConstraints = false
        return button
    }

    private func updateMapAspect(width: CGFloat, height: CGFloat) {
        guard width > 0, height > 0 else { return }
        let ratio = height / width
        mapAspectConstraint?.isActive = false
        let constraint = mapView.heightAnchor.constraint(equalTo: mapView.widthAnchor, multiplier: ratio)
        constraint.isActive = true
        mapAspectConstraint = constraint

        let minimumMapWidth: CGFloat = 420 - 16
        panel.minSize = NSSize(
            width: 420,
            height: minimumMapWidth * ratio + 78
        )

        if !hasSizedWindowForMap {
            let contentWidth = max(560, panel.contentView?.bounds.width ?? 560)
            let mapWidth = contentWidth - 16
            panel.setContentSize(NSSize(
                width: contentWidth,
                height: mapWidth * ratio + 78
            ))
            hasSizedWindowForMap = true
        }

        mapView.needsDisplay = true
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
        updateMapAspect(width: CGFloat(pixelWidth), height: CGFloat(pixelHeight))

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
        mapView.toolTip = "Scroll to zoom. Hold the left mouse button and drag to move the map.\n\(mapInfoLabel.stringValue)"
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
        zoomLabel.stringValue = "\(Int((mapView.zoomScale * 100.0).rounded()))%"
    }

    @objc private func centerOnPlayer() {
        mapView.centerOnPlayer()
        updateZoomLabel()
    }

    @objc private func togglePanel() {
        if panel.isVisible {
            panel.orderOut(nil)
        } else {
            panel.orderFrontRegardless()
        }
    }

    @objc private func hidePanel() {
        panel.orderOut(nil)
    }

    @objc private func toggleZoomState() {
        if let restore = restoreWindowFrame {
            panel.setFrame(restore, display: true, animate: true)
            restoreWindowFrame = nil
        } else if let visibleFrame = NSScreen.main?.visibleFrame {
            restoreWindowFrame = panel.frame
            panel.setFrame(visibleFrame.insetBy(dx: 42, dy: 54), display: true, animate: true)
        }
    }

    @objc private func quitHUD() {
        NSApplication.shared.terminate(nil)
    }

    private func refresh() {
        guard let data = try? Data(contentsOf: outputURL),
              let sample = try? JSONDecoder().decode(PositionSample.self, from: data) else {
            stateLabel.stringValue = "WAITING FOR READER"
            stateLabel.textColor = .systemOrange
            coordinateLabel.stringValue = "X —   Y —   Z —"
            return
        }

        if sample.status != "ok" {
            stateLabel.stringValue = sample.error ?? "READ ERROR"
            stateLabel.textColor = .systemRed
            return
        }

        guard let timestamp = sample.unix_time,
              Date().timeIntervalSince1970 - timestamp < 2.0,
              let x = sample.x, let y = sample.y, let z = sample.z else {
            stateLabel.stringValue = "STALE DATA"
            stateLabel.textColor = .systemOrange
            return
        }

        coordinateLabel.stringValue = String(format: "X %.0f   Y %.0f   Z %.0f", x, y, z)

        let mapPosition = mapView.setWorldPosition(x: x, y: y, yaw: sample.yaw)
        updateZoomLabel()

        if selectedMapURL == nil {
            stateLabel.stringValue = "MAP IMAGE NEEDED"
            stateLabel.textColor = .systemOrange
        } else if !arrowImageLoaded {
            stateLabel.stringValue = "ARROW NOT LOADED"
            stateLabel.textColor = .systemOrange
        } else if mapPosition.2 {
            if sample.yaw != nil {
                stateLabel.stringValue = "● LIVE"
                stateLabel.textColor = .systemGreen
            } else {
                stateLabel.stringValue = "● LIVE  •  NO HEADING"
                stateLabel.textColor = .systemOrange
            }
        } else {
            stateLabel.stringValue = "PLAYER OUTSIDE MAP"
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
