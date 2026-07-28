import { createClient, SupabaseClient } from "@supabase/supabase-js";

// Lazily-created, server-side Supabase client using the SERVICE ROLE key.
//
// It MUST be created lazily (not at module load): the Supabase client throws
// "supabaseUrl is required" when given an empty URL, which would crash the
// Next.js build's page-data collection step (env vars aren't present then).
// Creating it on first request means it only needs env at runtime.
//
// The service role key bypasses RLS, so this only ever runs inside API route
// handlers (runtime = "nodejs") — never in the browser.
let _client: SupabaseClient | null = null;

export function supabaseAdmin(): SupabaseClient {
  if (_client) return _client;
  const url = process.env.SUPABASE_URL;
  const key = process.env.SUPABASE_SERVICE_ROLE_KEY;
  if (!url || !key) {
    throw new Error("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set.");
  }
  _client = createClient(url, key, {
    auth: { persistSession: false, autoRefreshToken: false },
  });
  return _client;
}
