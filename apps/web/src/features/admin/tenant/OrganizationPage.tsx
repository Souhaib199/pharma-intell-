import { FormEvent, useEffect, useRef, useState } from "react";
import { Save } from "lucide-react";

import { getTenant, updateTenant } from "../../../api/admin";
import { ApiClientError } from "../../../api/client";
import { useAuth } from "../../../auth/AuthContext";
import { InlineError, LoadingBlock, PageLoader, StatusBadge } from "../../../components/ui/Feedback";
import { useToast } from "../../../components/ui/ToastContext";
import { useDirtyForm } from "../../../app/navigation/UnsavedChangesProvider";
import type { Tenant } from "../../../types/api";
import { PageFrame } from "../OverviewPage";

export function OrganizationPage() {
  const { hasPermission } = useAuth();
  const { notify } = useToast();
  const [tenant, setTenant] = useState<Tenant | null>(null);
  const [form, setForm] = useState({ legal_name: "", display_name: "", country_code: "", default_currency_code: "", default_timezone: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const initial = useRef("");
  const { markClean } = useDirtyForm(Boolean(tenant) && JSON.stringify(form) !== initial.current);
  const canManage = hasPermission("tenant.manage");

  const load = () => { setError(""); getTenant().then((next) => { const nextForm = { legal_name: next.legal_name, display_name: next.display_name, country_code: next.country_code, default_currency_code: next.default_currency_code, default_timezone: next.default_timezone }; initial.current = JSON.stringify(nextForm); setTenant(next); setForm(nextForm); }).catch((cause) => setError(cause instanceof ApiClientError ? cause.message : "Organization could not be loaded.")); };
  useEffect(load, []);

  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try { const next = await updateTenant(form); markClean(); setTenant(next); notify("success", "Organization details saved."); }
    catch (cause) { const message = cause instanceof ApiClientError ? cause.message : "Organization could not be saved."; setError(message); notify("error", message); }
    finally { setBusy(false); }
  }

  if (error && !tenant) return <PageFrame title="Organization" subtitle="Manage the identity and operating defaults for this workspace."><InlineError message={error} onRetry={load} /></PageFrame>;
  if (!tenant) return <PageFrame title="Organization" subtitle="Manage the identity and operating defaults for this workspace."><LoadingBlock label="Loading organization" /></PageFrame>;
  return <PageFrame title="Organization" subtitle="Manage the identity and operating defaults for this workspace."><div className="settingsGrid"><section className="panel settingsPanel"><div className="panelHeading"><div><p className="eyebrow">Workspace profile</p><h2>Company identity</h2><p>These details are shared across your operational workspace.</p></div><StatusBadge status={tenant.status} /></div><form onSubmit={submit} className="formGrid"><Field label="Legal name" value={form.legal_name} disabled={!canManage || busy} onChange={(value) => setForm({ ...form, legal_name: value })} /><Field label="Display name" value={form.display_name} disabled={!canManage || busy} onChange={(value) => setForm({ ...form, display_name: value })} /><Field label="Country code" value={form.country_code} disabled={!canManage || busy} onChange={(value) => setForm({ ...form, country_code: value.toUpperCase() })} /><Field label="Default currency" value={form.default_currency_code} disabled={!canManage || busy} onChange={(value) => setForm({ ...form, default_currency_code: value.toUpperCase() })} /><Field label="Timezone" value={form.default_timezone} disabled={!canManage || busy} onChange={(value) => setForm({ ...form, default_timezone: value })} /><div className="formField readOnlyField"><span className="fieldLabel">Workspace slug</span><span>{tenant.slug}</span><small>Used as a stable workspace identifier.</small></div>{error ? <div className="formError formFull" role="alert">{error}</div> : null}{canManage ? <div className="formActions formFull"><button className="primaryButton" type="submit" disabled={busy}><Save size={17} />{busy ? "Saving..." : "Save changes"}</button></div> : <div className="permissionNote formFull">You have read-only access to organization settings.</div>}</form></section><aside className="panel infoPanel"><div className="iconTile"><span>PI</span></div><p className="eyebrow">Configuration boundary</p><h2>Ready for what comes next.</h2><p>Country, currency, and timezone are workspace defaults. Future country-specific rules will be configured independently from core records.</p><div className="infoRows"><div><span>Workspace ID</span><strong>{tenant.id.slice(0, 8)}...</strong></div><div><span>Created</span><strong>{new Date(tenant.created_at).toLocaleDateString()}</strong></div></div></aside></div></PageFrame>;
}

function Field({ label, value, disabled, onChange }: { label: string; value: string; disabled?: boolean; onChange: (value: string) => void }) {
  const id = label.toLowerCase().replaceAll(" ", "-");
  return <label className="formField"><span className="fieldLabel">{label}</span><input className="textInput" id={id} value={value} disabled={disabled} onChange={(event) => onChange(event.target.value)} /></label>;
}
