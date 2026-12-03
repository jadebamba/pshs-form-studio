import Foundation

/// Sends punches to the Google Apps Script endpoint. Nothing leaves the phone until the
/// phone has a connection, and a failed send is simply retried next time.
enum Uploader {
    struct Payload: Encodable {
        let key: String
        let employee: String
        let punches: [Item]

        struct Item: Encodable {
            let kind: String
            let at: String
            let day: String
            let clock: String
            let device: String
        }
    }

    static func send(_ punches: [Punch], employee: String, to url: URL,
                     key: String) async throws {
        let formatter = ISO8601DateFormatter()
        let payload = Payload(
            key: key,
            employee: employee,
            punches: punches.map {
                .init(kind: $0.kind.rawValue, at: formatter.string(from: $0.at),
                      day: $0.day, clock: $0.clock,
                      device: "iPhone")
            })

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 30
        request.httpBody = try JSONEncoder().encode(payload)

        let (data, response) = try await URLSession.shared.data(for: request)
        guard let http = response as? HTTPURLResponse, (200..<300).contains(http.statusCode)
        else {
            throw NSError(domain: "Uploader", code: 1, userInfo: [
                NSLocalizedDescriptionKey:
                    "The server answered \(String(data: data, encoding: .utf8) ?? "nothing")"
            ])
        }
    }
}
