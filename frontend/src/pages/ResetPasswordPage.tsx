import { ArrowLeft, ArrowRight, Eye, EyeOff, Gauge, MailCheck, ShieldCheck } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";

import { api } from "../api";
import { ErrorBanner } from "../components/Shared";

export function ResetPasswordPage() {
  const { pathname } = useLocation();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const isResetMode = pathname === "/reset-password";
  const token = (searchParams.get("token") ?? "").trim();

  const [email, setEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [successMessage, setSuccessMessage] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleForgotSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSuccessMessage("");
    setSubmitting(true);
    try {
      const response = await api<{ message: string }>("/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ email: email.trim() }),
      });
      setSuccessMessage(response.message);
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not send reset link",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResetSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) {
      setError("Reset token is missing from the link.");
      return;
    }
    setError("");
    setSuccessMessage("");
    setSubmitting(true);
    try {
      const response = await api<{ message: string }>("/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({ token, new_password: newPassword }),
      });
      setSuccessMessage(response.message);
      setTimeout(() => {
        navigate("/login", { replace: true });
      }, 1600);
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not reset password",
      );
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
          <h1>{isResetMode ? "Choose a new password." : "Get back into your garage."}</h1>
          <p>
            {isResetMode
              ? "Pick a strong password of at least 8 characters. Active sessions will be signed out for security."
              : "Enter your registered email address and we'll send you a one-time reset link."}
          </p>
        </div>
        <div className="auth-story-footer auth-story-footer-v2">
          <span>
            <ShieldCheck size={14} /> Single-use expiring links
          </span>
        </div>
      </section>

      <section className="auth-form-side auth-form-side-v2">
        <div className="auth-form-card">
          <Link className="auth-back-link" to="/login">
            <ArrowLeft size={15} /> Back to sign in
          </Link>

          <p className="eyebrow">ACCOUNT RECOVERY</p>
          <h2>{isResetMode ? "Reset your password" : "Forgot your password?"}</h2>

          {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}

          {successMessage ? (
            <div className="auth-recovery-success" role="status">
              <MailCheck size={20} />
              <p>{successMessage}</p>
              <Link className="button secondary wide" to="/login">
                Return to sign in
              </Link>
            </div>
          ) : isResetMode ? (
            <form className="form-stack" onSubmit={handleResetSubmit}>
              {!token && (
                <ErrorBanner message="This reset link is missing a token. Request a new link from Forgot Password." />
              )}
              <label className="field" htmlFor="reset-new-password">
                <span>New password</span>
                <div className="password-input-wrap">
                  <input
                    id="reset-new-password"
                    name="new_password"
                    autoComplete="new-password"
                    type={showPassword ? "text" : "password"}
                    value={newPassword}
                    onChange={(event) => setNewPassword(event.target.value)}
                    placeholder="At least 8 characters"
                    minLength={8}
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
              <button
                className="button primary wide auth-submit-btn"
                disabled={submitting || !token}
              >
                {submitting ? "Updating..." : "Update password"}
                {!submitting && <ArrowRight size={17} />}
              </button>
            </form>
          ) : (
            <form className="form-stack" onSubmit={handleForgotSubmit}>
              <label className="field" htmlFor="forgot-email">
                <span>Email address</span>
                <input
                  id="forgot-email"
                  name="email"
                  autoComplete="email"
                  type="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="you@example.com"
                  required
                />
              </label>
              <button
                className="button primary wide auth-submit-btn"
                disabled={submitting}
              >
                {submitting ? "Sending..." : "Send reset link"}
                {!submitting && <ArrowRight size={17} />}
              </button>
            </form>
          )}
        </div>
      </section>
    </main>
  );
}
