import { Link, Navigate, Route, Routes, useLocation, useNavigate } from "react-router";
import { useAuth } from "./auth";
import AuthPage from "./pages/AuthPage";
import BrowseJobsPage from "./pages/BrowseJobsPage";
import CandidateHome from "./pages/CandidateHome";
import CandidatePage from "./pages/CandidatePage";
import CheckPage from "./pages/CheckPage";
import JobPage from "./pages/JobPage";
import JobsPage from "./pages/JobsPage";
import LandingPage from "./pages/LandingPage";
import OpenJobPage from "./pages/OpenJobPage";
import "./App.css";
import "./landing.css";
import "./jobs-board.css";

const Loading = () => <p className="page-loading">Loading…</p>;

// Only signed-in users with the right role may open the page.
function RequireRole({ role, children }) {
  const { user, checking } = useAuth();
  const location = useLocation();
  if (checking) return <Loading />;
  if (!user) return <Navigate to="/signin" replace state={{ from: location.pathname }} />;
  if (role && user.role !== role) return <Navigate to="/" replace />;
  return children;
}

// "/" shows a different home for each kind of visitor.
function Home() {
  const { user, checking } = useAuth();
  if (checking) return <Loading />;
  if (!user) return <LandingPage />;
  return user.role === "recruiter" ? <JobsPage /> : <CandidateHome />;
}

function TopBar() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  return (
    <header className="topbar">
      <Link to="/" className="brand">
        <span className="brand-mark">H</span>
        <span>Hyrion <span className="brand-ai">AI</span></span>
      </Link>
      <nav className="topbar-nav">
        {user ? (
          <>
            {user.role === "candidate" && (
              <>
                <Link to="/" className="btn btn-ghost">My checks</Link>
                <Link to="/open-jobs" className="btn btn-ghost">Browse jobs</Link>
              </>
            )}
            <span className="user-chip">
              {user.name} · {user.role === "recruiter" ? "Recruiter" : "Candidate"}
            </span>
            <button className="btn btn-ghost" onClick={() => { signOut(); navigate("/"); }}>
              Sign out
            </button>
          </>
        ) : (
          <>
            <Link to="/signin" className="btn btn-ghost">Sign in</Link>
            <Link to="/signup" className="btn btn-gradient">Get started</Link>
          </>
        )}
      </nav>
    </header>
  );
}

export default function App() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const fullWidth = (!user && pathname === "/") || pathname === "/signin" || pathname === "/signup";

  return (
    <div className="app">
      <TopBar />
      {user?.role === "recruiter" && (
        <div className="demo-banner">
          Demo model: trained on a small sample so far. Treat scores as a preview, not a decision.
        </div>
      )}
      <main className={fullWidth ? "" : "page"}>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/signin" element={<AuthPage key="signin" mode="signin" />} />
          <Route path="/signup" element={<AuthPage key="signup" mode="signup" />} />
          <Route path="/jobs/:jobId" element={<RequireRole role="recruiter"><JobPage /></RequireRole>} />
          <Route path="/candidates/:candidateId" element={<RequireRole role="recruiter"><CandidatePage /></RequireRole>} />
          <Route path="/open-jobs" element={<RequireRole role="candidate"><BrowseJobsPage /></RequireRole>} />
          <Route path="/open-jobs/:jobId" element={<RequireRole role="candidate"><OpenJobPage /></RequireRole>} />
          <Route path="/checks/:checkId" element={<RequireRole role="candidate"><CheckPage /></RequireRole>} />
          <Route path="*" element={<p className="page-loading">Page not found. <Link to="/">Go home</Link></p>} />
        </Routes>
      </main>
      <footer className="site-footer">
        Hyrion AI · ULAB CSE Capstone · Decision support only: a person makes every hiring decision.
      </footer>
    </div>
  );
}