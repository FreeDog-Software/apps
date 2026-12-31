import Foundation

/// One build, as GitHub sees it.
public struct Run: Decodable, Equatable, Sendable {
    public var displayTitle: String
    public var status: String
    public var conclusion: String?
    public var attempt: Int
    public var updatedAt: Date
    public var url: URL

    /// Asks through the `gh` command, which keeps the login to itself.
    public static func all(in repo: String) throws -> [Run] {
        try decode(run(
            "/usr/bin/env", "gh", "run", "list", "--repo", repo, "--event", "issues", "--limit", "30",
            "--json", "displayTitle,status,conclusion,attempt,updatedAt,url"))
    }
}

extension [Run] {
    public var current: Run? { first { $0.status == "in_progress" } }
    public var waiting: [Run] { filter { !["in_progress", "completed"].contains($0.status) }.reversed() }
    public var lastFinished: Run? {
        first { $0.status == "completed" && !["skipped", "cancelled"].contains($0.conclusion) }
    }
}

/// An issue the factory couldn't finish.
public struct StuckIssue: Decodable, Equatable, Sendable {
    public struct Repository: Decodable, Equatable, Sendable { public var nameWithOwner: String }

    public var number: Int
    public var title: String
    public var url: URL
    public var repository: Repository

    /// One search covers every app, however many there are.
    public static func all(ownedBy owner: String) throws -> [StuckIssue] {
        try decode(run(
            "/usr/bin/env", "gh", "search", "issues", "--owner", owner, "--label", "needs-you", "--state", "open",
            "--limit", "50", "--json", "number,title,url,repository"))
    }
}

/// What the watchdog last found. See `pipeline/watchdog.py`.
public struct WatchdogStatus: Decodable, Equatable, Sendable {
    public struct Problem: Decodable, Equatable, Sendable {
        public var id: String
        public var text: String
        public var url: URL
    }

    public var checked: Date
    public var problems: [Problem]

    public static func load() -> WatchdogStatus? {
        let file = URL.applicationSupportDirectory.appending(path: "ios-factory/status.json")
        return try? decode(String(contentsOf: file, encoding: .utf8))
    }
}

func decode<T: Decodable>(_ text: String) throws -> T {
    let decoder = JSONDecoder()
    decoder.dateDecodingStrategy = .iso8601
    return try decoder.decode(T.self, from: Data(text.utf8))
}
