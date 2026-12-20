(() => {
  const shell = {
    role: (localStorage.getItem("role") || "").toLowerCase(),
    username: localStorage.getItem("username") || "",
    token: localStorage.getItem("access_token") || "",
  };

  function clearSession() {
    if ((localStorage.getItem('access_token') || '').startsWith('qt-portal-')) {
      navigator.sendBeacon('/_qtime/logout');
    }
    localStorage.removeItem("access_token");
    localStorage.removeItem("username");
    localStorage.removeItem("role");
  }

  function ensureNoticeRegion() {
    let region = document.getElementById("app-notice-region");
    if (region) {
      region.classList.add("tt-notice-region");
      return region;
    }

    region = document.createElement("div");
    region.id = "app-notice-region";
    region.className = "tt-notice-region";
    document.body.appendChild(region);
    return region;
  }

  function showNotice(message, type = "info", timeout = 3600) {
    const region = ensureNoticeRegion();
    const notice = document.createElement("div");
    notice.className = `tt-notice tt-notice-${type}`;
    notice.innerHTML = `
      <div class="tt-notice__body">${escapeHtml(String(message))}</div>
      <button type="button" class="tt-notice__close" aria-label="Sluiten">&times;</button>
    `;

    notice.querySelector(".tt-notice__close")?.addEventListener("click", () => {
      notice.remove();
    });

    region.appendChild(notice);

    if (timeout > 0) {
      setTimeout(() => {
        notice.remove();
      }, timeout);
    }
  }

  function escapeHtml(value) {
    return value
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  function updateText(id, value) {
    const el = document.getElementById(id);
    if (el) el.textContent = value;
  }

  function applyRoleVisibility() {
    document.querySelectorAll("[data-admin-only]").forEach((element) => {
      if (["admin", "technical_admin"].includes(shell.role)) return;
      element.classList.add("d-none");
    });

    document.querySelectorAll("[data-user-only]").forEach((element) => {
      if (!["admin", "technical_admin"].includes(shell.role)) return;
      element.classList.add("d-none");
    });

    document.querySelectorAll("[data-user-copy]").forEach((element) => {
      const copyType = element.getAttribute("data-user-copy");
      if (["admin", "technical_admin"].includes(shell.role)) return;

      if (copyType === "timesheet-nav") {
        element.textContent = "Mijn Timesheet";
        const parentLink = element.closest("a");
        if (parentLink && shell.username) {
          parentLink.setAttribute("href", `timesheet.html?username=${encodeURIComponent(shell.username)}`);
        }
      } else if (copyType === "account-nav") {
        element.textContent = "Mijn account";
        const parentLink = element.closest("a");
        if (parentLink && shell.username) {
          parentLink.setAttribute("href", `edit-user.html?username=${encodeURIComponent(shell.username)}`);
        }
      }
    });
  }

  function ensureAdminSettingsNav() {
    if (!["admin", "technical_admin"].includes(shell.role)) return;

    document.querySelectorAll("#iq-sidebar-toggle").forEach((menu) => {
      if (menu.querySelector('a[href="settings.html"]')) return;

      const item = document.createElement("li");
      item.setAttribute("data-admin-only", "");
      if (document.body.getAttribute("data-page") === "settings") {
        item.className = "active active-menu";
      }
      item.innerHTML = '<a href="settings.html"><i class="las la-cog"></i><span>Settings</span></a>';
      menu.appendChild(item);
    });
  }

  function applyProfileBox() {
    updateText("js-nametag", shell.username ? `Hallo ${shell.username}` : "Welkom");

    if (!["admin", "technical_admin"].includes(shell.role) && shell.username) {
      document.querySelectorAll(".tt-shell-brand").forEach((brandLink) => {
        brandLink.setAttribute("href", `timesheet.html?username=${encodeURIComponent(shell.username)}`);
      });
    }

    const editUserLink = document.getElementById("editUserLink");
    if (editUserLink && shell.username) {
      editUserLink.setAttribute("href", `edit-user.html?username=${encodeURIComponent(shell.username)}`);
    }

    const logoutBtn = document.getElementById("logoutBtn");
    if (logoutBtn) {
      logoutBtn.addEventListener("click", (event) => {
        event.preventDefault();
        clearSession();
        window.location.href = "/index.html";
      });
    }
  }

  function redirectAdminPageIfNeeded() {
    const adminPage = document.body.getAttribute("data-admin-page") === "true";
    if (!adminPage || ["admin", "technical_admin"].includes(shell.role)) return;

    if (shell.username) {
      window.location.replace(`timesheet.html?username=${encodeURIComponent(shell.username)}`);
      return;
    }

    clearSession();
    window.location.href = "/index.html";
  }

  function init() {
    document.querySelectorAll('#iq-sidebar-toggle').forEach(menu=>{const item=document.createElement('li');const link=document.createElement('a');link.href='account.html';link.textContent='Mijn wachtwoord';item.appendChild(link);menu.appendChild(item);});
    document.querySelectorAll('#iq-sidebar-toggle').forEach(menu => {
      const views = ['admin','hr'].includes(shell.role)
        ? [['dashboard','HR-overzicht'],['hours','Urenoverzicht'],['review','Te controleren'],['settings','HR-instellingen']]
        : [['hours','Mijn uren']];
      for (const [view,label] of views) {
        const item=document.createElement('li');
        const link=document.createElement('a');link.href=`hr.html?view=${view}`;link.textContent=label;
        item.appendChild(link);menu.appendChild(item);
      }
    });
    redirectAdminPageIfNeeded();
    if(['admin','technical_admin'].includes(shell.role))document.querySelectorAll('#iq-sidebar-toggle').forEach(menu=>{const item=document.createElement('li');const link=document.createElement('a');link.href='loxone-sync.html';link.textContent='Loxone-synchronisatie';item.appendChild(link);menu.appendChild(item);});
    ensureAdminSettingsNav();
    applyRoleVisibility();
    applyProfileBox();
  }

  window.appShell = {
    ...shell,
    clearSession,
    showNotice,
    init,
  };

  document.addEventListener("DOMContentLoaded", init);
})();
