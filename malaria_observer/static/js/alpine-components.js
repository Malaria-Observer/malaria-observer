// Alpine components. The CSP build of Alpine can't evaluate expressions, so the
// templates only name properties and methods, and the logic lives here.
// This file loads (deferred) before Alpine itself, so it can register on alpine:init.
document.addEventListener("alpine:init", function () {
    // On <html>: the light/dark theme, remembered in localStorage.
    Alpine.data("theme", function () {
        return {
            dark: document.documentElement.classList.contains("dark"),
            init() {
                this.$watch("dark", function (value) {
                    localStorage.setItem("theme", value ? "dark" : "light");
                    document.documentElement.classList.toggle("dark", value);
                });
            },
            toggleTheme() {
                this.dark = !this.dark;
            },
            get isLight() {
                return !this.dark;
            },
        };
    });

    // The mobile navigation and the explorer filter form. The starting state
    // comes from the element's data-open attribute ("true" or "false").
    Alpine.data("disclosure", function () {
        return {
            open: false,
            init() {
                this.open = this.$el.dataset.open === "true";
            },
            toggle() {
                this.open = !this.open;
            },
            get chevronClass() {
                return { "rotate-90": this.open };
            },
        };
    });

    // The analytics consent banner. analytics.js defines window.gtag when
    // analytics is switched on.
    Alpine.data("cookieConsent", function () {
        return {
            show: !localStorage.getItem("cookie_consent"),
            accept() {
                localStorage.setItem("cookie_consent", "accepted");
                if (window.gtag) {
                    window.gtag("consent", "update", { analytics_storage: "granted" });
                }
                this.show = false;
            },
            decline() {
                localStorage.setItem("cookie_consent", "declined");
                this.show = false;
            },
        };
    });
});
