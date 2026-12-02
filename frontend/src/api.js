// All calls to the Hyrion backend go through this file.
export const API_URL = "http://127.0.0.1:8000";

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_URL}${path}`, options);
  } catch {
    throw new Error("Cannot reach the backend. Is the server (uvicorn) running?");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    throw new Error(typeof detail === "string" ? detail : `Request failed (error ${response.status}).`);
  }
  return data;
}

export const getHealth = () => request("/health");
export const listJobs = () => request("/jobs");
export const getJob = (jobId) => request(`/jobs/${jobId}`);
export const getRanking = (jobId) => request(`/jobs/${jobId}/ranking`);
export const deleteCandidate = (candidateId) => request(`/candidates/${candidateId}`, { method: "DELETE" });

export function createJob(title, description) {
  const form = new FormData();
  form.append("title", title);
  form.append("description", description);
  return request("/jobs", { method: "POST", body: form });
}

export function uploadCandidates(jobId, files) {
  const form = new FormData();
  files.forEach((file) => form.append("files", file));
  return request(`/jobs/${jobId}/candidates`, { method: "POST", body: form });
}

export const getCandidate = (candidateId) => request(`/candidates/${candidateId}`);