/* Chart.js helpers for the dashboard and analysis pages.
 * Values are passed in from Django (json_script); nothing here computes predictions or SHAP values.
 */
(function () {
  const LEVEL_COLORS = { ELEVE: "#dc3545", MOYEN: "#e6a700", FAIBLE: "#198754" };
  const STATUS_COLORS = { pending: "#6c757d", running: "#0dcaf0", done: "#198754", failed: "#dc3545" };

  function canvasOrNull(id) {
    return document.getElementById(id);
  }

  window.initRiskChart = function (counts, canvasId) {
    const canvas = canvasOrNull(canvasId);
    if (!canvas) return;
    const labels = Object.keys(counts);
    new Chart(canvas, {
      type: "doughnut",
      data: {
        labels: labels,
        datasets: [{
          data: labels.map((label) => counts[label]),
          backgroundColor: labels.map((label) => LEVEL_COLORS[label] || "#adb5bd"),
        }],
      },
      options: { maintainAspectRatio: false, plugins: { legend: { position: "bottom" } } },
    });
  };

  window.initStatusChart = function (totals, canvasId) {
    const canvas = canvasOrNull(canvasId);
    if (!canvas) return;
    const labels = Object.keys(totals);
    new Chart(canvas, {
      type: "bar",
      data: {
        labels: labels,
        datasets: [{
          label: "Analyses",
          data: labels.map((label) => totals[label]),
          backgroundColor: labels.map((label) => STATUS_COLORS[label] || "#adb5bd"),
        }],
      },
      options: {
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
      },
    });
  };

  /* SHAP-style contributions: signed bars, red = increases risk, green = decreases it. */
  window.initShapChart = function (labels, values, canvasId) {
    const canvas = canvasOrNull(canvasId);
    if (!canvas) return;
    new Chart(canvas, {
      type: "bar",
      data: {
        labels: labels,
        datasets: [{
          label: "Contribution",
          data: values,
          backgroundColor: values.map((v) => (v >= 0 ? "#dc3545" : "#198754")),
        }],
      },
      options: {
        indexAxis: "y",
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
      },
    });
  };
})();
