import FactoryKit
import SwiftUI

struct Panel: View {
    var apps: [AppStatus]
    var now: Date
    var gitHubFailed = false
    var problem: String?
    var setOn: (Bool, Runner) -> Void = { _, _ in }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if apps.isEmpty {
                Text("No apps are connected to this Mac.").foregroundStyle(.secondary)
            }
            ForEach(apps) { app in
                AppSection(app: app, now: now, setOn: { setOn($0, app.runner) })
                Divider()
            }
            if gitHubFailed {
                Text("Can't reach GitHub, so names and waiting builds may be out of date.")
                    .foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            if let problem { Text(problem).foregroundStyle(.red) }
            HStack {
                Spacer()
                Button("Quit") { NSApp.terminate(nil) }
            }
        }
        .font(.callout)
        .padding(14)
        .frame(width: 320)
    }
}

private struct AppSection: View {
    var app: AppStatus
    var now: Date
    var setOn: (Bool) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text(app.runner.name).font(.headline)
                Spacer()
                Label(stateName, systemImage: "circle.fill")
                    .labelStyle(StateLabel(color: stateColor))
            }

            if let job = app.currentJob {
                item(app.gitHub?.current?.displayTitle ?? "A build", "Started \(ago(job.start))", app.gitHub?.current?.url)
            }
            if let gitHub = app.gitHub {
                ForEach(gitHub.needsYou, id: \.number) { item("#\($0.number) \($0.title)", "Stuck, needs you", $0.url, .orange) }
                ForEach(gitHub.waiting, id: \.url) { item($0.displayTitle, "Waiting", $0.url) }
                if app.currentJob == nil, let last = gitHub.last {
                    item(
                        last.displayTitle,
                        "\(last.conclusion == "success" ? "Finished" : "Didn't finish") \(ago(last.updatedAt))", last.url)
                }
            }

            Grid(alignment: .leading, horizontalSpacing: 16, verticalSpacing: 4) {
                time("Past hour", 3600)
                time("Past 24 hours", 24 * 3600)
                time("Past 7 days", 7 * 24 * 3600)
            }

            HStack {
                if app.state == .paused {
                    Button("Resume") { setOn(true) }
                } else {
                    Button("Pause") { setOn(false) }
                        .disabled(app.state == .building)
                        .help(app.state == .building ? "You can pause when this build finishes." : "Stops taking new builds.")
                }
                Spacer()
                if let url = URL(string: "https://github.com/\(app.runner.repo)/issues") { Link("Issues", destination: url) }
                if let url = URL(string: "https://github.com/\(app.runner.repo)/actions") { Link("Builds", destination: url) }
            }
        }
    }

    private var stateName: String {
        switch app.state {
        case .building: "Building"
        case .idle: "Idle"
        case .paused: "Paused"
        }
    }

    private var stateColor: Color {
        switch app.state {
        case .building: .green
        case .idle: .secondary
        case .paused: .orange
        }
    }

    @ViewBuilder private func item(_ title: String, _ detail: String, _ url: URL?, _ color: Color = .secondary) -> some View {
        let text = VStack(alignment: .leading, spacing: 1) {
            // Named colors, because a link would tint plain `.primary` and `.secondary` blue.
            Text(title).foregroundStyle(Color.primary).multilineTextAlignment(.leading).lineLimit(2)
            Text(detail).font(.caption).foregroundStyle(color)
        }
        if let url { Link(destination: url) { text }.help("Open on GitHub") } else { text }
    }

    private func time(_ name: String, _ length: TimeInterval) -> some View {
        let start = now.addingTimeInterval(-length)
        let builds = app.jobs.count(from: start)
        let busy = app.jobs.busyTime(from: start, to: now)
        return GridRow {
            Text(name).foregroundStyle(.secondary)
            Text(builds == 0 ? "None" : "\(duration(busy)), \(builds) \(builds == 1 ? "build" : "builds")").monospacedDigit()
        }
    }

    private func duration(_ seconds: TimeInterval) -> String {
        if seconds < 60 { return "Under 1 min" }
        return Duration.seconds(seconds).formatted(.units(allowed: [.hours, .minutes], width: .abbreviated))
    }

    private func ago(_ date: Date) -> String {
        if now.timeIntervalSince(date) < 60 { return "just now" }
        return date.formatted(.relative(presentation: .numeric))
    }
}

private struct StateLabel: LabelStyle {
    var color: Color

    func makeBody(configuration: Configuration) -> some View {
        HStack(spacing: 5) {
            configuration.icon.font(.system(size: 7)).foregroundStyle(color)
            configuration.title
        }
    }
}
