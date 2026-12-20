import Foundation
import CoreGraphics
import ImageIO
import CryptoKit
import Darwin

struct TileAsset {
    let id: Int
    let url: URL
    let pixels: [UInt8]
    let rgbFingerprint: String
    let sha256: String
}

struct CellMatch {
    let id: Int
    let path: String
    let meanError: Double
    let exactPixelRate: Double
    let ambiguous: Bool
    let sha256: String
}

let fileManager = FileManager.default
let home = fileManager.homeDirectoryForCurrentUser
let selectedURL = home.appendingPathComponent("Desktop/SP_WP_map_candidate_6x4.png")
let expectedSelectedSHA256 = "e1a55dafbb53ed7bb2fc146335f23ab8009c69307464a24d56d10e4caed8f14d"
let assetRoot = home.appendingPathComponent("SilverPalaceMapInventory/map_image_probe/ui_map_resources_expanded")
let cellSize = 768
let expectedRows = [
    [1000, 1001, 1002, 1003, 1004, 1005],
    [1020, 1021, 1022, 1023, 1024, 1025],
    [1040, 1041, 1042, 1043, 1044, 1045],
    [1060, 1061, 1062, 1063, 1064, 1065]
]
let expectedIDs = Set(expectedRows.flatMap { $0 })
let idPattern = try NSRegularExpression(pattern: #"SP_WP_(\d{4,5})"#, options: [.caseInsensitive])

func sha256(_ url: URL) throws -> String {
    let data = try Data(contentsOf: url, options: [.mappedIfSafe])
    return SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
}

func loadCGImage(_ url: URL) throws -> CGImage {
    guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
          let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
        throw NSError(domain: "MapTilePNGProbe", code: 1, userInfo: [NSLocalizedDescriptionKey: "Cannot decode image: \(url.path)"])
    }
    return image
}

func rgbaPixels(_ image: CGImage) throws -> [UInt8] {
    let width = image.width
    let height = image.height
    let bytesPerRow = width * 4
    let byteCount = bytesPerRow * height
    let storage = UnsafeMutablePointer<UInt8>.allocate(capacity: byteCount)
    storage.initialize(repeating: 0, count: byteCount)
    defer {
        storage.deinitialize(count: byteCount)
        storage.deallocate()
    }
    guard let context = CGContext(
        data: storage,
        width: width,
        height: height,
        bitsPerComponent: 8,
        bytesPerRow: bytesPerRow,
        space: CGColorSpaceCreateDeviceRGB(),
        bitmapInfo: CGBitmapInfo.byteOrder32Big.union(CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue)).rawValue
    ) else {
        throw NSError(domain: "MapTilePNGProbe", code: 2, userInfo: [NSLocalizedDescriptionKey: "Cannot create RGBA bitmap context"])
    }
    context.interpolationQuality = .none
    context.setBlendMode(.copy)
    context.draw(image, in: CGRect(x: 0, y: 0, width: CGFloat(width), height: CGFloat(height)))
    return Array(UnsafeBufferPointer(start: storage, count: byteCount))
}

func rgbFingerprint(_ pixels: [UInt8]) -> String {
    var rgb: [UInt8] = []
    rgb.reserveCapacity(pixels.count / 4 * 3)
    var offset = 0
    while offset < pixels.count {
        rgb.append(pixels[offset])
        rgb.append(pixels[offset + 1])
        rgb.append(pixels[offset + 2])
        offset += 4
    }
    return SHA256.hash(data: Data(rgb)).map { String(format: "%02x", $0) }.joined()
}

func comparePixels(_ lhs: [UInt8], _ rhs: [UInt8]) -> (Double, Double) {
    guard lhs.count == rhs.count, lhs.count % 4 == 0 else {
        return (1.0, 0.0)
    }
    let pixelCount = lhs.count / 4
    var absoluteError: UInt64 = 0
    var exactPixels = 0
    var offset = 0
    while offset < lhs.count {
        let r0 = lhs[offset]
        let g0 = lhs[offset + 1]
        let b0 = lhs[offset + 2]
        let r1 = rhs[offset]
        let g1 = rhs[offset + 1]
        let b1 = rhs[offset + 2]
        absoluteError += UInt64(abs(Int(r0) - Int(r1)))
        absoluteError += UInt64(abs(Int(g0) - Int(g1)))
        absoluteError += UInt64(abs(Int(b0) - Int(b1)))
        if r0 == r1 && g0 == g1 && b0 == b1 {
            exactPixels += 1
        }
        offset += 4
    }
    let meanError = Double(absoluteError) / Double(pixelCount * 3 * 255)
    let exactRate = Double(exactPixels) / Double(pixelCount)
    return (meanError, exactRate)
}

