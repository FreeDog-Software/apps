import XCTest

@MainActor
final class MainFlows: XCTestCase {
    private var app: XCUIApplication!

    override func setUp() async throws { continueAfterFailure = false }

    private func launch() {
        app = XCUIApplication()
        app.launch()
    }

    /// Saved by `scripts/verify` as `build/screenshots/<name>.png`. Start names with a number: `1-home`.
    private func shot(_ name: String) {
        let attachment = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        attachment.name = name
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    func testOpens() {
        launch()
        XCTAssertTrue(app.staticTexts["Nothing here yet"].waitForExistence(timeout: 10))
        shot("1-home")
    }
}
