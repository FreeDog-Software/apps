import Foundation

/// A GitHub Actions runner installed on this Mac. Each private app has its own.
public struct Runner: Identifiable, Equatable, Sendable {
    public var folder: URL
    public var repo: String
    public var label: String
    public var log: URL

    public var id: String { repo }
    public var name: String { repo.split(separator: "/").last.map(String.init) ?? repo }

    public init(folder: URL, repo: String, label: String, log: URL) {
        self.folder = folder
        self.repo = repo
        self.label = label
        self.log = log
    }

    /// Finds the runners set up by `connect-mac.sh`.
    public static func all(
        in folder: URL = FileManager.default.homeDirectoryForCurrentUser.appending(path: "actions-runner")
    ) -> [Runner] {
        let folders = (try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? []
        return folders.compactMap(Runner.init(folder:)).sorted { $0.repo < $1.repo }
    }

    init?(folder: URL) {
        struct Settings: Decodable { var gitHubUrl: URL }
        struct Service: Decodable { var Label: String; var StandardOutPath: String }
        guard let data = try? Data(contentsOf: folder.appending(path: ".runner")),
            // The file starts with a byte order mark, which the decoder doesn't accept.
            let settings = try? JSONDecoder().decode(
                Settings.self, from: data.starts(with: [0xEF, 0xBB, 0xBF]) ? data.dropFirst(3) : data),
            let path = try? String(contentsOf: folder.appending(path: ".service"), encoding: .utf8),
            let plist = try? Data(contentsOf: URL(filePath: path.trimmingCharacters(in: .whitespacesAndNewlines))),
            let service = try? PropertyListDecoder().decode(Service.self, from: plist)
        else { return nil }
        self.init(
            folder: folder, repo: settings.gitHubUrl.path().trimmingCharacters(in: ["/"]), label: service.Label,
            log: URL(filePath: service.StandardOutPath))
    }

    public func isOn() -> Bool {
        (try? run("/bin/launchctl", "list", label))?.contains("\"PID\"") ?? false
    }

    public func setOn(_ on: Bool) throws {
        _ = try run(folder.appending(path: "svc.sh").path, on ? "start" : "stop", in: folder)
    }

    public func jobs(isOn: Bool) -> [Job] {
        var jobs = [Job](log: (try? String(contentsOf: log, encoding: .utf8)) ?? "")
        if !isOn { jobs.stopLast() }
        for i in jobs.indices where jobs[i].outcome == .stopped { jobs[i].end = lastSign(of: jobs[i]) }
        return jobs
    }

    /// When a cut-off build last wrote to its own log.
    private func lastSign(of job: Job) -> Date? {
        let style = Date.VerbatimFormatStyle(
            format: """
                Worker_\(year: .extended(minimumLength: 4))\(month: .twoDigits)\(day: .twoDigits)-\
                \(hour: .twoDigits(clock: .twentyFourHour, hourCycle: .zeroBased))\(minute: .twoDigits)\
                \(second: .twoDigits)-utc.log
                """,
            timeZone: .gmt, calendar: Calendar(identifier: .gregorian))
        // The log is named after the moment it was created, a second or so from when the build was announced.
        for offset in [0, 1, -1, 2, -2, 3, -3] {
            let file = folder.appending(path: "_diag/" + job.start.addingTimeInterval(Double(offset)).formatted(style))
            if let date = try? file.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate {
                return date
            }
        }
        return nil
    }
}

struct CommandFailed: Error { var output: String }

/// Runs a command and returns what it printed. Gives up after 20 seconds.
func run(_ command: String, _ arguments: String..., in folder: URL? = nil) throws -> String {
    let process = Process()
    process.executableURL = URL(filePath: command)
    process.arguments = arguments
    process.currentDirectoryURL = folder
    process.environment = [
        "HOME": NSHomeDirectory(), "USER": NSUserName(), "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
    ]
    let output = Pipe()
    process.standardOutput = output
    process.standardError = FileHandle.nullDevice
    try process.run()
    let timeout = DispatchWorkItem { process.terminate() }
    DispatchQueue.global().asyncAfter(deadline: .now() + 20, execute: timeout)
    let text = String(decoding: output.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
    process.waitUntilExit()
    timeout.cancel()
    guard process.terminationStatus == 0 else { throw CommandFailed(output: text) }
    return text
}
