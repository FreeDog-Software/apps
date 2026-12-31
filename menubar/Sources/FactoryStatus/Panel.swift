import FactoryKit
import SwiftUI

struct Panel: View {
    var slots: [Monitor.Slot]
    var gitHub: GitHubStatus
    var problems: [WatchdogStatus.Problem] = []
    var warnings: [String] = []
    var isPaused = false
    var now: Date
    var setPaused: (Bool) -> Void = { _ in }

    private var building: Int { slots.count(where: \.isBuilding) }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if slots.isEmpty {
                Text("This Mac isn't connected to the factory.").foregroundStyle(.secondary)
            } else {
                header
                // Only scrolls when there's too much to fit.
                ViewThatFits(in: .vertical) {
                    sections
                    ScrollView { sections }
                }
                .frame(maxHeight: 460)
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
                if let owner = slots.first?.runner.owner, let url = URL(string: "https://github.com/\(owner)") {
                    Link("Open GitHub", destination: url)
                }
                Spacer()
                Button("Quit") { NSApp.terminate(nil) }
            }
        }
        .font(.callout)
        .padding(14)
        .frame(width: 330)
    }

    private var header: some View {
        HStack {
            Image(systemName: "circle.fill").font(.system(size: 8))
                .foregroundStyle(building > 0 ? .green : isPaused ? .orange : .secondary)
            Text(headline).font(.headline)
            Spacer()
            Button(isPaused ? "Resume" : "Pause") { setPaused(!isPaused) }
                .help(isPaused ? "Starts taking builds again." : "Finishes what's running, then stops taking new builds.")
        }
    }

    private var headline: String {
        let count = "\(building) \(building == 1 ? "build" : "builds")"
        if isPaused { return building > 0 ? "Pausing after \(count)" : "Paused" }
        return building > 0 ? "\(count) running" : "Idle"
    }

    private var sections: some View {
        VStack(alignment: .leading, spacing: 14) {
            if !problems.isEmpty || !gitHub.issues(.needsYou).isEmpty {
                section("Needs you", .orange) {
                    ForEach(problems, id: \.id) { ItemLink(title: $0.text, url: $0.url) }
                    ForEach(gitHub.issues(.needsYou)) { item($0) }
                }
            }
            if !gitHub.issues(.building).isEmpty {
                section("Building") { ForEach(gitHub.issues(.building)) { item($0) } }
            }
            if !gitHub.issues(.waiting).isEmpty {
                section("Waiting") { ForEach(gitHub.issues(.waiting)) { item($0) } }
            }
            if !gitHub.finished.isEmpty {
                section("Finished lately") {
                    ForEach(gitHub.finished) { item($0, detail: ago($0.updatedAt)) }
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func section(_ title: String, _ color: Color = .secondary, @ViewBuilder content: () -> some View) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(title).font(.subheadline.weight(.semibold)).foregroundStyle(color)
            content()
        }
    }

    private func item(_ issue: Issue, detail: String? = nil) -> some View {
        ItemLink(title: issue.title, detail: [issue.app, detail].compactMap(\.self).joined(separator: ", "), url: issue.url)
    }

    private func time(_ name: String, _ length: TimeInterval) -> some View {
        let start = now.addingTimeInterval(-length)
        let jobs = slots.flatMap(\.jobs)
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

    private func ago(_ date: Date) -> String {
        now.timeIntervalSince(date) < 60 ? "just now" : date.formatted(.relative(presentation: .numeric))
    }
}

private struct ItemLink: View {
    var title: String
    var detail: String?
    var url: URL

    var body: some View {
        Link(destination: url) {
            VStack(alignment: .leading, spacing: 1) {
                // Named colors, because a link would tint plain `.primary` and `.secondary` blue.
                Text(title).foregroundStyle(Color.primary).multilineTextAlignment(.leading).lineLimit(2)
                if let detail { Text(detail).font(.caption).foregroundStyle(Color.secondary) }
            }
        }
        .help("Open on GitHub")
    }
}
