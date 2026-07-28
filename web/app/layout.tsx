import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "The 5-Minute Investor — Daily India stock newsletter",
  description:
    "Every market morning, one Indian stock's news explained in plain English for retail investors. Free. Not financial advice.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
