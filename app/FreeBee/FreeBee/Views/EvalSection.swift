import BeePipeline
import SwiftUI

/// "How did FreeBee do?" on a conversation.
struct EvalSection: View {
    @Environment(BeeStore.self) private var store
    @State private var confirmShare = false
    var conversation: Conversation

    var body: some View {
        Section {
            HStack(spacing: 8) {
                ForEach(EvalRating.allCases, id: \.self) { rating in
                    let on = conversation.rating == rating
                    Button {
                        store.processor.rate(conversation, on ? nil : rating)
                    } label: {
                        Text(rating.title)
                            .font(.subheadline.weight(on ? .semibold : .regular))
                            .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.bordered)
                    .tint(on ? .honey : .secondary)
                    .accessibilityAddTraits(on ? .isSelected : [])
                }
            }
            if conversation.rating == .wrong {
                ForEach(EvalReason.allCases, id: \.self) { reason in
                    let on = conversation.reasons.contains(reason)
                    Button {
                        store.processor.setReason(reason, !on, in: conversation)
                    } label: {
                        HStack {
                            Text(reason.title).foregroundStyle(.primary)
                            Spacer()
                            if on { Image(systemName: "checkmark").foregroundStyle(Color.honey) }
                        }
                    }
                    .accessibilityAddTraits(on ? .isSelected : [])
                }
            }
            if EvalSync.isAvailable, conversation.rating != nil {
                Toggle("Share as an Example", isOn: Binding(
                    get: { conversation.evalShared },
                    set: { if $0 { confirmShare = true } else { store.processor.share(conversation, false) } }
                ))
                .alert("Share what was said?", isPresented: $confirmShare) {
                    Button("Share") { store.processor.share(conversation, true) }
                    Button("Cancel", role: .cancel) {}
                } message: {
                    Text("The transcript, names, summary and to-dos of this conversation go to your Mac, where your assistant's AI can read them. The audio stays on this iPhone.")
                }
            }
        } header: {
            Text("How Did FreeBee Do?")
        } footer: {
            if EvalSync.isAvailable, store.evals.enabled {
                Text(conversation.evalShared
                    ? "Your Mac gets this conversation's words. Turn sharing off to delete them there."
                    : "Your Mac gets the rating and counts, not what was said.")
            } else {
                Text("Ratings stay on this iPhone.")
            }
        }
    }
}
