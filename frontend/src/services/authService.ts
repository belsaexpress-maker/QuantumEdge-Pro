import { api } from "./api";

export type AuthUser = {
  id: number;
  username: string | null;
  email: string;
  full_name: string | null;
  picture: string | null;
  auth_provider: string;
  role: string;
  is_active: boolean;
};

type AuthResponse = {
  access_token: string;
  token_type: string;
  user: AuthUser;
};

const TOKEN_KEY = "quantumedge_access_token";
const USER_KEY = "quantumedge_user";

function saveAuth(data: AuthResponse): AuthResponse {
  localStorage.setItem(TOKEN_KEY, data.access_token);
  localStorage.setItem(USER_KEY, JSON.stringify(data.user));
  return data;
}

export async function registerUser(payload: {
  username: string;
  email: string;
  password: string;
  full_name?: string;
}) {
  const response = await api.post<AuthResponse>("/auth/register", payload);
  return saveAuth(response.data);
}

export async function loginUser(payload: {
  login: string;
  password: string;
}) {
  const response = await api.post<AuthResponse>("/auth/login", payload);
  return saveAuth(response.data);
}

export async function getCurrentUser() {
  const response = await api.get<AuthUser>("/auth/me");
  localStorage.setItem(USER_KEY, JSON.stringify(response.data));
  return response.data;
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function getUser(): AuthUser | null {
  const value = localStorage.getItem(USER_KEY);

  if (!value) return null;

  try {
    return JSON.parse(value) as AuthUser;
  } catch {
    return null;
  }
}

export function logout(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}



export type ForgotPasswordResponse = {
  message: string;
  reset_url?: string | null;
  expires_in_minutes: number;
};

export async function forgotPassword(email: string) {
  const response = await api.post<ForgotPasswordResponse>(
    "/auth/forgot-password",
    { email },
  );
  return response.data;
}

export async function resetPassword(payload: {
  token: string;
  password: string;
  password_again: string;
}) {
  const response = await api.post<{ message: string }>(
    "/auth/reset-password",
    payload,
  );
  return response.data;
}
