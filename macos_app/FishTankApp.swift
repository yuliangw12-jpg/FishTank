import Cocoa
import Darwin
import Foundation
import UniformTypeIdentifiers
import WebKit

// MARK: - Constants

private enum FishTankConfig {
    static let appTitle = "鱼缸"
    static let bridgeURL = URL(string: "http://127.0.0.1:19820/")!
    static let healthURL = URL(string: "http://127.0.0.1:19820/api/state")!
    static let fullSize = NSSize(width: 1380, height: 880)
    static let miniSize = NSSize(width: 430, height: 600)
    static let minSize = NSSize(width: 400, height: 520)
    static let darkBackground = NSColor(calibratedRed: 0.063, green: 0.075, blue: 0.153, alpha: 1.0) // #101327
    static let pollIntervalSeconds: TimeInterval = 0.25
    static let startupTimeoutSeconds: TimeInterval = 25.0
    static let scriptMessageHandlerName = "cyberpondDesktop"
}

// MARK: - Project Root & Python Runner Discovery

struct PythonCommand: Equatable {
    let executable: URL
    let arguments: [String]
    let displayName: String
    var isBundled: Bool = false
}

enum BundledEngineResolver {
    static let engineRelativeDir = "Contents/Resources/engine"
    static let engineBinaryName = "FishTankEngine"

    static func resolveBundledEngine(
        bundleURL: URL = Bundle.main.bundleURL,
        fileManager: FileManager = .default
    ) -> (workingDir: URL, runner: PythonCommand)? {
        let engineDir = bundleURL.appendingPathComponent(engineRelativeDir, isDirectory: true)
        let engineBin = engineDir.appendingPathComponent(engineBinaryName, isDirectory: false)
        guard fileManager.isExecutableFile(atPath: engineBin.path) else {
            return nil
        }
        return (
            workingDir: engineDir,
            runner: PythonCommand(
                executable: engineBin,
                arguments: ["--no-browser"],
                displayName: "Built-in \(engineBinaryName)",
                isBundled: true
            )
        )
    }
}

enum ProjectRootResolver {
    static let entryScriptName = "start_local_all_in_one.py"

    static func candidateDirectories(
        bundleURL: URL = Bundle.main.bundleURL,
        environment: [String: String] = ProcessInfo.processInfo.environment,
        homeDirectory: URL = FileManager.default.homeDirectoryForCurrentUser
    ) -> [URL] {
        var candidates: [URL] = []

        if let envRoot = environment["FISHTANK_PROJECT_ROOT"]?
            .trimmingCharacters(in: .whitespacesAndNewlines),
           !envRoot.isEmpty
        {
            let expanded = NSString(string: envRoot).expandingTildeInPath
            candidates.append(URL(fileURLWithPath: expanded, isDirectory: true))
        }

        let bundleParent = bundleURL.deletingLastPathComponent()
        candidates.append(bundleParent)
        candidates.append(bundleParent.appendingPathComponent("鱼缸", isDirectory: true))

        let twoLevelsUp = bundleParent.deletingLastPathComponent()
        candidates.append(twoLevelsUp)

        // When built into macos_app/dist/鱼缸.app, three levels up is the repo root.
        let threeLevelsUp = twoLevelsUp.deletingLastPathComponent()
        candidates.append(threeLevelsUp)

        candidates.append(homeDirectory.appendingPathComponent("Desktop/鱼缸", isDirectory: true))
        candidates.append(homeDirectory.appendingPathComponent("Desktop/Gemini/CyberPond", isDirectory: true))

        var seen = Set<String>()
        var deduplicated: [URL] = []
        for dir in candidates {
            let normalized = dir.standardizedFileURL
            if seen.insert(normalized.path).inserted {
                deduplicated.append(normalized)
            }
        }
        return deduplicated
    }

    static func resolveProjectRoot(
        bundleURL: URL = Bundle.main.bundleURL,
        environment: [String: String] = ProcessInfo.processInfo.environment,
        homeDirectory: URL = FileManager.default.homeDirectoryForCurrentUser,
        fileManager: FileManager = .default
    ) -> URL? {
        for dir in candidateDirectories(
            bundleURL: bundleURL,
            environment: environment,
            homeDirectory: homeDirectory
        ) {
            let entryFile = dir.appendingPathComponent(entryScriptName, isDirectory: false)
            if fileManager.fileExists(atPath: entryFile.path) {
                return dir
            }
        }
        return nil
    }
}

enum PythonRunnerResolver {
    static func candidateRunners(
        projectRoot: URL,
        homeDirectory: URL = FileManager.default.homeDirectoryForCurrentUser
    ) -> [PythonCommand] {
        let venvPython = projectRoot.appendingPathComponent(".venv/bin/python", isDirectory: false)
        let localUV = homeDirectory.appendingPathComponent(".local/bin/uv", isDirectory: false)
        let homebrewUV = URL(fileURLWithPath: "/opt/homebrew/bin/uv", isDirectory: false)
        let usrLocalUV = URL(fileURLWithPath: "/usr/local/bin/uv", isDirectory: false)
        let systemPython = URL(fileURLWithPath: "/usr/bin/python3", isDirectory: false)

        return [
            PythonCommand(
                executable: venvPython,
                arguments: [ProjectRootResolver.entryScriptName, "--no-browser"],
                displayName: venvPython.path
            ),
            PythonCommand(
                executable: localUV,
                arguments: ["run", "python", ProjectRootResolver.entryScriptName, "--no-browser"],
                displayName: "\(localUV.path) run python"
            ),
            PythonCommand(
                executable: homebrewUV,
                arguments: ["run", "python", ProjectRootResolver.entryScriptName, "--no-browser"],
                displayName: "\(homebrewUV.path) run python"
            ),
            PythonCommand(
                executable: usrLocalUV,
                arguments: ["run", "python", ProjectRootResolver.entryScriptName, "--no-browser"],
                displayName: "\(usrLocalUV.path) run python"
            ),
            PythonCommand(
                executable: systemPython,
                arguments: [ProjectRootResolver.entryScriptName, "--no-browser"],
                displayName: systemPython.path
            ),
        ]
    }

    static func resolveRunner(
        projectRoot: URL,
        homeDirectory: URL = FileManager.default.homeDirectoryForCurrentUser,
        fileManager: FileManager = .default
    ) -> PythonCommand? {
        for candidate in candidateRunners(projectRoot: projectRoot, homeDirectory: homeDirectory) {
            if fileManager.isExecutableFile(atPath: candidate.executable.path) {
                return candidate
            }
        }
        return nil
    }
}

// MARK: - Self Test

