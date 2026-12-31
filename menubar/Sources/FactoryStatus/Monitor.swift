import FactoryKit
import SwiftUI

struct AppStatus: Identifiable, Sendable {
    enum State { case building, idle, paused }

    var runner: Runner
    var isOn: Bool
    var jobs: [Job]
    var runs: [Run] = []
    var stuck: [StuckIssue] = []

    var id: String { runner.id }
    var currentJob: Job? { jobs.last.flatMap { $0.outcome == .running ? $0 : nil } }
    var state: State { !isOn ? .paused : currentJob != nil ? .building : .idle }
}

@MainActor
@Observable
final class Monitor {
    private(set) var apps: [AppStatus] = []
    private(set) var problems: [WatchdogStatus.Problem] = []
    private(set) var watchdogStopped = false
    private(set) var gitHubFailed = false
    private(set) var now = Date.now
    private(set) var problem: String?
    @ObservationIgnored let notifier = Notifier()
    @ObservationIgnored private var asking = false
    @ObservationIgnored private var askedForStuck = Date.distantPast
    @ObservationIgnored private var askedForRuns: [String: Date] = [:]

    init() {
        Task {
            while true {
                await refresh()
                try? await Task.sleep(for: .seconds(3))
            }
        }
    }

    private enum Mood { case building, needsYou, paused, idle }

    private var mood: Mood {
        if !problems.isEmpty || apps.contains(where: { !$0.stuck.isEmpty }) { return .needsYou }
        if apps.contains(where: { $0.state == .building }) { return .building }
        if !apps.isEmpty, apps.allSatisfy({ $0.state == .paused }) { return .paused }
        return .idle
    }

    var symbol: String {
        switch mood {
        case .building: "hammer.fill"
        case .needsYou: "exclamationmark.bubble"
        case .paused: "pause.circle"
        case .idle: "hammer"
        }
    }

    var summary: String {
        switch mood {
        case .building: "Factory: building"
        case .needsYou: "Factory: needs you"
        case .paused: "Factory: paused"
        case .idle: "Factory: idle"
        }
    }

    /// Looks at this Mac only, so it's cheap enough to do every few seconds.
    func refresh() async {
        let known = Dictionary(uniqueKeysWithValues: apps.map { ($0.id, $0) })
        let (found, watchdog) = await Task.detached {
            (Runner.all().map { runner in
                let isOn = runner.isOn()
                return AppStatus(
                    runner: runner, isOn: isOn, jobs: runner.jobs(isOn: isOn), runs: known[runner.id]?.runs ?? [],
                    stuck: known[runner.id]?.stuck ?? [])
            }, WatchdogStatus.load())
        }.value
        for app in found where app.state != known[app.id]?.state { askedForRuns[app.id] = nil }
        apps = found
        problems = watchdog?.problems ?? []
        now = .now
        watchdogStopped = !apps.isEmpty && now.timeIntervalSince(watchdog?.checked ?? .distantPast) > 20 * 60
        askGitHub()
        announce()
    }

    /// Asks about busy apps every minute and quiet ones every ten, to stay well within GitHub's limits with many apps.
    func askGitHub(everything: Bool = false) {
        guard !asking else { return }
        let due = apps.filter { app in
            let quiet = app.state != .building && app.runs.waiting.isEmpty
            return everything || Date.now.timeIntervalSince(askedForRuns[app.id] ?? .distantPast) > (quiet ? 600 : 60)
        }.map(\.id)
        let owners = everything || Date.now.timeIntervalSince(askedForStuck) > 60
            ? Set(apps.compactMap { $0.id.split(separator: "/").first.map(String.init) }) : []
        guard !due.isEmpty || !owners.isEmpty else { return }

        asking = true
        for id in due { askedForRuns[id] = .now }
        if !owners.isEmpty { askedForStuck = .now }
        Task {
            let (runs, stuck) = await Task.detached {
                (due.map { ($0, try? Run.all(in: $0)) }, owners.map { try? StuckIssue.all(ownedBy: $0) })
            }.value
            for (repo, answer) in runs {
                if let answer, let i = apps.firstIndex(where: { $0.id == repo }) { apps[i].runs = answer }
            }
            if !stuck.isEmpty, !stuck.contains(nil) {
                let all = stuck.compactMap(\.self).flatMap(\.self)
                for i in apps.indices { apps[i].stuck = all.filter { $0.repository.nameWithOwner == apps[i].id } }
            }
            gitHubFailed = runs.contains { $0.1 == nil } || stuck.contains(nil)
            asking = false
        }
    }

    private func announce() {
        // Until GitHub has answered once, an empty list means "don't know", not "all clear".
        guard askedForStuck != .distantPast, !asking, !gitHubFailed else { return }
        notifier.update(
            apps.flatMap { app in
                app.stuck.map {
                    Notifier.Alert(id: $0.url.absoluteString, title: "\(app.runner.name) needs you", text: $0.title, url: $0.url)
                }
            } + problems.map { Notifier.Alert(id: "watchdog " + $0.id, title: "A build is stuck", text: $0.text, url: $0.url) })
    }

    func setOn(_ on: Bool, _ runner: Runner) {
        Task {
            problem = await Task.detached {
                do { try runner.setOn(on); return nil } catch { return "Couldn't \(on ? "resume" : "pause") \(runner.name)." }
            }.value
            await refresh()
        }
    }
}
