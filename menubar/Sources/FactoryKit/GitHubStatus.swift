import Foundation

/// An accepted issue, anywhere in the organization.
public struct Issue: Decodable, Equatable, Sendable, Identifiable {
    public struct Repository: Decodable, Equatable, Sendable { public var name: String }
    public struct Label: Decodable, Equatable, Sendable { public var name: String }

    public var number: Int
    public var title: String
    public var url: URL
    public var updatedAt: Date
    public var repository: Repository
    public var labels: [Label]

    public var id: URL { url }
    public var app: String { repository.name }

    public enum State: Sendable { case needsYou, building, waiting }

    /// Accepting a stuck issue again puts it back in line, even before the old label is gone.
    public var state: State {
        let names = labels.map(\.name)
        if names.contains("building") { return .building }
        return names.contains("accepted") ? .waiting : .needsYou
    }
}

/// What GitHub knows. Two searches cover every app, however many there are.
public struct GitHubStatus: Equatable, Sendable {
    public var open: [Issue]
    public var finished: [Issue]

    public init(open: [Issue] = [], finished: [Issue] = []) {
        self.open = open
        self.finished = finished
    }

    public func issues(_ state: Issue.State) -> [Issue] {
        open.filter { $0.state == state }.sorted { $0.updatedAt < $1.updatedAt }
    }

    /// Asks through the `gh` command, which keeps the login to itself.
    public static func fetch(owner: String) throws -> GitHubStatus {
        let fields = "number,title,url,updatedAt,repository,labels"
        return try GitHubStatus(
            open: decode(run(
                "/usr/bin/env", "gh", "search", "issues", "--owner", owner, "--state", "open", "--limit", "200",
                "--json", fields, "--", "label:accepted,needs-you,building")),
            finished: decode(run(
                "/usr/bin/env", "gh", "search", "issues", "--owner", owner, "--state", "closed", "--label", "accepted",
                "--sort", "updated", "--limit", "3", "--json", fields)))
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
