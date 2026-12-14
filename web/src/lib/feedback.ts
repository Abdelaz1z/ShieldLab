// Visitor feedback goes straight to a Supabase table (see web/supabase/feedback.sql) through its
// REST API with the project's public key: row-level security lets visitors insert and nothing else.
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
  const res = await fetch(`${URL_}/rest/v1/shieldlab_feedback`, {
    method: "POST",
    headers: {
      apikey: KEY!,
      Authorization: `Bearer ${KEY}`,
      "Content-Type": "application/json",
      Prefer: "return=minimal",
    },
    body: JSON.stringify(f),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
}
