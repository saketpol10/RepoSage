const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("rs_token");
}

export function setToken(token: string) {
  localStorage.setItem("rs_token", token);
}

export function clearToken() {
  localStorage.removeItem("rs_token");
  localStorage.removeItem("rs_user");
}

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

async function toApiError(res: Response): Promise<ApiError> {
  const body = await res.json().catch(() => ({ detail: res.statusText }));
  const detail = body.detail;
  const message = Array.isArray(detail)
    ? detail.map((e: { msg?: string }) => e.msg ?? JSON.stringify(e)).join(", ")
    : typeof detail === "string" && detail
    ? detail
    : "Request failed";
  return new ApiError(message, res.status);
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers ?? {}),
    },
  });

  if (!res.ok) throw await toApiError(res);

  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

// ── Types ──────────────────────────────────────────────────────────────────

export interface User {
  id: number;
  email: string;
  username: string;
  role: string;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Repo {
  id: number;
  name: string;
  description: string;
  github_url: string | null;
  status: "pending" | "indexing" | "indexed" | "failed";
  file_count: number;
  chunk_count: number;
  is_example: boolean;
  created_at: string;
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  sources: Source[];
  created_at: string;
}

export interface ChatSession {
  id: number;
  repo_id: number;
  created_at: string;
  messages: ChatMessage[];
}

export interface Source {
  file_path: string;
  start_line: number;
  end_line: number;
  language: string;
  score: number;
}

// ── API client ─────────────────────────────────────────────────────────────

export const api = {
  auth: {
    register: (data: { email: string; username: string; password: string }) =>
      request<AuthResponse>("/api/auth/register", {
        method: "POST",
        body: JSON.stringify(data),
      }),
    login: (data: { email: string; password: string }) =>
      request<AuthResponse>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify(data),
      }),
    me: () => request<User>("/api/auth/me"),
  },

  repos: {
    list: () => request<Repo[]>("/api/repos"),
    create: (data: { name: string; description: string; github_url: string }) =>
      request<Repo>("/api/repos", { method: "POST", body: JSON.stringify(data) }),
    get: (id: number) => request<Repo>(`/api/repos/${id}`),
    delete: (id: number) =>
      request<void>(`/api/repos/${id}`, { method: "DELETE" }),
  },

  chat: {
    getLatestSession: async (repoId: number): Promise<ChatSession | undefined> =>
      (await request<ChatSession[]>(`/api/chat/sessions/${repoId}?limit=1`))[0],
    deleteSession: (sessionId: number) =>
      request<void>(`/api/chat/sessions/${sessionId}`, { method: "DELETE" }),

    async stream(data: { repo_id: number; query: string; session_id?: number }) {
      const token = getToken();
      const res = await fetch(`${API_URL}/api/chat/stream`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify(data),
      });
      if (!res.ok) throw await toApiError(res);
      return res;
    },
  },
};
