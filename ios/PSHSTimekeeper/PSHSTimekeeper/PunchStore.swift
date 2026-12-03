import Foundation
import Network
import SwiftUI

/// Keeps every punch on the phone, and quietly uploads whatever is still pending
/// whenever the phone has a connection.
@MainActor
final class PunchStore: ObservableObject {
    @Published private(set) var punches: [Punch] = []
    @Published private(set) var lastUpload: String = ""
    @Published private(set) var uploading = false
    @Published var settings = Settings.load() {
        didSet { settings.save() }
    }

    private let file: URL
    private let monitor = NWPathMonitor()
    private var online = true

    init() {
        let base = FileManager.default.urls(for: .applicationSupportDirectory,
                                            in: .userDomainMask)[0]
        try? FileManager.default.createDirectory(at: base, withIntermediateDirectories: true)
        file = base.appendingPathComponent("punches.json")
        punches = Self.read(file)
        lastUpload = settings.lastUpload

        monitor.pathUpdateHandler = { [weak self] path in
            Task { @MainActor in
                guard let self else { return }
                let wasOffline = !self.online
                self.online = path.status == .satisfied
                if self.online && wasOffline { self.syncNow() }
            }
        }
        monitor.start(queue: DispatchQueue(label: "connectivity"))
    }

    // MARK: - pressing

    func punch(_ kind: Punch.Kind) {
        let entry = Punch(kind: kind, at: Date())
        punches.append(entry)
        write()
        syncNow()
    }

    /// Undo is only offered while the punch has not been uploaded yet.
    func undo(_ entry: Punch) {
        guard Self.mayReplace(entry) else { return }
        punches.removeAll { $0.id == entry.id }
        write()
    }

    /// The punch of this kind already recorded today, if any — the button uses it to
    /// warn before a second press overwrites the first.
    func todayExisting(_ kind: Punch.Kind) -> Punch? {
        let today = Punch(kind: kind, at: Date()).day
        return punches.last { $0.kind == kind && $0.day == today }
    }

    /// Once a punch is safely in Google Drive it is part of the record: it can no longer
    /// be replaced or removed.
    static func mayReplace(_ punch: Punch?) -> Bool {
        guard let punch else { return true }
        return !punch.uploaded
    }

    /// Replaces today's punch of that kind with a fresh one (the user confirmed).
    /// Refused when the earlier punch has already been uploaded.
    func replace(_ kind: Punch.Kind) {
        guard Self.mayReplace(todayExisting(kind)) else { return }
        let today = Punch(kind: kind, at: Date()).day
        punches.removeAll { $0.kind == kind && $0.day == today }
        punch(kind)
    }

    /// The most recent punch still waiting to go up.
    var pending: [Punch] { punches.filter { !$0.uploaded } }
    var today: [Punch] { punches.filter { $0.day == Punch(kind: .timeIn, at: Date()).day } }

    func startSync() {
        syncNow()
    }

    // MARK: - uploading

    func syncNow() {
        guard online, !pending.isEmpty,
              let url = URL(string: settings.uploadURL), !settings.uploadURL.isEmpty,
              !uploading else { return }
        uploading = true
        let batch = pending
        Task {
            do {
                try await Uploader.send(batch, employee: settings.employee,
                                        to: url, key: settings.key)
                for entry in batch {
                    if let i = punches.firstIndex(where: { $0.id == entry.id }) {
                        punches[i].uploaded = true
                    }
                }
                write()
                settings.lastUpload = Self.stamp()
                lastUpload = settings.lastUpload
            } catch {
                settings.lastError = error.localizedDescription
            }
            uploading = false
        }
    }

    // MARK: - storage

    private func write() {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        encoder.dateEncodingStrategy = .iso8601
        if let data = try? encoder.encode(punches) {
            try? data.write(to: file, options: .atomic)
        }
    }

    private static func read(_ url: URL) -> [Punch] {
        guard let data = try? Data(contentsOf: url) else { return [] }
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        return (try? decoder.decode([Punch].self, from: data)) ?? []
    }

    /// What we hand to PSHS Form Studio: one line per day, columns named after the
    /// DTR cells (amArrival, amDeparture, pmArrival, pmDeparture).
    struct Export: Encodable {
        let source: String
        let employee: String
        let days: [[String: String]]
    }

    func exportJSON() -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        let days = Dictionary(grouping: punches, by: \.day)
            .map { day, list -> [String: String] in
                var row = ["date": day, "employee": settings.employee]
                for entry in list.sorted(by: { $0.at < $1.at }) {
                    row[entry.kind.dtrColumn] = entry.clock
                }
                return row
            }
            .sorted { ($0["date"] ?? "") < ($1["date"] ?? "") }
        let payload = Export(source: "PSHSTimekeeper", employee: settings.employee,
                             days: days)
        return (try? encoder.encode(payload)) ?? Data()
    }

    private static func stamp() -> String {
        let f = DateFormatter()
        f.dateFormat = "dd MMM HH:mm"
        return f.string(from: Date())
    }
}

struct Settings: Codable, Equatable {
    var employee: String = ""
    var uploadURL: String = ""
    var key: String = ""
    var lastUpload: String = ""
    var lastError: String = ""

    static let key = "PSHSTimekeeperSettings"

    static func load() -> Settings {
        guard let data = UserDefaults.standard.data(forKey: key),
              let value = try? JSONDecoder().decode(Settings.self, from: data)
        else { return Settings() }
        return value
    }

    func save() {
        if let data = try? JSONEncoder().encode(self) {
            UserDefaults.standard.set(data, forKey: Settings.key)
        }
    }
}
