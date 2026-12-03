import SwiftUI

@main
struct PSHSTimekeeperApp: App {
    @StateObject private var store = PunchStore()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(store)
                .onAppear { store.startSync() }
        }
    }
}
