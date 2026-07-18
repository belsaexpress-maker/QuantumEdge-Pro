import { api } from "./api";

export type ProfileData = {
  id: number;
  username: string | null;
  email: string;
  full_name: string | null;
  picture: string | null;
  auth_provider: string;
  role: string;
  is_active: boolean;
  created_at: string | null;
  updated_at: string | null;
  last_login_at: string | null;
};

export type AccountSummary = {
  user_id: number;
  username: string | null;
  email: string;
  role: string;
  auth_provider: string;
  is_active: boolean;
  created_at: string | null;
  last_login_at: string | null;
  account_age_days: number;
};

const USER_KEY = "quantumedge_user";

function updateStoredUser(profile: ProfileData): void {
  const currentRaw = localStorage.getItem(USER_KEY);
  let current: Record<string, unknown> = {};

  if (currentRaw) {
    try {
      current = JSON.parse(currentRaw);
    } catch {
      current = {};
    }
  }

  localStorage.setItem(
    USER_KEY,
    JSON.stringify({
      ...current,
      id: profile.id,
      username: profile.username,
      email: profile.email,
      full_name: profile.full_name,
      picture: profile.picture,
      auth_provider: profile.auth_provider,
      role: profile.role,
      is_active: profile.is_active,
    }),
  );

  window.dispatchEvent(new CustomEvent("quantumedge-user-updated"));
}

export async function getProfile(): Promise<ProfileData> {
  const response = await api.get<ProfileData>("/profile/");
  return response.data;
}

export async function getAccountSummary(): Promise<AccountSummary> {
  const response = await api.get<AccountSummary>("/profile/summary");
  return response.data;
}

export async function updateProfile(payload: {
  username: string;
  full_name?: string | null;
  picture?: string | null;
}): Promise<ProfileData> {
  const response = await api.put<ProfileData>("/profile/", payload);
  updateStoredUser(response.data);
  return response.data;
}

export async function changeEmail(payload: {
  new_email: string;
  current_password: string;
}): Promise<ProfileData> {
  const response = await api.put<ProfileData>("/profile/email", payload);
  updateStoredUser(response.data);
  return response.data;
}

export async function changePassword(payload: {
  current_password: string;
  new_password: string;
  new_password_again: string;
}): Promise<{ message: string }> {
  const response = await api.put<{ message: string }>(
    "/profile/password",
    payload,
  );
  return response.data;
}
