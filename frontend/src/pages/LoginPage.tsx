import {
  ArrowLeft,
  ArrowRight,
  BellRing,
  Bot,
  Eye,
  EyeOff,
  FileText,
  Gauge,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { warmUpBackend } from "../api";
import { useAuth } from "../auth/authContextDef";
import { ErrorBanner } from "../components/Shared";

const GOOGLE_CLIENT_ID = (
  import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined
)?.trim();

let initializedGoogleClientId: string | null = null;
let googleCredentialHandler: ((credential: string) => void) | null = null;

interface GoogleAccountsId {
  initialize: (config: {
    client_id: string;
    callback: (response: { credential?: string }) => void;
  }) => void;
  renderButton: (
    parent: HTMLElement,
    options: {
      theme?: string;
      size?: string;
      width?: number;
      text?: string;
      shape?: string;
    },
  ) => void;
}

declare global {
  interface Window {
    google?: { accounts?: { id?: GoogleAccountsId } };
  }
}

export function LoginPage() {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { signIn, signUp, signInWithGoogle } = useAuth();
  const isRegister = pathname === "/register";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const googleButtonRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    warmUpBackend();
    void import("./DashboardPage").catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID || !googleButtonRef.current) return;
    let cancelled = false;

    googleCredentialHandler = (credential: string) => {
      setError("");
      setSubmitting(true);
      void signInWithGoogle(credential)
        .then(() => {
          navigate("/", { replace: true });
        })
        .catch((reason: unknown) => {
          setError(
            reason instanceof Error
              ? reason.message
              : "Google sign-in failed",
          );
        })
        .finally(() => {
          setSubmitting(false);
        });
    };

    const initGoogleButton = () => {
      if (cancelled || !googleButtonRef.current) return;
      const googleId = window.google?.accounts?.id;
      if (!googleId) return;
      if (initializedGoogleClientId !== GOOGLE_CLIENT_ID) {
        googleId.initialize({
          client_id: GOOGLE_CLIENT_ID,
          callback: (response) => {
            if (response.credential && googleCredentialHandler) {
              googleCredentialHandler(response.credential);
            }
          },
        });
        initializedGoogleClientId = GOOGLE_CLIENT_ID;
      }
      googleButtonRef.current.innerHTML = "";
      googleId.renderButton(googleButtonRef.current, {
        theme: "outline",
        size: "large",
        width: 356,
        text: isRegister ? "signup_with" : "continue_with",
        shape: "pill",
      });
    };

    if (window.google?.accounts?.id) {
      initGoogleButton();
      return () => {
        cancelled = true;
      };
    }

    const existingScript = document.querySelector<HTMLScriptElement>(
      'script[src="https://accounts.google.com/gsi/client"]',
    );
    if (existingScript) {
      existingScript.addEventListener("load", initGoogleButton);
      return () => {
        cancelled = true;
        existingScript.removeEventListener("load", initGoogleButton);
      };
    }

    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.defer = true;
    script.onload = initGoogleButton;
    document.head.appendChild(script);

    return () => {
      cancelled = true;
    };
  }, [isRegister, navigate, signInWithGoogle]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      if (isRegister) await signUp(email, password);
      else await signIn(email, password);
      navigate("/", { replace: true });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not sign in");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="auth-page auth-page-v2">
      <section className="auth-story auth-story-v2">
        <Link className="auth-brand" to="/">
          <span className="brand-mark">
            <Gauge size={21} />
          </span>
          <span>motorly</span>
        </Link>

        <div className="auth-story-copy auth-story-copy-v2">
          <span className="story-kicker">
            <Sparkles size={14} /> AI Vehicle Maintenance Assistant
          </span>
          <h1>Every mile, service &amp; renewal in one calm place.</h1>
          <p>
            Track service history, scan invoices with AI, get automated Email
            &amp; WhatsApp reminders, and troubleshoot issues with an
            odometer-aware AI Mechanic.
          </p>

          <div className="auth-preview-card" aria-hidden="true">
            <div className="auth-preview-head">
              <div>
                <small>SAMPLE PREVIEW</small>
                <strong>2022 City Cruiser · 100,000 km</strong>
              </div>
              <span className="auth-preview-pill">Health: Good</span>
            </div>
            <div className="auth-preview-rows">
              <div>
                <FileText size={15} />
                <span>Invoice OCR &amp; Document Expiry</span>
                <b>Auto-synced</b>
              </div>
              <div>
                <BellRing size={15} />
                <span>Service &amp; PUC Reminders</span>
                <b>Email + WhatsApp</b>
              </div>
              <div>
                <Bot size={15} />
                <span>AI Mechanic (Web RAG)</span>
                <b>Source-cited</b>
              </div>
            </div>
          </div>
        </div>

        <div className="auth-story-footer auth-story-footer-v2">
          <span>
            <ShieldCheck size={14} /> Private to your garage
          </span>
          <span>·</span>
          <span>Cars &amp; Motorcycles</span>
        </div>
      </section>

      <section className="auth-form-side auth-form-side-v2">
        <div className="auth-form-card">
          <Link className="auth-back-link" to="/">
            <ArrowLeft size={15} /> Back to home
          </Link>
          <div className="auth-mode-tabs" role="tablist" aria-label="Account mode">
            <Link
              to="/login"
              role="tab"
              aria-selected={!isRegister}
              className={`auth-mode-tab ${!isRegister ? "active" : ""}`}
            >
              Sign in
            </Link>
            <Link
              to="/register"
              role="tab"
              aria-selected={isRegister}
              className={`auth-mode-tab ${isRegister ? "active" : ""}`}
            >
              Create account
            </Link>
          </div>

          <p className="eyebrow">{isRegister ? "GET STARTED" : "WELCOME BACK"}</p>
          <h2>{isRegister ? "Create your Motorly account" : "Sign in to Motorly"}</h2>
          <p className="auth-form-intro auth-form-intro-v2">
            {isRegister
              ? "Set up your digital garage in under a minute."
              : "Pick up right where you left off with your vehicles."}
          </p>

          {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}

          {GOOGLE_CLIENT_ID && (
            <>
              <div className="google-btn-wrap" ref={googleButtonRef} />
              <div className="auth-divider">
                <span>or continue with email</span>
              </div>
            </>
          )}

          <form className="form-stack" onSubmit={handleSubmit}>
            <label className="field" htmlFor="auth-email">
              <span>Email address</span>
              <input
                id="auth-email"
                name="email"
                autoComplete="email"
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="you@example.com"
                required
              />
            </label>
            <label className="field" htmlFor="auth-password">
              <span className="field-label-row">
                <span>Password</span>
                {!isRegister && (
                  <Link className="auth-forgot-link" to="/forgot-password">
                    Forgot password?
                  </Link>
                )}
              </span>
              <div className="password-input-wrap">
                <input
                  id="auth-password"
                  name="password"
                  autoComplete={isRegister ? "new-password" : "current-password"}
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder={isRegister ? "At least 8 characters" : "Enter your password"}
                  minLength={isRegister ? 8 : undefined}
                  maxLength={128}
                  required
                />
                <button
                  type="button"
                  className="icon-button subtle password-toggle"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
                </button>
              </div>
            </label>
            <button className="button primary wide auth-submit-btn" disabled={submitting}>
              {submitting
                ? "Please wait..."
                : isRegister
                  ? "Create account"
                  : "Sign in"}
              {!submitting && <ArrowRight size={17} />}
            </button>
          </form>

          <p className="auth-switch auth-switch-v2">
            {isRegister ? "Already have an account?" : "New to Motorly?"}{" "}
            <Link to={isRegister ? "/login" : "/register"}>
              {isRegister ? "Sign in" : "Create an account"}
            </Link>
          </p>
          <p className="auth-privacy auth-privacy-v2">
            Your vehicle records, invoices, and alerts stay private to your account.
          </p>
        </div>
      </section>
    </main>
  );
}
