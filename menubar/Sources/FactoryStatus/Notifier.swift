import AppKit
import UserNotifications

/// Shows a Mac notification the first time something needs the owner. Clicking it opens the issue.
@MainActor
final class Notifier: NSObject, UNUserNotificationCenterDelegate {
    struct Alert {
        var id: String
        var title: String
        var text: String
        var url: URL
    }

    private(set) var isAllowed = true

    func start() {
        let center = UNUserNotificationCenter.current()
        center.delegate = self
        Task { isAllowed = (try? await center.requestAuthorization(options: [.alert, .sound])) ?? false }
    }

    /// Give it everything that's wrong right now. Something that goes away and comes back is announced again.
    func update(_ alerts: [Alert]) {
        let announced = Set(UserDefaults.standard.stringArray(forKey: "announced") ?? [])
        for alert in alerts where !announced.contains(alert.id) {
            let content = UNMutableNotificationContent()
            content.title = alert.title
            content.body = alert.text
            content.sound = .default
            content.userInfo = ["url": alert.url.absoluteString]
            UNUserNotificationCenter.current().add(
                UNNotificationRequest(identifier: alert.id, content: content, trigger: nil))
        }
        UserDefaults.standard.set(alerts.map(\.id), forKey: "announced")
    }

    nonisolated func userNotificationCenter(
        _ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse
    ) async {
        guard let text = response.notification.request.content.userInfo["url"] as? String, let url = URL(string: text)
        else { return }
        await MainActor.run { _ = NSWorkspace.shared.open(url) }
    }

    nonisolated func userNotificationCenter(
        _ center: UNUserNotificationCenter, willPresent notification: UNNotification
    ) async -> UNNotificationPresentationOptions { [.banner, .sound, .list] }
}
