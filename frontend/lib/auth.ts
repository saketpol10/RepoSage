import { User, setToken, clearToken } from "./api";

export function saveAuth(token: string, user: User) {
  setToken(token);
  localStorage.setItem("rs_user", JSON.stringify(user));
}

export function getStoredUser(): User | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem("rs_user");
  if (!raw) return null;
  try {
    return JSON.parse(raw) as User;
  } catch {
    return null;
  }
}

export function logout() {
  clearToken();
}

export function isLoggedIn(): boolean {
  return typeof window !== "undefined" && !!localStorage.getItem("rs_token");
}
