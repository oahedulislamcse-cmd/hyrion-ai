import { useState } from "react";
import { Link, Navigate, useLocation, useSearchParams } from "react-router";
import { useAuth } from "../auth";

export default function AuthPage({ mode }) {
  const isSignUp = mode === "signup";
  const { user, signIn, signUp } = useAuth();
  const location = useLocation();
  const [params] = useSearchParams();
  const [form, setForm] = useState({
    name: "",
    email: "",
    password: "",
    role: params.get("role") === "candidate" ? "candidate" : "recruiter",
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Once signed in, go back to the page they wanted (or home).
  if (user) return <Navigate to={location.state?.from || "/"} replace />;

  const update = (field) => (event) => setForm({ ...form, [field]: event.target.value });

  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (isSignUp) await signUp(form);
      else await signIn(form.email, form.password);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <div className="auth-wrap">
      <aside className="auth-side">
        <h2>{isSignUp ? "Join Hyrion AI" : "Welcome back!"}</h2>
        <p>
          {isSignUp
            ? "Rank candidates with clear reasons, or see how your own CV fits the job you want."
            : "Sign in to continue to your jobs, candidates and results."}
        </p>
      </aside>

      <div className="auth-main">
        <form className="auth-card" onSubmit={submit}>
          <h1>{isSignUp ? "Create your account" : "Sign in"}</h1>
          <p className="muted">{isSignUp ? "It takes less than a minute." : "Good to see you again."}</p>

          {isSignUp && (
            <div className="role-pick">
              {[
                { value: "recruiter", emoji: "💼", title: "I'm hiring", note: "Recruiter" },
                { value: "candidate", emoji: "🎓", title: "I'm job hunting", note: "Candidate" },
              ].map((option) => (
                <button
                  type="button"
                  key={option.value}
                  className={`role-option ${form.role === option.value ? "selected" : ""}`}
                  onClick={() => setForm({ ...form, role: option.value })}
                >
                  <span className="role-emoji">{option.emoji}</span>
                  <strong>{option.title}</strong>
                  <small>{option.note}</small>
                </button>
              ))}
            </div>
          )}

          {isSignUp && (
            <label className="field">
              <span>Full name</span>
              <input value={form.name} onChange={update("name")} required maxLength={100} autoComplete="name" />
            </label>
          )}
          <label className="field">
            <span>Email</span>
            <input type="email" value={form.email} onChange={update("email")} required autoComplete="email" />
          </label>
          <label className="field">
            <span>Password</span>
            <input
              type="password"
              value={form.password}
              onChange={update("password")}
              required
              minLength={isSignUp ? 8 : undefined}
              autoComplete={isSignUp ? "new-password" : "current-password"}
            />
            {isSignUp && <small>At least 8 characters.</small>}
          </label>

          {error && <div className="form-error">{error}</div>}

          <button className="btn btn-gradient btn-lg" disabled={busy}>
            {busy ? "Please wait…" : isSignUp ? "Create account" : "Sign in"}
          </button>

          <p className="auth-switch">
            {isSignUp ? (
              <>Already have an account? <Link to="/signin">Sign in</Link></>
            ) : (
              <>New to Hyrion? <Link to="/signup">Create an account</Link></>
            )}
          </p>
        </form>
      </div>
    </div>
  );
}