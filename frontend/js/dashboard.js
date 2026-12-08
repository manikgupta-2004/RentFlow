/**
 * Role-aware Dashboard KPIs and Chart.js visualizations.
 */

const DashboardUI = {
  charts: {},

  destroyCharts() {
    Object.values(this.charts).forEach((chart) => {
      if (chart && typeof chart.destroy === "function") {
        chart.destroy();
      }
    });
    this.charts = {};
  },

  async loadDashboard(user) {
    const errBox = document.getElementById("dashboardError");
    const loading = document.getElementById("dashboardLoading");
    const content = document.getElementById("dashboardContent");

    errBox.classList.add("d-none");
    loading.classList.remove("d-none");
    content.classList.add("d-none");

    try {
      const data = await apiRequest("/dashboard/summary");
      const kpis = data.kpis || {};
      const chartsData = data.charts || {};

      if (user.role === "manager") {
        document.getElementById("kpiOpenRequests").textContent = String(
          kpis.open_requests ?? 0
        );
        document.getElementById("kpiOverdueUnits").textContent = String(
          kpis.overdue_units_this_month ?? 0
        );
        document.getElementById("kpiResolvedWeek").textContent = String(
          kpis.requests_resolved_this_week ?? 0
        );
        document.getElementById("kpiCollectedMonth").textContent = formatCurrency(
          kpis.total_rent_collected_this_month ?? 0
        );
      } else {
        document.getElementById("kpiOpenRequests").textContent = String(
          kpis.open_requests ?? 0
        );
        document.getElementById("kpiResolvedWeek").textContent = String(
          kpis.requests_resolved_this_week ?? 0
        );
        document.getElementById("kpiContractorAssigned").textContent = String(
          kpis.total_assigned ?? 0
        );
      }

      content.classList.remove("d-none");
      this.renderCharts(user.role, chartsData);
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("d-none");
    } finally {
      loading.classList.add("d-none");
    }
  },

  renderCharts(role, chartsData) {
    this.destroyCharts();
    if (typeof Chart === "undefined") return;

    const statusRows = chartsData.by_status || [];
    const statusCanvas = document.getElementById("chartByStatus");
    if (statusCanvas) {
      this.charts.status = new Chart(statusCanvas, {
        type: "doughnut",
        data: {
          labels: statusRows.map((r) => r.status),
          datasets: [
            {
              data: statusRows.map((r) => r.count),
              backgroundColor: ["#78716C", "#D97706", "#0F3D3E", "#15803D"],
              borderColor: "#FAF8F5",
              borderWidth: 2,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { position: "bottom" } },
        },
      });
    }

    if (role === "manager") {
      const contractorRows = chartsData.by_contractor || [];
      const contractorCanvas = document.getElementById("chartByContractor");
      if (contractorCanvas) {
        this.charts.contractor = new Chart(contractorCanvas, {
          type: "bar",
          data: {
            labels: contractorRows.map((r) => r.name),
            datasets: [
              {
                label: "Assigned Requests",
                data: contractorRows.map((r) => r.count),
                backgroundColor: "#0F3D3E",
                borderRadius: 6,
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
            plugins: { legend: { display: false } },
          },
        });
      }
    }

    const weeklyRows = chartsData.resolved_last_8_weeks || [];
    const weeklyCanvas = document.getElementById("chartResolvedWeekly");
    if (weeklyCanvas) {
      this.charts.weekly = new Chart(weeklyCanvas, {
        type: "line",
        data: {
          labels: weeklyRows.map((r) => r.label),
          datasets: [
            {
              label: "Resolved Requests",
              data: weeklyRows.map((r) => r.count),
              borderColor: "#C2410C",
              backgroundColor: "rgba(194, 65, 12, 0.14)",
              fill: true,
              tension: 0.25,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
          plugins: { legend: { display: false } },
        },
      });
    }
  },
};
