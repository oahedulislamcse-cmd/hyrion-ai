import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { deleteCandidate, getJob, getRanking, setJobStatus, uploadCandidates } from "../api";

const DEFAULT_SHORTLIST = { size: 5, minScore: 0 };

function percent(value) {
  return value == null ? "–" : `${Math.round(value * 100)}%`;
}

function loadShortlistSetting(jobId) {
  try {
    const saved = JSON.parse(localStorage.getItem(`hyrion-shortlist-${jobId}`));
    return saved ? { ...DEFAULT_SHORTLIST, ...saved } : DEFAULT_SHORTLIST;
  } catch {
    return DEFAULT_SHORTLIST;
  }
}

function saveShortlistSetting(jobId, setting) {
  try {
    localStorage.setItem(`hyrion-shortlist-${jobId}`, JSON.stringify(setting));
  } catch {
    // the browser may block storage; the setting then lasts only until the page is closed
  }
}

function isShortlisted(candidate, setting) {
  return candidate.rank <= setting.size && (candidate.score ?? 0) * 100 >= setting.minScore;
}

function UploadForm({ jobId, onUploaded }) {
  const [files, setFiles] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [inputKey, setInputKey] = useState(0); // changing it clears the file picker

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setResult(null);
    setUploading(true);
    try {
      const data = await uploadCandidates(jobId, files);
      setResult(data);
      setFiles([]);
      setInputKey((key) => key + 1);
      onUploaded();
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  }

  const allAdded = result && result.succeeded === result.processed;

  return (
    <form className="card" onSubmit={handleSubmit}>
      <h2>Upload resumes</h2>
      <input
        key={inputKey}
        type="file"
        multiple
        accept=".pdf,.docx,.txt"
        onChange={(e) => setFiles(Array.from(e.target.files))}
        disabled={uploading}
      />
      <p className="hint">
        PDF, DOCX or TXT, up to 5 MB each.{files.length > 0 && ` ${files.length} file(s) selected.`}
      </p>
      {error && <p className="error">{error}</p>}
      <button type="submit" disabled={uploading || files.length === 0}>
        {uploading ? "Analysing resumes..." : "Upload and analyse"}
      </button>
      {uploading && <p className="hint">Each new resume takes about 10–30 seconds.</p>}
      {result && (
        <div className="upload-results">
          <p className={allAdded ? "ok" : "failed"}>
            {allAdded ? "✓ " : ""}
            {result.succeeded} of {result.processed} resume{result.processed === 1 ? "" : "s"} added to the ranking.
          </p>
          <ul>
            {result.results.filter((item) => !item.ok).map((item, i) => (
              <li key={i} className="failed">✗ {item.filename}: {item.error}</li>
            ))}
          </ul>
        </div>
      )}
    </form>
  );
}

function ShortlistControl({ setting, total, onChange }) {
  function update(key, raw, max) {
    const value = Math.max(0, Math.min(max, Number(raw) || 0));
    onChange({ ...setting, [key]: value });
  }

  return (
    <div className="shortlist-control">
      <span>Shortlist the top</span>
      <input
        type="number"
        min={0}
        max={Math.max(total, 1)}
        value={setting.size}
        onChange={(e) => update("size", e.target.value, 1000)}
      />
      <span>candidates, with a minimum score of</span>
      <input
        type="number"
        min={0}
        max={100}
        step={5}
        value={setting.minScore}
        onChange={(e) => update("minScore", e.target.value, 100)}
      />
      <span>%</span>
    </div>
  );
}

