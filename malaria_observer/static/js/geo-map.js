// Draws the sample locations on the geographic explorer page. The data comes
// from the json_script element "locations-data".
(function () {
    var dataEl = document.getElementById("locations-data");
    if (!dataEl) return;
    var locations = JSON.parse(dataEl.textContent);
    if (!locations.length) return;

    var map = L.map("map", { fullscreenControl: true });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        maxZoom: 19
    }).addTo(map);

    var bounds = [];
    locations.forEach(function (loc) {
        var radius = Math.max(6, Math.min(30, Math.sqrt(loc.count) * 2));
        var marker = L.circleMarker([loc.lat, loc.lon], {
            radius: radius,
            color: "#600B0B",
            fillColor: "#8C1010",
            fillOpacity: 0.6,
            weight: 1
        });
        marker.bindPopup(loc.label + ": " + loc.count + " sample" + (loc.count === 1 ? "" : "s"));
        marker.addTo(map);
        bounds.push([loc.lat, loc.lon]);
    });

    map.fitBounds(bounds, { padding: [20, 20] });
})();
