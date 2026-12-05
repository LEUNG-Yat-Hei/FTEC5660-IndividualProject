"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { apiFetch } from "./api";

export default function AuthGate({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  if (pathname === "/login") return children;
  return <ProtectedContent key={pathname}>{children}</ProtectedContent>;
}

function ProtectedContent({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");

  useEffect(() => {
    let active = true;
    function onUnauthorized() {
      router.replace("/login");
    }
    window.addEventListener("finbot:unauthorized", onUnauthorized);
    async function checkSession() {
      try {
        const response = await apiFetch("/api/auth/me", { cache: "no-store" });
        if (!active) return;
        if (response.status === 401) {
          router.replace("/login");
        } else if (response.ok) {
          setStatus("ready");
        } else {
          setStatus("error");
        }
      } catch {
        if (active) setStatus("error");
      }
    }
    void checkSession();
    return () => {
      active = false;
      window.removeEventListener("finbot:unauthorized", onUnauthorized);
    };
  }, [router]);

  if (status === "loading") return <p className="p-8 text-ink">正在检查登录状态…</p>;
  if (status === "error") {
    return (
      <div role="alert" className="p-8 text-ink">
        无法连接服务器以检查登录状态。请确认后端已启动。
        <button type="button" className="ml-3 text-brand underline" onClick={() => window.location.reload()}>
          重试
        </button>
      </div>
    );
  }
  return children;
}
