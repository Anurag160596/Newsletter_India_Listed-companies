import { NextRequest } from "next/server";
import { supabaseAdmin } from "@/lib/supabase";
import { htmlPage } from "@/lib/pages";

export const runtime = "nodejs";

export async function GET(req: NextRequest) {
  const token = new URL(req.url).searchParams.get("token") ?? "";
  if (!token) {
    return htmlPage("Invalid link", "This confirmation link is missing its token.");
  }

  let db;
  try {
    db = supabaseAdmin();
  } catch (e) {
    console.error("[confirm] supabase config error", e);
    return htmlPage("Something went wrong", "Please try again in a little while.");
  }

  const { data, error } = await db
    .from("subscribers")
    .update({ status: "active", confirmed_at: new Date().toISOString() })
    .eq("confirm_token", token)
    .eq("status", "pending")
    .select("email")
    .maybeSingle();

  if (error) {
    console.error("[confirm] error", error);
    return htmlPage("Something went wrong", "Please try again in a little while.");
  }
  if (!data) {
    return htmlPage(
      "Link expired or already used",
      "This confirmation link is no longer valid. If you're not subscribed yet, please sign up again."
    );
  }

  return htmlPage(
    "You're in! 🎉",
    "Thanks for confirming. You'll get your first issue at 10 AM IST on the next market day."
  );
}