@MainActor
enum SelfTestRunner {
    static func run() -> Bool {
        // 1. Verify Cocoa & WebKit runtime classes are available.
        let requiredClasses = [
            "NSApplication",
            "NSWindow",
            "NSSavePanel",
            "NSAlert",
            "WKWebView",
            "WKWebViewConfiguration",
            "WKUserContentController",
            "WKUserScript",
        ]
        for className in requiredClasses {
            guard NSClassFromString(className) != nil else {
                fputs("SELF_TEST_FAILED: missing class \(className)\n", stderr)
                return false
            }
        }

        // 2. Verify WebKit configuration & background color initialization work headless.
        let userContent = WKUserContentController()
        let script = WKUserScript(
            source: "window.__fishtankSelfTest = true;",
            injectionTime: .atDocumentStart,
            forMainFrameOnly: true
        )
        userContent.addUserScript(script)
        let config = WKWebViewConfiguration()
        config.userContentController = userContent
        _ = config
        _ = FishTankConfig.darkBackground

        // 3. Verify project root discovery ordering with synthetic paths.
        let fakeEnv = ["FISHTANK_PROJECT_ROOT": "/tmp/fishtank-env-root"]
        let desktopBundle = URL(fileURLWithPath: "/Users/tester/Desktop/鱼缸.app")
        let desktopCandidates = ProjectRootResolver.candidateDirectories(
            bundleURL: desktopBundle,
            environment: fakeEnv,
            homeDirectory: URL(fileURLWithPath: "/Users/tester")
        )
        guard desktopCandidates.count >= 4,
              desktopCandidates[0].path == "/tmp/fishtank-env-root",
              desktopCandidates[1].path == "/Users/tester/Desktop",
              desktopCandidates[2].path == "/Users/tester/Desktop/鱼缸"
        else {
            fputs("SELF_TEST_FAILED: candidateDirectories order mismatch\n", stderr)
            return false
        }

        let distBundle = URL(fileURLWithPath: "/tmp/CyberPond/macos_app/dist/鱼缸.app")
        let distCandidates = ProjectRootResolver.candidateDirectories(
            bundleURL: distBundle,
            environment: [:],
            homeDirectory: URL(fileURLWithPath: "/Users/tester")
        )
        guard distCandidates.contains(where: { $0.path == "/tmp/CyberPond/macos_app" }),
              distCandidates.contains(where: { $0.path == "/tmp/CyberPond" })
        else {
            fputs("SELF_TEST_FAILED: dist bundle relative root resolution failed\n", stderr)
            return false
        }

        // 4. Exercise live resolution against current bundle/environment.
        if let bundled = BundledEngineResolver.resolveBundledEngine() {
            guard bundled.runner.isBundled,
                  FileManager.default.isExecutableFile(atPath: bundled.runner.executable.path)
            else {
                fputs("SELF_TEST_FAILED: bundled engine resolver returned invalid executable\n", stderr)
                return false
            }
        }
        let resolvedRoot = ProjectRootResolver.resolveProjectRoot()
        if let root = resolvedRoot {
            _ = PythonRunnerResolver.candidateRunners(projectRoot: root)
        }

        // 5. Verify external URL vs localhost / local bridge routing helpers.
        guard let localBridgeURL = URL(string: "http://127.0.0.1:19820/"),
              let localhostURL = URL(string: "http://localhost:8765/ws/pond"),
              let steamOpenIDURL = URL(string: "https://steamcommunity.com/openid/login"),
              let ccLicenseURL = URL(string: "https://creativecommons.org/licenses/by-nc-sa/4.0/"),
              AppDelegate.isLocalHostURL(localBridgeURL),
              AppDelegate.isLocalHostURL(localhostURL),
              !AppDelegate.isLocalHostURL(steamOpenIDURL),
              !AppDelegate.isLocalHostURL(ccLicenseURL),
              AppDelegate.isLocalBridgeURL(localBridgeURL),
              !AppDelegate.isLocalBridgeURL(localhostURL),
              !AppDelegate.isLocalBridgeURL(steamOpenIDURL)
        else {
            fputs("SELF_TEST_FAILED: URL routing check failed\n", stderr)
            return false
        }

        print("FISHTANK_APP_SELF_TEST_OK")
        return true
    }
}

// MARK: - Logging & HTML Templates

enum FishTankLogStore {
    static var logDirectoryURL: URL {
        FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Logs/FishTank", isDirectory: true)
    }

    static var logFileURL: URL {
        logDirectoryURL.appendingPathComponent("fishtank.log", isDirectory: false)
    }

    static func prepareLogFileHandle(header: String) -> FileHandle? {
        let fm = FileManager.default
        do {
            try fm.createDirectory(at: logDirectoryURL, withIntermediateDirectories: true)
            if !fm.fileExists(atPath: logFileURL.path) {
                fm.createFile(atPath: logFileURL.path, contents: nil)
            } else if let attrs = try? fm.attributesOfItem(atPath: logFileURL.path),
                      let size = attrs[.size] as? NSNumber,
                      size.int64Value > 2 * 1024 * 1024
            {
                try Data().write(to: logFileURL)
            }
            let handle = try FileHandle(forWritingTo: logFileURL)
            try handle.seekToEnd()
            if let data = header.data(using: .utf8) {
                try handle.write(contentsOf: data)
            }
            return handle
        } catch {
            return nil
        }
    }

    static func appendLine(_ line: String) {
        guard let handle = prepareLogFileHandle(header: "\(line)\n") else { return }
        try? handle.close()
    }

    static func readTail(maxLines: Int = 40) -> String {
        guard let data = try? Data(contentsOf: logFileURL) else {
            return "暂无日志文件（\(logFileURL.path)）。"
        }
        let tailData = data.count > 24_576 ? data.suffix(24_576) : data
        let text = String(decoding: tailData, as: UTF8.self)
        let lines = text.split(separator: "\n", omittingEmptySubsequences: false).suffix(maxLines)
        let joined = lines.joined(separator: "\n").trimmingCharacters(in: .whitespacesAndNewlines)
        return joined.isEmpty ? "日志暂时为空。" : joined
    }
}

enum FishTankHTML {
    static func escapeHTML(_ raw: String) -> String {
        raw
            .replacingOccurrences(of: "&", with: "&amp;")
            .replacingOccurrences(of: "<", with: "&lt;")
            .replacingOccurrences(of: ">", with: "&gt;")
            .replacingOccurrences(of: "\"", with: "&quot;")
            .replacingOccurrences(of: "'", with: "&#39;")
    }

