function getCsrfToken() {
  const meta = document.querySelector('meta[name="csrf-token"]');
  if (meta && meta.content) return meta.content;
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

async function apiPost(url, payload = {}) {
  const response = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": getCsrfToken(),
    },
    credentials: "same-origin",
    body: JSON.stringify(payload),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || "Request failed. Please verify your input.");
  }
  return data;
}

function showInlineBanner(containerId, message, isError = false) {
  const el = document.getElementById(containerId);
  if (!el) return;
  el.className = `alert ${isError ? "alert-danger" : "alert-success"} py-2 px-3 small mt-2`;
  el.textContent = message;
  el.classList.remove("d-none");
}

function getOptionalLocation() {
  return new Promise((resolve) => {
    if (!navigator.geolocation) {
      resolve({});
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) =>
        resolve({
          location_lat: Number(pos.coords.latitude.toFixed(6)),
          location_lng: Number(pos.coords.longitude.toFixed(6)),
          location_label: "Browser Geolocation",
        }),
      () => resolve({}),
      { timeout: 2500 }
    );
  });
}

document.addEventListener("DOMContentLoaded", () => {
  const sidebarToggle = document.getElementById("sidebarToggleBtn");
  const sidebar = document.getElementById("appSidebar");
  if (sidebarToggle && sidebar) {
    sidebarToggle.addEventListener("click", () => {
      sidebar.classList.toggle("open");
    });
  }

  const checkInBtn = document.getElementById("btnCheckIn");
  if (checkInBtn) {
    checkInBtn.addEventListener("click", async () => {
      checkInBtn.disabled = true;
      const originalText = checkInBtn.textContent;
      checkInBtn.textContent = "Recording check-in...";
      try {
        const loc = await getOptionalLocation();
        await apiPost("/attendance/api/check-in/", loc);
        window.location.reload();
      } catch (err) {
        showInlineBanner("punchFeedback", err.message, true);
        checkInBtn.disabled = false;
        checkInBtn.textContent = originalText;
      }
    });
  }

  const checkOutBtn = document.getElementById("btnCheckOut");
  if (checkOutBtn) {
    checkOutBtn.addEventListener("click", async () => {
      checkOutBtn.disabled = true;
      const originalText = checkOutBtn.textContent;
      checkOutBtn.textContent = "Recording check-out...";
      try {
        await apiPost("/attendance/api/check-out/", {});
        window.location.reload();
      } catch (err) {
        showInlineBanner("punchFeedback", err.message, true);
        checkOutBtn.disabled = false;
        checkOutBtn.textContent = originalText;
      }
    });
  }

  document.querySelectorAll("[data-confirm-message]").forEach((formEl) => {
    formEl.addEventListener("submit", (e) => {
      const msg = formEl.getAttribute("data-confirm-message");
      if (msg && !window.confirm(msg)) {
        e.preventDefault();
      }
    });
  });
});
