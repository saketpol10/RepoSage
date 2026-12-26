"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { useRouter, useParams } from "next/navigation";
import Link from "next/link";
import { api, ApiError, ChatSession, Repo, Source } from "@/lib/api";
import { isLoggedIn, logout } from "@/lib/auth";
import MessageBubble from "@/components/chat/MessageBubble";

interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
  streaming?: boolean;
}

// Marks a chat the user just started, so a reload doesn't bring back the previous one
const NEW_CHAT = "?chat=new";

function toMessages(session: ChatSession): Message[] {
  return session.messages.flatMap((m, i) => {
    const message: Message = { id: `saved-${m.id}`, role: m.role, content: m.content, sources: m.sources };
    // Answers that failed or were interrupted by a reload are never saved
    const unanswered = m.role === "user" && session.messages[i + 1]?.role !== "assistant";
    return unanswered
      ? [message, { id: `missing-${m.id}`, role: "assistant" as const, content: "_This answer wasn't completed. Please ask again._" }]
      : [message];
  });
}

export default function RepoChatPage() {
  const router = useRouter();
  const { id } = useParams<{ id: string }>();
  const repoId = Number(id);

  const [repo, setRepo] = useState<Repo | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [sessionId, setSessionId] = useState<number | undefined>();
  const [streaming, setStreaming] = useState(false);
  const [restoring, setRestoring] = useState(true);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const scrollToBottom = useCallback(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, []);

  useEffect(() => {
    if (!isLoggedIn()) { router.push("/login"); return; }
    api.repos.get(repoId).then(setRepo).catch(() => router.push("/dashboard"));
  }, [repoId, router]);

  // Bring back the latest conversation
  useEffect(() => {
    if (!isLoggedIn()) return;
    if (window.location.search === NEW_CHAT) { setRestoring(false); return; }
    let cancelled = false;
    api.chat.getLatestSession(repoId)
      .then((session) => {
        if (cancelled || !session) return;
        setSessionId(session.id);
        setMessages(toMessages(session));
      })
      .catch(() => {}) // the chat still works without its history
      .finally(() => { if (!cancelled) setRestoring(false); });
    return () => { cancelled = true; };
  }, [repoId]);

  useEffect(() => { scrollToBottom(); }, [messages, scrollToBottom]);

  async function send() {
    const query = input.trim();
    if (!query || streaming || restoring) return;

    setInput("");
    setStreaming(true);

    const userMsg: Message = { id: crypto.randomUUID(), role: "user", content: query };
    const assistantId = crypto.randomUUID();
    const assistantMsg: Message = { id: assistantId, role: "assistant", content: "", streaming: true };

    setMessages((prev) => [...prev, userMsg, assistantMsg]);

    try {
      const res = await api.chat.stream({ repo_id: repoId, query, session_id: sessionId });

      // Capture session id from response header
      const sid = res.headers.get("X-Session-Id");
      if (sid && !sessionId) {
        setSessionId(Number(sid));
        window.history.replaceState(null, "", window.location.pathname);
      }

      const reader = res.body!.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let sources: Source[] = [];
      let failure = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            const payload = JSON.parse(line.slice(6));
            if (payload.type === "token") {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? { ...m, content: m.content + payload.content }
                    : m
                )
              );
            } else if (payload.type === "sources") {
              sources = payload.sources;
            } else if (payload.type === "error") {
              failure = payload.message;
            }
          } catch {
            // malformed SSE line, ignore
          }
        }
      }

      if (failure) throw new Error(failure);

      // Finalise the assistant message
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantId ? { ...m, streaming: false, sources } : m
        )
      );
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        logout();
        router.push("/login");
        return;
      }
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantId
            ? { ...m, content: `Error: ${err instanceof Error ? err.message : "Unknown error"}`, streaming: false }
            : m
        )
      );
    } finally {
      setStreaming(false);
      inputRef.current?.focus();
    }
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  }

  function newChat() {
    setMessages([]);
    setSessionId(undefined);
    window.history.replaceState(null, "", NEW_CHAT);
  }

  const suggestions = [
    "Where is authentication handled?",
    "How do I add a new API endpoint?",
    "Explain the project structure",
    "What does the main entry point do?",
  ];

  return (
    <div className="min-h-screen flex flex-col">
      {/* Navbar */}
      <header className="border-b border-white/10 px-4 py-3 flex items-center gap-3">
        <Link href="/dashboard" className="text-zinc-400 hover:text-white transition-colors text-sm">
          ← Dashboard
        </Link>
        <span className="text-white/20">|</span>
        <div className="flex items-center gap-2 min-w-0">
          <span className="font-semibold truncate">{repo?.name ?? "Loading…"}</span>
          {repo && (
            <span className="shrink-0 text-xs text-emerald-400 bg-emerald-400/10 px-2 py-0.5 rounded-full">
              {repo.chunk_count.toLocaleString()} chunks
            </span>
          )}
        </div>
        <div className="ml-auto">
          <button
            onClick={newChat}
            disabled={streaming || restoring}
            className="text-xs text-zinc-400 hover:text-white transition-colors px-3 py-1.5 rounded-lg bg-white/5 hover:bg-white/10"
          >
            New chat
          </button>
        </div>
      </header>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-6 space-y-5 max-w-3xl mx-auto w-full">
        {messages.length === 0 && !restoring && repo?.status === "indexed" && (
          <div className="pt-8 space-y-6 text-center">
            <div>
              <div className="text-4xl mb-3">⬡</div>
              <h2 className="font-semibold text-lg">Ask anything about <span className="text-indigo-400">{repo.name}</span></h2>
              <p className="text-sm text-zinc-500 mt-1">
                {repo.file_count} files indexed · answers include file citations
              </p>
            </div>
            <div className="grid grid-cols-2 gap-2 max-w-md mx-auto">
              {suggestions.map((s) => (
                <button
                  key={s}
                  onClick={() => { setInput(s); inputRef.current?.focus(); }}
                  className="glass rounded-xl px-3 py-2.5 text-xs text-left text-zinc-300 hover:border-white/20 hover:text-white transition-colors"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg) => (
          <MessageBubble
            key={msg.id}
            role={msg.role}
            content={msg.streaming && msg.content === "" ? "…" : msg.content}
            sources={msg.sources}
          />
        ))}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div className="border-t border-white/10 px-4 py-4">
        <div className="max-w-3xl mx-auto flex gap-3 items-end">
          <textarea
            ref={inputRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={streaming}
            rows={1}
            placeholder="Ask a question about the codebase… (Enter to send, Shift+Enter for newline)"
            className="flex-1 bg-white/5 border border-white/10 rounded-xl px-4 py-3 text-sm resize-none focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:opacity-50 min-h-[46px] max-h-40 overflow-y-auto"
            style={{ height: "auto" }}
            onInput={(e) => {
              const t = e.currentTarget;
              t.style.height = "auto";
              t.style.height = Math.min(t.scrollHeight, 160) + "px";
            }}
          />
          <button
            onClick={send}
            disabled={!input.trim() || streaming || restoring}
            className="shrink-0 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 disabled:cursor-not-allowed transition-colors rounded-xl px-4 py-3 text-sm font-medium"
          >
            {streaming ? (
              <span className="animate-pulse">●</span>
            ) : (
              "Send"
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
