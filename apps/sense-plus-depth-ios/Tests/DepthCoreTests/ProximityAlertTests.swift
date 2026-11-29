import XCTest
@testable import DepthCore

final class ProximityAlertTests: XCTestCase {
    func testThresholdUsesRawDistanceAndIncludesExactlyHalfAMetre() {
        var alert = ProximityAlert()
        let aboveThreshold = measurement(0.51)
        XCTAssertEqual(RoundedDistance(aboveThreshold)?.number, "0.5")

        assertAlert(alert.update(aboveThreshold, now: 0), vibrate: false, beep: false)
        assertAlert(alert.update(measurement(0.50), now: 0.125), vibrate: true, beep: true)
    }

    func testBoundaryJitterRestartsVibrationWithoutAnotherBeep() {
        var alert = ProximityAlert()
        let near = measurement(0.49)

        assertAlert(alert.update(near, now: 0), vibrate: true, beep: true)
        assertAlert(alert.update(measurement(0.51), now: 0.125), vibrate: false, beep: false)
        assertAlert(alert.update(near, now: 0.25), vibrate: true, beep: false)
        assertAlert(alert.update(near, now: 0.5), vibrate: false, beep: false)
        assertAlert(alert.update(near, now: 0.875), vibrate: true, beep: false)
    }

    func testAFullSecondOfValidFarReadingsRearmsBeep() {
        var alert = ProximityAlert()
        let near = measurement(0.49)
        let far = measurement(0.51)

        assertAlert(alert.update(near, now: 0), vibrate: true, beep: true)
        for timestamp in [0.25, 0.5, 0.75, 1.0, 1.25] {
            assertAlert(alert.update(far, now: timestamp), vibrate: false, beep: false)
        }
        assertAlert(alert.update(near, now: 1.375), vibrate: true, beep: true)
        assertAlert(alert.update(near, now: 1.5), vibrate: false, beep: false)
    }

    func testUnavailableAndInvalidReadingsInterruptFarTimerAndStopVibration() {
        var alert = ProximityAlert()
        let near = measurement(0.49)
        let far = measurement(0.51)
        let unavailable = DepthResult.unavailable("거리 데이터 대기 중")

        assertAlert(alert.update(near, now: 0), vibrate: true, beep: true)
        assertAlert(alert.update(unavailable, now: 0.125), vibrate: false, beep: false)
        assertAlert(alert.update(near, now: 0.25), vibrate: true, beep: false)
        assertAlert(alert.update(far, now: 0.375), vibrate: false, beep: false)
        assertAlert(alert.update(far, now: 0.625), vibrate: false, beep: false)
        assertAlert(alert.update(measurement(.nan), now: 0.875), vibrate: false, beep: false)
        assertAlert(alert.update(far, now: 1.125), vibrate: false, beep: false)
        assertAlert(alert.update(near, now: 1.5), vibrate: true, beep: false)
    }

    func testStaleGapCannotCountTowardFarTime() {
        var alert = ProximityAlert()
        let near = measurement(0.49)

        assertAlert(alert.update(near, now: 0), vibrate: true, beep: true)
        assertAlert(alert.update(measurement(0.51), now: 0.25), vibrate: false, beep: false)
        assertAlert(alert.update(near, now: 1.5), vibrate: true, beep: false)
    }

    private func measurement(_ metres: Float) -> DepthResult {
        .metric(DepthMeasurement(source: .lidar, metres: metres, sampleCount: 25))
    }

    private func assertAlert(
        _ output: ProximityAlert.Output, vibrate: Bool, beep: Bool,
        file: StaticString = #filePath, line: UInt = #line
    ) {
        XCTAssertEqual(output.vibrate, vibrate, file: file, line: line)
        XCTAssertEqual(output.beep, beep, file: file, line: line)
    }
}
