// Removes what the site's old Google Analytics left in visitors' browsers: the
// _ga and _ga_<id> cookies and the stored consent choice. The site now uses
// Cloudflare Web Analytics, which needs neither.
//
// This script can be removed after the end of 2028, when the cookies (which
// last two years at most) will have expired by themselves.
(function () {
    var expired = "=; max-age=0; path=/";

    function isOldAnalyticsCookie(name) {
        return name === "_ga" || name.indexOf("_ga_") === 0;
    }

    // Google Analytics set its cookies on the registrable domain (probably
    // ".malaria.observer"). A cookie can only be deleted with the domain it
    // was set with, so try each parent domain of this host that has at least
    // two labels, as well as no domain at all.
    function domainsToTry() {
        var labels = location.hostname.split(".");
        var domains = [""];
        for (var i = 0; i <= labels.length - 2; i++) {
            domains.push("; domain=." + labels.slice(i).join("."));
        }
        return domains;
    }

    var domains = domainsToTry();
    document.cookie.split(";").forEach(function (pair) {
        var name = pair.split("=")[0].trim();
        if (isOldAnalyticsCookie(name)) {
            domains.forEach(function (domain) {
                document.cookie = name + expired + domain;
            });
        }
    });

    // The consent banner stored its choice here.
    try {
        localStorage.removeItem("cookie_consent");
    } catch (error) {
        // Storage can be blocked; there is nothing to remove then.
    }
})();
