import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { downloadCandidateFile, getCandidate } from "../api";

function percent(value) {
  return value == null ? "–" : `${Math.round(value * 100)}%`;
}

function formatValue(value) {
  if (value == null) return "not stated";
  return Number.isInteger(value) ? value : value.toFixed(2);
}

function ReasonList({ title, kind, items, maxEffect }) {
  return (
    <div>
      <h3 className={`reason-title ${kind}`}>{title}</h3>
      {items.length === 0 ? (
        <p className="hint">None.</p>
      ) : (
        <ul className="reasons">
          {items.map((reason) => (
            <li key={reason.feature}>
              <div className="reason-text">
                <span>
                  {reason.text}
                  {reason.about === "job" && <span className="tag">about the job, same for every candidate</span>}
                </span>
                <span className="small">{reason.effect > 0 ? "+" : ""}{reason.effect.toFixed(2)}</span>
              </div>
              <div className="reason-bar">
                <span className={kind} style={{ width: `${(Math.abs(reason.effect) / maxEffect) * 100}%` }} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function SkillChips({ names, kind, empty }) {
  if (!names || names.length === 0) return <p className="hint">{empty}</p>;
  return (
    <div className="skills">
      {names.map((name, i) => (
        <span key={`${name}-${i}`} className={`skill ${kind}`}>{name}</span>
      ))}
    </div>
  );
}

export default function CandidatePage() {
  const { candidateId } = useParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [downloading, setDownloading] = useState(false);

  useEffect(() => {
    let active = true;
    getCandidate(candidateId)
      .then((result) => active && setData(result))
      .catch((err) => active && setError(err.message));
    return () => {
      active = false;
    };
  }, [candidateId]);

  if (!data) {
    return (
      <div>
        <Link to="/" className="back">← All jobs</Link>
        {error ? <p className="error">{error}</p> : <p className="hint">Loading...</p>}
      </div>
    );
  }

  async function handleDownload() {
    setDownloading(true);
    setError("");
    try {
      await downloadCandidateFile(data.id, data.filename);
    } catch (err) {
      setError(err.message);
    } finally {
      setDownloading(false);
    }
  }

  const { reasons, skills, candidate_summary: profile, job_summary: job } = data;
  const applicant = data.applicant;
  const allReasons = [...reasons.positive, ...reasons.negative];
  const maxEffect = Math.max(0.01, ...allReasons.map((r) => Math.abs(r.effect)));

  return (
    <div>
      <Link to={`/jobs/${data.job_id}`} className="back">← Back to the ranking</Link>

      <section className="card candidate-header">
        <div>
          <h2>
            {applicant ? applicant.name : data.filename}
            {data.source === "applied" && <span className="jb-applied-tag">Applied</span>}
          </h2>
          <div className="job-meta">
            Candidate for <strong>{job.job_title || `job #${data.job_id}`}</strong> · analysed{" "}
            {new Date(data.created_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}
          </div>
          {applicant ? (
            <div className="jb-contact">
              <span>Contact: <a href={`mailto:${applicant.email}`}>{applicant.email}</a></span>
              {data.has_file && (
                <button className="secondary" onClick={handleDownload} disabled={downloading}>
                  {downloading ? "Downloading..." : `Download CV (${data.filename})`}
                </button>
              )}
            </div>
          ) : (
            <div className="hint">Uploaded by you. The CV file is not stored, only its analysis.</div>
          )}
          {error && <p className="error">{error}</p>}
        </div>
        <div className="big-score">
          {percent(data.score)}
          <div className="small">model score</div>
        </div>
      </section>

      <main className="layout">
        <section className="card">
          <h2>Why this score?</h2>
          <p className="hint">
            Each bar shows how much a factor pushed this candidate's score up (green) or down (red), compared with an
            average candidate. Calculated with SHAP directly from the model.
          </p>
          <ReasonList title="Pushed the score up" kind="positive" items={reasons.positive} maxEffect={maxEffect} />
          <ReasonList title="Pushed the score down" kind="negative" items={reasons.negative} maxEffect={maxEffect} />
        </section>

        <div className="stack">
          <section className="card">
            <h2>Skills</h2>
            <h3>Matched required skills ({skills.matched_required.length})</h3>
            <SkillChips names={skills.matched_required} kind="matched" empty="None of the required skills were found." />
            <h3>Missing required skills ({skills.missing_required.length})</h3>
            <SkillChips names={skills.missing_required} kind="missing" empty="No required skills are missing." />
            <h3>Matched preferred skills ({skills.matched_preferred.length})</h3>
            <SkillChips names={skills.matched_preferred} kind="matched" empty="None." />
          </section>

          <section className="card">
            <h2>Candidate profile</h2>
            {profile.headline && <p>{profile.headline}</p>}
            <div className="facts">
              <span>
                Total experience:{" "}
                <strong>{profile.total_years_experience != null ? `${profile.total_years_experience} years` : "not stated"}</strong>
              </span>
              <span>Highest degree: <strong>{profile.highest_degree || "not stated"}</strong></span>
            </div>
            <h3>Skills listed in the resume</h3>
            <SkillChips names={profile.skills} kind="neutral" empty="No skills were extracted." />
          </section>
        </div>
      </main>

      <section className="card features-card">
        <details>
          <summary>All {Object.keys(data.features).length} model features (for transparency)</summary>
          <table className="features-table">
            <tbody>
              {Object.entries(data.features).map(([name, value]) => (
                <tr key={name}>
                  <td>{name}</td>
                  <td>{formatValue(value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </section>

    </div>
  );
}