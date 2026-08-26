import { FormEvent, useState } from "react";
import { Eye, EyeOff, LockKeyhole, ArrowRight } from "lucide-react";

import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";

export function LoginPage() {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    if (!email.trim() || !password) { setError("Enter your email and password to continue."); return; }
    setBusy(true);
    try { await login(email.trim(), password); } catch (cause) { setError(cause instanceof ApiClientError ? cause.message : "Sign in could not be completed."); } finally { setBusy(false); }
  }

  return <main className="loginPage"><section className="loginAside"><div className="loginBrand"><span className="brandMark">PI</span><span>Pharma Intelligence</span></div><div className="loginPromise"><p className="eyebrow">Distribution intelligence</p><h1>Clarity for every critical decision.</h1><p>A secure operating foundation for pharmaceutical teams across Algeria and the markets ahead.</p></div><div className="loginAsideFooter"><span>Trusted workspace access</span><span>v0.1 foundation</span></div></section><section className="loginPanel"><div className="loginCard"><div className="mobileLoginBrand"><span className="brandMark">PI</span><strong>Pharma Intelligence</strong></div><div className="loginHeading"><span className="iconTile"><LockKeyhole size={20} /></span><p className="eyebrow">Workspace access</p><h2>Welcome back</h2><p>Sign in to continue to your administration workspace.</p></div><form onSubmit={submit} noValidate><label className="fieldLabel" htmlFor="email">Work email</label><input id="email" className="textInput" type="email" autoComplete="username" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@company.com" disabled={busy} /><label className="fieldLabel" htmlFor="password">Password</label><div className="passwordWrap"><input id="password" className="textInput" type={showPassword ? "text" : "password"} autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Enter your password" disabled={busy} /><button className="passwordToggle" type="button" aria-label={showPassword ? "Hide password" : "Show password"} onClick={() => setShowPassword((value) => !value)}>{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>{error ? <div className="formError" role="alert">{error}</div> : null}<button className="primaryButton loginButton" type="submit" disabled={busy}>{busy ? "Signing in..." : "Sign in"}{busy ? null : <ArrowRight size={17} />}</button></form><p className="loginNote">Access is managed by your organization administrator.</p></div></section></main>;
}
