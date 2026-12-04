// Copies the third-party browser files from node_modules into
// malaria_observer/static/dist/, where Django's collectstatic picks them up.
// Run through `npm run build` (see package.json). No bundler is involved.

import { cpSync, mkdirSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const modules = join(root, "node_modules");
const dist = join(root, "malaria_observer", "static", "dist");

function copy(from, to) {
  const target = join(dist, to);
  mkdirSync(dirname(target), { recursive: true });
  cpSync(join(from.startsWith("assets/") ? root : modules, from), target, {
    recursive: true,
  });
}

// Start clean, but leave dist/css alone (the Tailwind step writes it first).
rmSync(join(dist, "vendor"), { recursive: true, force: true });
rmSync(join(dist, "fonts"), { recursive: true, force: true });

// Leaflet, and its images (the layers control icons).
copy("leaflet/dist/leaflet.js", "vendor/leaflet/leaflet.js");
// leaflet.js ends with a sourceMappingURL comment, and collectstatic's manifest
// storage fails if the file it names is missing.
copy("leaflet/dist/leaflet.js.map", "vendor/leaflet/leaflet.js.map");
copy("leaflet/dist/leaflet.css", "vendor/leaflet/leaflet.css");
copy("leaflet/dist/images", "vendor/leaflet/images");
copy("leaflet/LICENSE", "vendor/leaflet/LICENSE");

// Leaflet.fullscreen, and the icon its stylesheet refers to.
copy("leaflet.fullscreen/Control.FullScreen.js", "vendor/leaflet.fullscreen/Control.FullScreen.js");
copy("leaflet.fullscreen/Control.FullScreen.css", "vendor/leaflet.fullscreen/Control.FullScreen.css");
copy("leaflet.fullscreen/icon-fullscreen.svg", "vendor/leaflet.fullscreen/icon-fullscreen.svg");
copy("leaflet.fullscreen/LICENSE", "vendor/leaflet.fullscreen/LICENSE");

// Alpine's CSP build, which never evaluates expressions with eval or Function
// (the package ships no licence file, so the MIT text is kept in assets/).
copy("@alpinejs/csp/dist/cdn.min.js", "vendor/alpine/alpine.min.js");
copy("assets/licenses/alpinejs-LICENSE", "vendor/alpine/LICENSE");

// Fonts: only the files that assets/css/site.css refers to, with their licences.
const garamond = "@fontsource-variable/eb-garamond";
for (const subset of ["latin", "latin-ext"]) {
  for (const style of ["normal", "italic"]) {
    const file = `eb-garamond-${subset}-wght-${style}.woff2`;
    copy(`${garamond}/files/${file}`, `fonts/${file}`);
  }
}
copy(`${garamond}/LICENSE`, "fonts/eb-garamond-LICENSE.txt");

const plexMono = "@fontsource/ibm-plex-mono";
for (const subset of ["latin", "latin-ext"]) {
  for (const weight of ["400", "500"]) {
    const file = `ibm-plex-mono-${subset}-${weight}-normal.woff2`;
    copy(`${plexMono}/files/${file}`, `fonts/${file}`);
  }
}
copy(`${plexMono}/LICENSE`, "fonts/ibm-plex-mono-LICENSE.txt");
