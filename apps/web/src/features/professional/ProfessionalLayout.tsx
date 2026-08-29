import { useEffect, useState } from "react";
import { Activity, BookOpen, Building2, LogOut, Menu, Stethoscope, X } from "lucide-react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { useProfessionalAuth } from "../../auth/ProfessionalAuthContext";
import { professionalWorkspaces } from "../../api/professional";
import { LanguageSwitcher, useI18n } from "../../lib/i18n";

const nav = [["Dashboard", "/professional/dashboard"], ["Patients", "/professional/patients"], ["Prescriptions", "/professional/prescriptions"], ["Medicines", "/professional/medicines"], ["Equipment", "/professional/equipment"], ["Support", "/professional/support"], ["Account", "/professional/account"]] as const;

export function ProfessionalLayout() {
  const { user, logout, selectWorkspace } = useProfessionalAuth();
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const [workspaces, setWorkspaces] = useState(user ? [user.workspace] : []);
  const location = useLocation();
  useEffect(() => { setOpen(false); }, [location.pathname]);
  useEffect(() => { if (user) professionalWorkspaces(user.workspace.id).then(setWorkspaces).catch(() => undefined); }, [user]);
  async function changeWorkspace(id: string) { if (id === user?.workspace.id) return; await selectWorkspace(id); window.location.assign("/professional/dashboard"); }
  return <div className="professionalWorkspace">
    {open ? <button className="professionalScrim" aria-label={t("Close navigation")} onClick={() => setOpen(false)} /> : null}
    <aside className={`professionalNav ${open ? "professionalNavOpen" : ""}`}>
      <div className="professionalBrand"><span className="professionalMark"><Stethoscope size={19} /></span><span><strong>Pharma Intelligence</strong><small>{t("Professional workspace")}</small></span><button className="professionalIconButton" onClick={() => setOpen(false)} aria-label={t("Close navigation")}><X size={18} /></button></div>
      <div className="professionalWorkspacePicker"><label htmlFor="professional-workspace">{t("Workspace")}</label><select id="professional-workspace" value={user?.workspace.id || ""} onChange={(event) => void changeWorkspace(event.target.value)}>{workspaces.map((workspace) => <option value={workspace.id} key={workspace.id}>{workspace.display_name}</option>)}</select><small>{user?.workspace.role.replace("_", " ")}</small></div>
      <nav aria-label={t("Professional workspace")}>{nav.map(([label, to]) => <NavLink key={to} to={to} className={({ isActive }) => `professionalNavItem ${isActive ? "active" : ""}`}><span>{t(label)}</span></NavLink>)}</nav>
      <div className="professionalNavFooter"><span>{t("Clinical access is workspace-scoped.")}</span><button onClick={() => void logout()}><LogOut size={16} />{t("Sign out")}</button></div>
    </aside>
    <main className="professionalMain"><header className="professionalTopbar"><button className="professionalMenuButton" onClick={() => setOpen(true)} aria-label={t("Open navigation")}><Menu size={20} /></button><div><span className="professionalEyebrow">{user?.profile?.professional_title || t("Medical practices")}</span><strong>{user?.profile?.full_name || user?.email}</strong></div><div className="professionalTopbarRight"><LanguageSwitcher /><Building2 size={17} /><span>{user?.workspace.display_name}</span></div></header><div className="professionalContent"><Outlet /></div></main>
  </div>;
}
