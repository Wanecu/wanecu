// ======= ТЁМНЫЙ РЕЖИМ =======
window.addEventListener("DOMContentLoaded", () => {
    const savedTheme = localStorage.getItem("theme");
    if (savedTheme === "dark") {
        document.body.classList.add("dark");
        const toggle = document.getElementById("themeToggle");
        if (toggle) toggle.checked = true;
    }
});

function toggleTheme() {
    document.body.classList.toggle("dark");
    const isDark = document.body.classList.contains("dark");
    localStorage.setItem("theme", isDark ? "dark" : "light");
}

// ======= БОКОВОЕ МЕНЮ =======
function toggleMenu() {
    const menu = document.getElementById("sideMenu");
    const overlay = document.getElementById("menuOverlay");
    if (!menu) return;
    menu.classList.toggle("open");
    overlay.style.display = menu.classList.contains("open") ? "block" : "none";
}

function closeMenu() {
    const menu = document.getElementById("sideMenu");
    const overlay = document.getElementById("menuOverlay");
    if (!menu) return;
    menu.classList.remove("open");
    overlay.style.display = "none";
}

// ======= ПРОФИЛЬ =======
function toggleProfile() {
    const profile = document.getElementById("playerProfile");
    if (!profile) return;
    profile.classList.toggle("open");
}

// Закрывать профиль при клике вне его
document.addEventListener("click", (e) => {
    const profile = document.getElementById("playerProfile");
    const wrapper = document.querySelector(".player-profile-wrapper");
    if (profile && wrapper && !wrapper.contains(e.target)) {
        profile.classList.remove("open");
    }
});