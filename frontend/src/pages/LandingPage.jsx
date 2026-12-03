import { Link } from "react-router";

const STEPS = [
  { icon: "📄", title: "Upload CVs", text: "PDF, DOCX or TXT. Contact details are removed before any AI reads them." },
  { icon: "🧠", title: "AI reads them", text: "A language model, guided by the ESCO and O*NET skills databases, extracts skills, experience and education." },
  { icon: "📊", title: "Smart scoring", text: "An XGBoost model turns each profile into a job-fit score and ranks the candidates." },
  { icon: "💡", title: "Clear reasons", text: "SHAP shows which facts pushed each score up or down, so every score can be checked." },
];

export default function LandingPage() {
  return (
    <>
      <section className="hero">
        <div className="blob blob-1" />
        <div className="blob blob-2" />
        <div className="blob blob-3" />
        <div className="hero-inner">
          <div>
            <span className="badge">✨ Explainable AI for recruitment</span>
            <h1>
              Hire with clarity.<br />
              <span className="gradient-text">Grow with insight.</span>
            </h1>
            <p className="hero-lead">
              Hyrion AI reads resumes, scores how well each candidate fits a job, and explains every score in plain
              words, for recruiters and job seekers alike.
            </p>
            <div className="hero-actions">
              <Link to="/signup?role=recruiter" className="btn btn-gradient btn-lg">I'm hiring</Link>
              <Link to="/signup?role=candidate" className="btn btn-ghost btn-lg">I'm looking for a job</Link>
            </div>
            <p className="hero-signin">Already have an account? <Link to="/signin">Sign in</Link></p>
          </div>

          <div className="demo-card" aria-label="Example result">
            <div className="demo-card-top">
              <div className="score-ring"><span>0.82</span></div>
              <div>
                <div className="demo-label">Example result</div>
                <h3>QA Engineer</h3>
                <span className="chip chip-yes">Strong fit</span>
              </div>
            </div>
            <div className="reason">
              <div className="reason-row"><span>Has 4 of 5 required skills</span><span>▲</span></div>
              <div className="bar bar-good"><i style={{ width: "80%" }} /></div>
            </div>
            <div className="reason">
              <div className="reason-row"><span>3 years of relevant experience</span><span>▲</span></div>
              <div className="bar bar-good"><i style={{ width: "60%" }} /></div>
            </div>
            <div className="reason">
              <div className="reason-row"><span>Missing: Postman</span><span>▼</span></div>
              <div className="bar bar-bad"><i style={{ width: "35%" }} /></div>
            </div>
            <div className="chips">
              <span className="chip chip-yes">✓ Selenium</span>
              <span className="chip chip-yes">✓ Java</span>
              <span className="chip chip-yes">✓ SQL</span>
              <span className="chip chip-no">✗ Postman</span>
            </div>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="section-inner">
          <h2 className="section-title">How <span className="gradient-text">Hyrion</span> works</h2>
          <p className="section-sub">From a pile of resumes to a ranked, explained shortlist in four steps.</p>
          <div className="steps">
            {STEPS.map((step, i) => (
              <div key={step.title} className={`step step-${i + 1}`}>
                <div className="step-num">STEP {i + 1}</div>
                <div className="step-icon">{step.icon}</div>
                <h3>{step.title}</h3>
                <p>{step.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="section audiences">
        <div className="section-inner audience-grid">
          <div className="audience">
            <span className="audience-tag tag-purple">For recruiters</span>
            <h3>Find the right people faster</h3>
            <ul>
              <li>Create a job and upload many CVs at once</li>
              <li>Get a ranked list and choose your own shortlist size</li>
              <li>See matched and missing skills for every candidate</li>
              <li>Duplicate CVs are detected automatically</li>
            </ul>
            <Link to="/signup?role=recruiter" className="btn btn-gradient">Start hiring</Link>
          </div>
          <div className="audience">
            <span className="audience-tag tag-orange">For candidates</span>
            <h3>Know where you stand</h3>
            <ul>
              <li>Check your CV against a job you want</li>
              <li>See your fit score and the reasons behind it</li>
              <li>Find the skills you're missing</li>
              <li>Get ideas for what to learn next</li>
            </ul>
            <Link to="/signup?role=candidate" className="btn btn-ghost">Check my CV</Link>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="section-inner trust">
          <div className="trust-item trust-1">
            <div className="step-icon">🔒</div>
            <h3>Private by design</h3>
            <p>Resume files are never stored, only the results. Contact details are removed before AI processing.</p>
          </div>
          <div className="trust-item trust-2">
            <div className="step-icon">🧾</div>
            <h3>Explainable</h3>
            <p>Every score comes with the reasons that raised or lowered it.</p>
          </div>
          <div className="trust-item trust-3">
            <div className="step-icon">🤝</div>
            <h3>People decide</h3>
            <p>Hyrion supports decisions; a recruiter reviews every candidate.</p>
          </div>
        </div>
      </section>

      <section className="cta-band">
        <h2>Ready to see it in action?</h2>
        <p>Create a free account in less than a minute.</p>
        <Link to="/signup" className="btn btn-white btn-lg">Get started</Link>
      </section>
    </>
  );
}