/**
 * EV Charging Scheduling System - Main UI Script
 */

document.addEventListener("DOMContentLoaded", () => {
    // 1. Mobile Sidebar Toggle
    const sidebarToggle = document.getElementById("sidebar-toggle");
    const sidebar = document.getElementById("sidebar");
    if (sidebarToggle && sidebar) {
        sidebarToggle.addEventListener("click", () => {
            sidebar.classList.toggle("show");
        });
    }

    // 2. Live Backend & Database Connection Check in Top Navbar
    const dbStatusBadge = document.getElementById("top-db-status");
    if (dbStatusBadge && window.ApiService) {
        window.ApiService.checkDatabase()
            .then(data => {
                if (data.status === "success") {
                    dbStatusBadge.className = "badge bg-success-subtle text-success border border-success-subtle";
                    dbStatusBadge.innerHTML = `<i class="bi bi-database-check me-1"></i>MySQL: ${data.database} (${data.tables_count} Tables)`;
                } else {
                    dbStatusBadge.className = "badge bg-danger-subtle text-danger border border-danger-subtle";
                    dbStatusBadge.innerHTML = `<i class="bi bi-database-x me-1"></i>DB Offline`;
                }
            })
            .catch(() => {
                dbStatusBadge.className = "badge bg-danger-subtle text-danger border border-danger-subtle";
                dbStatusBadge.innerHTML = `<i class="bi bi-database-slash me-1"></i>Backend Offline`;
            });
    }

    // 3. Highlight current active route in sidebar
    const currentPath = window.location.pathname;
    const navLinks = document.querySelectorAll("#sidebar .nav-link");
    navLinks.forEach(link => {
        if (link.getAttribute("href") === currentPath) {
            link.classList.add("active");
        } else if (currentPath !== "/" && link.getAttribute("href") !== "/" && currentPath.startsWith(link.getAttribute("href"))) {
            link.classList.add("active");
        }
    });
});
