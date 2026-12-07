// All calls to the Hyrion backend. The sign-in token is added to every request automatically.
export const API_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";
const AUTH_KEY = "hyrion-auth";

export function getToken() {
  try {
    return JSON.parse(localStorage.getItem(AUTH_KEY))?.token ?? null;
  } catch {
    return null;
  }
}

// Turns FastAPI error details (text, or a list for 422 errors) into one readable sentence.
function formatError(detail, status) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        const field = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : "";
        const message = String(item.msg || "").replace(/^Value error, /, "");
        return field && !message.startsWith("Please") ? `${field}: ${message}` : message;
      })
      .join(" ");
  }
  return `Request failed (${status}).`;
}

async function request(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  let response;
  try {
    response = await fetch(`${API_URL}${path}`, { ...options, headers });
  } catch {
    throw new Error("Cannot reach the Hyrion server. Is the backend running?");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && token) window.dispatchEvent(new Event("hyrion-session-ended"));
    throw new Error(formatError(data?.detail, response.status));
  }
  return data;
}

const postJson = (body) => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

// ---------- accounts ----------
export const register = (form) => request("/auth/register", postJson(form));
export const login = (email, password) => request("/auth/login", postJson({ email, password }));
export const me = () => request("/auth/me");

// ---------- recruiter ----------
export const getHealth = () => request("/health");
export const listJobs = () => request("/jobs");
export const getJob = (jobId) => request(`/jobs/${jobId}`);
export const getRanking = (jobId) => request(`/jobs/${jobId}/ranking`);
export const getCandidate = (candidateId) => request(`/candidates/${candidateId}`);
export const deleteCandidate = (candidateId) => request(`/candidates/${candidateId}`, { method: "DELETE" });

export function createJob(title, description) {
  const form = new FormData();
  form.append("title", title);
  form.append("description", description);
  return request("/jobs", { method: "POST", body: form });
}

export function uploadCandidates(jobId, files) {
  const form = new FormData();
  for (const file of files) form.append("files", file);
  return request(`/jobs/${jobId}/candidates`, { method: "POST", body: form });
}
// ---------- candidate self-checks ----------
export const listChecks = () => request("/me/checks");
export const getCheck = (checkId) => request(`/me/checks/${checkId}`);
export const deleteCheck = (checkId) => request(`/me/checks/${checkId}`, { method: "DELETE" });

export function createCheck(file, jobDescription, jobTitle) {
  const form = new FormData();
  form.append("resume", file);
  form.append("job_description", jobDescription);
  form.append("job_title", jobTitle);
  return request("/me/checks", { method: "POST", body: form });
}