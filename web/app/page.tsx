"use client";

import { useState } from "react";

export default function Home() {
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [website, setWebsite] = useState(""); // honeypot
  const [status, setStatus] = useState<"idle" | "loading" | "ok" | "err">("idle");
  const [msg, setMsg] = useState("");

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setStatus("loading");
    setMsg("");
    try {
      const res = await fetch("/api/subscribe", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, name, website }),
      });
      const data = await res.json();
      if (data.ok) {
        setStatus("ok");
        setMsg(data.message || "You're subscribed!");
        setEmail("");
        setName("");
      } else {
        setStatus("err");
        setMsg(data.error || "Something went wrong. Please try again.");
      }
    } catch {
      setStatus("err");
      setMsg("Network error. Please try again.");
    }
  }

  return (
    <main className="wrap">
      <span className="badge">The 5-Minute Investor</span>
      <h1>India&apos;s market news, explained in five minutes.</h1>
      <p className="lead">
        Every market morning at 10&nbsp;AM&nbsp;IST, we pick the one Indian stock making news
        and explain what happened, why it moved, and what it means — in plain English.
        Free. Built for retail investors.
      </p>

      <div className="card">
        <form onSubmit={onSubmit}>
          <input
            type="text"
            placeholder="Your name (optional)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            autoComplete="name"
          />
          <input
            type="email"
            placeholder="you@email.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            autoComplete="email"
          />
          {/* honeypot: real users never see or fill this */}
          <div className="hp" aria-hidden="true">
            <label>
              Do not fill this in
              <input
                type="text"
                tabIndex={-1}
                autoComplete="off"
                value={website}
                onChange={(e) => setWebsite(e.target.value)}
              />
            </label>
          </div>
          <button type="submit" disabled={status === "loading"}>
            {status === "loading" ? "Subscribing…" : "Get the free daily newsletter"}
          </button>
        </form>

        {msg && <p className={`msg ${status === "ok" ? "ok" : "err"}`}>{msg}</p>}
      </div>

      <ul className="points">
        <li>One company a day — the biggest newsworthy mover.</li>
        <li>Balanced bull vs bear read, plus a jargon buster.</li>
        <li>Double opt-in and one-click unsubscribe. No spam.</li>
      </ul>

      <p className="foot">
        Educational only — not financial advice. Markets carry risk; do your own research or
        consult a SEBI-registered advisor before investing.
      </p>
    </main>
  );
}
