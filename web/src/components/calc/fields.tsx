"use client";

import { useEffect, useState, type ReactNode } from "react";

export function Section({ n, title, children, aside }: { n: string; title: string; children: ReactNode; aside?: ReactNode }) {
  return (
    <section className="rounded-2xl border border-line bg-white p-5 shadow-[0_1px_2px_rgba(16,42,67,0.04)]">
      <div className="mb-4 flex items-center gap-3">
        <span className="num grid h-7 w-7 place-items-center rounded-lg bg-navy text-xs font-semibold text-white">{n}</span>
        <h2 className="font-semibold">{title}</h2>
        {aside && <div className="ms-auto">{aside}</div>}
      </div>
      <div className="space-y-4">{children}</div>
    </section>
  );
}

export function NumberField({
  label, value, onChange, min, max, step = 1, suffix,
}: {
  label: string; value: number; onChange: (v: number) => void;
  min?: number; max?: number; step?: number; suffix?: string;
}) {
  // Keep the raw text so the user can type freely ("0.", "", "1e-3").
  const [text, setText] = useState(String(value));
  useEffect(() => {
    if (Number(text) !== value) setText(String(value));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value]);
  return (
    <label className="block">
      <span className="label">{label}</span>
      <div className="relative">
        <input
          className="field num pe-12"
          inputMode="decimal"
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            const v = Number(e.target.value);
            if (e.target.value.trim() !== "" && isFinite(v)) {
              onChange(Math.min(max ?? Infinity, Math.max(min ?? -Infinity, v)));
            }
          }}
          onBlur={() => setText(String(value))}
          type="number"
          step={step}
          min={min}
          max={max}
        />
        {suffix && <span className="num pointer-events-none absolute end-3 top-1/2 -translate-y-1/2 text-xs text-muted">{suffix}</span>}
      </div>
    </label>
  );
}

export function SelectField<T extends string | number>({
  label, value, options, onChange,
}: {
  label: string; value: T; options: { value: T; label: string }[]; onChange: (v: T) => void;
}) {
  return (
    <label className="block">
      <span className="label">{label}</span>
      <select
        className="field cursor-pointer"
        value={String(value)}
        onChange={(e) => {
          const o = options.find((x) => String(x.value) === e.target.value);
          if (o) onChange(o.value);
        }}
      >
        {options.map((o) => (
          <option key={String(o.value)} value={String(o.value)}>{o.label}</option>
        ))}
      </select>
    </label>
  );
}

export function Segmented<T extends string>({
  label, value, options, onChange,
}: {
  label?: string; value: T; options: { value: T; label: string }[]; onChange: (v: T) => void;
}) {
  return (
    <div>
      {label && <span className="label">{label}</span>}
      <div className="flex rounded-xl bg-mist p-1">
        {options.map((o) => (
          <button
            key={o.value}
            type="button"
            onClick={() => onChange(o.value)}
            className={`flex-1 rounded-lg px-3 py-2 text-sm transition ${
              value === o.value ? "bg-white font-medium text-navy shadow-sm" : "text-muted hover:text-navy"
            }`}
          >
            {o.label}
          </button>
        ))}
      </div>
    </div>
  );
}
