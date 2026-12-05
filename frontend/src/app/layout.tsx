import type { Metadata } from "next";
import AuthGate from "@/components/auth/AuthGate";
import "./globals.css";

export const metadata: Metadata = {
  title: "FinBot AI 智能助手",
  description: "FinBot 人工智能金融助手",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="zh-CN" className="h-full antialiased">
      <body className="h-full"><AuthGate>{children}</AuthGate></body>
    </html>
  );
}
