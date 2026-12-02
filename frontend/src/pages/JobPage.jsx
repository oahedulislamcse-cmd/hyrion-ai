import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { deleteCandidate, getJob, getRanking, uploadCandidates } from "../api";

function percent(value) {
  return value == null ? "–" : `${Math.round(value * 100)}%`;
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
        <ul className="upload-results">
          {result.results.map((item, i) => (
            <li key={i} className={item.ok ? "ok" : "failed"}>
              {item.ok ? "✓" : "✗"} {item.filename}: {item.ok ? `score ${percent(item.score)}` : item.error}
            </li>
          ))}
        </ul>
      )}
    </form>
  );
}

function RankingTable({ candidates, onDelete }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Rank</th>
            <th>Candidate</th>
            <th>Score</th>
            <th>Recommendation</th>
            <th>Required skills</th>
            <th>Top strength</th>
            <th>Top concern</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {candidates.map((c) => (
            <tr key={c.candidate_id}>
              <td className="rank">#{c.rank}</td>
              <td>{c.filename}</td>
              <td>
                <div className="score">{percent(c.score)}</div>
                <div className="score-bar">
                  <span style={{ width: percent(c.score) }} />
                </div>
              </td>
              <td>
                <span className={`pill ${c.recommendation.startsWith("Shortlist") ? "yes" : "no"}`}>
                  {c.recommendation}
                </span>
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
          ))}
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

  async function handleDelete(candidate) {
    if (!window.confirm(`Delete ${candidate.filename}? Its analysis will be removed.`)) return;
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
            <p className="hint">No candidates yet. Upload resumes above.</p>
          ) : (
            <RankingTable candidates={candidates} onDelete={handleDelete} />
          )}
        </section>
      </div>
    </div>
  );
}