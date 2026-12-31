import AppKit
import SwiftUI

@main
@MainActor
final class FactoryStatusApp: NSObject, NSApplicationDelegate, NSPopoverDelegate {
    let monitor = Monitor()
    let popover = NSPopover()
    private(set) var item: NSStatusItem?
    private var closedAt = Date.distantPast

    static func main() {
        let delegate = FactoryStatusApp()
        NSApplication.shared.delegate = delegate
        withExtendedLifetime(delegate) { NSApplication.shared.run() }
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        item.button?.target = self
        item.button?.action = #selector(toggle)
        self.item = item

        let content = NSHostingController(rootView: LivePanel(monitor: monitor))
        content.sizingOptions = .preferredContentSize
        popover.contentViewController = content
        popover.behavior = .transient
        popover.delegate = self
        updateIcon()
        monitor.notifier.start()
    }

    @objc private func toggle() {
        guard let button = item?.button else { return }
        if popover.isShown { return popover.performClose(nil) }
        // Pressing the icon while the panel is open can close it before this runs. Don't open it straight back up.
        if Date.now.timeIntervalSince(closedAt) < 0.3 { return }
        monitor.askGitHub()
        NSApp.activate()
        popover.show(relativeTo: button.bounds, of: button, preferredEdge: .minY)
        popover.contentViewController?.view.window?.makeKey()
    }

    func popoverDidClose(_ notification: Notification) { closedAt = .now }

    /// Draws the icon, and again each time what it depends on changes.
    private func updateIcon() {
        withObservationTracking {
            let image = NSImage(systemSymbolName: monitor.symbol, accessibilityDescription: monitor.summary)
            image?.isTemplate = true
            item?.button?.image = image
            item?.button?.toolTip = monitor.summary
        } onChange: {
            Task { @MainActor in self.updateIcon() }
        }
    }
}

private struct LivePanel: View {
    var monitor: Monitor

    var body: some View {
        Panel(
            slots: monitor.slots, gitHub: monitor.gitHub, problems: monitor.problems, warnings: warnings,
            isPaused: monitor.isPaused, now: monitor.now, setPaused: monitor.setPaused)
    }

    private var warnings: [String] {
        var all: [String] = []
        if monitor.pauseFailed { all.append("Couldn't \(monitor.isPaused ? "pause" : "resume") every runner on this Mac.") }
        if monitor.gitHubFailed { all.append("Can't reach GitHub, so this list may be out of date.") }
        if monitor.watchdogStopped { all.append("The watchdog isn't running, so stuck builds won't be noticed.") }
        if !monitor.notifier.isAllowed { all.append("Notifications are off. Turn them on in System Settings to hear about stuck builds.") }
        return all
    }
}