    static func splashHTML() -> String {
        """
        <!doctype html>
        <html lang="zh-CN">
        <head>
          <meta charset="utf-8" />
          <meta name="viewport" content="width=device-width, initial-scale=1.0" />
          <title>鱼缸</title>
          <style>
            * { box-sizing: border-box; }
            html, body {
              margin: 0;
              width: 100%;
              height: 100%;
              overflow: hidden;
              background: #101327;
              color: #EAF2FF;
              font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "SF Pro Display", sans-serif;
              -webkit-user-select: none;
            }
            .stage {
              position: relative;
              width: 100%;
              height: 100%;
              display: grid;
              place-items: center;
              background:
                radial-gradient(circle at 22% 24%, rgba(56, 189, 248, 0.14), transparent 46%),
                radial-gradient(circle at 78% 72%, rgba(45, 212, 191, 0.12), transparent 52%),
                radial-gradient(circle at 50% 42%, rgba(99, 132, 255, 0.14), #101327 72%);
            }
            .stars {
              position: absolute;
              inset: 0;
              pointer-events: none;
              background-image:
                radial-gradient(1.5px 1.5px at 14% 22%, rgba(255,255,255,0.55), transparent),
                radial-gradient(1px 1px at 31% 16%, rgba(125,211,252,0.7), transparent),
                radial-gradient(1.5px 1.5px at 72% 19%, rgba(255,255,255,0.5), transparent),
                radial-gradient(1px 1px at 85% 34%, rgba(186,230,253,0.6), transparent),
                radial-gradient(1.5px 1.5px at 26% 74%, rgba(125,211,252,0.55), transparent),
                radial-gradient(1px 1px at 66% 81%, rgba(255,255,255,0.45), transparent),
                radial-gradient(1.5px 1.5px at 90% 68%, rgba(45,212,191,0.5), transparent);
              animation: twinkle 4.8s ease-in-out infinite alternate;
            }
            .card {
              position: relative;
              z-index: 2;
              display: flex;
              flex-direction: column;
              align-items: center;
              text-align: center;
              padding: 36px 40px;
              border-radius: 22px;
              background: rgba(19, 24, 52, 0.72);
              border: 1px solid rgba(125, 211, 252, 0.2);
              box-shadow: 0 24px 64px rgba(4, 8, 22, 0.65), inset 0 1px 0 rgba(255, 255, 255, 0.08);
              backdrop-filter: blur(18px);
              max-width: 440px;
            }
            .orb-wrap {
              position: relative;
              width: 84px;
              height: 84px;
              margin-bottom: 22px;
              display: grid;
              place-items: center;
            }
            .orb-ring {
              position: absolute;
              inset: 0;
              border-radius: 50%;
              border: 2px solid rgba(56, 189, 248, 0.25);
              border-top-color: #38BDF8;
              border-right-color: #2DD4BF;
              animation: spin 1.6s linear infinite;
            }
            .orb-core {
              width: 62px;
              height: 62px;
              border-radius: 50%;
              display: grid;
              place-items: center;
              font-size: 28px;
              background: radial-gradient(circle at 35% 30%, rgba(56, 189, 248, 0.34), rgba(20, 31, 68, 0.92));
              box-shadow: 0 0 28px rgba(56, 189, 248, 0.32);
              animation: floatOrb 2.8s ease-in-out infinite;
            }
            h1 {
              margin: 0 0 10px;
              font-size: 19px;
              font-weight: 600;
              letter-spacing: 0.3px;
              color: #F4F8FF;
            }
            p {
              margin: 0;
              font-size: 13px;
              line-height: 1.6;
              color: #9BB0D4;
            }
            .dots {
              display: inline-flex;
              gap: 6px;
              margin-top: 18px;
            }
            .dots span {
              width: 6px;
              height: 6px;
              border-radius: 50%;
              background: #38BDF8;
              opacity: 0.35;
              animation: pulseDot 1.4s ease-in-out infinite;
            }
            .dots span:nth-child(2) { animation-delay: 0.22s; }
            .dots span:nth-child(3) { animation-delay: 0.44s; }
            @keyframes spin { to { transform: rotate(360deg); } }
            @keyframes floatOrb {
              0%, 100% { transform: translateY(0px); }
              50% { transform: translateY(-4px); }
            }
            @keyframes pulseDot {
              0%, 100% { opacity: 0.3; transform: scale(0.9); }
              50% { opacity: 1; transform: scale(1.2); }
            }
            @keyframes twinkle {
              from { opacity: 0.55; }
              to { opacity: 0.95; }
            }
          </style>
        </head>
        <body>
          <div class="stage">
            <div class="stars"></div>
            <main class="card">
              <div class="orb-wrap">
                <div class="orb-ring"></div>
                <div class="orb-core">🫧</div>
              </div>
              <h1>🫧 鱼缸正在唤醒角色与本地引擎…</h1>
              <p>正在静默启动本地纯文本中继与统一网关，马上带你进入深海广场。</p>
              <div class="dots" aria-hidden="true"><span></span><span></span><span></span></div>
            </main>
          </div>
        </body>
        </html>
        """
    }

