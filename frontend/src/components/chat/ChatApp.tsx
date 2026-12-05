"use client";

import Image from "next/image";
import LogoutButton from "@/components/auth/LogoutButton";
import { useEffect, useState } from "react";
import { AgentUnavailableError, fetchConversationMessages, fetchConversations, fetchDefaultChatMethod, sendChatQuery } from "./api";
import Composer from "./Composer";
import ConversationSidebar from "./ConversationSidebar";
import { DEFAULT_LANG, DICT, LANGS, type Lang } from "./i18n";
import MessageList from "./MessageList";
import { MODELS, type Attachment, type ChatMethod, type ChartArtifact, type Conversation, type Message } from "./types";

export default function ChatApp() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [model, setModel] = useState(MODELS[0].id);
  const [method, setMethod] = useState<ChatMethod | null>(null);
  const [methodLoadError, setMethodLoadError] = useState(false);
  const [methodLoadAttempt, setMethodLoadAttempt] = useState(0);
  const [pending, setPending] = useState(false);
  const [lang, setLang] = useState<Lang>(DEFAULT_LANG);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [selectedConversationId, setSelectedConversationId] = useState<string | null>(null);
  const [conversationsLoading, setConversationsLoading] = useState(true);
  const [conversationsFailed, setConversationsFailed] = useState(false);
  const [messagesLoading, setMessagesLoading] = useState(false);
  const [messagesFailed, setMessagesFailed] = useState(false);
  const [activeToolName, setActiveToolName] = useState<string | null>(null);
  const t = DICT[lang];

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  useEffect(() => {
    let active = true;
    async function loadMethod() {
      try {
        const defaultMethod = await fetchDefaultChatMethod();
        if (active) setMethod(defaultMethod);
      } catch {
        if (active) setMethodLoadError(true);
      }
    }
    void loadMethod();
    return () => { active = false; };
  }, [methodLoadAttempt]);

  useEffect(() => {
    let active = true;

    async function loadConversations() {
      try {
        const loadedConversations = await fetchConversations();
        if (!active) return;
        setConversations(loadedConversations);
        if (loadedConversations[0]) {
          setMessages([]);
          setMessagesLoading(true);
          setMessagesFailed(false);
          setSelectedConversationId(loadedConversations[0].id);
        }
      } catch {
        if (active) setConversationsFailed(true);
      } finally {
        if (active) setConversationsLoading(false);
      }
    }

    void loadConversations();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!selectedConversationId) return;

    let active = true;
    const conversationId = selectedConversationId;

    async function loadMessages() {
      try {
        const loadedMessages = await fetchConversationMessages(conversationId);
        if (active) setMessages(loadedMessages);
      } catch {
        if (active) setMessagesFailed(true);
      } finally {
        if (active) setMessagesLoading(false);
      }
    }

    void loadMessages();
    return () => {
      active = false;
    };
  }, [selectedConversationId]);

  function selectConversation(conversationId: string) {
    if (conversationId === selectedConversationId) return;
    setSelectedConversationId(conversationId);
    setMessages([]);
    setMessagesLoading(true);
    setMessagesFailed(false);
  }

  function startNewChat() {
    setMessages([]);
    setSelectedConversationId(null);
    setMessagesLoading(false);
    setMessagesFailed(false);
  }

  async function send(text: string, attachments: Attachment[]) {
    if (!method || pending) return;
    const conversationId = selectedConversationId;
    let createdConversationId: string | null = null;
    const streamingMessageId = crypto.randomUUID();
    const charts: ChartArtifact[] = [];
    const userMsg: Message = {
      id: crypto.randomUUID(),
      role: "user",
      content: text,
      attachments,
      createdAt: Date.now(),
    };
    setMessages((prev) => [...prev, userMsg]);
    setPending(true);
    setActiveToolName(null);
    try {
      const reply = await sendChatQuery(text, attachments, model, method, conversationId, (event) => {
        if (event.type === "conversation" && event.conversation_id) {
          createdConversationId = event.conversation_id;
        }
        if (event.type === "tool_call" && event.tool_name) {
          setActiveToolName(event.tool_name);
        }
        if (
          event.type === "highcharts_chart_created"
          && event.chart_title
          && event.chart_product
          && event.chart_config
        ) {
          charts.push({
            title: event.chart_title,
            product: event.chart_product,
            config: event.chart_config,
          });
          const currentCharts = [...charts];
          setMessages((currentMessages) => {
            const existingMessage = currentMessages.find((message) => message.id === streamingMessageId);
            if (existingMessage) {
              return currentMessages.map((message) =>
                message.id === streamingMessageId ? { ...message, charts: currentCharts } : message,
              );
            }

            return [
              ...currentMessages,
              {
                id: streamingMessageId,
                role: "assistant",
                content: "",
                attachments: [],
                charts: currentCharts,
                model,
                createdAt: Date.now(),
              },
            ];
          });
        }
        if (event.type === "chat_model_stream" && event.content) {
          const content = event.content;
          const currentCharts = [...charts];
          setMessages((currentMessages) => {
            const existingMessage = currentMessages.find((message) => message.id === streamingMessageId);
            if (existingMessage) {
              return currentMessages.map((message) =>
                message.id === streamingMessageId
                  ? { ...message, content: message.content + content }
                  : message,
              );
            }

            return [
              ...currentMessages,
              {
                id: streamingMessageId,
                role: "assistant",
                content,
                attachments: [],
                charts: currentCharts,
                model,
                createdAt: Date.now(),
              },
            ];
          });
        }
      });
      if (reply) {
        setMessages((prev) => [
          ...prev.map((message) =>
            message.id === streamingMessageId
              ? { ...message, content: reply.message, charts: [...charts], model: reply.model }
              : message,
          ),
          ...(prev.some((message) => message.id === streamingMessageId)
            ? []
            : [{
                id: streamingMessageId,
                role: "assistant" as const,
                content: reply.message,
                attachments: [],
                charts: [...charts],
                model: reply.model,
                createdAt: Date.now(),
              }]),
        ]);
      } else if (conversationId) {
        try {
          setMessages(await fetchConversationMessages(conversationId));
        } catch {
          setMessagesFailed(true);
        }
      }
      if (!conversationId) {
        try {
          const updatedConversations = await fetchConversations();
          setConversations(updatedConversations);
          setConversationsFailed(false);
          if (createdConversationId) {
            selectConversation(createdConversationId);
          }
        } catch {
          setConversationsFailed(true);
        }
      }
    } catch (error) {
      console.error("Chat request failed.", error);
      setMessages((prev) => [
        ...prev,
        { id: crypto.randomUUID(), role: "assistant", content: error instanceof AgentUnavailableError ? t.methodUnavailable : t.error, attachments: [], model, createdAt: Date.now() },
      ]);
    } finally {
      setPending(false);
      setActiveToolName(null);
    }
  }

  return (
    <div className="flex h-dvh flex-col bg-white">
      <header className="flex h-16 shrink-0 items-center gap-4 border-b border-line px-4 sm:px-6">
        <Image
          src="/brand/finbot-logo.svg"
          alt={t.logoAlt}
          width={220}
          height={48}
          priority
          className="h-7 w-auto sm:h-8"
        />
        <span className="hidden h-6 w-px bg-line sm:block" />
        <span className="hidden text-md font-medium text-ink sm:block">{t.appTitle}</span>

        <div className="ml-auto flex items-center gap-3">
          <LogoutButton />
          {messages.length > 0 && (
            <button
              type="button"
              onClick={startNewChat}
              disabled={pending}
              className="h-9 rounded-brand border-2 border-brand px-4 text-sm text-brand transition hover:bg-brand hover:text-white disabled:cursor-not-allowed disabled:border-line disabled:text-ink-3 disabled:hover:bg-transparent md:hidden"
            >
              {t.newChat}
            </button>
          )}
          <div role="group" aria-label="Language" className="flex overflow-hidden rounded-brand border border-line">
            {LANGS.map((l) => (
              <button
                key={l.id}
                type="button"
                onClick={() => setLang(l.id)}
                aria-pressed={lang === l.id}
                className={`h-9 px-3 text-sm transition ${
                  lang === l.id ? "bg-brand text-white" : "bg-white text-ink hover:bg-field-hover"
                }`}
              >
                {l.label}
              </button>
            ))}
          </div>
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        <ConversationSidebar
          conversations={conversations}
          selectedConversationId={selectedConversationId}
          loading={conversationsLoading}
          failed={conversationsFailed}
          disabled={pending}
          lang={lang}
          t={t}
          onSelect={selectConversation}
          onNewChat={startNewChat}
        />
        <div className="flex min-w-0 flex-1 flex-col">
          <main className="min-h-0 flex-1 overflow-y-auto">
            <MessageList
              messages={messages}
              pending={pending}
              toolName={activeToolName}
              loading={messagesLoading}
              failed={messagesFailed}
              disabled={pending || !method}
              onSuggestion={(s) => send(s, [])}
              t={t}
            />
          </main>

          <div className="shrink-0 bg-white pt-2">
            {method === null && (
              <p className="mx-auto max-w-3xl px-4 pb-2 text-sm text-ink-2" role={methodLoadError ? "alert" : "status"}>
                {methodLoadError ? t.methodLoadError : t.methodLoading}
                {methodLoadError && (
                  <button type="button" className="ml-2 text-brand underline" onClick={() => {
                    setMethodLoadError(false);
                    setMethodLoadAttempt((attempt) => attempt + 1);
                  }}>{t.retry}</button>
                )}
              </p>
            )}
            <Composer model={model} onModelChange={setModel} method={method} onMethodChange={setMethod} onSend={send} disabled={pending || !method} lang={lang} t={t} />
          </div>
        </div>
      </div>
    </div>
  );
}
