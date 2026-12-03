import Cocoa
import WebKit
import UniformTypeIdentifiers

// PSHS Form Studio — a native window around the local Python engine.
//
//  * picks a free port, starts server.py, waits for /health
//  * shows the page in WKWebView (file picker + drag & drop wired natively)
//  * saves the generated PDF / zip through a real Save panel
//  * the engine is given this process's pid and dies with it

final class DropWebView: WKWebView {
    var onFile: ((URL) -> Void)?
    override init(frame: NSRect, configuration: WKWebViewConfiguration) {
        super.init(frame: frame, configuration: configuration)
        registerForDraggedTypes([.fileURL])
    }
    required init?(coder: NSCoder) { fatalError("not used") }
    override func draggingEntered(_ sender: NSDraggingInfo) -> NSDragOperation {
        pdfURL(from: sender) != nil ? .copy : []
    }
    override func performDragOperation(_ sender: NSDraggingInfo) -> Bool {
        guard let url = pdfURL(from: sender) else { return false }
        onFile?(url)
        return true
    }
    private func pdfURL(from info: NSDraggingInfo) -> URL? {
        let opts: [NSPasteboard.ReadingOptionKey: Any] = [.urlReadingFileURLsOnly: true]
        let urls = info.draggingPasteboard.readObjects(forClasses: [NSURL.self],
                                                      options: opts) as? [URL]
        return urls?.first { $0.pathExtension.lowercased() == "pdf" }
    }
}

/// Opens a URL in the default browser (used by the substitute-finder button).
final class OpenHandler: NSObject, WKScriptMessageHandler {
    weak var app: AppDelegate?
    init(app: AppDelegate?) { self.app = app; super.init() }

    func userContentController(_ controller: WKUserContentController,
                               didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any] else { return }
        if let path = body["path"] as? String, !path.isEmpty {
            app?.log("open file: \(path)")
            if !NSWorkspace.shared.open(URL(fileURLWithPath: path)) {
                app?.log("could not open \(path)")
            }
            return
        }
        if let raw = body["url"] as? String, let url = URL(string: raw) {
            app?.log("open url: \(raw)")
            NSWorkspace.shared.open(url)
        }
    }
}

/// Receives files the page wants to save (PDF / zip) and writes them out.
final class SaveHandler: NSObject, WKScriptMessageHandler {
    weak var app: AppDelegate?

