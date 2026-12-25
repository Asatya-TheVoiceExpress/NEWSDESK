# File structure

One SQLite database (`voice_express.db`) is the source of truth. The websites, PDFs and ePubs are all built from it.

```
VoiceExpress/
  Voice Express Office.bat     double-click to open the launcher
  Voice Express Office.sh      same on Linux; --install adds menu + desktop icon
  voice_express_office.py      launcher window: start/stop tools, Publish
  voice_express.db             the database (all content, users, publications)
  schema.sql                   base table definitions, loaded by app.py on first run
  requirements.txt             Python packages for the whole desk
  deploy.sh, deploy.config.json    server install (systemd, optional tunnel)
  broadsheet_config.json       masthead, contact and team text used in print layouts
  logo-ve.png, fonts/          logo and legacy web font subsets
  emag_shim.jsx                front-end shim used when building the emag mirror

  app.py                       reader site, public API and Editorial Desk admin (port 5000)
  templates/index.html         page shell for the reader site
  static/
    css/, js/                  reader site styles and React (JSX) front end
                               (js/57-forms.jsx: Photo stories, Letters, Poetry, Press releases pages)
    media/                     built gazettes, broadsheets, booklets (PDF and HTML)
    publications/              imported PDFs and layout sidecars for the Newsstand
    uploads/                   article and column images
    fonts/vendor/              bundled print fonts (OFL): embedded in PDFs, linked by HTML artifacts
    logo.png, tve_logo.png     site logos

  desk_editor/                 Desk Editor (port 8787)
    serve.py, helpers.py       server
    web/                       browser app (index.html, src/*.js, styles/; src/ui.js: toast, sheets)
    config.json                port and paths
  columnroom/                  Columnroom (port 8789): serve.py, config.json
  social_manager/              Social Manager (port 8788): serve.py, config.json
  newsroom/                    Newsroom (port 8790): serve.py, config.json

  dtp.py                       layout tool server and command line (port 8797)
  dtp_engine.py                layout and PDF/HTML rendering engine
  make_magazine.py             magazine layout
  make_article_print.py        single-article gazette layout
  make_column_booklet.py       column booklet layout
  make_newsletter_broadsheet.py    broadsheet entry points (delegates to dtp_engine)
  pub_icons.py                 generated cover art for Newsstand items
  pdf_design_editor.py         saved layout enhancements for PDFs

  ve_pipeline.py               publish and upload chains (with --dry-run preview)
  ve_nightly.sh                nightly publish popup, run by cron at 2am
  ve_neon_copy.py              one-time sqlite -> neon copy (schema + rows)
  ve_set_password.py           list staff, set a password
  worker/                      cloudflare worker: reader api (comments, likes, letters...) -> neon
  ve_maintenance.py            builds out-of-date gazettes, broadsheets, booklets
  ve-push.py                   rebuilds the emag mirror
  librarize.py                 rebuilds the Newsstand catalog and static copy
  ve_library.py                maps artifacts to publication rows and tags
  ve_prune.py                  removes old reader-made ebooks
  ve_semantic.py               normalizes article HTML to the site vocabulary
  ve_export.py, ve_import.py   backup to and restore from a zip
  ve_sync.py                   pull the database from a live server
  clean_db.py                  reset a database to a clean starting state

  ve/
    db.py                      connections (sqlite or neon), schema migrations
    pg.py                      neon adapter: sqlite-style api + sql translation, pool
    env.py                     .env loader
    paths.py                   where the database and media folders are
    tags.py                    tag helpers shared by all tools
    repo.py                    tag and column-entry writes shared by the tools
    desk_kit.py                shared desk shell: app links and ports, brand CSS, top bar, toast
    seo.py                     page files, link previews, sitemap, rss (emag + newsstand)
    fonts.py                   bundled print fonts: replaces Google Fonts in every PDF/HTML artifact

  emag/                        magazine site (its own git repository, generated)
  voiceexpressstand/           newsstand site (its own git repository, generated)
  tve/                         static landing page and logo

  docs/
    INSTRUCTIONS_BOOK.md       daily and weekly routines for the office
    guides/                    install guide and one guide per tool
  TODO.md                      open work for developers
```

Generated or local only, never committed: `__pycache__/`, `static/_thumbs/`, `.ve_secret`, `.ve_maint_state.json`, `.ve_pipeline.lock`, `dtp.log`, `static/_dtp_cache/`, `static/design_screenshots/`, `desk_editor/previews/`, `desk_editor/thumbs/`.

## Rules for the mirrors

`emag/` and `voiceexpressstand/` are rebuilt by every Publish. Do not edit them by hand. Change the generator instead. They are separate git repositories inside this folder and are pushed on their own.
