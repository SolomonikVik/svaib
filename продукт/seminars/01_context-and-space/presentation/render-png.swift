// Рисует локальный HTML в PNG через WebKit macOS — без Chrome.
// Запуск: swift render-png.swift <in.html> <out.png> <ширина> <высота>
// На Retina-экране PNG выходит в два раза крупнее заданного размера — сжать: sips -z <высота> <ширина> out.png
import AppKit
import WebKit

let args = CommandLine.arguments
guard args.count == 5 else {
    print("usage: swift render-png.swift <in.html> <out.png> <width> <height>"); exit(2)
}
let input = URL(fileURLWithPath: args[1])
let output = URL(fileURLWithPath: args[2])
let width = CGFloat(Double(args[3]) ?? 1920)
let height = CGFloat(Double(args[4]) ?? 1080)

final class Renderer: NSObject, WKNavigationDelegate {
    let view: WKWebView
    init(width: CGFloat, height: CGFloat) {
        view = WKWebView(frame: NSRect(x: 0, y: 0, width: width, height: height))
        super.init()
        view.navigationDelegate = self
    }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        // пауза — догрузить шрифты и картинки
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) {
            let config = WKSnapshotConfiguration()
            config.rect = NSRect(x: 0, y: 0, width: width, height: height)
            config.snapshotWidth = NSNumber(value: Double(width))
            webView.takeSnapshot(with: config) { image, error in
                guard let image = image,
                      let tiff = image.tiffRepresentation,
                      let rep = NSBitmapImageRep(data: tiff),
                      let png = rep.representation(using: .png, properties: [:]) else {
                    print("snapshot failed: \(String(describing: error))"); exit(1)
                }
                do { try png.write(to: output) } catch { print("write failed: \(error)"); exit(1) }
                print("ok \(rep.pixelsWide)x\(rep.pixelsHigh)")
                exit(0)
            }
        }
    }
}

let app = NSApplication.shared
let renderer = Renderer(width: width, height: height)
renderer.view.loadFileURL(input, allowingReadAccessTo: URL(fileURLWithPath: "/"))
app.run()
