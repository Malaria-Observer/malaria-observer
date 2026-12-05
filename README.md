# Malaria Observer

Malaria Observer is an open-source Wagtail application for exploring
publicly available datasets relating to malaria research, including
information about the scientific studies that produced the data. The
web application combines editorial content with interactive data
exploration and visualisations.

## Requirements

- Python 3.13
- uv
- Node 24 (see `.node-version`), to build the front-end assets
- Docker Desktop
- just

## Initial setup

```sh
git clone <repo>
cd malaria-observer
uv sync
just assets
cp .env.example .env
just up
just migrate
uv run python manage.py createsuperuser
just run
```

## Front-end assets

The pages load no CSS, JavaScript or fonts from other sites. `just assets`
(`npm ci --ignore-scripts`, then `npm run build`) writes them to
`malaria_observer/static/dist/`, which Git ignores. Run it after cloning and
whenever `package-lock.json`, a template or `assets/css/site.css` changes;
the Docker image and CI build them the same way. `just check` doesn't need
them.

- **CSS:** Tailwind 3 (`tailwind.config.js`, `assets/css/site.css`), built
  from the classes used in the templates.
- **Leaflet, Leaflet.fullscreen and Alpine:** copied from `node_modules` by
  `scripts/build-vendor.mjs`. Each keeps its licence file beside it. Alpine
  is its CSP build (`@alpinejs/csp`), which can't evaluate expressions, so
  templates only name properties and methods, and the components live in
  `static/js/alpine-components.js`.
- **Fonts:** EB Garamond and IBM Plex Mono, from the `@fontsource` packages
  (only the latin and latin-ext subsets, and the weights the site uses),
  under the SIL Open Font License 1.1. The licence files are in
  `static/dist/fonts/`.
- **Not self-hosted:** the map tiles (OpenStreetMap) and the Cloudflare Web
  Analytics beacon, which is only rendered when `CLOUDFLARE_WEB_ANALYTICS_TOKEN`
  is set (the deploy workflows read it from the repository variables
  `CF_WEB_ANALYTICS_TOKEN_STAGING` and `CF_WEB_ANALYTICS_TOKEN_PRODUCTION`).

## Daily development

```sh
just up
just run
```

## Tooling

- Dependency management: uv
- Database: PostgreSQL (Docker Compose)
- Testing: pytest
- Linting: Ruff
- Type checking: mypy
- Task runner: just
- Pre-commit hooks: pre-commit
- CI: GitHub Actions

## Application structure

The project is organised by domain responsibility.

- `home` — homepage and simple top-level landing pages.
- `core` — shared Wagtail components: base page models, StreamField blocks, utilities, mixins, template tags, and common functionality used across other apps.
- `datasets` — authoritative dataset records and provenance metadata,
  optional Wagtail pages describing datasets, and dataset collection pages.
- `explorer` — a Django app providing interactive exploration of datasets, observations and geographic data.
- `articles` — Wagtail pages for articles, explainers, educational content, and news.
- `search` — Wagtail site search.

## Contributing

See `CONTRIBUTING.md` for setup details, task-runner commands, and development conventions.

## License

AGPL-3.0 — see `LICENSE.txt`.