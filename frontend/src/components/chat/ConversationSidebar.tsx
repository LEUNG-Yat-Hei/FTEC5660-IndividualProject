"use client";

import type { Dict, Lang } from "./i18n";
import type { Conversation } from "./types";

interface Props {
  conversations: Conversation[];
  selectedConversationId: string | null;
  loading: boolean;
  failed: boolean;
  disabled: boolean;
  lang: Lang;
  t: Dict;
  onSelect: (conversationId: string) => void;
  onNewChat: () => void;
}

function formatUpdatedAt(updatedAt: string, lang: Lang) {
  return new Intl.DateTimeFormat(lang, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(updatedAt));
}

export default function ConversationSidebar({
  conversations,
  selectedConversationId,
  loading,
  failed,
  disabled,
  lang,
  t,
  onSelect,
  onNewChat,
}: Props) {
  return (
    <aside className="hidden w-64 shrink-0 flex-col border-r border-line bg-panel md:flex">
      <div className="border-b border-line px-4 py-4">
        <button
          type="button"
          onClick={onNewChat}
          disabled={disabled}
          className="flex h-10 w-full items-center justify-center rounded-brand bg-brand px-3 text-sm font-medium text-white transition hover:bg-brand-hover active:bg-brand-active disabled:cursor-not-allowed disabled:bg-line disabled:text-ink"
        >
          {t.newChat}
        </button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-2 py-3">
        <h2 className="px-2 pb-2 text-sm font-semibold text-ink">{t.conversations}</h2>
        {loading && <p className="px-2 py-3 text-sm text-ink">{t.conversationsLoading}</p>}
        {failed && <p className="px-2 py-3 text-sm text-up">{t.conversationsLoadError}</p>}
        {!loading && !failed && conversations.length === 0 && (
          <p className="px-2 py-3 text-sm text-ink">{t.conversationsEmpty}</p>
        )}
        {!loading && !failed && conversations.length > 0 && (
          <nav aria-label={t.conversations}>
            <ul className="space-y-1">
              {conversations.map((conversation) => {
                const selected = conversation.id === selectedConversationId;
                return (
                  <li key={conversation.id}>
                    <button
                      type="button"
                      onClick={() => onSelect(conversation.id)}
                      disabled={disabled}
                      aria-current={selected ? "page" : undefined}
                      className={`w-full border-l-[3px] px-3 py-2.5 text-left transition disabled:cursor-not-allowed ${
                        selected
                          ? "border-brand bg-white text-ink"
                          : "border-transparent text-ink hover:bg-white hover:text-brand"
                      }`}
                    >
                      <span className="block truncate text-sm font-medium">{conversation.title}</span>
                      <time className="fb-num mt-1 block text-xs text-ink-3" dateTime={conversation.updated_at}>
                        {formatUpdatedAt(conversation.updated_at, lang)}
                      </time>
                    </button>
                  </li>
                );
              })}
            </ul>
          </nav>
        )}
      </div>
    </aside>
  );
}
