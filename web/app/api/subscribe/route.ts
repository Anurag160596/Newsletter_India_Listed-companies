import { NextRequest, NextResponse } from "next/server";
import { supabaseAdmin } from "@/lib/supabase";
import { sendEmail, confirmEmailHtml } from "@/lib/email";

export const runtime = "nodejs";

function isEmail(e: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e);
}

export async function POST(req: NextRequest) {
  let body: Record<string, unknown> = {};
  try {
    body = await req.json();
  } catch {
    /* empty / invalid body handled below */
  }

  const email = String(body.email ?? "").trim().toLowerCase();
  const name = String(body.name ?? "").trim().slice(0, 120);
  const honeypot = String(body.website ?? "").trim(); // hidden field; bots fill it

  // Silently accept and drop obvious bots (don't tell them they were caught).
  if (honeypot) return NextResponse.json({ ok: true, message: "Thanks!" });

  if (!isEmail(email)) {
    return NextResponse.json({ ok: false, error: "Please enter a valid email address." }, { status: 400 });
  }

  const origin = process.env.SITE_URL || new URL(req.url).origin;

  let db;
  try {
    db = supabaseAdmin();
  } catch (e) {
    console.error("[subscribe] supabase config error", e);
    return NextResponse.json({ ok: false, error: "Server is not configured yet." }, { status: 500 });
  }

  const { data: existing, error: selErr } = await db
    .from("subscribers")
    .select("id,status")
    .eq("email", email)
    .maybeSingle();

  if (selErr) {
    console.error("[subscribe] select error", selErr);
    return NextResponse.json({ ok: false, error: "Something went wrong. Please try again." }, { status: 500 });
  }

  let confirmToken: string;

  if (existing) {
    if (existing.status === "active") {
      return NextResponse.json({ ok: true, message: "You're already subscribed 🎉" });
    }
    // pending or previously unsubscribed -> reset to pending with a fresh token
    const { data, error } = await db
      .from("subscribers")
      .update({ status: "pending", name, confirm_token: crypto.randomUUID(), unsubscribed_at: null })
      .eq("id", existing.id)
      .select("confirm_token")
      .single();
    if (error || !data) {
      console.error("[subscribe] update error", error);
      return NextResponse.json({ ok: false, error: "Something went wrong. Please try again." }, { status: 500 });
    }
    confirmToken = data.confirm_token;
  } else {
    const { data, error } = await db
      .from("subscribers")
      .insert({ email, name, status: "pending" })
      .select("confirm_token")
      .single();
    if (error || !data) {
      console.error("[subscribe] insert error", error);
      return NextResponse.json({ ok: false, error: "Something went wrong. Please try again." }, { status: 500 });
    }
    confirmToken = data.confirm_token;
  }

  const confirmUrl = `${origin}/api/confirm?token=${confirmToken}`;
  await sendEmail(email, "Confirm your subscription — The 5-Minute Investor", confirmEmailHtml(confirmUrl));

  return NextResponse.json({ ok: true, message: "Almost there! Check your inbox to confirm your subscription." });
}