func bestMatch(for cellPixels: [UInt8], assets: [TileAsset]) -> CellMatch? {
    let fingerprint = rgbFingerprint(cellPixels)
    let exactMatches = assets.filter { $0.rgbFingerprint == fingerprint }
    if let exact = exactMatches.first {
        let ambiguous = Set(exactMatches.map { $0.id }).count > 1
        return CellMatch(id: exact.id, path: exact.url.path, meanError: 0.0, exactPixelRate: 1.0, ambiguous: ambiguous, sha256: exact.sha256)
    }
    var best: CellMatch?
    for asset in assets {
        let result = comparePixels(cellPixels, asset.pixels)
        let candidate = CellMatch(
            id: asset.id,
            path: asset.url.path,
            meanError: result.0,
            exactPixelRate: result.1,
            ambiguous: false,
            sha256: asset.sha256
        )
        if best == nil ||
            candidate.meanError < best!.meanError ||
            (candidate.meanError == best!.meanError && candidate.exactPixelRate > best!.exactPixelRate) {
            best = candidate
        }
    }
    return best
}

func printGrid(_ title: String, image: CGImage, assets: [TileAsset], reverseY: Bool, reverseX: Bool) throws -> [[CellMatch]] {
    print("")
    print(title)
    var grid: [[CellMatch]] = []
    var allExact = true
    for row in 0..<4 {
        var rowMatches: [CellMatch] = []
        var labels: [String] = []
        for col in 0..<6 {
            let cropRow = reverseY ? 3 - row : row
            let cropCol = reverseX ? 5 - col : col
            let rect = CGRect(x: CGFloat(cropCol * cellSize), y: CGFloat(cropRow * cellSize), width: CGFloat(cellSize), height: CGFloat(cellSize))
            guard let crop = image.cropping(to: rect) else {
                throw NSError(domain: "MapTilePNGProbe", code: 3, userInfo: [NSLocalizedDescriptionKey: "Cannot crop row \(row), column \(col)"])
            }
            let pixels = try rgbaPixels(crop)
            guard let match = bestMatch(for: pixels, assets: assets) else {
                throw NSError(domain: "MapTilePNGProbe", code: 4, userInfo: [NSLocalizedDescriptionKey: "No source tiles loaded"])
            }
            rowMatches.append(match)
            let isExact = match.exactPixelRate == 1.0 && match.meanError == 0.0 && !match.ambiguous
            allExact = allExact && isExact
            labels.append(String(format: "%d[%.3f%%, mae=%.7f, ambiguous=%@]", match.id, match.exactPixelRate * 100, match.meanError, match.ambiguous ? "yes" : "no"))
            print(String(format: "CELL row=%d col=%d bestID=%d exactRGB=%.6f meanRGBError=%.9f ambiguous=%@ source=%@",
                         row, col, match.id, match.exactPixelRate, match.meanError, match.ambiguous ? "yes" : "no", match.path))
        }
        grid.append(rowMatches)
        print("ROW \(row): " + labels.joined(separator: " | "))
    }
    var expectedMatch = true
    for row in 0..<4 {
        for col in 0..<6 where grid[row][col].id != expectedRows[row][col] {
            expectedMatch = false
        }
    }
    print("ALL_24_EXACT_PIXEL_MATCHES=\(allExact)")
    print("GRID_MATCHES_EXPECTED_ROW_MAJOR_ORDER=\(expectedMatch)")
    return grid
}

