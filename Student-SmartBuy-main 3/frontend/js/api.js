(function () {
  const API_BASE_URL = (
    window.SCHOLARSAVINGS_API_BASE_URL || "http://127.0.0.1:8000"
  ).replace(/\/+$/, "");

  function token() {
    return localStorage.getItem("access_token") || localStorage.getItem("token") || "";
  }

  async function request(path, options) {
    const config = { ...(options || {}) };
    const headers = new Headers(config.headers || {});
    if (!headers.has("Accept")) headers.set("Accept", "application/json");
    if (config.body && !(config.body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    const accessToken = token();
    if (accessToken) headers.set("Authorization", ["Bearer", accessToken].join(" "));
    config.headers = headers;

    const response = await fetch(`${API_BASE_URL}${path}`, config);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(data.detail || data.message || `Request failed (${response.status})`);
      error.status = response.status;
      error.data = data;
      throw error;
    }
    return data;
  }

  window.ScholarSavingsAPI = {
    baseUrl: API_BASE_URL,
    request,
    token,
    logout() {
      ["access_token", "token", "jwt_token", "user_role", "user", "admin_user", "userName"].forEach(
        (key) => localStorage.removeItem(key)
      );
    }
  };
})();
