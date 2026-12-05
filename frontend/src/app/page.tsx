import type { Metadata } from "next";
import ServiceMarketplace from "@/components/services/ServiceMarketplace";

export const metadata: Metadata = {
  title: "FinBot 智能服务",
  description: "FinBot 智能金融服务中心",
};

export default function Home() {
  return <ServiceMarketplace />;
}
