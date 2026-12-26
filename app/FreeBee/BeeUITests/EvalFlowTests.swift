import XCTest

/// Rates a conversation the demo has already recorded and processed. Skipped where there isn't one.
final class EvalFlowTests: XCTestCase {
    private var app: XCUIApplication!

    override func setUp() {
        continueAfterFailure = false
        app = XCUIApplication()
        app.launchArguments = ["-demo", "YES"]
        app.launch()
    }

    func testRateMarkTVAndShare() throws {
        XCTAssertTrue(app.tabBars.buttons["Conversations"].waitForExistence(timeout: 10))
        app.tabBars.buttons["Conversations"].tap()
        let row = app.cells.containing(NSPredicate(format: "label CONTAINS 'of speech'")).firstMatch
        guard row.waitForExistence(timeout: 5) else { throw XCTSkip("The demo hasn't processed a conversation yet.") }
        row.tap()

        // Mark the first voice as TV: that rates it wrong, with the reason, and rewrites the notes.
        let chip = app.buttons.matching(NSPredicate(format: "label MATCHES '[^,]+, [0-9]+:[0-9][0-9]'")).firstMatch
        scroll(to: chip)
        XCTAssertTrue(chip.waitForExistence(timeout: 5))
        chip.tap()
        let tv = app.buttons["This Is TV or Media"]
        XCTAssertTrue(tv.waitForExistence(timeout: 5))
        tv.tap()
        XCTAssertTrue(app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'TV or Media'")).firstMatch.waitForExistence(timeout: 10))

        let reason = app.buttons["Bad summary"]
        scroll(to: reason)
        XCTAssertTrue(app.buttons["Wrong"].isSelected)
        XCTAssertTrue(reason.waitForExistence(timeout: 5))
        attach("1-rated")

        let share = app.switches["Share as an Example"]
        scroll(to: share)
        if share.exists {
            share.switches.firstMatch.tap()
            XCTAssertTrue(app.alerts["Share what was said?"].waitForExistence(timeout: 5))
            attach("2-share")
            app.alerts.buttons["Share"].tap()
            XCTAssertEqual(share.value as? String, "1")
        }
        sleep(5)
    }

    /// Short drags along the left margin, stopping clear of the tab bar.
    private func scroll(to element: XCUIElement) {
        for _ in 0..<12 {
            if element.exists, element.isHittable, element.frame.maxY < app.frame.height * 0.85 { return }
            app.coordinate(withNormalizedOffset: CGVector(dx: 0.03, dy: 0.7))
                .press(forDuration: 0.05, thenDragTo: app.coordinate(withNormalizedOffset: CGVector(dx: 0.03, dy: 0.45)))
        }
    }

    private func attach(_ name: String) {
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = name
        shot.lifetime = .keepAlways
        add(shot)
    }
}
