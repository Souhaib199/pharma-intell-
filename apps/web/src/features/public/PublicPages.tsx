import { FormEvent, useState } from "react";
import { ArrowRight, Building2, Check, ChevronRight, CircleHelp, Hospital, Moon, Pill, ShieldCheck, Sun, Store, Stethoscope, UsersRound } from "lucide-react";
import { Link } from "react-router-dom";

import { AuthWordmark } from "../auth/AuthWordmark";
import { LanguageSwitcher, useI18n } from "../../lib/i18n";
import { useTheme } from "../../app/theme/ThemeProvider";

const solutionItems = [
  { icon: Building2, title: "Distribution operations", copy: "Coordinate catalog, inventory, orders, finance, quality, and delivery work in one operational view.", to: "/app/login" },
  { icon: Store, title: "Pharmacy management", copy: "Give pharmacy teams a private workspace for supply, stock control, retail POS, and intelligence.", to: "/portal/login" },
  { icon: Stethoscope, title: "Medical professionals", copy: "Keep practice workflows and authorized clinical records in a dedicated professional workspace.", to: "/professional/login" },
  { icon: Hospital, title: "Hospitals and clinics", copy: "Coordinate departments, care scope, stock, procurement, and institutional commercial work.", to: "/institution/login" },
  { icon: Pill, title: "POS and retail intelligence", copy: "Support pharmacy counter sales, daily closing, stock awareness, and retail reporting.", to: "/portal/login" },
  { icon: UsersRound, title: "Medicine marketplace", copy: "Connect consumers with participating pharmacies through a separate marketplace identity.", to: "/market" },
] as const;

function ThemeButton() {
  const { theme, setTheme } = useTheme();
  const dark = theme === "dark";
  return <button className="publicIconButton" type="button" aria-label={dark ? "Use light mode" : "Use dark mode"} title={dark ? "Use light mode" : "Use dark mode"} onClick={() => setTheme(dark ? "light" : "dark")}>{dark ? <Sun size={18} /> : <Moon size={18} />}</button>;
}

function PublicHeader() {
  const { t } = useI18n();
  return <header className="publicHeader"><Link className="publicBrand" to="/" aria-label={t("Go to MedixOS home")}><img src="/medixos-logo-light.png" alt="MedixOS" /></Link><nav className="publicNav" aria-label={t("Public navigation")}><Link to="/#product">{t("Product")}</Link><Link to="/#solutions">{t("Solutions")}</Link><Link to="/#pharmacies">{t("For pharmacies")}</Link><Link to="/#healthcare">{t("For healthcare")}</Link><Link to="/market">{t("Marketplace")}</Link><Link to="/#about">{t("About")}</Link><Link to="/contact">{t("Contact")}</Link></nav><div className="publicHeaderActions"><LanguageSwitcher /><ThemeButton /><Link className="publicSignIn" to="/login">{t("Sign in")}</Link><Link className="publicCta" to="/login">{t("Get started")} <ArrowRight size={16} /></Link></div></header>;
}

function PublicFooter() {
  const { t } = useI18n();
  return <footer className="publicFooter"><Link className="publicFooterBrand" to="/"><img src="/medixos-logo-light.png" alt="MedixOS" /></Link><span>{t("Healthcare operations, made clear")}</span><div><Link to="/login">{t("Sign in")}</Link><Link to="/contact">{t("Contact")}</Link><Link to="/market">{t("Marketplace")}</Link></div></footer>;
}

function ContactSection() {
  const { t } = useI18n();
  const [submitted, setSubmitted] = useState(false);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitted(true);
  }
  return <section className="publicContact" id="contact"><div><p className="publicEyebrow">{t("Contact")}</p><h2>{t("Start with a clear conversation.")}</h2><p>{t("Tell us what your team needs. This team-demo form is ready for a delivery endpoint, but it does not send or claim to send messages yet.")}</p><div className="publicContactNote"><CircleHelp size={17} /><span>{t("No company address or contact details are published until they are configured by the operator.")}</span></div></div><form className="publicContactForm" onSubmit={submit}><label htmlFor="contact-name">{t("Name")}</label><input id="contact-name" name="name" required autoComplete="name" /><label htmlFor="contact-email">{t("Work email")}</label><input id="contact-email" name="email" type="email" required autoComplete="email" /><label htmlFor="contact-message">{t("How can we help?")}</label><textarea id="contact-message" name="message" required rows={4} /><button className="publicCta" type="submit">{t("Prepare message")} <ArrowRight size={16} /></button>{submitted ? <p className="publicFormStatus" role="status">{t("No message was sent. Connect the configured contact endpoint before enabling delivery.")}</p> : null}</form></section>;
}

export function ContactPage() {
  return <div className="publicSite"><PublicHeader /><main><ContactSection /></main><PublicFooter /></div>;
}

