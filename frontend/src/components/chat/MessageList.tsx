"use client";

import { useEffect, useRef } from "react";
import { Streamdown } from "streamdown";
import type { Dict } from "./i18n";
import { BrandMark, FileIcon } from "./icons";
import { MODELS, type Attachment, type ChartArtifact, type Message } from "./types";
import HighchartsChart from "./HighchartsChart";

interface Props {
  messages: Message[];
  pending: boolean;
  toolName: string | null;
  loading: boolean;
  failed: boolean;
  disabled: boolean;
  onSuggestion: (text: string) => void;
  t: Dict;
}

export function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function formatTime(ts: number) {
  const d = new Date(ts);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}.${pad(d.getMonth() + 1)}.${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function AttachmentChips({ items, inverted }: { items: Attachment[]; inverted?: boolean }) {
  return (
    <ul className="mb-2 flex flex-wrap gap-2">
      {items.map((a) => (
        <li
          key={a.id}
          className={`flex max-w-60 items-center gap-1.5 rounded-brand px-2 py-1 text-xs ${
            inverted ? "bg-white/15 text-white" : "bg-field text-ink-2"
          }`}
        >
          <FileIcon width={14} height={14} />
          <span className="truncate">{a.name}</span>
          <span className={`fb-num shrink-0 ${inverted ? "text-white/90" : "text-ink-3"}`}>{formatSize(a.size)}</span>
        </li>
      ))}
    </ul>
  );
}

function EmptyState({ onSuggestion, disabled, t }: { onSuggestion: (text: string) => void; disabled: boolean; t: Dict }) {
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col items-center px-4 pt-16 pb-8 text-center sm:pt-24">
      <BrandMark size={56} />
      <h1 className="fb-title-bar mt-6 text-2xl text-ink">{t.emptyTitle}</h1>
      <p className="mt-5 max-w-xl text-base text-ink-2">{t.emptyIntro}</p>
      <div className="mt-10 grid w-full gap-3 sm:grid-cols-2">
        {t.suggestions.map((s) => (
          <button
            key={s}
            type="button"
            disabled={disabled}
            onClick={() => onSuggestion(s)}
            className="rounded-brand border border-line bg-panel px-4 py-3 text-left text-sm text-ink-2 transition hover:border-brand hover:text-brand disabled:cursor-not-allowed disabled:opacity-50"
          >
            {s}
          </button>
        ))}
      </div>
    </div>
  );
}

function ChartFrames({ charts }: { charts: ChartArtifact[] }) {
  return (
    <div className="mt-4 space-y-4">
      {charts.map((chart, index) => (
        <figure key={index} className="overflow-hidden border border-line bg-white">
          <HighchartsChart chart={chart} />
          <figcaption className="border-t border-line px-3 py-2 text-sm font-medium text-ink">
            {chart.title}
          </figcaption>
        </figure>
      ))}
    </div>
  );
}

export default function MessageList({
  messages,
  pending,
  toolName,
  loading,
  failed,
  disabled,
  onSuggestion,
  t,
}: Props) {
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length, pending]);

  if (loading || failed) {
    return (
      <div className="mx-auto flex w-full max-w-3xl justify-center px-4 pt-16 text-center sm:pt-24">
        <p className={`rounded-brand border px-4 py-3 text-sm ${failed ? "border-up bg-up/10 text-up" : "border-line bg-panel text-ink"}`}>
          {failed ? t.messagesLoadError : t.messagesLoading}
        </p>
      </div>
    );
  }

  if (messages.length === 0) return <EmptyState onSuggestion={onSuggestion} disabled={disabled} t={t} />;

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-8" aria-live="polite">
      {messages.map((m, index) =>
        m.role === "user" ? (
          <div key={m.id} className="flex flex-col items-end">
            <div className="max-w-[80%] rounded-brand rounded-br-none bg-brand px-4 py-3 text-white">
              {m.attachments.length > 0 && <AttachmentChips items={m.attachments} inverted />}
              {m.content && <p className="whitespace-pre-wrap break-words">{m.content}</p>}
            </div>
            <time className="fb-num mt-1 text-xs text-ink-3">{formatTime(m.createdAt)}</time>
          </div>
        ) : (
          <div key={m.id} className="flex gap-3">
            <div className="shrink-0 pt-0.5">
              <BrandMark size={32} />
            </div>
            <div className="min-w-0 flex-1">
              <div className="rounded-brand border border-line bg-panel px-4 py-3 leading-relaxed text-ink">
                {m.content && (
                  <div className="fb-markdown break-words">
                    <Streamdown
                      isAnimating={pending && index === messages.length - 1}
                      components={{
                        a: ({ children, href }) => (
                          <a href={href} target="_blank" rel="noreferrer" className="font-medium text-brand underline underline-offset-2 hover:text-brand-hover">
                            {children}
                          </a>
                        ),
                      }}
                    >
                      {m.content}
                    </Streamdown>
                  </div>
                )}
                {m.charts && m.charts.length > 0 && <ChartFrames charts={m.charts} />}
              </div>
              <div className="mt-1 flex gap-2 text-xs text-ink-3">
                <time className="fb-num">{formatTime(m.createdAt)}</time>
                {m.model && <span>· {MODELS.find((x) => x.id === m.model)?.label ?? m.model}</span>}
              </div>
            </div>
          </div>
        ),
      )}

      {pending && (
        <div className="flex gap-3">
          <BrandMark size={32} />
          <div className="fb-typing flex items-center gap-1.5 rounded-brand border border-line bg-panel px-4 py-3">
            <span className="size-2 rounded-full bg-brand" />
            <span className="size-2 rounded-full bg-brand" />
            <span className="size-2 rounded-full bg-accent" />
            <span className="ml-1 text-sm text-ink">{toolName ? t.runningTool(toolName) : t.typing}</span>
          </div>
        </div>
      )}
      <div ref={endRef} />
    </div>
  );
}
