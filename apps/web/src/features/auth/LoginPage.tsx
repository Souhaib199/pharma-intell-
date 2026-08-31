import { FormEvent, useState } from "react";
import { Eye, EyeOff, LockKeyhole, ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";

import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { LanguageSwitcher, useI18n } from "../../lib/i18n";
import { AuthWordmark } from "./AuthWordmark";

export function LoginPage() {
  const { login } = useAuth();
  const { t } = useI18n();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    if (!email.trim() || !password) { setError(t("Enter your email and password to continue.")); return; }
    setBusy(true);
    try { await login(email.trim(), password); } catch (cause) { setError(cause instanceof ApiClientError ? cause.message : t("Sign in could not be completed.")); } finally { setBusy(false); }
  }

  return <main className="loginPage"><section className="loginAside"><div className="loginBrand"><AuthWordmark /></div><div className="loginPromise"><p className="eyebrow">{t("Distribution intelligence")}</p><h1>{t("Clarity for every critical decision.")}</h1><p>{t("A secure operating foundation for pharmaceutical teams across Algeria and the markets ahead.")}</p></div><div className="loginAsideFooter"><Link to="/">{t("Back to MedixOS")}</Link><span>{t("Trusted workspace access")}</span></div></section><section className="loginPanel"><div className="loginCard"><div className="loginCardToolbar"><LanguageSwitcher /></div><div className="mobileLoginBrand"><AuthWordmark /></div><div className="loginHeading"><span className="iconTile"><LockKeyhole size={20} /></span><p className="eyebrow">{t("Workspace access")}</p><h2>{t("Welcome back")}</h2><p>{t("Sign in to continue to your administration workspace.")}</p></div><form onSubmit={submit} noValidate><label className="fieldLabel" htmlFor="email">{t("Work email")}</label><input id="email" className="textInput" type="email" autoComplete="username" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@company.com" disabled={busy} /><label className="fieldLabel" htmlFor="password">{t("Password")}</label><div className="passwordWrap"><input id="password" className="textInput" type={showPassword ? "text" : "password"} autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} placeholder={t("Enter your password")} disabled={busy} /><button className="passwordToggle" type="button" aria-label={showPassword ? t("Hide password") : t("Show password")} onClick={() => setShowPassword((value) => !value)}>{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>{error ? <div className="formError" role="alert">{error}</div> : null}<button className="primaryButton loginButton" type="submit" disabled={busy}>{busy ? t("Signing in...") : t("Sign in")}{busy ? null : <ArrowRight size={17} />}</button></form><p className="loginNote">{t("Access is managed by your organization administrator.")}</p></div></section></main>;
}
