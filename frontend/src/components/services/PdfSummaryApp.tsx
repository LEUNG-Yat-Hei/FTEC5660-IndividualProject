"use client";

import Image from "next/image";
import Link from "next/link";
import {
  useRef,
  useState,
  type ChangeEvent,
  type Dispatch,
  type FormEvent,
  type SetStateAction,
} from "react";
import { CloseIcon, FileIcon } from "@/components/chat/icons";
import { apiFetch } from "@/components/auth/api";
import LogoutButton from "@/components/auth/LogoutButton";

interface SummaryCompleteEvent {
  type: "complete";
  html: string;
}

interface ToolCallEvent {
  type: "tool_call";
  tool_name: string;
  status?: "started" | "completed";
}

interface ErrorEvent {
  type: "error";
  message: string;
}

type SummaryEvent = SummaryCompleteEvent | ToolCallEvent | ErrorEvent;

interface ToolActivity {
  name: string;
  status: "active" | "completed";
}

const toolLabels: Record<string, string> = {
  ReadPDF: "读取 PDF 内容",
  ReadImage: "分析报告图片",
  CreateChart: "生成图表",
};

export default function PdfSummaryApp() {
  const [file, setFile] = useState<File | null>(null);
  const [summaryHtml, setSummaryHtml] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [tools, setTools] = useState<ToolActivity[]>([]);
  const inputRef = useRef<HTMLInputElement>(null);

  function selectFile(nextFile: File | null) {
    setError(null);
    setSummaryHtml(null);
    setTools([]);
    if (!nextFile) return;
    if (nextFile.type !== "application/pdf" && !nextFile.name.toLowerCase().endsWith(".pdf")) {
      setFile(null);
      setError("请只上传 PDF 文件。");
      return;
    }

    setFile(nextFile);
  }

  function onFileChange(event: ChangeEvent<HTMLInputElement>) {
    selectFile(event.target.files?.[0] ?? null);
    event.target.value = "";
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!file || pending) return;

    setPending(true);
    setError(null);
    setSummaryHtml(null);
    setTools([]);
    const formData = new FormData();
    formData.append("file", file, file.name);

    try {
      const response = await apiFetch("/api/services/pdf-summary", {
        method: "POST",
        body: formData,
        cache: "no-store",
      });
      if (!response.ok) {
        throw new Error(`PDF summary request failed with status ${response.status}`);
      }
      if (!response.body) {
        throw new Error("PDF summary response did not include a stream.");
      }

      await consumeEventStream(response.body, (eventData) => {
        const event = parseSummaryEvent(eventData);
        if (event.type === "tool_call") {
          updateToolActivity(event, setTools);
          return;
        }
        if (event.type === "error") {
          throw new Error(event.message);
        }
        if (!event.html) {
          throw new Error("PDF summary API returned no HTML summary.");
        }

        setTools((currentTools) =>
          currentTools.map((tool) => ({ ...tool, status: "completed" })),
        );
        setSummaryHtml(event.html);
      });
    } catch (requestError) {
      console.error("PDF summary request failed.", requestError);
      setError("生成摘要时出现错误，请稍后重试。");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="min-h-dvh bg-white">
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex h-16 max-w-[1440px] items-center gap-4 px-4 sm:px-6">
          <Link href="/" aria-label="返回服务中心">
            <Image
              src="/brand/finbot-logo.svg"
              alt="FinBot"
              width={220}
              height={48}
              priority
              className="h-7 w-auto sm:h-8"
            />
          </Link>
          <span className="hidden h-6 w-px bg-line sm:block" />
          <span className="hidden text-md font-medium text-ink sm:block">研究报告摘要</span>
          <Link href="/" className="ml-auto text-sm font-medium text-brand transition hover:text-brand-hover">
            服务中心
          </Link>
          <LogoutButton />
        </div>
      </header>

      <main className="mx-auto max-w-[1280px] px-4 py-10 sm:px-6 lg:py-14">
        <div className="max-w-3xl">
          <p className="text-sm font-medium tracking-[0.16em] text-brand">RESEARCH PDF SUMMARY</p>
          <h1 className="fb-title-bar mt-3 text-3xl text-ink sm:text-4xl">研究报告摘要</h1>
          <p className="mt-5 text-base text-ink">
            上传一份 PDF 研究报告，系统将提取重点内容并生成可阅读的 HTML 摘要。
          </p>
        </div>

        <form onSubmit={submit} className="mt-10 max-w-3xl border border-line bg-panel p-5 sm:p-7">
          <input ref={inputRef} type="file" accept="application/pdf,.pdf" hidden onChange={onFileChange} />
          {file ? (
            <div className="flex items-center gap-3 border border-line bg-white p-4">
              <FileIcon width={24} height={24} className="shrink-0 text-brand" />
              <span className="min-w-0 flex-1 truncate text-sm font-medium text-ink">{file.name}</span>
              <span className="fb-num shrink-0 text-xs text-ink">{formatSize(file.size)}</span>
              <button
                type="button"
                onClick={() => setFile(null)}
                disabled={pending}
                aria-label="移除文件"
                className="p-1 text-ink transition hover:bg-field-hover hover:text-up disabled:cursor-not-allowed"
              >
                <CloseIcon width={18} height={18} />
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => inputRef.current?.click()}
              disabled={pending}
              className="flex min-h-44 w-full flex-col items-center justify-center border border-dashed border-brand bg-white px-6 text-center transition hover:bg-brand-tint disabled:cursor-not-allowed"
            >
              <FileIcon width={32} height={32} className="text-brand" />
              <span className="mt-4 text-base font-medium text-ink">选择一份 PDF 研究报告</span>
              <span className="mt-1 text-sm text-ink">仅支持单个 PDF 文件</span>
            </button>
          )}

          {error && <p role="alert" className="mt-4 border border-up bg-up/10 px-4 py-3 text-sm text-up">{error}</p>}

          <div className="mt-5 flex flex-wrap items-center gap-4">
            <button
              type="button"
              onClick={() => inputRef.current?.click()}
              disabled={pending}
              className="h-10 rounded-brand border-2 border-brand px-5 text-sm font-medium text-brand transition hover:bg-brand hover:text-white disabled:cursor-not-allowed disabled:border-line disabled:text-ink"
            >
              更换文件
            </button>
            <button
              type="submit"
              disabled={!file || pending}
              className="h-10 rounded-brand bg-brand px-5 text-sm font-medium text-white transition hover:bg-brand-hover active:bg-brand-active disabled:cursor-not-allowed disabled:bg-line disabled:text-ink"
            >
              {pending ? "正在生成摘要…" : "生成摘要"}
            </button>
          </div>
        </form>

        {pending && (
          <section aria-live="polite" className="mt-8 max-w-3xl border border-line bg-panel p-5 sm:p-6">
            <p className="text-md font-semibold text-ink">正在处理研究报告</p>
            {tools.length > 0 ? (
              <ol className="mt-4 space-y-3">
                {tools.map((tool, index) => (
                  <li key={`${tool.name}-${index}`} className="flex items-center gap-3 text-sm text-ink">
                    <span
                      className={`h-2.5 w-2.5 rounded-full ${
                        tool.status === "active" ? "animate-pulse bg-accent" : "bg-brand"
                      }`}
                      aria-hidden="true"
                    />
                    <span>{getToolLabel(tool.name)}</span>
                    <span className="ml-auto text-xs font-medium">
                      {tool.status === "active" ? "正在使用" : "已完成"}
                    </span>
                  </li>
                ))}
              </ol>
            ) : (
              <div className="fb-typing mt-4 flex items-center gap-1 text-brand" aria-label="正在启动智能助手">
                <span>●</span>
                <span>●</span>
                <span>●</span>
              </div>
            )}
          </section>
        )}

        {summaryHtml && (
          <section className="mt-12">
            <h2 className="fb-title-bar text-2xl text-ink">摘要结果</h2>
            <div className="mt-6 border border-line bg-white p-2 shadow-soft sm:p-4">
              <iframe
                title="PDF research summary"
                srcDoc={summaryHtml}
                sandbox="allow-scripts"
                className="min-h-[720px] w-full border-0"
              />
            </div>
          </section>
        )}
      </main>
    </div>
  );
}

