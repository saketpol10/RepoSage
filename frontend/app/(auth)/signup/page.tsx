"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { saveAuth } from "@/lib/auth";

const highlights = [
  { icon: "⚡", text: "Index any public GitHub repo in seconds" },
  { icon: "💬", text: "Ask questions in plain English" },
  { icon: "📍", text: "Answers cited with exact file & line numbers" },
];

export default function SignupPage() {
  const router = useRouter();
  const [form, setForm] = useState({ email: "", username: "", password: "" });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await api.auth.register(form);
      saveAuth(res.access_token, res.user);
      router.push("/dashboard");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Registration failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex">
      {/* Left panel */}
      <div className="hidden lg:flex flex-col justify-between w-1/2 bg-gradient-to-br from-indigo-950 via-[#0d0d1f] to-[#0a0a0f] p-12 border-r border-white/5 relative overflow-hidden">
        <div className="absolute top-0 left-0 w-full h-full -z-10">
          <div className="absolute top-1/4 left-1/4 w-72 h-72 bg-indigo-600/20 rounded-full blur-3xl" />
          <div className="absolute bottom-1/4 right-1/4 w-48 h-48 bg-purple-600/15 rounded-full blur-3xl" />
        </div>

        <Link href="/" className="flex items-center gap-2 font-bold text-xl">
          <span className="text-indigo-400">⬡</span>
          RepoSage
        </Link>

        <div className="space-y-8">
          <div className="space-y-3">
            <h2 className="text-3xl font-bold leading-snug">
              Your AI guide to{" "}
              <span className="gradient-text">any codebase</span>
            </h2>
            <p className="text-zinc-400 leading-relaxed">
              Join developers who use RepoSage to explore, understand, and onboard to new codebases faster.
            </p>
          </div>
          <div className="space-y-4">
            {highlights.map((h) => (
              <div key={h.text} className="flex items-start gap-3">
                <span className="mt-0.5 text-lg">{h.icon}</span>
                <p className="text-sm text-zinc-300">{h.text}</p>
              </div>
            ))}
          </div>
        </div>

        <p className="text-xs text-zinc-600">
          Powered by Groq · Qdrant · sentence-transformers
        </p>
      </div>

      {/* Right panel — form */}
      <div className="flex-1 flex items-center justify-center p-8">
        <div className="w-full max-w-sm space-y-6">
          {/* Mobile logo */}
          <div className="lg:hidden text-center space-y-1">
            <Link href="/" className="inline-flex items-center gap-2 text-2xl font-bold">
              <span className="text-indigo-400">⬡</span>
              RepoSage
            </Link>
            <p className="text-sm text-zinc-400">Ask your codebase anything</p>
          </div>

          <div className="space-y-1">
            <h1 className="text-2xl font-bold">Create your account</h1>
            <p className="text-sm text-zinc-400">Free forever. No credit card required.</p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {error && (
              <p className="text-sm text-red-400 bg-red-400/10 border border-red-400/20 px-3 py-2 rounded-lg">
                {error}
              </p>
            )}

            <div className="space-y-3">
              <div>
                <label className="block text-xs text-zinc-400 mb-1.5">Email</label>
                <input
                  type="email"
                  required
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                  className="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent transition"
                  placeholder="you@example.com"
                />
              </div>
              <div>
                <label className="block text-xs text-zinc-400 mb-1.5">Username</label>
                <input
                  type="text"
                  required
                  value={form.username}
                  onChange={(e) => setForm({ ...form, username: e.target.value })}
                  className="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent transition"
                  placeholder="yourname"
                />
              </div>
              <div>
                <label className="block text-xs text-zinc-400 mb-1.5">Password</label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={form.password}
                  onChange={(e) => setForm({ ...form, password: e.target.value })}
                  className="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent transition"
                  placeholder="min 8 characters"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 disabled:cursor-not-allowed transition-colors rounded-lg px-4 py-2.5 text-sm font-semibold"
            >
              {loading ? "Creating account…" : "Create account"}
            </button>
          </form>

          <p className="text-center text-sm text-zinc-400">
            Already have an account?{" "}
            <Link href="/login" className="text-indigo-400 hover:text-indigo-300 transition-colors font-medium">
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
