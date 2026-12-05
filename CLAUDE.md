# CLAUDE.md

See README.md for what this repo does and how it is set up.

## Playbook: clean up books on the e-reader and in Calibre

Use this when the user wants to remove books from the X4 (CrossPoint firmware)
and, optionally, the matching books from the Calibre library.

### Ground rules

- **Never delete without explicit approval.** Before every deletion, list the
  exact paths (device) or IDs and titles (Calibre), state the total size, say
  what stays, and wait for a clear yes. A selection like "delete 3 and 5" is
  not approval of the exact list; show the list and ask again.
- Device deletions are permanent. Calibre removals go to Calibre's trash and
  can be restored from the GUI.
- Read-only exploration (listing, matching) needs no approval.
- Don't write book titles, the device IP or serial, or folder names into
  committed files, memory or commit messages.

### 1. Reach the device

1. User opens **File Transfer → Join Network** on the X4; the screen shows the
   device's IP.
2. Check it: `curl -sS -m 8 -o /dev/null -w '%{http_code}\n' http://<ip>/`
   should return `200`. `crosspoint.local` may resolve but `curl` can time out
   on it, so prefer the IP.
3. The web UI is at `http://<ip>/files`. It has no auth: trusted networks only.

### 2. List what is on the device

Use `bin/crosspoint tree <path>` (set `CROSSPOINT_HOST` to the IP). It wraps
the web UI's own JSON API, no browser needed:

- `GET /api/files?path=<url-encoded path>` returns
  `[{"name", "size", "isDirectory", "isEpub"}, ...]` for one folder.
- Hidden folders such as `.crosspoint` (settings, reading cache) are not
  listed. Leave them alone unless the user asks; removing them resets the
  reader.

Show the user a numbered table (name, size), grouped by folder, and call out
empty folders separately. Double-check the table against the raw listing
before presenting it, so nothing is left out.

### 3. Delete on the device

`bin/crosspoint rm [-r] <path>...` does all of the below and prompts before
deleting; pipe `y` into it only after the user approved that exact list.

- `POST /delete`, `Content-Type: application/x-www-form-urlencoded`,
  body `paths=<url-encoded JSON array of absolute paths>`. Returns `200` and
  `All items deleted successfully`.
- Folders must be empty first: delete the files, re-list to confirm the folder
  is empty, then delete the folder.
- Before posting, re-list and assert each path still exists and that each
  folder holds exactly what was shown to the user.
- Afterwards, re-list and report what was deleted and what remains.
- Deleting through the web server also clears CrossPoint's cache for those
  books.

### 4. Remove the matching books from Calibre

1. Pick the library target the same way `bin/miniflux-digest` does: if the
   content server is listening on `CALIBRE_SERVER_PORT` (GUI open), use
   `http://localhost:<port>/#<Library_Name>`; otherwise the library path.
2. List: `calibredb list --with-library "$target" -f title,authors,timestamp --for-machine`.
3. Match each deleted device file to a Calibre book by title. Device file
   names are `<Title> - <Author>.epub`, inside Calibre-style folders; quotes
   and some punctuation (`'`, `"`, `+`, `:`) are changed or replaced with `_`
   in file names, so compare loosely and show uncertain matches separately.
4. Also offer the books behind any empty device folders that were deleted;
   they may still be in Calibre.
5. Show a table of Calibre IDs and titles, ask for approval, then
   `calibredb remove --with-library "$target" <id,id,...>`.
6. Re-list and confirm the IDs are gone and the book count dropped by the
   expected amount.

### 5. The other direction: remove from the device what Calibre no longer has

Books leave the Calibre library too: `bin/miniflux-digest` trashes digests
after `MINIFLUX_KEEP_DAYS`, and the user removes books by hand. Whenever the
device answers (`http://crosspoint.local/` or its IP, step 1), offer to
remove those books from the device as well:

1. List the Calibre library (step 4.2) and every EPUB on the device (step 2).
   Calibre-synced books live under a `calibre/content/` folder; digests,
   whose author is `calibre`, end up in a `calibre/` folder inside it.
2. Match device files to Calibre titles the same loose way as step 4.3. A
   device EPUB under the Calibre-synced folder with no matching Calibre book
   is a candidate. Leave files outside that folder alone; the user copied
   those over another way.
3. A book in Calibre's trash counts as removed, but say so: it can still be
   restored and sent again.
4. Show the candidates with path and size, say what stays, and ask for
   approval as in the ground rules. Then delete as in step 3, including
   folders left empty, but keep the Calibre-synced folder itself.

### 6. Send books without the Calibre GUI

The Calibre device plugin only runs inside the GUI and aborts a whole send
when one file already exists on the device. To send from the command line,
upload the EPUBs straight from the library folder:
`bin/crosspoint put <device folder> <library>/<author>/<book (id)>/*.epub`.
It skips names already on the device and checks each upload's size. Use the
folder the plugin uses for that author, so later GUI syncs find the same
names. Uploading changes nothing on the device that was there, so it needs
no approval.

### 7. Device settings

When the user changes a reader setting on purpose (on the device, its web
page, or `POST /api/settings` with `{"<key>": <index or 0/1>}`), run
`crosspoint settings save <key>` so `crosspoint-settings.json` remembers it. After a wipe or a firmware
update, `crosspoint settings apply` restores them. Never save text settings
(logins, URLs, headers); the tool refuses them.

### 8. Wrap up

Remind the user to leave File Transfer on the device so the web server stops.
