"use client";

import { useEffect, useRef, useState } from "react";
import type { Dict, Lang } from "./i18n";
import { CheckIcon, ChevronDownIcon, SparkIcon } from "./icons";
import { MODELS } from "./types";

interface Props {
  value: string;
  onChange: (id: string) => void;
  disabled?: boolean;
  lang: Lang;
  t: Dict;
}

export default function ModelSelector({ value, onChange, disabled, lang, t }: Props) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const current = MODELS.find((m) => m.id === value) ?? MODELS[0];

  useEffect(() => {
    if (!open) return;
    const onPointer = (e: PointerEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={rootRef} className="relative">
      <button
        type="button"
        disabled={disabled}
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="listbox"
        aria-expanded={open}
        title={t.chooseModel}
        className="flex h-9 items-center gap-1.5 rounded-brand px-2.5 text-sm text-ink-2 transition hover:bg-field-hover hover:text-brand disabled:cursor-not-allowed disabled:text-ink-3 disabled:hover:bg-transparent"
      >
        <SparkIcon width={16} height={16} className="text-brand" />
        <span className="font-medium">{current.label}</span>
        <ChevronDownIcon width={16} height={16} className={open ? "rotate-180 transition" : "transition"} />
      </button>

      {open && (
        <ul
          role="listbox"
          aria-label={t.chooseModel}
          className="absolute bottom-full left-0 z-20 mb-2 w-64 overflow-hidden rounded-brand border border-line bg-white py-1 shadow-float"
        >
          {MODELS.map((m) => {
            const selected = m.id === current.id;
            return (
              <li key={m.id} role="option" aria-selected={selected}>
                <button
                  type="button"
                  onClick={() => {
                    onChange(m.id);
                    setOpen(false);
                  }}
                  className={`flex w-full items-start gap-3 border-l-[3px] px-3 py-2.5 text-left transition hover:bg-brand-tint ${
                    selected                     ? "border-accent bg-brand-tint" : "border-transparent"
                  }`}
                >
                  <span className="flex-1">
                    <span className={`block text-sm font-medium ${selected ? "text-brand" : "text-ink"}`}>{m.label}</span>
                    <span className="block text-xs text-ink-3">{m.description[lang]}</span>
                  </span>
                  {selected && <CheckIcon width={16} height={16} className="mt-0.5 text-brand" />}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
