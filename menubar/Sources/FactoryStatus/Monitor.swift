import FactoryKit
import SwiftUI

struct AppStatus: Identifiable, Sendable {
    enum State { case building, idle, paused }

    var runner: Runner
    var isOn: Bool
    var jobs: [Job]
    var gitHub: GitHubStatus?

    var id: String { runner.id }
    var currentJob: Job? { jobs.last.flatMap { $0.outcome == .running ? $0 : nil } }
    var state: State { !isOn ? .paused : currentJob != nil ? .building : .idle }
}

@MainActor
@Observable
final class Monitor {
    private(set) var apps: [AppStatus] = []
    private(set) var gitHubFailed = false
    private(set) var now = Date.now
    private(set) var problem: String?
    @ObservationIgnored private var lastAsked = Date.distantPast
    @ObservationIgnored private var asking = false

    init() {
        Task {
            while true {
                await refresh()
                try? await Task.sleep(for: .seconds(3))
            }
        }
    }

    var symbol: String {
        if apps.contains(where: { $0.state == .building }) { return "hammer.fill" }
        if apps.contains(where: { $0.gitHub?.needsYou.isEmpty == false }) { return "exclamationmark.bubble" }
        if !apps.isEmpty, apps.allSatisfy({ $0.state == .paused }) { return "pause.circle" }
        return "hammer"
    }

    var summary: String {
        if apps.contains(where: { $0.state == .building }) { return "Factory: building" }
        if apps.contains(where: { $0.gitHub?.needsYou.isEmpty == false }) { return "Factory: needs you" }
        if !apps.isEmpty, apps.allSatisfy({ $0.state == .paused }) { return "Factory: paused" }
        return "Factory: idle"
    }

    func refresh() async {
        let known = Dictionary(uniqueKeysWithValues: apps.map { ($0.id, $0.gitHub) })
        let states = apps.map(\.state)
        apps = await Task.detached {
            Runner.all().map { runner in
                let isOn = runner.isOn()
                return AppStatus(
                    runner: runner, isOn: isOn, jobs: runner.jobs(isOn: isOn), gitHub: known[runner.id] ?? nil)
            }
        }.value
        now = .now
        // This Mac is checked every few seconds. GitHub is only asked once a minute, or when something here changes.
        if now.timeIntervalSince(lastAsked) > 60 || states != apps.map(\.state) { askGitHub() }
    }

    func askGitHub() {
        guard !asking else { return }
        asking = true
        lastAsked = .now
        let repos = apps.map(\.runner.repo)
        Task {
            let answers = await Task.detached { repos.map { ($0, try? GitHubStatus.fetch(repo: $0)) } }.value
            for (repo, answer) in answers {
                if let answer, let i = apps.firstIndex(where: { $0.id == repo }) { apps[i].gitHub = answer }
            }
            gitHubFailed = answers.contains { $0.1 == nil }
            asking = false
        }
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