function formatSize(bytes: number) {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

async function consumeEventStream(
  stream: ReadableStream<Uint8Array>,
  onEvent: (data: string) => void,
) {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });

      const events = buffer.split(/\r?\n\r?\n/);
      buffer = events.pop() ?? "";
      for (const rawEvent of events) {
        const data = rawEvent
          .split(/\r?\n/)
          .filter((line) => line.startsWith("data:"))
          .map((line) => line.slice(5).trimStart())
          .join("\n");
        if (data) onEvent(data);
      }

      if (done) break;
    }

    if (buffer.trim()) {
      const data = buffer
        .split(/\r?\n/)
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(5).trimStart())
        .join("\n");
      if (data) onEvent(data);
    }
  } finally {
    reader.releaseLock();
  }
}

function parseSummaryEvent(data: string): SummaryEvent {
  const parsed: unknown = JSON.parse(data);
  if (!isRecord(parsed) || typeof parsed.type !== "string") {
    throw new Error("PDF summary API returned an invalid stream event.");
  }

  if (parsed.type === "tool_call" && typeof parsed.tool_name === "string") {
    return {
      type: "tool_call",
      tool_name: parsed.tool_name,
      status: parsed.status === "completed" ? "completed" : "started",
    };
  }
  if (parsed.type === "complete" && typeof parsed.html === "string") {
    return { type: "complete", html: parsed.html };
  }
  if (parsed.type === "error" && typeof parsed.message === "string") {
    return { type: "error", message: parsed.message };
  }

  throw new Error("PDF summary API returned an invalid stream event.");
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object";
}

function updateToolActivity(
  event: ToolCallEvent,
  setTools: Dispatch<SetStateAction<ToolActivity[]>>,
) {
  setTools((currentTools) => {
    if (event.status === "completed") {
      return currentTools.map((tool) =>
        tool.name === event.tool_name ? { ...tool, status: "completed" } : tool,
      );
    }

    return [...currentTools, { name: event.tool_name, status: "active" }];
  });
}

function getToolLabel(toolName: string) {
  return toolLabels[toolName] ?? toolName;
}
