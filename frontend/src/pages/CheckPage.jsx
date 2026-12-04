import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { deleteCheck, getCheck } from "../api";

const label = (key) => key.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
const isJob = (reason) => reason.about === "job";

function Reasons({ items, empty, kind }) {
  if (!items.length) return <p className="muted-text">{empty}</p>;
  return <ul className={`reason-list ${kind}`}>{items.map((r, i) => <li key={r.feature ?? i}>{r.text}</li>)}</ul>;
}

export default function CheckPage() {
  const { checkId } = useParams();
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getCheck(checkId).then(setData).catch((err) => setError(err.message));
  }, [checkId]);

  async function remove() {
    if (!window.confirm("Delete this check? This cannot be undone.")) return;
    try {
      await deleteCheck(checkId);
      navigate("/");
    } catch (err) {
      setError(err.message);
    }
  }

  if (error) return <div className="cand"><div className="form-error">{error}</div><Link to="/">← Back</Link></div>;
  if (!data) return <p className="page-loading">Loading…</p>;

  const pct = Math.round((data.score ?? 0) * 100);
  const positive = data.reasons?.positive ?? [];
  const negative = data.reasons?.negative ?? [];
  const aboutYouGood = positive.filter((r) => !isJob(r));
  const aboutYouBad = negative.filter((r) => !isJob(r));
  const aboutJob = [...positive, ...negative].filter(isJob);
  const skillGroups = Object.entries(data.skills ?? {}).filter(([, items]) => Array.isArray(items) && items.length);

  return (
    <div className="cand">
      <Link to="/" className="back-link">← My checks</Link>

      <section className="cand-card result-top">
        <div className="score-ring big"
             style={{ background: `conic-gradient(#7c3aed 0%, #ec4899 ${pct / 2}%, #f97316 ${pct}%, #f1f0f7 ${pct}%)` }}>
          <span>{data.score == null ? "–" : data.score.toFixed(2)}</span>
        </div>
        <div>
          <div className="demo-label">Your fit for</div>
          <h1 className="result-title">{data.job_title}</h1>
          {data.recommendation && <span className="chip chip-yes">{data.recommendation}</span>}
          <p className="muted-text">{data.filename} · {data.created_at.slice(0, 10)}</p>
        </div>
      </section>

      <div className="cand-grid">
        <section className="cand-card">
          <h2>💪 What helped you</h2>
          <Reasons items={aboutYouGood} kind="good" empty="Nothing about your CV stood out as a strength for this job." />
        </section>
        <section className="cand-card">
          <h2>⚠️ What held you back</h2>
          <Reasons items={aboutYouBad} kind="bad" empty="Nothing about your CV held you back." />
        </section>
      </div>

      {aboutJob.length > 0 && (
        <section className="cand-card job-note">
          <h2>📋 About this job</h2>
          <p className="muted-text">
            These come from the job description, not from your CV, so they are the same for every applicant.
            They still affect the score.
          </p>
          <Reasons items={aboutJob} kind="job" empty="" />
        </section>
      )}

      {skillGroups.length > 0 && (
        <section className="cand-card">
          <h2>🧩 Skills</h2>
          {skillGroups.map(([key, items]) => (
            <div key={key} className="skill-group">
              <h3>{label(key)}</h3>
              <div className="chips">
                {items.map((item, i) => {
                  const name = typeof item === "string" ? item : item.name ?? item.skill ?? JSON.stringify(item);
                  return <span key={i} className={`chip ${key.includes("missing") ? "chip-no" : "chip-yes"}`}>{name}</span>;
                })}
              </div>
            </div>
          ))}
        </section>
      )}

      <section className="cand-card">
        <h2>📚 What to learn next</h2>
        {data.learning?.length ? (
          <div className="learn-grid">
            {data.learning.map((tip) => (
              <a key={tip.skill} href={tip.url} target="_blank" rel="noopener noreferrer" className="learn-card">
                <span className={`audience-tag ${tip.priority === "required" ? "tag-orange" : "tag-purple"}`}>
                  {tip.priority === "required" ? "Required" : "Nice to have"}
                </span>
                <strong>{tip.skill}</strong>
                <small>{tip.title} ↗</small>
              </a>
            ))}
          </div>
        ) : (
          <p className="muted-text">No missing skills found. 🎉</p>
        )}
      </section>

      <p className="muted-text center">{data.disclaimer} The model is still a demo trained on a small sample.</p>
      <div className="center"><button className="btn btn-ghost" onClick={remove}>Delete this check</button></div>
    </div>
  );
}