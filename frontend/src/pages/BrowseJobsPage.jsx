import { useEffect, useState } from "react";
import { Link } from "react-router";
import { listOpenJobs } from "../api";

function formatDate(iso) {
  return new Date(iso).toLocaleDateString(undefined, { dateStyle: "medium" });
}

// Candidates: every job a recruiter has posted and kept open.
export default function BrowseJobsPage() {
  const [jobs, setJobs] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    listOpenJobs().then(setJobs).catch((err) => setError(err.message));
  }, []);

  return (
    <div className="cand">
      <Link to="/" className="back">← My home</Link>
      <section className="cand-hero">
        <h1>Open jobs</h1>
        <p>Pick a job, check how well your CV fits it in private, and apply if you like the result.</p>
      </section>

      {error && <div className="form-error">{error}</div>}
      {!jobs && !error && <p className="muted-text">Loading…</p>}
      {jobs && jobs.length === 0 && (
        <div className="cand-card">
          <p className="muted-text">
            No open jobs right now. You can still check your CV against any job description on your{" "}
            <Link to="/">home page</Link>.
          </p>
        </div>
      )}

      <div className="jb-list">
        {jobs?.map((job) => (
          <Link key={job.id} to={`/open-jobs/${job.id}`} className="jb-job">
            <div className="jb-job-top">
              <strong className="jb-job-title">{job.title}</strong>
              {job.applied && <span className="jb-badge applied">Applied ✓</span>}
            </div>
            <div className="jb-meta">Posted by {job.recruiter} · {formatDate(job.created_at)}</div>
            <p className="jb-summary">{job.summary}</p>
            <span className="jb-cta">View job and check my CV →</span>
          </Link>
        ))}
      </div>
    </div>
  );
}
