// Shared helpers + auth form handling
async function api(url, method = "GET", body = null) {
  const opts = { method, headers: { "Content-Type": "application/json" } };
  if (body) opts.body = JSON.stringify(body);
  const res = await fetch(url, opts);
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && !url.includes("/auth/login")) {
    window.location.href = "/login";
  }
  if (!res.ok) throw new Error(data.error || "Something went wrong");
  return data;
}

function bindAuthForm(formId, url, fields) {
  const form = document.getElementById(formId);
  if (!form) return;
  const msg = form.querySelector(".msg");
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    msg.textContent = "";
    const payload = {};
    fields.forEach((f) => (payload[f] = form.elements[f].value));
    try {
      const data = await api(url, "POST", payload);
      window.location.href = data.redirect;
    } catch (err) {
      msg.textContent = err.message;
    }
  });
}

bindAuthForm("loginForm", "/api/auth/login", ["email", "password"]);
bindAuthForm("registerForm", "/api/auth/register", ["name", "email", "password"]);

const logoutBtn = document.getElementById("logoutBtn");
if (logoutBtn) {
  logoutBtn.addEventListener("click", async () => {
    const data = await api("/api/auth/logout", "POST");
    window.location.href = data.redirect;
  });
}

// Escape text before putting it in innerHTML (prevents XSS)
function esc(value) {
  const d = document.createElement("div");
  d.textContent = value ?? "";
  return d.innerHTML;
}
const money = (n) => "₹" + Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 });
