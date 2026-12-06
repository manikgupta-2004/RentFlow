/**
 * Rent Management, Bulk Payments, and CSV Export UI module (Manager-only).
 */

const RentUI = {
  currentMonth: new Date().toISOString().slice(0, 7),
  rollRows: [],

  init() {
    const monthPicker = document.getElementById("rentMonthPicker");
    if (monthPicker) {
      monthPicker.value = this.currentMonth;
      monthPicker.addEventListener("change", () => {
        if (monthPicker.value) {
          this.currentMonth = monthPicker.value;
          this.loadRentView();
        }
      });
    }

    const bulkMonth = document.getElementById("bulkMonthPicker");
    if (bulkMonth) {
      bulkMonth.value = this.currentMonth;
    }

    const bulkDate = document.getElementById("bulkPaymentDate");
    if (bulkDate) {
      bulkDate.value = new Date().toISOString().slice(0, 10);
    }

    const exportBtn = document.getElementById("exportCsvBtn");
    if (exportBtn) {
      exportBtn.addEventListener("click", () => this.downloadCsv(this.currentMonth));
    }

    const reportExportBtn = document.getElementById("reportsExportCsvBtn");
    const reportMonth = document.getElementById("reportsMonthPicker");
    if (reportMonth) reportMonth.value = this.currentMonth;
    if (reportExportBtn) {
      reportExportBtn.addEventListener("click", () => {
        const m = (reportMonth && reportMonth.value) || this.currentMonth;
        this.downloadCsv(m);
      });
    }

    const recordBtn = document.getElementById("openRecordPaymentBtn");
    if (recordBtn) {
      recordBtn.addEventListener("click", () => this.openPaymentModal());
    }

    const paymentForm = document.getElementById("rentPaymentForm");
    if (paymentForm) {
      paymentForm.addEventListener("submit", (e) => this.submitSinglePayment(e));
    }

    const bulkForm = document.getElementById("bulkRentForm");
    if (bulkForm) {
      bulkForm.addEventListener("submit", (e) => this.submitBulkPayments(e));
    }

    const csvFileInput = document.getElementById("bulkCsvFile");
    if (csvFileInput) {
      csvFileInput.addEventListener("change", (e) => this.handleCsvFileUpload(e));
    }
  },

  statusBadge(status) {
    const map = {
      matched: "text-bg-success",
      underpaid: "text-bg-warning",
      overpaid: "text-bg-info",
      overdue: "text-bg-danger",
      unpaid: "text-bg-secondary",
      unmatched: "text-bg-dark",
      duplicate: "text-bg-warning",
      invalid: "text-bg-danger",
    };
    const cls = map[status] || "text-bg-secondary";
    return `<span class="badge ${cls} text-capitalize">${escapeHtml(status)}</span>`;
  },

  async loadRentView() {
    const rollBody = document.getElementById("rentRollBody");
    const paymentsBody = document.getElementById("rentPaymentsBody");
    const errBox = document.getElementById("rentError");
    const loading = document.getElementById("rentLoading");

    errBox.classList.add("d-none");
    loading.classList.remove("d-none");
    rollBody.innerHTML = "";
    paymentsBody.innerHTML = "";

    try {
      const [rollData, payData] = await Promise.all([
        apiRequest(`/rent/roll?month=${encodeURIComponent(this.currentMonth)}`),
        apiRequest(`/rent/payments?month=${encodeURIComponent(this.currentMonth)}`),
      ]);

      this.rollRows = rollData.rent_roll || [];
      const summary = rollData.summary || {};

      document.getElementById("kpiRentExpected").textContent = formatCurrency(
        summary.total_expected || 0
      );
      document.getElementById("kpiRentCollected").textContent = formatCurrency(
        summary.total_collected || 0
      );
      document.getElementById("kpiRentMatched").textContent = String(
        summary.matched || 0
      );
      document.getElementById("kpiRentIssues").textContent = `${
        (summary.underpaid || 0) + (summary.overdue || 0)
      } (${summary.overdue || 0} overdue)`;

      if (this.rollRows.length === 0) {
        rollBody.innerHTML =
          '<tr><td colspan="7" class="text-center text-muted py-4">No active units found. Add units first.</td></tr>';
      } else {
        rollBody.innerHTML = this.rollRows
          .map(
            (r) => `
          <tr>
            <td class="fw-semibold">${escapeHtml(r.unit_number)}</td>
            <td>${escapeHtml(r.tenant_name)}</td>
            <td>${formatCurrency(r.monthly_rent)}</td>
            <td>${r.amount_paid != null ? formatCurrency(r.amount_paid) : "-"}</td>
            <td>${this.statusBadge(r.status)}</td>
            <td>${r.payment_date ? escapeHtml(r.payment_date) : "-"}</td>
            <td class="text-end">
              ${
                r.payment_id == null
                  ? `<button class="btn btn-sm btn-outline-primary" data-record-unit="${r.unit_id}">Record</button>`
                  : '<span class="small text-muted">Recorded</span>'
              }
            </td>
          </tr>`
          )
          .join("");

        rollBody.querySelectorAll("button[data-record-unit]").forEach((btn) => {
          btn.addEventListener("click", () => {
            this.openPaymentModal(Number(btn.getAttribute("data-record-unit")));
          });
        });
      }

      const payments = payData.payments || [];
      if (payments.length === 0) {
        paymentsBody.innerHTML =
          '<tr><td colspan="6" class="text-center text-muted py-3">No payments recorded for this month yet.</td></tr>';
      } else {
        paymentsBody.innerHTML = payments
          .map(
            (p) => `
          <tr>
            <td class="fw-semibold">${escapeHtml(p.unit_number)}</td>
            <td>${formatCurrency(p.expected_rent)}</td>
            <td>${formatCurrency(p.amount_paid)}</td>
            <td>${this.statusBadge(p.classification)}</td>
            <td>${escapeHtml(p.payment_date || "")}</td>
            <td class="small text-muted">${escapeHtml(p.notes || "-")}</td>
          </tr>`
          )
          .join("");
      }
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    } finally {
      loading.classList.add("d-none");
    }
  },

  async openPaymentModal(preselectUnitId = null) {
    const modalEl = document.getElementById("rentPaymentModal");
    const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
    const errBox = document.getElementById("rentFormError");
    const select = document.getElementById("rentUnitSelect");
    errBox.classList.add("d-none");

    document.getElementById("rentFormMonth").value = this.currentMonth;
    document.getElementById("rentFormDate").value = new Date().toISOString().slice(0, 10);
    document.getElementById("rentFormNotes").value = "";

    let units = this.rollRows;
    if (!units || units.length === 0) {
      const res = await apiRequest("/units");
      units = (res.units || []).map((u) => ({
        unit_id: u.id,
        unit_number: u.unit_number,
        tenant_name: u.tenant_name,
        monthly_rent: u.monthly_rent,
      }));
    }

    select.innerHTML = units
      .map(
        (u) =>
          `<option value="${u.unit_id}" data-rent="${u.monthly_rent}">${escapeHtml(
            u.unit_number
          )} — ${escapeHtml(u.tenant_name)} (${formatCurrency(u.monthly_rent)})</option>`
      )
      .join("");

    if (preselectUnitId) {
      select.value = String(preselectUnitId);
    }

    const syncAmount = () => {
      const opt = select.options[select.selectedIndex];
      if (opt) {
        document.getElementById("rentFormAmount").value = opt.getAttribute("data-rent") || "";
      }
    };
    select.onchange = syncAmount;
    syncAmount();

    modal.show();
  },

  async submitSinglePayment(e) {
    e.preventDefault();
    const errBox = document.getElementById("rentFormError");
    const submitBtn = document.getElementById("saveRentPaymentBtn");
    errBox.classList.add("d-none");
    submitBtn.disabled = true;

    const payload = {
      unit_id: Number(document.getElementById("rentUnitSelect").value),
      billing_month: document.getElementById("rentFormMonth").value,
      amount_paid: document.getElementById("rentFormAmount").value,
      payment_date: document.getElementById("rentFormDate").value,
      notes: document.getElementById("rentFormNotes").value.trim(),
    };

    try {
      await apiRequest("/rent/payments", { method: "POST", body: payload });
      bootstrap.Modal.getInstance(document.getElementById("rentPaymentModal")).hide();
      this.currentMonth = payload.billing_month;
      const picker = document.getElementById("rentMonthPicker");
      if (picker) picker.value = this.currentMonth;
      await this.loadRentView();
      await this.refreshAlertBadge();
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    } finally {
      submitBtn.disabled = false;
    }
  },

  parseBulkLines(text) {
    const lines = text
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter((l) => l.length > 0);

    return lines
      .filter((line, idx) => {
        if (idx === 0 && /unit/i.test(line) && /amount/i.test(line)) {
          return false; // Skip optional CSV header
        }
        return true;
      })
      .map((line) => {
        const parts = line.split(",").map((p) => p.trim());
        return {
          unit_identifier: parts[0] || "",
          amount: parts[1] !== undefined ? parts[1] : "",
          notes: parts.slice(2).join(", "),
        };
      });
  },

  handleCsvFileUpload(e) {
    const file = e.target.files && e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      document.getElementById("bulkRowsInput").value = String(reader.result || "");
    };
    reader.readAsText(file);
  },

  async submitBulkPayments(e) {
    e.preventDefault();
    const errBox = document.getElementById("bulkError");
    const resultsCard = document.getElementById("bulkResultsCard");
    const submitBtn = document.getElementById("submitBulkBtn");

    errBox.classList.add("d-none");
    resultsCard.classList.add("d-none");

    const rawText = document.getElementById("bulkRowsInput").value;
    const rows = this.parseBulkLines(rawText);
    if (rows.length === 0) {
      errBox.textContent = "Enter at least one unit payment row (e.g. Apt 101, 1500).";
      errBox.classList.remove("d-none");
      return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = "Processing...";

    try {
      const data = await apiRequest("/rent/bulk", {
        method: "POST",
        body: {
          billing_month: document.getElementById("bulkMonthPicker").value,
          payment_date: document.getElementById("bulkPaymentDate").value,
          rows,
        },
      });

      const s = data.summary || {};
      document.getElementById("bulkSummaryBadges").innerHTML = `
        <span class="badge text-bg-primary">Recorded: ${s.recorded_count || 0} / ${s.total_rows || 0}</span>
        <span class="badge text-bg-success">Matched: ${s.matched || 0}</span>
        <span class="badge text-bg-warning">Underpaid: ${s.underpaid || 0}</span>
        <span class="badge text-bg-info">Overpaid: ${s.overpaid || 0}</span>
        <span class="badge text-bg-dark">Unmatched: ${s.unmatched || 0}</span>
        <span class="badge text-bg-secondary">Duplicate: ${s.duplicate || 0}</span>
        <span class="badge text-bg-danger">Invalid: ${s.invalid || 0}</span>
      `;

      document.getElementById("bulkResultsBody").innerHTML = (data.results || [])
        .map(
          (r) => `
        <tr>
          <td>${r.row_number}</td>
          <td class="fw-semibold">${escapeHtml(r.unit_identifier || "-")}</td>
          <td>${r.expected_rent != null ? formatCurrency(r.expected_rent) : "-"}</td>
          <td>${r.amount_paid != null ? formatCurrency(r.amount_paid) : "-"}</td>
          <td>${this.statusBadge(r.status)}</td>
          <td class="small text-muted">${r.recorded ? "Saved" : escapeHtml(r.reason || "Skipped")}</td>
        </tr>`
        )
        .join("");

      resultsCard.classList.remove("d-none");
      await this.refreshAlertBadge();
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Process Bulk Payments";
    }
  },

  async downloadCsv(month) {
    try {
      const csvText = await apiRequest(
        `/rent/export-csv?month=${encodeURIComponent(month)}`
      );
      const blob = new Blob([csvText], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `rent-roll-${month}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      const errBox = document.getElementById("rentError");
      if (errBox) {
        errBox.textContent = err.message;
        errBox.classList.remove("d-none");
      }
    }
  },

  updateAlertBadge(count) {
    const badge = document.getElementById("navAlertBadge");
    if (!badge) return;
    if (count > 0) {
      badge.textContent = String(count);
      badge.classList.remove("d-none");
    } else {
      badge.textContent = "0";
      badge.classList.add("d-none");
    }
  },

  async refreshAlertBadge() {
    try {
      const data = await apiRequest("/rent/alerts");
      this.updateAlertBadge(data.count || 0);
      return data;
    } catch {
      return null;
    }
  },

  async loadAlertsView() {
    const tbody = document.getElementById("rentAlertsBody");
    const errBox = document.getElementById("rentAlertsError");
    const empty = document.getElementById("rentAlertsEmpty");
    const info = document.getElementById("rentAlertsInfo");

    errBox.classList.add("d-none");
    empty.classList.add("d-none");
    tbody.innerHTML = "";

    try {
      const data = await apiRequest("/rent/alerts");
      this.updateAlertBadge(data.count || 0);

      if (!data.past_grace_period) {
        info.textContent = `${data.billing_month} is still within the ${data.grace_period_days}-day grace period. Alerts trigger after the grace period passes.`;
      } else {
        info.textContent = `Showing unmatched rent alerts for ${data.billing_month} (past ${data.grace_period_days}-day grace period). Dismissed alerts reappear in later months if rent remains unmatched.`;
      }

      const alerts = data.alerts || [];
      if (alerts.length === 0) {
        empty.classList.remove("d-none");
        return;
      }

      tbody.innerHTML = alerts
        .map(
          (a) => `
        <tr>
          <td class="fw-semibold">${escapeHtml(a.unit_number)}</td>
          <td>${escapeHtml(a.tenant_name)}</td>
          <td>${formatCurrency(a.monthly_rent)}</td>
          <td>${formatCurrency(a.amount_paid)}</td>
          <td class="text-danger fw-semibold">${formatCurrency(a.shortfall)}</td>
          <td>${this.statusBadge(a.status)}</td>
          <td class="text-end">
            <button class="btn btn-sm btn-outline-secondary" data-dismiss-unit="${a.unit_id}" data-dismiss-month="${escapeHtml(a.billing_month)}">Dismiss</button>
          </td>
        </tr>`
        )
        .join("");

      tbody.querySelectorAll("button[data-dismiss-unit]").forEach((btn) => {
        btn.addEventListener("click", () =>
          this.dismissAlert(
            Number(btn.getAttribute("data-dismiss-unit")),
            btn.getAttribute("data-dismiss-month")
          )
        );
      });
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    }
  },

  async dismissAlert(unitId, billingMonth) {
    const errBox = document.getElementById("rentAlertsError");
    errBox.classList.add("d-none");
    try {
      const data = await apiRequest("/rent/alerts/dismiss", {
        method: "POST",
        body: { unit_id: unitId, billing_month: billingMonth },
      });
      this.updateAlertBadge(data.count || 0);
      await this.loadAlertsView();
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    }
  },
};
