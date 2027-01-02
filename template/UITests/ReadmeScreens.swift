import XCTest

/// Takes the README's pictures. `AGENTS.md` says what they should show.
@MainActor
final class ReadmeScreens: XCTestCase {
    private var app: XCUIApplication!
    private var look = ""

    override func setUp() async throws { continueAfterFailure = false }
    override func tearDown() async throws { XCUIDevice.shared.appearance = .light }

    func testLight() {
        XCUIDevice.shared.appearance = .light
        look = "light"
        takePictures()
    }

    func testDark() {
        XCUIDevice.shared.appearance = .dark
        look = "dark"
        takePictures()
    }

    private func takePictures() {
        app = XCUIApplication()
        app.launch()
        XCTAssertTrue(app.staticTexts["Nothing here yet"].waitForExistence(timeout: 10))
        shot("1-home")
    }

    /// Start names with a number. That's the order in the README.
    private func shot(_ name: String) {
        Thread.sleep(forTimeInterval: 1.5)  // Let animations settle.
        let attachment = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        attachment.name = "readme-\(name)-\(look)"
        attachment.lifetime = .keepAlways
        add(attachment)
    }
}