func run() throws {
    print("SILVER PALACE SELECTED MAP PNG TILE LAYOUT PROBE")
    print("================================================")
    print("READ_ONLY=true")
    print("GAME_PROCESS_ACCESS=false")
    print("LIVE_MEMORY_ACCESS=false")
    print("RESOURCE_EXTRACTION=false")
    print("SELECTED_IMAGE=\(selectedURL.path)")
    print("ASSET_SEARCH_ROOT=\(assetRoot.path)")

    guard fileManager.fileExists(atPath: selectedURL.path) else {
        throw NSError(domain: "MapTilePNGProbe", code: 5, userInfo: [NSLocalizedDescriptionKey: "Selected map image not found"])
    }
    guard fileManager.fileExists(atPath: assetRoot.path) else {
        throw NSError(domain: "MapTilePNGProbe", code: 6, userInfo: [NSLocalizedDescriptionKey: "Existing expanded MapUI export folder not found"])
    }

    let selectedHash = try sha256(selectedURL)
    let selectedImage = try loadCGImage(selectedURL)
    print("SELECTED_SHA256=\(selectedHash)")
    print("EXPECTED_SELECTED_SHA256=\(expectedSelectedSHA256)")
    guard selectedHash == expectedSelectedSHA256 else {
        throw NSError(domain: "MapTilePNGProbe", code: 10, userInfo: [NSLocalizedDescriptionKey: "Selected map image SHA-256 differs from the previously recorded selection"])
    }
    print("SELECTED_DIMENSIONS=\(selectedImage.width)x\(selectedImage.height)")
    guard selectedImage.width == 4608 && selectedImage.height == 3072 else {
        throw NSError(domain: "MapTilePNGProbe", code: 7, userInfo: [NSLocalizedDescriptionKey: "Selected image dimensions differ from the expected 4608x3072"])
    }

    guard let enumerator = fileManager.enumerator(
        at: assetRoot,
        includingPropertiesForKeys: [.isRegularFileKey],
        options: [.skipsHiddenFiles, .skipsPackageDescendants]
    ) else {
        throw NSError(domain: "MapTilePNGProbe", code: 8, userInfo: [NSLocalizedDescriptionKey: "Cannot enumerate the existing export folder"])
    }

    var candidateURLs: [(Int, URL)] = []
    while let item = enumerator.nextObject() as? URL {
        guard item.pathExtension.lowercased() == "png" else { continue }
        let pathLower = item.path.lowercased()
        if pathLower.contains("/mask/") || item.lastPathComponent.lowercased().contains("mask") { continue }
        let baseName = item.deletingPathExtension().lastPathComponent
        let nsName = baseName as NSString
        let fullRange = NSRange(location: 0, length: nsName.length)
        guard let match = idPattern.firstMatch(in: baseName, range: fullRange),
              let idRange = Range(match.range(at: 1), in: baseName),
              let id = Int(baseName[idRange]),
              expectedIDs.contains(id) else { continue }
        candidateURLs.append((id, item))
    }

    candidateURLs.sort {
        if $0.0 != $1.0 { return $0.0 < $1.0 }
        return $0.1.path < $1.1.path
    }
    print("SOURCE_PNG_CANDIDATE_FILES=\(candidateURLs.count)")

    var assets: [TileAsset] = []
    for (id, url) in candidateURLs {
        do {
            let image = try loadCGImage(url)
            guard image.width == cellSize && image.height == cellSize else {
                print("SOURCE_DIMENSION_MISMATCH id=\(id) path=\(url.path) dimensions=\(image.width)x\(image.height)")
                continue
            }
            let assetPixels = try rgbaPixels(image)
            let asset = TileAsset(id: id, url: url, pixels: assetPixels, rgbFingerprint: rgbFingerprint(assetPixels), sha256: try sha256(url))
            assets.append(asset)
            print("SOURCE_TILE id=\(id) dimensions=768x768 sha256=\(asset.sha256) path=\(url.path)")
        } catch {
            print("SOURCE_TILE_ERROR id=\(id) path=\(url.path) error=\(error.localizedDescription)")
        }
    }

    let presentIDs = Set(assets.map { $0.id })
    let missingIDs = expectedIDs.subtracting(presentIDs).sorted()
    print("LOADED_SOURCE_TILES=\(assets.count)")
    print("MISSING_SOURCE_IDS=\(missingIDs.map(String.init).joined(separator: ","))")
    guard expectedIDs.isSubset(of: presentIDs) else {
        throw NSError(domain: "MapTilePNGProbe", code: 9, userInfo: [NSLocalizedDescriptionKey: "Not all 24 expected source texture IDs were found"])
    }

    let normal = try printGrid("GRID_A: normal top-down rows and left-right columns", image: selectedImage, assets: assets, reverseY: false, reverseX: false)
    let reverseY = try printGrid("GRID_B: reversed vertical order", image: selectedImage, assets: assets, reverseY: true, reverseX: false)
    let reverseX = try printGrid("GRID_C: reversed horizontal order", image: selectedImage, assets: assets, reverseY: false, reverseX: true)
    let reverseBoth = try printGrid("GRID_D: both axes reversed", image: selectedImage, assets: assets, reverseY: true, reverseX: true)

    func matchesExpected(_ grid: [[CellMatch]]) -> Bool {
        for row in 0..<4 {
            for col in 0..<6 where grid[row][col].id != expectedRows[row][col] {
                return false
            }
        }
        return true
    }

    func allUniqueExact(_ grid: [[CellMatch]]) -> Bool {
        grid.flatMap { $0 }.allSatisfy { $0.exactPixelRate == 1.0 && $0.meanError == 0.0 && !$0.ambiguous }
    }
    let aConfirmed = allUniqueExact(normal) && matchesExpected(normal)
    let bConfirmed = allUniqueExact(reverseY) && matchesExpected(reverseY)
    let cConfirmed = allUniqueExact(reverseX) && matchesExpected(reverseX)
    let dConfirmed = allUniqueExact(reverseBoth) && matchesExpected(reverseBoth)
    print("")
    print("FINAL_GRID_A_NORMAL_EXACT_EXPECTED_ORDER=\(aConfirmed)")
    print("FINAL_GRID_B_REVERSE_Y_EXACT_EXPECTED_ORDER=\(bConfirmed)")
    print("FINAL_GRID_C_REVERSE_X_EXACT_EXPECTED_ORDER=\(cConfirmed)")
    print("FINAL_GRID_D_REVERSE_BOTH_EXACT_EXPECTED_ORDER=\(dConfirmed)")
    print("INTERPRETATION=Only a true value above confirms that the exact selected PNG contains all 24 source tiles in the expected row-major order for that tested horizontal/vertical orientation.")
}

do {
    try run()
} catch {
    fputs("PROBE_ERROR: \(error.localizedDescription)\n", stderr)
    exit(1)
}
