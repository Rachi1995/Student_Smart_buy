(function () {
  const api = window.ScholarSavingsAPI;
  if (!api) return;

  const page = window.location.pathname.split("/").pop().toLowerCase();
  const loadingStyle = document.createElement("style");
  loadingStyle.textContent = "body.admin-live-loading main{visibility:hidden}";
  document.head.appendChild(loadingStyle);
  document.body.classList.add("admin-live-loading");
  const isPending = (status) => ["Pending", "Manual Review"].includes(status);
  const requiresReview = (student) => isPending(student.verification_status) || !student.active || student.account_status === "inactive";
  let realtimeSocket;
  let fallbackTimer;
  const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[char]));

  function statusBadge(status) {
    const classes = status === "Verified"
      ? "bg-emerald-100 text-emerald-800"
      : status === "Rejected"
        ? "bg-red-100 text-red-800"
        : "bg-amber-100 text-amber-800";
    return `<span class="inline-flex rounded-full px-2 py-1 text-[11px] font-semibold ${classes}">${escapeHtml(status || "Pending")}</span>`;
  }

  function documentCell(student) {
    if (!student.student_id_file) return '<span class="text-on-surface-variant">No Student ID uploaded</span>';
    return `<button type="button" class="text-primary underline text-xs" data-document-user="${student.id}">${escapeHtml(student.student_id_filename || "View document")}</button>
      <span class="block text-[11px] text-on-surface-variant">${student.student_id_uploaded_at ? new Date(student.student_id_uploaded_at).toLocaleString() : "Upload time unavailable"}</span>`;
  }

  function findBody() {
    return document.querySelector("table tbody");
  }

  function setupCorePage() {
    const main = document.querySelector("main");
    if (!main || !["admin_dashboard.html", "student.html", "verification.html"].includes(page)) return;
    if (page === "admin_dashboard.html") {
      main.innerHTML = `
        <div class="w-full max-w-screen-2xl mx-auto px-margin-mobile lg:px-margin py-8 space-y-space-lg">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div><h1 class="text-2xl font-bold text-on-surface">Admin Dashboard</h1>
              <p class="text-sm text-on-surface-variant">Live database overview and student verification operations.</p></div>
            <div class="flex items-center gap-2"><select id="report-period" class="rounded-lg border border-outline-variant/40 bg-surface px-2 py-2 text-sm"><option value="7">7 days</option><option value="30" selected>30 days</option><option value="90">90 days</option></select>
              <button id="export-executive-report" class="rounded-lg bg-primary px-3 py-2 text-sm font-semibold text-white"><span class="material-symbols-outlined align-middle text-[16px]">file_download</span> Export Executive Report (PDF)</button></div>
          </div>
          <div class="grid grid-cols-2 gap-3 md:grid-cols-4">
            ${["Total Students", "Verified Students", "Pending Verification", "Rejected Students", "Total Searches", "Today's Searches", "Saved Products", "Active Price Trackers"].map((label) => `<div class="rounded-xl border border-outline-variant/40 bg-surface p-4 shadow-sm"><span class="text-xs text-on-surface-variant">${label}</span><strong class="mt-2 block text-2xl text-primary">0</strong></div>`).join("")}
          </div>
          <section class="rounded-xl border border-outline-variant/40 bg-surface p-4 shadow-sm"><div class="mb-3 flex items-center justify-between"><h2 class="text-lg font-bold">Recent AI Verification Queue</h2><span class="text-xs text-on-surface-variant">Database records only</span></div>
            <div class="overflow-x-auto"><table class="w-full text-left text-sm"><thead class="bg-surface-container-low text-xs uppercase text-outline"><tr><th class="p-3">Student / Program</th><th class="p-3">Registered</th><th class="p-3">AI score</th><th class="p-3">Status</th><th class="p-3">Action</th></tr></thead><tbody><tr><td colspan="5" class="p-8 text-center text-on-surface-variant">Loading verification queue…</td></tr></tbody></table></div>
          </section>
        </div>`;
    } else if (page === "student.html") {
      main.innerHTML = `
        <div class="w-full max-w-screen-2xl mx-auto px-margin-mobile lg:px-margin py-8 space-y-space-lg">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div><h1 class="text-2xl font-bold text-on-surface">Student Directory</h1>
              <p class="text-sm text-on-surface-variant">Live student accounts from the database.</p></div>
            <span id="student-directory-count" class="rounded-full bg-primary-fixed px-3 py-1 text-xs font-semibold text-primary">Loading…</span>
          </div>
          <div class="rounded-xl border border-outline-variant/40 bg-surface p-4 shadow-sm">
            <input class="w-full rounded-lg border border-outline-variant/40 bg-surface-container-low px-3 py-2 text-sm" placeholder="Search student by name, email, college, student ID..." type="search">
          </div>
          <div class="overflow-x-auto rounded-xl border border-outline-variant/40 bg-surface shadow-sm">
            <table class="w-full text-left text-sm"><thead class="bg-surface-container-low text-xs uppercase text-outline">
              <tr><th class="p-3">Student</th><th class="p-3">Institution / Program</th><th class="p-3">Student ID</th><th class="p-3">Verification</th><th class="p-3">Account</th><th class="p-3">Registered</th><th class="p-3">Action</th></tr>
            </thead><tbody><tr><td colspan="7" class="p-8 text-center text-on-surface-variant">Loading students…</td></tr></tbody></table>
          </div>
        </div>`;
    } else {
      main.innerHTML = `
        <div class="w-full max-w-screen-2xl mx-auto px-margin-mobile lg:px-margin py-8 space-y-space-lg">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div><h1 class="text-2xl font-bold text-on-surface">Student Verification</h1>
              <p class="text-sm text-on-surface-variant">Review only real pending student accounts.</p></div>
            <span id="verification-queue-count" class="rounded-full bg-primary-fixed px-3 py-1 text-xs font-semibold text-primary">Loading…</span>
          </div>
          <div class="overflow-x-auto rounded-xl border border-outline-variant/40 bg-surface shadow-sm">
            <table class="w-full text-left text-sm"><thead class="bg-surface-container-low text-xs uppercase text-outline">
              <tr><th class="p-3">Student / Email</th><th class="p-3">Institution</th><th class="p-3">Credential</th><th class="p-3">Program / Year</th><th class="p-3">Status</th><th class="p-3">AI score</th><th class="p-3">Quick actions</th></tr>
            </thead><tbody><tr><td colspan="7" class="p-8 text-center text-on-surface-variant">Loading verification queue…</td></tr></tbody></table>
          </div>
        </div>`;
    }
  }

  async function renderStudents() {
    const body = findBody();
    if (!body) return;
    const search = document.querySelector('input[placeholder*="Search student"]')?.value.trim();
    const statusSelect = [...document.querySelectorAll("select")].find((select) =>
      [...select.options].some((option) => option.textContent.includes("All Verification Statuses"))
    );
    const selectedStatus = statusSelect?.value;
    const params = new URLSearchParams({ limit: "100" });
    if (search) params.set("search", search);
    if (["Verified", "Rejected"].includes(selectedStatus)) params.set("verification_status", selectedStatus);
    const data = await api.request(`/api/admin/students?${params}`);
    const count = document.getElementById("student-directory-count");
    if (count) count.textContent = `${data.total || 0} student${data.total === 1 ? "" : "s"}`;
    body.innerHTML = data.students.map((student) => `
      <tr class="border-b border-outline-variant/20">
        <td class="py-3 px-space-md"><input type="checkbox" data-user-id="${student.id}"></td>
        <td class="py-3 px-space-md"><strong>${escapeHtml(student.full_name)}</strong><br><span class="text-xs text-on-surface-variant">${escapeHtml(student.email)}</span></td>
        <td class="py-3 px-space-md">${escapeHtml(student.college_name)}</td>
        <td class="py-3 px-space-md">${escapeHtml(student.course)} · Year ${escapeHtml(student.current_year)}</td>
        <td class="py-3 px-space-md font-mono">${escapeHtml(student.enrollment_no)}</td>
        <td class="py-3 px-space-md">${statusBadge(student.verification_status)}</td>
        <td class="py-3 px-space-md">${student.active && student.account_status === "active" ? "Active" : "Deactivated"}</td>
        <td class="py-3 px-space-md">${student.created_at ? new Date(student.created_at).toLocaleDateString() : "—"}</td>
        <td class="py-3 px-space-md">${student.active && student.account_status === "active" ? "Enabled" : "Disabled"}</td>
        <td class="py-3 px-space-md text-right"><button class="text-primary underline" data-toggle-user="${student.id}" data-active="${student.active}">${student.active ? "Deactivate" : "Activate"}</button></td>
      </tr>`).join("") || `<tr><td colspan="10" class="p-8 text-center text-on-surface-variant">No students have registered yet.</td></tr>`;
  }

  async function renderVerifications() {
    const body = findBody();
    if (!body) return;
    [...document.querySelectorAll("*")].find((node) =>
      node.children.length === 0 && node.textContent.includes("Active Audit #")
    )?.closest(".bg-surface-container-lowest")?.remove();
    const data = await api.request("/api/admin/verifications");
    const students = data.verifications.filter(requiresReview);
    const count = document.getElementById("verification-queue-count");
    if (count) count.textContent = `${students.length} pending`;
    body.innerHTML = students.map((student) => `
      <tr class="border-b border-outline-variant/20">
        <td class="py-3 px-space-md"><strong>${escapeHtml(student.full_name)}</strong><br><span class="text-xs text-on-surface-variant">${escapeHtml(student.email)}</span></td>
        <td class="py-3 px-space-md">${escapeHtml(student.college_name)}</td>
        <td class="py-3 px-space-md">${escapeHtml(student.enrollment_no)}<br>${documentCell(student)}</td>
        <td class="py-3 px-space-md">${escapeHtml(student.course)} · ${escapeHtml(student.current_year)}</td>
        <td class="py-3 px-space-md">${statusBadge(student.verification_status)}${!student.active ? '<span class="block text-xs text-red-700 mt-1">Deactivated — Review Required</span>' : ""}</td>
        <td class="py-3 px-space-md">${student.verification_score ?? "—"}</td>
        <td class="py-3 px-space-md text-right whitespace-nowrap">
          <button class="rounded bg-emerald-700 px-3 py-1 text-white" data-review="approve" data-user-id="${student.id}">Approve</button>
          <button class="ml-1 rounded bg-red-700 px-3 py-1 text-white" data-review="reject" data-user-id="${student.id}">Reject</button>
          <button class="ml-1 rounded bg-amber-600 px-3 py-1 text-white" data-review="manual-review" data-user-id="${student.id}">Manual review</button>
        </td>
      </tr>`).join("") || `<tr><td colspan="7" class="p-8 text-center text-on-surface-variant">No pending verifications.</td></tr>`;
  }

  async function renderProducts() {
    const body = document.querySelector("#products-table-body") || findBody();
    if (!body) return;
    const query = document.getElementById("product-search")?.value.trim();
    const data = await api.request(`/api/admin/products?limit=100${query ? `&search=${encodeURIComponent(query)}` : ""}`);
    const stats = await api.request("/api/admin/products/stats");
    const statKeys = {"Total Products":"total_products","Active Listings":"active_listings","Inactive Products":"inactive_products","Out of Stock":"out_of_stock","Created This Month":"created_this_month"};
    Object.entries(statKeys).forEach(([label, key]) => {
      const node = document.querySelector(`[data-product-stat="${label}"]`);
      if (node) node.textContent = Number(stats.stats?.[key] || 0).toLocaleString();
    });
    const live = document.getElementById("product-live-status");
    if (live) live.textContent = `${data.total || 0} catalog record${data.total === 1 ? "" : "s"}`;
    body.innerHTML = data.items.map((product) => `
      <tr class="border-b border-outline-variant/20">
        <td class="py-3 px-space-md font-mono">${product.id}</td>
        <td class="py-3 px-space-md"><strong>${escapeHtml(product.name)}</strong><br><span class="text-xs text-on-surface-variant">${escapeHtml(product.category)}</span></td>
        <td class="py-3 px-space-md">${escapeHtml(product.source)}</td>
        <td class="py-3 px-space-md">${product.price == null ? "N/A" : `$${Number(product.price).toFixed(2)}`} / ${product.original_price == null ? "N/A" : `$${Number(product.original_price).toFixed(2)}`}</td>
        <td class="py-3 px-space-md">${escapeHtml(product.availability || "N/A")}</td>
        <td class="py-3 px-space-md">${Number(product.searches || 0)} searches · ${Number(product.unique_students || 0)} students</td>
        <td class="py-3 px-space-md">${product.active ? statusBadge("Active") : statusBadge("Inactive")}</td>
      </tr>`).join("") || `<tr><td colspan="5" class="p-8 text-center text-on-surface-variant">No products have been added.</td></tr>`;
  }

  async function renderDeals() {
    const body = findBody();
    if (!body) return;
    const data = await api.request("/api/admin/deals");
    body.innerHTML = data.items.map((deal) => `
      <tr class="border-b border-outline-variant/20">
        <td class="py-3 px-space-md"><strong>${escapeHtml(deal.title)}</strong><br><span class="text-xs text-on-surface-variant">${escapeHtml(deal.description)}</span></td>
        <td class="py-3 px-space-md">${Number(deal.discount || 0)}%</td>
        <td class="py-3 px-space-md font-mono">${escapeHtml(deal.coupon_code)}</td>
        <td class="py-3 px-space-md">${deal.active ? statusBadge("Active") : statusBadge("Inactive")}</td>
      </tr>`).join("") || `<tr><td colspan="4" class="p-8 text-center text-on-surface-variant">No deals have been added.</td></tr>`;
  }

  async function renderActivityLogs() {
    const body = findBody();
    if (!body) return;
    const data = await api.request("/api/admin/activity-logs");
    body.innerHTML = data.logs.map((log) => `
      <tr class="border-b border-outline-variant/20">
        <td class="py-3 px-space-md">${log.created_at ? new Date(log.created_at).toLocaleString() : "—"}</td>
        <td class="py-3 px-space-md font-mono">${escapeHtml(log.action)}</td>
        <td class="py-3 px-space-md">${escapeHtml(log.details)}</td>
        <td class="py-3 px-space-md">${log.user_id ?? "System"}</td>
      </tr>`).join("") || `<tr><td colspan="4" class="p-8 text-center text-on-surface-variant">No activity has been recorded.</td></tr>`;
  }

  function renderRows(body, columns, rows, emptyMessage) {
    body.innerHTML = rows.map((row) => `<tr class="border-b border-outline-variant/20">${
      columns.map((column) => `<td class="py-3 px-space-md">${column(row)}</td>`).join("")
    }</tr>`).join("") || `<tr><td colspan="${columns.length}" class="p-8 text-center text-on-surface-variant">${emptyMessage}</td></tr>`;
  }

  async function renderSearchAnalytics() {
    const body = findBody();
    if (!body) return;
    const data = await api.request("/api/admin/analytics/search");
    renderRows(body, [
      (row) => escapeHtml(row.query),
      (row) => Number(row.count).toLocaleString()
    ], data.analytics || [], "No searches have been recorded.");
  }

  async function renderPriceTrackers() {
    const body = findBody();
    if (!body) return;
    const data = await api.request("/api/admin/price-trackers");
    renderRows(body, [
      (row) => escapeHtml(row.product_url || `Product #${row.product_id || "—"}`),
      (row) => escapeHtml(row.target_price ?? "—"),
      (row) => escapeHtml(row.current_price ?? "—"),
      (row) => row.active ? statusBadge("Active") : statusBadge("Triggered"),
      (row) => row.created_at ? new Date(row.created_at).toLocaleDateString() : "—"
    ], data.trackers || [], "No price trackers have been created.");
  }

  async function renderNotifications() {
    const body = findBody();
    if (!body) return;
    const data = await api.request("/api/admin/notifications");
    renderRows(body, [
      (row) => escapeHtml(row.title),
      (row) => escapeHtml(row.message),
      (row) => escapeHtml(row.kind),
      (row) => row.read ? "Read" : "Unread",
      (row) => row.created_at ? new Date(row.created_at).toLocaleString() : "—"
    ], data.notifications || [], "No notifications have been sent.");
  }

  async function renderReports() {
    const body = findBody();
    if (!body) return;
    const data = await api.request("/api/admin/reports?days=30");
    const report = data.report || {};
    renderRows(body, [
      (row) => escapeHtml(row.label),
      (row) => Number(row.value).toLocaleString()
    ], Object.entries(report).filter(([key]) => key !== "period_days").map(([label, value]) => ({ label, value })), "No report data is available.");
  }

  async function renderSettings() {
    const body = findBody();
    if (!body) return;
    const data = await api.request("/api/admin/settings");
    renderRows(body, [
      (row) => escapeHtml(row.label),
      (row) => statusBadge(row.value)
    ], Object.entries(data.health || {}).map(([label, value]) => ({ label, value })), "Health data unavailable.");
  }

  function findText(text) {
    return [...document.querySelectorAll("span,h2,h3")].find((node) => node.textContent.trim() === text);
  }

  function renderDashboardStats(stats) {
    const labels = {
      "Total Students": "total_students",
      "Verified Students": "verified_students",
      "Pending Verification": "pending_verification",
      "Rejected Students": "rejected_students",
      "Total Searches": "total_searches",
      "Today's Searches": "today_searches",
      "Total Saved Products": "total_saved_products",
      "Active Price Trackers": "active_price_trackers",
      "Total Products": "total_products",
      "Active Products": "active_products",
      "Total Student Deals": "total_student_deals",
      "Active Deals": "active_deals",
      "Total Notifications": "total_notifications",
      "Unread Notifications": "unread_notifications",
      "Active Users": "active_users",
    };
    Object.entries(labels).forEach(([label, key]) => {
      const title = findText(label);
      const card = title?.closest(".bg-surface");
      const value = card?.querySelector(".font-display-lg, .font-headline-lg, .text-2xl");
      if (value) value.textContent = Number(stats[key] || 0).toLocaleString();
      if (card) {
        card.querySelectorAll("svg").forEach((svg) => svg.remove());
        card.querySelectorAll(".text-emerald-800,.text-error,.text-\\[\\#b45309\\]").forEach((node) => {
          if (node !== value && !node.closest(".font-display-lg")) node.textContent = "Database value";
        });
      }
    });
  }

  async function renderDashboard() {
    const data = await api.request("/api/admin/dashboard");
    const stats = data.stats || {};
    renderDashboardStats(stats);
    const telemetryTitle = findText("AI & Price Telemetry");
    const telemetryCard = telemetryTitle?.closest(".lg\\:col-span-5");
    if (telemetryCard) {
      telemetryCard.innerHTML = `
        <div class="flex items-center justify-between pb-space-sm border-b border-outline-variant/40">
          <div>
            <h2 class="font-headline-md text-headline-md font-bold text-on-surface">Database Activity</h2>
            <span class="font-data-mono text-[11px] text-outline">Live values from the admin API</span>
          </div>
          <span class="w-2 h-2 rounded-full bg-emerald-600 animate-pulse"></span>
        </div>
        <div class="grid grid-cols-2 gap-space-sm mt-space-sm">
          ${[
            ["Total searches", stats.total_searches],
            ["Today's searches", stats.today_searches],
            ["Saved products", stats.total_saved_products],
            ["Active trackers", stats.active_price_trackers],
            ["Active students", stats.active_students],
            ["Deactivated students", stats.deactivated_students],
            ["Products", stats.total_products],
            ["Active deals", stats.active_deals]
          ].map(([label, value]) => `<div class="rounded-lg bg-surface-container-low border border-outline-variant/40 p-space-sm">
            <span class="font-data-mono text-[11px] text-outline">${escapeHtml(label)}</span>
            <strong class="block text-xl text-primary">${Number(value || 0).toLocaleString()}</strong>
          </div>`).join("")}
        </div>`;
    }
    const verificationBody = [...document.querySelectorAll("table tbody")].find((body) =>
      body.closest("section,div")?.textContent.includes("Recent AI Verification Queue")
    ) || document.querySelector("table tbody");
    if (verificationBody) {
      verificationBody.innerHTML = `<tr><td colspan="5" class="p-8 text-center text-on-surface-variant">Loading live verification data…</td></tr>`;
      const queue = ((await api.request("/api/admin/verifications")).verifications || []).filter(requiresReview);
      verificationBody.innerHTML = queue.map((student) => `
        <tr class="border-b border-outline-variant/20">
          <td class="py-3 px-space-sm"><strong>${escapeHtml(student.full_name)}</strong><br><span class="text-xs text-on-surface-variant">${escapeHtml(student.college_name)} · ${escapeHtml(student.course)}</span></td>
          <td class="py-3 px-space-sm">${student.created_at ? new Date(student.created_at).toLocaleDateString() : "—"}</td>
          <td class="py-3 px-space-sm">${student.verification_score == null ? "Not analyzed" : `${student.verification_score}%`}</td>
          <td class="py-3 px-space-sm">${statusBadge(student.verification_status)}${!student.active ? '<span class="block text-xs text-red-700">Deactivated — Review Required</span>' : ""}<br>${documentCell(student)}</td>
          <td class="py-3 px-space-sm text-right whitespace-nowrap">
            <button class="rounded bg-emerald-700 px-3 py-1 text-white" data-review="approve" data-user-id="${student.id}">Approve</button>
            <button class="ml-1 rounded bg-red-700 px-3 py-1 text-white" data-review="reject" data-user-id="${student.id}">Reject</button>
            <button class="ml-1 rounded bg-amber-600 px-3 py-1 text-white" data-review="manual-review" data-user-id="${student.id}">Review</button>
          </td>
        </tr>`).join("") || `<tr><td colspan="5" class="p-8 text-center text-on-surface-variant">No pending student verifications.</td></tr>`;
    }
    const auditTitle = findText("Live Admin Audit Log");
    const auditCard = auditTitle?.closest(".lg\\:col-span-5");
    if (auditCard) {
      const logs = (await api.request("/api/admin/activity-logs")).logs || [];
      auditCard.innerHTML = `
        <div class="flex items-center justify-between pb-space-sm border-b border-outline-variant/40">
          <div>
            <h3 class="font-headline-md text-headline-md font-bold text-on-surface">Recent Admin Activity</h3>
            <span class="font-data-mono text-[11px] text-outline">Database activity log</span>
          </div>
        </div>
        <div class="space-y-space-xs mt-space-sm">
          ${logs.slice(0, 5).map((log) => `<div class="rounded-lg bg-surface-container-low border border-outline-variant/30 p-2">
            <div class="font-body-sm text-on-surface">${escapeHtml(log.action)}</div>
            <div class="font-data-mono text-[10px] text-outline">${log.created_at ? new Date(log.created_at).toLocaleString() : "—"} · ${escapeHtml(log.details)}</div>
          </div>`).join("") || `<div class="p-4 text-center text-on-surface-variant">No admin activity recorded.</div>`}
        </div>`;
    }
    const liveLabel = [...document.querySelectorAll("span")].find((node) => node.textContent.includes("Streaming live via WebSockets"));
    if (liveLabel) liveLabel.textContent = "Live database polling every 10 seconds";
  }

  async function refreshPage() {
    if (page === "admin_dashboard.html") return renderDashboard();
    if (page === "student.html") return renderStudents();
    if (page === "verification.html") return renderVerifications();
    if (page === "products.html") return renderProducts();
    if (page === "studentdeal.html") return renderDeals();
    if (page === "activity_logs.html") return renderActivityLogs();
    if (page === "search 2.html") return renderSearchAnalytics();
    if (page === "ai_monitoring.html") {
      const data = await api.request("/api/admin/ai-monitoring");
      const title = findText("AI Monitoring");
      if (title) title.closest("main")?.querySelectorAll("[data-ai-metric]").forEach((node) => {
        node.textContent = Number(data.aggregate?.[node.dataset.aiMetric] || 0).toLocaleString();
      });
      return;
    }
    if (page === "price_tracking.html") return renderPriceTrackers();
    if (page === "notification 2.html") return renderNotifications();
    if (page === "report.html") return renderReports();
    if (page === "setting.html") return renderSettings();
  }

  async function refresh() {
    try {
      await refreshPage();
      document.body.classList.remove("admin-live-loading");
    } catch (error) {
      document.body.classList.remove("admin-live-loading");
      const main = document.querySelector("main");
      if (main && !main.querySelector("[data-admin-error]")) {
        const banner = document.createElement("div");
        banner.dataset.adminError = "true";
        banner.className = "m-4 rounded-lg bg-error-container px-4 py-3 text-sm text-on-error-container";
        banner.textContent = "Unable to load live admin data. Please check the backend server.";
        main.prepend(banner);
      }

      if ([401, 403].includes(error.status)) {
        api.logout();
        window.location.href = "admin-login.html";
      }
      console.error("Admin data refresh failed", error);
    }
  }

  function addRealtimeStatus() {
    const existing = document.getElementById("admin-realtime-status");
    if (existing) return existing;
    const status = document.createElement("div");
    status.id = "admin-realtime-status";
    status.className = "fixed bottom-4 right-4 z-40 rounded-full bg-surface px-3 py-1 text-xs shadow border border-outline-variant/60";
    document.body.appendChild(status);
    return status;
  }

  function connectRealtime() {
    if (!api.token()) return;
    const status = addRealtimeStatus();
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const socketUrl = `${protocol}//${new URL(api.baseUrl).host}/ws/admin?token=${encodeURIComponent(api.token())}`;
    const setStatus = (label, color) => {
      status.textContent = `● ${label}`;
      status.style.color = color;
    };
    const connect = () => {
      setStatus("Reconnecting...", "#92400e");
      realtimeSocket = new WebSocket(socketUrl);
      realtimeSocket.addEventListener("open", () => {
        setStatus("Live", "#166534");
        clearInterval(fallbackTimer);
      });
      realtimeSocket.addEventListener("message", (event) => {
        const message = JSON.parse(event.data);
        if (message.event !== "connected") refresh();
      });
      realtimeSocket.addEventListener("close", () => {
        setStatus("Reconnecting...", "#92400e");
        clearInterval(fallbackTimer);
        fallbackTimer = setInterval(refresh, 10000);
        window.setTimeout(connect, 3000);
      });
      realtimeSocket.addEventListener("error", () => realtimeSocket.close());
    };
    connect();
  }

  document.addEventListener("click", async (event) => {
    const review = event.target.closest("[data-review]");
    const toggle = event.target.closest("[data-toggle-user]");
    const documentButton = event.target.closest("[data-document-user]");
    const action = event.target.closest("button");
    try {
      if (documentButton) {
        documentButton.disabled = true;
        const response = await fetch(`${api.baseUrl}/api/admin/verifications/${documentButton.dataset.documentUser}/document`, {
          headers: { Authorization: `Bearer ${api.token()}` }
        });
        if (!response.ok) throw new Error("Unable to load the Student ID document.");
        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        window.open(url, "_blank", "noopener");
        window.setTimeout(() => URL.revokeObjectURL(url), 60000);
        documentButton.disabled = false;
        return;
      }
      if (!review && !toggle && action) {
        const actionText = action.textContent.trim();
        if (actionText.includes("Bulk Verify")) {
          action.disabled = true;
          const result = await api.request("/api/admin/verifications/bulk-approve?threshold=95", { method: "POST" });
          alert(`${result.approved_count} student(s) approved.`);
          await refreshPage();
          return;
        }
        if (actionText.includes("Sync Store Prices") || actionText.includes("Deploy Deal Banner")) {
          alert("This integration is not configured, so no changes were made.");
          return;
        }
      }
      if (review) {
        review.disabled = true;
        if (review.dataset.review === "reject" && !window.confirm("Reject this student verification?")) {
          review.disabled = false;
          return;
        }
        await api.request(`/api/admin/verifications/${review.dataset.userId}/${review.dataset.review}`, { method: "POST" });
        await refresh();
      } else if (toggle) {
        toggle.disabled = true;
        const activating = toggle.dataset.active !== "true";
        if (!activating && !window.confirm("Deactivate this student account? Login access will be blocked.")) {
          toggle.disabled = false;
          return;
        }
        await api.request(`/api/admin/users/${toggle.dataset.userId}/status`, {
          method: "PATCH",
          body: JSON.stringify({ active: activating })
        });
        await refresh();
      }
    } catch (error) {
      alert(error.message || "The administrator action failed.");
      if (review || toggle) (review || toggle).disabled = false;
    }
  });

  function start() {
    setupCorePage();
    connectRealtime();
    const actionsPanel = [...document.querySelectorAll("h3")].find((node) => node.textContent.trim() === "Fast Admin Actions");
    if (actionsPanel) actionsPanel.closest(".lg\\:col-span-7")?.remove();

    const exportButton = document.getElementById("export-executive-report");
    if (exportButton) {
      exportButton.addEventListener("click", async () => {
        const period = document.getElementById("report-period")?.value || "30";
        const original = exportButton.innerHTML;
        exportButton.disabled = true;
        exportButton.innerHTML = '<span class="material-symbols-outlined animate-spin text-[16px]">sync</span><span>Preparing PDF…</span>';
        try {
          const response = await fetch(`${api.baseUrl}/api/admin/reports/executive/pdf?days=${encodeURIComponent(period)}`, {
            headers: { Authorization: ["Bearer", api.token()].join(" "), Accept: "application/pdf" }
          });
          if (!response.ok) {
            const error = await response.json().catch(() => ({}));
            throw new Error(error.detail || `Export failed (${response.status})`);
          }
          const blob = await response.blob();
          const url = URL.createObjectURL(blob);
          const link = document.createElement("a");
          link.href = url;
          link.download = `scholarsavings-dashboard-${period}d.pdf`;
          document.body.appendChild(link);
          link.click();
          link.remove();
          URL.revokeObjectURL(url);
        } catch (error) {
          alert(error.message || "Unable to download the executive report.");
        } finally {
          exportButton.disabled = false;
          exportButton.innerHTML = original;
        }
      });
    }
    if (page === "student.html") {
      const search = document.querySelector('input[placeholder*="Search student"]');
      const statusSelect = [...document.querySelectorAll("select")].find((select) =>
        [...select.options].some((option) => option.textContent.includes("All Verification Statuses"))
      );
      let searchTimer;
      search?.addEventListener("input", () => {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(renderStudents, 250);
      });
      document.getElementById("product-export-csv")?.addEventListener("click", async () => {
        const query = search?.value.trim();
        const response = await fetch(`${api.baseUrl}/api/admin/products/export/csv${query ? `?search=${encodeURIComponent(query)}` : ""}`, {
          headers: { Authorization: ["Bearer", api.token()].join(" "), Accept: "text/csv" }
        });
        if (!response.ok) {
          alert("Unable to export products.");
          return;
        }
        const link = document.createElement("a");
        link.href = URL.createObjectURL(await response.blob());
        link.download = "scholarsavings-products.csv";
        link.click();
        URL.revokeObjectURL(link.href);
      });
      statusSelect?.addEventListener("change", renderStudents);
    }
    if (page === "products.html") {
      const search = document.getElementById("product-search");
      let productSearchTimer;
      search?.addEventListener("input", () => {
        clearTimeout(productSearchTimer);
        productSearchTimer = setTimeout(renderProducts, 250);
      });
      document.getElementById("product-create-form")?.addEventListener("submit", async (event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const data = Object.fromEntries(new FormData(form).entries());
        data.price = Number(data.price);
        try {
          await api.request("/api/admin/products", { method: "POST", body: JSON.stringify(data) });
          form.reset();
          await renderProducts();
        } catch (error) {
          alert(error.message || "Unable to create product.");
        }
      });
    }
    refresh();
    connectRealtime();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
