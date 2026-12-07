/**
 * Home page, split-screen Owner/Contractor portals, and dashboard shell controller.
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
      <span class="small text-muted d-none d-md-inline">Signed in as <strong>${escapeHtml(
        user.name
      )}</strong></span>
      <a href="dashboard.html" class="btn btn-primary btn-sm px-3 fw-semibold">Open Dashboard</a>
    `;
  }
}

function initPortalLoginPage(expectedRole) {
  const params = new URLSearchParams(window.location.search);
  const initialTab = (params.get("tab") || "signin").toLowerCase();

  const existingToken = AuthStore.getToken();
  if (existingToken) {
    apiRequest("/auth/me", { skipAuthRedirect: true })
      .then((res) => {
        AuthStore.saveSession(existingToken, res.user);
        window.location.href = "dashboard.html";
      })
      .catch(() => AuthStore.clearSession());
  }

  // Tab switching for Owner (signin | register) or Contractor (signin | info)
  const tabButtons = document.querySelectorAll("[data-auth-tab]");
  const signInPane =
    document.getElementById("ownerSignInPane") ||
    document.getElementById("contractorSignInPane");
  const secondaryPane =
    document.getElementById("ownerRegisterPane") ||
    document.getElementById("contractorInfoPane");

  const setActiveTab = (tabName) => {
    const isSecondary = tabName === "register" || tabName === "info";
    tabButtons.forEach((btn) => {
      const t = btn.getAttribute("data-auth-tab");
      btn.classList.toggle("active", isSecondary ? t !== "signin" : t === "signin");
    });
    if (signInPane) signInPane.classList.toggle("d-none", isSecondary);
    if (secondaryPane) secondaryPane.classList.toggle("d-none", !isSecondary);
  };

  setActiveTab(initialTab);
  tabButtons.forEach((btn) => {
    btn.addEventListener("click", () => setActiveTab(btn.getAttribute("data-auth-tab")));
  });

  const switchOwnerBtn = document.getElementById("switchToOwnerSignInBtn");
  if (switchOwnerBtn) {
    switchOwnerBtn.addEventListener("click", () => setActiveTab("signin"));
  }
  const switchContractorBtn = document.getElementById("switchToContractorSignInBtn");
  if (switchContractorBtn) {
    switchContractorBtn.addEventListener("click", () => setActiveTab("signin"));
  }

  const bootstrapSection = document.getElementById("bootstrapSection");
  const alreadyBootstrapped = document.getElementById("ownerAlreadyBootstrapped");

  if (expectedRole === "manager") {
    apiRequest("/auth/bootstrap-status", { skipAuth: true, skipAuthRedirect: true })
      .then((data) => {
        if (data.needs_bootstrap) {
          if (bootstrapSection) bootstrapSection.classList.remove("d-none");
          if (alreadyBootstrapped) alreadyBootstrapped.classList.add("d-none");
        } else {
          if (bootstrapSection) bootstrapSection.classList.add("d-none");
          if (alreadyBootstrapped) alreadyBootstrapped.classList.remove("d-none");
        }
      })
      .catch(() => {
        if (alreadyBootstrapped) alreadyBootstrapped.classList.remove("d-none");
      });
  }

  const loginForm = document.getElementById("loginForm");
  const loginError = document.getElementById("loginError");
  const loginBtn = document.getElementById("loginSubmitBtn");
  const defaultBtnText = loginBtn ? loginBtn.textContent.trim() : "Sign In";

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

        if (expectedRole && data.user && data.user.role !== expectedRole) {
          const targetPortal =
            data.user.role === "contractor"
              ? '<a href="contractor-login.html" class="alert-link">Contractor Portal</a>'
              : '<a href="owner-login.html" class="alert-link">Owner / Manager Portal</a>';
          const roleLabel =
            data.user.role === "contractor" ? "Maintenance Contractor" : "Property Manager";
          loginError.innerHTML = `This account is registered as <strong>${roleLabel}</strong>. Please sign in via the ${targetPortal}.`;
          loginError.classList.remove("d-none");
          return;
        }

        AuthStore.saveSession(data.access_token, data.user);
        window.location.href = "dashboard.html";
      } catch (err) {
        loginError.textContent = err.message;
        loginError.classList.remove("d-none");
      } finally {
        loginBtn.disabled = false;
        loginBtn.textContent = defaultBtnText;
      }
    });
  }

  const bootstrapForm = document.getElementById("bootstrapForm");
  const bootstrapError = document.getElementById("bootstrapError");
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
    window.location.href = "index.html";
    return null;
  }

  let user;
  try {
    const res = await apiRequest("/auth/me");
    user = res.user;
    AuthStore.saveSession(token, user);
  } catch {
    AuthStore.clearSession();
    window.location.href = "index.html";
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
      window.location.href = "index.html";
    });
  }

  const sidebarToggle = document.getElementById("sidebarToggle");
  const sidebarEl = document.getElementById("appSidebar");
  if (sidebarToggle && sidebarEl) {
    sidebarToggle.addEventListener("click", () => sidebarEl.classList.toggle("show"));
  }

  return user;
}
