import Foundation

// Pure event detection. Python scheduler remains authoritative for eligibility/quota.
struct EventRules {
    var lastDay: String?
    var lastInterval = Date.distantPast.timeIntervalSince1970
    var lastLid: Bool?
    var wasReady = false
    var wasPaused = false

    mutating func observe(now: TimeInterval, day: String, minute: Int, start: Int,
                          interval: TimeInterval, lid: Bool?, ready: Bool, paused: Bool) -> [String] {
        var events: [String] = []
        if lid == true && lastLid == false { events.append("lid-open") }
        lastLid = lid
        if ready && !wasReady { events.append("reviewed") }; wasReady = ready
        if !paused && wasPaused { events.append("resume") }; wasPaused = paused
        if minute >= start && lastDay != day { lastDay = day; events.append("calendar") }
        if now - lastInterval >= interval { events.append("interval") }
        return events
    }
    mutating func launched(at now: TimeInterval) { lastInterval = now }
}
