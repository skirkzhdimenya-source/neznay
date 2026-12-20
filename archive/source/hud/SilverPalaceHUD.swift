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
    private var offscreenArrowImage: NSImage?
    private var viewRadiusImage: NSImage?
    private var playerYawDegrees: Double?
    private let arrowBaseOrientationOffsetDegrees = 270.0
    private let indicatorRectLengthRatio = 0.8
    private let indicatorRectWidthRatio = 0.8
    private let mapReferenceViewportWidth = 2560.0
    private let mapReferenceViewportHeight = 1440.0
    private let offscreenArrowRadialOffset = 70.0
    private var playerPoint: CGPoint?
    private var playerOutsideMap = false
    private(set) var hasOffscreenIndicator = false
    private(set) var zoomScale: CGFloat = 1.0
    private var mapFocusPoint = CGPoint(x: 0.5, y: 0.5)
    private var followsPlayer = true
    private var lastDragPoint: CGPoint?

    override var isFlipped: Bool { true }

    func adjustZoom(by factor: CGFloat, around anchorPoint: CGPoint? = nil) {
        let oldScale = zoomScale
        let newScale = min(max(oldScale * factor, 1.0), 8.0)
        guard abs(newScale - oldScale) > 0.0001 else { return }

        if let image = mapImage {
            let fittedRect = aspectFitRect(image.size, inside: bounds)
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
                let newWidth = fittedRect.width * newScale
                let newHeight = fittedRect.height * newScale
                let desiredOriginX = anchorPoint.x - anchorMapPoint.x * newWidth
                let desiredOriginY = anchorPoint.y - anchorMapPoint.y * newHeight
                mapFocusPoint = CGPoint(
                    x: (fittedRect.midX - desiredOriginX) / newWidth,
                    y: (fittedRect.midY - desiredOriginY) / newHeight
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

        let fittedRect = aspectFitRect(image.size, inside: bounds)
        let imageWidth = fittedRect.width * zoomScale
        let imageHeight = fittedRect.height * zoomScale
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

    func setOffscreenArrowImage(_ image: NSImage?) {
        offscreenArrowImage = image
        needsDisplay = true
    }

    func setViewRadiusImage(_ image: NSImage?) {
        viewRadiusImage = image
        needsDisplay = true
    }

    private struct IndicatorPlacement {
        let isInside: Bool
        let point: CGPoint
        let targetAngleDegrees: Double
    }

    private func indicatorPlacement(for target: CGPoint, in mapRect: NSRect) -> IndicatorPlacement {
        let center = CGPoint(x: mapRect.midX, y: mapRect.midY)
        let deltaX = target.x - center.x
        let deltaY = target.y - center.y
        let halfWidth = mapRect.width * CGFloat(indicatorRectLengthRatio * 0.5)
        let halfHeight = mapRect.height * CGFloat(indicatorRectWidthRatio * 0.5)

        if abs(deltaX) <= halfWidth && abs(deltaY) <= halfHeight {
            return IndicatorPlacement(isInside: true, point: target, targetAngleDegrees: 0.0)
        }

        let horizontalScale = abs(deltaX) > 0.00000001
            ? halfWidth / abs(deltaX)
            : CGFloat.greatestFiniteMagnitude
        let verticalScale = abs(deltaY) > 0.00000001
            ? halfHeight / abs(deltaY)
            : CGFloat.greatestFiniteMagnitude
        let rayScale = min(horizontalScale, verticalScale)
        let edgePoint = CGPoint(
            x: center.x + deltaX * rayScale,
            y: center.y + deltaY * rayScale
        )
        let angle = atan2(Double(deltaY), Double(deltaX)) * 180.0 / Double.pi
        return IndicatorPlacement(isInside: false, point: edgePoint, targetAngleDegrees: angle)
    }

    private func currentIndicatorPlacement() -> (target: CGPoint, placement: IndicatorPlacement)? {
        guard let image = mapImage, let playerPoint else { return nil }
        let fittedRect = aspectFitRect(image.size, inside: bounds)
        let imageRect = displayedImageRect(imageSize: image.size)
        let target = CGPoint(
            x: imageRect.minX + playerPoint.x * imageRect.width,
            y: imageRect.minY + playerPoint.y * imageRect.height
        )
        return (target, indicatorPlacement(for: target, in: fittedRect))
    }

    func setWorldPosition(x: Double, y: Double, yaw: Double?) -> (Double, Double, Bool, Bool) {
        playerYawDegrees = yaw?.isFinite == true ? yaw : nil
        let pixelX = mapOriginWidth * 0.5 + (x - mapCenterX) / pixelSizeRate
        let pixelY = mapOriginHeight * 0.5 + (y - mapCenterY) / pixelSizeRate
        let normalizedX = pixelX / mapOriginWidth
        let normalizedY = pixelY / mapOriginHeight

        let finite = normalizedX.isFinite && normalizedY.isFinite
            && abs(normalizedX) < 1_000_000.0 && abs(normalizedY) < 1_000_000.0
        let valid = finite
            && normalizedX >= 0.0 && normalizedX <= 1.0
            && normalizedY >= 0.0 && normalizedY <= 1.0

        playerOutsideMap = finite && !valid
        playerPoint = finite
            ? CGPoint(x: CGFloat(normalizedX), y: CGFloat(normalizedY))
            : nil

        if zoomScale > 1.001, followsPlayer, let playerPoint {
            mapFocusPoint = boundedFocusPoint(playerPoint, zoom: zoomScale)
        }

        hasOffscreenIndicator = currentIndicatorPlacement()?.placement.isInside == false
        needsDisplay = true
        return (pixelX, pixelY, valid, hasOffscreenIndicator)
    }

    override func draw(_ dirtyRect: NSRect) {
        NSColor(calibratedWhite: 0.045, alpha: 1.0).setFill()
        dirtyRect.fill()

        guard let image = mapImage else {
            drawPlaceholder()
            return
        }

        let fittedRect = aspectFitRect(image.size, inside: bounds)
        let imageRect = displayedImageRect(imageSize: image.size)
        let clipPath = NSBezierPath(rect: fittedRect)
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
            let border = NSBezierPath(rect: fittedRect)
            border.lineWidth = 1
            NSColor.white.withAlphaComponent(0.16).setStroke()
            border.stroke()
        }

        if let current = currentIndicatorPlacement() {
            drawPlayerRadius(at: current.target, mapRect: fittedRect)
            drawPlayerMarker(at: current.target)
            if !current.placement.isInside {
                drawAuthenticBigMapEdgeArrow(
                    at: current.placement.point,
                    targetAngleDegrees: current.placement.targetAngleDegrees,
                    mapRect: fittedRect
                )
            }
        } else if playerOutsideMap {
            let message = "PLAYER POSITION OUTSIDE MAP PROJECTION"
            let attributes: [NSAttributedString.Key: Any] = [
                .font: NSFont.systemFont(ofSize: 10, weight: .bold),
                .foregroundColor: NSColor.systemOrange
            ]
            (message as NSString).draw(
                at: NSPoint(x: fittedRect.minX + 10, y: fittedRect.minY + 10),
                withAttributes: attributes
            )
        }
    }

    private func displayedImageRect(imageSize: NSSize) -> NSRect {
        let fittedRect = aspectFitRect(imageSize, inside: bounds)
        guard zoomScale > 1.001 else { return fittedRect }

        let width = fittedRect.width * zoomScale
        let height = fittedRect.height * zoomScale
        let focus = boundedFocusPoint(mapFocusPoint, zoom: zoomScale)
        return NSRect(
            x: fittedRect.midX - focus.x * width,
            y: fittedRect.midY - focus.y * height,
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

    private func drawPlayerRadius(at center: CGPoint, mapRect: NSRect) {
        let referenceScale = min(
            mapRect.width / CGFloat(mapReferenceViewportWidth),
            mapRect.height / CGFloat(mapReferenceViewportHeight)
        )
        guard referenceScale.isFinite, referenceScale > 0 else { return }

        let radiusSize = CGFloat(125.0) * referenceScale
        let radiusRect = NSRect(
            x: center.x - radiusSize * 0.5,
            y: center.y - radiusSize * 0.5,
            width: radiusSize,
            height: radiusSize
        )

        if let image = viewRadiusImage {
            image.draw(
                in: radiusRect,
                from: NSRect(origin: .zero, size: image.size),
                operation: .sourceOver,
                fraction: 0.72,
                respectFlipped: false,
                hints: nil
            )
        } else {
            let ring = NSBezierPath(ovalIn: radiusRect.insetBy(dx: 1.0, dy: 1.0))
            ring.lineWidth = max(1.0, referenceScale * 5.0)
            NSColor.white.withAlphaComponent(0.72).setStroke()
            ring.stroke()
        }
    }

    private func drawAuthenticBigMapEdgeArrow(
        at edgePoint: CGPoint,
        targetAngleDegrees: Double,
        mapRect: NSRect
    ) {
        guard let image = offscreenArrowImage else { return }

        let referenceScale = min(
            mapRect.width / CGFloat(mapReferenceViewportWidth),
            mapRect.height / CGFloat(mapReferenceViewportHeight)
        )
        guard referenceScale.isFinite, referenceScale > 0 else { return }

        let angleRadians = targetAngleDegrees * Double.pi / 180.0
        let directionX = cos(angleRadians)
        let directionY = sin(angleRadians)
        let radialOffset = CGFloat(offscreenArrowRadialOffset) * referenceScale
        let arrowCenter = CGPoint(
            x: edgePoint.x + CGFloat(directionX) * radialOffset,
            y: edgePoint.y + CGFloat(directionY) * radialOffset
        )

        let arrowWidth = CGFloat(60.0) * referenceScale
        let arrowHeight = CGFloat(48.0) * referenceScale
        let arrowRect = NSRect(
            x: -arrowWidth * 0.5,
            y: -arrowHeight * 0.5,
            width: arrowWidth,
            height: arrowHeight
        )

        NSGraphicsContext.saveGraphicsState()
        let transform = NSAffineTransform()
        transform.translateX(by: arrowCenter.x, yBy: arrowCenter.y)
        transform.rotate(byDegrees: CGFloat(targetAngleDegrees - 90.0))
        transform.concat()
        image.draw(
            in: arrowRect,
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
    private let offscreenArrowImageURL: URL
    private let viewRadiusImageURL: URL
    private var arrowImageLoaded = false
    private var offscreenArrowImageLoaded = false
    private let mapImageDefaultsKey = "SilverPalaceHUD.MapImagePath"
    private var panel: NSWindow!
    private let zoomLabel = NSTextField(labelWithString: "ZOOM 100%")
    private var timer: Timer?
    private var statusItem: NSStatusItem!
    private let coordinateLabel = NSTextField(labelWithString: "X —   Y —   Z —")
    private let stateLabel = NSTextField(labelWithString: "WAITING")
    private let mapInfoLabel = NSTextField(labelWithString: "NO MAP IMAGE SELECTED")
    private let mapView = MapOverlayView(frame: .zero)
    private var hasSizedWindowForMap = false
    private var selectedMapURL: URL?
    private var selectedMapPixelSize: NSSize?

    init(outputPath: String, arrowPath: String, offscreenArrowPath: String, viewRadiusPath: String) {
        self.outputURL = URL(fileURLWithPath: outputPath)
        self.arrowImageURL = URL(fileURLWithPath: arrowPath)
        self.offscreenArrowImageURL = URL(fileURLWithPath: offscreenArrowPath)
        self.viewRadiusImageURL = URL(fileURLWithPath: viewRadiusPath)
        super.init()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        buildPanel()
        buildMenuBarItem()
        restoreMapImage()
        restorePlayerArrowImage()
        restoreOffscreenArrowImage()
        restoreViewRadiusImage()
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
        let size = NSSize(width: 560, height: 490)
        panel = NSWindow(
            contentRect: NSRect(origin: .zero, size: size),
            styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
            backing: .buffered,
            defer: false
        )
        panel.title = "Silver Palace Map"
        panel.titlebarAppearsTransparent = true
        panel.titleVisibility = .visible
        panel.titlebarSeparatorStyle = .none
        panel.toolbarStyle = .unified
        panel.minSize = NSSize(width: 360, height: 200)
        panel.contentMinSize = NSSize(width: 360, height: 160)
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
        panel.contentView = effect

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
        mapView.layer?.masksToBounds = true
        mapView.translatesAutoresizingMaskIntoConstraints = false
        mapView.toolTip = "Scroll to zoom. Hold the left mouse button and drag to move the map."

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

        effect.addSubview(mapView)
        effect.addSubview(footer)

        guard let contentLayoutGuide = panel.contentLayoutGuide as? NSLayoutGuide else {
            fatalError("NSWindow.contentLayoutGuide is unavailable")
        }

        NSLayoutConstraint.activate([
            mapView.leadingAnchor.constraint(equalTo: effect.leadingAnchor, constant: 9),
            mapView.trailingAnchor.constraint(equalTo: effect.trailingAnchor, constant: -9),
            mapView.topAnchor.constraint(equalTo: contentLayoutGuide.topAnchor, constant: 10),
            mapView.bottomAnchor.constraint(equalTo: footer.topAnchor, constant: -7),

            footer.leadingAnchor.constraint(equalTo: effect.leadingAnchor, constant: 9),
            footer.trailingAnchor.constraint(equalTo: effect.trailingAnchor, constant: -9),
            footer.bottomAnchor.constraint(equalTo: effect.bottomAnchor, constant: -10),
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

    private func updateMapAspect(width: CGFloat, height: CGFloat) {
        guard width > 0, height > 0 else { return }
        let ratio = height / width
        panel.minSize = NSSize(width: 360, height: 200)
        panel.contentMinSize = NSSize(width: 360, height: 160)
        if !hasSizedWindowForMap {
            let contentWidth = max(560, panel.contentView?.bounds.width ?? 560)
            let mapWidth = contentWidth - 18
            let mapHeight = mapWidth * ratio
            panel.setContentSize(NSSize(width: contentWidth, height: mapHeight + 55))
            hasSizedWindowForMap = true
        }
        mapView.needsDisplay = true
    }

    private func configureCoordinateLabel(_ label: NSTextField) {
        label.font = NSFont.monospacedSystemFont(ofSize: 9, weight: .medium)
        label.textColor = .secondaryLabelColor
        label.lineBreakMode = .byTruncatingTail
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

    private func restoreOffscreenArrowImage() {
        guard let source = CGImageSourceCreateWithURL(offscreenArrowImageURL as CFURL, nil),
              let cgImage = CGImageSourceCreateImageAtIndex(source, 0, nil),
              cgImage.width > 0, cgImage.height > 0 else {
            offscreenArrowImageLoaded = false
            mapView.setOffscreenArrowImage(nil)
            return
        }

        let image = NSImage(
            cgImage: cgImage,
            size: NSSize(width: cgImage.width, height: cgImage.height)
        )
        mapView.setOffscreenArrowImage(image)
        offscreenArrowImageLoaded = true
    }

    private func restoreViewRadiusImage() {
        guard let source = CGImageSourceCreateWithURL(viewRadiusImageURL as CFURL, nil),
              let cgImage = CGImageSourceCreateImageAtIndex(source, 0, nil),
              cgImage.width > 0, cgImage.height > 0 else {
            mapView.setViewRadiusImage(nil)
            return
        }

        let image = NSImage(
            cgImage: cgImage,
            size: NSSize(width: cgImage.width, height: cgImage.height)
        )
        mapView.setViewRadiusImage(image)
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
            stateLabel.stringValue = "PLAYER ARROW NOT LOADED"
            stateLabel.textColor = .systemOrange
        } else if mapPosition.3 && !offscreenArrowImageLoaded {
            stateLabel.stringValue = "BIGMAP EDGE ARROW NOT LOADED"
            stateLabel.textColor = .systemOrange
        } else if !mapPosition.2 {
            stateLabel.stringValue = mapPosition.3
                ? "PLAYER OUTSIDE MAP  •  EDGE"
                : "PLAYER OUTSIDE MAP"
            stateLabel.textColor = .systemOrange
        } else if mapPosition.3 {
            stateLabel.stringValue = sample.yaw != nil
                ? "● LIVE  •  EDGE"
                : "● LIVE  •  EDGE / NO HEADING"
            stateLabel.textColor = .systemGreen
        } else if sample.yaw != nil {
            stateLabel.stringValue = "● LIVE"
            stateLabel.textColor = .systemGreen
        } else {
            stateLabel.stringValue = "● LIVE  •  NO HEADING"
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
let offscreenArrowPath = CommandLine.arguments.count > 3
    ? CommandLine.arguments[3]
    : URL(fileURLWithPath: CommandLine.arguments[0]).deletingLastPathComponent().appendingPathComponent("img_bigmap_arrow_1.png").path
let viewRadiusPath = CommandLine.arguments.count > 4
    ? CommandLine.arguments[4]
    : URL(fileURLWithPath: CommandLine.arguments[0]).deletingLastPathComponent().appendingPathComponent("img_map_zhishi.png").path
let delegate = HUDAppDelegate(
    outputPath: outputPath,
    arrowPath: arrowPath,
    offscreenArrowPath: offscreenArrowPath,
    viewRadiusPath: viewRadiusPath
)
app.setActivationPolicy(.accessory)
app.delegate = delegate
app.run()