export function LandingPage() {
  const { t } = useI18n();
  return <div className="publicSite"><PublicHeader /><main>
    <section className="publicHero" id="product"><div className="publicHeroCopy"><p className="publicEyebrow">{t("MedixOS healthcare operations")}</p><h1>{t("Healthcare operations, made clear.")}</h1><p>{t("One calm operating layer for pharmaceutical distribution, pharmacies, medical practices, hospitals, clinics, and medicine access.")}</p><div className="publicHeroActions"><Link className="publicCta" to="/login">{t("Choose your workspace")} <ArrowRight size={16} /></Link><Link className="publicTextLink" to="/#solutions">{t("Explore the platform")} <ChevronRight size={16} /></Link></div><div className="publicProof"><span><Check size={15} />{t("Separate workspaces")}</span><span><Check size={15} />{t("Controlled access")}</span><span><Check size={15} />{t("Built for growth")}</span></div></div><div className="publicHeroSignal" aria-label={t("MedixOS platform overview")}><div className="signalTop"><span>{t("Platform signal")}</span><strong>{t("Ready for the next decision")}</strong></div><div className="signalLines"><div><span>{t("Distribution")}</span><b>{t("Connected")}</b></div><div><span>{t("Pharmacy")}</span><b>{t("Private workspace")}</b></div><div><span>{t("Healthcare")}</span><b>{t("Scoped access")}</b></div><div><span>{t("Marketplace")}</span><b>{t("Opt-in network")}</b></div></div><div className="signalFooter"><ShieldCheck size={17} /><span>{t("Business rules stay server-authoritative")}</span></div></div></section>
    <section className="publicSection" id="solutions"><div className="publicSectionIntro"><p className="publicEyebrow">{t("One platform, distinct workspaces")}</p><h2>{t("Built around the way healthcare teams actually work.")}</h2><p>{t("Each surface has its own boundary, permissions, and workflow while sharing a dependable operational foundation.")}</p></div><div className="solutionGrid">{solutionItems.map(({ icon: Icon, title, copy, to }) => <Link className="solutionItem" to={to} key={title}><span className="solutionIcon"><Icon size={19} /></span><span><strong>{t(title)}</strong><small>{t(copy)}</small></span><ChevronRight size={17} /></Link>)}</div></section>
    <section className="publicSplit" id="pharmacies"><div className="publicSplitMarker"><Store size={21} /><span>{t("For pharmacies")}</span></div><div><h2>{t("A private workspace for the pharmacy day.")}</h2><p>{t("Supply ordering, inventory, expiry attention, POS, returns, reports, and account visibility stay close to the team using them.")}</p><Link className="publicTextLink" to="/portal/login">{t("Open pharmacy access")} <ArrowRight size={16} /></Link></div></section>
    <section className="publicSplit publicSplitAlt" id="healthcare"><div className="publicSplitMarker"><Hospital size={21} /><span>{t("For healthcare")}</span></div><div><h2>{t("Clear boundaries for clinical and institutional work.")}</h2><p>{t("Professional and institutional workspaces keep care scope, patient records, procurement, and commercial operations separated and explicit.")}</p><div className="publicInlineLinks"><Link className="publicTextLink" to="/professional/login">{t("Professional access")} <ArrowRight size={16} /></Link><Link className="publicTextLink" to="/institution/login">{t("Institution access")} <ArrowRight size={16} /></Link></div></div></section>
    <section className="publicMarketBand" id="about"><div><p className="publicEyebrow">{t("Medicine marketplace")}</p><h2>{t("A more direct path to medicine availability.")}</h2><p>{t("Consumers can search participating pharmacies through a separate marketplace account. Pharmacy participation remains opt-in and operationally controlled.")}</p></div><Link className="publicCta publicCtaLight" to="/market">{t("Explore marketplace")} <ArrowRight size={16} /></Link></section>
    <ContactSection />
  </main><PublicFooter /></div>;
}

export function LoginGatewayPage() {
  const { t } = useI18n();
  const accessItems = [
    [Building2, "Distribution team", "Internal administration, catalog, orders, inventory, finance, and operations.", "/app/login"],
    [Store, "Pharmacy team", "Private pharmacy ordering, management, POS, and retail intelligence.", "/portal/login"],
    [Stethoscope, "Medical professional", "Practice workspace for authorized clinical and equipment workflows.", "/professional/login"],
    [Hospital, "Hospital or clinic", "Institutional care, procurement, stock, and commercial workspace.", "/institution/login"],
    [Pill, "Marketplace consumer", "Search medicine availability and manage your consumer marketplace account.", "/market/login"],
  ] as const;
  return <div className="publicSite loginGateway"><PublicHeader /><main className="gatewayMain"><div className="gatewayIntro"><AuthWordmark className="gatewayWordmark" /><p className="publicEyebrow">{t("Sign in to MedixOS")}</p><h1>{t("Choose the workspace that fits your role.")}</h1><p>{t("MedixOS keeps access focused. Choose the existing sign-in surface for the account or organization you already use.")}</p></div><div className="accessGrid">{accessItems.map(([Icon, title, copy, to]) => <Link className="accessItem" to={to} key={to}><span className="solutionIcon"><Icon size={19} /></span><span><strong>{t(title)}</strong><small>{t(copy)}</small></span><ArrowRight size={17} /></Link>)}</div><Link className="gatewayBack" to="/">{t("Back to MedixOS")}</Link></main><PublicFooter /></div>;
}
