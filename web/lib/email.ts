// Minimal Resend sender (via fetch — no SDK dependency). Used for the
// double-opt-in confirmation email. If RESEND_API_KEY isn't set, we log and
// no-op so local dev / preview deploys don't crash.

const FROM_NAME = process.env.FROM_NAME || "The 5-Minute Investor";
const FROM_EMAIL = process.env.FROM_EMAIL || "newsletter@example.com";

export async function sendEmail(to: string, subject: string, html: string): Promise<boolean> {
  const key = process.env.RESEND_API_KEY;
  if (!key) {
    console.warn("[email] RESEND_API_KEY not set — skipping send to", to);
    return false;
  }
  try {
    const res = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${key}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        from: `${FROM_NAME} <${FROM_EMAIL}>`,
        to,
        subject,
        html,
      }),
    });
    if (!res.ok) {
      console.error("[email] Resend failed", res.status, await res.text());
      return false;
    }
    return true;
  } catch (e) {
    console.error("[email] Resend error", e);
    return false;
  }
}

export function confirmEmailHtml(confirmUrl: string): string {
  return `
  <div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;background:#0f172a;padding:24px;">
    <div style="max-width:520px;margin:0 auto;background:#fff;border-radius:14px;overflow:hidden;">
      <div style="background:#0d9488;padding:20px 26px;color:#ccfbf1;font-weight:700;letter-spacing:2px;text-transform:uppercase;font-size:13px;">
        The 5-Minute Investor
      </div>
      <div style="padding:26px;color:#1e293b;font-size:15px;line-height:1.6;">
        <p>Thanks for signing up! Please confirm your email to start receiving the
        daily plain-English explainer on India's most newsworthy stock.</p>
        <p style="text-align:center;margin:26px 0;">
          <a href="${confirmUrl}" style="background:#0d9488;color:#fff;text-decoration:none;
             padding:12px 22px;border-radius:8px;font-weight:700;display:inline-block;">
             Confirm my subscription
          </a>
        </p>
        <p style="font-size:13px;color:#64748b;">If you didn't sign up, you can ignore this email —
        you won't be added.</p>
      </div>
    </div>
  </div>`;
}
