"use client";

import { useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import type { Dict, Lang } from "./i18n";
import { CloseIcon, FileIcon, PaperclipIcon, SendIcon } from "./icons";
import { formatSize } from "./MessageList";
import ModelSelector from "./ModelSelector";
import type { Attachment, ChatMethod } from "./types";

interface Props {
  model: string;
  onModelChange: (id: string) => void;
  method: ChatMethod | null;
  onMethodChange: (method: ChatMethod) => void;
  onSend: (text: string, attachments: Attachment[]) => void;
  disabled: boolean;
  lang: Lang;
  t: Dict;
}

const MAX_HEIGHT = 200;

export default function Composer({ model, onModelChange, method, onMethodChange, onSend, disabled, lang, t }: Props) {
  const [text, setText] = useState("");
  const [files, setFiles] = useState<Attachment[]>([]);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const canSend = !disabled && (text.trim().length > 0 || files.length > 0);

  function resize() {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT)}px`;
  }

  function addFiles(list: FileList | null) {
    if (!list) return;
    const next = Array.from(list).map((file) => ({
      id: crypto.randomUUID(),
      name: file.name,
      size: file.size,
      file,
    }));
    setFiles((prev) => [...prev, ...next]);
  }

  function submit(e?: FormEvent) {
    e?.preventDefault();
    if (!canSend) return;
    onSend(text.trim(), files);
    setText("");
    setFiles([]);
    requestAnimationFrame(resize);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    // isComposing guards Chinese IME input: Enter confirms the candidate instead of sending.
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      submit();
    }
  }

  return (
    <form onSubmit={submit} className="mx-auto w-full max-w-3xl px-4 pb-4">
      <div className="rounded-brand border border-line bg-field transition hover:bg-field-hover focus-within:border-brand-bright focus-within:bg-white">
        {files.length > 0 && (
          <ul className="flex flex-wrap gap-2 px-3 pt-3">
            {files.map((f) => (
              <li
                key={f.id}
                className="flex max-w-64 items-center gap-1.5 rounded-brand border border-line bg-white py-1 pr-1 pl-2 text-xs text-ink-2"
              >
                <FileIcon width={14} height={14} className="shrink-0 text-brand" />
                <span className="truncate">{f.name}</span>
                <span className="fb-num shrink-0 text-ink-3">{formatSize(f.size)}</span>
                <button
                  type="button"
                  onClick={() => setFiles((prev) => prev.filter((x) => x.id !== f.id))}
                  aria-label={t.removeFile(f.name)}
                  className="rounded-sm p-0.5 text-ink-3 transition hover:bg-field hover:text-up"
                >
                  <CloseIcon width={14} height={14} />
                </button>
              </li>
            ))}
          </ul>
        )}

        <textarea
          ref={textareaRef}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            resize();
          }}
          onKeyDown={onKeyDown}
          rows={1}
          placeholder={t.placeholder}
          aria-label={t.messageLabel}
          className="block w-full resize-none bg-transparent px-4 pt-3 pb-1 text-base text-ink outline-none placeholder:text-ink-4"
        />

        <div className="flex flex-wrap items-center gap-1 px-2 pb-2">
          <input
            ref={fileInputRef}
            type="file"
            multiple
            hidden
            onChange={(e) => {
              addFiles(e.target.files);
              e.target.value = "";
            }}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={disabled}
            aria-label={t.addFile}
            title={t.addFile}
            className="flex size-9 items-center justify-center rounded-brand text-ink-2 transition hover:bg-field-hover hover:text-brand disabled:cursor-not-allowed disabled:text-ink-3 disabled:hover:bg-transparent"
          >
            <PaperclipIcon />
          </button>

          <ModelSelector value={model} onChange={onModelChange} disabled={disabled} lang={lang} t={t} />

          <button
            type="button"
            role="switch"
            aria-label={t.compilerSwitch}
            aria-checked={method === "llm_compiler"}
            disabled={disabled}
            onClick={() => onMethodChange(method === "llm_compiler" ? "general" : "llm_compiler")}
            className="inline-flex h-9 items-center gap-2 rounded-brand px-2 text-sm text-ink-2 transition hover:bg-field-hover disabled:cursor-not-allowed disabled:opacity-50"
          >
            <span>LLMCompiler</span>
            <span aria-hidden="true" className={`rounded-full px-2 py-0.5 text-xs font-medium ${method === "llm_compiler" ? "bg-brand text-white" : "bg-line text-ink-2"}`}>
              {method === "llm_compiler" ? t.compilerOn : t.compilerOff}
            </span>
          </button>

          <button
            type="submit"
            disabled={!canSend}
            className="ml-auto flex h-9 items-center gap-1.5 rounded-brand bg-brand-bright px-4 text-sm font-medium text-white transition hover:bg-brand-hover active:bg-brand-active disabled:cursor-not-allowed disabled:bg-line disabled:text-ink-2"
          >
            {t.send}
            <SendIcon width={16} height={16} />
          </button>
        </div>
      </div>

      <p className="mt-2 text-center text-xs text-ink-3">{t.disclaimer}</p>
    </form>
  );
}
