/* ============================================================
   AI Video Study Assistant — Shared Theme Script
   Phase-4b Theme Rollout

   - Applies saved theme before first paint (no flash)
   - Injects a fixed bottom-right toggle button
   - Skips if #theme-toggle already exists (admin_login)
   - Persists choice in localStorage
   ============================================================ */

(function () {
    // Apply saved theme immediately (before paint)
    try {
        var saved = localStorage.getItem("theme");
        document.documentElement.setAttribute(
            "data-theme",
            (saved === "light" || saved === "dark") ? saved : "dark"
        );
    } catch (e) {
        document.documentElement.setAttribute("data-theme", "dark");
    }

    // Inject toggle button on DOM ready
    document.addEventListener("DOMContentLoaded", function () {
        // If a page already has its own toggle (admin_login), skip
        if (document.getElementById("theme-toggle")) {
            return;
        }

        var btn = document.createElement("button");
        btn.type = "button";
        btn.id = "theme-toggle";
        btn.className = "theme-toggle";
        btn.setAttribute("aria-label", "Toggle light / dark theme");
        btn.setAttribute("title", "Toggle theme");

        // Inline SVGs (no Lucide dependency — works even on pages without it)
        btn.innerHTML =
            '<svg class="icon-sun" viewBox="0 0 24 24">' +
                '<circle cx="12" cy="12" r="4"/>' +
                '<line x1="12" y1="2" x2="12" y2="4"/>' +
                '<line x1="12" y1="20" x2="12" y2="22"/>' +
                '<line x1="4.93" y1="4.93" x2="6.34" y2="6.34"/>' +
                '<line x1="17.66" y1="17.66" x2="19.07" y2="19.07"/>' +
                '<line x1="2" y1="12" x2="4" y2="12"/>' +
                '<line x1="20" y1="12" x2="22" y2="12"/>' +
                '<line x1="4.93" y1="19.07" x2="6.34" y2="17.66"/>' +
                '<line x1="17.66" y1="6.34" x2="19.07" y2="4.93"/>' +
            '</svg>' +
            '<svg class="icon-moon" viewBox="0 0 24 24">' +
                '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>' +
            '</svg>';

        document.body.appendChild(btn);

        btn.addEventListener("click", function () {
            var current = document.documentElement.getAttribute("data-theme") || "dark";
            var next = current === "dark" ? "light" : "dark";
            document.documentElement.setAttribute("data-theme", next);
            try {
                localStorage.setItem("theme", next);
            } catch (e) { /* ignore */ }
        });
    });
})();