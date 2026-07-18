import { useEffect, useState } from "react";
import {
  Copy,
  Eye,
  EyeOff,
  KeyRound,
  LogIn,
  Mail,
  ShieldCheck,
  UserPlus,
} from "lucide-react";

import {
  forgotPassword,
  loginUser,
  registerUser,
  resetPassword,
} from "../services/authService";

type Mode = "login" | "register" | "forgot" | "reset";

type FastApiValidationItem = {
  type?: string;
  loc?: Array<string | number>;
  msg?: string;
};

export default function LoginPage({
  onLogin,
}: {
  onLogin: () => void;
}) {
  const [mode, setMode] = useState<Mode>("login");
  const [login, setLogin] = useState("");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [passwordAgain, setPasswordAgain] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [resetUrl, setResetUrl] = useState("");
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [showPasswordAgain, setShowPasswordAgain] = useState(false);
  const [message, setMessage] = useState("");
  const [success, setSuccess] = useState(false);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const token = params.get("reset_token");

    if (token) {
      setResetToken(token);
      setMode("reset");
      setMessage("");
      setSuccess(false);
    }
  }, []);

  function changeMode(next: Mode) {
    setMode(next);
    setMessage("");
    setSuccess(false);
    setPassword("");
    setPasswordAgain("");
  }

  async function submit() {
    setMessage("");
    setSuccess(false);

    if (mode === "register") {
      if (username.trim().length < 3) {
        return setMessage("Kullanıcı adı en az 3 karakter olmalı.");
      }
      if (!email.trim()) {
        return setMessage("E-posta adresi gerekli.");
      }
      if (password.length < 8) {
        return setMessage("Şifre en az 8 karakter olmalı.");
      }
      if (password !== passwordAgain) {
        return setMessage("Şifreler birbiriyle aynı değil.");
      }
      if (!acceptTerms) {
        return setMessage("Kullanım koşullarını kabul etmelisin.");
      }
    }

    if (mode === "login") {
      if (!login.trim()) {
        return setMessage("Kullanıcı adı veya e-posta gerekli.");
      }
      if (!password) {
        return setMessage("Şifre gerekli.");
      }
    }

    if (mode === "forgot" && !email.trim()) {
      return setMessage("E-posta adresi gerekli.");
    }

    if (mode === "reset") {
      if (!resetToken.trim()) {
        return setMessage("Sıfırlama tokenı bulunamadı.");
      }
      if (password.length < 8) {
        return setMessage("Yeni şifre en az 8 karakter olmalı.");
      }
      if (password !== passwordAgain) {
        return setMessage("Şifreler birbiriyle aynı değil.");
      }
    }

    setLoading(true);

    try {
      if (mode === "login") {
        await loginUser({
          login: login.trim(),
          password,
        });
        onLogin();
        return;
      }

      if (mode === "register") {
        await registerUser({
          username: username.trim().toLowerCase(),
          email: email.trim().toLowerCase(),
          password,
          full_name: fullName.trim() || undefined,
        });
        onLogin();
        return;
      }

      if (mode === "forgot") {
        const response = await forgotPassword(
          email.trim().toLowerCase(),
        );
        setMessage(response.message);
        setSuccess(true);

        if (response.reset_url) {
          setResetUrl(response.reset_url);
          const url = new URL(response.reset_url);
          const token = url.searchParams.get("reset_token");
          if (token) setResetToken(token);
        }
        return;
      }

      const response = await resetPassword({
        token: resetToken.trim(),
        password,
        password_again: passwordAgain,
      });

      setMessage(response.message);
      setSuccess(true);
      setPassword("");
      setPasswordAgain("");

      window.history.replaceState(
        {},
        document.title,
        window.location.pathname,
      );

      window.setTimeout(() => {
        changeMode("login");
      }, 1200);
    } catch (error: unknown) {
      setMessage(extractErrorMessage(error));
      setSuccess(false);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div
      className="mx-auto max-w-xl rounded-3xl border border-cyan-400/20 bg-[#070b1f]/90 p-7 shadow-2xl shadow-cyan-500/10"
      onKeyDown={(event) => {
        if (event.key === "Enter" && !loading) {
          event.preventDefault();
          void submit();
        }
      }}
    >
      <div className="mb-6">
        <span className="text-xs font-black tracking-[0.18em] text-cyan-300">
          QUANTUMEDGE SECURE ACCOUNT
        </span>
        <h2 className="mt-2 text-3xl font-black">
          {modeTitle(mode)}
        </h2>
        <p className="mt-2 text-sm text-slate-400">
          {modeDescription(mode)}
        </p>
      </div>

      {(mode === "login" || mode === "register") && (
        <div className="mb-5 grid grid-cols-2 rounded-2xl bg-white/5 p-1">
          <button
            type="button"
            onClick={() => changeMode("login")}
            className={`rounded-xl py-3 font-bold ${
              mode === "login"
                ? "bg-cyan-500 text-black"
                : "text-slate-300"
            }`}
          >
            Giriş
          </button>
          <button
            type="button"
            onClick={() => changeMode("register")}
            className={`rounded-xl py-3 font-bold ${
              mode === "register"
                ? "bg-cyan-500 text-black"
                : "text-slate-300"
            }`}
          >
            Üye Ol
          </button>
        </div>
      )}

      <div className="space-y-3">
        {mode === "login" && (
          <>
            <AuthInput
              label="Kullanıcı adı veya e-posta"
              value={login}
              onChange={setLogin}
              autoComplete="username"
            />
            <PasswordInput
              label="Şifre"
              value={password}
              onChange={setPassword}
              visible={showPassword}
              onToggle={() => setShowPassword(!showPassword)}
              autoComplete="current-password"
            />
            <button
              type="button"
              onClick={() => changeMode("forgot")}
              className="w-full text-right text-sm font-bold text-cyan-300 hover:text-cyan-200"
            >
              Şifremi unuttum
            </button>
          </>
        )}

        {mode === "register" && (
          <>
            <AuthInput
              label="Kullanıcı adı"
              value={username}
              onChange={setUsername}
              autoComplete="username"
            />
            <AuthInput
              label="E-posta"
              value={email}
              onChange={setEmail}
              type="email"
              autoComplete="email"
            />
            <AuthInput
              label="Ad Soyad"
              value={fullName}
              onChange={setFullName}
              autoComplete="name"
            />
            <PasswordInput
              label="Şifre"
              value={password}
              onChange={setPassword}
              visible={showPassword}
              onToggle={() => setShowPassword(!showPassword)}
              autoComplete="new-password"
            />
            <PasswordInput
              label="Şifre tekrar"
              value={passwordAgain}
              onChange={setPasswordAgain}
              visible={showPasswordAgain}
              onToggle={() =>
                setShowPasswordAgain(!showPasswordAgain)
              }
              autoComplete="new-password"
            />
            <label className="flex items-start gap-3 rounded-xl border border-white/10 bg-white/5 p-3 text-sm text-slate-300">
              <input
                type="checkbox"
                checked={acceptTerms}
                onChange={(event) =>
                  setAcceptTerms(event.target.checked)
                }
                className="mt-1"
              />
              Kullanım koşullarını ve risk bildirimini kabul ediyorum.
            </label>
          </>
        )}

        {mode === "forgot" && (
          <>
            <AuthInput
              label="Kayıtlı e-posta adresi"
              value={email}
              onChange={setEmail}
              type="email"
              autoComplete="email"
            />
            <div className="rounded-xl border border-cyan-400/10 bg-cyan-500/5 p-3 text-xs text-cyan-100">
              Hesabın kayıtlıysa 30 dakika geçerli sıfırlama
              bağlantısı oluşturulur.
            </div>
          </>
        )}

        {mode === "reset" && (
          <>
            {!resetToken && (
              <AuthInput
                label="Sıfırlama tokenı"
                value={resetToken}
                onChange={setResetToken}
                autoComplete="off"
              />
            )}
            <PasswordInput
              label="Yeni şifre"
              value={password}
              onChange={setPassword}
              visible={showPassword}
              onToggle={() => setShowPassword(!showPassword)}
              autoComplete="new-password"
            />
            <PasswordInput
              label="Yeni şifre tekrar"
              value={passwordAgain}
              onChange={setPasswordAgain}
              visible={showPasswordAgain}
              onToggle={() =>
                setShowPasswordAgain(!showPasswordAgain)
              }
              autoComplete="new-password"
            />
          </>
        )}

        <button
          type="button"
          disabled={loading}
          onClick={() => void submit()}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-500 py-3 font-black text-black hover:bg-emerald-400 disabled:opacity-50"
        >
          {modeIcon(mode)}
          {loading ? "İşlem yapılıyor..." : modeButton(mode)}
        </button>

        {(mode === "forgot" || mode === "reset") && (
          <button
            type="button"
            onClick={() => changeMode("login")}
            className="w-full rounded-xl border border-white/10 bg-white/5 py-3 font-bold text-slate-200"
          >
            Giriş ekranına dön
          </button>
        )}

        {resetUrl && mode === "forgot" && (
          <div className="rounded-xl border border-yellow-400/20 bg-yellow-500/10 p-3">
            <div className="mb-2 text-xs font-bold text-yellow-200">
              Yerel geliştirme sıfırlama bağlantısı
            </div>
            <div className="break-all text-xs text-yellow-100">
              {resetUrl}
            </div>
            <button
              type="button"
              onClick={async () => {
                await navigator.clipboard.writeText(resetUrl);
                setMessage("Sıfırlama bağlantısı kopyalandı.");
                setSuccess(true);
              }}
              className="mt-3 flex items-center gap-2 rounded-lg bg-yellow-400 px-3 py-2 text-xs font-black text-black"
            >
              <Copy size={14} />
              Bağlantıyı kopyala
            </button>
          </div>
        )}

        <div className="flex items-center justify-center gap-2 rounded-xl border border-cyan-400/10 bg-cyan-500/5 p-3 text-xs text-cyan-200">
          <ShieldCheck size={16} />
          Şifreler düz metin olarak saklanmaz.
        </div>

        {message && (
          <div
            className={`rounded-xl border p-3 text-sm ${
              success
                ? "border-emerald-400/20 bg-emerald-500/10 text-emerald-200"
                : "border-red-400/20 bg-red-500/10 text-red-200"
            }`}
          >
            {message}
          </div>
        )}
      </div>
    </div>
  );
}

