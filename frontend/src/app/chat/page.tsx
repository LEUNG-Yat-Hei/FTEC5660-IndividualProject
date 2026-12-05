import type { Metadata } from "next";
import ChatApp from "@/components/chat/ChatApp";

export const metadata: Metadata = {
  title: "FinBot AI 智能助手",
  description: "FinBot 人工智能金融助手",
};

export default function ChatPage() {
  return <ChatApp />;
}
