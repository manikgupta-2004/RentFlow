/**
 * Login page controller & dashboard authentication/navigation shell.
 */

const MANAGER_NAV = [
  { id: "dashboard", label: "Dashboard" },
  { id: "units", label: "Properties / Units" },
  { id: "rent", label: "Rent Management" },
  { id: "bulk-rent", label: "Bulk Payments" },
  { id: "maintenance", label: "Maintenance Requests" },
  { id: "contractors", label: "Contractors" },
  { id: "alerts", label: "Rent Alerts", badgeId: "navAlertBadge" },
  { id: "reports", label: "Reports" },
];

const CONTRACTOR_NAV = [
  { id: "dashboard", label: "My Dashboard" },
  { id: "maintenance", label: "Assigned Requests" },
];

function initHomePage() {
  const token = AuthStore.getToken();
  const user = AuthStore.getUser();
  const navActions = document.getElementById("homeNavActions");
  if (token && user && navActions) {
    navActions.innerHTML = `
      <span class="small text-muted d-none d-md-inline">Signed in as <strong>${escapeHtml(user.name)}</strong></span>
      <a href="dashboard.html" class="btn btn-primary btn-sm fw-semibold">Open Dashboard</a>
    `;
  }
}

function initLoginPage() {
  const params = new URLSearchParams(window.location.search);
  const roleHint = (params.get("role") || "manager").toLowerCase();
  const modeHint = (params.get("mode") || "login").toLowerCase();

  const existingToken = AuthStore.getToken();
  if (existingToken) {
    apiRequest("/auth/me", { skipAuthRedirect: true })
      .then((res) => {
        AuthStore.saveSession(existingToken, res.user);
        window.location.href = "dashboard.html";
      })
      .catch(() => AuthStore.clearSession());
  }

  const loginForm = document.getElementById("loginForm");
  const loginError = document.getElementById("loginError");
  const loginBtn = document.getElementById("loginSubmitBtn");
  const emailInput = document.getElementById("loginEmail");
  const roleTabs = document.querySelectorAll("[data-login-role]");
  const portalHint = document.getElementById("portalRoleHint");
  const registerInfo = document.getElementById("registerAccessNotice");
  const bootstrapCard = document.getElementById("bootstrapSection");
  const bootstrapForm = document.getElementById("bootstrapForm");
  const bootstrapError = document.getElementById("bootstrapError");

  const applyRoleTab = (role) => {
    roleTabs.forEach((btn) => {
      const active = btn.getAttribute("data-login-role") === role;
      btn.classList.toggle("active", active);
    });
    if (emailInput) {
      emailInput.placeholder =
        role === "contractor" ? "ramesh@rentflow.demo" : "manager@rentflow.demo";
    }
    if (portalHint) {
      portalHint.textContent =
        role === "contractor"
          ? "Contractor Portal — view assigned repairs, update job status, and add timeline notes."
          : "Owner / Property Manager Portal — full portfolio, rent tracking, alerts, and team assignments.";
    }
  };

  applyRoleTab(roleHint === "contractor" ? "contractor" : "manager");
  roleTabs.forEach((btn) => {
    btn.addEventListener("click", () => applyRoleTab(btn.getAttribute("data-login-role")));
  });

  apiRequest("/auth/bootstrap-status", { skipAuth: true, skipAuthRedirect: true })
    .then((data) => {
      if (data.needs_bootstrap && bootstrapCard) {
        bootstrapCard.classList.remove("d-none");
      } else if (modeHint === "register" && registerInfo) {
        registerInfo.classList.remove("d-none");
      }
    })
    .catch(() => {
      // Ignore if backend is offline; login submit will surface a clear error.
    });

  if (loginForm) {
    loginForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      loginError.classList.add("d-none");
      loginBtn.disabled = true;
      loginBtn.textContent = "Signing in...";

      try {
        const email = document.getElementById("loginEmail").value.trim();
        const password = document.getElementById("loginPassword").value;
        const data = await apiRequest("/auth/login", {
          method: "POST",
          body: { email, password },
          skipAuth: true,
          skipAuthRedirect: true,
        });
        AuthStore.saveSession(data.access_token, data.user);
        window.location.href = "dashboard.html";
      } catch (err) {
        loginError.textContent = err.message;
        loginError.classList.remove("d-none");
      } finally {
        loginBtn.disabled = false;
        loginBtn.textContent = "Sign In";
      }
    });
  }

  if (bootstrapForm) {
    bootstrapForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      bootstrapError.classList.add("d-none");
      try {
        const name = document.getElementById("bootstrapName").value.trim();
        const email = document.getElementById("bootstrapEmail").value.trim();
        const password = document.getElementById("bootstrapPassword").value;
        await apiRequest("/auth/register", {
          method: "POST",
          body: { name, email, password, role: "manager" },
          skipAuth: true,
          skipAuthRedirect: true,
        });
        const loginRes = await apiRequest("/auth/login", {
          method: "POST",
          body: { email, password },
          skipAuth: true,
          skipAuthRedirect: true,
        });
        AuthStore.saveSession(loginRes.access_token, loginRes.user);
        window.location.href = "dashboard.html";
      } catch (err) {
        bootstrapError.textContent = err.message;
        bootstrapError.classList.remove("d-none");
      }
    });
  }
}

async function initDashboardShell() {
  const token = AuthStore.getToken();
  if (!token) {
    window.location.href = "login.html";
    return null;
  }

  let user;
  try {
    const res = await apiRequest("/auth/me");
    user = res.user;
    AuthStore.saveSession(token, user);
  } catch {
    AuthStore.clearSession();
    window.location.href = "login.html";
    return null;
  }

  const userNameEl = document.getElementById("currentUserName");
  const userRoleEl = document.getElementById("currentUserRole");
  if (userNameEl) userNameEl.textContent = user.name;
  if (userRoleEl) {
    userRoleEl.textContent = user.role === "manager" ? "Property Manager" : "Contractor";
    userRoleEl.className = `badge role-pill ${
      user.role === "manager" ? "text-bg-primary" : "text-bg-secondary"
    }`;
  }

  const navItems = user.role === "manager" ? MANAGER_NAV : CONTRACTOR_NAV;
  const navContainer = document.getElementById("sidebarNav");
  navContainer.innerHTML = navItems
    .map(
      (item) => `
      <a href="#${item.id}" class="nav-link" data-view="${item.id}">
        <span>${escapeHtml(item.label)}</span>
        ${
          item.badgeId
            ? `<span id="${item.badgeId}" class="badge rounded-pill text-bg-danger d-none">0</span>`
            : ""
        }
      </a>`
    )
    .join("");

  const logoutBtn = document.getElementById("logoutBtn");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", () => {
      AuthStore.clearSession();
      window.location.href = "login.html";
    });
  }

  const sidebarToggle = document.getElementById("sidebarToggle");
  const sidebarEl = document.getElementById("appSidebar");
  if (sidebarToggle && sidebarEl) {
    sidebarToggle.addEventListener("click", () => sidebarEl.classList.toggle("show"));
  }

  return user;
}