function modeTitle(mode: Mode): string {
  if (mode === "register") return "Ücretsiz Hesap Oluştur";
  if (mode === "forgot") return "Şifremi Unuttum";
  if (mode === "reset") return "Yeni Şifre Belirle";
  return "Giriş Yap";
}

function modeDescription(mode: Mode): string {
  if (mode === "forgot") {
    return "Kayıtlı e-posta adresine şifre sıfırlama bağlantısı gönder.";
  }
  if (mode === "reset") {
    return "Hesabın için yeni ve güçlü bir şifre belirle.";
  }
  return "Kullanıcı adı/e-posta ve şifreyle güvenli şekilde devam et.";
}

function modeButton(mode: Mode): string {
  if (mode === "register") return "Ücretsiz Üye Ol";
  if (mode === "forgot") return "Sıfırlama Bağlantısı Oluştur";
  if (mode === "reset") return "Şifreyi Güncelle";
  return "Giriş Yap";
}

function modeIcon(mode: Mode) {
  if (mode === "register") return <UserPlus size={18} />;
  if (mode === "forgot") return <Mail size={18} />;
  if (mode === "reset") return <KeyRound size={18} />;
  return <LogIn size={18} />;
}

function AuthInput({
  label,
  value,
  onChange,
  type = "text",
  autoComplete,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: string;
  autoComplete?: string;
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs font-bold text-slate-400">
        {label}
      </span>
      <input
        type={type}
        value={value}
        autoComplete={autoComplete}
        onChange={(event) => onChange(event.target.value)}
        className="w-full rounded-xl border border-white/10 bg-white/5 px-4 py-3 outline-none focus:border-cyan-400"
      />
    </label>
  );
}

