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

export async function login(username, password) {
  const { token, user } = await request("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password })
  });
  localStorage.setItem(TOKEN_KEY, token);
  return user;
}

export async function logout() {
  try {
    await request("/auth/logout", { method: "POST" });
  } catch (err) {
    console.error("Logout request failed:", err);
  }
  if (getToken()) forgetLogin();
}
