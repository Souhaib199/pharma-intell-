import { FormEvent, useRef, useState } from "react";
import { Save } from "lucide-react";

import { createPharmacy, updatePharmacy, type PharmacyInput } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { Modal } from "../../components/ui/Feedback";
import { useDirtyForm } from "../../app/navigation/UnsavedChangesProvider";
import type { Pharmacy, PharmacyStatus } from "../../types/api";

type PharmacyFormValues = {
  legal_name: string;
  trade_name: string;
  customer_code: string;
  country_code: string;
  region_code: string;
  region_name: string;
  locality: string;
  postal_address: string;
  latitude: string;
  longitude: string;
  business_phone: string;
  business_email: string;
  status: PharmacyStatus;
};

function valuesFrom(pharmacy: Pharmacy | null): PharmacyFormValues {
  return {
    legal_name: pharmacy?.legal_name || "",
    trade_name: pharmacy?.trade_name || "",
    customer_code: pharmacy?.customer_code || "",
    country_code: pharmacy?.country_code || "DZ",
    region_code: pharmacy?.region_code || "",
    region_name: pharmacy?.region_name || "",
    locality: pharmacy?.locality || "",
    postal_address: pharmacy?.postal_address || "",
    latitude: pharmacy?.latitude || "",
    longitude: pharmacy?.longitude || "",
    business_phone: pharmacy?.business_phone || "",
    business_email: pharmacy?.business_email || "",
    status: pharmacy?.status || "active",
  };
}

function optional(value: string) { return value.trim() || null; }

export function PharmacyForm({ pharmacy, onClose, onSaved }: { pharmacy: Pharmacy | null; onClose: () => void; onSaved: (pharmacy: Pharmacy) => void }) {
  const editing = Boolean(pharmacy);
  const [form, setForm] = useState(() => valuesFrom(pharmacy));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const initial = useRef(JSON.stringify(valuesFrom(pharmacy))).current;
  const { markClean } = useDirtyForm(JSON.stringify(form) !== initial);
  const set = (field: keyof PharmacyFormValues, value: string) => setForm((current) => ({ ...current, [field]: value }));

  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    const base: PharmacyInput = {
      legal_name: form.legal_name,
      trade_name: optional(form.trade_name),
      country_code: form.country_code,
      region_code: optional(form.region_code),
      region_name: optional(form.region_name),
      locality: optional(form.locality),
      postal_address: optional(form.postal_address),
      latitude: optional(form.latitude),
      longitude: optional(form.longitude),
      business_phone: optional(form.business_phone),
      business_email: optional(form.business_email),
    };
    try {
      const next = editing
        ? await updatePharmacy(pharmacy!.id, { ...base, status: form.status })
        : await createPharmacy({ ...base, customer_code: form.customer_code });
      markClean(); onSaved(next);
    } catch (cause) {
      setError(cause instanceof ApiClientError ? cause.message : "Pharmacy could not be saved.");
    } finally { setBusy(false); }
  }

  return <Modal title={editing ? "Edit pharmacy" : "Add pharmacy"} onClose={onClose}><form className="modalForm pharmacyForm" onSubmit={submit}>
    <p className="modalIntro">{editing ? "Keep the customer record current for future ordering and delivery workflows." : "Create a professional customer record. Only business contact information is collected."}</p>
    <div className="formSectionTitle formFull"><span>Identity</span><small>Commercial customer name and code</small></div>
    <label className="formField"><span className="fieldLabel">Legal name</span><input className="textInput" required value={form.legal_name} onChange={(event) => set("legal_name", event.target.value)} /></label>
    <label className="formField"><span className="fieldLabel">Trade name <small>Optional</small></span><input className="textInput" value={form.trade_name} onChange={(event) => set("trade_name", event.target.value)} /></label>
    <label className="formField"><span className="fieldLabel">Customer code</span><input className="textInput" required={!editing} disabled={editing || busy} placeholder="PHA-000001" value={form.customer_code} onChange={(event) => set("customer_code", event.target.value.toUpperCase())} /><small>{editing ? "Stable identifier; it cannot be changed." : "Use 3-32 uppercase letters, numbers, or hyphens."}</small></label>
    {editing ? <label className="formField"><span className="fieldLabel">Status</span><select className="selectInput" value={form.status} onChange={(event) => set("status", event.target.value)}><option value="active">Active</option><option value="inactive">Inactive</option><option value="suspended">Suspended</option></select></label> : null}
    <div className="formSectionTitle formFull"><span>Location</span><small>Configurable country and locality details</small></div>
    <label className="formField"><span className="fieldLabel">Country code</span><input className="textInput" required maxLength={2} value={form.country_code} onChange={(event) => set("country_code", event.target.value.toUpperCase())} /></label>
    <label className="formField"><span className="fieldLabel">Region / wilaya code <small>Optional</small></span><input className="textInput" placeholder="16" value={form.region_code} onChange={(event) => set("region_code", event.target.value)} /></label>
    <label className="formField"><span className="fieldLabel">Region / wilaya name <small>Optional</small></span><input className="textInput" placeholder="Alger" value={form.region_name} onChange={(event) => set("region_name", event.target.value)} /></label>
    <label className="formField"><span className="fieldLabel">City / locality <small>Optional</small></span><input className="textInput" placeholder="Bab Ezzouar" value={form.locality} onChange={(event) => set("locality", event.target.value)} /></label>
    <label className="formField formFull"><span className="fieldLabel">Postal address <small>Optional</small></span><textarea className="textInput textArea" rows={3} value={form.postal_address} onChange={(event) => set("postal_address", event.target.value)} /></label>
    <div className="formSectionTitle formFull"><span>Business contact</span><small>No personal contact details required</small></div>
    <label className="formField"><span className="fieldLabel">Business phone <small>Optional</small></span><input className="textInput" type="tel" value={form.business_phone} onChange={(event) => set("business_phone", event.target.value)} /></label>
    <label className="formField"><span className="fieldLabel">Business email <small>Optional</small></span><input className="textInput" type="email" value={form.business_email} onChange={(event) => set("business_email", event.target.value)} /></label>
    <label className="formField"><span className="fieldLabel">Latitude <small>Optional</small></span><input className="textInput" type="number" min="-90" max="90" step="0.000001" value={form.latitude} onChange={(event) => set("latitude", event.target.value)} /></label>
    <label className="formField"><span className="fieldLabel">Longitude <small>Optional</small></span><input className="textInput" type="number" min="-180" max="180" step="0.000001" value={form.longitude} onChange={(event) => set("longitude", event.target.value)} /></label>
    {error ? <div className="formError formFull" role="alert">{error}</div> : null}
    <div className="formActions formFull"><button className="secondaryButton" type="button" onClick={onClose}>Cancel</button><button className="primaryButton" disabled={busy}><Save size={17} />{busy ? "Saving..." : editing ? "Save changes" : "Create pharmacy"}</button></div>
  </form></Modal>;
}
