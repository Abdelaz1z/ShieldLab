// Visitor feedback goes to Supabase (see web/supabase/feedback.sql) through one database function,
// public.shieldlab_submit_feedback, with the project's publishable key. The rows live in their own
// `shieldlab` schema, which the API does not expose: visitors can add a review and read nothing.
const URL_ = process.env.NEXT_PUBLIC_SUPABASE_URL;
const KEY = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

export const feedbackEnabled = Boolean(URL_ && KEY);

export type Feedback = {
  rating: number | null;
  role: string | null;
  used: string[];
  message: string | null;
  email: string | null;
  lang: "en" | "ar";
};

export async function sendFeedback(f: Feedback): Promise<void> {
  if (!feedbackEnabled) throw new Error("feedback is not configured");
  const res = await fetch(`${URL_}/rest/v1/rpc/shieldlab_submit_feedback`, {
    method: "POST",
    headers: { apikey: KEY!, "Content-Type": "application/json" },
    body: JSON.stringify({
      p_rating: f.rating, p_role: f.role, p_used: f.used,
      p_message: f.message, p_email: f.email, p_lang: f.lang,
    }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
}
