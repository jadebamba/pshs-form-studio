import SwiftUI

struct ContentView: View {
    @EnvironmentObject private var store: PunchStore
    @State private var showSettings = false
    @State private var asking: Punch.Kind?
    @State private var existing: Punch?
    @State private var locked: Punch?

    var body: some View {
        NavigationStack {
            VStack(spacing: 18) {
                statusCard

                HStack(spacing: 14) {
                    punchButton(.timeIn, tint: .green, icon: "arrow.right.to.line")
                    punchButton(.timeOut, tint: .red, icon: "arrow.left.to.line")
                }
                .padding(.horizontal)

                HStack(spacing: 14) {
                    smallButton(.breakOut, "Break out")
                    smallButton(.breakIn, "Break in")
                }
                .padding(.horizontal)

                list
            }
            .navigationTitle("Timekeeper")
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button { showSettings = true } label: {
                        Image(systemName: "gear")
                    }
                }
                ToolbarItem(placement: .topBarTrailing) { syncButton }
            }
            .sheet(isPresented: $showSettings) { SettingsView() }
            .confirmationDialog(dialogTitle, isPresented: Binding(
                get: { asking != nil },
                set: { if !$0 { asking = nil } }
            ), titleVisibility: .visible, presenting: asking) { kind in
                Button("Save the new time instead", role: .destructive) {
                    store.replace(kind)
                    asking = nil
                }
                Button("Keep \(existing?.clock ?? "the first time")", role: .cancel) {
                    asking = nil
                }
            } message: { kind in
                Text("Only one \(kind.title.lowercased()) is recorded per day. "
                     + "Saving now replaces today's earlier time.")
            }
            .alert("Already uploaded", isPresented: Binding(
                get: { locked != nil },
                set: { if !$0 { locked = nil } }
            ), presenting: locked) { _ in
                Button("OK", role: .cancel) { locked = nil }
            } message: { entry in
                Text("\(entry.kind.title) at \(entry.clock) is already in Google Drive, "
                     + "so it cannot be changed. That keeps the record honest.")
            }
        }
    }

    private var statusCard: some View {
        VStack(spacing: 6) {
            Text(Date.now, format: .dateTime.weekday(.wide).day().month(.wide))
                .font(.subheadline).foregroundStyle(.secondary)
            Text(Date.now, format: .dateTime.hour().minute())
                .font(.system(size: 44, weight: .semibold, design: .rounded))
                .monospacedDigit()
            Text(store.settings.employee.isEmpty ? "Set your name in Settings"
                                                 : store.settings.employee)
                .font(.footnote).foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 10)
    }

    private var dialogTitle: String {
        guard let kind = asking else { return "" }
        let clock = existing?.clock ?? ""
        return "\(kind.title) is already recorded at \(clock) today."
    }

    /// One press a day per kind. A second press asks before replacing it — but once the
    /// earlier punch has been uploaded it cannot be changed at all.
    private func press(_ kind: Punch.Kind) {
        guard let already = store.todayExisting(kind) else {
            store.punch(kind)
            return
        }
        if PunchStore.mayReplace(already) {
            existing = already
            asking = kind
        } else {
            locked = already
        }
    }

    private func punchButton(_ kind: Punch.Kind, tint: Color,
                             icon: String) -> some View {
        Button {
            press(kind)
        } label: {
            VStack(spacing: 8) {
                Image(systemName: icon).font(.system(size: 30, weight: .semibold))
                Text(kind.title).font(.headline)
                Text(lastClock(kind)).font(.footnote).monospacedDigit()
                    .opacity(0.85)
            }
            .frame(maxWidth: .infinity, minHeight: 128)
            .background(tint.gradient, in: RoundedRectangle(cornerRadius: 20))
            .foregroundStyle(.white)
        }
        .buttonStyle(.plain)
    }

    private func smallButton(_ kind: Punch.Kind, _ title: String) -> some View {
        Button { press(kind) } label: {
            HStack(spacing: 6) {
                Image(systemName: "cup.and.saucer")
                Text(title).font(.subheadline.weight(.medium))
                Text(lastClock(kind)).font(.caption).monospacedDigit()
                    .foregroundStyle(.secondary)
            }
            .frame(maxWidth: .infinity, minHeight: 44)
            .background(Color(.secondarySystemBackground),
                        in: RoundedRectangle(cornerRadius: 12))
        }
        .buttonStyle(.plain)
    }

    private var syncButton: some View {
        Group {
            if store.uploading {
                ProgressView()
            } else {
                Button { store.syncNow() } label: {
                    Image(systemName: store.pending.isEmpty ? "checkmark.icloud"
                                                            : "icloud.and.arrow.up")
                }
                .disabled(store.pending.isEmpty)
            }
        }
    }

    private var list: some View {
        List {
            Section {
                if store.today.isEmpty {
                    Text("No punches yet today.").foregroundStyle(.secondary)
                }
                ForEach(store.today.sorted { $0.at > $1.at }) { entry in
                    HStack {
                        Text(entry.kind.title)
                        Spacer()
                        Text(entry.clock).monospacedDigit()
                        Image(systemName: entry.uploaded ? "checkmark.icloud.fill"
                                                         : "clock.badge.exclamationmark")
                            .foregroundStyle(entry.uploaded ? .green : .orange)
                    }
                    .swipeActions {
                        if PunchStore.mayReplace(entry) {
                            Button(role: .destructive) { store.undo(entry) } label: {
                                Label("Undo", systemImage: "trash")
                            }
                        }
                    }
                }
            } header: {
                Text("Today")
            } footer: {
                VStack(alignment: .leading, spacing: 4) {
                    Text(store.pending.isEmpty
                         ? "Everything has been sent."
                         : "\(store.pending.count) punch(es) waiting for a connection.")
                    if !store.lastUpload.isEmpty { Text("Last upload: \(store.lastUpload)") }
                    if !store.settings.lastError.isEmpty {
                        Text(store.settings.lastError).foregroundStyle(.red)
                    }
                }
            }
        }
        .listStyle(.insetGrouped)
    }

    private func lastClock(_ kind: Punch.Kind) -> String {
        store.today.last { $0.kind == kind }?.clock ?? "—"
    }
}
