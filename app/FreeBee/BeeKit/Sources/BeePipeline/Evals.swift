import Foundation

/// How well FreeBee did on a conversation, by the person who was there.
public enum EvalRating: String, Codable, CaseIterable, Sendable {
    case right, wrong, unsure

    public var title: String {
        switch self {
        case .right: "Right"
        case .wrong: "Wrong"
        case .unsure: "Not Sure"
        }
    }
}

public enum EvalReason: String, Codable, CaseIterable, Sendable {
    case media, speaker, words, summary, todo

    public var title: String {
        switch self {
        case .media: "TV or media"
        case .speaker: "Wrong speaker"
        case .words: "Wrong words"
        case .summary: "Bad summary"
        case .todo: "Bad to-do"
        }
    }
}

/// What's sent to the user's own Mac about a rated conversation: numbers and ratings. What was said goes along
/// only as an `example`, and only for a conversation they chose to share.
public struct EvalReport: Codable, Hashable, Sendable {
    public struct Example: Codable, Hashable, Sendable {
        public struct Line: Codable, Hashable, Sendable {
            public var speaker: String
            public var text: String
            public var media: Bool

            public init(speaker: String, text: String, media: Bool) {
                self.speaker = speaker
                self.text = text
                self.media = media
            }
        }

        public var title: String?
        public var summary: String?
        public var todos: [String]
        public var lines: [Line]

        public init(title: String?, summary: String?, todos: [String], lines: [Line]) {
            self.title = title
            self.summary = summary
            self.todos = todos
            self.lines = lines
        }
    }

    public var id: UUID
    public var start: Date
    public var build: String
    public var engine: String?
    public var speechSeconds: Double
    public var lines: Int
    public var speakers: Int
    /// Voices the user marked as TV or media.
    public var mediaVoices: Int
    public var todos: Int
    /// What FreeBee first decided, before any correction.
    public var guessedMedia: Bool?
    public var isMedia: Bool
    public var rating: EvalRating?
    public var reasons: [EvalReason]
    public var demo: Bool
    public private(set) var example: Example?

    public init(
        id: UUID, start: Date, build: String, engine: String?, speechSeconds: Double, lines: Int, speakers: Int, mediaVoices: Int,
        todos: Int, guessedMedia: Bool?, isMedia: Bool, rating: EvalRating?, reasons: [EvalReason], demo: Bool,
        shared: Bool, example: @autoclosure () -> Example
    ) {
        self.id = id
        self.start = start
        self.build = build
        self.engine = engine
        self.speechSeconds = speechSeconds
        self.lines = lines
        self.speakers = speakers
        self.mediaVoices = mediaVoices
        self.todos = todos
        self.guessedMedia = guessedMedia
        self.isMedia = isMedia
        self.rating = rating
        self.reasons = reasons
        self.demo = demo
        self.example = shared ? example() : nil
    }

    public func encoded() throws -> Data {
        let encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .iso8601
        encoder.outputFormatting = .sortedKeys
        return try encoder.encode(self)
    }
}
