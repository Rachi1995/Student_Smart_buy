(function () {
  const api = window.ScholarSavingsAPI;
  if (!api) return;

  function saveSession(data) {
    const user = data.user || {};
    localStorage.setItem("access_token", data.access_token);
    localStorage.setItem("token", data.access_token);
    localStorage.setItem("user_role", user.role || data.role || "student");
    localStorage.setItem("user", JSON.stringify(user));
    if (user.full_name) localStorage.setItem("userName", user.full_name);
  }

  window.loginWithRole = async function (email, password, expectedRole) {
    const body = new URLSearchParams({ username: email, password });
    const data = await api.request("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body
    });
    const role = data.user && data.user.role;
    if (role !== expectedRole) {
      api.logout();
      throw new Error(`This account is not a ${expectedRole} account.`);
    }
    saveSession(data);
    return data;
  };
})();
