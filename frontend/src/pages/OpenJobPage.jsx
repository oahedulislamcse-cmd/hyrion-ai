import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { applyToJob, checkOpenJob, getOpenJob } from "../api";

function percent(value) {
  return value == null ? "–" : `${Math.round(value * 100)}%`;
}

function formatDate(iso) {
  return new Date(iso).toLocaleDateString(undefined, { dateStyle: "medium" });
}

function Requirements({ profile }) {
  const required = profile.required_skills?.map((skill) => skill.name) ?? [];
  const preferred = profile.preferred_skills?.map((skill) => skill.name) ?? [];
  const degree = profile.required_degree_level;
  return (
    <>
      <div className="jb-facts">
        <span>
          Experience:{" "}
          <strong>{profile.min_years_experience != null ? `${profile.min_years_experience}+ years` : "not stated"}</strong>
        </span>
        <span>Degree: <strong>{degree && degree !== "unknown" ? degree : "not stated"}</strong></span>
      </div>
      {required.length > 0 && (
        <>
          <h3 className="jb-h3">Required skills</h3>
          <div className="jb-chips">
            {required.map((name, i) => <span key={`r-${name}-${i}`} className="jb-chip">{name}</span>)}
          </div>
        </>
      )}
      {preferred.length > 0 && (
        <>
          <h3 className="jb-h3">Nice to have</h3>
          <div className="jb-chips">
            {preferred.map((name, i) => <span key={`p-${name}-${i}`} className="jb-chip light">{name}</span>)}
          </div>
        </>
      )}
    </>
  );
}

// Candidates: one open job. Step 1 checks the CV in private; step 2 applies with the same file.
export default function OpenJobPage() {
  const { jobId } = useParams();
  const [job, setJob] = useState(null);
  const [error, setError] = useState("");
  const [file, setFile] = useState(null);
  const [check, setCheck] = useState(null);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(""); // "check", "apply" or ""
  const [sent, setSent] = useState("");

  const load = useCallback(() => {
    return getOpenJob(jobId).then(setJob).catch((err) => setError(err.message));
  }, [jobId]);

  useEffect(() => {
    load();
  }, [load]);

  function chooseFile(event) {
    setFile(event.target.files[0] || null);
    setCheck(null); // a new file needs a new check
    setConsent(false);
    setError("");
  }

  async function runCheck() {
    if (!file) return setError("Please choose your CV file (PDF, DOCX or TXT).");
    setError("");
    setBusy("check");
    try {
      setCheck(await checkOpenJob(jobId, file));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  }

  async function runApply() {
    if (!consent) return setError("Please tick the box to agree to share your CV with this recruiter.");
    setError("");
    setBusy("apply");
    try {
      const result = await applyToJob(jobId, file);
      setSent(result.message);
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  }

  if (!job) {
    return (
      <div className="cand">
        <Link to="/open-jobs" className="back">← All open jobs</Link>
        {error ? <div className="form-error">{error}</div> : <p className="muted-text">Loading…</p>}
      </div>
    );
  }

  return (
    <div className="cand">
      <Link to="/open-jobs" className="back">← All open jobs</Link>

      <section className="cand-card">
        <div className="jb-job-top">
          <h1 className="jb-title">{job.title}</h1>
          {!job.is_open && <span className="jb-badge closed">Closed</span>}
        </div>
        <div className="jb-meta">Posted by {job.recruiter} · {formatDate(job.created_at)}</div>
        <Requirements profile={job.job_profile} />
        <details className="jb-details">
          <summary>Full job description</summary>
          <p className="jb-description">{job.description}</p>
        </details>
      </section>

      {job.application ? (
        <section className="cand-card jb-done">
          <h2>✓ You applied to this job</h2>
          {sent && <p>{sent}</p>}
          <p>
            Applied on {formatDate(job.application.created_at)} · your score: <strong>{percent(job.application.score)}</strong>
          </p>
          <p className="muted-text">
            The recruiter reviews every applicant. The score helps them sort applications; it is not a decision.
          </p>
          <Link to="/" className="btn btn-ghost">Back to my home</Link>
        </section>
      ) : !job.is_open ? (
        <section className="cand-card">
          <p className="muted-text">This job is closed and no longer accepts applications.</p>
        </section>
      ) : (
        <section className="cand-card">
          <h2>1. Check your CV for this job</h2>
          <p className="muted-text">Private: the recruiter does not see this check.</p>
          <label className="field">
            <span>Your CV</span>
            <input type="file" accept=".pdf,.docx,.txt" onChange={chooseFile} disabled={busy !== ""} />
            <small>PDF, DOCX or TXT, up to 5 MB.</small>
          </label>
          <button className="btn btn-gradient btn-lg" onClick={runCheck} disabled={busy !== "" || !file}>
            {busy === "check" ? "Analysing your CV… (up to a minute)" : "Check my CV"}
          </button>

          {check && (
            <div className="jb-result">
              <div className="jb-score">{percent(check.score)}</div>
              <div>
                <strong>{check.recommendation || "Analysis ready"}</strong>
                <p className="muted-text">
                  See your strengths, missing skills and what to learn next in the{" "}
                  <a href={`/checks/${check.id}`} target="_blank" rel="noreferrer">full report (opens in a new tab)</a>.
                </p>
              </div>
            </div>
          )}

          {check && (
            <div className="jb-apply">
              <h2>2. Apply with this CV</h2>
              <p className="muted-text">
                If you apply, this recruiter receives your CV file ({file?.name}), the extracted profile, your score
                and your account name and email.
              </p>
              <label className="jb-consent">
                <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
                <span>{job.consent_text}</span>
              </label>
              <button className="btn btn-gradient btn-lg" onClick={runApply} disabled={busy !== "" || !consent}>
                {busy === "apply" ? "Sending your application…" : "Apply to this job"}
              </button>
            </div>
          )}
          {error && <div className="form-error">{error}</div>}
        </section>
      )}
    </div>
  );
}
