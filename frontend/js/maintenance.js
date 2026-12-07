/**
 * Maintenance Requests, Lifecycle, Contractor Assignments, Immutable History,
 * and Manager Contractors Directory UI.
 */

const MaintenanceUI = {
  user: null,
  requests: [],
  activeRequest: null,
  contractors: [],
  filters: {
    search: "",
    unit_id: "",
    status: "",
    priority: "",
    contractor_id: "",
    sort_by: "created_at",
    sort_dir: "desc",
    page: 1,
    per_page: 8,
  },

  init(user) {
    this.user = user;

    const searchInput = document.getElementById("maintSearchInput");
    let searchTimer = null;
    if (searchInput) {
      searchInput.addEventListener("input", () => {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(() => {
          this.filters.search = searchInput.value.trim();
          this.filters.page = 1;
          this.loadRequests();
        }, 250);
      });
    }

    const bindSelect = (id, key) => {
      const el = document.getElementById(id);
      if (el) {
        el.addEventListener("change", () => {
          this.filters[key] = el.value;
          this.filters.page = 1;
          this.loadRequests();
        });
      }
    };
    bindSelect("maintFilterUnit", "unit_id");
    bindSelect("maintFilterStatus", "status");
    bindSelect("maintFilterPriority", "priority");
    bindSelect("maintFilterContractor", "contractor_id");
    bindSelect("maintSortBy", "sort_by");
    bindSelect("maintSortDir", "sort_dir");

    const resetBtn = document.getElementById("maintResetFiltersBtn");
    if (resetBtn) {
      resetBtn.addEventListener("click", () => {
        this.filters = {
          search: "",
          unit_id: "",
          status: "",
          priority: "",
          contractor_id: "",
          sort_by: "created_at",
          sort_dir: "desc",
          page: 1,
          per_page: 8,
        };
        if (searchInput) searchInput.value = "";
        ["maintFilterUnit", "maintFilterStatus", "maintFilterPriority", "maintFilterContractor"].forEach(
          (id) => {
            const el = document.getElementById(id);
            if (el) el.value = "";
          }
        );
        document.getElementById("maintSortBy").value = "created_at";
        document.getElementById("maintSortDir").value = "desc";
        this.loadRequests();
      });
    }

    const prevBtn = document.getElementById("maintPrevPageBtn");
    const nextBtn = document.getElementById("maintNextPageBtn");
    if (prevBtn) {
      prevBtn.addEventListener("click", () => {
        if (this.filters.page > 1) {
          this.filters.page -= 1;
          this.loadRequests();
        }
      });
    }
    if (nextBtn) {
      nextBtn.addEventListener("click", () => {
        this.filters.page += 1;
        this.loadRequests();
      });
    }

    const contractorWrap = document.getElementById("maintFilterContractorWrap");
    if (contractorWrap && user.role !== "manager") {
      contractorWrap.remove();
    }

    const newReqBtn = document.getElementById("newMaintenanceBtn");
    if (newReqBtn) {
      newReqBtn.addEventListener("click", () => this.openCreateModal());
    }

    const createForm = document.getElementById("createMaintenanceForm");
    if (createForm) {
      createForm.addEventListener("submit", (e) => this.submitCreateRequest(e));
    }

    const editForm = document.getElementById("editMaintenanceForm");
    if (editForm) {
      editForm.addEventListener("submit", (e) => this.submitEditRequest(e));
    }

    const assignBtn = document.getElementById("assignContractorBtn");
    if (assignBtn) {
      assignBtn.addEventListener("click", () => this.assignSelectedContractor());
    }

    const noteForm = document.getElementById("addMaintenanceNoteForm");
    if (noteForm) {
      noteForm.addEventListener("submit", (e) => this.submitNote(e));
    }

    const addContractorBtn = document.getElementById("addContractorBtn");
    if (addContractorBtn) {
      addContractorBtn.addEventListener("click", () => {
        const err = document.getElementById("contractorFormError");
        err.classList.add("d-none");
        document.getElementById("contractorForm").reset();
        bootstrap.Modal.getOrCreateInstance(
          document.getElementById("contractorModal")
        ).show();
      });
    }

    const contractorForm = document.getElementById("contractorForm");
    if (contractorForm) {
      contractorForm.addEventListener("submit", (e) => this.createContractor(e));
    }
  },

  priorityBadge(priority) {
    const map = {
      low: "text-bg-secondary",
      medium: "text-bg-primary",
      high: "text-bg-warning",
      urgent: "text-bg-danger",
    };
    return `<span class="badge ${map[priority] || "text-bg-secondary"} text-capitalize">${escapeHtml(
      priority
    )}</span>`;
  },

  statusBadge(status) {
    const map = {
      Reported: "text-bg-secondary",
      Triaged: "text-bg-info",
      Scheduled: "text-bg-primary",
      Resolved: "text-bg-success",
    };
    return `<span class="badge ${map[status] || "text-bg-secondary"}">${escapeHtml(
      status
    )}</span>`;
  },

  async loadFilterOptions() {
    try {
      const unitRes = await apiRequest("/maintenance/unit-options?include_archived=true");
      const unitSel = document.getElementById("maintFilterUnit");
      if (unitSel) {
        const current = unitSel.value;
        unitSel.innerHTML =
          '<option value="">All Units</option>' +
          (unitRes.units || [])
            .map(
              (u) =>
                `<option value="${u.id}">${escapeHtml(u.unit_number)}${
                  u.is_archived ? " (Archived)" : ""
                }</option>`
            )
            .join("");
        unitSel.value = current;
      }

      if (this.user && this.user.role === "manager") {
        const cRes = await apiRequest("/auth/contractors");
        this.contractors = cRes.contractors || [];
        const cSel = document.getElementById("maintFilterContractor");
        if (cSel) {
          const current = cSel.value;
          cSel.innerHTML =
            '<option value="">All Contractors</option>' +
            this.contractors
              .map((c) => `<option value="${c.id}">${escapeHtml(c.name)}</option>`)
              .join("");
          cSel.value = current;
        }
      }
    } catch {
      // Non-fatal; table load still reports errors if backend is unreachable.
    }
  },

  async loadRequests() {
    const tbody = document.getElementById("maintenanceTableBody");
    const loading = document.getElementById("maintenanceLoading");
    const empty = document.getElementById("maintenanceEmpty");
    const errBox = document.getElementById("maintenanceError");
    const countLabel = document.getElementById("maintMatchCount");
    const pageInfo = document.getElementById("maintPageInfo");
    const prevBtn = document.getElementById("maintPrevPageBtn");
    const nextBtn = document.getElementById("maintNextPageBtn");

    errBox.classList.add("d-none");
    empty.classList.add("d-none");
    tbody.innerHTML = "";
    loading.classList.remove("d-none");

    try {
      const params = new URLSearchParams({
        sort_by: this.filters.sort_by,
        sort_dir: this.filters.sort_dir,
        page: String(this.filters.page),
        per_page: String(this.filters.per_page),
      });
      if (this.filters.search) params.set("search", this.filters.search);
      if (this.filters.unit_id) params.set("unit_id", this.filters.unit_id);
      if (this.filters.status) params.set("status", this.filters.status);
      if (this.filters.priority) params.set("priority", this.filters.priority);
      if (this.filters.contractor_id) params.set("contractor_id", this.filters.contractor_id);

      const data = await apiRequest(`/maintenance?${params.toString()}`);
      this.requests = data.requests || [];
      const total = data.total ?? this.requests.length;
      const page = data.page ?? 1;
      const totalPages = data.total_pages ?? 1;

      if (countLabel) {
        countLabel.textContent = `${total} matching request${total === 1 ? "" : "s"}`;
      }
      if (pageInfo) {
        pageInfo.textContent = `Page ${page} of ${totalPages}`;
      }
      if (prevBtn) prevBtn.disabled = page <= 1;
      if (nextBtn) nextBtn.disabled = page >= totalPages;

      if (this.requests.length === 0) {
        empty.classList.remove("d-none");
        return;
      }

      tbody.innerHTML = this.requests
        .map((req) => {
          const contractorsHtml =
            req.assigned_contractors && req.assigned_contractors.length > 0
              ? req.assigned_contractors
                  .map(
                    (c) =>
                      `<span class="badge text-bg-light border text-dark me-1">${escapeHtml(
                        c.name
                      )}</span>`
                  )
                  .join("")
              : '<span class="text-muted small">Unassigned</span>';

          const createdDate = req.created_at ? req.created_at.slice(0, 10) : "-";

          return `
            <tr>
              <td class="text-muted small">#${req.id}</td>
              <td class="fw-semibold">${escapeHtml(req.unit_number)}</td>
              <td>${escapeHtml(req.description)}</td>
              <td>${this.priorityBadge(req.priority)}</td>
              <td>${this.statusBadge(req.status)}</td>
              <td>${contractorsHtml}</td>
              <td class="small text-muted text-nowrap">${escapeHtml(createdDate)}</td>
              <td class="text-end">
                <button class="btn btn-sm btn-outline-primary" data-open-req="${req.id}">Open</button>
              </td>
            </tr>
          `;
        })
        .join("");

      tbody.querySelectorAll("button[data-open-req]").forEach((btn) => {
        btn.addEventListener("click", () =>
          this.openDetailModal(Number(btn.getAttribute("data-open-req")))
        );
      });
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    } finally {
      loading.classList.add("d-none");
    }
  },

  async openCreateModal() {
    const modalEl = document.getElementById("createMaintenanceModal");
    const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
    const errBox = document.getElementById("createMaintenanceError");
    const select = document.getElementById("createReqUnitSelect");
    const contractorWrap = document.getElementById("createReqContractorsWrap");
    const contractorSelect = document.getElementById("createReqContractorsSelect");

    errBox.classList.add("d-none");
    document.getElementById("createMaintenanceForm").reset();

    try {
      const unitRes = await apiRequest("/maintenance/unit-options");
      const units = unitRes.units || [];
      select.innerHTML =
        units.length === 0
          ? '<option value="">No active units available</option>'
          : units
              .map(
                (u) =>
                  `<option value="${u.id}">${escapeHtml(u.unit_number)} — ${escapeHtml(
                    u.address
                  )}</option>`
              )
              .join("");

      if (this.user.role === "manager") {
        contractorWrap.classList.remove("d-none");
        const cRes = await apiRequest("/auth/contractors");
        this.contractors = cRes.contractors || [];
        contractorSelect.innerHTML = this.contractors
          .map(
            (c) =>
              `<option value="${c.id}">${escapeHtml(c.name)} (${escapeHtml(c.email)})</option>`
          )
          .join("");
      } else {
        contractorWrap.classList.add("d-none");
      }
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    }

    modal.show();
  },

  async submitCreateRequest(e) {
    e.preventDefault();
    const errBox = document.getElementById("createMaintenanceError");
    const btn = document.getElementById("submitCreateMaintenanceBtn");
    errBox.classList.add("d-none");

    const unitId = document.getElementById("createReqUnitSelect").value;
    if (!unitId) {
      errBox.textContent = "Please select an active unit first.";
      errBox.classList.remove("d-none");
      return;
    }

    const payload = {
      unit_id: Number(unitId),
      description: document.getElementById("createReqDesc").value.trim(),
      priority: document.getElementById("createReqPriority").value,
      note: document.getElementById("createReqNote").value.trim(),
    };

    if (this.user.role === "manager") {
      const sel = document.getElementById("createReqContractorsSelect");
      const selectedIds = Array.from(sel.selectedOptions).map((o) => Number(o.value));
      if (selectedIds.length > 0) {
        payload.contractor_ids = selectedIds;
      }
    }

    btn.disabled = true;
    try {
      await apiRequest("/maintenance", { method: "POST", body: payload });
      bootstrap.Modal.getInstance(document.getElementById("createMaintenanceModal")).hide();
      await this.loadRequests();
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    } finally {
      btn.disabled = false;
    }
  },

  async openDetailModal(reqId) {
    const modalEl = document.getElementById("maintenanceDetailModal");
    const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
    const errBox = document.getElementById("detailMaintenanceError");
    errBox.classList.add("d-none");
    modal.show();

    await this.refreshDetailModal(reqId);
  },

  async refreshDetailModal(reqId) {
    const errBox = document.getElementById("detailMaintenanceError");
    try {
      const calls = [apiRequest(`/maintenance/${reqId}`)];
      if (this.user.role === "manager") {
        calls.push(apiRequest("/auth/contractors"));
      }
      const [detailData, contractorData] = await Promise.all(calls);
      if (contractorData) {
        this.contractors = contractorData.contractors || [];
      }

      const req = detailData.request;
      const history = detailData.history || [];
      this.activeRequest = req;

      document.getElementById("detailReqHeader").innerHTML = `
        Request #${req.id} — ${escapeHtml(req.unit_number)}
        <span class="ms-2">${this.statusBadge(req.status)}</span>
        <span class="ms-1">${this.priorityBadge(req.priority)}</span>
      `;
      document.getElementById("detailReqMeta").textContent = `${req.unit_address} • Created by ${
        req.created_by_name
      } on ${req.created_at ? req.created_at.slice(0, 10) : "-"}`;

      document.getElementById("editReqDesc").value = req.description;
      document.getElementById("editReqPriority").value = req.priority;

      this.renderTransitionButtons(req);
      this.renderAssignedContractors(req);
      this.renderHistory(history);
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    }
  },

  renderTransitionButtons(req) {
    const container = document.getElementById("statusTransitionButtons");
    const transitions = {
      Reported: [{ target: "Triaged", label: "Move to Triaged", cls: "btn-info text-white" }],
      Triaged: [{ target: "Scheduled", label: "Move to Scheduled", cls: "btn-primary" }],
      Scheduled: [{ target: "Resolved", label: "Mark Resolved", cls: "btn-success" }],
      Resolved: [{ target: "Triaged", label: "Reopen to Triaged", cls: "btn-warning" }],
    };
    const nextList = transitions[req.status] || [];
    container.innerHTML = nextList
      .map(
        (t) =>
          `<button type="button" class="btn btn-sm ${t.cls}" data-next-status="${t.target}">${escapeHtml(
            t.label
          )}</button>`
      )
      .join("");

    container.querySelectorAll("button[data-next-status]").forEach((btn) => {
      btn.addEventListener("click", () =>
        this.transitionStatus(req.id, btn.getAttribute("data-next-status"))
      );
    });
  },

  async transitionStatus(reqId, targetStatus) {
    const errBox = document.getElementById("detailMaintenanceError");
    errBox.classList.add("d-none");
    const note = document.getElementById("statusTransitionNote").value.trim();

    try {
      await apiRequest(`/maintenance/${reqId}/status`, {
        method: "PATCH",
        body: { status: targetStatus, note },
      });
      document.getElementById("statusTransitionNote").value = "";
      await this.refreshDetailModal(reqId);
      await this.loadRequests();
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    }
  },

  async submitEditRequest(e) {
    e.preventDefault();
    if (!this.activeRequest) return;
    const errBox = document.getElementById("detailMaintenanceError");
    errBox.classList.add("d-none");

    try {
      await apiRequest(`/maintenance/${this.activeRequest.id}`, {
        method: "PATCH",
        body: {
          description: document.getElementById("editReqDesc").value.trim(),
          priority: document.getElementById("editReqPriority").value,
        },
      });
      await this.refreshDetailModal(this.activeRequest.id);
      await this.loadRequests();
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    }
  },

  renderAssignedContractors(req) {
    const listEl = document.getElementById("assignedContractorsList");
    const managerControls = document.getElementById("managerAssignmentControls");
    const selectEl = document.getElementById("assignContractorSelect");
    const assigned = req.assigned_contractors || [];

    if (assigned.length === 0) {
      listEl.innerHTML = '<span class="text-muted small">No contractors assigned yet.</span>';
    } else {
      listEl.innerHTML = assigned
        .map((c) => {
          const removeBtn =
            this.user.role === "manager"
              ? `<button type="button" class="btn-close btn-close-sm ms-2" aria-label="Unassign" data-unassign="${c.id}" style="font-size: 0.6rem;"></button>`
              : "";
          return `<span class="badge text-bg-light border text-dark d-inline-flex align-items-center py-2 px-2 me-2 mb-1">${escapeHtml(
            c.name
          )}${removeBtn}</span>`;
        })
        .join("");

      listEl.querySelectorAll("button[data-unassign]").forEach((btn) => {
        btn.addEventListener("click", () =>
          this.unassignContractor(req.id, Number(btn.getAttribute("data-unassign")))
        );
      });
    }

    if (this.user.role === "manager") {
      managerControls.classList.remove("d-none");
      const assignedIds = new Set(assigned.map((a) => a.id));
      const available = this.contractors.filter((c) => !assignedIds.has(c.id));
      selectEl.innerHTML =
        available.length === 0
          ? '<option value="">All active contractors assigned</option>'
          : available
              .map(
                (c) =>
                  `<option value="${c.id}">${escapeHtml(c.name)} (${escapeHtml(c.email)})</option>`
              )
              .join("");
      document.getElementById("assignContractorBtn").disabled = available.length === 0;
    } else {
      managerControls.classList.add("d-none");
    }
  },

  async assignSelectedContractor() {
    if (!this.activeRequest) return;
    const errBox = document.getElementById("detailMaintenanceError");
    errBox.classList.add("d-none");
    const cid = document.getElementById("assignContractorSelect").value;
    if (!cid) return;

    try {
      await apiRequest(`/maintenance/${this.activeRequest.id}/contractors`, {
        method: "POST",
        body: { contractor_id: Number(cid) },
      });
      await this.refreshDetailModal(this.activeRequest.id);
      await this.loadRequests();
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    }
  },

  async unassignContractor(reqId, contractorId) {
    const errBox = document.getElementById("detailMaintenanceError");
    errBox.classList.add("d-none");
    try {
      await apiRequest(`/maintenance/${reqId}/contractors/${contractorId}`, {
        method: "DELETE",
      });
      await this.refreshDetailModal(reqId);
      await this.loadRequests();
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    }
  },

  renderHistory(history) {
    const timeline = document.getElementById("maintenanceTimeline");
    if (!history || history.length === 0) {
      timeline.innerHTML = '<div class="text-muted small">No history recorded yet.</div>';
      return;
    }

    timeline.innerHTML = history
      .map((item) => {
        const ts = item.created_at ? item.created_at.replace("T", " ").slice(0, 19) : "";
        let headline = escapeHtml(item.event_type.replace("_", " "));
        if (item.event_type === "status_changed") {
          headline = `Status changed: ${escapeHtml(item.previous_status)} → ${escapeHtml(
            item.new_status
          )}`;
        } else if (item.event_type === "created") {
          headline = "Request created (Reported)";
        } else if (item.event_type === "contractor_assigned") {
          headline = `Contractor assigned: ${escapeHtml(item.target_user_name || "")}`;
        } else if (item.event_type === "contractor_unassigned") {
          headline = `Contractor unassigned: ${escapeHtml(item.target_user_name || "")}`;
        } else if (item.event_type === "edited") {
          headline = "Request updated";
        } else if (item.event_type === "note") {
          headline = "Note added";
        }

        return `
          <div class="border-start border-2 border-primary ps-3 pb-3">
            <div class="d-flex justify-content-between align-items-center">
              <span class="fw-semibold small">${headline}</span>
              <span class="text-muted" style="font-size: 0.75rem;">${escapeHtml(ts)}</span>
            </div>
            <div class="small text-muted">By ${escapeHtml(item.actor_name)} (${escapeHtml(
          item.actor_role
        )})</div>
            ${
              item.note
                ? `<div class="small mt-1 bg-light rounded p-2">${escapeHtml(item.note)}</div>`
                : ""
            }
          </div>
        `;
      })
      .join("");
  },

  async submitNote(e) {
    e.preventDefault();
    if (!this.activeRequest) return;
    const errBox = document.getElementById("detailMaintenanceError");
    errBox.classList.add("d-none");
    const input = document.getElementById("maintenanceNoteInput");
    const note = input.value.trim();
    if (!note) return;

    try {
      await apiRequest(`/maintenance/${this.activeRequest.id}/notes`, {
        method: "POST",
        body: { note },
      });
      input.value = "";
      await this.refreshDetailModal(this.activeRequest.id);
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    }
  },

  async loadContractorsView() {
    const tbody = document.getElementById("contractorsTableBody");
    const errBox = document.getElementById("contractorsError");
    errBox.classList.add("d-none");
    tbody.innerHTML = "";

    try {
      const data = await apiRequest("/auth/contractors");
      this.contractors = data.contractors || [];
      if (this.contractors.length === 0) {
        tbody.innerHTML =
          '<tr><td colspan="4" class="text-center text-muted py-4">No contractors yet. Add a contractor account to assign repairs.</td></tr>';
        return;
      }
      tbody.innerHTML = this.contractors
        .map(
          (c) => `
        <tr>
          <td class="fw-semibold">${escapeHtml(c.name)}</td>
          <td>${escapeHtml(c.email)}</td>
          <td><span class="badge text-bg-success">Active</span></td>
          <td class="small text-muted">Contractor</td>
        </tr>`
        )
        .join("");
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    }
  },

  async createContractor(e) {
    e.preventDefault();
    const errBox = document.getElementById("contractorFormError");
    const btn = document.getElementById("saveContractorBtn");
    errBox.classList.add("d-none");
    btn.disabled = true;

    try {
      const role = document.getElementById("contractorRoleField").value || "contractor";
      await apiRequest("/auth/register", {
        method: "POST",
        body: {
          name: document.getElementById("contractorNameField").value.trim(),
          email: document.getElementById("contractorEmailField").value.trim(),
          password: document.getElementById("contractorPasswordField").value,
          role,
        },
      });
      bootstrap.Modal.getInstance(document.getElementById("contractorModal")).hide();
      await this.loadContractorsView();
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    } finally {
      btn.disabled = false;
    }
  },
};
