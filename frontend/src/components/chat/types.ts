import type { Lang } from "./i18n";

export type Role = "user" | "assistant";
export type ChatMethod = "general" | "llm_compiler";
export type HighchartsProduct = "core" | "stock" | "maps" | "gantt";

export interface Attachment {
  id: string;
  name: string;
  size: number;
  file?: File;
}

export interface ChartArtifact {
  title: string;
  product: HighchartsProduct;
  config: Record<string, unknown>;
}

export interface Message {
  id: string;
  role: Role;
  content: string;
  attachments: Attachment[];
  charts?: ChartArtifact[];
  model?: string;
  createdAt: number;
}

export interface Conversation {
  id: string;
  title: string;
  updated_at: string;
}

export interface ModelOption {
  id: string;
  label: string;
  description: Record<Lang, string>;
}

// Placeholder list; replace with whatever the backend actually exposes.
export const MODELS: ModelOption[] = [
  {
    id: "claude-sonnet-5-5",
    label: "Sonnet 5.5",
    description: { "zh-CN": "速度与深度兼顾", en: "Balanced speed and depth" },
  },
  {
    id: "claude-opus-5-5",
    label: "Opus 5.5",
    description: { "zh-CN": "分析最深入，速度较慢", en: "Deepest analysis, slower" },
  },
  {
    id: "claude-haiku-5-5",
    label: "Haiku 5.5",
    description: { "zh-CN": "响应最快", en: "Fastest responses" },
  },
];
