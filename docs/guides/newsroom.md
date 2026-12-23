# Newsroom and the Office launcher

Newsroom is the page where you bring in reader input and publish the day's edition. The Office launcher is a small desktop window that starts all the office tools.

## Open the launcher

1. Double-click `Voice Express Office.bat` (on Linux, the **Voice Express Office** icon). The Voice Express Office window opens.
2. Click **Start all** to start every tool, or **Start** on one row.
3. Click **Open** on a row to open that tool in your browser.

Each row shows a coloured dot and a status word:

- stopped: the tool is not running.
- starting...: you started it and it is not ready yet.
- running: the tool is up and was started from this window.
- running*: the tool is up but was started somewhere else. Open works. Stop is off, because this window did not start it.

Stop turns a tool off only if it shows running. **Stop everything** stops every tool started from this window. Closing the window asks whether to stop them too.

The rows and their ports: Newsroom 8790, Desk Editor 8787, Social Manager 8788, Columnroom 8789, dtp 8797, Reader site 5000.

The log box at the bottom shows what each tool and each pipeline run prints.

## The Newsroom page

Open http://localhost:8790 (or Open on the Newsroom row). Three tabs: **Run**, **Queues**, **Analytics**. The **Newsroom ▾** menu at the top left links to the other tools and the Reader site, and sets the theme.

### Run

Two buttons:

- **Push to sites**: rebuilds the emag and the Newsstand and does the clean-up around it.
- **Upload sites**: puts the rebuilt emag and Newsstand online.

Under the buttons, a table shows each site's changed files, commits not yet uploaded, and when it was last uploaded.

While a run is going the buttons are grey and a log fills in below. The status beside the buttons reads running..., done, or finished with errors.

### Publish the day's edition

1. Finish the work in Desk Editor, Social Manager and Columnroom first.
2. Check the Queues tab (see below). Moderate comments and answer letters in Social Manager.
3. On the Run tab click **Push to sites**.
4. A short preview runs first. Nothing is changed by it. A box then lists:
   - how many old reader ebooks and their files will be deleted,
   - that the emag and the Newsstand will be rebuilt (files written in both site folders).
   It also shows the current queues: ebook requests, comments and newsletter subscribers.
5. Read the counts. Click **Run** to push, or **Cancel** to stop. Cancel changes nothing.
6. Wait for the log to say done.

If the preview fails, the box says so and nothing is changed. Read the log.

The launcher Publish button works the same way. It runs the preview and shows a Publish box with the counts and the question Continue?. Choose OK to go ahead or Cancel to stop.

### What Publish does, in order

1. Build artifacts: makes or refreshes the PDFs and pages that are out of date. Items already up to date are skipped.
2. Prune reader ebooks: deletes reader-built ebooks older than 30 days, with their files. Featured items are kept.
3. Rebuild emag: rebuilds the emag site files in the `emag` folder.
4. Rebuild newsstand: rebuilds the Newsstand shelf files in the `voiceexpressstand` folder.

If step 3 or 4 fails, the run stops. If any other step fails, the run continues and ends with finished with errors.

### How long it takes

When many PDFs need rebuilding it takes about 10 minutes. Leave the page open. Do not start a second run.

### Put the sites online

Push to sites only writes files into two folders inside the project: `emag` and `voiceexpressstand`. Each is a separate git repository. To make the changes live:

1. After Push to sites says done, click **Upload sites**.
2. A preview lists the changed files for each site and flags any file over GitHub's 100 MB limit. Nothing is changed by it.
3. Click **Run**. Each site with changes is committed with today's date as the message, under the git account signed in on this computer, and pushed.

A site with a file over 100 MB is skipped. Shrink or remove that file, then upload again. If a push fails, the log shows git's message; usually the other office uploaded first. Ask the developer to pull in that folder.

From a terminal: `python3 ve_pipeline.py upload --dry-run` previews; `python3 ve_pipeline.py upload` uploads.

### Analytics

Shows totals (articles, publications, readers, comments, letters, subscribers, likes, messages) and Newsstand activity for the last 90 days: events, most opened, support taps, most discussed and most liked articles. A box on the page lists what the numbers cannot tell you. For example, the emag records no reads, so traffic covers the Newsstand only.

### Queues

Check what is waiting:

1. Open the **Queues** tab.
2. Read the three cards: Comments to review, Letters unanswered, Ebooks failed. A red card has something waiting. **open** takes you to Social Manager.
3. Below are the lists: comments awaiting review, letters with no reply yet, ebook requests with status and note, and a Download CSV link for newsletter subscribers.
4. Deal with comments and letters in Social Manager. A reply reaches the reader only after the next publish.

The list shows the newest 50 of each. Newsroom sends no newsletter email. Download CSV if you want to send from elsewhere.

## When something looks wrong

- The message says another pipeline run holds `.ve_pipeline.lock`: a run is in progress, so wait for it. If nobody is running anything (a crash or a closed window left the file), check that no Newsroom or launcher run is going, then delete the file `.ve_pipeline.lock` in the voice_express folder and try again. The message shows who holds it (pid and start time).
- The message says a job is already running: one run is already going in Newsroom. Wait for it to finish.
- The tab was closed during a run: the run keeps going. Wait, then reopen the page and check the log before starting another.
- A row shows running* but you did not start it: it was started elsewhere, for example by a colleague. Use Open. To stop it, close it where it was started.
- A row will not start: click Start and read the log for a line naming the problem. Send that line to the developer.
- Newsroom will not open: start it from the launcher and wait for running.
- Finished with errors: find the lines starting with !! or ** in the log. Send them to the developer.
- Ebooks failed card is not zero: the Ebook requests table on the same tab shows the note for each failed request.
- Changes are not on the live sites after a publish: the developer has not pushed the emag and voiceexpressstand folders yet.
