"use client";

import Image from "next/image";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { apiFetch } from "@/components/auth/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    setPending(true);
    setError("");
    try {
      const response = await apiFetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim() }),
      });
      if (response.status === 422) {
        setError("请输入有效的邮箱地址。 / Enter a valid email address.");
        return;
      }
      if (!response.ok) throw new Error("Login failed");
      router.replace("/");
    } catch {
      setError("无法登录，请确认后端已启动后重试。 / Unable to sign in. Please try again.");
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="flex min-h-dvh items-center justify-center bg-panel px-4 py-12">
      <div className="w-full max-w-md rounded-brand border border-line bg-white p-8 shadow-soft">
        <Image src="/brand/finbot-logo.svg" alt="FinBot" width={220} height={48} priority className="h-10 w-auto" />
        <h1 className="mt-8 text-2xl font-semibold text-ink">登录 FinBot / Sign in</h1>
        <p className="mt-3 text-sm text-ink-2">输入邮箱即可登录，首次登录将自动创建账户。<br />Enter your email to sign in or create an account.</p>
        <form onSubmit={submit} className="mt-6">
          <label htmlFor="email" className="block text-sm font-medium text-ink">邮箱 / Email</label>
          <input
            id="email"
            type="email"
            autoComplete="email"
            required
            maxLength={320}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className="mt-2 h-11 w-full rounded-brand border border-line bg-white px-3 text-ink focus:border-brand focus:outline-none"
          />
          {error && <p role="alert" className="mt-3 text-sm text-up">{error}</p>}
          <button type="submit" disabled={pending} className="mt-5 h-11 w-full rounded-brand bg-brand font-medium text-white hover:bg-brand-hover disabled:opacity-50">
            {pending ? "登录中… / Signing in…" : "继续 / Continue"}
          </button>
        </form>
        <p className="mt-6 text-xs text-ink-2">
          仅供演示：邮箱未经验证，任何知道该邮箱的人均可访问其对话。请勿输入敏感信息。
          <br />Demo only: email is not verified. Anyone who knows an email can access its conversations. Do not enter sensitive information.
        </p>
      </div>
    </main>
  );
}
