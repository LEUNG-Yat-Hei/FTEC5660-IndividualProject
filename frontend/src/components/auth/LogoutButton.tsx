"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch } from "./api";

export default function LogoutButton() {
  const router = useRouter();
  const [error, setError] = useState(false);
  const [pending, setPending] = useState(false);

  async function logout() {
    setPending(true);
    setError(false);
    try {
      const response = await apiFetch("/api/auth/logout", { method: "POST" });
      if (!response.ok) throw new Error("Logout failed");
      router.replace("/login");
    } catch {
      setError(true);
      setPending(false);
    }
  }

  return (
    <div className="flex items-center gap-2">
      {error && <span role="alert" className="text-xs text-up">退出失败，请重试。</span>}
      <button type="button" onClick={logout} disabled={pending} className="text-sm text-brand hover:underline disabled:opacity-50">
        退出 / Log out
      </button>
    </div>
  );
}
