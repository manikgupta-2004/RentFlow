/**
 * Property Units UI module (Manager-only).
 */

const UnitsUI = {
  includeArchived: "false",
  search: "",
  units: [],
  pendingConfirmAction: null,

  init() {
    const filterButtons = document.querySelectorAll("[data-unit-filter]");
    filterButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        filterButtons.forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        this.includeArchived = btn.getAttribute("data-unit-filter");
        this.loadUnits();
      });
    });

    const searchInput = document.getElementById("unitSearchInput");
    let searchTimer = null;
    if (searchInput) {
      searchInput.addEventListener("input", () => {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(() => {
          this.search = searchInput.value.trim();
          this.loadUnits();
        }, 250);
      });
    }

    const addBtn = document.getElementById("addUnitBtn");
    if (addBtn) {
      addBtn.addEventListener("click", () => this.openUnitModal());
    }

    const unitForm = document.getElementById("unitForm");
    if (unitForm) {
      unitForm.addEventListener("submit", (e) => this.saveUnit(e));
    }

    const confirmBtn = document.getElementById("confirmActionBtn");
    if (confirmBtn) {
      confirmBtn.addEventListener("click", async () => {
        if (this.pendingConfirmAction) {
          await this.pendingConfirmAction();
          this.pendingConfirmAction = null;
        }
      });
    }
  },

  async loadUnits() {
    const tbody = document.getElementById("unitsTableBody");
    const loading = document.getElementById("unitsLoading");
    const empty = document.getElementById("unitsEmpty");
    const errorBox = document.getElementById("unitsError");
    const graceBadge = document.getElementById("gracePeriodInfo");

    errorBox.classList.add("d-none");
    empty.classList.add("d-none");
    tbody.innerHTML = "";
    loading.classList.remove("d-none");

    try {
      const params = new URLSearchParams({ include_archived: this.includeArchived });
      if (this.search) params.set("search", this.search);

      const data = await apiRequest(`/units?${params.toString()}`);
      this.units = data.units || [];

      if (graceBadge && data.grace_period_days != null) {
        graceBadge.textContent = `Rent due 1st of month • ${data.grace_period_days}-day grace period`;
      }

      if (this.units.length === 0) {
        empty.classList.remove("d-none");
        return;
      }

      tbody.innerHTML = this.units
        .map((unit) => {
          const statusBadge = unit.is_archived
            ? '<span class="badge text-bg-secondary">Archived</span>'
            : '<span class="badge text-bg-success">Active</span>';
          const archiveBtn = unit.is_archived
            ? `<button class="btn btn-sm btn-outline-success" data-action="restore" data-id="${unit.id}">Restore</button>`
            : `<button class="btn btn-sm btn-outline-warning" data-action="archive" data-id="${unit.id}">Archive</button>`;

          return `
            <tr>
              <td class="fw-semibold">${escapeHtml(unit.unit_number)}</td>
              <td>${escapeHtml(unit.address)}</td>
              <td>${escapeHtml(unit.tenant_name)}</td>
              <td>${formatCurrency(unit.monthly_rent)}</td>
              <td>${statusBadge}</td>
              <td class="text-end text-nowrap">
                <button class="btn btn-sm btn-outline-secondary me-1" data-action="view" data-id="${unit.id}">Details</button>
                <button class="btn btn-sm btn-outline-primary me-1" data-action="edit" data-id="${unit.id}">Edit</button>
                ${archiveBtn}
              </td>
            </tr>
          `;
        })
        .join("");

      tbody.querySelectorAll("button[data-action]").forEach((btn) => {
        const id = Number(btn.getAttribute("data-id"));
        const action = btn.getAttribute("data-action");
        btn.addEventListener("click", () => {
          if (action === "view") this.openDetailModal(id);
          if (action === "edit") this.openUnitModal(id);
          if (action === "archive") this.confirmArchiveToggle(id, true);
          if (action === "restore") this.confirmArchiveToggle(id, false);
        });
      });
    } catch (err) {
      errorBox.textContent = err.message;
      errorBox.classList.remove("d-none");
    } finally {
      loading.classList.add("d-none");
    }
  },

  openUnitModal(unitId = null) {
    const modalEl = document.getElementById("unitModal");
    const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
    const title = document.getElementById("unitModalTitle");
    const errBox = document.getElementById("unitFormError");
    errBox.classList.add("d-none");

    const unit = unitId ? this.units.find((u) => u.id === unitId) : null;
    document.getElementById("unitIdField").value = unit ? unit.id : "";
    document.getElementById("unitNumberField").value = unit ? unit.unit_number : "";
    document.getElementById("unitAddressField").value = unit ? unit.address : "";
    document.getElementById("unitTenantField").value = unit ? unit.tenant_name : "";
    document.getElementById("unitRentField").value = unit ? unit.monthly_rent : "";
    title.textContent = unit ? `Edit Unit ${unit.unit_number}` : "Add Rental Unit";

    modal.show();
  },

  async saveUnit(e) {
    e.preventDefault();
    const errBox = document.getElementById("unitFormError");
    const saveBtn = document.getElementById("saveUnitBtn");
    errBox.classList.add("d-none");
    saveBtn.disabled = true;

    const unitId = document.getElementById("unitIdField").value;
    const payload = {
      unit_number: document.getElementById("unitNumberField").value.trim(),
      address: document.getElementById("unitAddressField").value.trim(),
      tenant_name: document.getElementById("unitTenantField").value.trim(),
      monthly_rent: document.getElementById("unitRentField").value,
    };

    try {
      if (unitId) {
        await apiRequest(`/units/${unitId}`, { method: "PUT", body: payload });
      } else {
        await apiRequest("/units", { method: "POST", body: payload });
      }
      bootstrap.Modal.getInstance(document.getElementById("unitModal")).hide();
      await this.loadUnits();
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    } finally {
      saveBtn.disabled = false;
    }
  },

  confirmArchiveToggle(unitId, archive) {
    const unit = this.units.find((u) => u.id === unitId);
    if (!unit) return;

    const modalEl = document.getElementById("confirmModal");
    const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
    document.getElementById("confirmModalTitle").textContent = archive
      ? `Archive Unit ${unit.unit_number}?`
      : `Restore Unit ${unit.unit_number}?`;
    document.getElementById("confirmModalBody").textContent = archive
      ? "Archiving hides this unit from the default active portfolio while keeping all rent history and maintenance requests."
      : "Restoring returns this unit to the active portfolio view.";

    const confirmBtn = document.getElementById("confirmActionBtn");
    confirmBtn.className = archive ? "btn btn-warning" : "btn btn-success";
    confirmBtn.textContent = archive ? "Archive Unit" : "Restore Unit";

    this.pendingConfirmAction = async () => {
      try {
        await apiRequest(`/units/${unitId}/${archive ? "archive" : "restore"}`, {
          method: "POST",
        });
        modal.hide();
        await this.loadUnits();
      } catch (err) {
        const errorBox = document.getElementById("unitsError");
        errorBox.textContent = err.message;
        errorBox.classList.remove("d-none");
        modal.hide();
      }
    };

    modal.show();
  },

  async openDetailModal(unitId) {
    const modalEl = document.getElementById("unitDetailModal");
    const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
    const body = document.getElementById("unitDetailBody");
    body.innerHTML = '<div class="text-center py-4 text-muted">Loading unit details...</div>';
    modal.show();

    try {
      const data = await apiRequest(`/units/${unitId}`);
      const u = data.unit;
      const requests = data.maintenance_requests || [];
      const payments = data.rent_payments || [];

      body.innerHTML = `
        <div class="row g-3 mb-4">
          <div class="col-sm-6">
            <div class="small text-muted">Unit Number</div>
            <div class="fw-semibold">${escapeHtml(u.unit_number)}</div>
          </div>
          <div class="col-sm-6">
            <div class="small text-muted">Status</div>
            <div>${u.is_archived ? '<span class="badge text-bg-secondary">Archived</span>' : '<span class="badge text-bg-success">Active</span>'}</div>
          </div>
          <div class="col-sm-6">
            <div class="small text-muted">Tenant</div>
            <div>${escapeHtml(u.tenant_name)}</div>
          </div>
          <div class="col-sm-6">
            <div class="small text-muted">Monthly Rent</div>
            <div class="fw-semibold">${formatCurrency(u.monthly_rent)}</div>
          </div>
          <div class="col-12">
            <div class="small text-muted">Address</div>
            <div>${escapeHtml(u.address)}</div>
          </div>
        </div>

        <h6 class="fw-semibold mb-2">Maintenance Requests (${requests.length})</h6>
        ${
          requests.length === 0
            ? '<p class="text-muted small mb-4">No maintenance requests logged for this unit yet.</p>'
            : `<ul class="list-group mb-4">
                ${requests
                  .map(
                    (r) => `
                  <li class="list-group-item d-flex justify-content-between align-items-start">
                    <div>
                      <div>${escapeHtml(r.description)}</div>
                      <small class="text-muted">Priority: ${escapeHtml(r.priority)}</small>
                    </div>
                    <span class="badge text-bg-info">${escapeHtml(r.status)}</span>
                  </li>`
                  )
                  .join("")}
              </ul>`
        }

        <h6 class="fw-semibold mb-2">Rent Payments (${payments.length})</h6>
        ${
          payments.length === 0
            ? '<p class="text-muted small mb-0">No rent payments recorded for this unit yet.</p>'
            : `<ul class="list-group">
                ${payments
                  .map(
                    (p) => `
                  <li class="list-group-item d-flex justify-content-between align-items-center">
                    <span>${escapeHtml(p.billing_month)} — Paid ${formatCurrency(p.amount_paid)}</span>
                    <span class="badge text-bg-secondary">${escapeHtml(p.classification)}</span>
                  </li>`
                  )
                  .join("")}
              </ul>`
        }
      `;
    } catch (err) {
      body.innerHTML = `<div class="alert alert-danger mb-0">${escapeHtml(err.message)}</div>`;
    }
  },
};
