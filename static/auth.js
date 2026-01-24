document.addEventListener("DOMContentLoaded", () => {
  initAuthDialog();
  initAuthStatus();
  initBookingNav();
});

// Part 4-2: Pop-Up Dialog for User Sign Up/In
function initAuthDialog() {
  const loginBtn = document.querySelector("#login");

  const signin = document.querySelector(".signin");
  const signup = document.querySelector(".signup");
  const overlay = document.querySelector(".overlay");

  const closeSignin = document.querySelector(".signin__closeBtn");
  const closeSignup = document.querySelector(".signup__closeBtn");

  const toSignup = document.querySelector("#toSignup");
  const toSignin = document.querySelector("#toSignin");

  if (!loginBtn || !signin || !signup) return;

  const openOverlay = () => overlay.classList.add("is-open");
  const closeOverlay = () => overlay.classList.remove("is-open");

  const openSignin = () => {
    clearAuthMsg();
    signin.classList.add("is-open");
    signup.classList.remove("is-open");
    openOverlay();
  };

  const openSignup = () => {
    clearAuthMsg();
    signup.classList.add("is-open");
    signin.classList.remove("is-open");
    openOverlay();
  };

  const closeAll = () => {
    clearAuthMsg();
    signin.classList.remove("is-open");
    signup.classList.remove("is-open");
    closeOverlay();
  };

  loginBtn.addEventListener("click", (e) => {
    e.preventDefault();
    openSignin();
  });

  if (closeSignin) closeSignin.addEventListener("click", closeAll);
  if (closeSignup) closeSignup.addEventListener("click", closeAll);
  overlay.addEventListener("click", closeAll);

  if (toSignup) {
    toSignup.addEventListener("click", (e) => {
      e.preventDefault();
      openSignup();
    });
  }

  if (toSignin) {
    toSignin.addEventListener("click", (e) => {
      e.preventDefault();
      openSignin();
    });
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeAll();
  });
}

function clearAuthMsg() {
  const oldMsgs = document.querySelectorAll(".authmsg");
  oldMsgs.forEach((el) => el.remove());
}

function showAuthMsg(target, msg) {
  clearAuthMsg();

  const box =
    target === "signin"
      ? document.querySelector(".signin__box")
      : document.querySelector(".signup__box");

  if (!box) return;

  const msgDiv = document.createElement("div");
  msgDiv.className = "authmsg";
  msgDiv.textContent = msg;

  const form = box.querySelector("form");
  if (form && form.nextSibling) {
    box.insertBefore(msgDiv, form.nextSibling);
  } else {
    box.appendChild(msgDiv);
  }
}

// Part 4-3: User Sign-In Status Checking Procedure
async function initAuthStatus() {
  const loginBtn = document.querySelector("#login");
  if (!loginBtn) return;

  const token = localStorage.getItem("token");

  if (!token) {
    loginBtn.textContent = "登入/註冊";
    return;
  }

  try {
    const res = await fetch("/api/user/auth", {
      method: "GET",
      headers: {
        Accept: "application/json",
        Authorization: `Bearer ${token}`,
      },
    });

    const result = await res.json();

    if (!res.ok || !result || result.data === null) {
      localStorage.removeItem("token");
      loginBtn.textContent = "登入/註冊";
      return;
    }

    loginBtn.textContent = "登出系統";

    const newBtn = loginBtn.cloneNode(true);
    loginBtn.parentNode.replaceChild(newBtn, loginBtn);

    newBtn.addEventListener("click", (e) => {
      e.preventDefault();
      signOut();
    });
  } catch (err) {
    console.error("Auth status check failed:", err);
    localStorage.removeItem("token");
    loginBtn.textContent = "登入/註冊";
  }
}

function signOut() {
  localStorage.removeItem("token");
  location.reload();
}

//Part 4-4: Sign Up Procedure
const signupForm = document.querySelector(".signup__form");

if (signupForm) {
  signupForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAuthMsg();

    const name = signupForm.up_name.value.trim();
    const email = signupForm.up_email.value.trim();
    const password = signupForm.up_pw.value.trim();

    try {
      const res = await fetch("/api/user", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, email, password }),
      });

      const result = await res.json();

      if (res.ok && result.ok) {
        showAuthMsg("signup", "註冊成功");
      } else {
        showAuthMsg("signup", result.message || "註冊失敗");
      }
    } catch {
      showAuthMsg("signup", "系統錯誤，請稍後再試");
    }
  });
}

//Part 4-5: Sign In Procedure
const signinForm = document.querySelector(".signin__form");

if (signinForm) {
  signinForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAuthMsg();

    const email = signinForm.in_email.value.trim();
    const password = signinForm.in_pw.value.trim();

    try {
      const res = await fetch("/api/user/auth", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });

      const result = await res.json();

      if (res.ok && result.token) {
        localStorage.setItem("token", result.token);
        location.reload();
      } else {
        showAuthMsg("signin", result.message || "登入失敗");
      }
    } catch {
      showAuthMsg("signin", "系統錯誤，請稍後再試");
    }
  });
}

// Part 5-3: Booking Text in Navigation Bar
function initBookingNav() {
  const bookingLink = document.querySelector("#nav-booking");
  const loginBtn = document.querySelector("#login");
  if (!bookingLink || !loginBtn) return;

  bookingLink.addEventListener("click", async (e) => {
    e.preventDefault();

    const token = localStorage.getItem("token");

    if (!token) {
      loginBtn.click();
      return;
    }

    try {
      const res = await fetch("/api/user/auth", {
        method: "GET",
        headers: {
          Accept: "application/json",
          Authorization: `Bearer ${token}`,
        },
      });

      const result = await res.json();

      if (!res.ok || !result || result.data === null) {
        localStorage.removeItem("token");
        loginBtn.click();
        return;
      }

      window.location.href = "/booking";
    } catch (err) {
      console.error("Booking nav auth check failed:", err);
      loginBtn.click();
    }
  });
}
