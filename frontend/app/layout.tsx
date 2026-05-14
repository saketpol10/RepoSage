import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "RepoSage — Ask your codebase anything",
  description: "AI-powered codebase onboarding assistant. Index any GitHub repo and get instant, cited answers.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#0a0a0f] text-slate-200 font-sans">
        {children}
      </body>
    </html>
  );
}
