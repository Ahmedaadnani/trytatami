// Renders an HTML file to a PNG of an exact size with the Mac's own WebKit:
//   render <page.html> <out.png> [width] [height]
// Used by render.sh for the share images. It waits for the web fonts first.
import Cocoa
import WebKit

let args = CommandLine.arguments
guard args.count >= 3 else { print("usage: render page.html out.png [width] [height]"); exit(2) }
let page = URL(fileURLWithPath: args[1])
let out = URL(fileURLWithPath: args[2])
let width = args.count > 3 ? Int(args[3]) ?? 1200 : 1200
let height = args.count > 4 ? Int(args[4]) ?? 630 : 630
let size = NSSize(width: width, height: height)

final class Renderer: NSObject, WKNavigationDelegate {
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        webView.callAsyncJavaScript("await document.fonts.ready; return document.fonts.size",
                                    arguments: [:], in: nil, in: .page) { _ in
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { self.snapshot(webView) }
        }
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        print("load failed: \(error)"); exit(1)
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        print("load failed: \(error)"); exit(1)
    }

    func snapshot(_ webView: WKWebView) {
        let config = WKSnapshotConfiguration()
        config.rect = CGRect(origin: .zero, size: size)
        webView.takeSnapshot(with: config) { image, error in
            guard let image else { print("no snapshot: \(String(describing: error))"); exit(1) }
            // Draw into a bitmap of exactly width x height pixels, whatever the screen's scale.
            guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: width, pixelsHigh: height,
                                             bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                                             colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)
            else { exit(1) }
            rep.size = size
            NSGraphicsContext.saveGraphicsState()
            NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
            NSGraphicsContext.current?.imageInterpolation = .high
            image.draw(in: NSRect(origin: .zero, size: size))
            NSGraphicsContext.restoreGraphicsState()
            guard let png = rep.representation(using: .png, properties: [:]) else { exit(1) }
            do { try png.write(to: out) } catch { print("can't write \(out.path): \(error)"); exit(1) }
            print("\(width)x\(height) \(out.path)")
            exit(0)
        }
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.prohibited)
let window = NSWindow(contentRect: NSRect(origin: .zero, size: size), styleMask: [.borderless],
                      backing: .buffered, defer: false)
let webView = WKWebView(frame: NSRect(origin: .zero, size: size))
window.contentView = webView
let renderer = Renderer()
webView.navigationDelegate = renderer
// Read access from the folder two levels up, for ../../assets.
webView.loadFileURL(page, allowingReadAccessTo: page.deletingLastPathComponent()
    .deletingLastPathComponent().deletingLastPathComponent())
DispatchQueue.main.asyncAfter(deadline: .now() + 30) { print("timed out"); exit(1) }
app.run()
