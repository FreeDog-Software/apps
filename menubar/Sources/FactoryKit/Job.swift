import Foundation

/// One build, as recorded in the runner's own log on this Mac.
public struct Job: Equatable, Sendable {
    public enum Outcome: Equatable, Sendable {
        case running, succeeded, failed
        /// Cut off partway: the runner was stopped or the Mac shut down.
        case stopped
    }

    public var start: Date
    public var end: Date?
    public var outcome: Outcome

    public init(start: Date, end: Date? = nil, outcome: Outcome) {
        self.start = start
        self.end = end
        self.outcome = outcome
    }
}

extension [Job] {
    /// Reads lines like `2026-12-30 23:47:26Z: Running job: build / build`.
    public init(log: String) {
        self.init()
        for line in log.split(whereSeparator: \.isNewline) {
            guard line.count > 22, let date = Self.date(line.prefix(20)) else {
                if line.hasPrefix("Shutting down runner") || line.hasPrefix("Starting Runner") { stopLast() }
                continue
            }
            let message = line.dropFirst(22)
            if message.hasPrefix("Running job:") {
                stopLast()
                append(Job(start: date, outcome: .running))
            } else if message.hasPrefix("Listening for Jobs") {
                stopLast()
            } else if let result = message.range(of: "completed with result: "), last?.outcome == .running {
                self[count - 1].end = date
                self[count - 1].outcome = message[result.upperBound...].hasPrefix("Succeeded") ? .succeeded : .failed
            }
        }
    }

    /// The log doesn't say when a cut-off build ended, so its end is left empty.
    mutating func stopLast() {
        if last?.outcome == .running { self[count - 1].outcome = .stopped }
    }

    /// Time spent building between two moments. Builds that ran side by side only count once.
    public func busyTime(from start: Date, to now: Date) -> TimeInterval {
        var total = 0.0
        var counted = start
        for job in sorted(by: { $0.start < $1.start }) {
            let end = Swift.min(job.end ?? (job.outcome == .running ? now : job.start), now)
            let begin = Swift.max(job.start, counted)
            if end > begin {
                total += end.timeIntervalSince(begin)
                counted = end
            }
        }
        return total
    }

    public func count(from start: Date) -> Int {
        filter { ($0.end ?? .distantFuture) > start && ($0.outcome == .running || $0.end != nil) }.count
    }

    private static func date(_ text: Substring) -> Date? {
        try? Date(text.replacing(" ", with: "T"), strategy: .iso8601)
    }
}
