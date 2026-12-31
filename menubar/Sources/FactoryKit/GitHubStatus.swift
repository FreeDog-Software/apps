import Foundation

/// What GitHub knows about an app: the names of its builds, what's waiting, and what got stuck.
public struct GitHubStatus: Equatable, Sendable {
    public struct Run: Decodable, Equatable, Sendable {
        public var displayTitle: String
        public var status: String
        public var conclusion: String?
        public var updatedAt: Date
        public var url: URL
    }

    public struct Issue: Decodable, Equatable, Sendable {
        public var number: Int
        public var title: String
        public var url: URL
    }

    public var runs: [Run]
    public var needsYou: [Issue]

    public var current: Run? { runs.first { $0.status == "in_progress" } }
    public var waiting: [Run] { runs.filter { !["in_progress", "completed"].contains($0.status) }.reversed() }
    public var last: Run? {
        runs.first { $0.status == "completed" && !["skipped", "cancelled"].contains($0.conclusion) }
    }

    public init(runs: [Run], needsYou: [Issue]) {
        self.runs = runs
        self.needsYou = needsYou
    }

    /// Asks through the `gh` command, which keeps the login to itself.
    public static func fetch(repo: String) throws -> GitHubStatus {
        let runs = try run(
            "/usr/bin/env", "gh", "run", "list", "--repo", repo, "--limit", "30",
            "--json", "displayTitle,status,conclusion,updatedAt,url")
        let issues = try run(
            "/usr/bin/env", "gh", "issue", "list", "--repo", repo, "--label", "needs-you", "--json", "number,title,url")
        return try GitHubStatus(runs: decode(runs), needsYou: decode(issues))
    }

    static func decode<T: Decodable>(_ text: String) throws -> T {
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        return try decoder.decode(T.self, from: Data(text.utf8))
    }
}
