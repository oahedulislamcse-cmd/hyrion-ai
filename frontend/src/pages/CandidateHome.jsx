import { useAuth } from "../auth";

export default function CandidateHome() {
  const { user } = useAuth();
  return (
    <section className="coming-soon">
      <div className="coming-emoji">🚀</div>
      <h1>Welcome, <span className="gradient-text">{user.name}</span>!</h1>
      <p>
        Your candidate space is being built. Soon you'll upload your CV, compare it with a job and see your fit
        score, your strongest points and the skills worth learning next.
      </p>
    </section>
  );
}