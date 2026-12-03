import Foundation

/// One press of the button: what happened and exactly when.
struct Punch: Codable, Identifiable, Equatable {
    enum Kind: String, Codable, CaseIterable {
        case timeIn = "in"
        case breakOut = "break_out"
        case breakIn = "break_in"
        case timeOut = "out"

        var title: String {
            switch self {
            case .timeIn:   return "Time in"
            case .breakOut: return "Break out"
            case .breakIn:  return "Break in"
            case .timeOut:  return "Time out"
            }
        }

        var short: String {
            switch self {
            case .timeIn:   return "IN"
            case .breakOut: return "OUT"
            case .breakIn:  return "IN"
            case .timeOut:  return "OUT"
            }
        }

        /// Where this punch lands on the DTR: A.M. arrival, A.M. departure, P.M. arrival or
        /// P.M. departure.
        var dtrColumn: String {
            switch self {
            case .timeIn:   return "amArrival"
            case .breakOut: return "amDeparture"
            case .breakIn:  return "pmArrival"
            case .timeOut:  return "pmDeparture"
            }
        }
    }

    var id = UUID()
    var kind: Kind
    var at: Date
    var uploaded: Bool = false

    /// "08:11" — the format the DTR grid expects.
    var clock: String {
        let f = DateFormatter()
        f.dateFormat = "HH:mm"
        f.locale = Locale(identifier: "en_US_POSIX")
        return f.string(from: at)
    }

    var day: String {
        let f = DateFormatter()
        f.dateFormat = "yyyy-MM-dd"
        f.locale = Locale(identifier: "en_US_POSIX")
        return f.string(from: at)
    }
}
