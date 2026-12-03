import SwiftUI

struct SettingsView: View {
    @EnvironmentObject private var store: PunchStore
    @Environment(\.dismiss) private var dismiss
    @State private var exported: URL?

    var body: some View {
        NavigationStack {
            Form {
                Section("You") {
                    TextField("Full name", text: $store.settings.employee)
                        .textInputAutocapitalization(.characters)
                }

                Section {
                    TextField("https://script.google.com/…/exec",
                              text: $store.settings.uploadURL)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    SecureField("Shared key", text: $store.settings.key)
                } header: {
                    Text("Upload to Google Drive")
                } footer: {
                    Text("Paste the web-app URL of the Apps Script in the Google account that "
                         + "should keep the times, and the same key you put in that script. "
                         + "While the phone is offline the punches wait here.")
                }

                Section("Your data") {
                    Button("Send now") { store.syncNow() }
                        .disabled(store.pending.isEmpty)
                    Button("Save a copy for PSHS Form Studio") { export() }
                    if let exported {
                        ShareLink(item: exported) { Text("Share the file") }
                    }
                }

                Section {
                    Text("\(store.punches.count) punch(es) recorded, "
                         + "\(store.pending.count) not yet uploaded.")
                        .font(.footnote).foregroundStyle(.secondary)
                }
            }
            .navigationTitle("Settings")
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
        }
    }

    private func export() {
        let data = store.exportJSON()
        let url = FileManager.default.temporaryDirectory
            .appendingPathComponent("PSHS-punches.json")
        try? data.write(to: url, options: .atomic)
        exported = url
    }
}