    static func errorHTML(
        headline: String,
        detail: String,
        projectRoot: String,
        runnerDescription: String,
        logPath: String,
        logTail: String
    ) -> String {
        """
        <!doctype html>
        <html lang="zh-CN">
        <head>
          <meta charset="utf-8" />
          <meta name="viewport" content="width=device-width, initial-scale=1.0" />
          <title>鱼缸 · 启动诊断</title>
          <style>
            * { box-sizing: border-box; }
            html, body {
              margin: 0;
              min-height: 100%;
              background: #101327;
              color: #EAF2FF;
              font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "SF Pro Text", sans-serif;
            }
            body {
              display: grid;
              place-items: center;
              padding: 28px;
              background:
                radial-gradient(circle at 20% 20%, rgba(56, 189, 248, 0.12), transparent 45%),
                radial-gradient(circle at 80% 80%, rgba(251, 113, 133, 0.10), transparent 50%),
                #101327;
            }
            .panel {
              width: 100%;
              max-width: 700px;
              background: rgba(20, 26, 56, 0.92);
              border: 1px solid rgba(125, 211, 252, 0.22);
              border-radius: 18px;
              padding: 26px 28px;
              box-shadow: 0 22px 54px rgba(5, 8, 22, 0.6);
            }
            h1 {
              margin: 0 0 10px;
              font-size: 20px;
              color: #7DD3FC;
            }
            .desc {
              margin: 0 0 16px;
              font-size: 14px;
              line-height: 1.65;
              color: #B6C7E3;
            }
            .meta {
              display: grid;
              gap: 6px;
              margin-bottom: 16px;
              padding: 12px 14px;
              border-radius: 12px;
              background: rgba(12, 16, 36, 0.8);
              border: 1px solid rgba(148, 163, 184, 0.18);
              font-size: 12.5px;
              color: #9FB4D6;
              word-break: break-all;
            }
            .meta code {
              color: #E2EEFF;
              font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            }
            .log-label {
              font-size: 12px;
              font-weight: 600;
              color: #8FA8CE;
              margin-bottom: 8px;
            }
            pre {
              margin: 0 0 20px;
              padding: 14px;
              border-radius: 12px;
              background: #0A0E1E;
              border: 1px solid rgba(125, 211, 252, 0.16);
              color: #FDA4AF;
              font-size: 12px;
              line-height: 1.5;
              max-height: 240px;
              overflow: auto;
              white-space: pre-wrap;
              word-break: break-word;
              font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            }
            .actions {
              display: flex;
              flex-wrap: wrap;
              gap: 10px;
            }
            button {
              border: none;
              border-radius: 10px;
              padding: 10px 18px;
              font-size: 14px;
              font-weight: 600;
              cursor: pointer;
              transition: transform 0.12s ease, opacity 0.12s ease;
            }
            button:active { transform: scale(0.98); }
            .btn-primary {
              background: linear-gradient(135deg, #38BDF8, #2DD4BF);
              color: #081223;
            }
            .btn-secondary {
              background: rgba(148, 163, 184, 0.16);
              color: #DCE8FF;
              border: 1px solid rgba(148, 163, 184, 0.24);
            }
          </style>
        </head>
        <body>
          <main class="panel">
            <h1>\(escapeHTML(headline))</h1>
            <p class="desc">\(escapeHTML(detail))</p>
            <div class="meta">
              <div><strong>项目目录：</strong><code>\(escapeHTML(projectRoot))</code></div>
              <div><strong>Python 启动器：</strong><code>\(escapeHTML(runnerDescription))</code></div>
              <div><strong>日志文件：</strong><code>\(escapeHTML(logPath))</code></div>
            </div>
            <div class="log-label">最近引擎日志（fishtank.log）：</div>
            <pre>\(escapeHTML(logTail))</pre>
            <div class="actions">
              <button type="button" class="btn-primary" onclick="postAction('retryLaunch')">🔄 重试启动</button>
              <button type="button" class="btn-secondary" onclick="postAction('revealLog')">📄 查看日志文件</button>
            </div>
          </main>
          <script>
            function postAction(type) {
              if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.cyberpondDesktop) {
                window.webkit.messageHandlers.cyberpondDesktop.postMessage({ type: type });
              }
            }
          </script>
        </body>
        </html>
        """
    }
}