    init(app: AppDelegate) {
        self.app = app
        super.init()
    }
    func userContentController(_ controller: WKUserContentController,
                               didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any],
              let name = body["name"] as? String,
              let b64 = body["data"] as? String,
              let data = Data(base64Encoded: b64) else {
            app?.log("save: bad message")
            return
        }
        app?.save(data: data, suggestedName: name)
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate,
                         WKUIDelegate, WKDownloadDelegate {
    var window: NSWindow!
    var webView: DropWebView!
    var status: NSTextField!
    var spinner: NSProgressIndicator!
    var server: Process?
    var baseURL: URL?
    var outputBuffer = ""
    var logURL: URL?

    // MARK: - window

    func applicationDidFinishLaunching(_ note: Notification) {
        prepareLog()          // before the window, so menu setup is logged too
        buildWindow()
        startEngine()
    }

    func buildWindow() {
        let rect = NSRect(x: 0, y: 0, width: 1180, height: 860)
        window = NSWindow(contentRect: rect,
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "PSHS Form Studio"
        // restoring the saved frame first means the screen-sized frame below is the
        // one that gets saved, instead of the old 1180x860 default winning forever
        window.setFrameAutosaveName("PSHSFormStudioWindow")
        if let screen = NSScreen.main {
            let visible = screen.visibleFrame
            window.setFrame(NSRect(x: visible.minX, y: visible.minY,
                                   width: visible.width, height: visible.height),
                            display: true)
            window.saveFrame(usingName: "PSHSFormStudioWindow")
        } else {
            window.center()
        }
        window.minSize = NSSize(width: 940, height: 620)

        let content = NSView(frame: rect)
        window.contentView = content

        let config = WKWebViewConfiguration()
        let controller = WKUserContentController()
        controller.add(SaveHandler(app: self), name: "saveFile")
        controller.add(OpenHandler(app: self), name: "openURL")
        config.userContentController = controller

        webView = DropWebView(frame: content.bounds, configuration: config)
        webView.autoresizingMask = [.width, .height]
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.isHidden = true
        webView.setValue(false, forKey: "drawsBackground")
        webView.onFile = { [weak self] url in self?.send(fileAt: url) }
        content.addSubview(webView)

        status = NSTextField(labelWithString: "Starting…")
        status.font = NSFont.systemFont(ofSize: 13)
        status.textColor = .secondaryLabelColor
        status.alignment = .center
        status.frame = NSRect(x: 60, y: rect.height / 2 - 10,
                              width: rect.width - 120, height: 20)
        status.autoresizingMask = [.width, .minYMargin, .maxYMargin]
        content.addSubview(status)

        spinner = NSProgressIndicator(frame: NSRect(x: rect.width / 2 - 12,
                                                    y: rect.height / 2 + 24,
                                                    width: 24, height: 24))
        spinner.style = .spinning
        spinner.startAnimation(nil)
        spinner.autoresizingMask = [.minXMargin, .maxXMargin]
        content.addSubview(spinner)

        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        installMenu()
    }

    func installMenu() {
        let menu = NSMenu()
        let appItem = NSMenuItem()
        menu.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "About PSHS Form Studio",
                        action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)),
                        keyEquivalent: "")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "Reload", action: #selector(reloadPage), keyEquivalent: "r")
        appMenu.addItem(withTitle: "Open in Browser", action: #selector(openInBrowser),
                        keyEquivalent: "b")
        appMenu.addItem(withTitle: "Reveal Downloads", action: #selector(revealDownloads),
                        keyEquivalent: "d")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "Quit PSHS Form Studio",
                        action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu

