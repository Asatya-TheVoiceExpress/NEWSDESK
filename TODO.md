# Developer TODO

Ordered by priority within each group.

## Security

- Rotate the seeded admin login. It is hardcoded in `ve/db.py` and `clean_db.py`. Read it from the environment and fail startup when unset.
- `app.py` runs `debug=True` on port 5000. Serve it with gunicorn (already in `requirements.txt`) and turn debug off before any network exposure.
- The repo tracks `voice_express.db`, which holds account hashes and reader data. Stop tracking it and ship content as an export zip (`ve_export.py`). Purge old copies from history.
- `deploy.config.json` sets `git_push: true`. That makes weekly maintenance commit the database and media to origin. Turn it off or move to a private repository.

## Reliability

- No automated tests. Add smoke tests for the six apps (start, load the main page, one write) and for the publish chain against a copy of the database.
- The publish chain takes about 10 minutes when PDFs rebuild. Add per-step progress to Newsroom and a stale-lock check (`.ve_pipeline.lock` stores a PID; verify it is alive).
- Concurrent use of the desk tools is untested beyond a scripted write test. Ports can now be overridden with `VE_PORT_<APP>` (see `ve/desk_kit.py`) in every tool except dtp and app.py.
- Artifact freshness now includes `dtp_engine.py`, `ve/fonts.py` and the bundled fonts in the renderer fingerprint (it used to ignore the engine). Any engine edit makes every artifact stale; the next maintenance run rebuilds them all.

## Code

- `app.py` and `desk_editor/serve.py` still carry separate copies of publication, category, section, series, author and column CRUD. Move them into `ve/repo.py` as tags and column entries already are.
- `slugify` exists three times (`app.py`, `desk_editor/helpers.py`, `ve/repo.py`). `ve_semantic.py` exists twice (root and `desk_editor/`). Keep one of each.
- `pypandoc` needs the pandoc program installed. Detect it at startup and disable "Import doc" with a message instead of failing on use.
- Booklet project keys repeat one booklet under several labels (`10:all:`, `10:all:All`, `10:all:All time`, month and year variants). Normalize the label before it becomes a `source_ref`.

## Performance

- The reader site compiles about 400 KB of JSX in the browser on every visit and loads React, Babel, Leaflet and Quill from CDNs. Precompile to one bundle and vendor the libraries. First load is 5 to 20 seconds today.

## Data

- About 280 files in `static/uploads` are unused (old generated icons and covers). Add a cleanup command.
- 12 published articles have no featured image and render as imageless cards.
- The `images` table is not populated, so media is not linked to its article.
- The category "Nightwatch: Let Every City Burn" and the series of the same name are one thing on two axes. Keep one.

## Reader features with no path

- Newsletter subscribers are collected but nothing sends mail.
- Reader messages have no reply path.
- Likes and activity rows cannot be joined to content for analysis.
- Annotations are anonymous, never shown back to the reader, and lost on the office site.
- Newsletters have no desk tool. They need the Editorial Desk panel.
- Public reader letters only appear on the Letters page once marked "Show on letters page" in Social Manager. None are marked yet.

## Desk UI

- The desk tools still run as five apps on five ports. The plan (desk-ui skill, section 8) is one app, one port, one login.
- Desk Editor: block settings are still a tab, not a popover; there is no `+` gutter inserter (Insert ▾ and `/` work); the publish flow is a checklist toast, not the full sheet with scheduling.
- Layout (dtp) still uses its own dark chrome and has not moved to the shared kit.
- Editorial Desk admin inside `app.py` still uses the old styles.

## Print and ebooks

- PDFs and HTML artifacts use bundled fonts (`static/fonts/vendor`, `ve/fonts.py`), never Google Fonts at build time, so every office builds identical files. Hindi maps onto every family through unicode-range.
- EPUB pages are re-serialised as strict XHTML; epubcheck 5.4 passes with no messages. Keep checking new ebook features with epubcheck.
- One upload is about 108 megapixels. It is downscaled correctly, but uploads that large slow every build; cap image size on upload.
- Article #134's HTML gazette is about 9 MB (31 photographs at 1600 px). Fine for the site; too big to email.

## Forms

- Photo stories, Letters and Poetry pages are new (`static/js/57-forms.jsx`). Two photo essays (Brijghaat, 101) are drafts and do not show yet.
- "Letters to the Rapocracy" series has no articles. Letter-form pieces belong in the Letters category to appear on the Letters page.
- Rhyme grouping is a heuristic (last syllable, plus the word before a refrain such as हैं). Check it as more poems arrive.
