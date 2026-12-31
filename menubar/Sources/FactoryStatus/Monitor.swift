import FactoryKit
import SwiftUI

@MainActor
@Observable
final class Monitor {
    private(set) var slots: [Slot] = []
    private(set) var gitHub = GitHubStatus()
    private(set) var problems: [WatchdogStatus.Problem] = []
    private(set) var now = Date.now
    /// Paused, or pausing as soon as the current builds are done.
    private(set) var isPaused = UserDefaults.standard.bool(forKey: "paused")
    private(set) var watchdogStopped = false
    private(set) var gitHubFailed = false
    private(set) var pauseFailed = false
    @ObservationIgnored let notifier = Notifier()
    @ObservationIgnored private var asking = false
    @ObservationIgnored private var heardFromGitHub = false
    @ObservationIgnored private var lastAsked = Date.distantPast

    /// One runner, so one build at a time.
    struct Slot: Sendable {
        var runner: Runner
        var isOn: Bool
        var jobs: [Job]
        var isBuilding: Bool { jobs.last?.outcome == .running }
    }

    init() {
        Task {
            while true {
                await refresh()
                try? await Task.sleep(for: .seconds(3))
            }
        }
    }

    private enum Mood { case needsYou, building, paused, idle }

    private var mood: Mood {
        if !problems.isEmpty || !gitHub.issues(.needsYou).isEmpty { return .needsYou }
        if slots.contains(where: \.isBuilding) { return .building }
        return isPaused ? .paused : .idle
    }

    var symbol: String {
        switch mood {
        case .needsYou: "exclamationmark.bubble"
        case .building: "hammer.fill"
        case .paused: "pause.circle"
        case .idle: "hammer"
        }
    }

    var summary: String {
        switch mood {
        case .needsYou: "Factory: needs you"
        case .building: "Factory: building"
        case .paused: "Factory: paused"
        case .idle: "Factory: idle"
        }
    }

    /// Looks at this Mac only, so it's cheap enough to do every few seconds.
    func refresh() async {
        let wasBuilding = slots.filter(\.isBuilding).count
        let (found, watchdog) = await Task.detached {
            (Runner.all().map { runner in
                let isOn = runner.isOn()
                return Slot(runner: runner, isOn: isOn, jobs: runner.jobs(isOn: isOn))
            }, WatchdogStatus.load())
        }.value
        slots = found
        problems = watchdog?.problems ?? []
        now = .now
        watchdogStopped = !slots.isEmpty && now.timeIntervalSince(watchdog?.checked ?? .distantPast) > 20 * 60
        await applyPause()
        // GitHub is asked once a minute, or when a build starts or ends here.
        if now.timeIntervalSince(lastAsked) > 60 || wasBuilding != slots.filter(\.isBuilding).count { askGitHub() }
        announce()
    }

    func askGitHub() {
        let owners = Set(slots.map(\.runner.owner))
        guard !asking, !owners.isEmpty else { return }
        asking = true
        lastAsked = .now
        Task {
            let answers = await Task.detached { owners.map { try? GitHubStatus.fetch(owner: $0) } }.value
            gitHubFailed = answers.contains(nil)
            if !gitHubFailed {
                let known = answers.compactMap(\.self)
                gitHub = GitHubStatus(open: known.flatMap(\.open), finished: known.flatMap(\.finished))
                heardFromGitHub = true
            }
            asking = false
        }
    }

    private func announce() {
        // Until GitHub has answered once, an empty list means "don't know", not "all clear".
        guard heardFromGitHub else { return }
        notifier.update(
            gitHub.issues(.needsYou).map {
                Notifier.Alert(id: $0.url.absoluteString, title: "\($0.app) needs you", text: $0.title, url: $0.url)
            } + problems.map { Notifier.Alert(id: "watchdog " + $0.id, title: "A build is stuck", text: $0.text, url: $0.url) })
    }

    func setPaused(_ paused: Bool) {
        isPaused = paused
        UserDefaults.standard.set(paused, forKey: "paused")
        Task { await refresh() }
    }

    /// Turns free runners off, or everything back on. A runner that's building is left to finish first.
    private func applyPause() async {
        let wanted = !isPaused
        let change = slots.filter { $0.isOn != wanted && !$0.isBuilding }.map(\.runner)
        guard !change.isEmpty else { return }
        pauseFailed = await Task.detached {
            change.map { (try? $0.setOn(wanted)) != nil }.contains(false)
        }.value
    }
}
