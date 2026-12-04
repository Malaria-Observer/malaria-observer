// Google Analytics setup. The template loads this file synchronously, with the
// measurement ID in data-ga-id, just before the async gtag.js script, so the
// consent default is queued before gtag.js starts.
(function () {
    var gaId = document.currentScript.dataset.gaId;

    window.dataLayer = window.dataLayer || [];
    window.gtag = function () {
        // gtag.js expects the arguments object itself, not an array.
        window.dataLayer.push(arguments);
    };

    window.gtag('consent', 'default', {
        'analytics_storage': 'denied'
    });
    if (localStorage.getItem('cookie_consent') === 'accepted') {
        window.gtag('consent', 'update', { 'analytics_storage': 'granted' });
    }
    window.gtag('js', new Date());
    window.gtag('config', gaId);
})();
