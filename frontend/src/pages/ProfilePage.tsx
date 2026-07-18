import { useEffect, useMemo, useState } from "react";
import {
  AtSign,
  CalendarDays,
  Camera,
  CheckCircle2,
  Clock3,
  KeyRound,
  Mail,
  Save,
  ShieldCheck,
  User,
  UserCircle2,
} from "lucide-react";

import {
  changeEmail,
  changePassword,
  getAccountSummary,
  getProfile,
  updateProfile,
  type AccountSummary,
  type ProfileData,
} from "../services/profileService";

import "../styles/profile.css";

type TabId = "account" | "email" | "password" | "security";

export default function ProfilePage() {
  const [activeTab, setActiveTab] = useState<TabId>("account");
  const [profile, setProfile] = useState<ProfileData | null>(null);
  const [summary, setSummary] = useState<AccountSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [messageType, setMessageType] = useState<"success" | "error">(
    "success",
  );

  const [username, setUsername] = useState("");
  const [fullName, setFullName] = useState("");
  const [picture, setPicture] = useState("");

  const [newEmail, setNewEmail] = useState("");
  const [emailPassword, setEmailPassword] = useState("");

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newPasswordAgain, setNewPasswordAgain] = useState("");

  useEffect(() => {
    void loadProfile();
  }, []);

  async function loadProfile() {
    setLoading(true);
    clearMessage();

    try {
      const [profileData, summaryData] = await Promise.all([
        getProfile(),
        getAccountSummary(),
      ]);

      setProfile(profileData);
      setSummary(summaryData);
      setUsername(profileData.username || "");
      setFullName(profileData.full_name || "");
      setPicture(profileData.picture || "");
      setNewEmail(profileData.email);
    } catch (error: unknown) {
      showError(extractErrorMessage(error));
    } finally {
      setLoading(false);
    }
  }

  async function saveAccount() {
    if (username.trim().length < 3) {
      showError("Kullanıcı adı en az 3 karakter olmalı.");
      return;
    }

    setSaving(true);
    clearMessage();

    try {
      const updated = await updateProfile({
        username: username.trim().toLowerCase(),
        full_name: fullName.trim() || null,
        picture: picture.trim() || null,
      });

      setProfile(updated);
      showSuccess("Profil bilgileri başarıyla güncellendi.");
    } catch (error: unknown) {
      showError(extractErrorMessage(error));
    } finally {
      setSaving(false);
    }
  }

  async function saveEmail() {
    if (!newEmail.trim()) {
      showError("Yeni e-posta adresini yaz.");
      return;
    }

    if (!emailPassword) {
      showError("E-posta değiştirmek için mevcut şifren gerekli.");
      return;
    }

    setSaving(true);
    clearMessage();

    try {
      const updated = await changeEmail({
        new_email: newEmail.trim().toLowerCase(),
        current_password: emailPassword,
      });

      setProfile(updated);
      setEmailPassword("");
      showSuccess("E-posta adresi başarıyla güncellendi.");
    } catch (error: unknown) {
      showError(extractErrorMessage(error));
    } finally {
      setSaving(false);
    }
  }

  async function savePassword() {
    if (newPassword.length < 8) {
      showError("Yeni şifre en az 8 karakter olmalı.");
      return;
    }

    if (newPassword !== newPasswordAgain) {
      showError("Yeni şifreler birbiriyle aynı değil.");
      return;
    }

    setSaving(true);
    clearMessage();

    try {
      const result = await changePassword({
        current_password: currentPassword,
        new_password: newPassword,
        new_password_again: newPasswordAgain,
      });

      setCurrentPassword("");
      setNewPassword("");
      setNewPasswordAgain("");
      showSuccess(result.message);
    } catch (error: unknown) {
      showError(extractErrorMessage(error));
    } finally {
      setSaving(false);
    }
  }

  function clearMessage() {
    setMessage("");
  }

  function showSuccess(text: string) {
    setMessageType("success");
    setMessage(text);
  }

  function showError(text: string) {
    setMessageType("error");
    setMessage(text);
  }

  const initials = useMemo(() => {
    const source =
      profile?.full_name ||
      profile?.username ||
      profile?.email ||
      "QE";

    return source
      .split(/[\s@._-]+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase())
      .join("");
  }, [profile]);

  if (loading) {
    return (
      <div className="profile-loading-card">
        <UserCircle2 size={30} />
        Profil bilgileri yükleniyor...
      </div>
    );
  }

  if (!profile) {
    return (
      <div className="profile-loading-card is-error">
        Profil bilgileri alınamadı. Önce giriş yapmalısın.
      </div>
    );
  }

  return (
    <div className="profile-pro-page">
      <header className="profile-hero">
        <div className="profile-avatar-shell">
          {picture ? (
            <img src={picture} alt="Profil" className="profile-avatar-image" />
          ) : (
            <div className="profile-avatar-fallback">{initials}</div>
          )}
          <span className="profile-avatar-status" />
        </div>

        <div className="profile-hero-content">
          <span className="profile-eyebrow">
            <ShieldCheck size={15} />
            QUANTUMEDGE USER CENTER
          </span>
          <h2>{profile.full_name || profile.username || "Quantum User"}</h2>
          <p>@{profile.username || "username"} · {profile.email}</p>

          <div className="profile-badges">
            <span>{profile.role.toUpperCase()}</span>
            <span>{profile.auth_provider.toUpperCase()}</span>
            <span className={profile.is_active ? "is-active" : "is-passive"}>
              {profile.is_active ? "ACTIVE" : "PASSIVE"}
            </span>
          </div>
        </div>

        <div className="profile-hero-stats">
          <ProfileStat
            icon={<CalendarDays size={18} />}
            label="Hesap Yaşı"
            value={`${summary?.account_age_days || 0} gün`}
          />
          <ProfileStat
            icon={<Clock3 size={18} />}
            label="Son Giriş"
            value={formatDate(summary?.last_login_at)}
          />
          <ProfileStat
            icon={<ShieldCheck size={18} />}
            label="Güvenlik"
            value="JWT Aktif"
          />
        </div>
      </header>

      <div className="profile-layout">
        <aside className="profile-tabs">
          <ProfileTab
            icon={<User size={18} />}
            label="Hesap Bilgileri"
            active={activeTab === "account"}
            onClick={() => {
              setActiveTab("account");
              clearMessage();
            }}
          />
          <ProfileTab
            icon={<Mail size={18} />}
            label="E-posta"
            active={activeTab === "email"}
            onClick={() => {
              setActiveTab("email");
              clearMessage();
            }}
          />
          <ProfileTab
            icon={<KeyRound size={18} />}
            label="Şifre"
            active={activeTab === "password"}
            onClick={() => {
              setActiveTab("password");
              clearMessage();
            }}
          />
          <ProfileTab
            icon={<ShieldCheck size={18} />}
            label="Güvenlik"
            active={activeTab === "security"}
            onClick={() => {
              setActiveTab("security");
              clearMessage();
            }}
          />
        </aside>

        <main className="profile-content">
          {activeTab === "account" && (
            <ProfileSection
              icon={<UserCircle2 size={21} />}
              title="Hesap Bilgileri"
              description="Kullanıcı adını, ad-soyadını ve profil görselini güncelle."
            >
              <div className="profile-form-grid">
                <ProfileInput
                  icon={<AtSign size={17} />}
                  label="Kullanıcı Adı"
                  value={username}
                  onChange={setUsername}
                  autoComplete="username"
                />

                <ProfileInput
                  icon={<User size={17} />}
                  label="Ad Soyad"
                  value={fullName}
                  onChange={setFullName}
                  autoComplete="name"
                />

                <ProfileInput
                  icon={<Camera size={17} />}
                  label="Profil Görseli URL"
                  value={picture}
                  onChange={setPicture}
                  placeholder="https://..."
                />
              </div>

              <button
                type="button"
                className="profile-primary-button"
                disabled={saving}
                onClick={() => void saveAccount()}
              >
                <Save size={18} />
                {saving ? "Kaydediliyor..." : "Profili Kaydet"}
              </button>
            </ProfileSection>
          )}

          {activeTab === "email" && (
            <ProfileSection
              icon={<Mail size={21} />}
              title="E-posta Değiştir"
              description="Hesap e-postasını değiştirmek için mevcut şifreni doğrula."
            >
              <div className="profile-form-grid">
                <ProfileInput
                  icon={<Mail size={17} />}
                  label="Yeni E-posta"
                  value={newEmail}
                  onChange={setNewEmail}
                  type="email"
                  autoComplete="email"
                />

                <ProfileInput
                  icon={<KeyRound size={17} />}
                  label="Mevcut Şifre"
                  value={emailPassword}
                  onChange={setEmailPassword}
                  type="password"
                  autoComplete="current-password"
                />
              </div>

              <button
                type="button"
                className="profile-primary-button"
                disabled={saving}
                onClick={() => void saveEmail()}
              >
                <Save size={18} />
                {saving ? "Güncelleniyor..." : "E-postayı Güncelle"}
              </button>
            </ProfileSection>
          )}

          {activeTab === "password" && (
            <ProfileSection
              icon={<KeyRound size={21} />}
              title="Şifre Değiştir"
              description="Güçlü ve daha önce kullanmadığın bir şifre belirle."
            >
              <div className="profile-form-grid">
                <ProfileInput
                  icon={<KeyRound size={17} />}
                  label="Mevcut Şifre"
                  value={currentPassword}
                  onChange={setCurrentPassword}
                  type="password"
                  autoComplete="current-password"
                />

                <ProfileInput
                  icon={<KeyRound size={17} />}
                  label="Yeni Şifre"
                  value={newPassword}
                  onChange={setNewPassword}
                  type="password"
                  autoComplete="new-password"
                />

                <ProfileInput
                  icon={<KeyRound size={17} />}
                  label="Yeni Şifre Tekrar"
                  value={newPasswordAgain}
                  onChange={setNewPasswordAgain}
                  type="password"
                  autoComplete="new-password"
                />
              </div>

              <div className="profile-security-note">
                En az 8 karakter kullan. Şifren veritabanında düz metin olarak
                saklanmaz.
              </div>

              <button
                type="button"
                className="profile-primary-button"
                disabled={saving}
                onClick={() => void savePassword()}
              >
                <KeyRound size={18} />
                {saving ? "Değiştiriliyor..." : "Şifreyi Değiştir"}
              </button>
            </ProfileSection>
          )}

          {activeTab === "security" && (
            <ProfileSection
              icon={<ShieldCheck size={21} />}
              title="Hesap Güvenliği"
              description="Mevcut hesap ve oturum güvenlik durumunu kontrol et."
            >
              <div className="profile-security-grid">
                <SecurityRow
                  label="Hesap Durumu"
                  value={profile.is_active ? "Aktif" : "Pasif"}
                  positive={profile.is_active}
                />
                <SecurityRow
                  label="Kimlik Doğrulama"
                  value="JWT Bearer Token"
                  positive
                />
                <SecurityRow
                  label="Şifre Koruması"
                  value="PBKDF2-SHA256"
                  positive
                />
                <SecurityRow
                  label="Üyelik Tipi"
                  value={profile.role.toUpperCase()}
                  positive
                />
                <SecurityRow
                  label="Kayıt Tarihi"
                  value={formatDate(profile.created_at)}
                  positive
                />
                <SecurityRow
                  label="Son Güncelleme"
                  value={formatDate(profile.updated_at)}
                  positive
                />
              </div>
            </ProfileSection>
          )}

          {message && (
            <div
              className={`profile-message ${
                messageType === "success" ? "is-success" : "is-error"
              }`}
            >
              {messageType === "success" && <CheckCircle2 size={18} />}
              {message}
            </div>
          )}
        </main>
      </div>
    </div>
  );
}