// MARK: - App Delegate & Desktop Bridge

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler, WKDownloadDelegate {
    private var window: NSWindow!
    private var webView: WKWebView!
    private var launchTask: Task<Void, Never>?
    private var spawnedBackendProcess: Process?
    private var backendStdinPipe: Pipe?
    private var backendProcessGroupId: pid_t?
    private var isMiniMode = false
    private var isTerminating = false
    private var activeDownloads: [ObjectIdentifier: WKDownload] = [:]

    private lazy var probeSession: URLSession = {
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 1.2
        config.timeoutIntervalForResource = 1.5
        config.requestCachePolicy = .reloadIgnoringLocalCacheData
        return URLSession(configuration: config)
    }()

    // MARK: NSApplicationDelegate

    func applicationDidFinishLaunching(_ notification: Notification) {
        setupApplicationMenu()
        setupMainWindow()
        setupWebView()
        showSplashScreen()

        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)

        startLaunchSequence()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        true
    }

    func applicationWillTerminate(_ notification: Notification) {
        isTerminating = true
        launchTask?.cancel()
        terminateSpawnedBackend()
    }

    func windowShouldClose(_ sender: NSWindow) -> Bool {
        true
    }

    // MARK: Menu Bar Setup

    private func setupApplicationMenu() {
        let mainMenu = NSMenu()

        // 鱼缸 Application Menu
        let appMenuItem = NSMenuItem()
        let appMenu = NSMenu(title: FishTankConfig.appTitle)
        appMenu.addItem(
            withTitle: "关于 鱼缸",
            action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)),
            keyEquivalent: ""
        )
        appMenu.addItem(.separator())
        let quitItem = NSMenuItem(
            title: "退出 鱼缸",
            action: #selector(NSApplication.terminate(_:)),
            keyEquivalent: "q"
        )
        quitItem.keyEquivalentModifierMask = [.command]
        appMenu.addItem(quitItem)
        appMenuItem.submenu = appMenu
        mainMenu.addItem(appMenuItem)

        // 编辑 Edit Menu (supports Cmd+C / Cmd+V / Cmd+A inside WebKit inputs)
        let editMenuItem = NSMenuItem()
        let editMenu = NSMenu(title: "编辑")
        editMenu.addItem(withTitle: "撤销", action: Selector(("undo:")), keyEquivalent: "z")
        editMenu.addItem(withTitle: "重做", action: Selector(("redo:")), keyEquivalent: "Z")
        editMenu.addItem(.separator())
        editMenu.addItem(withTitle: "剪切", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        editMenu.addItem(withTitle: "拷贝", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "粘贴", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        editMenu.addItem(withTitle: "全选", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editMenuItem.submenu = editMenu
        mainMenu.addItem(editMenuItem)

        // 视图 View Menu
        let viewMenuItem = NSMenuItem()
        let viewMenu = NSMenu(title: "视图")

        let reloadItem = NSMenuItem(
            title: "重新加载",
            action: #selector(handleReloadMenuAction(_:)),
            keyEquivalent: "r"
        )
        reloadItem.target = self
        reloadItem.keyEquivalentModifierMask = [.command]
        viewMenu.addItem(reloadItem)

        let miniModeItem = NSMenuItem(
            title: "切换迷你模式",
            action: #selector(handleToggleMiniModeMenuAction(_:)),
            keyEquivalent: "m"
        )
        miniModeItem.target = self
        miniModeItem.keyEquivalentModifierMask = [.command]
        viewMenu.addItem(miniModeItem)

        viewMenuItem.submenu = viewMenu
        mainMenu.addItem(viewMenuItem)

        NSApp.mainMenu = mainMenu
    }

    @objc private func handleReloadMenuAction(_ sender: Any?) {
        if let currentURL = webView.url, Self.isLocalBridgeURL(currentURL) {
            webView.reload()
        } else {
            startLaunchSequence()
        }
    }

    @objc private func handleToggleMiniModeMenuAction(_ sender: Any?) {
        let js = """
        (function () {
          var btn = document.getElementById('btn-mini-mode');
          if (btn) {
            btn.click();
            return true;
          }
          return false;
        })();
        """
        webView.evaluateJavaScript(js) { [weak self] result, error in
            Task { @MainActor [weak self] in
                guard let self else { return }
                let handledByPage = (error == nil) && ((result as? Bool) == true)
                if !handledByPage {
                    self.applyMiniMode(!self.isMiniMode)
                }
            }
        }
    }

    // MARK: Window & WebView Setup

    private func setupMainWindow() {
        let initialSize = fittedSize(FishTankConfig.fullSize)
        let rect = NSRect(origin: .zero, size: initialSize)
        window = NSWindow(
            contentRect: rect,
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        window.title = FishTankConfig.appTitle
        window.minSize = FishTankConfig.minSize
        window.backgroundColor = FishTankConfig.darkBackground
        window.appearance = NSAppearance(named: .darkAqua)
        window.titlebarAppearsTransparent = true
        window.isReleasedWhenClosed = false
        window.delegate = self
    }

    private func setupWebView() {
        let userContentController = WKUserContentController()
        userContentController.add(self, name: FishTankConfig.scriptMessageHandlerName)

        let bridgeScript = WKUserScript(
            source: injectedBridgeJavaScript(),
            injectionTime: .atDocumentStart,
            forMainFrameOnly: true
        )
        userContentController.addUserScript(bridgeScript)

        let config = WKWebViewConfiguration()
        config.userContentController = userContentController
        config.websiteDataStore = .default()

        webView = WKWebView(frame: window.contentView?.bounds ?? .zero, configuration: config)
        webView.autoresizingMask = [.width, .height]
        webView.navigationDelegate = self
        webView.uiDelegate = self
        if #available(macOS 12.0, *) {
            webView.underPageBackgroundColor = FishTankConfig.darkBackground
        }

        window.contentView = webView
    }

    private func injectedBridgeJavaScript() -> String {
        """
        (function () {
          if (!window.cyberpondDesktop) {
            window.cyberpondDesktop = {
              isNativeMacApp: true,
              setMiniMode: function (isMini) {
                var flag = Boolean(isMini);
                try {
                  if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.cyberpondDesktop) {
                    window.webkit.messageHandlers.cyberpondDesktop.postMessage({
                      type: 'setMiniMode',
                      isMini: flag
                    });
                  }
                } catch (err) {}
                return Promise.resolve({ ok: true, isMini: flag });
              },
              openExternalUrl: function (url) {
                try {
                  if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.cyberpondDesktop) {
                    window.webkit.messageHandlers.cyberpondDesktop.postMessage({
                      type: 'openExternalUrl',
                      url: String(url || '')
                    });
                    return true;
                  }
                } catch (err) {}
                return false;
              }
            };
          }

          function dispatchDataUrlDownload(href, filename) {
            var safeName = filename || 'fishtank-report.png';
            if (href.indexOf('data:') === 0) {
              window.webkit.messageHandlers.cyberpondDesktop.postMessage({
                type: 'saveDataUrl',
                dataUrl: href,
                filename: safeName
              });
              return true;
            }
            if (href.indexOf('blob:') === 0) {
              fetch(href)
                .then(function (resp) { return resp.blob(); })
                .then(function (blob) {
                  var reader = new FileReader();
                  reader.onloadend = function () {
                    if (typeof reader.result === 'string') {
                      window.webkit.messageHandlers.cyberpondDesktop.postMessage({
                        type: 'saveDataUrl',
                        dataUrl: reader.result,
                        filename: safeName
                      });
                    }
                  };
                  reader.readAsDataURL(blob);
                })
                .catch(function () {});
              return true;
            }
            return false;
          }

          if (!window.__fishtankDownloadHooked) {
            window.__fishtankDownloadHooked = true;
            var originalClick = HTMLAnchorElement.prototype.click;
            HTMLAnchorElement.prototype.click = function () {
              try {
                var href = this.getAttribute('href') || this.href || '';
                if (this.hasAttribute('download') && (href.indexOf('data:') === 0 || href.indexOf('blob:') === 0)) {
                  if (dispatchDataUrlDownload(href, this.getAttribute('download'))) {
                    return;
                  }
                }
              } catch (err) {}
              return originalClick.apply(this, arguments);
            };

            document.addEventListener('click', function (ev) {
              var target = ev.target;
              if (!target || !target.closest) return;
              var anchor = target.closest('a[download]');
              if (!anchor) return;
              var href = anchor.getAttribute('href') || anchor.href || '';
              if (href.indexOf('data:') === 0 || href.indexOf('blob:') === 0) {
                ev.preventDefault();
                dispatchDataUrlDownload(href, anchor.getAttribute('download'));
              }
            }, true);
          }
        })();
        """
    }

    private func showSplashScreen() {
        webView.loadHTMLString(FishTankHTML.splashHTML(), baseURL: nil)
    }

    // MARK: Backend Probe, Launch & Polling

    private func startLaunchSequence() {
        launchTask?.cancel()
        showSplashScreen()

        launchTask = Task { [weak self] in
            guard let self else { return }
            await self.ensureBackendAndLoadUI()
        }
    }

    private func ensureBackendAndLoadUI() async {
        // 1. Check if the local gateway is already listening.
        if await probeBridgeAlive() {
            if !Task.isCancelled {
                webView.load(URLRequest(url: FishTankConfig.bridgeURL))
            }
            return
        }

        // 2. Prefer bundled standalone FishTankEngine inside 鱼缸.app/Contents/Resources/engine/,
        //    falling back to external source directory + Python/uv for developer builds.
        let projectRoot: URL
        let runner: PythonCommand
        if let bundled = BundledEngineResolver.resolveBundledEngine() {
            projectRoot = bundled.workingDir
            runner = bundled.runner
        } else {
            guard let resolvedRoot = ProjectRootResolver.resolveProjectRoot() else {
                let searched = ProjectRootResolver.candidateDirectories().map(\.path).joined(separator: "\n")
                FishTankLogStore.appendLine("[FishTankApp] Unable to locate start_local_all_in_one.py. Checked:\n\(searched)")
                showStartupError(
                    headline: "未找到鱼缸项目目录",
                    detail: "未能在常见位置找到包含 start_local_all_in_one.py 的目录。请使用 Releases 中的独立版 鱼缸.app，或将 鱼缸.app 放入项目根目录。",
                    projectRoot: "未找到（已搜索内置引擎与常见路径）",
                    runnerDescription: "未启动"
                )
                return
            }

            guard let resolvedRunner = PythonRunnerResolver.resolveRunner(projectRoot: resolvedRoot) else {
                FishTankLogStore.appendLine("[FishTankApp] No Python executable found for projectRoot=\(resolvedRoot.path)")
                showStartupError(
                    headline: "未找到可用的 Python 运行环境",
                    detail: "已定位项目目录，但未找到 .venv/bin/python、~/.local/bin/uv 或 /usr/bin/python3。请先安装 uv 或下载独立版 鱼缸.app。",
                    projectRoot: resolvedRoot.path,
                    runnerDescription: "未找到可执行 Python"
                )
                return
            }
            projectRoot = resolvedRoot
            runner = resolvedRunner
        }

        // 4. Spawn background process silently (no terminal window) if not already running from an earlier attempt.
        let launchedProc: Process
        if let existing = spawnedBackendProcess, existing.isRunning {
            launchedProc = existing
        } else {
            do {
                launchedProc = try spawnBackendProcess(projectRoot: projectRoot, runner: runner)
            } catch {
                FishTankLogStore.appendLine("[FishTankApp] Failed spawning backend: \(error.localizedDescription)")
                showStartupError(
                    headline: "鱼缸后台引擎启动失败",
                    detail: "拉起本地 Python 进程时发生错误：\(error.localizedDescription)",
                    projectRoot: projectRoot.path,
                    runnerDescription: runner.displayName
                )
                return
            }
        }

        // 5. Poll http://127.0.0.1:19820/api/state every 0.25s up to 25s.
        let maxAttempts = Int(FishTankConfig.startupTimeoutSeconds / FishTankConfig.pollIntervalSeconds)
        let pollNanos = UInt64(FishTankConfig.pollIntervalSeconds * 1_000_000_000)

        for _ in 0..<maxAttempts {
            if Task.isCancelled || isTerminating {
                return
            }
            if await probeBridgeAlive() {
                if !Task.isCancelled {
                    webView.load(URLRequest(url: FishTankConfig.bridgeURL))
                }
                return
            }

            if !launchedProc.isRunning {
                // Give one final quick probe in case an existing instance just took over the port.
                if await probeBridgeAlive() {
                    if !Task.isCancelled {
                        webView.load(URLRequest(url: FishTankConfig.bridgeURL))
                    }
                    return
                }
                showStartupError(
                    headline: "鱼缸后台引擎意外退出（状态码 \(launchedProc.terminationStatus)）",
                    detail: "本地网关进程启动后提前退出，未能响应 http://127.0.0.1:19820/api/state。请查看下方日志排查依赖或端口占用。",
                    projectRoot: projectRoot.path,
                    runnerDescription: runner.displayName
                )
                return
            }

            try? await Task.sleep(nanoseconds: pollNanos)
        }

        showStartupError(
            headline: "鱼缸后台引擎响应超时（25 秒）",
            detail: "已拉起后台引擎，但在 25 秒内尚未等到 http://127.0.0.1:19820/api/state 返回 200。若是首次通过 uv 下载依赖，可点击下方重试。",
            projectRoot: projectRoot.path,
            runnerDescription: runner.displayName
        )
    }

    private func probeBridgeAlive() async -> Bool {
        var request = URLRequest(url: FishTankConfig.healthURL)
        request.httpMethod = "GET"
        request.timeoutInterval = 1.2
        do {
            let (data, response) = try await probeSession.data(for: request)
            guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
                return false
            }
            guard let json = try JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                return false
            }
            return json["client_id"] != nil || json["local_pets"] != nil
        } catch {
            return false
        }
    }

    @discardableResult
    private func spawnBackendProcess(projectRoot: URL, runner: PythonCommand) throws -> Process {
        let timestamp = ISO8601DateFormatter().string(from: Date())
        let header = "\n=== [FishTank.app] Launch \(timestamp) | root=\(projectRoot.path) | cmd=\(runner.displayName) ===\n"
        let logHandle = FishTankLogStore.prepareLogFileHandle(header: header)

        let process = Process()
        process.executableURL = runner.executable
        process.arguments = runner.arguments
        process.currentDirectoryURL = projectRoot

        var env = ProcessInfo.processInfo.environment
        let homeBin = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".local/bin").path
        let basePath = env["PATH"] ?? "/usr/bin:/bin:/usr/sbin:/sbin"
        env["PATH"] = "\(homeBin):/opt/homebrew/bin:/usr/local/bin:\(basePath)"
        env["PYTHONUNBUFFERED"] = "1"
        env["CYBERPOND_NO_BROWSER"] = "1"
        if !runner.isBundled {
            env["PYTHONPATH"] = projectRoot.path
        } else {
            env.removeValue(forKey: "PYTHONPATH")
            env.removeValue(forKey: "PYTHONHOME")
        }
        process.environment = env

        // Keep an open stdin Pipe in the parent so the OS delivers EOF if the app is force-killed.
        try? backendStdinPipe?.fileHandleForWriting.close()
        backendStdinPipe = nil
        let stdinPipe = Pipe()
        process.standardInput = stdinPipe

        if let logHandle {
            process.standardOutput = logHandle
            process.standardError = logHandle
        } else {
            process.standardOutput = FileHandle.nullDevice
            process.standardError = FileHandle.nullDevice
        }

        process.terminationHandler = { [weak self] terminated in
            Task { @MainActor [weak self] in
                guard let self else { return }
                if self.spawnedBackendProcess === terminated {
                    self.spawnedBackendProcess = nil
                    try? self.backendStdinPipe?.fileHandleForWriting.close()
                    self.backendStdinPipe = nil
                }
            }
        }

        do {
            try process.run()
        } catch {
            try? stdinPipe.fileHandleForReading.close()
            try? stdinPipe.fileHandleForWriting.close()
            try? logHandle?.close()
            throw error
        }

        try? stdinPipe.fileHandleForReading.close()
        try? logHandle?.close()

        backendStdinPipe = stdinPipe
        spawnedBackendProcess = process

        let pid = process.processIdentifier
        let myPgid = getpgrp()
        let detectedPgid = pid > 0 ? getpgid(pid) : -1
        if detectedPgid > 0 && detectedPgid != myPgid {
            backendProcessGroupId = detectedPgid
        } else if pid > 0 && setpgid(pid, pid) == 0 {
            backendProcessGroupId = pid
        } else {
            backendProcessGroupId = nil
        }

        return process
    }

    private func terminateSpawnedBackend() {
        try? backendStdinPipe?.fileHandleForWriting.close()
        backendStdinPipe = nil

        let proc = spawnedBackendProcess
        spawnedBackendProcess = nil

        let pgid = backendProcessGroupId
        backendProcessGroupId = nil

        let myPgid = getpgrp()
        let isolatedPgid: pid_t? = {
            if let g = pgid, g > 0, g != myPgid {
                return g
            }
            if let pid = proc?.processIdentifier, pid > 0 {
                let livePgid = getpgid(pid)
                if livePgid > 0 && livePgid != myPgid {
                    return livePgid
                }
            }
            return nil
        }()

        if let targetPgid = isolatedPgid {
            kill(-targetPgid, SIGTERM)
        } else if let proc, proc.isRunning {
            proc.terminate()
        } else {
            return
        }

        let deadline = Date().addingTimeInterval(1.5)
        while Date() < deadline {
            let procRunning = proc?.isRunning ?? false
            let groupAlive = isolatedPgid.map { kill(-$0, 0) == 0 } ?? false
            if !procRunning && !groupAlive {
                break
            }
            usleep(40_000)
        }

        if let targetPgid = isolatedPgid, kill(-targetPgid, 0) == 0 {
            kill(-targetPgid, SIGKILL)
        } else if let proc, proc.isRunning, proc.processIdentifier > 0 {
            kill(proc.processIdentifier, SIGKILL)
        }
    }

    private func showStartupError(
        headline: String,
        detail: String,
        projectRoot: String,
        runnerDescription: String
    ) {
        let html = FishTankHTML.errorHTML(
            headline: headline,
            detail: detail,
            projectRoot: projectRoot,
            runnerDescription: runnerDescription,
            logPath: FishTankLogStore.logFileURL.path,
            logTail: FishTankLogStore.readTail(maxLines: 40)
        )
        webView.loadHTMLString(html, baseURL: nil)
    }

    // MARK: Mini Mode & Window Geometry

    private func fittedSize(_ desired: NSSize) -> NSSize {
        guard let visibleFrame = (window?.screen ?? NSScreen.main)?.visibleFrame else {
            return desired
        }
        return NSSize(
            width: min(desired.width, max(FishTankConfig.minSize.width, visibleFrame.width)),
            height: min(desired.height, max(FishTankConfig.minSize.height, visibleFrame.height))
        )
    }

    private func applyMiniMode(_ mini: Bool) {
        isMiniMode = mini
        if window.styleMask.contains(.fullScreen) {
            window.toggleFullScreen(nil)
        }

        let desiredSize = mini ? FishTankConfig.miniSize : FishTankConfig.fullSize
        let targetSize = fittedSize(desiredSize)
        window.level = mini ? .floating : .normal

        let currentFrame = window.frame
        let screenFrame = (window.screen ?? NSScreen.main)?.visibleFrame
            ?? NSRect(x: 0, y: 0, width: 1440, height: 900)

        var newOrigin: NSPoint
        if mini {
            // Anchor top-right corner while shrinking into floating widget.
            newOrigin = NSPoint(
                x: currentFrame.maxX - targetSize.width,
                y: currentFrame.maxY - targetSize.height
            )
        } else {
            // Re-center around current center when restoring full size.
            newOrigin = NSPoint(
                x: currentFrame.midX - targetSize.width / 2.0,
                y: currentFrame.midY - targetSize.height / 2.0
            )
        }

        // Clamp within screen visible bounds so the window never leaves the screen.
        newOrigin.x = min(max(newOrigin.x, screenFrame.minX), screenFrame.maxX - targetSize.width)
        newOrigin.y = min(max(newOrigin.y, screenFrame.minY), screenFrame.maxY - targetSize.height)

        let targetFrame = NSRect(origin: newOrigin, size: targetSize)
        window.setFrame(targetFrame, display: true, animate: true)
    }

    // MARK: WKScriptMessageHandler

    func userContentController(
        _ userContentController: WKUserContentController,
        didReceive message: WKScriptMessage
    ) {
        guard message.frameInfo.isMainFrame,
              message.name == FishTankConfig.scriptMessageHandlerName,
              let body = message.body as? [String: Any],
              let type = body["type"] as? String
        else {
            return
        }

        let origin = message.frameInfo.securityOrigin
        let originHost = origin.host.lowercased()
        let originProto = origin.`protocol`.lowercased()
        let isBridgeOrigin =
            originProto == "http" &&
            (originHost == "127.0.0.1" || originHost == "localhost") &&
            origin.port == 19820
        let isSplashOrErrorOrigin =
            originHost.isEmpty &&
            origin.port == 0 &&
            (originProto.isEmpty || originProto == "about")

        switch type {
        case "setMiniMode":
            guard isBridgeOrigin else { return }
            let mini = (body["isMini"] as? Bool) ?? false
            applyMiniMode(mini)
        case "retryLaunch":
            guard isBridgeOrigin || isSplashOrErrorOrigin else { return }
            startLaunchSequence()
        case "revealLog":
            guard isBridgeOrigin || isSplashOrErrorOrigin else { return }
            let logURL = FishTankLogStore.logFileURL
            if FileManager.default.fileExists(atPath: logURL.path) {
                NSWorkspace.shared.activateFileViewerSelecting([logURL])
            } else {
                NSWorkspace.shared.open(FishTankLogStore.logDirectoryURL)
            }
        case "saveDataUrl":
            guard isBridgeOrigin else { return }
            guard let dataUrl = body["dataUrl"] as? String else { return }
            let filename = (body["filename"] as? String) ?? "CyberPond_战报.png"
            saveDataURLWithPanel(dataUrl, suggestedFilename: filename)
        case "openExternalUrl":
            guard isBridgeOrigin else { return }
            if let rawURL = body["url"] as? String,
               let url = URL(string: rawURL),
               Self.isAllowedExternalWebURL(url)
            {
                NSWorkspace.shared.open(url)
            }
        default:
            break
        }
    }

    private func saveDataURLWithPanel(_ dataURLString: String, suggestedFilename: String) {
        guard let commaIndex = dataURLString.firstIndex(of: ",") else { return }
        let header = String(dataURLString[..<commaIndex]).lowercased()
        let payload = String(dataURLString[dataURLString.index(after: commaIndex)...])

        let decodedData: Data?
        if header.contains(";base64") {
            decodedData = Data(base64Encoded: payload, options: .ignoreUnknownCharacters)
        } else {
            decodedData = payload.removingPercentEncoding?.data(using: .utf8)
        }
        guard let fileData = decodedData else { return }

        let panel = makeSavePanel(suggestedFilename: suggestedFilename)
        panel.beginSheetModal(for: window) { response in
            guard response == .OK, let destinationURL = panel.url else { return }
            do {
                try fileData.write(to: destinationURL, options: .atomic)
            } catch {
                let alert = NSAlert()
                alert.alertStyle = .warning
                alert.messageText = "保存失败"
                alert.informativeText = error.localizedDescription
                alert.beginSheetModal(for: self.window)
            }
        }
    }

    private func makeSavePanel(suggestedFilename: String) -> NSSavePanel {
        let panel = NSSavePanel()
        panel.canCreateDirectories = true
        panel.nameFieldStringValue = suggestedFilename.isEmpty ? "CyberPond_战报.png" : suggestedFilename
        if suggestedFilename.lowercased().hasSuffix(".png") {
            panel.allowedContentTypes = [.png]
        }
        return panel
    }

    // MARK: WKNavigationDelegate & WKDownloadDelegate

    nonisolated static func isLocalHostURL(_ url: URL) -> Bool {
        guard let host = url.host?.lowercased() else { return false }
        return host == "127.0.0.1" || host == "localhost" || host == "::1" || host == "[::1]"
    }

    nonisolated static func isLocalBridgeURL(_ url: URL) -> Bool {
        guard let scheme = url.scheme?.lowercased(), scheme == "http",
              let host = url.host?.lowercased(),
              (host == "127.0.0.1" || host == "localhost"),
              url.port == 19820
        else {
            return false
        }
        return true
    }

    nonisolated static func isAllowedExternalWebURL(_ url: URL) -> Bool {
        guard let scheme = url.scheme?.lowercased(), (scheme == "http" || scheme == "https") else {
            return false
        }
        if !isLocalHostURL(url) {
            return true
        }
        // Allow local relay Steam OpenID login handoff in browser during local-server testing.
        return url.path == "/api/server/auth/openid/start" && url.port != 19820
    }

    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationAction: WKNavigationAction,
        decisionHandler: @escaping @MainActor @Sendable (WKNavigationActionPolicy) -> Void
    ) {
        if navigationAction.shouldPerformDownload {
            decisionHandler(.download)
            return
        }

        guard let url = navigationAction.request.url else {
            decisionHandler(.cancel)
            return
        }

        let scheme = (url.scheme ?? "").lowercased()
        let isLocalBridge = Self.isLocalBridgeURL(url)
        let isExternalWeb = Self.isAllowedExternalWebURL(url)

        if navigationAction.targetFrame == nil {
            if isLocalBridge {
                webView.load(navigationAction.request)
            } else if isExternalWeb {
                NSWorkspace.shared.open(url)
            }
            decisionHandler(.cancel)
            return
        }

        if isLocalBridge || scheme == "about" {
            decisionHandler(.allow)
            return
        }

        if isExternalWeb {
            NSWorkspace.shared.open(url)
            decisionHandler(.cancel)
            return
        }

        decisionHandler(.cancel)
    }

    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationResponse: WKNavigationResponse,
        decisionHandler: @escaping @MainActor @Sendable (WKNavigationResponsePolicy) -> Void
    ) {
        if !navigationResponse.canShowMIMEType {
            decisionHandler(.download)
            return
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        activeDownloads[ObjectIdentifier(download)] = download
        download.delegate = self
    }

    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        activeDownloads[ObjectIdentifier(download)] = download
        download.delegate = self
    }

    func download(
        _ download: WKDownload,
        decideDestinationUsing response: URLResponse,
        suggestedFilename: String,
        completionHandler: @escaping @MainActor @Sendable (URL?) -> Void
    ) {
        let panel = makeSavePanel(suggestedFilename: suggestedFilename)
        panel.beginSheetModal(for: window) { response in
            guard response == .OK, let destinationURL = panel.url else {
                completionHandler(nil)
                return
            }
            if FileManager.default.fileExists(atPath: destinationURL.path) {
                do {
                    try FileManager.default.removeItem(at: destinationURL)
                } catch {
                    FishTankLogStore.appendLine("[FishTankApp] Failed removing existing download target \(destinationURL.path): \(error.localizedDescription)")
                    completionHandler(nil)
                    return
                }
            }
            completionHandler(destinationURL)
        }
    }

    func downloadDidFinish(_ download: WKDownload) {
        activeDownloads.removeValue(forKey: ObjectIdentifier(download))
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        activeDownloads.removeValue(forKey: ObjectIdentifier(download))
        FishTankLogStore.appendLine("[FishTankApp] Download failed: \(error.localizedDescription)")
    }

    // MARK: WKUIDelegate

    func webView(
        _ webView: WKWebView,
        createWebViewWith configuration: WKWebViewConfiguration,
        for navigationAction: WKNavigationAction,
        windowFeatures: WKWindowFeatures
    ) -> WKWebView? {
        if let url = navigationAction.request.url,
           let scheme = url.scheme?.lowercased(),
           scheme == "http" || scheme == "https"
        {
            if Self.isLocalBridgeURL(url) {
                webView.load(navigationAction.request)
            } else if !Self.isLocalHostURL(url) {
                NSWorkspace.shared.open(url)
            }
        }
        return nil
    }

    func webView(
        _ webView: WKWebView,
        runJavaScriptAlertPanelWithMessage message: String,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping @MainActor @Sendable () -> Void
    ) {
        let alert = NSAlert()
        alert.messageText = FishTankConfig.appTitle
        alert.informativeText = message
        alert.addButton(withTitle: "确定")
        alert.beginSheetModal(for: window) { _ in
            completionHandler()
        }
    }

    func webView(
        _ webView: WKWebView,
        runJavaScriptConfirmPanelWithMessage message: String,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping @MainActor @Sendable (Bool) -> Void
    ) {
        let alert = NSAlert()
        alert.messageText = FishTankConfig.appTitle
        alert.informativeText = message
        alert.addButton(withTitle: "确定")
        alert.addButton(withTitle: "取消")
        alert.beginSheetModal(for: window) { response in
            completionHandler(response == .alertFirstButtonReturn)
        }
    }

    func webView(
        _ webView: WKWebView,
        runJavaScriptTextInputPanelWithPrompt prompt: String,
        defaultText: String?,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping @MainActor @Sendable (String?) -> Void
    ) {
        let alert = NSAlert()
        alert.messageText = FishTankConfig.appTitle
        alert.informativeText = prompt
        alert.addButton(withTitle: "确定")
        alert.addButton(withTitle: "取消")

        let input = NSTextField(frame: NSRect(x: 0, y: 0, width: 280, height: 24))
        input.stringValue = defaultText ?? ""
        alert.accessoryView = input

        alert.beginSheetModal(for: window) { response in
            if response == .alertFirstButtonReturn {
                completionHandler(input.stringValue)
            } else {
                completionHandler(nil)
            }
        }
    }
}

// MARK: - Entry Point

@MainActor
enum FishTankEntry {
    static func main() {
        if CommandLine.arguments.contains("--self-test") {
            let ok = SelfTestRunner.run()
            Darwin.exit(ok ? 0 : 1)
        }

        let app = NSApplication.shared
        let delegate = AppDelegate()
        app.delegate = delegate
        app.setActivationPolicy(.regular)
        app.run()
    }
}

MainActor.assumeIsolated {
    FishTankEntry.main()
}
