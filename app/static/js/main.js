// ======= ТЁМНЫЙ РЕЖИМ =======
document.addEventListener("DOMContentLoaded", () => {
    // Проверяем сохранённую тему
    const theme = localStorage.getItem("theme");
    if (theme === "dark") {
        document.body.classList.add("dark");
    }

    // Находим кнопку темы
    const themeButton = document.querySelector("button[data-action='toggle-theme']");
    if (themeButton) themeButton.addEventListener("click", toggleTheme);

    // Находим кнопку бургер-меню
    const burgerButton = document.querySelector("button[data-action='toggle-menu']");
    if (burgerButton) burgerButton.addEventListener("click", toggleMenu);
});

function toggleTheme() {
    document.body.classList.toggle("dark");

    const isDark = document.body.classList.contains("dark");
    localStorage.setItem("theme", isDark ? "dark" : "light");
}

function toggleMenu() {
    let menu = document.querySelector(".side-menu");

    if (!menu) {
        menu = document.createElement("div");
        menu.classList.add("side-menu");
        menu.innerHTML = `
            <a href="/login">Вход</a>
            <a href="/register">Регистрация</a>
            <a href="/profile">Профиль</a>
            <a href="/logout">Выйти из аккаунта</a>
        `;
        document.body.appendChild(menu);
    }

    menu.classList.toggle("open");
}

function toggleProfile() {
    const profile = document.getElementById("playerProfile");
    profile.classList.toggle("open");
}

window.addEventListener("DOMContentLoaded", () => {
    const savedTheme = localStorage.getItem("theme");

    if (savedTheme === "dark") {
        document.body.classList.add("dark");
        document.getElementById("themeToggle").checked = true;
    }
});