import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { createCheck, listApplications, listChecks } from "../api";
import { useAuth } from "../auth";

export default function CandidateHome() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [checks, setChecks] = useState([]);
  const [applications, setApplications] = useState([]);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [file, setFile] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    listChecks().then(setChecks).catch((err) => setError(err.message));
    listApplications().then(setApplications).catch((err) => setError(err.message));
  }, []);

  async function submit(event) {
    event.preventDefault();
    if (!file) return setError("Please choose your CV file (PDF, DOCX or TXT).");
    if (description.trim().length < 100) {
      return setError("Please paste the full job description (at least 100 characters).");
    }
    setError("");
    setBusy(true);
    try {
      const created = await createCheck(file, description, title);
      navigate(`/checks/${created.id}`);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <div className="cand">
      <section className="cand-hero">
        <h1>Hi {user.name}! 👋</h1>
        <p>Check how well your CV fits a job, see why, and find out what to learn next.</p>
      </section>

      <section className="jb-callout">
        <div>
          <strong>Looking for a job?</strong>
          <p>Browse jobs posted by recruiters, check your CV against them and apply.</p>
        </div>
        <Link to="/open-jobs" className="btn btn-lg">Browse open jobs →</Link>
      </section>

      <div className="cand-grid">
        <form className="cand-card" onSubmit={submit}>
          <h2>Check against any job description</h2>
          <label className="field">
            <span>Job title (optional)</span>
            <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200}
                   placeholder="e.g. Junior Data Analyst" />
          </label>
          <label className="field">
            <span>Job description</span>
            <textarea className="cand-textarea" value={description} onChange={(e) => setDescription(e.target.value)}
                      placeholder="Paste the full job description, including requirements." />
            <small>{description.trim().length} characters (at least 100)</small>
          </label>
          <label className="field">
            <span>Your CV</span>
            <input type="file" accept=".pdf,.docx,.txt" onChange={(e) => setFile(e.target.files[0] || null)} />
            <small>PDF, DOCX or TXT, up to 5 MB. Your file is not stored.</small>
          </label>
          {error && <div className="form-error">{error}</div>}
          <button className="btn btn-gradient btn-lg cand-submit" disabled={busy}>
            {busy ? "Analysing your CV… (up to a minute)" : "Check my CV"}
          </button>
        </form>

        <div className="cand-card">
          <h2>My past checks</h2>
          {checks.length === 0 ? (
            <p className="muted-text">No checks yet. Your results will appear here.</p>
          ) : (
            <ul className="check-list">
              {checks.map((check) => (
                <li key={check.id}>
                  <Link to={`/checks/${check.id}`}>
                    <span className="check-score">{check.score == null ? "–" : check.score.toFixed(2)}</span>
                    <span>
                      <strong>{check.job_title}</strong>
                      <small>{check.filename} · {check.created_at.slice(0, 10)}</small>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="cand-card">
          <h2>My applications</h2>
          {applications.length === 0 ? (
            <p className="muted-text">
              You have not applied to any job yet. <Link to="/open-jobs">Browse open jobs</Link>.
            </p>
          ) : (
            <ul className="check-list">
              {applications.map((application) => (
                <li key={application.id}>
                  <Link to={`/open-jobs/${application.job_id}`}>
                    <span className="check-score">
                      {application.score == null ? "–" : application.score.toFixed(2)}
                    </span>
                    <span>
                      <strong>{application.job_title}</strong>
                      <small>
                        Applied {application.created_at.slice(0, 10)} · {application.filename}
                        {!application.job_open && " · job closed"}
                      </small>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}