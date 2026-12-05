import type { Metadata } from "next";
import PdfSummaryApp from "@/components/services/PdfSummaryApp";

export const metadata: Metadata = {
  title: "研究报告摘要 | FinBot 智能服务",
  description: "上传一份 PDF 研究报告并生成 HTML 摘要。",
};

export default function PdfSummaryPage() {
  return <PdfSummaryApp />;
}
