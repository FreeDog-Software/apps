import FactoryKit
import SwiftUI

struct Panel: View {
    var apps: [AppStatus]
    var problems: [WatchdogStatus.Problem] = []
    var warnings: [String] = []
    var now: Date
    var setOn: (Bool, Runner) -> Void = { _, _ in }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if apps.isEmpty { Text("No apps are connected to this Mac.").foregroundStyle(.secondary) }
            ForEach(problems, id: \.id) { ItemLink(title: $0.text, detail: "Stuck", url: $0.url, color: .orange) }
            // Only scrolls when there are too many apps to fit.
            ViewThatFits(in: .vertical) {
                list
                ScrollView { list }
            }
            .frame(maxHeight: 520)
            if !apps.isEmpty {
                Divider()
                Grid(alignment: .leading, horizontalSpacing: 16, verticalSpacing: 4) {
                    time("Past hour", 3600)
                    time("Past 24 hours", 24 * 3600)
                    time("Past 7 days", 7 * 24 * 3600)
                }
            }
            ForEach(warnings, id: \.self) {
                Text($0).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            HStack {
                Spacer()
                Button("Quit") { NSApp.terminate(nil) }
            }
        }
        .font(.callout)
        .padding(14)
        .frame(width: 330)
    }

    private var list: some View {
        VStack(alignment: .leading, spacing: 12) {
            ForEach(sorted) { app in AppRow(app: app, now: now, setOn: { setOn($0, app.runner) }) }
        }
    }

    /// Whatever needs attention first, then what's building, then the rest by name.
    private var sorted: [AppStatus] {
        func rank(_ app: AppStatus) -> Int { !app.stuck.isEmpty ? 0 : app.state == .building ? 1 : app.runs.waiting.isEmpty ? 3 : 2 }
        return apps.sorted { (rank($0), $0.runner.name) < (rank($1), $1.runner.name) }
    }

    private func time(_ name: String, _ length: TimeInterval) -> some View {
        let start = now.addingTimeInterval(-length)
        let jobs = apps.flatMap(\.jobs)
        let builds = jobs.count(from: start)
        let busy = jobs.busyTime(from: start, to: now)
        return GridRow {
            Text(name).foregroundStyle(.secondary)
            Text(builds == 0 ? "None" : "\(duration(busy)), \(builds) \(builds == 1 ? "build" : "builds")").monospacedDigit()
        }
    }

    private func duration(_ seconds: TimeInterval) -> String {
        if seconds < 60 { return "Under 1 min" }
        return Duration.seconds(seconds).formatted(.units(allowed: [.hours, .minutes], width: .abbreviated))
    }
}

private struct AppRow: View {
    var app: AppStatus
    var now: Date
    var setOn: (Bool) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 5) {
                Text(app.runner.name).font(.headline).lineLimit(1)
                Spacer()
                Image(systemName: "circle.fill").font(.system(size: 7)).foregroundStyle(stateColor)
                Text(stateName)
                menu
            }
            ForEach(app.stuck, id: \.number) {
                ItemLink(title: "#\($0.number) \($0.title)", detail: "Stuck, needs you", url: $0.url, color: .orange)
            }
            if let job = app.currentJob {
                let run = app.runs.current
                let again = (run?.attempt ?? 1) > 1 ? ", try \(run?.attempt ?? 1) of 3" : ""
                ItemLink(title: run?.displayTitle ?? "A build", detail: "Started \(ago(job.start))\(again)", url: run?.url)
            }
            ForEach(app.runs.waiting, id: \.url) { ItemLink(title: $0.displayTitle, detail: "Waiting", url: $0.url) }
            if app.currentJob == nil, app.stuck.isEmpty, app.runs.waiting.isEmpty, let last = app.runs.lastFinished {
                let ending = last.conclusion == "success" ? "Finished" : "Didn't finish"
                ItemLink(title: last.displayTitle, detail: "\(ending) \(ago(last.updatedAt))", url: last.url)
            }
        }
    }

    private var menu: some View {
        Menu {
            if app.state == .paused {
                Button("Resume") { setOn(true) }
            } else {
                Button("Pause") { setOn(false) }.disabled(app.state == .building)
            }
            Divider()
            if let url = URL(string: "https://github.com/\(app.runner.repo)/issues") { Link("Issues", destination: url) }
            if let url = URL(string: "https://github.com/\(app.runner.repo)/actions") { Link("Builds", destination: url) }
        } label: {
            Image(systemName: "ellipsis.circle")
        }
        .menuStyle(.borderlessButton)
        .menuIndicator(.hidden)
        .fixedSize()
        .accessibilityLabel("Options for \(app.runner.name)")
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

    private func ago(_ date: Date) -> String {
        if now.timeIntervalSince(date) < 60 { return "just now" }
        return date.formatted(.relative(presentation: .numeric))
    }
}

private struct ItemLink: View {
    var title: String
    var detail: String
    var url: URL?
    var color: Color = .secondary

    var body: some View {
        // Named colors, because a link would tint plain `.primary` and `.secondary` blue.
        let text = VStack(alignment: .leading, spacing: 1) {
            Text(title).foregroundStyle(Color.primary).multilineTextAlignment(.leading).lineLimit(2)
            Text(detail).font(.caption).foregroundStyle(color)
        }
        if let url { Link(destination: url) { text }.help("Open on GitHub") } else { text }
    }
}
