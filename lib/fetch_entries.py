"""Fetch entries newer than the last digest from the configured Miniflux feeds.

Usage: fetch_entries.py STATE_FILE OUT_DIR

Writes OUT_DIR/entries.json (for the recipe) and OUT_DIR/last-entry-id (for the
wrapper to save once the EPUB is in Calibre), and prints the entry count.
Read/unread status in Miniflux is ignored and never changed.
"""
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen

PAGE = 100   # entries asked per feed

base = os.environ['MINIFLUX_URL']
feed_ids = [f.strip() for f in os.environ.get('MINIFLUX_FEED_IDS', '').split(',') if f.strip()]
initial_days = int(os.environ.get('MINIFLUX_INITIAL_DAYS', '7'))
max_entries = int(os.environ.get('MINIFLUX_MAX_ENTRIES', '100'))
# Skip entries whose text is shorter than this, e.g. link-only posts or
# tweets the crawler could not extract. They still count as sent.
min_chars = int(os.environ.get('MINIFLUX_MIN_CHARS', '0'))
# Skip entries published longer ago than this. A newly subscribed feed's whole
# backlog gets fresh entry IDs, so without this it would all land in the next
# digest. They still count as sent.
max_age_days = int(os.environ.get('MINIFLUX_MAX_AGE_DAYS', '14'))

# Boilerplate Stratechery's feed wraps around posts: paywall pitch after the
# teaser, "Presented by" sponsor, share links, sidebar, audio player. Each
# TAIL_CUTS match drops everything from there onward; no-ops for other feeds.
PAYWALL = r'(?:<hr\s*/?>\s*)?(?:<h1>.{0,3000}?</h1>)?<p><strong>Subscribe to Stratechery Plus for full access'
# A paywalled post with less text than this left is only a teaser: skip it,
# or the digest fills up with one-line sections. It still counts as sent.
TEASER_CHARS = 500
TAIL_CUTS = [
    PAYWALL,
    r'<hr\s*/?>\s*<p>Presented by</p>',
    r'<h3>Share</h3>',
    r'<aside\b',
]
HEAD_JUNK = [
    r'<p><strong>Listen to this (?:<strong>)?post(?:</strong>)?:</strong></p>',
    r'<p>As a reminder, all Stratechery content, including interviews, is available as a podcast;.*?</p>',
    r'<p><audio\b[^>]*></audio></p>',
    r'<a [^>]*>Log in to listen</a>',
]


# "This Week in Stratechery" (titled e.g. "2026.49: ...") recaps the week's
# posts, which are in the same digest already.
WEEKLY_TITLE = r'\d{4}\.\d+: '


def is_weekly_recap(e):
    return (e['url'].startswith('https://stratechery.com/')
            and re.match(WEEKLY_TITLE, e['title']) is not None)


def text_len(html):
    return len(re.sub(r'<[^>]+>', '', html).strip())


def is_teaser(html):
    m = re.search(PAYWALL, html, re.S)
    return bool(m) and text_len(clean(html)) < TEASER_CHARS


def clean(html):
    for pat in TAIL_CUTS:
        m = re.search(pat, html, re.S)
        if m:
            html = html[:m.start()]
    for pat in HEAD_JUNK:
        html = re.sub(pat, '', html)
    return html


token = open(os.path.expanduser('~/.config/miniflux-token')).read().strip()
state_file, out_dir = sys.argv[1:]

try:
    last_id = int(open(state_file).read())
    since = f'after_entry_id={last_id}'
except FileNotFoundError:
    # First run: no backlog dump, only the last few days.
    since = f'after={int(time.time()) - initial_days * 86400}'

entries = []
cutoff = None
for fid in feed_ids:
    url = (f'{base}/v1/feeds/{fid}/entries?status=unread&status=read'
           f'&order=id&direction=asc&limit={PAGE}&{since}')
    page = json.load(urlopen(Request(url, headers={'X-Auth-Token': token}), timeout=30))['entries']
    entries += page
    if len(page) == PAGE:
        # This feed has more entries above its last id; anything from other
        # feeds past that id must wait too, or the saved id would skip them.
        cutoff = min(cutoff or page[-1]['id'], page[-1]['id'])

entries.sort(key=lambda e: e['id'])
entries = [e for e in entries if cutoff is None or e['id'] <= cutoff][:max_entries]

if entries:
    with open(os.path.join(out_dir, 'last-entry-id'), 'w') as f:
        f.write(str(entries[-1]['id']))
entries = [e for e in entries if not is_teaser(e['content']) and not is_weekly_recap(e)]
for e in entries:
    e['content'] = clean(e['content'])
entries = [e for e in entries if text_len(e['content']) >= min_chars]
oldest = datetime.now(timezone.utc) - timedelta(days=max_age_days)
entries = [e for e in entries if datetime.fromisoformat(e['published_at']) >= oldest]

with open(os.path.join(out_dir, 'entries.json'), 'w') as f:
    json.dump(entries, f)
print(len(entries))
