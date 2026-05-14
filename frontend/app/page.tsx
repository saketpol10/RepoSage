"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { isLoggedIn } from "@/lib/auth";

const features = [
  {
    icon: "⚡",
    title: "Index in seconds",
    desc: "Paste any public GitHub URL. We fetch every file, chunk it intelligently, and embed it into a vector store — ready to query.",
  },
  {
    icon: "💬",
    title: "Ask in plain English",
    desc: "No query languages, no grep patterns. Just ask questions like you'd ask a senior engineer who knows the whole codebase.",
  },
  {
    icon: "📍",
    title: "Cited answers",
    desc: "Every response references the exact file and line numbers it was derived from. No hallucinations, no guessing.",
  },
];

const steps = [
  { n: "01", title: "Paste a GitHub URL", desc: "Any public repo — drop the URL and hit Index." },
  { n: "02", title: "Ask your question", desc: "Type anything: architecture, a function, a flow, a bug." },
  { n: "03", title: "Get cited answers", desc: "Streamed markdown with file:line references baked in." },
];

export default function LandingPage() {
  const router = useRouter();

  useEffect(() => {
    if (isLoggedIn()) router.replace("/dashboard");
  }, [router]);

  return (
    <div className="min-h-screen flex flex-col">
      {/* Navbar */}
      <header className="sticky top-0 z-50 border-b border-white/5 bg-[#0a0a0f]/80 backdrop-blur-md">
        <div className="max-w-6xl mx-auto px-6 h-14 flex items-center justify-between">
          <div className="flex items-center gap-2 font-bold text-lg">
            <span className="text-indigo-400 text-xl">⬡</span>
            RepoSage
          </div>
          <div className="flex items-center gap-3">
            <Link
              href="/login"
              className="text-sm text-zinc-400 hover:text-white transition-colors px-3 py-1.5"
            >
              Sign in
            </Link>
            <Link
              href="/signup"
              className="text-sm bg-indigo-600 hover:bg-indigo-500 transition-colors rounded-lg px-4 py-1.5 font-medium"
            >
              Get started
            </Link>
          </div>
        </div>
      </header>

      <main className="flex-1">
        {/* Hero */}
        <section className="relative overflow-hidden">
          {/* Background glow */}
          <div className="absolute inset-0 -z-10">
            <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[800px] h-[500px] bg-indigo-600/10 rounded-full blur-3xl" />
          </div>

          <div className="max-w-4xl mx-auto px-6 pt-24 pb-16 text-center space-y-6">
            <div className="inline-flex items-center gap-2 text-xs font-medium bg-indigo-500/10 border border-indigo-500/20 text-indigo-300 px-3 py-1.5 rounded-full">
              <span className="w-1.5 h-1.5 rounded-full bg-indigo-400 animate-pulse" />
              AI-powered code understanding
            </div>

            <h1 className="text-5xl sm:text-6xl font-bold tracking-tight leading-tight">
              Ask your codebase{" "}
              <span className="gradient-text">anything</span>
            </h1>

            <p className="text-lg text-zinc-400 max-w-xl mx-auto leading-relaxed">
              Index any GitHub repo in seconds. Ask questions in plain English.
              Get answers cited with the exact file and line numbers.
            </p>

            <div className="flex items-center justify-center gap-3 pt-2">
              <Link
                href="/signup"
                className="bg-indigo-600 hover:bg-indigo-500 transition-colors rounded-lg px-6 py-2.5 text-sm font-semibold glow"
              >
                Get started free
              </Link>
              <Link
                href="/login"
                className="glass rounded-lg px-6 py-2.5 text-sm font-medium text-zinc-300 hover:text-white transition-colors"
              >
                Sign in →
              </Link>
            </div>

            {/* Mock chat */}
            <div className="mt-12 glass rounded-2xl p-5 text-left max-w-2xl mx-auto glow">
              <div className="flex items-center gap-2 mb-4">
                <div className="w-3 h-3 rounded-full bg-red-500/60" />
                <div className="w-3 h-3 rounded-full bg-yellow-500/60" />
                <div className="w-3 h-3 rounded-full bg-green-500/60" />
                <span className="ml-2 text-xs text-zinc-500 font-mono">reposage — chat</span>
              </div>
              <div className="space-y-4 text-sm">
                <div className="flex gap-3">
                  <span className="text-zinc-500 font-mono mt-0.5">›</span>
                  <p className="text-zinc-300">How does authentication work in this repo?</p>
                </div>
                <div className="flex gap-3">
                  <span className="text-indigo-400 font-mono mt-0.5">⬡</span>
                  <div className="space-y-1.5 text-zinc-400">
                    <p>Authentication is handled via JWT tokens. When a user logs in, the server generates a signed token using the <code className="text-indigo-300 bg-indigo-400/10 px-1 rounded text-xs">SECRET_KEY</code> env variable.</p>
                    <div className="flex flex-wrap gap-2 pt-1">
                      {["app/core/security.py:34", "app/api/auth.py:18", "app/models/models.py:12"].map(ref => (
                        <span key={ref} className="text-xs font-mono bg-white/5 border border-white/10 px-2 py-0.5 rounded text-indigo-300">
                          📍 {ref}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Features */}
        <section className="max-w-5xl mx-auto px-6 py-20">
          <div className="text-center mb-12 space-y-2">
            <h2 className="text-2xl font-bold">Everything you need to onboard faster</h2>
            <p className="text-zinc-400 text-sm">From zero to productive in minutes, not days.</p>
          </div>
          <div className="grid sm:grid-cols-3 gap-5">
            {features.map((f) => (
              <div key={f.title} className="glass rounded-2xl p-6 space-y-3 hover:border-indigo-500/30 transition-colors">
                <span className="text-2xl">{f.icon}</span>
                <h3 className="font-semibold">{f.title}</h3>
                <p className="text-sm text-zinc-400 leading-relaxed">{f.desc}</p>
              </div>
            ))}
          </div>
        </section>

        {/* How it works */}
        <section className="border-t border-white/5 py-20">
          <div className="max-w-4xl mx-auto px-6">
            <div className="text-center mb-12 space-y-2">
              <h2 className="text-2xl font-bold">How it works</h2>
              <p className="text-zinc-400 text-sm">Three steps to understanding any codebase.</p>
            </div>
            <div className="grid sm:grid-cols-3 gap-8">
              {steps.map((s) => (
                <div key={s.n} className="space-y-3">
                  <span className="text-4xl font-bold gradient-text">{s.n}</span>
                  <h3 className="font-semibold">{s.title}</h3>
                  <p className="text-sm text-zinc-400 leading-relaxed">{s.desc}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* CTA */}
        <section className="py-20 px-6">
          <div className="max-w-2xl mx-auto text-center space-y-5 glass rounded-3xl p-12 glow">
            <h2 className="text-3xl font-bold">Ready to explore your codebase?</h2>
            <p className="text-zinc-400">Free to use. No credit card required.</p>
            <Link
              href="/signup"
              className="inline-block bg-indigo-600 hover:bg-indigo-500 transition-colors rounded-lg px-8 py-3 font-semibold"
            >
              Get started free
            </Link>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-white/5 py-6 px-6 text-center text-xs text-zinc-600">
        <div className="flex items-center justify-center gap-2">
          <span className="text-indigo-400">⬡</span>
          <span>RepoSage</span>
          <span className="mx-2">·</span>
          <span>Built with FastAPI, Qdrant & Groq</span>
        </div>
      </footer>
    </div>
  );
}