function ProfileStat({
  icon,
  label,
  value,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
}) {
  return (
    <div className="profile-stat-card">
      <span>{icon}</span>
      <div>
        <small>{label}</small>
        <strong>{value}</strong>
      </div>
    </div>
  );
}

function ProfileTab({
  icon,
  label,
  active,
  onClick,
}: {
  icon: React.ReactNode;
  label: string;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      className={`profile-tab-button ${active ? "is-active" : ""}`}
      onClick={onClick}
    >
      {icon}
      {label}
    </button>
  );
}

function ProfileSection({
  icon,
  title,
  description,
  children,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  children: React.ReactNode;
}) {
  return (
    <section className="profile-section-card">
      <div className="profile-section-heading">
        <span>{icon}</span>
        <div>
          <h3>{title}</h3>
          <p>{description}</p>
        </div>
      </div>
      {children}
    </section>
  );
}

function ProfileInput({
  icon,
  label,
  value,
  onChange,
  type = "text",
  placeholder,
  autoComplete,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: string;
  placeholder?: string;
  autoComplete?: string;
}) {
  return (
    <label className="profile-input-card">
      <span>{label}</span>
      <div>
        {icon}
        <input
          type={type}
          value={value}
          placeholder={placeholder}
          autoComplete={autoComplete}
          onChange={(event) => onChange(event.target.value)}
        />
      </div>
    </label>
  );
}

function SecurityRow({
  label,
  value,
  positive,
}: {
  label: string;
  value: string;
  positive: boolean;
}) {
  return (
    <div className="profile-security-row">
      <span>{label}</span>
      <strong className={positive ? "is-positive" : "is-negative"}>
        {value}
      </strong>
    </div>
  );
}

function formatDate(value?: string | null): string {
  if (!value) return "-";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "-";
  }

  return date.toLocaleString("tr-TR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function extractErrorMessage(error: unknown): string {
  const anyError = error as any;
  const detail = anyError?.response?.data?.detail;

  if (typeof detail === "string") {
    return detail;
  }

  if (Array.isArray(detail)) {
    return detail
      .map((item: any) => {
        const field = Array.isArray(item?.loc)
          ? item.loc.filter((part: unknown) => part !== "body").join(".")
          : "";

        return field && item?.msg
          ? `${field}: ${item.msg}`
          : item?.msg || "Geçersiz alan.";
      })
      .join(" | ");
  }

  return anyError?.message || "İşlem başarısız oldu.";
}
