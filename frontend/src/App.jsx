import { useEffect, useState } from "react";
import { Link, Route, Routes } from "react-router";
import { getHealth } from "./api";
import CandidatePage from "./pages/CandidatePage";
import JobPage from "./pages/JobPage";
import JobsPage from "./pages/JobsPage";
import "./App.css";

export default function App() {
  const [health, setHealth] = useState(null);

  useEffect(() => {
    getHealth().then(setHealth).catch(() => setHealth(null));
  }, []);

  return (
    <div className="app">
      <header className="header">
        <Link to="/" className="brand">Hyrion AI</Link>
        <p>Smart recruitment, explained</p>
      </header>

      {health?.dry_run_model && (
        <div className="warning">
          Preview model: trained on only {health.model_trained_rows} resume–job pairs so far.
          Scores and rankings are not reliable yet.
        </div>
      )}

      <Routes>
        <Route path="/" element={<JobsPage />} />
        <Route path="/jobs/:jobId" element={<JobPage />} />
        <Route path="/candidates/:candidateId" element={<CandidatePage />} />
        <Route path="*" element={<p>Page not found. <Link to="/">Back to jobs</Link></p>} />
      </Routes>

      <footer className="footer">
        Decision support only. Scores estimate job-relevant fit; they are not hiring decisions.
      </footer>
    </div>
  );
}