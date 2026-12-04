// The "Samples per page" select on the explorer table: each option's value is
// the URL to go to.
(function () {
    var select = document.getElementById("page-size-select");
    if (!select) return;
    select.addEventListener("change", function () {
        window.location.href = select.value;
    });
})();
