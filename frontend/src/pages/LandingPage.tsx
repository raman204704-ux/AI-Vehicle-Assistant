import {
  ArrowRight,
  BellRing,
  Bot,
  Camera,
  CheckCircle2,
  FileText,
  Gauge,
  ReceiptText,
  ShieldCheck,
  Smartphone,
  Sparkles,
} from "lucide-react";
import { useEffect } from "react";
import { Link } from "react-router-dom";

import { warmUpBackend } from "../api";
import {
  HighwayCruiserStrip,
  LiveGaugeCluster,
  ScrollReveal,
  ShowroomReel,
} from "../components/AutomotiveMotion";

const FEATURES = [
  {
    icon: Camera,
    title: "AI Mechanic + Photo Diagnosis",
    description:
      "Snap a photo of a dashboard warning light or wear issue. Gemini Vision and Web RAG give odometer-aware, source-cited advice.",
  },
  {
    icon: FileText,
    title: "Smart Invoice OCR & Vault",
    description:
      "Upload PDF or image service bills to auto-extract dates, odometer, and costs while tracking RC, Insurance, and PUC expirations.",
  },
  {
    icon: BellRing,
    title: "Email & WhatsApp Reminders",
    description:
      "Never miss a service interval or policy renewal with automated daily checks via Email, WhatsApp, and browser alerts.",
  },
  {
    icon: ReceiptText,
    title: "Expense & Service Analytics",
    description:
      "Build a chronological service timeline and visualize monthly spending, category breakdowns, and multi-vehicle comparisons.",
  },
  {
    icon: Bot,
    title: "Maintenance AI Predictions",
    description:
      "Combines verified manufacturer intervals with your running kilometers and history to forecast what is due next.",
  },
  {
    icon: Smartphone,
    title: "RTO Decoder & Installable PWA",
    description:
      "Auto-decodes Indian state & RTO city from your number plate and installs cleanly on Android, iOS, or desktop.",
  },
];

const SHOWCASE_CARDS = [
  {
    src: "/media/hero-motorcycle.jpg",
    badge: "TWO-WHEELERS",
    title: "Motorcycles & Scooters",
    text: "Track chain maintenance, engine oil grades, brake pads, and PUC expiry — with instant Indian RTO decoding from your plate.",
    alt: "Black street motorcycle at night with illuminated halo headlight",
  },
  {
    src: "/media/hero-cockpit.jpg",
    badge: "DIAGNOSTICS",
    title: "Live Cockpit Intelligence",
    text: "Streaming SSE answers grounded in official manuals and your exact odometer, fuel type, and logged service history.",
    alt: "Modern vehicle digital instrument cluster illuminated at night",
  },
  {
    src: "/media/hero-garage.jpg",
    badge: "WORKSHOP READY",
    title: "From Service Bay to Vault",
    text: "Drop in garage bills to auto-sync expenses, service timelines, and next-due predictions in seconds.",
    alt: "Car raised on a red hydraulic lift inside a sleek modern service bay",
  },
];

const STEPS = [
  {
    step: "01",
    title: "Add your car or bike",
    description:
      "Enter your make, model, fuel type, odometer, and registration plate — Motorly decodes your RTO region automatically.",
  },
  {
    step: "02",
    title: "Upload bills or ask AI Mechanic",
    description:
      "Drop in service invoices for automatic OCR extraction, or ask AI Mechanic with text or a photo for instant cited guidance.",
  },
  {
    step: "03",
    title: "Stay ahead automatically",
    description:
      "Track spending trends and receive timely Email, WhatsApp, and in-app alerts before services or documents expire.",
  },
];

