import { useEffect, useState } from "react";
import { Link } from "react-router";
import { createJob, listJobs } from "../api";

const MIN_DESCRIPTION = 100;

function formatDate(iso) {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

function CreateJobForm({ onCreated }) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const length = description.trim().length;
  const tooShort = length < MIN_DESCRIPTION;

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setSaving(true);
    try {
      const job = await createJob(title.trim(), description.trim());
      setTitle("");
      setDescription("");
      onCreated(job);
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <form className="card" onSubmit={handleSubmit}>
      <h2>Create a job</h2>
      <label>
        Job title
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="e.g. QA Automation Engineer"
          maxLength={200}
          disabled={saving}
        />
      </label>
      <label>
        Job description
        <textarea
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          rows={12}
          placeholder="Paste the full job description, including requirements and responsibilities."
          disabled={saving}
        />
      </label>
      <p className="hint">
        {length} characters{tooShort ? ` (at least ${MIN_DESCRIPTION} needed)` : ""}
      </p>
      {error && <p className="error">{error}</p>}
      <button type="submit" disabled={saving || !title.trim() || tooShort}>
        {saving ? "Reading the job description..." : "Create job"}
      </button>
      {saving && <p className="hint">The AI is extracting the requirements. This can take up to a minute.</p>}
      <p className="hint">New jobs are open: candidates can see them and apply. You can close a job at any time.</p>
    </form>
  );
}

function JobList({ jobs, loading, error, onRefresh }) {
  return (
    <section className="card">
      <div className="list-header">
        <h2>Jobs</h2>
        <button className="secondary" onClick={onRefresh} disabled={loading}>
          {loading ? "Loading..." : "Refresh"}
        </button>
      </div>
      {error && <p className="error">{error}</p>}
      {!error && !loading && jobs.length === 0 && <p className="hint">No jobs yet. Create one to get started.</p>}
      <ul className="job-list">
        {jobs.map((job) => (
          <li key={job.id}>
            <Link to={`/jobs/${job.id}`} className="job">
              <div>
                <div className="job-title">{job.title}</div>
                <div className="job-meta">
                  Job #{job.id} · created {formatDate(job.created_at)}
                </div>
              </div>
              <span className="jb-job-badges">
                <span className={`jb-badge ${job.is_open ? "open" : "closed"}`}>{job.is_open ? "Open" : "Closed"}</span>
                <span className="badge">
                  {job.candidate_count} candidate{job.candidate_count === 1 ? "" : "s"}
                  {job.applicant_count > 0 && ` · ${job.applicant_count} applied`}
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function JobsPage() {
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [lastCreated, setLastCreated] = useState(null);

  async function loadJobs() {
    setLoading(true);
    setError("");
    try {
      setJobs(await listJobs());
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadJobs();
  }, []);

  function handleCreated(job) {
    setLastCreated(job);
    loadJobs();
  }

  const requiredSkills = lastCreated?.job_profile?.required_skills?.map((skill) => skill.name) ?? [];

  return (
    <>
      {lastCreated && (
        <div className="success">
          Created <strong>{lastCreated.title}</strong>. The AI found {requiredSkills.length} required skill
          {requiredSkills.length === 1 ? "" : "s"}.{" "}
          <Link to={`/jobs/${lastCreated.id}`}>Open this job and upload resumes</Link>
          <div className="skills">
            {requiredSkills.slice(0, 12).map((name, i) => (
              <span key={`${name}-${i}`} className="skill">{name}</span>
            ))}
            {requiredSkills.length > 12 && <span className="skill">+{requiredSkills.length - 12} more</span>}
          </div>
        </div>
      )}
      <main className="layout">
        <CreateJobForm onCreated={handleCreated} />
        <JobList jobs={jobs} loading={loading} error={error} onRefresh={loadJobs} />
      </main>
    </>
  );
}