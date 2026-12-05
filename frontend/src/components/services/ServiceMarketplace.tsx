"use client";

import Image from "next/image";
import Link from "next/link";
import { useState } from "react";
import { FileIcon, SparkIcon } from "@/components/chat/icons";
import LogoutButton from "@/components/auth/LogoutButton";

type Language = "zh-CN" | "en";

const COPY = {
  "zh-CN": {
    title: "FinBot 智能服务",
    eyebrow: "FINBOT DIGITAL SERVICES",
    heading: "选择您需要的智能服务",
    intro: "面向投资研究与客户服务的专业智能工具。",
    chatTitle: "AI 智能助手",
    chatDescription: "咨询基金、市场策略与投资知识，并在持续对话中分析相关文件。",
    summaryTitle: "研究报告摘要",
    summaryDescription: "上传一份 PDF 研究报告，生成结构化的 HTML 摘要与重点洞察。",
    openChat: "进入智能助手",
    openSummary: "摘要研究报告",
    risk: "AI 生成内容仅供参考，不构成任何投资建议。投资涉及风险。",
  },
  en: {
    title: "FinBot Intelligent Services",
    eyebrow: "FINBOT DIGITAL SERVICES",
    heading: "Choose an intelligent service",
    intro: "Professional tools for investment research and client service.",
    chatTitle: "AI Assistant",
    chatDescription: "Ask about funds, market strategies and investment knowledge, with document analysis in an ongoing conversation.",
    summaryTitle: "Research PDF Summary",
    summaryDescription: "Upload one PDF research paper to generate a structured HTML summary and key insights.",
    openChat: "Open AI assistant",
    openSummary: "Summarise research PDF",
    risk: "AI-generated content is for reference only and does not constitute investment advice. Investment involves risks.",
  },
} as const;

export default function ServiceMarketplace() {
  const [language, setLanguage] = useState<Language>("zh-CN");
  const t = COPY[language];

  return (
    <div className="min-h-dvh bg-white">
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex h-16 max-w-[1440px] items-center gap-4 px-4 sm:px-6">
          <Image
            src="/brand/finbot-logo.svg"
            alt="FinBot"
            width={220}
            height={48}
            priority
            className="h-7 w-auto sm:h-8"
          />
          <span className="hidden h-6 w-px bg-line sm:block" />
          <span className="hidden text-md font-medium text-ink sm:block">{t.title}</span>
          <div className="ml-auto"><LogoutButton /></div>
          <div className="flex overflow-hidden rounded-brand border border-line" role="group" aria-label="Language">
            <button
              type="button"
              onClick={() => setLanguage("zh-CN")}
              aria-pressed={language === "zh-CN"}
              className={`h-9 px-3 text-sm transition ${language === "zh-CN" ? "bg-brand text-white" : "bg-white text-ink hover:bg-field-hover"}`}
            >
              简体
            </button>
            <button
              type="button"
              onClick={() => setLanguage("en")}
              aria-pressed={language === "en"}
              className={`h-9 px-3 text-sm transition ${language === "en" ? "bg-brand text-white" : "bg-white text-ink hover:bg-field-hover"}`}
            >
              EN
            </button>
          </div>
        </div>
      </header>

      <main>
        <section className="bg-brand-navy px-4 py-16 text-white sm:py-24">
          <div className="mx-auto max-w-[1280px]">
            <p className="text-sm font-medium tracking-[0.16em] text-white/90">{t.eyebrow}</p>
            <h1 className="mt-4 max-w-3xl text-3xl font-semibold sm:text-4xl">{t.heading}</h1>
            <p className="mt-5 max-w-2xl text-base text-white/90">{t.intro}</p>
          </div>
        </section>

        <section className="mx-auto grid max-w-[1280px] gap-5 px-4 py-12 sm:px-6 lg:grid-cols-2 lg:py-16">
          <ServiceCard
            icon={<SparkIcon width={28} height={28} />}
            title={t.chatTitle}
            description={t.chatDescription}
            action={t.openChat}
            href="/chat"
          />
          <ServiceCard
            icon={<FileIcon width={28} height={28} />}
            title={t.summaryTitle}
            description={t.summaryDescription}
            action={t.openSummary}
            href="/pdf-summary"
          />
        </section>
      </main>

      <footer className="bg-brand-navy px-4 py-5 text-center text-xs text-ink-disclaimer">
        {t.risk}
      </footer>
    </div>
  );
}

function ServiceCard({
  icon,
  title,
  description,
  action,
  href,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  action: string;
  href: string;
}) {
  return (
    <article className="border border-line bg-panel p-6 transition hover:border-brand hover:shadow-card sm:p-8">
      <div className="flex size-12 items-center justify-center rounded-brand bg-brand text-white">{icon}</div>
      <h2 className="fb-title-bar mt-7 text-2xl text-ink">{title}</h2>
      <p className="mt-5 min-h-12 max-w-xl text-base text-ink">{description}</p>
      <Link
        href={href}
        className="mt-8 inline-flex h-10 items-center rounded-brand bg-brand px-5 text-sm font-medium text-white transition hover:bg-brand-hover active:bg-brand-active"
      >
        {action}
        <span className="ml-2" aria-hidden="true">→</span>
      </Link>
    </article>
  );
}
