(function () {
  const pageToPath = {
    "Admin_dashboard.HTML": "dashboard",
    "STUDENT.HTML": "students",
    "VERIFICATION.HTML": "verification",
    "PRODUCTS.HTML": "products",
    "STUDENTDEAL.HTML": "student-deals",
    "SEARCH 2.HTML": "search-analytics",
    "AI_MONITORING.HTML": "ai-monitoring",
    "PRICE_TRACKING.HTML": "price-tracker",
    "NOTIFICATION 2.HTML": "notifications",
    "REPORT.HTML": "reports-exports",
    "ACTIVITY_LOGS.HTML": "activity-logs",
    "SETTING.HTML": "settings"
  };
  const adminPages = new Set(Object.keys(pageToPath));
  const currentPage = window.location.pathname.split("/").pop();

  document.querySelectorAll("body > aside nav a[data-path]").forEach((link) => {
    const active = link.dataset.path === pageToPath[currentPage];
    link.classList.toggle("sidebar-link-active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });

  function clearAdminSession() {
    ["access_token", "token", "jwt_token", "user_role", "admin_user", "user"].forEach(
      (key) => localStorage.removeItem(key)
    );
  }

  function redirectToAdminLogin() {
    clearAdminSession();
    window.location.href = "admin-login.html";
  }

  window.clearAdminSession = clearAdminSession;
  window.logoutAdmin = redirectToAdminLogin;
  window.adminLogout = redirectToAdminLogin;

  const nav = document.querySelector("body > aside nav");
  if (nav && !nav.querySelector("[data-action='logout']")) {
    const logout = document.createElement("a");
    logout.href = "#";
    logout.dataset.action = "logout";
    logout.className = "mt-4 flex items-center gap-space-sm px-space-sm py-1.5 rounded-lg text-[#d3c4bb]/80 hover:bg-[#3d291c]/50 hover:text-white transition-all";
    logout.innerHTML = '<span class="material-symbols-outlined text-[18px]">logout</span><span class="font-body-sm text-body-sm">Logout</span>';
    nav.appendChild(logout);
  }

  async function guardAdminAccess() {
    if (!adminPages.has(currentPage)) return;
    if (!window.ScholarSavingsAPI || !window.ScholarSavingsAPI.token()) {
      redirectToAdminLogin();
      return;
    }
    try {
      const data = await window.ScholarSavingsAPI.request("/api/auth/me");
      const role = data && data.user && data.user.role;
      if (role !== "admin") {
        redirectToAdminLogin();
        return;
      }
      localStorage.setItem("user_role", role);
      localStorage.setItem("admin_user", JSON.stringify(data.user));
    } catch (error) {
      redirectToAdminLogin();
    }
  }

  window.ensureAdminAccess = guardAdminAccess;
  document.addEventListener("DOMContentLoaded", guardAdminAccess);
  const liveScript = document.createElement("script");
  liveScript.src = "admin-live.js";
  liveScript.async = false;
  document.head.appendChild(liveScript);
  document.addEventListener("click", (event) => {
    const trigger = event.target.closest("[data-action='logout'], #admin-logout, [data-logout]");
    if (!trigger) return;
    event.preventDefault();
    redirectToAdminLogin();
  });
})();
