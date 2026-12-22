#!/usr/bin/env python3
"""Counts how many of the links in your own evidence logs are on the daily abuse.ch list. Run it on your own computer
with your own key; it prints counts only and stores nothing (no hosts, no links, no names).

    LINKGUARD_KEY=your-key python3 tools/linkguard_count.py evidence1.jsonl evidence2.jsonl ...

Uses the same reading and matching code as SpamGuard's LinkGuard page, so the numbers say what the page would have shown."""
import json
import os
import sys
import tempfile
import time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import spamguard as sg


def main(paths):
    key = os.environ.get("LINKGUARD_KEY", "").strip()
    if not key or not paths:
        sys.exit("usage: LINKGUARD_KEY=... linkguard_count.py LOG.jsonl [LOG.jsonl ...]")
    lg = sg.LinkGuard(tempfile.mkdtemp(prefix="lgcount-"), key, os.environ.get("LINKGUARD_URL", sg.LINKGUARD_URL), download=False)
    if not lg.refresh():
        sys.exit(f"The list could not be downloaded ({lg.last_error}). Check the key and the internet connection.")
    seen, msgs, with_link, hosts, listed_hosts, listed_msgs, unable = set(), 0, 0, set(), set(), 0, 0
    for p in paths:
        with open(p, errors="replace") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("type") != "msg" or r.get("channel") != "Public":
                    continue
                k = (r.get("packet") or "", r.get("text") or "")
                if k in seen:
                    continue
                seen.add(k)
                msgs += 1
                links = sg.lg_links(str(r.get("text") or ""))
                if not links:
                    continue
                with_link += 1
                hit = False
                for lk in links:
                    if lk is None:
                        unable += 1
                        continue
                    hosts.add(lk[0])
                    if lg.judge(lk) == "listed":
                        listed_hosts.add(lk[0])
                        hit = True
                listed_msgs += hit
    print(f"List downloaded: {lg.meta['entries']} links, {time.strftime('%Y-%m-%d %H:%M', time.gmtime())} UTC")
    print(f"Public channel messages read: {msgs}")
    print(f"Messages containing a link: {with_link}")
    print(f"Distinct hosts in those links: {len(hosts)}")
    print(f"Links that could not be read with certainty: {unable}")
    print(f"Messages with a link that is on the list today: {listed_msgs}")
    print(f"Distinct hosts on the list: {len(listed_hosts)}")
    print("Note: the list holds links that are online now, so older messages can only match if the link is still up.")
    lg.forget()


if __name__ == "__main__":
    main(sys.argv[1:])
