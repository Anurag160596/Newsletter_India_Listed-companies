import { NextRequest } from "next/server";
import { supabaseAdmin } from "@/lib/supabase";
import { htmlPage } from "@/lib/pages";

export const runtime = "nodejs";

export async function GET(req: NextRequest) {
  const token = new URL(req.url).searchParams.get("token") ?? "";
  if (!token) {
    return htmlPage("Invalid link", "This unsubscribe link is missing its token.");
  }

  let db;
  try {
    db = supabaseAdmin();
  } catch (e) {
    console.error("[unsubscribe] supabase config error", e);
    return htmlPage("Something went wrong", "Please try again in a little while.");
  }

  const { data, error } = await db
    .from("subscribers")
    .update({ status: "unsubscribed", unsubscribed_at: new Date().toISOString() })
    .eq("unsubscribe_token", token)
    .neq("status", "unsubscribed")
    .select("email")
    .maybeSingle();

  if (error) {
    console.error("[unsubscribe] error", error);
    return htmlPage("Something went wrong", "Please try again in a little while.");
  }

  // Whether or not a row matched, show a confirming message (idempotent + avoids
  // leaking whether an address was on the list).
  return htmlPage(
    "You've been unsubscribed",
    "You won't receive any more emails from The 5-Minute Investor. You can resubscribe anytime."
  );
}
