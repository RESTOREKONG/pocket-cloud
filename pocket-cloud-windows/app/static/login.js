"use strict";

(function () {
  const allowRequests = document.body.dataset.allowRequests === "1";

  const form = document.getElementById("login-form");
  const usernameEl = document.getElementById("username");
  const passwordEl = document.getElementById("password");
  const toggleBtn = document.getElementById("toggle-password");
  const submitBtn = document.getElementById("login-submit");
  const errorBox = document.getElementById("login-error");
  const infoBox = document.getElementById("login-info");

  const requestWrap = document.getElementById("request-access-wrap");
  const openRequestBtn = document.getElementById("open-request-btn");
  const requestModal = document.getElementById("request-modal");
  const requestCloseBtn = document.getElementById("request-close-btn");
  const requestCancelBtn = document.getElementById("request-cancel-btn");
  const requestForm = document.getElementById("request-form");
  const requestErr = document.getElementById("request-error");
  const reqUsernameEl = document.getElementById("req-username");
  const reqPasswordEl = document.getElementById("req-password");
  const reqNoteEl = document.getElementById("req-note");
  const reqSubmitBtn = document.getElementById("request-submit-btn");

  if (allowRequests && requestWrap) {
    requestWrap.classList.remove("hidden");
  }

  function showError(message) {
    infoBox.classList.add("hidden");
    errorBox.textContent = message;
    errorBox.classList.remove("hidden");
  }

  function showInfo(message) {
    errorBox.classList.add("hidden");
    infoBox.textContent = message;
    infoBox.classList.remove("hidden");
  }

  function clearAlerts() {
    errorBox.textContent = "";
    errorBox.classList.add("hidden");
    infoBox.textContent = "";
    infoBox.classList.add("hidden");
  }

  toggleBtn.addEventListener("click", function () {
    const isPassword = passwordEl.type === "password";
    passwordEl.type = isPassword ? "text" : "password";
    toggleBtn.textContent = isPassword ? "Hide" : "Show";
    toggleBtn.setAttribute("aria-label", isPassword ? "Hide password" : "Show password");
  });

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    clearAlerts();

    const username = usernameEl.value.trim();
    const password = passwordEl.value;
    if (!username || !password) {
      showError("Please enter both username and password.");
      return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = "Signing in...";

    try {
      const resp = await fetch("/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
        credentials: "same-origin",
      });

      if (resp.ok) {
        window.location.assign("/");
        return;
      }

      let message = "Sign in failed.";
      try {
        const data = await resp.json();
        if (data && typeof data.detail === "string") {
          message = data.detail;
        }
      } catch (_err) {}
      showError(message);
    } catch (_err) {
      showError("Could not reach the server. Check your connection and try again.");
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Sign In";
    }
  });

  function closeRequestModal() {
    if (!requestModal) return;
    requestModal.classList.add("hidden");
    if (requestErr) {
      requestErr.textContent = "";
      requestErr.classList.add("hidden");
    }
  }

  if (openRequestBtn && requestModal) {
    openRequestBtn.addEventListener("click", function () {
      requestModal.classList.remove("hidden");
      if (reqUsernameEl) reqUsernameEl.focus();
    });
  }
  if (requestCloseBtn) requestCloseBtn.addEventListener("click", closeRequestModal);
  if (requestCancelBtn) requestCancelBtn.addEventListener("click", closeRequestModal);
  if (requestModal) {
    requestModal.addEventListener("click", function (e) {
      if (e.target === requestModal) closeRequestModal();
    });
  }

  if (requestForm) {
    requestForm.addEventListener("submit", async function (e) {
      e.preventDefault();
      requestErr.textContent = "";
      requestErr.classList.add("hidden");

      const username = (reqUsernameEl.value || "").trim();
      const password = reqPasswordEl.value || "";
      const note = (reqNoteEl.value || "").trim();

      if (!username || password.length < 10) {
        requestErr.textContent = "Please choose a username and a password with at least 10 characters.";
        requestErr.classList.remove("hidden");
        return;
      }

      reqSubmitBtn.disabled = true;
      reqSubmitBtn.textContent = "Sending...";
      try {
        const resp = await fetch("/api/request-access", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ username, password, note }),
        });
        const data = await resp.json().catch(function () { return {}; });
        if (!resp.ok) {
          requestErr.textContent = data.detail || "Could not send request.";
          requestErr.classList.remove("hidden");
          return;
        }
        closeRequestModal();
        requestForm.reset();
        usernameEl.value = username;
        showInfo(data.message || "Access request sent! Once approved by the host, you can sign in here.");
      } catch (_err) {
        requestErr.textContent = "Could not reach the server.";
        requestErr.classList.remove("hidden");
      } finally {
        reqSubmitBtn.disabled = false;
        reqSubmitBtn.textContent = "Send Request";
      }
    });
  }
})();
