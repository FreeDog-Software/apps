import Foundation
import Testing

@testable import FactoryKit

private func at(_ text: String) -> Date { try! Date("2026-12-30T\(text)Z", strategy: .iso8601) }

struct JobTests {
    private let log = """
        .path=/usr/bin:/bin
        Starting Runner listener with startup type: service
        √ Connected to GitHub

        2026-12-30 20:00:00Z: Listening for Jobs
        2026-12-30 20:10:00Z: Running job: build / build
        2026-12-30 20:10:05Z: Job build / build completed with result: Failed
        2026-12-30 20:30:00Z: Running job: build / build
        2026-12-30 20:50:00Z: Job build / build completed with result: Succeeded
        """

    @Test func readsFinishedBuilds() {
        #expect([Job](log: log) == [
            Job(start: at("20:10:00"), end: at("20:10:05"), outcome: .failed),
            Job(start: at("20:30:00"), end: at("20:50:00"), outcome: .succeeded),
        ])
    }

    @Test func aBuildWithoutAnEndIsRunning() {
        let jobs = [Job](log: log + "\n2026-12-30 21:00:00Z: Running job: build / build")
        #expect(jobs.last?.outcome == .running)
        #expect(jobs.busyTime(from: at("20:55:00"), to: at("21:07:00")) == 7 * 60)
    }

    @Test(arguments: [
        "Shutting down runner listener", "Starting Runner listener with startup type: service",
        "2026-12-30 23:00:00Z: Listening for Jobs",
    ])
    func aRestartEndsABuildInsteadOfLeavingItRunning(_ line: String) {
        let jobs = [Job](log: "2026-12-30 21:00:00Z: Running job: build / build\n" + line)
        #expect(jobs.map(\.outcome) == [.stopped])
        #expect(jobs.busyTime(from: at("20:00:00"), to: at("23:30:00")) == 0)
    }

    @Test func onlyCountsTimeInsideTheWindow() {
        let jobs = [Job](log: log)
        #expect(jobs.busyTime(from: at("20:40:00"), to: at("21:40:00")) == 10 * 60)
        #expect(jobs.count(from: at("20:40:00")) == 1)
        #expect(jobs.busyTime(from: at("20:51:00"), to: at("21:51:00")) == 0)
        #expect(jobs.count(from: at("20:51:00")) == 0)
    }
}

extension JobTests {
    @Test func buildsSideBySideCountOnce() {
        let jobs = [
            Job(start: at("20:00:00"), end: at("20:20:00"), outcome: .succeeded),
            Job(start: at("20:05:00"), end: at("20:10:00"), outcome: .succeeded),
            Job(start: at("20:15:00"), end: at("20:30:00"), outcome: .failed),
        ]
        #expect(jobs.reversed().busyTime(from: at("19:00:00"), to: at("21:00:00")) == 30 * 60)
    }
}

struct RunnerTests {
    @Test func aCutOffBuildEndsWhenItLastWroteToItsLog() throws {
        let folder = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
        try FileManager.default.createDirectory(at: folder.appending(path: "_diag"), withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let log = folder.appending(path: "stdout.log")
        try "2026-12-30 21:00:00Z: Running job: build / build\n".write(to: log, atomically: true, encoding: .utf8)
        let worker = folder.appending(path: "_diag/Worker_20261230-210001-utc.log")
        try Data().write(to: worker)
        try FileManager.default.setAttributes([.modificationDate: at("21:12:00")], ofItemAtPath: worker.path)

        let runner = Runner(folder: folder, owner: "a", label: "x", log: log)
        #expect(runner.jobs(isOn: true).map(\.outcome) == [.running])
        #expect(runner.jobs(isOn: false) == [Job(start: at("21:00:00"), end: at("21:12:00"), outcome: .stopped)])
    }
}

struct GitHubTests {
    @Test func labelsSayWhatIsHappening() throws {
        func issue(_ number: Int, _ labels: String...) -> String {
            let list = labels.map { #"{"name":"\#($0)"}"# }.joined(separator: ",")
            return #"{"number":\#(number),"title":"T","url":"https://x.y/\#(number)","updatedAt":"2026-12-30T21:0\#(number):00Z","repository":{"name":"app","nameWithOwner":"o/app"},"labels":[\#(list)]}"#
        }
        let status = try GitHubStatus(open: decode("[" + [
            issue(4, "accepted"), issue(3, "accepted", "building"), issue(2, "needs-you"), issue(1, "accepted", "needs-you"),
        ].joined(separator: ",") + "]"))
        #expect(status.issues(.building).map(\.number) == [3])
        #expect(status.issues(.needsYou).map(\.number) == [2])
        // Oldest first, and a stuck issue that was accepted again is back in line.
        #expect(status.issues(.waiting).map(\.number) == [1, 4])
    }

    @Test func readsWhatTheWatchdogWrites() throws {
        let status: WatchdogStatus = try decode(
            #"{"checked":"2026-12-30T21:00:00Z","reachedGitHub":true,"problems":[{"id":"a/b#1","text":"Stuck","url":"https://github.com/a/b/issues/1"}]}"#)
        #expect(status.problems.map(\.id) == ["a/b#1"])
        #expect(status.checked == at("21:00:00"))
    }
}
