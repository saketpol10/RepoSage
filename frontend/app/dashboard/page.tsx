"use client";

import { useEffect, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError, Repo } from "@/lib/api";
import { getStoredUser, logout, isLoggedIn } from "@/lib/auth";
import RepoCard from "@/components/repo/RepoCard";

export default function DashboardPage() {
  const router = useRouter();
  const user = getStoredUser();
  const [repos, setRepos] = useState<Repo[]>([]);
  const [loading, setLoading] = useState(true);
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({ name: "", description: "", github_url: "" });
  const [addError, setAddError] = useState("");
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState("");
  const busy = repos.some((r) => r.status === "pending" || r.status === "indexing");

  const loadRepos = useCallback(async () => {
    try {
      const data = await api.repos.list();
      setRepos(data);
      setError("");
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 401) {
        // token expired
        logout();
        router.push("/login");
      } else {
        setError("Couldn't load your repositories. Please refresh in a moment.");
      }
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => {
    if (!isLoggedIn()) { router.push("/login"); return; }
    loadRepos();
  }, [router, loadRepos]);

  // Poll for status updates every 5s while any repo is indexing
  useEffect(() => {
    if (!busy) return;
    const interval = setInterval(loadRepos, 5000);
    return () => clearInterval(interval);
  }, [busy, loadRepos]);

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    setAddError("");
    setAdding(true);
    try {
      const repo = await api.repos.create(form);
      setRepos((prev) => [repo, ...prev]);
      setForm({ name: "", description: "", github_url: "" });
      setShowAdd(false);
    } catch (err: unknown) {
      setAddError(err instanceof Error ? err.message : "Failed to add repo");
    } finally {
      setAdding(false);
    }
  }

  async function handleDelete(id: number) {
    if (!confirm("Delete this repository and all its indexed data?")) return;
    try {
      await api.repos.delete(id);
      setRepos((prev) => prev.filter((r) => r.id !== id));
    } catch {
      setError("Couldn't delete the repository. Please try again.");
    }
  }

  function handleLogout() {
    logout();
    router.push("/login");
  }

  return (
    <div className="min-h-screen flex flex-col">
      {/* Navbar */}
      <header className="border-b border-white/10 px-6 py-3 flex items-center justify-between">
        <div className="flex items-center gap-2 font-bold text-lg">
          <span className="text-indigo-400">⬡</span> RepoSage
        </div>
        <div className="flex items-center gap-4">
          <span className="text-sm text-zinc-400">@{user?.username}</span>
          <button
            onClick={handleLogout}
            className="text-xs text-zinc-400 hover:text-white transition-colors"
          >
            Sign out
          </button>
        </div>
      </header>

      <main className="flex-1 max-w-5xl mx-auto w-full px-6 py-10 space-y-8">
        {/* Hero */}
        <div className="space-y-1">
          <h1 className="text-2xl font-bold">Your Repositories</h1>
          <p className="text-sm text-zinc-400">
            {repos.length > 0 && repos.every((r) => r.is_example)
              ? "Try the example below, or index a GitHub repo of your own."
              : "Index a GitHub repo and start asking questions about the codebase."}
          </p>
        </div>

        {/* Add repo button */}
        {!showAdd && (
          <button
            onClick={() => setShowAdd(true)}
            className="flex items-center gap-2 bg-indigo-600 hover:bg-indigo-500 transition-colors rounded-lg px-4 py-2 text-sm font-medium"
          >
            <span>+</span> Add Repository
          </button>
        )}

        {/* Add repo form */}
        {showAdd && (
          <form
            onSubmit={handleAdd}
            className="glass rounded-xl p-5 space-y-4 max-w-lg"
          >
            <h2 className="font-semibold">Add Repository</h2>
            {addError && (
              <p className="text-sm text-red-400 bg-red-400/10 px-3 py-2 rounded-lg">
                {addError}
              </p>
            )}
            <div className="space-y-3">
              <div>
                <label className="block text-xs text-zinc-400 mb-1">GitHub URL</label>
                <input
                  required
                  type="url"
                  value={form.github_url}
                  onChange={(e) => setForm({ ...form, github_url: e.target.value })}
                  className="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  placeholder="https://github.com/owner/repo"
                />
              </div>
              <div>
                <label className="block text-xs text-zinc-400 mb-1">Display name</label>
                <input
                  required
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  className="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  placeholder="My Project"
                />
              </div>
              <div>
                <label className="block text-xs text-zinc-400 mb-1">Description (optional)</label>
                <input
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  className="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  placeholder="What does this codebase do?"
                />
              </div>
            </div>
            <div className="flex gap-2">
              <button
                type="submit"
                disabled={adding}
                className="bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 transition-colors rounded-lg px-4 py-2 text-sm font-medium"
              >
                {adding ? "Indexing…" : "Index Repo"}
              </button>
              <button
                type="button"
                onClick={() => { setShowAdd(false); setAddError(""); }}
                className="bg-white/5 hover:bg-white/10 transition-colors rounded-lg px-4 py-2 text-sm"
              >
                Cancel
              </button>
            </div>
          </form>
        )}

        {error && (
          <p className="text-sm text-red-400 bg-red-400/10 px-3 py-2 rounded-lg">{error}</p>
        )}

        {/* Repo grid */}
        {loading ? (
          <div className="text-zinc-500 text-sm">Loading…</div>
        ) : repos.length === 0 && error ? null : repos.length === 0 ? (
          <div className="glass rounded-xl p-10 text-center space-y-2">
            <p className="text-zinc-400">No repositories yet.</p>
            <p className="text-xs text-zinc-600">Add a GitHub repo above to get started.</p>
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {repos.map((repo) => (
              <RepoCard key={repo.id} repo={repo} onDelete={handleDelete} />
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
