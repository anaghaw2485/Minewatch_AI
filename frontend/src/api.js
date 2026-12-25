// Set VITE_API_URL when building for deployment.
const API = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const TOKEN_KEY = "minewatch-token";

export const getToken = () => localStorage.getItem(TOKEN_KEY);

let onLoggedOut = () => {};
export const setLoggedOutHandler = handler => { onLoggedOut = handler; };

function forgetLogin() {
  localStorage.removeItem(TOKEN_KEY);
  onLoggedOut();
}

async function send(url, options = {}) {
  // Never send the login anywhere except the API.
  if (!url?.startsWith("/")) throw new Error("Invalid address");
  const token = getToken();
  const response = await fetch(`${API}${url}`, {
    ...options,
    headers: { ...options.headers, ...(token && { Authorization: `Bearer ${token}` }) }
  });
  if (response.ok) return response;

  // Ignore a late answer to a login that has since been replaced.
  if (response.status === 401 && token && token === getToken()) forgetLogin();
  const data = await response.json().catch(() => ({}));
  const error = new Error(typeof data.detail === "string" ? data.detail : "Request failed");
  error.status = response.status;
  throw error;
}

export const request = async (url, options) => (await send(url, options)).json();

// Images and PDFs need the login too, so they cannot be plain links.
export const requestFile = async url => (await send(url)).blob();

async function startSession(url, body) {
  const { token, user } = await request(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  });
  localStorage.setItem(TOKEN_KEY, token);
  return user;
}

export const login = (username, password) => startSession("/auth/login", { username, password });

export const signup = details => startSession("/auth/signup", details);

// A free server sleeps when idle. Waking it as soon as the login page opens
// means it is usually ready by the time the form is filled in.
export async function wakeServer() {
  const started = Date.now();
  try {
    await fetch(`${API}/health`);
    return { awake: true, seconds: (Date.now() - started) / 1000 };
  } catch {
    return { awake: false, seconds: (Date.now() - started) / 1000 };
  }
}

// What this server offers. On Vercel analyses run inside the upload request, ZIP
// datasets are not available and one request may carry at most 4.5 MB.
let featuresPromise = null;
export function serverFeatures() {
  featuresPromise ??= fetch(`${API}/health`)
    .then(response => response.json())
    .then(body => ({ background_jobs: true, zip_datasets: true, max_request_mb: null, ...body.features }))
    .catch(() => { featuresPromise = null; return { background_jobs: true, zip_datasets: true, max_request_mb: null }; });
  return featuresPromise;
}

// The most one of the two images may weigh, leaving room for the rest of the form.
export async function imageByteBudget() {
  const { max_request_mb: mb } = await serverFeatures();
  return mb ? Math.floor((mb * 1024 * 1024 - 64 * 1024) / 2) : undefined;
}

// Uploads with real progress, which fetch cannot report.
export function upload(url, form, onProgress) {
  if (!url?.startsWith("/")) return Promise.reject(new Error("Invalid address"));
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API}${url}`);
    const token = getToken();
    if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.upload.onprogress = e => e.lengthComputable && onProgress?.(e.loaded / e.total);
    xhr.onload = () => {
      let data = {};
      try { data = JSON.parse(xhr.responseText); } catch { /* not JSON */ }
      if (xhr.status >= 200 && xhr.status < 300) return resolve(data);
      if (xhr.status === 401 && token && token === getToken()) forgetLogin();
      const error = new Error(typeof data.detail === "string" ? data.detail : "Upload failed");
      error.status = xhr.status;
      reject(error);
    };
    xhr.onerror = () => reject(new Error("The upload did not reach the server. Check your connection and try again."));
    xhr.send(form);
  });
}

export async function logout() {
  try {
    await request("/auth/logout", { method: "POST" });
  } catch (err) {
    console.error("Logout request failed:", err);
  }
  if (getToken()) forgetLogin();
}
