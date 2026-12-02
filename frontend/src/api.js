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

export function listJobs() {
  return request("/jobs");
}

export function createJob(title, description) {
  const form = new FormData();
  form.append("title", title);
  form.append("description", description);
  return request("/jobs", { method: "POST", body: form });
}