import BeePipeline
import Foundation
import Observation
import SwiftData

/// Sends ratings to the user's own Mac, if this build was given its address (`BEE_EVAL_HOST`). Nothing is sent
/// for a conversation until it's rated, and never its audio. What was said goes only with a shared one.
@Observable
final class EvalSync {
    /// Host and port, no scheme: always HTTPS.
    static let host = (Bundle.main.object(forInfoDictionaryKey: "BeeEvalHost") as? String)?.trimmingCharacters(in: .whitespaces) ?? ""
    static var isAvailable: Bool { !host.isEmpty }

    var enabled: Bool {
        didSet {
            UserDefaults.standard.set(enabled, forKey: "sendEvals")
            if enabled { push() }
        }
    }
    private(set) var lastSent: Date?
    private(set) var problem: String?
    private(set) var waiting = 0

    @ObservationIgnored private let context: ModelContext
    @ObservationIgnored private var task: Task<Void, Never>?
    @ObservationIgnored private var again = false
    private static let deletedKey = "evalsToDelete"

    init(context: ModelContext) {
        self.context = context
        enabled = UserDefaults.standard.object(forKey: "sendEvals") as? Bool ?? true
    }

    /// The conversation is gone from the iPhone, so its rating (and example) goes from the Mac.
    func forget(_ ids: [UUID]) {
        guard EvalSync.isAvailable, !ids.isEmpty else { return }
        UserDefaults.standard.set(toDelete + ids.map(\.uuidString), forKey: EvalSync.deletedKey)
        push()
    }

    private var toDelete: [String] { UserDefaults.standard.stringArray(forKey: EvalSync.deletedKey) ?? [] }

    /// Sends what's waiting. Quiet when the Mac can't be reached: it tries again next time.
    func push() {
        guard EvalSync.isAvailable else { return }
        guard task == nil else { again = true; return }
        task = Task {
            repeat {
                again = false
                await send()
            } while again
            task = nil
        }
    }

    private func send() async {
        do {
            // Deletions go even with sending turned off.
            for id in toDelete {
                try await request("DELETE", id, nil)
                UserDefaults.standard.set(toDelete.filter { $0 != id }, forKey: EvalSync.deletedKey)
            }
            let dirty = (try? context.fetch(FetchDescriptor<Conversation>(predicate: #Predicate { $0.evalDirty }))) ?? []
            waiting = dirty.count
            guard enabled else { return }
            for conversation in dirty {
                let id = conversation.id
                let body = try conversation.evalReport.encoded()
                try await request("PUT", id.uuidString, body)
                // It may have been deleted, or rated again, while that was on its way.
                guard !toDelete.contains(id.uuidString) else { continue }
                if try conversation.evalReport.encoded() == body { conversation.evalDirty = false }
                try? context.save()
                waiting = max(0, waiting - 1)
                lastSent = .now
            }
            problem = nil
        } catch {
            problem = error.localizedDescription
        }
    }

    private func request(_ method: String, _ id: String, _ body: Data?) async throws {
        guard let url = URL(string: "https://\(EvalSync.host)/eval/\(id)") else { throw StoreError("The Mac's address isn't valid.") }
        var request = URLRequest(url: url, timeoutInterval: 15)
        request.httpMethod = method
        request.httpBody = body
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        let (_, response) = try await URLSession.shared.data(for: request)
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        guard (200..<300).contains(status) else { throw StoreError("Your Mac answered with error \(status).") }
    }
}

extension Conversation {
    var rating: EvalRating? { ratingRaw.flatMap(EvalRating.init(rawValue:)) }
    var reasons: Set<EvalReason> { Set(reasonsRaw.compactMap(EvalReason.init(rawValue:))) }
    var mediaVoices: Set<String> { Set(speakers.filter { $0.isMedia == true }.map(\.label)) }

    var evalReport: EvalReport {
        let voices = mediaVoices
        let names = speakerNames
        return EvalReport(
            id: id, start: start, build: Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "?", engine: engine,
            speechSeconds: speechSeconds, lines: lines.count, speakers: speakers.count, mediaVoices: voices.count, todos: todos.count,
            guessedMedia: guessedMedia, isMedia: soundsLikeMedia, rating: rating,
            reasons: EvalReason.allCases.filter(reasons.contains), demo: evalDemo, shared: evalShared && rating != nil,
            example: EvalReport.Example(
                title: title, summary: summary, todos: todos.sorted { $0.created < $1.created }.map(\.task),
                lines: sortedLines.map { .init(speaker: names[$0.speaker] ?? $0.speaker, text: $0.text, media: voices.contains($0.speaker)) }
            )
        )
    }
}
