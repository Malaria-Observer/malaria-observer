// The "Samples per page" select on the explorer table: each option's value is
// the query string ("?...") for that page size, built by the server.
// Setting location.search rather than location.href means a value can only
// change the query string, never the page, host or scheme, so it can never
// become a javascript: URL.
(function () {
    var select = document.getElementById("page-size-select");
    if (!select) return;
    select.addEventListener("change", function () {
        window.location.search = select.value;
    });
})();
