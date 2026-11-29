struct ProximityAlert {
    struct Output: Equatable {
        let vibrate: Bool
        let beep: Bool
    }

    private let maximumSampleGap: Double

    private var lastSampleAt: Double?
    private var lastVibrationAt: Double?
    private var farSince: Double?
    private var beepArmed = true

    init(maximumSampleGap: Double = 1.0) {
        self.maximumSampleGap = maximumSampleGap
    }

    mutating func update(_ result: DepthResult, now: Double) -> Output {
        let idle = Output(vibrate: false, beep: false)
        if let lastSampleAt {
            guard now >= lastSampleAt else { return idle }
            if now - lastSampleAt > maximumSampleGap {
                farSince = nil
                lastVibrationAt = nil
            }
        }
        lastSampleAt = now

        guard case let .metric(measurement) = result,
              DepthEstimator.metresRange.contains(measurement.metres) else {
            farSince = nil
            lastVibrationAt = nil
            return idle
        }

        // The latest far reading holds until the next fresh sample changes it.
        if let farSince, now - farSince >= 1.0 {
            beepArmed = true
        }
        if measurement.metres > 0.50 {
            farSince = farSince ?? now
            lastVibrationAt = nil
            return idle
        }

        farSince = nil
        let vibrate = lastVibrationAt.map { now - $0 >= 0.6 } ?? true
        if vibrate { lastVibrationAt = now }
        let beep = beepArmed
        beepArmed = false
        return Output(vibrate: vibrate, beep: beep)
    }
}