function RankingTable({ candidates, setting, onDelete }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Rank</th>
            <th>Candidate</th>
            <th>Score</th>
            <th>Your shortlist</th>
            <th>Required skills</th>
            <th>Top strength</th>
            <th>Top concern</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {candidates.map((c) => {
            const chosen = isShortlisted(c, setting);
            return (
              <tr key={c.candidate_id} className={chosen ? "chosen" : ""}>
                <td className="rank">#{c.rank}</td>
                <td>
                  {c.source === "applied" ? (
                    <>
                      <Link to={`/candidates/${c.candidate_id}`} className="candidate-link">
                        {c.applicant_name || c.filename}
                      </Link>
                      <span className="jb-applied-tag">Applied</span>
                      <div className="small">{c.filename}</div>
                    </>
                  ) : (
                    <Link to={`/candidates/${c.candidate_id}`} className="candidate-link">{c.filename}</Link>
                  )}
                </td>
                <td>
                  <div className="score">{percent(c.score)}</div>
                  <div className="score-bar">
                    <span style={{ width: percent(c.score) }} />
                  </div>
                </td>
                <td>
                  <span className={`pill ${chosen ? "yes" : "no"}`}>{chosen ? "Shortlisted" : "Not shortlisted"}</span>
                </td>
                <td>
                  {percent(c.required_skill_coverage)}
                  <div className="small">{c.missing_required_count} missing</div>
                </td>
                <td className="strength">{c.top_strength || "–"}</td>
                <td className="concern">{c.top_concern || "–"}</td>
                <td>
                  <button className="danger" onClick={() => onDelete(c)}>Delete</button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default function JobPage() {
  const { jobId } = useParams();
  const [job, setJob] = useState(null);
  const [candidates, setCandidates] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [setting, setSetting] = useState(() => loadShortlistSetting(jobId));
  const [savingStatus, setSavingStatus] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [jobData, rankingData] = await Promise.all([getJob(jobId), getRanking(jobId)]);
      setJob(jobData);
      setCandidates(rankingData.candidates);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [jobId]);

  useEffect(() => {
    load();
  }, [load]);

  function changeSetting(next) {
    setSetting(next);
    saveShortlistSetting(jobId, next);
  }

  async function toggleOpen() {
    setSavingStatus(true);
    setError("");
    try {
      const updated = await setJobStatus(jobId, !job.is_open);
      setJob((current) => ({ ...current, is_open: updated.is_open }));
    } catch (err) {
      setError(err.message);
    } finally {
      setSavingStatus(false);
    }
  }

  async function handleDelete(candidate) {
    const message = candidate.source === "applied"
      ? `Delete the application from ${candidate.applicant_name || candidate.filename}? The stored CV file will also be deleted.`
      : `Delete ${candidate.filename}? Its analysis will be removed.`;
    if (!window.confirm(message)) return;
    try {
      await deleteCandidate(candidate.candidate_id);
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  if (!job) {
    return (
      <div>
        <Link to="/" className="back">← All jobs</Link>
        {error ? <p className="error">{error}</p> : <p className="hint">Loading...</p>}
      </div>
    );
  }

  const profile = job.job_profile;
  const required = profile.required_skills?.map((skill) => skill.name) ?? [];
  const degree = profile.required_degree_level;
  const chosenCount = candidates.filter((c) => isShortlisted(c, setting)).length;

  return (
    <div>
      <Link to="/" className="back">← All jobs</Link>
      <section className="card job-header">
        <h2>{job.title}</h2>
        <div className="facts">
          <span>Extracted title: <strong>{profile.job_title || "–"}</strong></span>
          <span>
            Minimum experience:{" "}
            <strong>{profile.min_years_experience != null ? `${profile.min_years_experience} years` : "not stated"}</strong>
          </span>
          <span>Degree: <strong>{degree && degree !== "unknown" ? degree : "not stated"}</strong></span>
        </div>
        <div className="skills">
          {required.map((name, i) => (
            <span key={`${name}-${i}`} className="skill">{name}</span>
          ))}
        </div>
        <div className="jb-status-row">
          <span className={`jb-status ${job.is_open ? "open" : "closed"}`}>
            {job.is_open ? "● Open: candidates can see this job and apply" : "○ Closed: hidden from candidates"}
          </span>
          <button className="secondary" onClick={toggleOpen} disabled={savingStatus}>
            {savingStatus ? "Saving..." : job.is_open ? "Close job" : "Reopen job"}
          </button>
          {job.applicant_count > 0 && (
            <span className="hint">{job.applicant_count} candidate{job.applicant_count === 1 ? "" : "s"} applied</span>
          )}
        </div>
      </section>

      <div className="stack">
        <UploadForm jobId={jobId} onUploaded={load} />
        <section className="card">
          <div className="list-header">
            <h2>Ranked candidates</h2>
            <button className="secondary" onClick={load} disabled={loading}>
              {loading ? "Loading..." : "Refresh"}
            </button>
          </div>
          {error && <p className="error">{error}</p>}
          {candidates.length === 0 ? (
            <p className="hint">No candidates yet. Upload resumes above, or wait for candidates to apply.</p>
          ) : (
            <>
              <ShortlistControl setting={setting} total={candidates.length} onChange={changeSetting} />
              <p className="hint">
                {chosenCount} of {candidates.length} candidates shortlisted. You decide the shortlist; the AI only
                ranks and explains.
              </p>
              <RankingTable candidates={candidates} setting={setting} onDelete={handleDelete} />
            </>
          )}
        </section>
      </div>
    </div>
  );
}