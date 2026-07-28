// Tiny server-rendered HTML page for confirm / unsubscribe responses (the links
// in emails open these directly, so they need to be standalone HTML).

export function htmlPage(title: string, message: string): Response {
  const body = `<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${escapeHtml(title)} — The 5-Minute Investor</title></head>
<body style="margin:0;background:#0f172a;font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;">
  <div style="max-width:460px;margin:12vh auto;background:#fff;border-radius:16px;overflow:hidden;">
    <div style="background:#0d9488;padding:18px 26px;color:#ccfbf1;font-weight:700;letter-spacing:2px;text-transform:uppercase;font-size:12px;">
      The 5-Minute Investor
    </div>
    <div style="padding:30px 26px;color:#1e293b;">
      <h1 style="font-size:22px;margin:0 0 10px;">${escapeHtml(title)}</h1>
      <p style="font-size:15px;line-height:1.6;color:#475569;margin:0;">${escapeHtml(message)}</p>
      <p style="margin-top:24px;"><a href="/" style="color:#0d9488;text-decoration:none;font-weight:600;">← Back to the newsletter</a></p>
    </div>
  </div>
</body></html>`;
  return new Response(body, { headers: { "content-type": "text/html; charset=utf-8" } });
}

function escapeHtml(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