        // Without an Edit menu the standard key equivalents never reach the web view,
        // so ⌘C / ⌘V silently did nothing.
        let editItem = NSMenuItem()
        menu.addItem(editItem)
        let edit = NSMenu(title: "Edit")
        edit.addItem(withTitle: "Undo", action: Selector(("undo:")), keyEquivalent: "z")
        let redo = edit.addItem(withTitle: "Redo", action: Selector(("redo:")),
                                keyEquivalent: "z")
        redo.keyEquivalentModifierMask = [.command, .shift]
        edit.addItem(.separator())
        edit.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)),
                     keyEquivalent: "a")
        editItem.submenu = edit

        NSApp.mainMenu = menu
        log("menu: Edit (undo/redo, cut/copy/paste/select all) · App")
    }

    // MARK: - logging

    func prepareLog() {
        let dir = supportDir()
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let url = dir.appendingPathComponent("app.log")
        if !FileManager.default.fileExists(atPath: url.path) {
            FileManager.default.createFile(atPath: url.path, contents: nil)
        }
        logURL = url
        log("launch")
    }

    func log(_ message: String) {
        guard let url = logURL else { return }
        let line = ISO8601DateFormatter().string(from: Date()) + "  " + message + "\n"
        if let handle = try? FileHandle(forWritingTo: url) {
            handle.seekToEndOfFile()
            handle.write(Data(line.utf8))
            try? handle.close()
        } else {
            try? line.write(to: url, atomically: true, encoding: .utf8)
        }
    }

    func show(_ message: String, spin: Bool = true) {
        status.stringValue = message
        status.isHidden = false
        if spin { spinner.startAnimation(nil) } else { spinner.stopAnimation(nil) }
    }

    func supportDir() -> URL {
        if let custom = ProcessInfo.processInfo.environment["DTR_SUPPORT_DIR"] {
            return URL(fileURLWithPath: custom, isDirectory: true)
        }
        let base = FileManager.default.urls(for: .applicationSupportDirectory,
                                            in: .userDomainMask)[0]
        let dir = base.appendingPathComponent("PSHS Form Studio", isDirectory: true)
        if !FileManager.default.fileExists(atPath: dir.path) {
            for name in ["PSHS Form Filler", "DTR Generator"] {   // earlier names
                let old = base.appendingPathComponent(name, isDirectory: true)
                if FileManager.default.fileExists(atPath: old.path) {
                    try? FileManager.default.moveItem(at: old, to: dir)
                    break
                }
            }
        }
        return dir
    }

    func downloadsDir() -> URL {
        FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask)[0]
    }

    // MARK: - engine

    func startEngine() {
        guard let res = Bundle.main.resourcePath else {
            show("This app is incomplete (no Resources folder).", spin: false)
            return
        }
        let appDir = URL(fileURLWithPath: res).appendingPathComponent("app")
        prepareLog()

        DispatchQueue.global(qos: .userInitiated).async {
            do {
                let python = try self.environment(at: appDir)
                self.log("python: \(python.path)")
                try self.launchServer(python: python, appDir: appDir)
            } catch {
                self.log("FAILED: \(error.localizedDescription)")
                DispatchQueue.main.async { self.show(error.localizedDescription, spin: false) }
            }
        }
    }

    func environment(at appDir: URL) throws -> URL {
        let support = supportDir()
        let venv = support.appendingPathComponent("venv", isDirectory: true)
        let python = venv.appendingPathComponent("bin/python3")
        if FileManager.default.isExecutableFile(atPath: python.path) { return python }

        DispatchQueue.main.async { self.show("Preparing the engine (first run only)…") }
        try FileManager.default.createDirectory(at: support, withIntermediateDirectories: true)

        let system = ["/usr/bin/python3", "/opt/homebrew/bin/python3",
                      "/usr/local/bin/python3"].first {
            FileManager.default.isExecutableFile(atPath: $0)
        } ?? "/usr/bin/python3"

        log("creating venv with \(system)")
        try run(system, ["-m", "venv", venv.path])
        log("installing pypdf")
        try run(python.path, ["-m", "pip", "install", "--quiet",
                              "--disable-pip-version-check", "pypdf"])
        log("venv ready")
        return python
    }

    @discardableResult
    func run(_ launchPath: String, _ args: [String]) throws -> String {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: launchPath)
        p.arguments = args
        let pipe = Pipe()
        p.standardOutput = pipe
        p.standardError = pipe
        try p.run()
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        let text = String(data: data, encoding: .utf8) ?? ""
        if p.terminationStatus != 0 {
            throw NSError(domain: "DTR", code: Int(p.terminationStatus),
                          userInfo: [NSLocalizedDescriptionKey:
                            "Could not set up the PDF engine.\n\n" + text.suffix(400)])
        }
        return text
    }

    func launchServer(python: URL, appDir: URL) throws {
        DispatchQueue.main.async { self.show("Starting the engine…") }
        let port = freePort()
        let p = Process()
        p.executableURL = python
        p.arguments = [appDir.appendingPathComponent("server.py").path,
                       "--port", String(port), "--no-browser",
                       "--parent-pid", String(ProcessInfo.processInfo.processIdentifier)]
        p.currentDirectoryURL = appDir
        let pipe = Pipe()
        p.standardOutput = pipe
        p.standardError = pipe
        pipe.fileHandleForReading.readabilityHandler = { handle in
            let chunk = handle.availableData
            if let text = String(data: chunk, encoding: .utf8), !text.isEmpty {
                self.outputBuffer += text
                if self.outputBuffer.count > 4000 {
                    self.outputBuffer = String(self.outputBuffer.suffix(3000))
                }
            }
        }
        try p.run()
        server = p
        log("engine pid \(p.processIdentifier) on port \(port)")
        poll(URL(string: "http://127.0.0.1:\(port)/")!, tries: 300)
    }

    func poll(_ url: URL, tries: Int) {
        guard tries > 0 else {
            log("poll gave up")
            show("The engine did not start.\n" + String(outputBuffer.suffix(400)), spin: false)
            return
        }
        var request = URLRequest(url: url.appendingPathComponent("health"))
        request.timeoutInterval = 2
        URLSession.shared.dataTask(with: request) { data, response, _ in
            if (response as? HTTPURLResponse)?.statusCode == 200 {
                self.log("engine healthy at \(url.absoluteString)")
                DispatchQueue.main.async { self.load(url) }
            } else if let p = self.server, !p.isRunning {
                self.log("engine exited with \(p.terminationStatus)")
                DispatchQueue.main.async {
                    self.show("The engine stopped.\n" + String(self.outputBuffer.suffix(400)),
                              spin: false)
                }
            } else {
                DispatchQueue.global().asyncAfter(deadline: .now() + 0.4) {
                    self.poll(url, tries: tries - 1)
                }
            }
        }.resume()
    }

    func freePort() -> UInt16 {
        let fd = socket(AF_INET, SOCK_STREAM, 0)
        defer { close(fd) }
        var addr = sockaddr_in()
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_addr.s_addr = inet_addr("127.0.0.1")
        addr.sin_port = 0
        var len = socklen_t(MemoryLayout<sockaddr_in>.size)
        _ = withUnsafeMutablePointer(to: &addr) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { Darwin.bind(fd, $0, len) }
        }
        _ = withUnsafeMutablePointer(to: &addr) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { getsockname(fd, $0, &len) }
        }
        return UInt16(bigEndian: addr.sin_port)
    }

    // MARK: - page

    func load(_ url: URL) {
        baseURL = url
        log("loading \(url.absoluteString) in the window")
        spinner.stopAnimation(nil)
        spinner.isHidden = true
        status.isHidden = true
        webView.isHidden = false
        webView.load(URLRequest(url: url))
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        let probe = """
        (function () {
          var img = document.querySelector('.rail .mark');
          var rows = document.querySelectorAll('table#grid tbody tr').length;
          var rail = document.querySelector('.rail');
          var rr = rail ? rail.getBoundingClientRect() : null;
          var btns = document.querySelectorAll('.docswitch button');
          var vertical = btns.length > 1 &&
            Math.abs(btns[0].getBoundingClientRect().left -
                     btns[1].getBoundingClientRect().left) < 2 &&
            btns[1].getBoundingClientRect().top > btns[0].getBoundingClientRect().top;
          var railInfo = rr ? Math.round(rr.width) + 'px at x=' + Math.round(rr.left) : 'none';
          var mainEl = document.querySelector('main');
          var mw = mainEl ? Math.round(mainEl.getBoundingClientRect().width) : 0;
          var over = document.documentElement.scrollWidth - window.innerWidth;
          var view = window.innerWidth + 'x' + window.innerHeight + ' content ' + mw
                     + (over > 1 ? ' OVERFLOW ' + over : ' no-overflow');
          var navInfo = btns.length + ' modules ' + (vertical ? 'vertical' : 'horizontal');
          var bridge = !!(window.webkit && window.webkit.messageHandlers
                          && window.webkit.messageHandlers.saveFile);
          var openBridge = !!(window.webkit && window.webkit.messageHandlers
                              && window.webkit.messageHandlers.openURL);
          return document.title + ' | logo ' +
                 (img ? (img.naturalWidth ? Math.round(img.getBoundingClientRect().width)
                          + 'x' + Math.round(img.getBoundingClientRect().height)
                          : 'missing') : 'missing') +
                 ' | view ' + view + ' | rail ' + railInfo + ' | selector ' + navInfo +
                 ' | grid rows ' + rows + ' | save bridge ' + bridge +
                 ' | open bridge ' + openBridge;
        })()
        """
        webView.evaluateJavaScript(probe) { value, error in
            if let error = error {
                self.log("webview probe failed: \(error.localizedDescription)")
            } else {
                self.log("webview rendered: \(value ?? "nil")")
            }
        }
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!,
                 withError error: Error) {
        log("webview blocked: \(error.localizedDescription)")
        show("The page could not be shown in the window.\n" + error.localizedDescription, spin: false)
        if let url = baseURL { NSWorkspace.shared.open(url) }
    }

    // MARK: - file in

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = false
        panel.canChooseDirectories = false
        panel.canChooseFiles = true
        if #available(macOS 11.0, *) { panel.allowedContentTypes = [.pdf] }
        panel.begin { response in
            completionHandler(response == .OK ? panel.urls : nil)
        }
    }

    // MARK: - JavaScript dialogs

    // WKWebView silently drops alert/confirm unless the delegate answers them, which is
    // why the Delete button looked dead: its confirm() never came back true.
    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping (Bool) -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.addButton(withTitle: "Delete")
        alert.addButton(withTitle: "Cancel")
        alert.alertStyle = .warning
        if let window = webView.window {
            alert.beginSheetModal(for: window) { response in
                completionHandler(response == .alertFirstButtonReturn)
            }
        } else {
            completionHandler(alert.runModal() == .alertFirstButtonReturn)
        }
    }

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping () -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.addButton(withTitle: "OK")
        if let window = webView.window {
            alert.beginSheetModal(for: window) { _ in completionHandler() }
        } else {
            alert.runModal()
            completionHandler()
        }
    }

    func send(fileAt url: URL) {
        guard let data = try? Data(contentsOf: url) else {
            log("could not read \(url.lastPathComponent)")
            return
        }
        log("file: \(url.lastPathComponent) (\(data.count) bytes)")
        let args = (try? JSONSerialization.data(withJSONObject:
                        [data.base64EncodedString(), url.lastPathComponent]))
            .flatMap { String(data: $0, encoding: .utf8) } ?? "[]"
        let list = String(args.dropFirst().dropLast())
        webView.evaluateJavaScript("window.dtrLoadPdf(\(list))") { _, error in
            if let error = error {
                self.log("page refused the file: \(error.localizedDescription)")
            }
        }
    }

    // MARK: - file out

    /// Called from the page (window.webkit.messageHandlers.saveFile) and from
    /// WKDownload. Always writes through a Save panel that opens in Downloads.
    func save(data: Data, suggestedName: String) {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = suggestedName
        panel.canCreateDirectories = true
        panel.directoryURL = downloadsDir()
        if #available(macOS 11.0, *) {
            switch (suggestedName as NSString).pathExtension.lowercased() {
            case "pdf": panel.allowedContentTypes = [.pdf]
            case "zip": panel.allowedContentTypes = [.zip]
            default: break
            }
        }
        panel.begin { response in
            guard response == .OK, let url = panel.url else {
                self.log("save cancelled")
                return
            }
            do {
                try data.write(to: url)
                self.log("saved \(data.count) bytes to \(url.path)")
                DispatchQueue.main.async { self.reveal(url) }
            } catch {
                self.log("save failed: \(error.localizedDescription)")
            }
        }
    }

    func reveal(_ url: URL) {
        NSWorkspace.shared.activateFileViewerSelecting([url])
    }

    @objc func revealDownloads() {
        NSWorkspace.shared.open(downloadsDir())
    }

    // a navigation that turns into a download (blob:) lands here
    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction,
                 didBecome download: WKDownload) {
        download.delegate = self
    }

    func download(_ download: WKDownload,
                  decideDestinationUsing response: URLResponse,
                  suggestedFilename: String,
                  completionHandler: @escaping (URL?) -> Void) {
        let dir = downloadsDir().appendingPathComponent(suggestedFilename)
        completionHandler(dir)
        log("download → \(dir.path)")
    }

    @objc func reloadPage() {
        if let url = baseURL { webView.load(URLRequest(url: url)) }
    }

    @objc func openInBrowser() {
        if let url = baseURL { NSWorkspace.shared.open(url) }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ note: Notification) { server?.terminate() }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
