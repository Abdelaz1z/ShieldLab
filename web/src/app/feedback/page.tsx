"use client";

import { useState } from "react";
import { useLang } from "@/lib/i18n";
import { feedbackEnabled, sendFeedback } from "@/lib/feedback";

const ROLES = ["physicist", "rso", "engineer", "student", "other"] as const;
const USED = ["calculator", "room", "sim"] as const;

export default function FeedbackPage() {
  const { t, lang } = useLang();
  const [rating, setRating] = useState<number | null>(null);
  const [hoverStar, setHoverStar] = useState<number | null>(null);
  const [role, setRole] = useState<string | null>(null);
  const [used, setUsed] = useState<string[]>([]);
  const [message, setMessage] = useState("");
  const [email, setEmail] = useState("");
  const [trap, setTrap] = useState("");
  const [state, setState] = useState<"idle" | "sending" | "sent" | "error" | "need">("idle");

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rating && !message.trim()) return setState("need");
    if (trap) return setState("sent"); // a bot filled the hidden field
    setState("sending");
    try {
      await sendFeedback({
        rating, role, used,
        message: message.trim().slice(0, 4000) || null,
        email: email.trim().slice(0, 200) || null,
        lang,
      });
      setState("sent");
    } catch {
      setState("error");
    }
  };

  const reset = () => {
    setRating(null); setRole(null); setUsed([]); setMessage(""); setEmail(""); setState("idle");
  };

  const chip = (on: boolean) =>
    `rounded-full border px-3.5 py-1.5 text-sm transition ${on ? "border-teal bg-teal text-white" : "border-line bg-white text-navy hover:border-teal"}`;

  return (
    <div className="bg-mist/60">
      <div className="mx-auto max-w-2xl px-5 py-12 lg:py-16">
        <div className="kicker">{t("fb_kicker")}</div>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">{t("fb_title")}</h1>
        <p className="mt-3 text-muted">{t("fb_sub")}</p>

        <div className="mt-8 rounded-3xl border border-line bg-white p-6 shadow-[0_1px_2px_rgba(16,42,67,0.04)] sm:p-8">
          {state === "sent" ? (
            <div className="py-10 text-center" data-testid="fb-thanks">
              <div className="mx-auto grid h-14 w-14 place-items-center rounded-full bg-pass-bg text-2xl text-pass">✓</div>
              <p className="mt-4 text-lg font-medium text-navy">{t("fb_thanks")}</p>
              <button onClick={reset} className="mt-6 text-sm font-medium text-teal hover:underline">{t("fb_again")}</button>
            </div>
          ) : !feedbackEnabled ? (
            <p className="py-10 text-center text-muted" data-testid="fb-closed">{t("fb_closed")}</p>
          ) : (
            <form onSubmit={submit} className="space-y-7" data-testid="fb-form">
              <fieldset>
                <legend className="label">{t("fb_rating")}</legend>
                <div className="mt-1 flex gap-1" dir="ltr" onMouseLeave={() => setHoverStar(null)}>
                  {[1, 2, 3, 4, 5].map((n) => (
                    <button
                      key={n}
                      type="button"
                      aria-label={`${n} / 5`}
                      onMouseEnter={() => setHoverStar(n)}
                      onClick={() => setRating(rating === n ? null : n)}
                      className={`text-3xl leading-none transition ${(hoverStar ?? rating ?? 0) >= n ? "text-amber-400" : "text-line"}`}
                    >
                      ★
                    </button>
                  ))}
                </div>
              </fieldset>

              <fieldset>
                <legend className="label">{t("fb_role")}</legend>
                <div className="mt-1 flex flex-wrap gap-2">
                  {ROLES.map((r) => (
                    <button key={r} type="button" className={chip(role === r)} onClick={() => setRole(role === r ? null : r)}>
                      {t(`fb_role_${r}`)}
                    </button>
                  ))}
                </div>
              </fieldset>

              <fieldset>
                <legend className="label">{t("fb_used")}</legend>
                <div className="mt-1 flex flex-wrap gap-2">
                  {USED.map((u) => (
                    <button
                      key={u}
                      type="button"
                      className={chip(used.includes(u))}
                      onClick={() => setUsed(used.includes(u) ? used.filter((x) => x !== u) : [...used, u])}
                    >
                      {t(`fb_used_${u}`)}
                    </button>
                  ))}
                </div>
              </fieldset>

              <label className="block">
                <span className="label">{t("fb_message")}</span>
                <textarea
                  className="field min-h-[140px] resize-y"
                  maxLength={4000}
                  placeholder={t("fb_message_ph")}
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                />
              </label>

              <label className="block">
                <span className="label">{t("fb_email")}</span>
                <input type="email" className="field" maxLength={200} dir="ltr" value={email} onChange={(e) => setEmail(e.target.value)} />
              </label>

              <input
                type="text" tabIndex={-1} autoComplete="off" aria-hidden className="hidden"
                value={trap} onChange={(e) => setTrap(e.target.value)} name="website"
              />

              <div className="flex flex-wrap items-center gap-4">
                <button
                  type="submit"
                  disabled={state === "sending"}
                  className="inline-flex h-11 items-center rounded-full bg-teal px-7 text-sm font-semibold text-white hover:bg-teal-2 disabled:opacity-70"
                >
                  {state === "sending" ? t("fb_sending") : t("fb_send")}
                </button>
                {state === "error" && <span className="text-sm text-fail">{t("fb_error")}</span>}
                {state === "need" && <span className="text-sm text-review">{t("fb_need")}</span>}
              </div>
              <p className="text-xs text-muted">{t("fb_privacy")}</p>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