function PasswordInput({
  label,
  value,
  onChange,
  visible,
  onToggle,
  autoComplete,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  visible: boolean;
  onToggle: () => void;
  autoComplete: string;
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs font-bold text-slate-400">
        {label}
      </span>
      <div className="relative">
        <input
          type={visible ? "text" : "password"}
          value={value}
          autoComplete={autoComplete}
          onChange={(event) => onChange(event.target.value)}
          className="w-full rounded-xl border border-white/10 bg-white/5 px-4 py-3 pr-12 outline-none focus:border-cyan-400"
        />
        <button
          type="button"
          onClick={onToggle}
          aria-label={visible ? "Şifreyi gizle" : "Şifreyi göster"}
          className="absolute inset-y-0 right-0 flex w-12 items-center justify-center text-slate-400 hover:text-cyan-300"
        >
          {visible ? <EyeOff size={18} /> : <Eye size={18} />}
        </button>
      </div>
    </label>
  );
}

function extractErrorMessage(error: unknown): string {
  const anyError = error as any;
  const detail = anyError?.response?.data?.detail;

  if (typeof detail === "string") return detail;

  if (Array.isArray(detail)) {
    const messages = detail
      .map((item: FastApiValidationItem) => {
        const field = Array.isArray(item.loc)
          ? item.loc.filter((part) => part !== "body").join(".")
          : "";
        return field && item.msg
          ? `${field}: ${item.msg}`
          : item.msg || "Geçersiz alan.";
      })
      .filter(Boolean);

    return messages.join(" | ") || "Gönderilen bilgiler geçersiz.";
  }

  if (detail && typeof detail === "object") {
    try {
      return JSON.stringify(detail);
    } catch {
      return "Sunucu doğrulama hatası oluştu.";
    }
  }

  if (typeof anyError?.message === "string") {
    return anyError.message;
  }

  return "İşlem başarısız oldu.";
}