export function LandingPage() {
  useEffect(() => {
    warmUpBackend();
  }, []);

  return (
    <div className="landing-page">
      <header className="landing-nav">
        <Link className="landing-brand" to="/">
          <span className="brand-mark">
            <Gauge size={20} strokeWidth={2.2} />
          </span>
          <span>
            <strong>motorly</strong>
            <small>VEHICLE CARE</small>
          </span>
        </Link>

        <nav className="landing-links" aria-label="Landing navigation">
          <a href="#cockpit">Cockpit</a>
          <a href="#gallery">Garage</a>
          <a href="#features">Features</a>
          <a href="#how-it-works">How it works</a>
        </nav>

        <div className="landing-nav-actions">
          <Link className="button secondary" to="/login">
            Sign in
          </Link>
          <Link className="button primary" to="/register">
            Get started <ArrowRight size={15} />
          </Link>
        </div>
      </header>

      <main>
        <section className="landing-hero has-motion-bg">
          <div className="landing-hero-backdrop" aria-hidden="true">
            <img src="/media/hero-sedan.jpg" alt="" />
          </div>
          <div className="landing-hero-scrim" aria-hidden="true" />

          <div className="landing-hero-copy">
            <span className="landing-kicker">
              <Sparkles size={14} /> AI Vehicle Maintenance Assistant
            </span>
            <h1>Your digital garage &amp; AI mechanic, in one place.</h1>
            <p>
              Keep every service record, invoice, document expiry, and repair
              question organized for your cars and motorcycles — with automated
              Email &amp; WhatsApp reminders and source-cited AI diagnostics.
            </p>
            <div className="landing-hero-actions">
              <Link className="button primary landing-cta-lg" to="/register">
                Create free account <ArrowRight size={17} />
              </Link>
              <Link className="button secondary landing-cta-lg" to="/login">
                Sign in with Google or Email
              </Link>
            </div>
            <div className="landing-trust-row">
              <span>
                <CheckCircle2 size={15} /> Cars &amp; Bikes
              </span>
              <span>
                <CheckCircle2 size={15} /> Cloud OCR Invoices
              </span>
              <span>
                <CheckCircle2 size={15} /> Installable PWA
              </span>
            </div>
          </div>

          <div className="landing-hero-reel-wrap">
            <ShowroomReel />
          </div>
        </section>

        <HighwayCruiserStrip />

        <section className="landing-section" id="cockpit">
          <ScrollReveal>
            <LiveGaugeCluster />
          </ScrollReveal>
        </section>

        <section className="landing-section" id="gallery">
          <ScrollReveal>
            <div className="landing-section-head">
              <p className="eyebrow">IN MOTION</p>
              <h2>Designed for cars, bikes &amp; real garages.</h2>
              <p>
                Whether you ride a city motorcycle or maintain a family SUV,
                Motorly brings workshop precision to everyday ownership.
              </p>
            </div>
          </ScrollReveal>
          <div className="photo-showcase-grid">
            {SHOWCASE_CARDS.map((card, index) => (
              <ScrollReveal key={card.title} delayMs={index * 90}>
                <article className="photo-showcase-card">
                  <div className="photo-showcase-media">
                    <img src={card.src} alt={card.alt} loading="lazy" />
                    <span className="photo-sheen" aria-hidden="true" />
                    <span className="photo-badge">{card.badge}</span>
                  </div>
                  <div className="photo-showcase-body">
                    <h3>{card.title}</h3>
                    <p>{card.text}</p>
                  </div>
                </article>
              </ScrollReveal>
            ))}
          </div>
        </section>

        <section className="landing-section" id="features">
          <ScrollReveal>
            <div className="landing-section-head">
              <p className="eyebrow">EVERYTHING YOU NEED</p>
              <h2>Built for real-world vehicle ownership.</h2>
              <p>
                From scanning workshop bills to diagnosing warning lights, every
                tool connects to your vehicle&apos;s actual odometer and history.
              </p>
            </div>
          </ScrollReveal>
          <div className="landing-feature-grid">
            {FEATURES.map(({ icon: Icon, title, description }, index) => (
              <ScrollReveal key={title} delayMs={(index % 3) * 70}>
                <article className="landing-feature-card">
                  <span className="landing-feature-icon">
                    <Icon size={20} strokeWidth={1.9} />
                  </span>
                  <h3>{title}</h3>
                  <p>{description}</p>
                </article>
              </ScrollReveal>
            ))}
          </div>
        </section>

        <section className="landing-section landing-steps-wrap" id="how-it-works">
          <ScrollReveal>
            <div className="landing-section-head">
              <p className="eyebrow">HOW IT WORKS</p>
              <h2>Up and running in under a minute.</h2>
            </div>
          </ScrollReveal>
          <div className="landing-steps-grid">
            {STEPS.map((item, index) => (
              <ScrollReveal key={item.step} delayMs={index * 80}>
                <article className="landing-step-card">
                  <span className="landing-step-num">{item.step}</span>
                  <h3>{item.title}</h3>
                  <p>{item.description}</p>
                </article>
              </ScrollReveal>
            ))}
          </div>
        </section>

        <ScrollReveal>
          <section className="landing-bottom-cta has-garage-bg">
            <div>
              <span className="landing-kicker dark">
                <ShieldCheck size={14} /> Private to your garage
              </span>
              <h2>Ready to organize your vehicle care?</h2>
              <p>
                Sign in with Google or create a free account to start tracking
                services, documents, and reminders.
              </p>
            </div>
            <div className="landing-hero-actions">
              <Link className="button primary landing-cta-lg" to="/register">
                Get started free <ArrowRight size={17} />
              </Link>
              <Link className="button secondary landing-cta-lg" to="/login">
                Sign in
              </Link>
            </div>
          </section>
        </ScrollReveal>
      </main>

      <footer className="landing-footer">
        <span>Motorly — AI Vehicle Maintenance Assistant</span>
        <span>Built with React, FastAPI, Supabase &amp; Multimodal AI</span>
      </footer>
    </div>
  );
}
