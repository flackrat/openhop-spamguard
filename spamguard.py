#!/usr/bin/env python3
# SpamGuard: channel-spam protection for openHop repeaters.
# Copyright (c) 2026 Flackrat. https://github.com/flackrat/openhop-spamguard
#
# This program is free software: you can redistribute it and/or modify it under the terms of the
# GNU Affero General Public License as published by the Free Software Foundation, either version 3
# of the License, or (at your option) any later version. It is distributed WITHOUT ANY WARRANTY;
# see the GNU Affero General Public License (the LICENSE file) for details.
"""
openHop SpamGuard v5 - offline channel-spam protection for openHop Repeater.

Runs on the same Pi as openHop. No internet connection needed.

It reads received packets from openHop's local API, decrypts channel messages
for channels it knows, works out what is spam, and writes ordinary openHop
policy rules (named "spamguard:...") that stop your repeater forwarding it.
Rules are applied live and expire on their own when the spam stops.

The web page (default http://<pi>:8091/) has a simple view for day-to-day use
and an Advanced view with every setting explained.

Needs: Python 3.9+, pycryptodome and PyYAML (both already in openHop's venv).
"""
from __future__ import annotations

import warnings
import argparse
import base64
import collections
import statistics
import glob
import secrets
import shutil
import signal
import socket
import subprocess
import copy
import difflib
import zlib
import gzip
import hashlib
import hmac
import ipaddress
import calendar
import datetime
import json
import math
import random
import logging
import os
import re
import threading
import struct
import platform
import sys
import time
import unicodedata
import urllib.error
import urllib.request
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Optional

try:
    import yaml  # type: ignore
except ImportError:  # pragma: no cover
    yaml = None

try:
    from Crypto.Cipher import AES  # nosec B413
except ImportError:  # pragma: no cover
    try:
        from Cryptodome.Cipher import AES  # the same library packaged as pycryptodomex (Debian, Ubuntu)
    except ImportError:
        AES = None

try:
    from Crypto.Signature import eddsa as _eddsa  # nosec B413
except ImportError:  # pragma: no cover
    try:
        from Cryptodome.Signature import eddsa as _eddsa
    except ImportError:
        _eddsa = None

VERSION = "6.65.0"
# FloodGuard's own version: it ships inside SpamGuard (one plugin, one release number for installs and updates),
# but has its own history in the changelog. It only goes up when FloodGuard itself changes.
FLOODGUARD_VERSION = "1.7.4"
UPDATE_REPO = "flackrat/openhop-spamguard"  # where updates come from (owner/name on GitHub)
log = logging.getLogger("spamguard")

PAYLOAD_TYPE_GRP_TXT = 5
PAYLOAD_TYPE_ADVERT = 4
ROUTE_TRANSPORT_FLOOD, ROUTE_FLOOD = 0, 1    # MeshCore route types; 2 and 3 are direct (routed)
RULE_PREFIX = "spamguard:"
RULE_ID_BASE = 9000
PUBLIC_CHANNEL_KEY = "8b3387e9c5cdea6ac9e5edbaa115cd72"
ALL_CHANNELS = "*"   # a block you chose to apply on every channel SpamGuard reads
PERMANENT_SECONDS = 10 * 365 * 86400
# Symbols people almost never type in chat but random keyboard junk nearly always contains (checked against
# every evidence log: about 21,500 messages). The standing junk block holds Public messages with any of them
# from names SpamGuard doesn't know. '|' is left out: bots and route replies use it all the time. '^' is left out
# too: people write "^ this", and a reply to a spammer whose name has one carries it in the @[name]. The invisible
# zero-width space, non-joiner, byte-order mark and Mongolian vowel separator are in: sprinkled through a message
# they make every copy different to a text rule, and no one in the logs used them (the word joiner U+2060 and
# the emoji joiner U+200D are left out: kaomoji and emoji use them).
JUNK_CHARS = ("{", "}", "`", "\\", "\u200b", "\u200c", "\ufeff", "\u180e")
# More invisible characters (soft hyphen, combining grapheme joiner, invisible maths operators, Hangul fillers),
# added 16 Nov 2026: none in any evidence log (5,623 distinct messages to that date).
JUNK_CHARS = JUNK_CHARS + ("\u00ad", "\u034f", "\u2061", "\u2062", "\u2063", "\u2064", "\u3164", "\uffa0")
# The mark openHop puts where bytes aren't readable text: messages of raw bytes are full of it. In two weeks of real
# traffic (about 8,000 messages, 21 Nov 2026) no unknown name sent one in an ordinary message.
JUNK_CHARS = JUNK_CHARS + ("\ufffd",)
# Cyrillic and Greek letters that look like Latin ones. None in any evidence log to 16 Nov 2026. Held on Public from
# names SpamGuard doesn't know, with their own setting (someone writing in those alphabets is held too).
# How some companion apps mark a message they have packed into letters and symbols that only the same app can
# read. Every copy looks different, so it can't be counted or matched like ordinary text.
PACKED_MARKS = ("mct:", "mcmp2:", "mcmp3:")
LOOKALIKE_CHARS = ("\u0430", "\u0435", "\u043e", "\u0440", "\u0441", "\u0443", "\u0445", "\u0456",
                   "\u0410", "\u0412", "\u0415", "\u041a", "\u041c", "\u041d", "\u041e", "\u0420", "\u0421",
                   "\u0422", "\u0425", "\u03bf", "\u03b1", "\u03b5", "\u03c1")
# Symbols found in hundreds of keyboard-mashed throwaway names and in no known person's name in those logs.
# > = and £ added on 10 Nov 2026 (in 391 of 502 mashed names with the first five; the only other names using
# them were the spammers' own and one ordinary name, and known people pass first anyway).
JUNK_NAME_CHARS = ("$", "%", "<", ":", ";", ">", "=", "£")
# SpamGuard stops how spam is sent, not what people say. Blocks on message text can't last for ever,
# a text you block by hand must be long enough to be a spam message rather than a word or a name, and it
# never stops people SpamGuard knows (they are only ever de-duplicated or slowed when they repeat).
TEXT_BLOCK_MAX_SECONDS = 7 * 86400
MANUAL_TEXT_MIN_CHARS = 12
HERE = os.path.dirname(os.path.abspath(__file__))

# --------------------------------------------------------------------------- settings
# Every tunable setting, with the wording shown on the web page.
# preset=True means the Sensitivity choice (relaxed / balanced / strict) sets it.
SETTINGS_META: list[dict] = [
    # -- Repeater (first hop) blocking
    {"key": "enable_hop_rules", "risk": "Turning this off means a spammer who keeps changing names and wording can only be caught by text rules, so more spam gets through. While on, everyone whose channel messages start at a blocked repeater is blocked too, including genuine users who rely on that repeater.", "group": "Blocking by source repeater", "type": "bool",
     "label": "Block spam at its source repeater",
     "help": "When a lot of spam enters the mesh through one repeater, block channel messages that start at that repeater."},
    {"key": "hop_match_mode", "risk": "'Passing through' choices also hold newcomers whose long route merely crosses that repeater. 'Anything passing through' blocks known people too. 'Only routes already seen' misses a lot of spam.", "group": "Blocking by source repeater", "type": "choice",
     "choices": [["starts_known", "Messages that start there, except people it knows (recommended)"],
                 ["contains_known", "Anything passing through, except people it knows"],
                 ["exact_paths", "Only routes already seen starting there"],
                 ["contains", "Anything passing through"]],
     "label": "How to block a repeater",
     "help": "'Messages that start there' holds only messages whose route begins at the repeater, which is where the spam comes in, and lets known names through. 'Passing through' also holds messages that merely cross it on a longer route."},
    {"key": "hop_random_senders", "risk": "Lower = blocks a spam repeater sooner, but a repeater used by a couple of people with code-like names (e.g. Q0ABC123) could get blocked. Higher = more spam gets out before the block starts.", "group": "Blocking by source repeater", "type": "int", "min": 1, "max": 100,
     "preset": True, "label": "Random-looking names before blocking",
     "help": "Block a repeater after this many different made-up looking names (like UD6DWREK) arrive through it within the time set under How far back to count."},
    {"key": "hop_new_senders", "risk": "Lower catches them sooner, but a busy event can trigger a block. Raise it if you host events.", "group": "Blocking by source repeater", "type": "int", "min": 2, "max": 200,
     "preset": True, "label": "Brand-new names before blocking",
     "help": "Block a repeater after this many never-seen names arrive through it in the counting window. Catches spammers using realistic names."},
    {"key": "hop_campaign_senders", "risk": "Lower = quicker to block a repeater carrying a spam campaign, but a few people forwarding the same news (e.g. a road closure) through one repeater could trigger it.", "group": "Blocking by source repeater", "type": "int", "min": 2, "max": 100,
     "preset": True, "label": "Spam-campaign senders before blocking",
     "help": "Block a repeater after this many different names send near-identical messages through it."},
    {"key": "hop_random_senders_long", "risk": "Lower = catches slow, drip-fed spam, but over a longer time a handful of genuine code-like names on a busy repeater can add up and trigger a block.", "group": "Blocking by source repeater", "type": "int", "min": 2, "max": 500,
     "preset": True, "label": "Slow spam: made-up names over a longer time",
     "help": "Catches a spammer who posts slowly to stay under the limits: block after this many made-up looking names within the longer time set under Timing."},
    {"key": "auto_lockdown", "group": "Blocking by source repeater", "type": "bool",
     "risk": "Newcomers are held for those 15 minutes too.",
     "label": "Short automatic lockdown during a big flood",
     "help": "When made-up names flood in through many repeaters at once, only known people get through for 15 minutes, then it stops by itself."},
    {"key": "enable_rotation_guard", "group": "Blocking by source repeater", "type": "bool",
     "risk": "A brand-new genuine repeater in the same spot is blocked until it builds history or you allow it.",
     "label": "Catch a spam repeater that keeps changing its identity",
     "help": "Catches a spam repeater that keeps changing its ID: when many unknown first repeaters send spam through the same next repeaters, unknown ones there are blocked and known ones still get through."},
    {"key": "rotate_first_hops", "group": "Blocking by source repeater", "type": "int", "min": 2, "max": 50,
     "preset": True, "risk": "Lower reacts sooner but new genuine repeaters could trigger it. Higher lets more spam through first.",
     "label": "New repeaters before an identity-changing block",
     "help": "How many never-seen first repeaters must send spam through one route before it counts as one spammer changing identity."},
    {"key": "hop_prefer_route", "group": "Blocking by source repeater", "type": "bool",
     "risk": "On, spam on the repeater's other routes isn't stopped by this block. Off, the whole repeater is blocked (known people still get through).",
     "label": "Block just the route when new names nearly all use one",
     "help": "When the only sign is brand-new names and at least 80% started on one route, block that route instead of the whole repeater."},
    {"key": "route_surge", "group": "Blocking by source repeater", "type": "bool",
     "risk": "A suggestion costs nothing until accepted. Off, a name-changing spammer on one route is only caught if you block it yourself.",
     "label": "Suggest blocking a route that suddenly carries lots of new names",
     "help": "When many brand-new names all start on the same first two repeaters within half an hour, SpamGuard suggests blocking that route for a while. Known people still get through."},
    {"key": "route_surge_names", "group": "Blocking by source repeater", "type": "int", "min": 3, "max": 100,
     "preset": True, "risk": "Lower = notices a surge sooner, but a busy event with lots of newcomers on one route could trigger a suggestion (or a block, if you turned on automatic route blocks). Higher = slower to notice.",
     "label": "New names on one route before suggesting a block",
     "help": "How many brand-new names must start on the same first two repeaters within half an hour before SpamGuard suggests blocking that route."},
    {"key": "route_surge_ttl", "preset": True, "group": "Blocking by source repeater", "type": "int", "min": 600, "max": PERMANENT_SECONDS, "unit": "s",
     "risk": "Longer = a spammer who pauses and returns is still held, but a genuine newcomer on that route is held longer. Shorter = mistakes clear sooner.",
     "label": "Route blocks from a suggestion last for",
     "help": "How long a route block lasts when you accept a suggestion, or when SpamGuard applies one itself. After it ends, a continuing surge is spotted again."},
    {"key": "type_surge", "group": "Blocking by source repeater", "type": "bool",
     "risk": "A suggestion costs nothing until accepted. Off, such floods are only slowed by FloodGuard.",
     "label": "Suggest holding a flood of requests or group data from one repeater",
     "help": "When one repeater suddenly carries most of the flooded requests, anonymous requests or group data, SpamGuard suggests holding that type from it for a while. Channel and direct messages are never held by this."},
    {"key": "type_surge_packets", "group": "Blocking by source repeater", "type": "int", "min": 10, "max": 1000,
     "preset": True, "risk": "Lower = notices a flood sooner, but a busy moment from one genuine repeater (for example an app polling for telemetry) could trigger a suggestion. Higher = slower to notice.",
     "label": "Flooded packets from one repeater before suggesting a hold",
     "help": "How many flooded requests, anonymous requests or group data packets must arrive through the same first repeater within 10 minutes, and make up most of that kind of packet, before SpamGuard suggests holding them."},
    {"key": "type_auto", "group": "Blocking by source repeater", "type": "bool",
     "risk": "A genuine app asking for telemetry through that repeater is held until the hold ends.",
     "label": "Hold a flood of requests or group data automatically",
     "help": "Applies the request or group data hold without asking, at most three at a time. Each is listed under Blocks and can be removed in one tap."},
    {"key": "route_auto", "group": "Blocking by source repeater", "type": "bool",
     "risk": "A genuine newcomer on that route is held until the block ends. Known people always get through.",
     "label": "Block a surging route automatically",
     "help": "Applies route blocks without asking, at most three at a time. Each is listed under Blocks and can be removed in one tap."},
    {"key": "route_memory_days", "group": "Blocking by source repeater", "type": "int", "min": 1, "max": 60, "unit": "days",
     "risk": "Shorter = repeaters that only talk occasionally are forgotten and may be treated as unknown during a rotation block. Longer = slightly more memory and disk use.",
     "label": "Remember normal routes for",
     "help": "How long SpamGuard remembers which repeaters normally send traffic, used to tell genuine repeaters from a spammer's changing identities."},
    # -- FloodGuard: airtime floods of any packet type (not just channel messages)
    {"key": "floodguard", "group": "FloodGuard", "type": "bool",
     "risk": "During a flood, long-distance flood packets may miss this repeater for a few minutes. Direct messages and known people's channel messages always get through.",
     "label": "FloodGuard: contain floods when the radio gets too busy",
     "help": "Contains floods of any packet type, even encrypted ones, by watching how busy the radio is. When flood traffic keeps it busier than the limit below, flood packets that have come further than normal aren't passed on, tightening step by step and lifting once quiet. It learns this repeater's traffic for three days first."},
    {"key": "flood_busy_percent", "group": "FloodGuard", "type": "int", "min": 5, "max": 90, "unit": "%",
     "risk": "Lower steps in sooner but a busy evening could trigger it. Higher waits for a bigger flood.",
     "label": "Step in when the radio is busier than",
     "help": "How much of five minutes the radio spends receiving or sending, counted only when most of it is flood traffic. Learnt as about twice this repeater's normal busy hour."},
    {"key": "flood_hop_floor", "group": "FloodGuard", "type": "int", "unit": "hops", "min": 2, "max": 32,
     "risk": "Lower = a flood is squeezed harder, but more genuine traffic from further away misses this repeater while it lasts. Higher = gentler, but a flood with short routes isn't contained.",
     "label": "Never limit flood packets to fewer hops than",
     "help": "FloodGuard starts just above the longest routes it normally hears and tightens two hops at a time while the radio stays busy, but never below this."},
    {"key": "flood_calm_minutes", "group": "FloodGuard", "type": "int", "min": 2, "max": 120, "unit": "min",
     "risk": "Shorter = genuine long-distance traffic comes back sooner, but a flood that pauses and restarts gets a few minutes through each time. Longer = steadier during on-off floods.",
     "label": "Lift once the radio has been quiet for",
     "help": "The limit is removed when the radio has been well below the busy level for this long."},
    {"key": "flood_max_unscoped", "group": "FloodGuard", "type": "int", "unit": "hops", "min": 0, "max": 64,
     "risk": "Distant senders without a region can't reach past this repeater. 0 turns it off.",
     "label": "Most hops for flood packets with no region (0 = off)",
     "help": "Like MeshCore's flood.max.unscoped: packets with no region that have had this many hops are dropped, busy or not. Learnt between 16 and 32 hops. openHop's own max flood hops also applies."},
    {"key": "flood_max_advert", "group": "FloodGuard", "type": "int", "unit": "hops", "min": 0, "max": 64,
     "risk": "Distant nodes may not appear on maps or contact lists beyond this repeater. 0 turns it off.",
     "label": "Most hops for adverts (0 = off)",
     "help": "Like MeshCore's flood.max.advert: adverts that have had this many hops are dropped, busy or not. Learnt between 6 and 16 hops. openHop's own max flood hops also applies."},
    {"key": "drop_damaged", "group": "FloodGuard", "type": "bool",
     "risk": "A private channel sharing Public's one-byte code would also look damaged here. Other repeaters aren't affected.",
     "label": "Don't pass on damaged copies of Public messages",
     "help": "Stops this repeater passing on Public packets whose check fails (copies damaged by radio errors), in Protect mode. Good messages, direct messages and your own are untouched. Needs the openHop rule-check fix."},
    {"key": "interference_watch", "group": "FloodGuard", "type": "bool",
     "risk": "Off, a repeater that has gone half-deaf can go unnoticed for days.",
     "label": "Watch for interference on the channel",
     "help": "Learns this site's normal channel noise and tells you when it stays well above it, such as a faulty transmitter or jamming. Each episode is recorded with times and levels, the evidence a regulator asks for."},
    {"key": "interference_db", "group": "FloodGuard", "type": "int", "min": 3, "max": 40, "unit": "dB",
     "risk": "Lower = reports smaller rises, which weather, nearby electronics or a change of antenna can also cause. Higher = only strong interference is reported.",
     "label": "Report noise this far above normal",
     "help": "How much the noise on the channel has to rise above this site's normal level, for five minutes, before it counts as interference. Each 6 dB roughly halves how far away this repeater can hear."},
    # -- Privacy
    {"key": "wardrive_block", "group": "Privacy", "type": "bool",
     "risk": "This repeater disappears from wardriving coverage maps. Your own companions' pings still go out.",
     "label": "Don't repeat wardriving pings",
     "help": "Wardriving apps like MeshMapper map repeaters by logging which ones echo their GPS pings. On, this repeater still hears the pings but doesn't repeat them. Nothing else is affected."},
    {"key": "evidence_log", "group": "Evidence log", "type": "bool",
     "risk": "Stores names and text on the Pi for the days below. Use the scrambled download when sharing: it hides people's names and private channels' names. Channel keys are never in either download.",
     "label": "Keep an evidence log",
     "help": "Records every channel message SpamGuard reads, what it did and your labels, for review or replaying against other settings."},
    {"key": "evidence_days", "group": "Evidence log", "type": "int", "min": 1, "max": 30, "unit": "days",
     "risk": "Longer = more history for tuning, but more of people's messages kept on the Pi (about 1-3 MB per busy day).",
     "label": "Keep the evidence log for",
     "help": "Older days are deleted automatically."},
    {"key": "bot_channel_guard", "group": "Blocking by message text", "type": "choice",
     "choices": [["ask", "Ask before blocking there (recommended)"], ["never", "Never block there"], ["off", "Treat them like any other channel"]],
     "risk": "Blocking on a bot, weather, news or test channel can stop the bots and services people rely on.",
     "label": "Bot and test channels",
     "help": "Channels whose name suggests bots, tests, weather or news, or where a few names send most of the messages. They get bot-safe protection (links, junk and copied names blocked; bots left alone). Full blocking there asks first, or is never allowed."},
    {"key": "channel_discovery", "group": "Privacy", "type": "bool",
     "risk": "Off: only the channels SpamGuard reads are counted.",
     "label": "Find and rank busy channels",
     "help": "Counts messages on every channel heard, and names #hashtag channels that people mention or that are well known. Messages on channels you haven't chosen aren't logged or blocked. Kept for 30 days: message counts and how many names sent them. To count names, today's senders get a short code that changes every day and can't be matched across channels; it is deleted when the day ends."},
    {"key": "review_missed", "group": "Evidence log", "type": "bool",
     "risk": "On: more to answer, most of it ordinary chat. Off: those messages are still listed under Missed spam.",
     "label": "Ask me about messages that looked like spam but went out",
     "help": "Messages already sent on can't be called back, so answering them only teaches SpamGuard. Off by default: they stay under Missed spam for a glance, and To review keeps held messages plus any with a link or garbled text."},
    {"key": "level_preview", "group": "Evidence log", "type": "bool",
     "risk": "Uses a few minutes of the Pi's spare time each day.",
     "label": "Work out what each protection level would have held",
     "help": "Once a day, replays the last two days at eleven protection levels so the Overview can show what each would have held. Changes nothing."},
    {"key": "max_paths_per_hop", "risk": "Higher = more routes blocked for a stubborn spammer, but more rules for openHop to check on every message. Lower = once the limit is hit, new routes from that repeater are not blocked.", "group": "Blocking by source repeater", "type": "int", "min": 1, "max": 500,
     "label": "Most routes to learn per repeater",
     "help": "Upper limit on exact routes remembered for one blocked repeater."},
    # -- Text blocking
    {"key": "enable_text_rules", "risk": "Turning this off leaves only repeater blocks and the copy and repeat checks, so spam from a new location gets through until its repeater is detected. While on, a genuine message that several people repeat can be blocked.", "group": "Blocking by message text", "type": "bool",
     "label": "Block spam campaigns by their text",
     "help": "When several different names send the same or very similar message, block that text from everyone."},
    {"key": "text_distinct_senders", "risk": "Lower (2) = blocks a campaign after just two names, but two people sending the same genuine message (a net check-in, a forwarded alert) will get it blocked. Higher = more spam copies get through first.", "group": "Blocking by message text", "type": "int", "min": 2, "max": 50,
     "preset": True, "label": "Senders before a text is blocked",
     "help": "How many different names must send the same or similar message before it is treated as a spam campaign."},
    {"key": "similarity", "risk": "Lower catches reworded spam but may group similar genuine messages, like bot replies. Higher is easier to dodge.", "group": "Blocking by message text", "type": "int", "min": 30, "max": 100, "unit": "%",
     "preset": True, "label": "How similar counts as 'the same'",
     "help": "Messages this similar are grouped, so added words, capitals or look-alike letters don't dodge the filter. 100% means identical only."},
    {"key": "public_bots", "group": "Blocking by message text", "type": "bool",
     "risk": "A bot using a format SpamGuard doesn't recognise gets through. A person who types a bot command or signal report on Public is stopped too.",
     "label": "Keep bots off the Public channel",
     "help": "Public is meant for people. Bot-style messages there (commands and automatic signal reports) are counted with the airtime they used and not passed on. Other channels are never touched."},
    {"key": "public_bots_log_only", "group": "Blocking by message text", "type": "bool",
     "risk": "On: counting only. Off: those messages on Public are no longer passed on.",
     "label": "Bots on Public: count only, don't stop",
     "help": "Turn this on to only count bot messages on Public without stopping them."},
    {"key": "min_rule_chars", "risk": "Lower = rules can be built from shorter shared text (helps with heavily varied spam), but a short rule such as 'the meeting' could block genuine messages containing it. Higher = safer, but heavily varied spam may not produce a rule at all.", "group": "Blocking by message text", "type": "int", "min": 8, "max": 80,
     "label": "Shortest text a block may match",
     "help": "A text rule must match at least this many characters, so it never blocks something short and common."},
    # -- Duplicate suppression
    {"key": "dedupe_enabled", "risk": "Several people forwarding the same alert, or a repeated net call, only has the first copy passed on.", "group": "Copies and repeats", "type": "bool",
     "label": "Only let the first copy of a message through",
     "help": "After a long message is seen, the same text from anyone else is held for a while. Stops a spammer repeating himself under new names."},
    {"key": "dedupe_seconds", "risk": "Longer = repeats are blocked for longer, but genuine people re-asking the same question later are blocked for longer too. Shorter = a spammer can wait it out and repeat the message.", "group": "Copies and repeats", "type": "int", "min": 30, "max": 86400, "unit": "s",
     "preset": True, "label": "Block copies for",
     "help": "How long the same text stays blocked after it is first seen."},
    {"key": "dedupe_min_chars", "risk": "Lower = more messages are treated as copies, catching shorter spam, but everyday phrases like 'Is anyone receiving me?' may only get through once per period. Higher = everyday chat is safer, short spam is not de-duplicated.", "group": "Copies and repeats", "type": "int", "min": 5, "max": 150,
     "preset": True, "label": "Only for messages at least this long",
     "help": "Messages shorter than this are never treated as copies, so 'Morning all' or 'Anyone about?' are safe."},
    {"key": "text_rule_chars", "risk": "Shorter = harder for the spammer to dodge by editing the message, but more chance of matching a genuine message that shares that wording. Longer = more precise, but small edits can dodge it.", "group": "Copies and repeats", "type": "int", "min": 5, "max": 150,
     "label": "How much of a message a copy block matches",
     "help": "How much of a message a duplicate rule matches, so small edits don't get round it."},
    {"key": "repeat_guard", "group": "Copies and repeats", "type": "bool",
     "risk": "Turned off, one name can post the same line over and over and it all goes out, because SpamGuard never blocks a person for what they say.",
     "label": "Stop one name repeating the same message",
     "help": "When the same name sends the same message again and again in a short time, further copies of that message from that name are not passed on for a while. Their first copies, and anything new they say, still go out."},
    {"key": "quick_resend", "group": "Copies and repeats", "type": "bool",
     "risk": "Turned off, an accidental double send goes out twice and uses the airtime twice, and the Overview does not count it.",
     "label": "Count accidental double sends",
     "help": "When one name sends exactly the same message again within under a minute, it is counted as a resend with the airtime it used, and the Overview says so. Nothing is held unless you turn on the experimental hold. The first copy always goes out."},
    {"key": "quick_resend_seconds", "group": "Copies and repeats", "type": "int", "min": 10, "max": 59, "unit": "s",
     "risk": "Longer = more genuine second tries are counted as resends. Shorter = slower double sends are missed.",
     "label": "A resend is the same message within",
     "help": "How soon after the first copy an identical message from the same name counts as an accidental resend."},
    {"key": "name_budget", "group": "Copies and repeats", "type": "bool",
     "risk": "Turned off, one name can send a stream of different short messages and nothing counts them, because each one is new.",
     "label": "Hold a name that sends far more than anyone normally does",
     "help": "When one name sends more messages on a channel in ten minutes than the limit below, whatever they say, everything from that name on that channel is held for a while. The limit sits well above a lively conversation."},
    {"key": "name_budget_max", "group": "Copies and repeats", "type": "int", "preset": True, "min": 6, "max": 60,
     "risk": "Lower = a burst is held sooner, but a very chatty person may be held too. Higher = more gets through before it is held.",
     "label": "Messages from one name in ten minutes before it is held",
     "help": "Counted per channel. Regulars rarely send more than 7 in ten minutes, even in a busy conversation."},
    {"key": "link_campaign", "group": "Known people", "type": "bool",
     "risk": "Turned off, several new names posting links to the same site, a different link each time, are never counted together.",
     "label": "Hold links to a site that several new names are posting",
     "help": "When several names SpamGuard doesn't know post links to the same website within an hour, links to that site are held from names it doesn't know for a while. People it knows still get through."},
    {"key": "link_campaign_names", "group": "Known people", "type": "int", "preset": True, "min": 2, "max": 10,
     "risk": "Lower = a link campaign is held sooner, but a few newcomers sharing the same popular site may be held too.",
     "label": "New names linking to one site in an hour before it is held",
     "help": "Only names SpamGuard doesn't know count."},
    {"key": "imposter_guard", "group": "Known people", "type": "bool",
     "risk": "Turned off, during spam anyone can post under a known name and be let through. On, a known person who has genuinely moved may be held for a while during spam.",
     "label": "During spam, hold a known name that arrives the way the spam does",
     "help": "Names can be copied. While spam is being stopped, a known name arriving through the same repeater the spam is coming in by, one it has never been heard through before, is held from there for a while. Their usual way in still works."},
    {"key": "replay_guard", "group": "Copies and repeats", "type": "bool",
     "risk": "Off, broken devices can flood the channel with old messages. On, someone with a badly wrong clock repeating a long message may have the repeat held.",
     "label": "Stop old messages being sent again (replays)",
     "help": "Some devices resend old channel messages later, with a wrong clock or a cut-short name. Further copies like that are held; the original and anything new still go out."},
    {"key": "signed_watch", "group": "Signed messages", "type": "bool",
     "risk": "Keeps only counts and short key ids. Nothing is held for being signed or not, except a name whose key you trust: without their signature it is treated as a stranger.",
     "label": "Count and check signed messages",
     "help": "Counts and checks signed channel messages against each sender's advertised key. When someone SpamGuard knows signs often, it suggests trusting their key; a correctly signed message from a trusted key is never treated as spam."},
    {"key": "repeat_max", "group": "Copies and repeats", "type": "int", "preset": True, "min": 2, "max": 20,
     "risk": "Lower = a repeated message is cut off sooner, but someone re-sending because nobody answered may hit it. Higher = more copies go out first.",
     "label": "Copies allowed before repeats are stopped",
     "help": "How many times one name can send the same message within the time below before further copies are stopped."},
    {"key": "repeat_window_seconds", "group": "Copies and repeats", "type": "int", "min": 60, "max": 7200, "unit": "s",
     "label": "Counted over",
     "help": "The time in which those copies are counted."},
    {"key": "repeat_block_seconds", "group": "Copies and repeats", "type": "int", "preset": True, "min": 300, "max": 86400, "unit": "s",
     "risk": "Longer = a persistent repeater stays quiet for longer. Shorter = they can start again sooner.",
     "label": "Stop further copies for",
     "help": "How long further copies of that message from that name are stopped."},
    {"key": "slow_repeat", "group": "Copies and repeats", "type": "bool",
     "risk": "Off, one name can repeat a long message all day. On, a genuine repeat over the limit is held for a few hours.",
     "label": "Stop slow repeating (the same message spread over hours)",
     "help": "Counts the same long message from one name across a day, so posting it every hour is caught too. The first few copies and anything new still go out."},
    {"key": "slow_repeat_max", "group": "Copies and repeats", "type": "int", "preset": True, "min": 2, "max": 20,
     "risk": "Lower = a repeated message is cut off sooner, but a notice that is genuinely re-posted a few times a day may be held. Higher = more copies go out first.",
     "label": "Copies allowed before slow repeats are stopped",
     "help": "How many times one name can send the same long message within the day before further copies are held."},
    {"key": "quick_resend_hold", "group": "Copies and repeats", "type": "bool",
     "risk": "Someone who genuinely retries inside the resend time is stopped too, even if the first copy didn't reach anyone. People SpamGuard knows are never stopped.",
     "label": "Stop repeat sends of the same message",
     "help": "Someone sends a message, doesn't see it, and sends it again within a minute. With this on, the repeat is not passed on, which saves airtime. The first copy is never stopped, and short messages are left alone. Needs the double-send count and the repeat guard to be on."},
    {"key": "slow_repeat_window_seconds", "group": "Copies and repeats", "type": "int", "preset": True, "min": 3600, "max": 172800, "unit": "s",
     "risk": "Longer = catches slower repeating, but a message re-posted once a day for a week is never counted against the daily limit anyway. Shorter = only quick repeating counts.",
     "label": "Counted over (slow repeats)",
     "help": "The time in which those copies are counted."},
    {"key": "slow_repeat_hold_seconds", "group": "Copies and repeats", "type": "int", "preset": True, "min": 900, "max": 86400, "unit": "s",
     "risk": "Longer = a persistent repeater stays quiet for longer. Shorter = a copy gets through sooner.",
     "label": "Hold further copies for (slow repeats)",
     "help": "How long further copies of that message from that name are held. While they keep repeating it, one copy gets through each time this period ends."},
    # -- Known people
    {"key": "known_min_msgs", "group": "Known people", "type": "int", "min": 1, "max": 20,
     "risk": "1 = names become known very quickly, which is easier to abuse. Higher = harder to fake, but genuine newcomers wait longer before they get through repeater blocks and lockdowns.",
     "label": "Genuine messages before a name counts as known",
     "help": "A name counts as known after this many genuine messages. Trusted names always count."},
    {"key": "known_min_minutes", "group": "Known people", "type": "int", "preset": True, "min": 0, "max": 10080, "unit": "min",
     "risk": "0 = a name can become known within minutes of first being heard, which is easy to abuse by posting a few harmless messages first. Longer = harder to fake, but genuine newcomers are treated as unknown for longer.",
     "label": "Time before a name counts as known",
     "help": "A name must also have been heard for at least this long, as well as sending enough genuine messages. Trusted names always count."},
    {"key": "known_days", "group": "Known people", "type": "int", "min": 1, "max": 365, "unit": "days",
     "risk": "Shorter = occasional users are forgotten and treated as unknown again. Longer = a longer list kept on the Pi and in openHop.",
     "label": "Remember known names for",
     "help": "A name is forgotten if it hasn't sent anything for this long."},
    {"key": "hold_links", "group": "Known people", "type": "choice",
     "choices": [["campaign", "While a spam campaign is under way (recommended)"], ["always", "Always"], ["off", "Never"]],
     "risk": "While on, a genuine first-time poster sharing a link is held too. 'Always' does this all the time; 'while a campaign is under way' only for an hour after spam campaign activity.",
     "label": "Hold links from names it doesn't know",
     "help": "Spammers often post links. When on, channel messages containing a link are blocked unless the sender is a known name."},
    {"key": "symbol_junk", "group": "Known people", "type": "bool",
     "risk": "A newcomer who types an unusual symbol (say, in code) or has one in their name can be held too, as can a recently known person. Other channels are untouched.",
     "label": "Hold keyboard-symbol junk on Public from names it doesn't know",
     "help": "Keyboard-mashed spam comes from a new name each time, so there is no second message to learn from. Messages or names with symbols people rarely use in chat are held on Public unless the sender is known. Works from the first message."},
    {"key": "lookalike_junk", "group": "Known people", "type": "bool",
     "risk": "A newcomer writing in Greek or Cyrillic, or replying to someone whose name uses those letters, is held on Public until SpamGuard knows them.",
     "label": "Hold disguised letters on Public from names it doesn't know",
     "help": "Copies of spam are sometimes disguised with letters from other alphabets that look like ordinary ones. Messages using them are held on Public unless the sender is known."},
    # -- Names
    {"key": "name_score_threshold", "risk": "Lower (1-2) = catches more made-up names, but more genuine names, such as callsigns with numbers or node names, may count as random and push their repeater towards a block. Higher = fewer false alarms, more spam names missed.", "group": "Sender names", "type": "int", "min": 1, "max": 6,
     "preset": True, "label": "How random a name must look",
     "help": "Names are scored 0-6 for looking machine-generated. "
             "Names at or above this score count as random. Lower = stricter."},
    {"key": "random_name_patterns", "risk": "A pattern that is too broad (e.g. any 8 letters) marks genuine people as random. Try new patterns in Monitor mode first.", "group": "Sender names", "type": "list",
     "label": "Extra name patterns (for experts)",
     "help": "Optional, for experts. One pattern (a regular expression) per line. Names matching any of these always count as random. Matching ignores case."},
    {"key": "detect_garbage", "risk": "Turning this off lets junk-text floods through until other signs catch up. While on, a newcomer whose message is genuinely garbled could be counted as spam.", "group": "Sender names", "type": "bool",
     "label": "Treat unreadable random text as spam",
     "help": "Some floods send meaningless junk text under made-up names. When on, junk messages like that count as spam. "
             "Ordinary messages in any language, with emoji or kaomoji, are not affected."},
    # -- Timing
    {"key": "window_seconds", "risk": "Longer = slow spam is easier to spot, but on a busy repeater genuine new users add up and can trip the 'brand-new names' limit. Shorter = only fast bursts are detected.", "group": "Timing", "type": "int", "min": 60, "max": 86400, "unit": "s",
     "label": "How far back to count",
     "help": "How far back SpamGuard looks when counting senders through a repeater."},
    {"key": "long_window_seconds", "risk": "Longer = catches very slow spam, but random-looking genuine names accumulate over the window and can add up to a block on busy repeaters.", "group": "Timing", "type": "int", "min": 600, "max": 86400, "unit": "s",
     "label": "How far back to count slow spam",
     "help": "A longer look-back used to catch spam sent slowly."},
    {"key": "block_ttl_seconds", "preset": True, "risk": "Longer = a spammer who pauses and returns is still blocked, but genuine users behind a wrongly blocked repeater stay blocked longer. Shorter = mistakes clear faster, but spam may return between blocks.", "group": "Timing", "type": "int", "min": 300, "max": PERMANENT_SECONDS, "unit": "s",
     "label": "Automatic blocks last for",
     "help": "Automatic blocks are removed this long after the spam stops. They are renewed while spam keeps arriving."},
    {"key": "hop_block_ttl_seconds", "risk": "Longer = a spam repeater that goes quiet for a while is still blocked when the spammer returns, but new people whose messages pass through it stay held longer. Shorter = mistakes clear sooner; a returning spammer gets a few copies through before the block starts again.", "group": "Timing", "type": "int", "min": 600, "max": PERMANENT_SECONDS, "unit": "s",
     "label": "Repeater blocks last for",
     "help": "Automatic repeater blocks end this long after the spam through that repeater stops. They're renewed while spam keeps arriving."},
    {"key": "spam_text_days", "risk": "Longer = a spam text the spammer brings back days later is stopped from its very first copy, even when openHop is running behind. Anyone quoting that exact text is also blocked until it ends (you can remove it on the page).", "group": "Timing", "type": "int", "min": 0, "max": 60, "unit": "days",
     "label": "Remember spam texts for",
     "help": "Text blocks for campaigns sent under made-up or disguised names stay in place this many days (0 = use the normal block time)."},
    {"key": "update_check", "risk": "Checking means the Pi asks github.com for the newest version number, once a day (every 6 hours with automatic updates on). Nothing about your repeater is sent. Off = SpamGuard only contacts GitHub when you press Check or Update; automatic updates and the daily count wait.", "group": "Updates", "type": "choice",
     "choices": [["daily", "By itself"], ["off", "Only when I press Check"]],
     "label": "Look for new versions on GitHub",
     "help": "SpamGuard can tell you when a new version is out. It installs one when you press Update, or by itself if automatic updates are on."},
    {"key": "site_label", "group": "Privacy", "type": "text", "max": 40,
     "risk": "Shown only in your own browser's tab and nowhere else. Empty = the repeater's name from openHop.",
     "label": "Name shown in the browser tab",
     "help": "The tab normally shows this repeater's name from openHop, so several SpamGuards open at once can be told apart. Type a name of your own here if it doesn't show one, or you'd like a different one."},
    {"key": "trusted_networks", "group": "Privacy", "type": "list",
     "risk": "Everyone on a listed network can use this page without a password. List only networks you control.",
     "label": "Networks that may use this page without a password",
     "help": "This machine and home networks always can. Add others here, one per line, such as 100.64.0.0/10 for Tailscale. Devices anywhere else need the page password."},
    {"key": "count_install", "group": "Updates", "type": "bool",
     "risk": "GitHub sees this Pi's internet address, as it does for any update check. Off = this repeater isn't counted.",
     "label": "Count this repeater in SpamGuard's user numbers",
     "help": "Once a day SpamGuard downloads a small file from its GitHub releases. GitHub counts downloads, which is how the developer sees roughly how many repeaters run SpamGuard. No name, key, location or identifier is sent."},
    {"key": "auto_update_prompt", "group": "Updates", "type": "bool",
     "risk": "Off = the Overview no longer suggests automatic updates. You can still turn them on here.",
     "label": "Suggest automatic updates on the Overview",
     "help": "While automatic updates are off, the Overview offers to turn them on, with a Not now button that hides the offer."},
    {"key": "auto_update", "group": "Updates", "type": "bool",
     "risk": "A new version installs without you pressing anything, and SpamGuard restarts for a minute while it does. It waits a couple of hours after a version comes out, so a faulty one can be withdrawn first.",
     "label": "Install new versions automatically",
     "help": "Spammers change their tricks within days, and each new version answers the latest ones. With this on, your repeater is protected as soon as a fix is out, without you having to check."},
    {"key": "map_directory", "group": "Spam sources map", "type": "bool",
     "risk": "Once a day the Pi downloads the public MeshCore map's repeater list from map.meshcore.dev (a few MB, nothing is sent). Turned off, the map only knows repeaters whose adverts your openHop has heard, so spam entering far away is placed less precisely.",
     "label": "Use the public MeshCore map for repeater locations",
     "help": "Adds the locations of repeaters too far away for your openHop to hear their adverts, so spam routes can be traced back closer to where they started."},
    {"key": "openhop_autofix", "group": "Updates", "type": "bool",
     "risk": "Edits one openHop line (with a backup) and restarts openHop for a few seconds when needed. Off, apply the fix by hand.",
     "label": "Keep openHop's rule-check fix in place",
     "help": "Applies a one-line fix to openHop's rule checker, which can otherwise let blocked spam through, and puts it back if an openHop update removes it."},
    {"key": "auto_protect", "group": "Timing", "type": "bool",
     "risk": "Off, nothing is blocked until you switch to Protect yourself.",
     "label": "Switch to Protect by itself after watching",
     "help": "A new SpamGuard starts in Monitor and switches itself to Protect after a day, once it has seen enough spam and nothing marked genuine. Choosing Monitor yourself turns this off."},
    {"key": "set_forget_prompt", "group": "Timing", "type": "bool",
     "risk": "Off = the Overview no longer offers it. You can still turn the three settings on one by one.",
     "label": "Offer to look after itself on the Overview",
     "help": "While automatic updates, Auto level or automatic route blocks are off, the Overview offers to turn them all on in one go."},
    {"key": "level_auto", "group": "Timing", "type": "bool",
     "risk": "On, the level moves by itself. Setting the level yourself switches this off. It tightens quickly, loosens slowly, never goes above your ceiling, and steps back if you mark a held message as fine.",
     "label": "Let SpamGuard move the protection level by itself",
     "help": "Once SpamGuard has watched your traffic for a few days it follows its own suggestion for the level, in small steps. Drag the slider yourself and it stops."},
    {"key": "level_auto_early", "group": "Timing", "type": "bool",
     "risk": "Without your marks it can't see a genuine message held, so it never goes past 70 this way.",
     "label": "Let Auto level act before you have marked messages",
     "help": "Auto level normally waits until you have marked a few messages. On, it follows the early suggestion too, between Balanced and 70. Turned on by Look after itself."},
    {"key": "level_auto_max", "group": "Timing", "type": "int", "min": 50, "max": 100,
     "risk": "Higher lets it become firmer, which holds more spam and a few more genuine messages.",
     "label": "Highest level Auto may reach",
     "help": "Auto never moves the level above this, whatever it suggests."},
    {"key": "vary_limits", "group": "Timing", "type": "bool",
     "risk": "Off, every repeater at the same level uses exactly the same limits, which anyone can read in the code.",
     "label": "Vary limits slightly on this repeater",
     "help": "Some limits are shifted a little around your level, differently on each repeater and each week, so a trick tuned to the published numbers isn't reliable. The values shown are the ones in use. Your own settings are never changed."},
    {"key": "poll_seconds", "risk": "Lower = blocks land faster, but the Pi does a little more work. Higher = more spam copies slip through before a rule exists.", "group": "Timing", "type": "int", "min": 1, "max": 300, "unit": "s",
     "label": "Check for new packets every",
     "help": "Lower is faster to react. 3 seconds is a good balance."},
    {"key": "live_feed", "risk": "Turned off, SpamGuard only looks for new packets on the timer above, so it reacts a second or two later.", "group": "Timing", "type": "bool",
     "label": "React as soon as openHop hears a packet",
     "help": "Listens to openHop's live packet feed and checks straight away when something arrives, instead of waiting for the next timed check. The timed check carries on as a backup."},
    {"key": "rules_after_yours", "risk": "On, a broad 'allow' rule of yours is checked first and can let spam through. Off, SpamGuard's text and campaign blocks come first.", "group": "Timing", "type": "bool",
     "label": "Put SpamGuard's rules after your own openHop rules",
     "help": "Only changes the order in openHop's policy list. Your rules are never changed."},
    {"key": "max_total_rules", "risk": "Higher = nothing is dropped during a very heavy attack, but every rule is checked against every channel message, which costs CPU on small Pis. Lower = the oldest duplicate rules are dropped first.", "group": "Timing", "type": "int", "min": 20, "max": 500,
     "label": "Most rules at once",
     "help": "Safety limit on rules written to openHop. The oldest duplicate rules are dropped first."},
    {"key": "show_experimental", "group": "Experimental", "type": "bool",
     "risk": "Showing the list changes nothing. Each feature below is off until you turn it on.",
     "label": "Show experimental features",
     "help": "Ideas we are still testing. They are hidden by default, and each one is off until you switch it on. Switching this on only shows them; it changes nothing. Any you have already turned on stay visible."},
    {"key": "spoof_watch", "group": "Copies and repeats", "type": "bool",
     "risk": "Someone who usually chats from nearby and posts while far away, through a repeater they never use, is held from that repeater for a while. You can remove it under Blocks.",
     "label": "Spot copied names",
     "help": "Holds a name usually a few hops away when it arrives from far off through a repeater it never uses, or far off while also heard nearby. Spellings differing only by spaces, dashes or capitals count as one person. Each hold says whose name was copied. Also logs companion adverts and device clocks."},
    {"key": "cross_channel_blocks", "group": "Experimental", "type": "bool",
     "risk": "A name or message held on one channel is held on all of them, so a different person using the same name on another channel is held too.",
     "label": "Spam blocked on one channel is blocked on all of them (experimental)",
     "help": "SpamGuard's own holds on a repeating message, a flooding name or a copied name normally apply on the channel where the spam was seen. With this on they apply on every channel SpamGuard blocks spam on. Blocks you add yourself already do. Also on the Channels page."},
    {"key": "remember_sentences", "group": "Blocking by message text", "type": "bool",
     "risk": "Someone new who repeats a sentence spam names have already sent would be held too. Short sentences and known people are never affected.",
     "label": "Remember spam sentences",
     "help": "Spammers change their name for every message but reuse the same sentences, sometimes days apart. With this on, a longer sentence that several unknown names have sent is held for a fortnight when another unknown name sends it. Greetings and short messages never count, and people SpamGuard knows always get through."},
    {"key": "packed_text_junk", "group": "Experimental", "type": "bool",
     "risk": "A newcomer who uses such an app with its text packing switched on is held on Public until SpamGuard knows them.",
     "label": "Hold app-packed text on Public from names it doesn't know (experimental)",
     "help": "Some companion apps can pack a message into symbols only the same app can read. SpamGuard can't read or count those, so spam can hide in them. High level only: it is off by default, it only looks at Public and at names SpamGuard doesn't know (known names always pass), and every hold shows its reason."},
    {"key": "route_checks", "group": "Experimental", "type": "bool",
     "risk": "Your repeater transmits a few small trace packets at night, using a little airtime. Other operators may see them in their logs.",
     "label": "Check where spam comes from with route traces (experimental, transmits)",
     "help": "When spam's first repeater code is shared or looks made up, a trace sent out along the spam's route to one exact repeater and back shows whether it really sits where the spam entered. Only from 1 to 6 am with the radio quiet, a few an hour, each repeater once a week. Needs route traces in openHop; until then nothing is sent."},
    {"key": "route_checks_per_hour", "group": "Experimental", "type": "int", "min": 1, "max": 6,
     "risk": "More checks use more airtime. Each is a few small packets.",
     "label": "Route checks per hour, at most",
     "help": "How many route traces SpamGuard may send in an hour, within the quiet night hours."},
    {"key": "machine_block", "group": "Experimental", "type": "choice",
     "choices": [["off", "Off: count them only"], ["public", "Stop them on Public"], ["all", "Stop them on every channel"]],
     "risk": "A bridge or program you want on that channel (a Reticulum link, say) is stopped too. Choose Public only, or Off, to let one through on other channels.",
     "label": "Stop machine messages (experimental)",
     "help": "Messages that look like a program, not chat (a Reticulum bridge, or long runs of encoded characters), are counted on the Overview. With this on they are not passed on: Reticulum ones from the start, others after the first one from each name. Your own companions are never touched."},
    {"key": "source_holds", "group": "Experimental", "type": "choice",
     "choices": [["off", "Off"], ["watch", "Watch only: say what it would hold"], ["on", "On: hold it for ten minutes"]],
     "risk": "A genuine app polling through that repeater during a flood waits until the hold ends. Channel messages, direct messages and control traffic are never held.",
     "label": "Hold the kind of packet one repeater floods in while the radio is congested (experimental)",
     "help": "While the radio is congested, a repeater sending far more than its share of one kind of packet (requests, anonymous requests or group data) has that kind held for ten minutes, at most three at a time. Each hold ends by itself and is explained under Blocks. Watch only notes what it would hold."},
    {"key": "bot_broadcasts", "group": "Experimental", "type": "choice",
     "choices": [["off", "Off"], ["watch", "Watch only: tag them as bots"], ["hold", "Keep their posts off Public"]],
     "risk": "A person who often posts the same long message to Public and another channel counts as a bot. Their other channels are never touched, and trusting the name lets them through.",
     "label": "Spot scheduled bots on Public (experimental)",
     "help": "Some bots post the same notice to Public and other channels at about the same time each day. A name that does that on three occasions over two days is tagged as a bot, shown on People and on the Spam sources map. Keep their posts off Public holds just their Public posts for a day at a time."},
    {"key": "punct_names", "group": "Sender names", "type": "bool",
     "risk": "Someone who really does name their node with symbols like that counts as a made-up name until SpamGuard knows them.",
     "label": "Count short names of capitals, digits and symbols as made-up",
     "help": "Some spam campaigns use a fresh name of capital letters, digits and symbols for every message. When on, those names count as made-up, so a repeater sending several of them is noticed sooner. Callsign-style names are left alone."},
    {"key": "newcomer_quiet", "group": "Known people", "type": "bool",
     "risk": "A spam message from a single new name on a busy, familiar route is no longer listed under Missed spam. It was not held either way.",
     "label": "Don't list ordinary messages from new arrivals under Missed spam",
     "help": "A new name's message that only looks unusual (a common greeting, or a name that looks made up) is left off Missed spam when it came in the way people SpamGuard knows come in, and no other new names arrived that way in the hour. It still shows in Messages and under New arrivals. Nothing is held or let through differently."},
    {"key": "replay_watch", "group": "Experimental", "type": "bool",
     "risk": "It only flags and counts. A flag can be wrong, for example a message that came very late over a long route.",
     "label": "Flag old packets sent again (replay watch, experimental)",
     "help": "Flags a packet heard again long after it first passed, a signed message copied the same way, and an advert older than one already heard from that node. Shown on Overview and in Messages, and kept in the evidence log. Nothing is held because of it."},
    {"key": "repeat_discount", "group": "Experimental", "type": "bool",
     "risk": "A few new people repeating the same short greeting, or ending messages with different numbers, are counted as one thing said and may be held sooner.",
     "label": "Catch repeats that change a little each time (experimental)",
     "help": "A name sending the same message again earns no standing for it, a number added to the end of a short message does not make it a new message, and copies that differ only in full-width letters count as different for the disguised-copy lockdown. Replayed on real traffic before it was offered; off unless you turn it on."},
    {"key": "newcomer_relief", "group": "Experimental", "type": "bool",
     "risk": "A spammer who also gets some messages in through another repeater could earn the known pass a little sooner than before.",
     "label": "Let newcomers behind a blocked repeater become known (experimental)",
     "help": "Messages that start at a blocked repeater never count towards a name becoming known, so a real newcomer whose nearest repeater is blocked stays a stranger for a long time. With this on, such a name counts those messages once two of its messages have also arrived another way in."},
    {"key": "route_narrowing", "group": "Experimental", "type": "bool",
     "risk": "None for blocking: it only changes what the Spam sources map shows. A repeater with the most support can still be innocent, so the map says that.",
     "label": "Show which possible repeaters have the most support on the map (experimental)",
     "help": "When several repeaters share a route code, the map lists each one with what supports it, for example being seen next to the repeaters the spam was handed to. It never names a source and never blocks or marks anything."},
    {"key": "idle_answer_holds", "group": "Experimental", "type": "bool",
     "risk": "A hold made from your Spam answer ends after a day without catching anything, so a campaign that pauses for more than a day is held again only when it comes back and is caught by other checks or marked again.",
     "label": "End quiet holds from my Spam answers sooner (experimental)",
     "help": "A text hold made when you answered Spam normally lasts days. With this on, one that has caught nothing for a day is let go, which saves a rule for something else. It comes back if you answer Spam on that message again."},
    {"key": "renew_holds", "group": "Timing", "type": "bool",
     "risk": "A hold that is still catching lasts longer, up to a week in all. If it was catching something genuine, release it under Blocks.",
     "label": "Keep a hold going while it is still catching",
     "help": "A hold that has caught something in the last few hours is renewed when it would end, instead of lapsing and letting the next copy through. Holds that have gone quiet still end as before. A hold is never kept longer than seven days from when it was made."},
    {"key": "spoof_check", "group": "Experimental", "type": "bool",
     "risk": "It only shows a coloured note, it holds nothing. A note can be wrong, for example when someone really does arrive by a new route.",
     "label": "Show how real a route looks (experimental)",
     "help": "Adds a note on the People page and on a message about whether the route looks genuine: is the last repeater one your node hears directly, is it a way that name normally comes in, and have other unknown names sent spam the same way. Green, amber or red, with the reasons in words. A guide for you to judge. Nothing is held because of it."},
    {"key": "text_sense", "group": "Blocking by message text", "type": "bool",
     "risk": "It can be wrong, for example when someone quotes spam while warning others. People SpamGuard knows are never held by it.",
     "label": "Spot reworded spam from my spam marks",
     "help": "Some spammers change the wording each time. This compares new messages with messages you have marked as spam. If one name sends several that look similar, the part they share is held for that name only. A single message is never held. It keeps letter counts, not the messages, and sends nothing anywhere. It needs you to have marked some spam first."},
    {"key": "text_sense_log_only", "group": "Blocking by message text", "type": "bool",
     "risk": "On: nothing is held. Off: matching messages from that name are held.",
     "label": "Reworded spam: record only, don't hold",
     "help": "Turn this on to only note what it would have held, so you can check it first."},
    {"key": "text_sense_count", "group": "Blocking by message text", "type": "int", "min": 2, "max": 10,
     "risk": "Lower: held sooner, but a person who talks about spam twice may be held. Higher: more gets through first.",
     "label": "How many look-alike messages before holding",
     "help": "How many different messages from one name that look like spam you marked, inside the repeat window, before the shared part is held. A lower number holds sooner."},
]
META_BY_KEY = {m["key"]: m for m in SETTINGS_META}

PRESETS: dict[str, dict] = {
    "relaxed": {"rotate_first_hops": 4, "hop_random_senders": 5, "hop_new_senders": 10, "hop_campaign_senders": 5,
                "hop_random_senders_long": 8, "text_distinct_senders": 4, "similarity": 80,
                "dedupe_seconds": 600, "dedupe_min_chars": 40, "name_score_threshold": 4,
                "repeat_max": 4, "slow_repeat_max": 4, "slow_repeat_hold_seconds": 7200,
                "repeat_block_seconds": 1800, "slow_repeat_window_seconds": 43200, "block_ttl_seconds": 10800,
                "route_surge_names": 12, "route_surge_ttl": 3600, "type_surge_packets": 60,
                "name_budget_max": 20, "link_campaign_names": 5, "known_min_minutes": 30},
    "balanced": {"rotate_first_hops": 3, "hop_random_senders": 3, "hop_new_senders": 6, "hop_campaign_senders": 3,
                 "hop_random_senders_long": 5, "text_distinct_senders": 3, "similarity": 65,
                 "dedupe_seconds": 900, "dedupe_min_chars": 30, "name_score_threshold": 3,
                 "repeat_max": 3, "slow_repeat_max": 3, "slow_repeat_hold_seconds": 10800,
                 "repeat_block_seconds": 3600, "slow_repeat_window_seconds": 86400, "block_ttl_seconds": 21600,
                 "route_surge_names": 8, "route_surge_ttl": 7200, "type_surge_packets": 40,
                 "name_budget_max": 14, "link_campaign_names": 4, "known_min_minutes": 60},
    "strict": {"rotate_first_hops": 2, "hop_random_senders": 2, "hop_new_senders": 4, "hop_campaign_senders": 2,
               "hop_random_senders_long": 3, "text_distinct_senders": 2, "similarity": 55,
               "dedupe_seconds": 1800, "dedupe_min_chars": 24, "name_score_threshold": 2,
               "repeat_max": 2, "slow_repeat_max": 2, "slow_repeat_hold_seconds": 21600,
               "repeat_block_seconds": 7200, "slow_repeat_window_seconds": 129600, "block_ttl_seconds": 43200,
               "route_surge_names": 5, "route_surge_ttl": 14400, "type_surge_packets": 25,
               "name_budget_max": 10, "link_campaign_names": 3, "known_min_minutes": 180},
}
# The protection level (0-100) slides smoothly between the three presets: 0 is relaxed, 50 balanced and
# 100 strict, and every value in between is worked out from the two either side. Tougher also means longer.
SENSITIVITY_LEVEL = {"relaxed": 0, "balanced": 50, "strict": 100}
LEVEL_NAMES = ((20, "Gentle"), (40, "Easy-going"), (60, "Balanced"), (80, "Firm"), (101, "Tough"))
PREVIEW_LEVELS = tuple(range(0, 101, 10))


def level_values(level) -> dict:
    """The settings a protection level sets. Rounded half up, the same way the web page does it."""
    level = max(0, min(100, int(level)))
    lo, hi, f = ((PRESETS["relaxed"], PRESETS["balanced"], level / 50) if level <= 50
                 else (PRESETS["balanced"], PRESETS["strict"], (level - 50) / 50))
    return {k: int(lo[k] + (hi[k] - lo[k]) * f + 0.5) for k in PRESETS["balanced"]}


def level_name(level) -> str:
    return next(n for top, n in LEVEL_NAMES if int(level) < top)


def suggest_level(rep: dict) -> Optional[int]:
    """The level that would have held the most spam for the fewest messages worth a look, and never one
    you marked as fine (each counts three times against it). The gentlest such level wins a tie. No
    suggestion from too little traffic, or when nothing like spam was seen."""
    levels = rep.get("levels") or []
    span = (rep.get("to") or 0) - (rep.get("from") or 0)
    if not levels or (rep.get("messages") or 0) < SpamGuard.PREVIEW_MIN_MESSAGES or span < 12 * 3600:
        return None
    if not any(lv["spam"] + lv["repeats"] for lv in levels):
        return None
    best = max(levels, key=lambda lv: (lv["spam"] + lv["repeats"] - lv["check"] - 3 * lv["wrong"], -lv["level"]))
    return best["level"]


def level_sensitivity(level) -> str:
    """The nearest of the three old presets, for anything that still reads 'sensitivity'."""
    return min(SENSITIVITY_LEVEL, key=lambda s: abs(SENSITIVITY_LEVEL[s] - int(level)))


DEFAULT_CONFIG: dict[str, Any] = {
    "openhop_url": "http://127.0.0.1:8000",
    "api_key": "",
    "mode": "monitor",                    # monitor | protect
    "paused": False,
    "sensitivity": "balanced",            # relaxed | balanced | strict (the older choice: 0, 50 or 100 below)
    "level": 50,                          # protection level 0-100: how firmly SpamGuard pushes back
    "channels": {"Public": PUBLIC_CHANNEL_KEY},
    "hashtag_channels": [],               # e.g. ["#test", "#chat"] - keys are worked out from the name
    "enable_hop_rules": True,
    "hop_match_mode": "starts_known",
    "known_min_msgs": 3,
    "known_min_minutes": 60,
    "known_days": 30,
    "hold_links": "campaign",
    "symbol_junk": True,
    "lookalike_junk": True,
    "packed_text_junk": False,
    "max_paths_per_hop": 50,
    "enable_rotation_guard": True,
    "auto_lockdown": True,
    "floodguard": True,                   # on, but only counts until it has learnt this mesh (FG_LEARN_DAYS)
    "flood_busy_percent": 15,
    "flood_hop_floor": 8,
    "flood_calm_minutes": 10,
    "flood_max_unscoped": 32,             # recommended; a value you saved yourself (including 0) is kept
    "flood_max_advert": 8,
    "route_memory_days": 7,
    "route_surge": True,                  # suggest blocking a route that suddenly carries lots of new names
    "hop_prefer_route": True,             # block just the route when brand-new names nearly all started on one
    "type_surge": True,                   # suggest holding a flood of requests / group data from one repeater
    "type_auto": False,                   # ...and only apply it without asking if you turn this on
    "route_auto": False,                  # ...and only apply it without asking if you turn this on
    "interference_watch": True,
    "interference_db": 10,
    "wardrive_block": False,
    "drop_damaged": False,
    "evidence_log": False,
    "route_checks": False,
    "route_checks_per_hour": 2,
    "review_missed": False,
    "channel_discovery": True,
    "bot_channel_guard": "ask",
    "evidence_days": 7,
    "level_preview": True,
    "evidence_dir": "/var/lib/openhop_spamguard/evidence",
    "max_origins_per_route": 60,
    "enable_text_rules": True,
    "min_rule_chars": 14,
    "dedupe_enabled": True,
    "vary_limits": True,
    "repeat_guard": True,
    "public_bots": True,
    "source_holds": "off",                # congestion holds by entry repeater and packet kind: off, watch or on
    "machine_block": "off",               # stop machine messages (experimental): off, public or all
    "public_bots_log_only": False,
    "quick_resend": True,
    "quick_resend_hold": True,
    "spoof_watch": True,
    "cross_channel_blocks": False,
    "show_experimental": False,
    "spoof_check": False,
    "bot_broadcasts": "off",              # scheduled bots posting to Public and other channels: off, watch or hold
    "punct_names": True,
    "newcomer_quiet": True,
    "replay_watch": False,
    "renew_holds": True,
    "idle_answer_holds": False,
    "newcomer_relief": False,
    "route_narrowing": False,
    "repeat_discount": False,
    "remember_sentences": True,
    "quick_resend_seconds": 45,
    "name_budget": True,
    "name_budget_max": 14,
    "link_campaign": True,
    "link_campaign_names": 4,
    "imposter_guard": True,
    "replay_guard": True,
    "signed_watch": False,
    "repeat_max": 3,
    "repeat_window_seconds": 600,
    "repeat_block_seconds": 3600,
    "slow_repeat": True,
    "text_sense": True,
    "text_sense_log_only": False,
    "text_sense_count": 2,
    "slow_repeat_max": 3,
    "slow_repeat_window_seconds": 86400,
    "slow_repeat_hold_seconds": 10800,
    "text_rule_chars": 40,
    "trusted_networks": [],                # extra networks that may use the page without a password (CIDR)
    "random_name_patterns": [r"(?=.*\d)(?=.*[a-z])[a-z0-9]{8}"],
    "detect_garbage": True,
    "window_seconds": 600,
    "long_window_seconds": 7200,
    "block_ttl_seconds": 6 * 3600,
    "spam_text_days": 7,
    "hop_block_ttl_seconds": 2 * 3600,
    "update_check": "daily",
    "auto_update": False,
    "auto_update_prompt": True,
    "count_install": True,
    "site_label": "",
    "map_directory": False,
    "openhop_autofix": True,
    "update_repo": UPDATE_REPO,
    "poll_seconds": 3,
    "auto_protect": True,
    "level_auto": False,                  # off: the level only suggests; on: SpamGuard follows its own suggestion within limits
    "level_auto_max": 80,
    "level_auto_early": False,            # follow the early (unmarked) suggestion too, capped
    "set_forget_prompt": True,             # offer, on the Overview, to turn on the settings that let it run unattended
    "live_feed": True,
    "fetch_limit": 500,
    "max_total_rules": 300,
    "rules_after_yours": False,
    "min_sync_seconds": 2,
    "allow_hops": [],
    "allow_senders": [],
    "allow_texts": [],
    "listen_host": "0.0.0.0",
    "listen_port": 8091,
    "listen_api_key": "",
    "allowed_hosts": [],
    "state_file": "/var/lib/openhop_spamguard/state.json",
    **PRESETS["balanced"],
}
# FloodGuard settings it learns from this repeater's own traffic, and the range a learnt value stays in.
FG_AUTO_KEYS = {"flood_busy_percent": (10, 40), "flood_max_unscoped": (16, 32), "flood_max_advert": (6, 16)}
FG_LEARN_DAYS = 3
# Settings the page may change, besides those in SETTINGS_META.
EXTRA_TUNABLES = {"mode", "paused", "sensitivity", "level"}
# Housekeeping choices, not detection: both resets leave these as you set them.
KEEP_ON_RESET = {"show_experimental", "evidence_log", "evidence_days", "level_preview", "update_check", "auto_update", "auto_update_prompt", "count_install", "site_label", "map_directory", "openhop_autofix",
                 "wardrive_block"}
# A settings profile holds detection settings only: never channels, keys, exceptions, the mode, the evidence
# log, updates or how SpamGuard runs on this machine.
PROFILE_FORMAT = "spamguard-profile"
PROFILE_EXCLUDE = KEEP_ON_RESET | {"auto_protect", "level_auto", "level_auto_max", "poll_seconds", "live_feed", "rules_after_yours", "floodguard", "drop_damaged"}
MAX_PROFILES = 50


def profile_keys() -> list[str]:
    return [m["key"] for m in SETTINGS_META if m["key"] not in PROFILE_EXCLUDE]
# openHop release that includes its own rule-check fix (openhop_repeater #520/#521); None until released.
OPENHOP_FIXED_IN: Optional[str] = None
PUBLIC_MAP_URL = "https://map.meshcore.io/api/v1/nodes"
# Running from the Docker image: settings can come from environment variables, data lives in /data,
# and updates come from pulling a new image rather than the Update button.
IN_DOCKER = os.environ.get("SPAMGUARD_DOCKER") == "1"
DOCKER_UPDATE = "docker compose pull && docker compose up -d"
# Running as an openHop plugin: openHop installs, starts and updates it from System > Plugins.
IN_PLUGIN = os.environ.get("SPAMGUARD_PLUGIN") == "1"


# Only one SpamGuard may manage a repeater's rules. The one in charge keeps a marker in openHop's policy
# (objects.spamguard_owner) and refreshes it every few minutes; any other copy waits in standby until the
# marker is released to it or goes stale (the other copy stopped).
OWNER_KEY = "spamguard_owner"
LEASE_SECONDS = 900
LEASE_REFRESH = 600
PLUGIN_ID = "openhop-spamguard"
KIND_NAMES = {"normal": "a normal install", "docker": "a Docker container", "plugin": "the openHop plugin"}


def rulecheck_state(src: str) -> Optional[bool]:
    """Read openHop's policy_engine.py: True if its channel decrypt cache can't hand one packet's sender to another
    (patched, cleared per check, keyed safely, or gone), False if it has the known fault, None if it looks
    different from anything known, so it is never reported as safe by guesswork."""
    if "spamguard-fix: clear decrypt cache" in src:
        return True
    keyed_by_id = re.search(r"\bid\(packet\)", src) is not None
    has_cache = "_channel_decrypt_cache" in src
    if keyed_by_id and has_cache:
        m = re.search(r"def evaluate\(.*?for rule in self\.rules", src, re.S)
        return bool(m and "_channel_decrypt_cache.clear()" in m.group(0))
    if keyed_by_id:
        return None   # something keyed on object identity, under another name: can't tell
    if has_cache or "def evaluate(" in src:
        return True   # a cache keyed on something else, or no cache at all
    return None


RULE_FIELDS = {"channel_decryptable", "channel_hash", "channel_message_body", "channel_sender", "hop_count",
               "local_transmission", "path_hashes", "payload_type", "route_type"}
RULE_OPS = {"equals", "not_equals", "gte", "gt", "lte", "lt", "contains", "in", "starts_with", "ends_with", "intersects"}
RULE_ACTIONS = {"allow", "drop", "log_only"}
# A hold must narrow down what it matches by at least one of these, so no hold can ever cover all of a packet type.
RULE_NARROWING = {"channel_sender", "channel_message_body", "path_hashes", "hop_count", "local_transmission"}


def rule_problem(rule) -> Optional[str]:
    """Why a rule must not be sent to openHop, or None if it is sound. openHop treats an empty list of conditions
    as matching every packet, and a nested group may do the same, so both are refused here."""
    if not isinstance(rule, dict) or isinstance(rule.get("id"), bool) or not isinstance(rule.get("id"), (int, str)) \
            or rule.get("id") == "":
        return "has no id"
    act = (rule.get("then") or {}).get("action") if isinstance(rule.get("then"), dict) else None
    if act not in RULE_ACTIONS:
        return f"has an unknown action ({act!r})"
    cond = rule.get("if")
    if not isinstance(cond, dict) or set(cond) - {"all"} or not isinstance(cond.get("all"), list):
        return "isn't a plain list of conditions"
    conds = cond["all"]
    if not conds:
        return "has no conditions"
    for c in conds:
        if not isinstance(c, dict) or "all" in c or "any" in c:
            return "has a nested group"
        if c.get("field") not in RULE_FIELDS:
            return f"uses an unknown field ({c.get('field')!r})"
        if c.get("op", "equals") not in RULE_OPS:
            return f"uses an unknown operator ({c.get('op')!r})"
        if "value" not in c or c["value"] is None or c["value"] == "" or c["value"] == []:
            return f"has a condition on {c.get('field')} with no value"
    if act in ("drop", "log_only") and not any(c.get("field") in RULE_NARROWING for c in conds):
        return "would hold a whole kind of packet"
    return None


def install_kind() -> str:
    return "plugin" if IN_PLUGIN else "docker" if IN_DOCKER else "normal"


TUNE_URL = "https://raw.githubusercontent.com/flackrat/openhop-spamguard/main/tune-openhop.sh"


def openhop_in_container() -> bool:
    """openHop itself runs in a container (and SpamGuard, as its plugin, inside it)."""
    return IN_PLUGIN and os.path.exists("/.dockerenv")


def fix_hint(which: str) -> Optional[str]:
    """How to apply one of SpamGuard's openHop fixes on this kind of install, or None if it can't be."""
    flag = " --rulefix" if which == "rule" else ""
    if install_kind() == "normal":
        return ("press Apply openHop fix on the Health page, or run sudo bash /opt/openhop_spamguard/tune-openhop.sh"
                + flag) if which == "rule" else "sudo bash /opt/openhop_spamguard/tune-openhop.sh"
    if IN_PLUGIN and not openhop_in_container():
        return f"run this on the Pi (or whatever computer runs openHop): curl -fsSL {TUNE_URL} -o tune-openhop.sh && sudo bash tune-openhop.sh{flag}"
    return None


def fix_command(which: str) -> Optional[str]:
    """Just the command to copy for a plugin running next to openHop on the same computer, else None."""
    if IN_PLUGIN and not openhop_in_container():
        flag = " --rulefix" if which == "rule" else ""
        return f"curl -fsSL {TUNE_URL} -o tune-openhop.sh && sudo bash tune-openhop.sh{flag}"
    return None


def hidden_settings() -> set:
    """Settings that mean nothing for this kind of install, so the page doesn't offer them."""
    return set() if install_kind() == "normal" else {"openhop_autofix"}


def plugin_version(v: str = VERSION) -> str:
    """SpamGuard's version as openHop plugin manifests write it (5.21 -> 5.21.0)."""
    return ".".join((v.split(".") + ["0", "0"])[:3])


def managed_update() -> Optional[str]:
    """How to update when SpamGuard can't update itself (Docker or openHop plugin), else None."""
    if IN_DOCKER:
        return f"SpamGuard runs in Docker here. To update, run {DOCKER_UPDATE} in the folder with your compose file."
    return None
LEGACY_KEYS = {"hop_one_shot_senders": "hop_new_senders"}


# --------------------------------------------------------------------------- crypto
def _secret32(secret_hex: str) -> bytes:
    b = bytes.fromhex(secret_hex)
    return (b + b"\x00" * 32)[:32]


def channel_hash_byte(secret_hex: str) -> int:
    b = bytes.fromhex(secret_hex)
    if len(b) >= 32 and b[16:32] == b"\x00" * 16:
        b = b[:16]
    return hashlib.sha256(b[:32]).digest()[0]


# Well-known public #hashtag channels, tried against traffic SpamGuard can't read so busy ones can be named.
CHANNEL_STARTERS = ("#test", "#testing", "#ping", "#bot", "#wardriving", "#mc-radar", "#hamradio", "#weather", "#chat",
                    "#emergency", "#help", "#local", "#uk", "#london", "#scotland", "#wales", "#yorkshire", "#northwest",
                    "#northeast", "#midlands", "#southwest", "#southeast", "#eastanglia", "#lincolnshire", "#essex", "#kent")
# Blocks that bots and test pings set off just by working (repeating themselves, the same reply from several bots,
# many messages from one name, bursts of new names). On bot-safe channels these aren't made or applied; the rest
# (links, junk, copied and spoofed names, replays, routes, floods and your own blocks) still are.
BOT_TRIP_SOURCES = frozenset({"repeat", "slowrepeat", "sense", "dedupe", "campaign", "budget", "hop", "pubbot", "template",
                              "machine", "burst", "botmark"})
# Channels mostly used by bots, test pings and automatic services: blocking spam there can stop the service itself
# Whole words, split by '-', '_', '.' or digits, so #latest, #contest, #botany and #newspaper are ordinary channels,
# and a few service words at the end of a word (#ukweather, #newsbot, #weather-alerts), or for aprs and wardriving
# at either edge (#aprsnet), never inside a longer ordinary word (#weathered, #weatherproof).
BOT_CHANNEL_RE = re.compile(r"(?<![a-z])(?:bots?|tests?|testing|ping|pong|news|alerts?|radar|sensors?|beacons?|wx)(?![a-z])"
                            r"|(?:weather|telemetry|aprs)(?![a-z])|(?<![a-z])(?:aprs|wardriv)"
                            r"|(?<=[a-z])(?:bots?|news)(?![a-z])"
                            # the same in other languages people run meshes in: weather and tests
                            r"|(?<![^\W\d_])(?:wetter|meteo|météo|tiempo|clima|pogoda|weer|väder|vejr|vær|sää|"
                            r"prueba|essai|teste|prova|testy|погода|тест|бот|天気|天气|날씨)(?![^\W\d_])", re.I)
HASHTAG_RE = re.compile(r"(?<![\w#])#[a-z0-9][a-z0-9_-]{1,30}(?![\w-])", re.I)
CHANNEL_KEEP_DAYS = 30
DIAG_SCHEMA = 1              # diagnostic export layout; bump when fields change meaning
STATE_SCHEMA = 1             # saved state layout, separate from the version that wrote it
OH_MODE_DUE = 600            # openHop's own mode is read every 2 minutes; older than this, it isn't treated as known
RULES_CONFIRM_DUE = 600      # openHop's rules are read back every few minutes; this long without is worth a look
SETTINGS_HISTORY_MAX = 200   # setting changes kept on the Pi, newest first
_HIST_WHO = threading.local()   # who is changing settings on this thread (the page, auto level...)


def _hist_who() -> Optional[str]:
    return getattr(_HIST_WHO, "by", None)


def _set_hist_who(by: Optional[str]) -> Optional[str]:
    prev = _hist_who()
    _HIST_WHO.by = by
    return prev


def hashtag_secret(name: str) -> str:
    """MeshCore hashtag channels: secret = SHA-256('#name')[:16]."""
    name = name.strip()
    if not name.startswith("#"):
        name = "#" + name
    return hashlib.sha256(name.encode("utf-8")).digest()[:16].hex()


_PAYLOAD_NAMES = {4: "an advert", 5: "a channel message"}


def plain_rule(rule: dict) -> str:
    """One of SpamGuard's openHop rules in plain English, for the page. Never shows a channel key."""
    then = (rule.get("then") or {}).get("action")
    lead = {"drop": "Blocks", "log_only": "Only watches (nothing is blocked)", "allow": "Lets through"}.get(then, "Applies to")

    def show(v) -> str:
        t = re.sub(r"\s+", " ", str(v)).strip()
        return '"' + (t[:80] + "..." if len(t) > 80 else t) + '"'

    def one(c: dict) -> str:
        f, op, v = c.get("field"), c.get("op"), c.get("value")
        if f == "payload_type" and op == "equals":
            return "is " + _PAYLOAD_NAMES.get(v, f"packet type {v}")
        if f == "payload_type" and op == "in":
            return "is " + " or ".join(_PAYLOAD_NAMES.get(x, f"packet type {x}") for x in (v or []))
        if f == "channel_hash":
            return "is on a channel SpamGuard reads"
        if f == "channel_decryptable":
            return "can be read by this repeater"
        if f == "channel_message_body" and op == "contains":
            return f"contains the text {show(v)}"
        if f == "channel_sender" and op == "equals":
            return f"is from {show(v)}"
        if f == "channel_sender" and op == "not_equals":
            return f"is not from {show(v)}"
        if f == "channel_sender" and op == "in":
            return "is from someone SpamGuard knows"
        if f == "path_hashes" and op in ("contains", "intersects"):
            return f"came through repeater {v if not isinstance(v, list) else ' or '.join(map(str, v))}"
        if f == "path_hashes" and op == "gte" and isinstance(v, list):
            return "started at repeater " + ">".join(map(str, v)) if len(v) == 1 else "started on route " + ">".join(map(str, v))
        if f == "path_hashes" and op == "lt" and isinstance(v, list):
            return "and nowhere after that in the list of repeater codes"
        if f == "route_type" and op == "equals":
            return "was sent as a flood" if v in (0, 1) else "was sent along a direct route"
        if f == "route_type" and op == "in":
            return "was sent as a flood" if set(v or []) <= {0, 1} else "has one of several route types"
        if f == "hop_count" and op in ("gte", "greater_than", "gt"):
            return f"has come {v} or more hops" if op == "gte" else f"has come more than {v} hops"
        if f == "hop_count" and op == "lte":
            return f"has come {v} hops or fewer"
        if f == "hop_count" and op == "equals":
            return f"has come exactly {v} hops"
        if f == "local_transmission" and op == "not_equals":
            return "was not sent by this repeater itself"
        return f"{f} {op} {show(v)}"

    def walk(cond) -> list:
        if not isinstance(cond, dict):
            return []
        if "all" in cond:
            return [x for c in cond["all"] for x in walk(c)]
        if "any" in cond:
            parts = [" and ".join(walk(c)) for c in cond["any"]]
            return ["(" + " or ".join(p for p in parts if p) + ")"]
        return [one(cond)]

    conds = walk(rule.get("if"))
    return lead + (" a packet that " + ", ".join(conds) if conds else " every packet")


def sender_conds(name, negate: bool = False) -> list:
    """openHop rule conditions for "the sender is (or is not) this name". openHop calls a message with no
    "Name: " prefix "Unknown" and one with an empty name before ": " "". SpamGuard files all of those, and a
    sender actually named "?", under "?", so a rule about "?" covers all three."""
    n = str(name or "")
    if n in ("", "?") or not n.rstrip():
        if negate:
            # openHop refuses a condition whose value is empty, so "not ''" can't be sent; the other two forms can
            return [{"field": "channel_sender", "op": "not_equals", "value": v} for v in ("Unknown", "?")]
        return [{"field": "channel_sender", "op": "in", "value": ["Unknown", "", "?"]}]
    return [{"field": "channel_sender", "op": "not_equals" if negate else "equals", "value": oh_sender(n)}]


def _num(v, default: float = 0.0) -> float:
    """A number from openHop's data, or the default when it isn't one."""
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def oh_sender(name) -> str:
    """The sender as openHop's rules see it: a message without a "Name: " prefix is from "Unknown" there
    (SpamGuard keeps such a sender blank, shown as "?"), so a rule about it must say "Unknown" to match anything."""
    n = str(name or "")
    return "Unknown" if n == "?" else (n.rstrip() or "Unknown")


# The fixed label the signing format puts first in the bytes that are signed (24 bytes), written as hex.
SIGNED_LABEL = bytes.fromhex("4d6573684f53207369676e6564206368616e6e656c207631")
SIGNED_MARK = b"\x00S\x01"        # marks a signed-message trailer at the end of the decrypted text
SIGNED_TRAILER = 3 + 8 + 64      # marker, the first 8 bytes of the signer's public key, an Ed25519 signature


def split_signed(pt: bytes) -> Optional[tuple]:
    """(where the visible text ends, key id, signature) when the decrypted text ends in a signed-message trailer:
    the marker, an 8-byte key id, a 64-byte signature, then zero padding. Works on bytes, never on text,
    because the marker starts with a zero byte."""
    i = pt.find(SIGNED_MARK, 5)
    while i != -1:
        end = i + SIGNED_TRAILER
        if end <= len(pt) and not any(pt[end:]):
            return i, pt[i + 3:i + 11].hex().upper(), pt[i + 11:end]
        i = pt.find(SIGNED_MARK, i + 1)
    return None


def signed_cover(secret: str, pt: bytes, text_end: int) -> bytes:
    """The bytes a signed message's signature covers: the label, the first 16 bytes of the SHA-256 of the
    channel's key, the sender's 4-byte time, and the exact "name: text" bytes."""
    b = bytes.fromhex(secret)
    if len(b) >= 32 and b[16:32] == b"\x00" * 16:
        b = b[:16]
    return SIGNED_LABEL + hashlib.sha256(b).digest()[:16] + pt[:4] + pt[5:text_end]


def verify_signed(pubkey: Optional[bytes], sig: bytes, cover: bytes) -> str:
    """"ok", "bad" (the signature does not match), or "unknown" (no key to check it against, or no way to check)."""
    if not pubkey or len(pubkey) != 32 or _eddsa is None:
        return "unknown"
    try:
        _eddsa.new(_eddsa.import_public_key(pubkey), "rfc8032").verify(cover, sig)
        return "ok"
    except (ValueError, TypeError):
        return "bad"


def decrypt_group_text(payload: bytes, channels: dict[str, str]) -> Optional[dict]:
    """Return {'channel','sender','text'} for a GroupText payload, or None."""
    if AES is None or len(payload) < 4:
        return None
    ch_hash, mac, ct = payload[0], payload[1:3], payload[3:]
    for name, secret in channels.items():
        try:
            if channel_hash_byte(secret) != ch_hash:
                continue
            key = _secret32(secret)
            if hmac.new(key, ct, hashlib.sha256).digest()[:2] != mac:
                continue
            padded = ct + b"\x00" * ((-len(ct)) % 16)
            # AES in ECB mode is what MeshCore itself uses for channel messages; SpamGuard only reads them,
            # and never uses it to protect anything of its own.
            pt = AES.new(key[:16], AES.MODE_ECB).decrypt(padded)[: len(ct)]
            # [timestamp 4][flags 1]["sender: text"][zero padding]. The sender is read exactly the way openHop's
            # rules read it (flags, trailing zeros, trailing spaces only), so a rule about a name matches the
            # same messages SpamGuard counted under that name.
            start = 7 if pt[4] == 0x02 and len(pt) >= 7 else 5
            content = pt[start:].decode("utf-8", "replace").rstrip("\x00")
            sender, text = (content.split(": ", 1) if ": " in content else ("", content))
            sender = sender.rstrip("\x00").rstrip()
            text = text.split("\x00", 1)[0]
            out = {"channel": name, "sender": sender, "text": text, "sent": int.from_bytes(pt[:4], "little")}
            tr = split_signed(pt)
            if tr:
                out["signed"] = {"kid": tr[1], "sig": tr[2], "cover": signed_cover(secret, pt, tr[0])}
            return out
        except Exception:
            continue
    return None


def group_text_state(payload: bytes, channels: dict) -> str:
    """"ok" when the 2-byte check value of a channel packet matches a channel SpamGuard holds the key for,
    "bad" when the channel hash byte matches one of ours but the check fails (a damaged copy, or a one in
    256 chance of another channel sharing the hash byte), "other" when it can't be judged (no held channel
    has that hash byte, or it is too short)."""
    if len(payload) < 4:
        return "other"
    state = "other"
    for secret in channels.values():
        try:
            if channel_hash_byte(secret) != payload[0]:
                continue
            key = _secret32(secret)
            if hmac.compare_digest(hmac.new(key, payload[3:], hashlib.sha256).digest()[:2], payload[1:3]):
                return "ok"
            state = "bad"
        except Exception:
            continue
    return state


# --------------------------------------------------------------------------- text analysis
ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿­᠎"), None)
# Look-alike letters (Cyrillic/Greek) and leetspeak -> Latin
CONFUSABLES = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j", "ѕ": "s",
    "ԁ": "d", "һ": "h", "ӏ": "l", "к": "k", "м": "m", "т": "t", "в": "b", "н": "h",
    "α": "a", "ο": "o", "ρ": "p", "ε": "e", "ι": "i", "κ": "k", "ν": "v", "τ": "t", "υ": "u", "χ": "x",
    "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "!": "i", "|": "l",
    # symbols used in place of a letter, and small capitals (which NFKC leaves alone)
    "∆": "a", "§": "s", "ø": "o", "ƒ": "f", "€": "e", "μ": "u",
    "ᴀ": "a", "ʙ": "b", "ᴄ": "c", "ᴅ": "d", "ᴇ": "e", "ꜰ": "f", "ɢ": "g", "ʜ": "h", "ɪ": "i", "ᴊ": "j", "ᴋ": "k",
    "ʟ": "l", "ᴍ": "m", "ɴ": "n", "ᴏ": "o", "ᴘ": "p", "ʀ": "r", "ꜱ": "s", "ᴛ": "t", "ᴜ": "u", "ᴠ": "v", "ᴡ": "w",
    "ʏ": "y", "ᴢ": "z",
})
SUPERSCRIPTS = re.compile("[\u2070\u00b9\u00b2\u00b3\u2074-\u2079]")   # raised digits: NFKC would turn them into plain ones
# Emoji and the invisible pieces used to build them.
EMOJI_BASE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2300-\u23FF\u3030\u303D\u3297\u3299]")
EMOJI_PARTS = re.compile("[\U0001F3FB-\U0001F3FF\uFE0E\uFE0F\u200D\u20E3\U000E0020-\U000E007F]")
TAG_CHARS = re.compile("[\U000E0000-\U000E007F]")  # invisible "tag" letters, abused to hide text
EMOJI_ANY = re.compile(EMOJI_BASE.pattern[:-1] + EMOJI_PARTS.pattern[1:-1] + "]")


def strip_emoji(text: str) -> str:
    return EMOJI_ANY.sub("", text)


def emoji_tokens(text: str) -> list[str]:
    """Base emoji only: skin tones, colour variants and joiners don't make a message different."""
    return [f"{ord(c):x}" for c in text if EMOJI_BASE.match(c) and not EMOJI_PARTS.match(c)]


LATIN = re.compile(r"[A-Za-z]")
NON_LATIN_LETTER = re.compile(r"[Ͱ-ϿЀ-ӿ]")


_SCRIPTS = ((0x0250, 0x02AF, "ipa"), (0x0370, 0x03FF, "greek"), (0x0400, 0x052F, "cyrillic"),
            (0x0530, 0x058F, "armenian"), (0x0590, 0x05FF, "hebrew"), (0x0600, 0x06FF, "arabic"),
            (0x0750, 0x077F, "arabic"), (0x0900, 0x0DFF, "indic"), (0x0E00, 0x0E7F, "thai"),
            (0x10A0, 0x10FF, "georgian"), (0x1100, 0x11FF, "hangul"), (0x1E00, 0x1EFF, "latin"),
            (0x1F00, 0x1FFF, "greek"), (0x3040, 0x30FF, "cjk"), (0x3100, 0x9FFF, "cjk"),
            (0xAC00, 0xD7AF, "hangul"), (0xF900, 0xFAFF, "cjk"), (0xFB50, 0xFEFF, "arabic"),
            (0xFF00, 0xFFEF, "cjk"))
def _script(c):
    """Which writing system a character belongs to, or 'symbol', 'mark' or 'bad' (unreadable bytes,
    control or unassigned characters). None for spaces, digits, ordinary punctuation and emoji."""
    o = ord(c)
    if o < 0x80:
        return "latin" if c.isalpha() else None
    if c == "\ufffd":
        return "bad"
    if EMOJI_BASE.match(c) or EMOJI_PARTS.match(c):
        return None
    cat = unicodedata.category(c)
    if cat in ("Cc", "Cf", "Co", "Cn", "Cs"):
        return "bad"
    if cat in ("Mn", "Me", "Mc"):
        return "mark"
    if cat[0] != "L":
        return "symbol" if cat in ("So", "Sm", "Sk") else None
    if o < 0x250:
        return "latin"
    for lo, hi, name in _SCRIPTS:
        if lo <= o <= hi:
            return name
    return "other"

def garbage_score(text: str) -> int:
    """0 and up: how much a message looks like random bytes rather than words. Floods of made-up names
    sending unreadable text mix several writing systems letter by letter, with symbols and broken bytes;
    real messages, in any language and with any emoji, kaomoji or fancy lettering, do not."""
    # Characters from Unicode planes 4-13, where nothing is assigned yet: no phone or app can type
    # these, so even a very short message containing one is random bytes.
    if any(0x40000 <= ord(c) < 0xE0000 for c in text):
        return 9
    chars = [c for c in text if not c.isspace()]
    if len(chars) < 3:
        return 0
    if len(chars) < 6:
        # Short ones: a few characters from different writing systems and symbol sets, with no plain
        # letters or digits at all ("ĔІブ", "Ï┤╫☙ɛ", "ᵐᦐ৺"). Real short messages ("ok", "73", "👍",
        # "日本語", "♥♥") don't mix like that.
        if any(c.isascii() and c.isalnum() for c in chars):
            return 0
        tags = {_script(c) for c in chars} - {None}
        odd = sum(1 for c in chars if _script(c) in ("symbol", "bad") or (c.isdigit() and not c.isascii()))
        letters = tags - {"symbol", "mark", "bad"}
        if (len(tags) >= 2 and odd) or len(letters) >= 3:
            return 3
        return 0
    tags = [_script(c) for c in chars]
    bad, odd = tags.count("bad"), tags.count("symbol") + tags.count("mark")
    letters = {t for t in tags if t not in (None, "bad", "symbol", "mark")}
    # neighbouring letters from different writing systems ("πЖĽЂ"): real words, in any language, don't do this
    lt = [_script(c) for c in text]
    switches = sum(1 for x, y in zip(lt, lt[1:]) if x != y and x in letters and y in letters)
    s = 0
    if bad >= 2 and bad / len(chars) >= 0.08:
        s += 2
    if bad >= 3:   # three or more broken characters: genuine apps send valid text
        s += 1
    if bad >= 5:
        s += 1
    if len(letters) >= 3:
        s += 1
    if len(letters) >= 4 and switches:
        s += 1
    if switches >= 2:
        s += 1
    if switches >= 4:
        s += 1
    if switches and odd / len(chars) >= 0.15:
        s += 1
    return s
def is_garbage(text: str) -> bool:
    return garbage_score(text) >= 3


MACHINE_RNS = re.compile(r"^RNS:[A-Za-z0-9_\-+/=]{16,}$")
MACHINE_BLOB = re.compile(r"^\S{60,}$")


def machine_kind(text: str) -> Optional[str]:
    """A message that is a program talking, not a person: a Reticulum fragment carried over a channel ("RNS:" and
    then base64), or one long unbroken run of encoded characters. Looks only at the shape, never at meaning, and
    only ever counts and labels; nothing is held for it."""
    t = (text or "").strip()
    if MACHINE_RNS.match(t):
        return "reticulum"
    if MACHINE_BLOB.match(t) and "://" not in t and len(set(t)) >= 24 and any(ch.isdigit() for ch in t) \
            and any(ch.isalpha() for ch in t):
        return "encoded"
    return None


MENTION = re.compile(r"@\[[^\]\n]{1,48}\]")  # "@[Sam-N0CALL]": who a reply is to, not what it says


class TextSense:
    """EXPERIMENTAL. A very small text classifier that runs on the Pi and learns only from this repeater's own
    "spam" and "fine" marks and its ordinary chat. It keeps counts of short letter groups, never the messages,
    and never sends anything anywhere. Its score is one extra sign: on its own it holds nothing."""
    BITS = 14
    FLOOR = 12.0       # a score below this never counts, whatever the chat looks like
    NEED_HAM = 300     # ordinary messages seen before it speaks at all
    KEEP_HAM = 2000    # recent ordinary-chat scores kept to set the line

    def __init__(self):
        self.c = [{}, {}]            # letter-group counts: [fine, spam]
        self.n = [0.0, 0.0]          # messages learned
        self.t = [0.0, 0.0]          # total counts
        self.ham_scores: list[float] = []

    @staticmethod
    def prep(text: str) -> str:
        t = str(text).lower()
        t = re.sub(r"https?://([^/\s]+)\S*", lambda m: " url_" + m.group(1) + " ", t)
        t = re.sub(r"@\[[^\]]*\]", "@mention", t)
        t = re.sub(r"\b(?=[a-z0-9]*\d)(?=[a-z0-9]*[a-z])[a-z0-9]{6,}\b", "rndtok", t)
        return re.sub(r"\s+", " ", t).strip()

    def feats(self, text: str) -> dict:
        t = self.prep(text)
        mask = (1 << self.BITS) - 1
        out: dict[int, int] = {}
        s = " " + t + " "
        for n in (3, 4, 5):
            for i in range(len(s) - n + 1):
                k = zlib.crc32(s[i:i + n].encode()) & mask
                out[k] = out.get(k, 0) + 1
        for w in t.split():
            k = zlib.crc32(("w" + w).encode()) & mask
            out[k] = out.get(k, 0) + 1
        return out

    def learn(self, text: str, y: int, w: float = 1.0) -> None:
        f = self.feats(text)
        self.n[y] = max(0.0, self.n[y] + w)
        d = self.c[y]
        for k, v in f.items():
            x = d.get(k, 0.0) + v * w
            if x > 0.0001:
                d[k] = x
            else:
                d.pop(k, None)
            self.t[y] = max(0.0, self.t[y] + v * w)

    def score(self, text: str) -> float:
        """How much more it reads like spam you marked than like ordinary chat here (0 = no opinion)."""
        f = self.feats(text)
        if not f:
            return 0.0
        size = 1 << self.BITS
        c0, c1 = self.c[0], self.c[1]
        l0 = math.log(self.t[0] + 0.1 * size)
        l1 = math.log(self.t[1] + 0.1 * size)
        tot = math.log((self.n[1] + 1) / (self.n[0] + 1))
        for k, v in f.items():
            tot += v * ((math.log(c1.get(k, 0.0) + 0.1) - l1) - (math.log(c0.get(k, 0.0) + 0.1) - l0))
        return tot / math.sqrt(sum(f.values()))

    def ready(self) -> bool:
        return self.n[1] >= 1 and self.n[0] >= self.NEED_HAM

    def line(self) -> float:
        """The score a message must beat: above the second-highest of recent ordinary chat, and never below the floor."""
        hs = sorted(self.ham_scores)
        return max(self.FLOOR, (hs[-2] if len(hs) >= 2 else self.FLOOR) + 1.0)

    def note_ham(self, score: float) -> None:
        self.ham_scores.append(round(score, 2))
        del self.ham_scores[:-self.KEEP_HAM]

    def to_dict(self) -> dict:
        return {"c": [{str(k): round(v, 2) for k, v in d.items()} for d in self.c],
                "n": [round(x, 2) for x in self.n], "t": [round(x, 2) for x in self.t],
                "h": self.ham_scores[-self.KEEP_HAM:]}

    def load(self, d: dict) -> None:
        try:
            self.c = [{int(k): float(v) for k, v in dd.items()} for dd in d["c"][:2]]
            self.n = [float(x) for x in d["n"][:2]]
            self.t = [float(x) for x in d["t"][:2]]
            self.ham_scores = [float(x) for x in d.get("h", [])][-self.KEEP_HAM:]
            if len(self.c) != 2 or len(self.n) != 2 or len(self.t) != 2:
                raise ValueError
        except (KeyError, TypeError, ValueError, AttributeError):
            self.__init__()


def smuggled(text: str) -> bool:
    """A message that is (nearly) nothing but long @[...] brackets: words hidden where a reply's name goes, so
    they would otherwise be left out of every text check. Real replies have a short name and their own words."""
    rest = re.sub(r"[^0-9A-Za-z]", "", MENTION.sub(" ", text))
    found = MENTION.findall(text)
    inside = "".join(re.sub(r"[^0-9A-Za-z]", "", m[2:-1]) for m in found)
    # A name can't be this long or wordy: MeshCore names are short, so a bracket like this is hidden text.
    wordy = any(len(m) - 3 > 32 or (len(re.findall(r"[A-Za-z]{2,}", m)) >= 5 and len(re.sub(r"[^0-9A-Za-z]", "", m)) >= 24)
                for m in found)
    return (len(rest) < 8 and len(inside) >= 24) or wordy


def strip_mentions(text: str) -> str:
    """Replace @[name] mentions with a line break, so shared text is never just someone's name
    and rule text never spans a mention (each piece stays a real part of the message). Text smuggled
    inside the brackets is kept (see smuggled)."""
    if smuggled(text):
        return re.sub(r"@\[|\]", "\n", text)
    return MENTION.sub("\n", text)


# A made-up token a sender tacks on so every copy of a message is different: letters and digits mixed, 6 to 12 long,
# standing on its own (not part of a link, a path or a name in a mention).
RANDOM_TOKEN = re.compile(r"(?<![A-Za-z0-9/.=:_@#-])(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{6,12}(?![A-Za-z0-9/.=:_-])")


URL = re.compile(r"https?://[^\s<>\"')\]]+|\b(?:www\.)?[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.(?:com|net|org|uk|io|ly|xyz|info|me|co|app|link|site|online|shop|top|ru|cn|gg|to|tk)/[^\s<>\"')\]]+", re.I)
# A bare web address with no path ("example.co.uk"): only used to keep such messages in front of you, never to hold.
WEB_ADDRESS = re.compile(r"\b(?:www\.)?[a-z0-9][a-z0-9-]*\.(?:co\.uk|org\.uk|com|net|org|uk|io|info|app|xyz|site|online|shop)\b", re.I)
# Pieces of text that mark a link for the links hold (openHop can only match plain text): a scheme or www., the
# common endings followed by a path, and "dot com" spellings.
LINK_MARKS = ["http", "www.", ".com/", ".co.uk/", ".net/", ".org/", ".io/", ".ly/", ".xyz/", " dot com", "(dot)", "[.]"]


def first_link(text: str) -> Optional[str]:
    """The first web link in a message, without its scheme and any trailing punctuation, or None when it is
    too short to tell one page from another."""
    m = URL.search(text)
    if not m:
        return None
    u = re.sub(r"^https?://", "", m.group(0), flags=re.I).rstrip(".,;:!?…")
    return u if len(u) >= 20 else None


def link_host(text: str) -> str:
    """The site of the first web link in a message (however short the link), lower case, or ""."""
    m = URL.search(text)
    if not m:
        return ""
    u = re.sub(r"^https?://", "", m.group(0), flags=re.I).rstrip(".,;:!?…")
    host = u.split("/", 1)[0].lower()
    return host if "." in host else ""


def random_tail_template(text: str) -> Optional[tuple]:
    """For a message that carries a random-looking token outside its @[mentions]: (template, value), where the
    template is the message with each such token replaced and each mention emptied, so copies that differ only in
    the token, or in who they are addressed to, share one. The value is what a block looks for: the text between
    the last mention and the first token (from the mention's closing bracket), or the text before the token when
    there is no mention. None when there is no token or too little text to go on."""
    spans = [m.span() for m in MENTION.finditer(text)]
    hits = [m for m in RANDOM_TOKEN.finditer(text) if not any(a <= m.start() < b for a, b in spans)]
    if not hits:
        return None
    first = hits[0].start()
    before = [m for m in MENTION.finditer(text) if m.end() <= first]
    if before:
        value = text[before[-1].end() - 1:first]
        if len(value.strip()) < 2:      # the bracket and something visible after it
            return None
    else:
        value = text[:first].strip()
        if len(value) < 6:
            return None
    out, last = [], 0
    for m in hits:
        out.append(text[last:m.start()])
        out.append("\x00")
        last = m.end()
    out.append(text[last:])
    return " ".join(MENTION.sub("@[]", "".join(out)).split()), value


# Emoji reactions some companion apps send as ordinary text: "@[Name]" then one emoji (or the emoji first), a new
# line, then an 8-character code worked out from the message being reacted to. A spammer can copy the shape but not
# a code that matches a real message heard here, so only a code that checks out is trusted.
REACTION_CODE = "0123456789abcdefghjkmnpqrstvwxyz"
_REACTION = re.compile(r"^(?:@\[([^\]\n]{1,32})\]([^\s@\[\]]{1,16})|([^\s@\[\]]{1,16})@\[([^\]\n]{1,32})\])\n"
                       r"([0-9A-HJKMNP-TV-Za-hjkmnp-tv-z]{8})$")


def _one_emoji(t: str) -> bool:
    """One emoji, allowing a variation selector, skin tone or joined sequence: nothing ordinary in it."""
    if not t or len(t) > 16:
        return False
    if not any(ord(ch) >= 0x2190 and ch not in "\u200d\ufe0f" and not 0x1F3FB <= ord(ch) <= 0x1F3FF for ch in t):
        return False
    return all(ord(ch) >= 0x2190 or ch in "\u200d\ufe0f\u20e3" for ch in t) \
        and sum(1 for ch in t if ord(ch) >= 0x1F000 or 0x2190 <= ord(ch) < 0x2C00) <= 4 + t.count("\u200d")


def reaction_parts(text: str) -> Optional[tuple]:
    """(name reacted to, emoji, code) for text in a reaction's shape, else None."""
    m = _REACTION.match(text or "")
    if not m:
        return None
    name, emoji = (m.group(1), m.group(2)) if m.group(1) is not None else (m.group(4), m.group(3))
    if not name.strip() or not _one_emoji(emoji):
        return None
    return name, emoji, m.group(5).lower()


def reaction_code(text: str, sent: int) -> str:
    """The code a reaction to this message carries: its text and its sender's time, hashed, first 5 bytes,
    written in Crockford's base 32."""
    d = hashlib.sha256(text.encode("utf-8") + struct.pack("<I", int(sent) & 0xFFFFFFFF)).digest()[:5]
    n = int.from_bytes(d, "big")
    return "".join(REACTION_CODE[(n >> (35 - 5 * i)) & 31] for i in range(8))


# The shapes bot output and bot commands take. openHop's rules match fixed, case-sensitive text, so each shape
# is one rule, and the counting here uses exactly the same tests: what is counted is what a rule would stop.
PUBLIC_BOT_SHAPES = (("starts_with", ("!",)), ("contains", ("SNR", "RSSI")), ("contains", ("Hops:", "Path:")))


def bot_shaped(text: str) -> bool:
    t = text or ""
    return any(all(t.startswith(v) for v in vals) if op == "starts_with" else all(v in t for v in vals)
               for op, vals in PUBLIC_BOT_SHAPES)


# Sigstore's public keys, from its published trusted root: the authority that issues signing certificates
# (its intermediate and root, in that order) and the public logs that record each signing. When Sigstore
# changes them, the updater reads its published list instead (fetch_sigstore_root), so updates carry on.
SIGSTORE_PINNED = {
    "certificateAuthorities": [{"validFor": {"start": "2022-04-13T20:06:15Z"}, "certChain": {"certificates": [
        {"rawBytes": ("MIICGjCCAaGgAwIBAgIUALnViVfnU0brJasmRkHrn/UnfaQwCgYIKoZIzj0EAwMwKjEVMBMGA1UEChMMc2lnc3RvcmUuZGV2MREw"
                      "DwYDVQQDEwhzaWdzdG9yZTAeFw0yMjA0MTMyMDA2MTVaFw0zMTEwMDUxMzU2NThaMDcxFTATBgNVBAoTDHNpZ3N0b3JlLmRldjEe"
                      "MBwGA1UEAxMVc2lnc3RvcmUtaW50ZXJtZWRpYXRlMHYwEAYHKoZIzj0CAQYFK4EEACIDYgAE8RVS/ysH+NOvuDZyPIZtilgUF9Nl"
                      "arYpAd9HP1vBBH1U5CV77LSS7s0ZiH4nE7Hv7ptS6LvvR/STk798LVgMzLlJ4HeIfF3tHSaexLcYpSASr1kS0N/RgBJz/9jWCiXn"
                      "o3sweTAOBgNVHQ8BAf8EBAMCAQYwEwYDVR0lBAwwCgYIKwYBBQUHAwMwEgYDVR0TAQH/BAgwBgEB/wIBADAdBgNVHQ4EFgQU39Pp"
                      "z1YkEZb5qNjpKFWixi4YZD8wHwYDVR0jBBgwFoAUWMAeX5FFpWapesyQoZMi0CrFxfowCgYIKoZIzj0EAwMDZwAwZAIwPCsQK4DY"
                      "iZYDPIaDi5HFKnfxXx6ASSVmERfsynYBiX2X6SJRnZU84/9DZdnFvvxmAjBOt6QpBlc4J/0DxvkTCqpclvziL6BCCPnjdlIB3Pu3"
                      "BxsPmygUY7Ii2zbdCdliiow=")},
        {"rawBytes": ("MIIB9zCCAXygAwIBAgIUALZNAPFdxHPwjeDloDwyYChAO/4wCgYIKoZIzj0EAwMwKjEVMBMGA1UEChMMc2lnc3RvcmUuZGV2MREw"
                      "DwYDVQQDEwhzaWdzdG9yZTAeFw0yMTEwMDcxMzU2NTlaFw0zMTEwMDUxMzU2NThaMCoxFTATBgNVBAoTDHNpZ3N0b3JlLmRldjER"
                      "MA8GA1UEAxMIc2lnc3RvcmUwdjAQBgcqhkjOPQIBBgUrgQQAIgNiAAT7XeFT4rb3PQGwS4IajtLk3/OlnpgangaBclYpsYBr5i+4"
                      "ynB07ceb3LP0OIOZdxexX69c5iVuyJRQ+Hz05yi+UF3uBWAlHpiS5sh0+H2GHE7SXrk1EC5m1Tr19L9gg92jYzBhMA4GA1UdDwEB"
                      "/wQEAwIBBjAPBgNVHRMBAf8EBTADAQH/MB0GA1UdDgQWBBRYwB5fkUWlZql6zJChkyLQKsXF+jAfBgNVHSMEGDAWgBRYwB5fkUWl"
                      "Zql6zJChkyLQKsXF+jAKBggqhkjOPQQDAwNpADBmAjEAj1nHeXZp+13NWBNa+EDsDP8G1WWg1tCMWP/WHPqpaVo0jhsweNFZgSs0"
                      "eE7wYI4qAjEA2WB9ot98sIkoF3vZYdd3/VtWB5b9TNMea7Ix/stJ5TfcLLeABLE4BNJOsQ4vnBHJ")},
    ]}}],
    "tlogs": [
        {"logId": {"keyId": "wNI9atQGlz+VWfO6LRygH4QUfY/8W4RFwiT5i5WRgB0="}, "publicKey": {"validFor": {"start": "2021-01-12T11:53:27Z"},
         "rawBytes": ("MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE2G2Y+2tabdTV5BcGiBIx0a9fAFwrkBbmLSGtks4L3qX6yYY0zufBnhC8Ur/iy55G"
                      "hWP/9A/bY2LhC30M9+RYtw==")}},
        {"logId": {"keyId": "zxGZFVvd0FEmjR8WrFwMdcAJ9vtaY/QXf44Y1wUeP6A="}, "publicKey": {"validFor": {"start": "2025-09-23T00:00:00Z"},
         "rawBytes": ("MCowBQYDK2VwAyEAt8rlp1knGwjfbcXAYPYAkn0XiLz1x8O4t0YkEhie244=")}},
    ]}


SIGSTORE_ISSUER = "https://token.actions.githubusercontent.com"
SIGSTORE_TUF = "https://tuf-repo-cdn.sigstore.dev"


def _der(b: bytes, i: int = 0) -> tuple:
    """The DER item starting at i: (tag, where its content starts, where it ends)."""
    tag, n, j = b[i], b[i + 1], i + 2
    if n & 0x80:
        k = n & 0x7F
        if not 0 < k <= 4:
            raise ValueError("bad DER length")
        n, j = int.from_bytes(b[j:j + k], "big"), j + k
    if j + n > len(b):
        raise ValueError("short DER item")
    return tag, j, j + n


def _der_items(b: bytes, start: int, end: int) -> list:
    """The items inside a DER container: (tag, content start, end, item start) each."""
    out, i = [], start
    while i < end:
        t, s, e = _der(b, i)
        out.append((t, s, e, i))
        i = e
    return out


def _oid(b: bytes) -> str:
    v, x = [b[0] // 40, b[0] % 40], 0
    for c in b[1:]:
        x = (x << 7) | (c & 0x7F)
        if not c & 0x80:
            v.append(x)
            x = 0
    return ".".join(map(str, v))


def _der_time(tag: int, s: bytes) -> float:
    f = "%y%m%d%H%M%SZ" if tag == 0x17 else "%Y%m%d%H%M%SZ"
    return datetime.datetime.strptime(s.decode(), f).replace(tzinfo=datetime.timezone.utc).timestamp()


def x509_parts(der: bytes) -> dict:
    """The parts of an X.509 certificate that the build check needs, read straight from its DER bytes."""
    _, s, e = _der(der)
    top = _der_items(der, s, e)
    tbs, sig = top[0], top[2]
    f = _der_items(der, tbs[1], tbs[2])
    k = 1 if f[0][0] == 0xA0 else 0
    issuer, validity, subject, spki = f[k + 2], f[k + 3], f[k + 4], f[k + 5]
    nb, na = _der_items(der, validity[1], validity[2])[:2]
    exts = {}
    for x in f[k + 6:]:
        if x[0] != 0xA3:
            continue
        seq = _der_items(der, x[1], x[2])[0]
        for ext in _der_items(der, seq[1], seq[2]):
            it = _der_items(der, ext[1], ext[2])
            exts[_oid(der[it[0][1]:it[0][2]])] = der[it[-1][1]:it[-1][2]]
    return {"tbs": der[tbs[3]:tbs[2]], "sig": der[sig[1] + 1:sig[2]],
            "issuer": der[issuer[3]:issuer[2]], "subject": der[subject[3]:subject[2]], "spki": der[spki[3]:spki[2]],
            "not_before": _der_time(der[nb[3]], der[nb[1]:nb[2]]), "not_after": _der_time(der[na[3]], der[na[1]:na[2]]),
            "exts": exts}


def _sig_ok(spki: bytes, data: bytes, sig: bytes) -> bool:
    """A signature by the key in spki (ECDSA P-256/384 or Ed25519), checked with pycryptodome."""
    try:
        from Crypto.Hash import SHA256 as _H256, SHA384 as _H384, SHA512 as _H512  # nosec B413 (pycryptodome, maintained)
        from Crypto.PublicKey import ECC as _ECC  # nosec B413
        from Crypto.Signature import DSS as _DSS, eddsa as _ed  # nosec B413
        key = _ECC.import_key(spki)
        if str(key.curve).lower().startswith("ed"):
            _ed.new(key, "rfc8032").verify(data, sig)
        else:
            h = {256: _H256, 384: _H384, 521: _H512}[key.pointQ.size_in_bits()]
            _DSS.new(key, "fips-186-3", encoding="der").verify(h.new(data), sig)
        return True
    except (ImportError, ValueError, TypeError, KeyError, IndexError):
        return False


def _iso_ts(v) -> Optional[float]:
    try:
        return datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp() if v else None
    except ValueError:
        return None


def sigstore_trust(root: dict) -> dict:
    """Sigstore's trusted root (its published JSON form) as the keys the build check uses."""
    cas, logs = [], {}
    for ca in root.get("certificateAuthorities") or []:
        certs = [base64.b64decode(c["rawBytes"]) for c in ca["certChain"]["certificates"]]
        vf = ca.get("validFor") or {}
        cas.append({"certs": certs, "start": _iso_ts(vf.get("start")) or 0, "end": _iso_ts(vf.get("end"))})
    for t in root.get("tlogs") or []:
        vf = t["publicKey"].get("validFor") or {}
        logs[base64.b64decode(t["logId"]["keyId"])] = {"key": base64.b64decode(t["publicKey"]["rawBytes"]),
                                                       "start": _iso_ts(vf.get("start")) or 0, "end": _iso_ts(vf.get("end"))}
    return {"cas": cas, "logs": logs}


# Sigstore's update repository root (version 16, from github.com/sigstore/root-signing; keys and roles only), the
# starting point for reading its published keys safely: each newer root must be signed by enough of the previous
# root's key holders and its own, and every other file by the keys this chain names (The Update Framework, TUF).
SIGSTORE_TUF_ROOT = json.loads(
    '{"_type":"root","consistent_snapshot":true,"expires":"2027-04-22T19:27:31Z","keys":{"0c87432c3bf09fd99189fdc32'
    'fa5eaedf4e4a5fac7bab73fa04a2e0fc64af6f5":{"keyid_hash_algorithms":["sha256","sha512"],"keytype":"ecdsa","keyva'
    'l":{"public":"-----BEGIN PUBLIC KEY-----\\nMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEWRiGr5+j+3J5SsH+Ztr5nE2H2wO7\\nBV'
    '+nO3s93gLca18qTOzHY1oWyAGDykMSsGTUBSt9D+An0KfKsD2mfSM42Q==\\n-----END PUBLIC KEY-----\\n"},"scheme":"ecdsa-sha2-'
    'nistp256"},"183e64f37670dc13ca0d28995a3053f3740954ddce44321a41e46534cf44e632":{"keytype":"ecdsa","keyval":{"pu'
    'blic":"-----BEGIN PUBLIC KEY-----\\nMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEMxpPOJCIZ5otG4106fGJseEQi3V9\\npkMYQ4uyV'
    '9Tj1M7WHXIyLG+jkfvuG0glQ1JZbRZZBV3gAR4sojdGHISeow==\\n-----END PUBLIC KEY-----\\n"},"scheme":"ecdsa-sha2-nistp25'
    '6"},"22f4caec6d8e6f9555af66b3d4c3cb06a3bb23fdc7e39c916c61f462e6f52b06":{"keyid_hash_algorithms":["sha256","sha'
    '512"],"keytype":"ecdsa","keyval":{"public":"-----BEGIN PUBLIC KEY-----\\nMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEzB'
    'zVOmHCPojMVLSI364WiiV8NPrD\\n6IgRxVliskz/v+y3JER5mcVGcONliDcWMC5J2lfHmjPNPhb4H7xm8LzfSA==\\n-----END PUBLIC KEY-'
    '----\\n"},"scheme":"ecdsa-sha2-nistp256"},"61643838125b440b40db6942f5cb5a31c0dc04368316eb2aaa58b95904a58222":{"'
    'keyid_hash_algorithms":["sha256","sha512"],"keytype":"ecdsa","keyval":{"public":"-----BEGIN PUBLIC KEY-----\\nM'
    'FkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEinikSsAQmYkNeH5eYq/CnIzLaacO\\nxlSaawQDOwqKy/tCqxq5xxPSJc21K4WIhs9GyOkKfzueY'
    '3GILzcMJZ4cWw==\\n-----END PUBLIC KEY-----\\n"},"scheme":"ecdsa-sha2-nistp256"},"a687e5bf4fab82b0ee58d46e05c9535'
    '145a2c9afb458f43d42b45ca0fdce2a70":{"keyid_hash_algorithms":["sha256","sha512"],"keytype":"ecdsa","keyval":{"p'
    'ublic":"-----BEGIN PUBLIC KEY-----\\nMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE0ghrh92Lw1Yr3idGV5WqCtMDB8Cx\\n+D8hdC4w'
    '2ZLNIplVRoVGLskYa3gheMyOjiJ8kPi15aQ2//7P+oj7UvJPGw==\\n-----END PUBLIC KEY-----\\n"},"scheme":"ecdsa-sha2-nistp2'
    '56"},"e71a54d543835ba86adad9460379c7641fb8726d164ea766801a1c522aba7ea2":{"keyid_hash_algorithms":["sha256","sh'
    'a512"],"keytype":"ecdsa","keyval":{"public":"-----BEGIN PUBLIC KEY-----\\nMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEE'
    'Xsz3SZXFb8jMV42j6pJlyjbjR8K\\nN3Bwocexq6LMIb5qsWKOQvLN16NUefLc4HswOoumRsVVaajSpQS6fobkRw==\\n-----END PUBLIC KEY'
    '-----\\n"},"scheme":"ecdsa-sha2-nistp256"}},"roles":{"root":{"keyids":["e71a54d543835ba86adad9460379c7641fb8726'
    'd164ea766801a1c522aba7ea2","22f4caec6d8e6f9555af66b3d4c3cb06a3bb23fdc7e39c916c61f462e6f52b06","61643838125b440'
    'b40db6942f5cb5a31c0dc04368316eb2aaa58b95904a58222","a687e5bf4fab82b0ee58d46e05c9535145a2c9afb458f43d42b45ca0fd'
    'ce2a70","183e64f37670dc13ca0d28995a3053f3740954ddce44321a41e46534cf44e632"],"threshold":3},"snapshot":{"keyids'
    '":["0c87432c3bf09fd99189fdc32fa5eaedf4e4a5fac7bab73fa04a2e0fc64af6f5"],"threshold":1,"x-tuf-on-ci-expiry-perio'
    'd":3650,"x-tuf-on-ci-signing-period":365},"targets":{"keyids":["e71a54d543835ba86adad9460379c7641fb8726d164ea7'
    '66801a1c522aba7ea2","22f4caec6d8e6f9555af66b3d4c3cb06a3bb23fdc7e39c916c61f462e6f52b06","61643838125b440b40db69'
    '42f5cb5a31c0dc04368316eb2aaa58b95904a58222","a687e5bf4fab82b0ee58d46e05c9535145a2c9afb458f43d42b45ca0fdce2a70"'
    ',"183e64f37670dc13ca0d28995a3053f3740954ddce44321a41e46534cf44e632"],"threshold":3},"timestamp":{"keyids":["0c'
    '87432c3bf09fd99189fdc32fa5eaedf4e4a5fac7bab73fa04a2e0fc64af6f5"],"threshold":1,"x-tuf-on-ci-expiry-period":7,"'
    'x-tuf-on-ci-signing-period":6}},"spec_version":"1.0","version":16}')


def canonical_json(o) -> bytes:
    """JSON as TUF signs it (OLPC canonical form): sorted keys, no spaces, only quote and backslash escaped."""
    def enc(x):
        if isinstance(x, bool):
            return "true" if x else "false"
        if x is None:
            return "null"
        if isinstance(x, int):
            return str(x)
        if isinstance(x, str):
            return '"' + x.replace("\\", "\\\\").replace('"', '\\"') + '"'
        if isinstance(x, (list, tuple)):
            return "[" + ",".join(enc(i) for i in x) + "]"
        if isinstance(x, dict):
            return "{" + ",".join(enc(str(k)) + ":" + enc(v) for k, v in sorted(x.items())) + "}"
        raise ValueError("not canonical JSON")
    return enc(o).encode("utf-8")


def _tuf_key_ok(key: dict, data: bytes, sig_hex: str) -> bool:
    """One TUF signature: ECDSA P-256 with SHA-256, the key given as PEM or (in Sigstore's oldest roots) a hex point."""
    try:
        from Crypto.Hash import SHA256 as _H  # nosec B413 (pycryptodome, maintained)
        from Crypto.PublicKey import ECC as _ECC  # nosec B413
        from Crypto.Signature import DSS as _DSS  # nosec B413
        if key.get("scheme") != "ecdsa-sha2-nistp256":
            return False
        pub = str((key.get("keyval") or {}).get("public") or "")
        if pub.startswith("-----BEGIN"):
            k = _ECC.import_key(pub)
        else:
            b = bytes.fromhex(pub)
            if len(b) != 65 or b[0] != 4:
                return False
            k = _ECC.construct(curve="P-256", point_x=int.from_bytes(b[1:33], "big"), point_y=int.from_bytes(b[33:], "big"))
        if k.pointQ.size_in_bits() != 256 or str(k.curve).lower().startswith("ed"):
            return False
        _DSS.new(k, "fips-186-3", encoding="der").verify(_H.new(data), bytes.fromhex(sig_hex))
        return True
    except (ImportError, ValueError, TypeError, KeyError, IndexError):
        return False


def tuf_signed(md: dict, root: dict, role: str) -> bool:
    """md carries signatures from at least the threshold of distinct keys the root names for role."""
    r = (root.get("roles") or {}).get(role) or {}
    ids, need = set(r.get("keyids") or []), int(r.get("threshold") or 0)
    if need < 1:
        return False
    data, good = canonical_json(md["signed"]), set()
    for s in md.get("signatures") or []:
        kid = s.get("keyid")
        if kid in ids and kid not in good and kid in (root.get("keys") or {}) and \
                _tuf_key_ok(root["keys"][kid], data, str(s.get("sig") or "")):
            good.add(kid)
    return len(good) >= need


def _tuf_fresh(signed: dict, kind: str, now: float):
    if signed.get("_type") != kind:
        raise ValueError(f"Sigstore's {kind} file is the wrong kind")
    if not re.fullmatch(r"1\.\d+(?:\.\d+)?", str(signed.get("spec_version") or "")):   # the TUF format this checker follows
        raise ValueError(f"Sigstore's {kind} file uses a format this version doesn't know")
    if (_iso_ts(signed.get("expires")) or 0) <= now:
        raise ValueError(f"Sigstore's {kind} file has expired")


def _tuf_hash_ok(raw: bytes, meta: dict) -> bool:
    if meta.get("length") is not None and len(raw) != int(meta["length"]):
        return False
    for alg, want in (meta.get("hashes") or {}).items():
        if alg in ("sha256", "sha512") and hashlib.new(alg, raw).hexdigest() != str(want).lower():
            return False
    return True


def fetch_sigstore_root(get=None, seen: Optional[dict] = None, now: Optional[float] = None) -> tuple:
    """Sigstore's published trusted root, read from its own update repository (not GitHub) the way TUF requires:
    newer roots each signed by enough of the previous root's key holders and their own, then the timestamp,
    snapshot and targets files signed by the keys the root names, none expired or older than one seen before, and
    the trusted root file matching the size and checksums the signed targets file lists. Used only when a build
    record was signed with keys SpamGuard doesn't carry. get(url) gives bytes, or None when there is no such file.
    seen: what was trusted last time (a newer root and version numbers). Returns (keys, what to remember)."""
    def _get(url):
        req = urllib.request.Request(url, headers={"User-Agent": f"openhop-spamguard/{VERSION}"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:  # nosec B310 (fixed https address)
                return r.read(2 * 1024 * 1024)
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return None
            raise
    get = get or _get
    now = now if now is not None else time.time()
    seen = dict(seen or {})
    root = seen["root"] if isinstance(seen.get("root"), dict) and \
        int(seen["root"].get("version") or 0) > SIGSTORE_TUF_ROOT["version"] else SIGSTORE_TUF_ROOT
    for _ in range(64):   # Sigstore changes its root a few times a year
        n = int(root["version"]) + 1
        raw = get(f"{SIGSTORE_TUF}/{n}.root.json")
        if raw is None:
            break
        new = json.loads(raw)
        ns = new.get("signed") or {}
        if ns.get("_type") != "root" or ns.get("version") != n:
            raise ValueError("Sigstore's next root has the wrong version")
        if not (tuf_signed(new, root, "root") and tuf_signed(new, ns, "root")):
            raise ValueError("Sigstore's next root isn't signed by enough of its key holders")
        root = ns
    _tuf_fresh(root, "root", now)
    ts = json.loads(get(f"{SIGSTORE_TUF}/timestamp.json") or b"null")
    if not ts or not tuf_signed(ts, root, "timestamp"):
        raise ValueError("Sigstore's timestamp file isn't signed by its key")
    tss = ts["signed"]
    _tuf_fresh(tss, "timestamp", now)
    smeta = tss["meta"]["snapshot.json"]
    if int(tss["version"]) < int(seen.get("timestamp") or 0) or int(smeta["version"]) < int(seen.get("snapshot") or 0):
        raise ValueError("Sigstore's timestamp file is older than one seen before")
    raw = get(f"{SIGSTORE_TUF}/{int(smeta['version'])}.snapshot.json")
    if raw is None or not _tuf_hash_ok(raw, smeta):
        raise ValueError("Sigstore's snapshot file is missing or doesn't match")
    sn = json.loads(raw)
    if not tuf_signed(sn, root, "snapshot") or sn["signed"].get("version") != smeta["version"]:
        raise ValueError("Sigstore's snapshot file isn't signed by its key")
    _tuf_fresh(sn["signed"], "snapshot", now)
    tmeta = sn["signed"]["meta"]["targets.json"]
    if int(tmeta["version"]) < int(seen.get("targets") or 0):
        raise ValueError("Sigstore's targets file is older than one seen before")
    raw = get(f"{SIGSTORE_TUF}/{int(tmeta['version'])}.targets.json")
    if raw is None or not _tuf_hash_ok(raw, tmeta):
        raise ValueError("Sigstore's targets file is missing or doesn't match")
    tg = json.loads(raw)
    if not tuf_signed(tg, root, "targets") or tg["signed"].get("version") != tmeta["version"]:
        raise ValueError("Sigstore's targets file isn't signed by enough of its key holders")
    _tuf_fresh(tg["signed"], "targets", now)
    meta = tg["signed"]["targets"]["trusted_root.json"]
    want = str((meta.get("hashes") or {}).get("sha256") or "")
    if not re.fullmatch(r"[0-9a-f]{64}", want):
        raise ValueError("Sigstore's list has no checksum")
    raw = get(f"{SIGSTORE_TUF}/targets/{want}.trusted_root.json")
    if raw is None or not _tuf_hash_ok(raw, meta):
        raise ValueError("Sigstore's list didn't match its checksum")
    keep = {"root": root if root is not SIGSTORE_TUF_ROOT else None, "timestamp": int(tss["version"]),
            "snapshot": int(smeta["version"]), "targets": int(tmeta["version"])}
    return sigstore_trust(json.loads(raw)), keep


def _merkle_ok(idx: int, size: int, leaf: bytes, path: list, root: bytes) -> bool:
    """An inclusion proof in a transparency log (RFC 9162, 2.1.3.2)."""
    if not 0 <= idx < size:
        return False
    fn, sn, r = idx, size - 1, leaf
    for p in path:
        if sn == 0:
            return False
        if fn & 1 or fn == sn:
            r = hashlib.sha256(b"\x01" + p + r).digest()
            while fn and not fn & 1:
                fn, sn = fn >> 1, sn >> 1
        else:
            r = hashlib.sha256(b"\x01" + r + p).digest()
        fn, sn = fn >> 1, sn >> 1
    return sn == 0 and r == root


def _tlog_ok(entry: dict, key: bytes) -> bool:
    """The log vouches for this entry: its signed promise to include it, or a proof that it did, against a root the
    log signed."""
    body = entry["canonicalizedBody"]
    prom = (entry.get("inclusionPromise") or {}).get("signedEntryTimestamp")
    if prom:
        msg = json.dumps({"body": body, "integratedTime": int(entry["integratedTime"]),
                          "logID": base64.b64decode(entry["logId"]["keyId"]).hex(), "logIndex": int(entry["logIndex"])},
                         sort_keys=True, separators=(",", ":")).encode()
        if _sig_ok(key, msg, base64.b64decode(prom)):
            return True
    pr = entry.get("inclusionProof")
    if not pr:
        return False
    root, size = base64.b64decode(pr["rootHash"]), int(pr["treeSize"])
    leaf = hashlib.sha256(b"\x00" + base64.b64decode(body)).digest()
    if not _merkle_ok(int(pr["logIndex"]), size, leaf, [base64.b64decode(h) for h in pr.get("hashes") or []], root):
        return False
    text, _, sigs = str((pr.get("checkpoint") or {}).get("envelope") or "").partition("\n\n")
    lines = text.split("\n")
    if len(lines) < 3 or lines[1] != str(size) or base64.b64decode(lines[2]) != root:
        return False
    for line in sigs.splitlines():
        if line.startswith("— "):
            raw = base64.b64decode(line.rsplit(" ", 1)[-1])
            if len(raw) > 4 and _sig_ok(key, (text + "\n").encode(), raw[4:]):
                return True
    return False


def _pem_der(b64pem: str) -> bytes:
    pem = base64.b64decode(b64pem).decode("ascii", "replace")
    return base64.b64decode("".join(x for x in pem.splitlines() if x and not x.startswith("-----")))


def _bundle_ok(b: dict, digest: str, repo: str, workflow: str, trust: dict) -> Optional[bool]:
    """One Sigstore bundle: True if it proves this file was built by this project's release workflow, False if not,
    None if it was signed with keys not in trust (so Sigstore's published list is worth a look)."""
    env = b["dsseEnvelope"]
    payload = base64.b64decode(env["payload"])
    st = json.loads(payload)
    if st.get("predicateType") != "https://slsa.dev/provenance/v1":
        return False
    if not any((x.get("digest") or {}).get("sha256") == digest for x in st.get("subject") or []):
        return False
    wf = st["predicate"]["buildDefinition"]["externalParameters"]["workflow"]
    if wf.get("repository") != f"https://github.com/{repo}" or wf.get("path") != workflow:
        return False
    vm = b["verificationMaterial"]
    der = base64.b64decode((vm.get("certificate") or {}).get("rawBytes")
                           or vm["x509CertificateChain"]["certificates"][0]["rawBytes"])
    leaf = x509_parts(der)
    # the certificate's own facts: issued for GitHub's sign-in, to exactly this workflow, for signing code
    ex = leaf["exts"]
    who = ex.get("1.3.6.1.4.1.57264.1.8")
    if who is not None:
        _, s, e = _der(who)
        who = who[s:e]
    else:
        who = ex.get("1.3.6.1.4.1.57264.1.1")
    if who != SIGSTORE_ISSUER.encode():
        return False
    san = ex.get("2.5.29.17") or b""
    _, s, e = _der(san) if san else (0, 0, 0)
    uris = [san[x[1]:x[2]].decode("utf-8", "replace") for x in _der_items(san, s, e) if x[0] == 0x86] if san else []
    base = f"https://github.com/{repo}/{workflow}@"
    if not any(u == base + "refs/heads/main" or re.fullmatch(re.escape(base) + r"refs/tags/v\d+(\.\d+){1,3}", u) for u in uris):
        return False
    eku = ex.get("2.5.29.37") or b""
    if eku:
        _, s, e = _der(eku)
        if "1.3.6.1.5.5.7.3.3" not in [_oid(eku[x[1]:x[2]]) for x in _der_items(eku, s, e)]:
            return False
    # the signature over the build record
    ptype = env["payloadType"].encode()
    pae = b"DSSEv1 %d %s %d %s" % (len(ptype), ptype, len(payload), payload)
    sigs = [base64.b64decode(sg["sig"]) for sg in env.get("signatures") or []]
    if not any(_sig_ok(leaf["spki"], pae, sg) for sg in sigs):
        return False
    # the public log recorded this signing, while the certificate was valid
    entries = [t for t in vm.get("tlogEntries") or [] if t.get("integratedTime")]
    if not entries:
        return False
    unknown = False
    for t in entries:
        when = int(t["integratedTime"])
        if not leaf["not_before"] <= when <= leaf["not_after"]:
            continue
        body = json.loads(base64.b64decode(t["canonicalizedBody"]))
        spec = body.get("spec") or {}
        if body.get("kind") != "dsse" or (spec.get("payloadHash") or {}).get("value") != hashlib.sha256(payload).hexdigest():
            continue
        if not any(base64.b64decode(x.get("signature") or "") in sigs and _pem_der(x.get("verifier") or "") == der
                   for x in spec.get("signatures") or []):
            continue
        lg = trust["logs"].get(base64.b64decode(t["logId"]["keyId"]))
        if lg is None:
            unknown = True
            continue
        if when < lg["start"] or (lg["end"] and when > lg["end"]) or not _tlog_ok(t, lg["key"]):
            continue
        # and the certificate came from Sigstore's certificate authority, valid at that time
        for ca in trust["cas"]:
            if when < ca["start"] or (ca["end"] and when > ca["end"]) or not ca["certs"]:
                continue
            chain = [x509_parts(c) for c in ca["certs"]]
            if chain[0]["subject"] != leaf["issuer"] or not _sig_ok(chain[0]["spki"], leaf["tbs"], leaf["sig"]):
                continue
            if all(chain[i]["not_before"] <= when <= chain[i]["not_after"] and
                   _sig_ok(chain[i + 1]["spki"] if i + 1 < len(chain) else chain[i]["spki"], chain[i]["tbs"], chain[i]["sig"])
                   for i in range(len(chain))):
                return True
        unknown = True
    return None if unknown else False


def attestation_ok(got: dict, digest: str, repo: str, workflow: str, trust: Optional[dict] = None, more=None) -> bool:
    """GitHub's records for a file include a build provenance that Sigstore's checks accept: it names the file's
    sha256 and this project's release workflow; its certificate was issued by Sigstore's certificate authority, for
    GitHub's own sign-in, to exactly that workflow; and Sigstore's public log recorded the signing while the
    certificate was valid. trust: Sigstore's keys (those built in unless given). more: called when a record was made
    with keys not built in, to read Sigstore's published list (or None)."""
    trust = trust or sigstore_trust(SIGSTORE_PINNED)
    for a in (got or {}).get("attestations") or []:
        try:
            r = _bundle_ok(a["bundle"], digest, repo, workflow, trust)
            if r is None and more is not None:
                t2 = more()
                r = bool(t2) and _bundle_ok(a["bundle"], digest, repo, workflow, t2)
            if r:
                return True
        except (KeyError, ValueError, TypeError, IndexError, UnicodeDecodeError, AttributeError):
            continue
    return False


def shared_template(a: str, b: str) -> Optional[str]:
    """Two messages that are one fixed text with a short part that changes (a welcome bot greeting each new name,
    say): the fixed text around the changing part, else None."""
    wa, wb = a.split(" "), b.split(" ")
    i = 0
    while i < min(len(wa), len(wb)) and wa[i] == wb[i]:
        i += 1
    j = 0
    while j < min(len(wa), len(wb)) - i and wa[-1 - j] == wb[-1 - j]:
        j += 1
    pre, suf = " ".join(wa[:i]), " ".join(wa[len(wa) - j:]) if j else ""
    ma, mb = " ".join(wa[i:len(wa) - j]), " ".join(wb[i:len(wb) - j])
    keep = len(pre) + len(suf)
    if not ma or not mb or ma == mb or keep < 20 or len(ma) > 32 or len(mb) > 32 or keep < 0.6 * len(a) or keep < 0.6 * len(b):
        return None
    return pre + "\x00" + suf


def longest_piece(text: str) -> str:
    return max((p.strip() for p in text.split("\n")), key=len, default="")


# Scripts whose vowel and sound marks are part of the letters (Indic, Thai, Lao, Tibetan, Myanmar, Khmer, kana):
# the marks are kept when comparing, where accents on Latin, Greek and Cyrillic letters are dropped.
MARKED_SCRIPTS = re.compile("[\u0900-\u0dff\u0e00-\u0eff\u0f00-\u0fff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff]")


def _strip_marks(t: str) -> str:
    """Drop combining accents, except after letters of the scripts above."""
    if not MARKED_SCRIPTS.search(t):
        return "".join(ch for ch in t if not unicodedata.combining(ch))
    out: list = []
    base = ""
    for ch in t:
        if unicodedata.category(ch).startswith("M"):
            if base and MARKED_SCRIPTS.match(base):
                out.append(ch)
            continue
        out.append(ch)
        base = ch
    return unicodedata.normalize("NFC", "".join(out))


def _split_words(t: str) -> str:
    """Collapse punctuation to single spaces without cutting a word at its vowel signs."""
    def run(m):
        marks = "".join(ch for ch in m.group(0) if unicodedata.category(ch).startswith("M"))
        return marks + (" " if len(marks) < len(m.group(0)) else "")
    return re.sub(r"[\W_]+", run, t)


def normalise(text: str) -> str:
    """Fold case, strip invisible characters and emoji, map look-alikes, collapse punctuation.
    @[name] mentions are left out. Messages that are (nearly) all emoji are described by their emoji instead."""
    text = re.sub(r"@\[|\]", " ", text) if smuggled(text) else MENTION.sub(" ", text)
    t = unicodedata.normalize("NFKC", SUPERSCRIPTS.sub("", TAG_CHARS.sub("", text))).translate(ZERO_WIDTH).casefold()
    t = _strip_marks(unicodedata.normalize("NFKD", t))
    # "!" and "|" stand in for a letter only inside a word; at the end of one they are punctuation
    t = re.sub(r"(?<![^\W_])[!|]|[!|](?![^\W_])", " ", t)
    # Look-alike letters are mapped to Latin in a mostly-Latin message, or inside a word that mixes scripts.
    # A message written in another script keeps its own letters, so it is still compared like any other.
    if len(re.findall("[a-z]", t)) * 2 >= len(re.findall(r"[^\W\d_]", t)):
        t = t.translate(CONFUSABLES)
    else:
        t = re.sub(r"[^\W_]+", lambda m: m.group(0).translate(CONFUSABLES) if re.search("[a-z]", m.group(0)) else m.group(0), t)
    words = (_split_words(t) if MARKED_SCRIPTS.search(t) else re.sub(r"[\W_]+", " ", t)).strip()
    if len(words.replace(" ", "")) < 8:
        emo = emoji_tokens(text)
        if len(emo) >= 3:
            return ("emoji " + " ".join(emo) + " " + words).strip()
    return words


def shingles(norm: str, n: int = 4) -> frozenset:
    s = norm.replace(" ", "")
    if len(s) <= n:
        return frozenset([s]) if s else frozenset()
    return frozenset(s[i:i + n] for i in range(len(s) - n + 1))


def is_obfuscated(text: str, name: bool = False) -> bool:
    """Tricks used to make copies of a message look different:
    hidden characters or emoji placed inside words, invisible tag letters,
    or Latin words mixed with look-alike Cyrillic/Greek letters.
    Ordinary emoji between words, and joiners inside emoji (e.g. family emoji) are fine."""
    if TAG_CHARS.search(text) and not re.search("\U0001F3F4[\U000E0020-\U000E007F]+\U000E007F", text):
        return True  # tag letters, other than in subdivision flags such as England's
    hidden = "\u200b\u200c\u200d\u2060\ufeff\u00ad\u180e"
    if re.search(f"[A-Za-z0-9][{hidden}]+[A-Za-z0-9]", text) or re.search("[\u200b\u2060\ufeff\u00ad\u180e]", text):
        return True
    # An emoji wedged between letters of one word: "Bu🔥ilt". Not for display names, where a
    # symbol inside the name is just styling ("HDZ✝rt").
    if not name and re.search("[A-Za-z]" + EMOJI_ANY.pattern + "+[A-Za-z]", text):
        return True
    for word in re.findall(r"\w+", text):
        if LATIN.search(word) and NON_LATIN_LETTER.search(word):
            return True
    return False


CALLSIGN = re.compile(r"(?:[A-Z]{1,2}|[A-Z]\d|\d[A-Z])\d{1,2}[A-Z]{1,4}\d?", re.I)


def noise_name(name: str) -> bool:
    """A throwaway name typed by mashing the keyboard: no lower case, no spaces, and a symbol people don't put in
    a node name (callsign-style - and / are allowed). Only used to tell a campaign is made-up names."""
    p = strip_emoji(name).strip()
    return 7 <= len(p) <= 16 and " " not in p and not re.search("[a-z]", p) \
        and not any(ch.isalpha() and not ch.isascii() for ch in p) \
        and re.search(r"[^A-Z0-9\-_./]", p) is not None


# Experimental: eight keyboard characters with no lower case, a digit and punctuation people rarely put in a
# name. Callsign-style names ("Q1ABC-V4", "Q0XYZ/P") are left alone: hyphens, underscores, dots and slashes don't count.
PUNCT_NAME = re.compile(r"(?=.*\d)(?=.*[!-,:-@\[-\^`{-~])[!-`{-~]{8}")


def name_score(name: str, patterns: list, punct: bool = False) -> int:
    """0-6: how machine-generated a sender name looks. Emoji are ignored, so adding one
    ("UD6DWREK🔥") doesn't hide a random name, and emoji in a genuine name don't count against it.
    punct: also score the punctuation-name shape (experimental)."""
    score = 0
    raw = name.strip()
    plain = strip_emoji(raw).strip()
    if punct and raw == plain and PUNCT_NAME.fullmatch(plain):
        return 4
    if raw and not plain:
        # Emoji-only names: unusual, and a mix of 3+ different emoji looks generated.
        return 3 if len(set(emoji_tokens(raw))) >= 3 else 1
    if any(p.fullmatch(plain) for p in patterns):
        score += 2
    # A real-looking first name with a random tag stuck on ("Arno-q7k2d", "Henk203_k81zt",
    # "Wim.rig.c9d1"): a generator making names look human. The tag mixes letters and digits.
    m = re.fullmatch(r"[A-Z][a-z]{2,11}\d{0,4}[-_.](?:[a-z]{2,8}[-_.])?([a-z0-9]{4,6})", plain)
    if m:
        tag = m.group(1)
        if re.search(r"\d", tag) and re.search(r"[a-z]", tag):
            flips = sum(1 for a, b in zip(tag, tag[1:]) if a.isdigit() != b.isdigit())
            return min(6, score + 2 + (1 if flips >= 2 else 0))
    # Only judge single-word, letters-and-digits names; "Dave M", "BOT-01-X", "Ohm🔌" are left alone.
    if not re.fullmatch(r"[A-Za-z0-9]{6,16}", plain):
        return min(score, 6)
    # "Dave1985", "Bob42", "Sarah2": a word followed by a number reads as a person.
    if re.fullmatch(r"[A-Z]?[a-z]{2,}\d{1,4}", plain):
        return 1
    # A radio callsign on its own (such as "N0CALL"), sometimes with a
    # station number ("N5LVC1"), is a person, not a made-up name.
    if len(plain) <= 7 and CALLSIGN.fullmatch(plain) and (plain.isupper() or plain.islower()):
        return 1
    # A device's default name is the start of its own key ("198EC9D5"): a person who hasn't
    # renamed their node. Counted less than a made-up name, but not ignored.
    if re.fullmatch(r"[0-9A-F]{8}|[0-9a-f]{8}", plain) and re.search(r"\d", plain) and re.search(r"[A-Fa-f]", plain):
        score_cap = 2
    elif score == 0 and plain.isalpha() and plain.isupper():
        # Capital letters only, no digits ("HLDWNTR", "PRKSTVN"): how people abbreviate a node or a
        # club name. Few vowels and a run of consonants are normal there, so it counts a little, not as
        # made-up. Generated names mix in digits or lower case, which still score fully.
        score_cap = 2
    else:
        score_cap = 6
    # Lower-case "l33t" names ("r3dm0zzy" = redmozzy) read as a word once the digits are turned back.
    if plain[1:] == plain[1:].lower() and re.search(r"\d", plain):
        word = plain.lower().translate(str.maketrans("013457", "oieast"))
        if word.isalpha() and len(re.findall(r"[aeiouy]", word)) / len(word) >= 0.25 \
                and max((len(r) for r in re.findall(r"[^aeiouy]+", word)), default=0) <= 3:
            return 1
    letters = re.sub(r"[^A-Za-z]", "", plain)
    if letters and re.search(r"\d", plain):
        score += 1
    classes = ["d" if c.isdigit() else "l" for c in plain]
    if sum(1 for a, b in zip(classes, classes[1:]) if a != b) >= 3:
        score += 1
    low = letters.lower()
    if len(re.findall(r"[aeiouy]", low)) / max(len(low), 1) < 0.15 and len(low) >= 4:
        score += 1
    if max((len(r) for r in re.findall(r"[^aeiouy\d]+", low)), default=0) >= 4:
        score += 1
    if letters.isupper() and len(letters) >= 5:
        score += 1
    else:
        cases = ["u" if c.isupper() else "l" for c in letters]
        if sum(1 for a, b in zip(cases, cases[1:]) if a != b) >= 4:
            score += 1
    return min(score, score_cap)


def middle_chunk(text: str, length: int) -> str:
    """A whole-word piece from the middle of the text (robust to words added at either end)."""
    t = text.strip()
    if len(t) <= length:
        return t
    start = (len(t) - length) // 2
    if start > 0 and not t[start - 1].isspace():
        sp = t.find(" ", start, start + 12)
        if sp != -1:
            start = sp + 1
    end = min(len(t), start + length)
    if end < len(t) and not t[end].isspace():
        sp = t.rfind(" ", start + length // 2, end)
        if sp != -1:
            end = sp
    return t[start:end].strip()


WORD_RUN = re.compile(r"[^\W_]+(?: [^\W_]+)*")
NUMBER_TAIL = re.compile(r"(?:\s+[#+-]?\d[\d.,:/-]*)+\s*$")   # numbers at the very end of a message, such as a count


def text_pieces(text: str, length: int, min_chars: int, min_words: int, n: int = 3) -> list[str]:
    """Several plain-word pieces of a message, from different parts of it, longest first: runs of letters and
    digits joined by single spaces, cut to a rule's length."""
    out: list[str] = []
    for run in sorted(WORD_RUN.findall(text or ""), key=len, reverse=True):
        p = middle_chunk(run, length)
        if len(p) < min_chars or len(p.split()) < min_words or any(p in q or q in p for q in out):
            continue
        out.append(p)
        if len(out) >= n:
            break
    return out


def weighted_len(t: str) -> int:
    """Length for rule-safety purposes: each emoji counts as 3 characters, so a run of emoji
    can form a rule, while a single 👍 never does."""
    return len(strip_emoji(t)) + 3 * len(emoji_tokens(t))


def common_words(texts: list[str], minimum: int, most: int = 4) -> Optional[list[str]]:
    """Longest words found in every copy, exactly as written. An openHop rule requiring all of them
    catches copies with emoji or symbols sprinkled between the words."""
    def words(t):
        out = []
        for w in re.split(r"\s+", strip_emoji(t)):
            w = w.strip(".,!?;:'\"()[]{}-_*~")
            if len(w) >= 4 and re.fullmatch(r"[\w'&+/.-]+", w):
                out.append(w)
        return out
    if len(texts) < 2:
        return None
    first = words(texts[0])
    shared = [w for w in dict.fromkeys(first) if all(w in t for t in texts[1:])]
    shared.sort(key=len, reverse=True)
    pick = shared[:most]
    if len(pick) < 3 or sum(map(len, pick)) < minimum:
        return None
    return sorted(pick, key=lambda w: texts[0].find(w))


def common_substring(texts: list[str], minimum: int) -> Optional[str]:
    """Longest piece of text shared by every variant (what an openHop 'contains' rule can match)."""
    if not texts:
        return None
    common = texts[0]
    for t in texts[1:]:
        m = difflib.SequenceMatcher(None, common, t, autojunk=False).find_longest_match(0, len(common), 0, len(t))
        common = common[m.a:m.a + m.size]
        if weighted_len(common) < minimum:
            return None
    # Drop a word cut in half at either end in any of the messages (rules read better and
    # match whole words only).
    for t in texts:
        i = t.find(common)
        if i == -1:
            continue
        if i > 0 and t[i - 1].isalnum() and common[:1].isalnum():
            common = common.split(" ", 1)[1] if " " in common else ""
            i = t.find(common)
        j = i + len(common)
        if 0 <= i and j < len(t) and t[j].isalnum() and common[-1:].isalnum():
            common = common.rsplit(" ", 1)[0] if " " in common else ""
    common = common.strip()
    if len(common) > 100:
        common = middle_chunk(common, 100)
    return common if weighted_len(common) >= minimum else None


# --------------------------------------------------------------------------- helpers
def parse_path(value: Any) -> list[str]:
    if value in (None, "", "null"):
        return []
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            value = [p for p in re.split(r"[,>\s]+", value) if p]
    if not isinstance(value, list):
        return []
    out = []
    for h in value:
        s = str(h).strip()
        if s.lower().startswith("0x"):
            s = s[2:]
        if s:
            out.append(s.upper())
    return out


def text_key(snippet: str) -> str:
    return "text:" + hashlib.sha1(snippet.encode(), usedforsecurity=False).hexdigest()[:10]


def hops_related(a: str, b: str) -> bool:
    """Same repeater at different hash widths: '27' relates to '27AB' and '27AB01'."""
    return a.startswith(b) or b.startswith(a)


STEM_KEY = re.compile(r"(?:[0-9A-F]{2}|[0-9A-F]{4}|[0-9A-F]{6})(?:>(?:[0-9A-F]{2}|[0-9A-F]{4}|[0-9A-F]{6})){1,3}")
HEX_HOP = re.compile(r"[0-9A-F]{2}|[0-9A-F]{4}|[0-9A-F]{6}")
# Blocks that hold people back by where their message came from, rather than by what it says.
# Packets that aren't channel text but can still be flooded into the mesh: requests, group data and anonymous
# requests. Only how many arrive, through which first repeater and how they travel is looked at: they are encrypted.
TYPE_SURGE = {0: "requests", 6: "group data", 7: "anonymous requests", 4: "adverts"}
# Adverts are only ever suggested, never held by themselves: holding a neighbour's adverts can cut this repeater off,
# and one main neighbour normally carries most of them, so they count only against that neighbour's own recent rate.
TYPE_SUGGEST_ONLY = {4}
PTYPE_LABEL = {0: "requests", 1: "responses", 2: "direct messages", 3: "acknowledgements", 4: "adverts", 5: "channel messages",
               6: "group data", 7: "anonymous requests", 8: "path updates", 9: "traces", 10: "multipart", 11: "control",
               15: "custom"}
ADVERT_SURGE_TIMES = 5   # this many times a neighbour's usual adverts per ten minutes
TYPE_SURGE_SECONDS = 600
TYPE_SURGE_LONG_SECONDS = 7200   # a slow, steady flood is counted over this longer time
TYPE_GROUP_MAX = 4   # a flood spread over up to this many first repeaters is still caught
SIGNED_TRUST_MIN = 3     # correctly signed messages from a known person before it suggests trusting their key
SIGNED_SUGGEST_MAX = 5
TYPE_AUTO_MAX = 3
ROUTE_SURGE_SECONDS = 1800   # how far back a route surge is counted
ROUTE_AUTO_MAX = 3           # most automatic route blocks at once
PEOPLE_KINDS = ("hop", "suffix", "links", "lockdown", "route", "stem", "imposter")
ROUTE_MAX_HOPS = 4


def parse_route(text: str) -> list[str]:
    """'BA>AA', 'ba aa' or '0xBA,0xAA' -> ['BA', 'AA']: the first repeaters a message passed through, in order."""
    hops = [h[2:] if h.startswith("0X") else h for h in re.split(r"[\s>,]+", str(text or "").upper().strip()) if h]
    if not 2 <= len(hops) <= ROUTE_MAX_HOPS:
        raise ValueError(f"Enter the first 2 to {ROUTE_MAX_HOPS} repeaters of the route, e.g. 27>B1")
    if not all(HEX_HOP.fullmatch(h) for h in hops):
        raise ValueError("Each repeater is a code of 2, 4 or 6 hex characters, e.g. 27>B1")
    if len({len(h) for h in hops}) != 1:
        raise ValueError("Use codes of the same length for every repeater, as shown in the route")
    return hops


# --------------------------------------------------------------------------- service health
def sd_notify(message: str) -> bool:
    """Tell systemd we're alive (READY=1 / WATCHDOG=1). Does nothing when not run by systemd."""
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr:
        return False
    if addr[0] == "@":
        addr = "\0" + addr[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.connect(addr)
            sock.sendall(message.encode())
        return True
    except OSError:
        return False


def _read(path: str) -> Optional[str]:
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return None


_svc_cache: dict[str, tuple] = {}


def systemd_value(unit: str, prop: str) -> Optional[str]:
    """Ask systemd about a service (cached for a minute). None if systemd isn't available."""
    key = unit + prop
    hit = _svc_cache.get(key)
    if hit and time.time() - hit[0] < 60:
        return hit[1]
    val = None
    try:
        env = {k: v for k, v in os.environ.items() if k not in ("NOTIFY_SOCKET", "WATCHDOG_USEC", "WATCHDOG_PID")}
        out = subprocess.run(["systemctl", "show", unit, "-p", prop, "--value"],
                             capture_output=True, text=True, timeout=3, env=env)
        if out.returncode == 0:
            val = out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    _svc_cache[key] = (time.time(), val)
    return val


def system_readings(folder: str) -> dict:
    out: dict[str, Any] = {}
    up = _read("/proc/uptime")
    if up:
        out["pi_uptime"] = float(up.split()[0])
    try:
        out["load"] = round(os.getloadavg()[0], 2)
        out["cpus"] = os.cpu_count() or 1
    except OSError:
        pass
    t = _read("/sys/class/thermal/thermal_zone0/temp")
    if t and t.strip().lstrip("-").isdigit():
        out["temp_c"] = round(int(t) / 1000, 1)
    mem = _read("/proc/meminfo")
    if mem:
        m = {ln.split(":")[0]: int(ln.split()[1]) for ln in mem.splitlines() if ln.split()[1:2] and ln.split()[1].isdigit()}
        if "MemTotal" in m and "MemAvailable" in m:
            out["mem_avail_pct"] = round(100 * m["MemAvailable"] / m["MemTotal"])
    st = _read("/proc/self/status")
    if st:
        for ln in st.splitlines():
            if ln.startswith("VmRSS:"):
                out["rss_mb"] = round(int(ln.split()[1]) / 1024)
    try:
        d = shutil.disk_usage(folder if os.path.isdir(folder) else "/")
        out["disk_free_mb"] = round(d.free / 1048576)
    except OSError:
        pass
    return out


def name_shape(name: str) -> str:
    """The look of a name without the name: A=capital, a=small letter, 9=digit, E=emoji."""
    out = []
    for c in name:
        if EMOJI_BASE.match(c):
            out.append("E")
        elif EMOJI_PARTS.match(c):
            continue
        elif c.isdigit():
            out.append("9")
        elif c.isalpha():
            out.append("A" if c.isupper() else "a")
        else:
            out.append(c if c in " -_.'" else "?")
    return "".join(out)


def state_candidates(path: str) -> list:
    """Where saved state can be, newest first: the compressed file SpamGuard writes from 6.51, its last good copy,
    and the plain file (and copy) older versions wrote. The plain file is left alone once a compressed one exists,
    so if an update is ever rolled back the older version still finds its data; whichever was saved last wins."""
    gz, plain = path + ".gz", path
    def mt(p):
        try:
            return os.path.getmtime(p)
        except OSError:
            return -1.0
    # each file by its own date, so a newer last-good copy beats an older file of the other kind (a power cut
    # between moving the compressed file to .bak and writing the new one leaves only the .bak)
    order = [gz, gz + ".bak", plain, plain + ".bak"]
    return sorted(order, key=lambda p: (-mt(p), order.index(p)))


def state_order(path: str) -> list:
    """state_candidates, checked against the save number inside each file: the newest file by date normally wins,
    but if another copy carries a later save number (dates changed by a copy or a restore), that one goes first.
    A newest file with no number (written by an older version after a rollback) keeps its place."""
    cands = state_candidates(path)
    seqs = {}
    for p in cands:
        try:
            seqs[p] = read_state_file(p).get("save_seq")
        except Exception:
            continue
    have = [p for p in cands if p in seqs]
    there = [p for p in cands if os.path.exists(p)]
    def num(v):
        return isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 2 ** 53
    seqs = {p: (v if num(v) else None) for p, v in seqs.items()}
    if not have or there[0] != have[0] or not isinstance(seqs[have[0]], int):
        return cands   # newest file damaged (the usual recovery handles and reports it), or written without a number
    best = max((p for p in have if isinstance(seqs[p], int)), key=lambda p: (seqs[p], -cands.index(p)))
    return [best] + [p for p in cands if p != best]


def read_state_file(p: str) -> dict:
    """A saved state file, compressed or not."""
    with open(p, "rb") as f:
        raw = f.read()
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    st = json.loads(raw.decode("utf-8"))
    if not isinstance(st, dict):
        raise ValueError("not a state file")
    return st


class EvidenceLog:
    """One JSON line per channel message (plus your labels, block changes and settings), written to a
    file per day. Writes are batched to spare the SD card; old days are deleted automatically."""

    def __init__(self, folder: str):
        self.folder = folder
        self.buf: list[str] = []
        self.last_flush = time.time()
        self.lock = threading.Lock()

    def add(self, record: dict):
        record.setdefault("ts", round(time.time(), 2))
        with self.lock:
            self.buf.append(json.dumps(record, ensure_ascii=False, default=str))

    def flush(self, force=False, keep_days=7):
        with self.lock:
            if not self.buf or (not force and len(self.buf) < 200 and time.time() - self.last_flush < 60):
                return
            lines, self.buf = self.buf, []
            self.last_flush = time.time()
        try:
            os.makedirs(self.folder, exist_ok=True)
            by_day: dict[str, list[str]] = {}
            for ln in lines:
                day = time.strftime("%Y-%m-%d", time.localtime(json.loads(ln)["ts"]))
                by_day.setdefault(day, []).append(ln)
            for day, ls in by_day.items():
                fpath = os.path.join(self.folder, f"{day}.jsonl")
                fd = os.open(fpath, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)   # messages: SpamGuard only
                with os.fdopen(fd, "a", encoding="utf-8") as f:
                    f.write("\n".join(ls) + "\n")
                try:
                    os.chmod(fpath, 0o600)   # files written by older versions too
                except OSError:
                    pass
            cutoff = time.strftime("%Y-%m-%d", time.localtime(time.time() - keep_days * 86400))
            for fpath in self.files():
                if os.path.basename(fpath)[:10] < cutoff:
                    os.remove(fpath)
        except Exception as e:
            log.warning("Could not write evidence log: %s", e)

    def files(self) -> list[str]:
        # Only SpamGuard's own day files (YYYY-MM-DD.jsonl), never anything else in the folder.
        return sorted(glob.glob(os.path.join(self.folder, "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].jsonl")))

    def summary(self) -> dict:
        fs = self.files()
        return {"days": len(fs), "bytes": sum(os.path.getsize(f) for f in fs),
                "first": os.path.basename(fs[0])[:10] if fs else None, "pending": len(self.buf)}

    PLACES = ("exact", "round", "drop")   # repeater locations in an export: as heard, to about 10 km, or left out

    @staticmethod
    def _places(r: dict, places: str) -> dict:
        if r.get("type") == "advert" and r.get("node") and places != "exact":
            if places == "drop":
                r.pop("lat", None)
                r.pop("lon", None)
            else:
                for k in ("lat", "lon"):
                    if isinstance(r.get(k), (int, float)):
                        r[k] = round(r[k], 1)
        return r

    def export(self, days: int, scramble: bool, places: Optional[str] = None, private: tuple = ()) -> str:
        """places: repeater locations, "exact", "round" or "drop"; by default rounded in a scrambled file.
        private: names of private channels (your own key), treated like people's names in a scrambled file."""
        places = places if places in self.PLACES else ("round" if scramble else "exact")
        self.flush(force=True)
        cutoff = time.strftime("%Y-%m-%d", time.localtime(time.time() - (days - 1) * 86400))
        lines = []
        for fpath in self.files():
            if os.path.basename(fpath)[:10] >= cutoff:
                with open(fpath, encoding="utf-8") as f:
                    lines.extend(ln for ln in f.read().splitlines() if ln.strip())
        if not scramble:
            if places != "exact":
                lines = [json.dumps(self._places(json.loads(ln), places), ensure_ascii=False) if '"node"' in ln else ln
                         for ln in lines]
            return "\n".join(lines) + ("\n" if lines else "")
        salt = secrets.token_hex(8)
        names: dict[str, str] = {}

        def code(n):
            if n not in names:
                names[n] = "N-" + hashlib.sha256((salt + n).encode()).hexdigest()[:6]
            return names[n]

        recs = []
        for ln in lines:
            try:
                recs.append(json.loads(ln))
            except ValueError:
                continue
        def keycode(k):   # a node's public key: same key gives the same code, but it can't be looked up
            return "K-" + hashlib.sha256((salt + str(k)).encode()).hexdigest()[:8]

        name_fields = ("sender", "exempt_sender", "who")
        for r in recs:  # learn every name first so mentions of people can be replaced too
            for k in name_fields:
                if isinstance(r.get(k), str) and r[k]:
                    code(r[k])
            if r.get("type") == "advert" and isinstance(r.get("name"), str) and r["name"]:
                code(r["name"])
        known = sorted(names, key=len, reverse=True)
        pcodes = {n: "C-" + hashlib.sha256((salt + "\nchannel\n" + n).encode()).hexdigest()[:6] for n in private if n}
        pnames = sorted(pcodes, key=len, reverse=True)

        def hide_channels(v):   # every text field, at any depth: private channel names never leave readable
            if isinstance(v, str):
                if v in pcodes:
                    return pcodes[v]
                for n in pnames:
                    if len(n) >= 3 and n in v:
                        v = v.replace(n, pcodes[n])
                return v
            if isinstance(v, list):
                return [hide_channels(x) for x in v]
            if isinstance(v, dict):
                return {(pcodes.get(k, k) if isinstance(k, str) else k): hide_channels(x) for k, x in v.items()}
            return v
        out = []
        for r in recs:
            for k in name_fields:
                if isinstance(r.get(k), str) and r[k]:
                    r[k] = code(r[k])
            if r.get("type") == "advert":
                if isinstance(r.get("name"), str) and r["name"]:
                    r["name"] = code(r["name"])
                if r.get("key"):
                    r["key"] = keycode(r["key"])
            for k in ("text", "msg", "value", "key", "reason"):
                if isinstance(r.get(k), str):
                    t = re.sub(r"@\[([^\]]+)\]", lambda m: "@[" + code(m.group(1)) + "]", r[k])
                    for n in known:
                        if len(n) >= 3:
                            t = t.replace(n, names[n])
                    r[k] = t
            if pcodes:
                r = hide_channels(r)
            out.append(json.dumps(self._places(r, places), ensure_ascii=False))
        return "\n".join(out) + ("\n" if out else "")


def _signal(v):
    """A signal reading from openHop as a number, or None."""
    return round(float(v), 1) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


class Event:
    __slots__ = ("ts", "path", "first_hop", "sender", "text", "channel", "norm", "shingles", "garbage",
                 "name_score", "random", "obfuscated", "matched", "campaign", "exempt", "recorded", "logged", "packet", "seen_at",
                 "length", "leaked", "known_then", "in_passing", "local", "sent_ts", "replay", "unverified", "keyed", "machine", "rssi", "snr",
                 "direction", "copy", "reaction", "mode_then", "trust_then", "chan_then", "way_known", "new_via",
                 "replay_watch", "xp_counted")

    def __init__(self, ts, path, sender, text, channel):
        self.ts = ts
        self.path = path
        self.first_hop = path[0] if path else "DIRECT"
        self.sender = sender
        self.text = text
        self.channel = channel
        self.norm = normalise(text)
        self.shingles = shingles(self.norm)
        self.name_score = 0
        self.random = False
        # @[name] mentions are someone else's name, not this message's text
        self.obfuscated = is_obfuscated(MENTION.sub(" ", text)) or is_obfuscated(sender, name=True)
        self.garbage = is_garbage(MENTION.sub(" ", text))   # unreadable random text
        self.machine = machine_kind(MENTION.sub(" ", text))   # a program talking (a bridge or tunnel), not chat
        self.matched: Optional[str] = None
        self.known_then: Optional[bool] = None   # was the sender known when the message arrived?
        self.mode_then: Optional[str] = None     # SpamGuard's mode then: protect, monitor or pause
        self.trust_then: Optional[str] = None    # how the sender was trusted then: everywhere, channel or none
        self.chan_then: Optional[str] = None     # the channel's protection then: full, botsafe or watch
        self.way_known: Optional[int] = None     # known names that came in by the same first repeater this week
        self.new_via: Optional[int] = None       # new names that came in that way in the last hour
        self.replay_watch: Optional[dict] = None  # replay watch: this packet looks like an old one sent again
        self.xp_counted = False   # counted in the experimental settings' weekly lines
        self.in_passing = False                   # held only for passing THROUGH a blocked repeater
        self.campaign: Optional[int] = None
        self.exempt = False
        self.local = False   # sent by this repeater itself (one of its own companions)
        self.rssi = None     # received signal strength, when openHop gives it
        self.snr = None
        self.sent_ts = 0     # the time the sender's device put in the message (its own clock)
        self.keyed = False        # correctly signed by a key you trust
        self.unverified = False   # under a name whose signing key you trust, but not signed by that key
        self.replay = False  # an old message sent again by another device
        self.direction: Optional[str] = None   # "usual" or "new": the hops nearest the sender, against this name's history
        self.copy: Optional[dict] = None       # signs that this message is someone else using the name
        self.reaction: Optional[dict] = None   # an emoji reaction whose code matches a message heard here
        self.recorded = False
        self.logged = False
        self.packet = ""
        self.seen_at = ts
        self.length = 0
        self.leaked = False


# --------------------------------------------------------------------------- core
class SpamGuard:
    def __init__(self, cfg_file: dict):
        self.file_cfg = cfg_file
        self.lock = threading.RLock()
        self.level_preview: Optional[dict] = None
        self._preview_busy = False
        self._preview_tried = time.time() - self.PREVIEW_EVERY + 600   # first check 10 minutes after starting
        self.events: collections.deque[Event] = collections.deque()
        self.seen_packets: collections.OrderedDict[str, float] = collections.OrderedDict()
        # Packets already written to the evidence log. Kept across restarts, because on start-up
        # openHop's recent packets are read again to rebuild the picture.
        self.logged_packets: collections.OrderedDict[str, None] = collections.OrderedDict()
        self.counted_packets: collections.OrderedDict[str, None] = collections.OrderedDict()  # already counted
        self.last_packet_ts: Optional[float] = None    # newest packet of any kind openHop reported
        self.heard_at: Optional[float] = None          # when that last moved forward
        # openHop's transmit failures (packet times) and its newest successful transmit, to spot a dead radio
        self.tx_fails: collections.deque[float] = collections.deque(maxlen=50)
        self.tx_ok_at: Optional[float] = None
        self.tx_oks: collections.deque[float] = collections.deque(maxlen=200)
        # each send: (when, extra tries before the channel was clear, found it busy, flood packet), from openHop's
        # listen-before-talk fields. Shown only, never acted on.
        self.lbt: collections.deque[tuple] = collections.deque(maxlen=5000)
        self._power: tuple[float, Optional[dict]] = (0.0, None)   # (when checked, result of vcgencmd)
        # Bytes per hop openHop is sending (its path.hash.mode: 1, 2 or 3), from the newest routed packets
        self.hash_size = 1
        self.hops_stale = 0          # route blocks not written this time because they were learnt at another size
        # A mesh can mix hop sizes (each sender picks its own), so every size seen lately is remembered.
        self.hop_sizes: dict[int, float] = {}
        # Repeaters and room servers heard in adverts (full key -> when), to spot hop bytes they share
        self.node_ids: collections.OrderedDict[str, float] = collections.OrderedDict()
        self.node_first: dict[str, float] = {}   # when each repeater's advert was first heard (kept across restarts)
        self.hops_narrowed = 0       # route blocks whose shorter form was left out: another repeater shares it
        self.hops_shared = 0         # 1-byte route blocks on a byte more than one known repeater uses
        self._route_sig = None
        # How far behind real time openHop's packet list is: (when measured, seconds behind)
        self.lag_samples: collections.deque[tuple] = collections.deque(maxlen=200)
        self.use_filtered: Optional[bool] = None   # openHop's /api/filtered_packets available?
        self.update_info: dict = {"latest": None, "notes": "", "url": "", "checked": None, "error": None}
        self.auto_update_tried: dict = {}   # the last version installed automatically, and when
        self.count_ping: float = 0   # when this install last let itself be counted (see _maybe_count)
        self._update_checking = False
        self.sender_history: dict[str, dict] = {}  # name -> {first, count, hops:set}
        # Slow repeating: "name|channel|hash of the message" -> {"who", "ch", "snip", "ts": [times of each separate send]}
        self.slow_sends: dict[str, dict] = {}
        self.sense = TextSense()                 # text learner (see TextSense)
        self.sense_sends: dict[str, list] = {}   # name|channel -> recent spam-like sends [{ts, text}]
        self.sense_learned: dict[str, str] = {}  # label key -> label already learned from
        self.sense_seen: collections.OrderedDict = collections.OrderedDict()
        self.sense_logged: dict[str, float] = {}
        self.offences: dict[str, list] = {}   # name -> when a repeat hold was started against them
        self.pos_hist: dict[str, list] = {}   # repeater key -> up to three [first seen there, lat, lon]: only to say "location steady" or "moved"
        self.homes: dict[str, dict] = {}      # name -> first repeater -> messages heard that way (kept for weeks)
        self.on_watch: dict[str, dict] = {}   # names treated as strangers until their messages look normal again
        self.last_way: dict[str, list] = {}   # name -> [when, the start of the route it last came in by]
        self.last_full: dict[str, list] = {}  # name -> [when, whole path, signal, signed] for the route check
        self.route_log: dict[str, dict] = {}  # the stretch after the first repeater -> who was held, spoofed or known there
        self.neighbours: dict[str, dict] = {}  # repeaters this node hears directly (from openHop), with their usual signal
        self.neighbours_ts = 0.0
        self.sentences: dict[str, dict] = {}  # a normalised longer sentence -> unknown names that sent it, and when
        self.sentence_quiet: dict[str, float] = {}  # a sentence hold let go early for catching nothing -> when
        # Names that carried on another name's all-day repeat count: name -> {"after": [earlier names], "ts": when}
        self.name_links: dict[str, dict] = {}
        self.links_dismissed: dict[str, float] = {}   # campaign link groups you set aside, and when
        # Per name, per day (local midnight): [messages heard, copies held], for "Most held, last 7 days"
        self.held_names: dict[str, dict] = {}
        # Where repeat spammers are heard from: name -> first hops of the route -> day -> messages. Only kept
        # for names with copies held, so the map can show one sender heard through several repeaters as one.
        self.sender_paths: dict[str, dict] = {}
        # Your one-tap labels (packet id, or "name|text") -> "spam" / "not_spam", for the replay tool
        self.labels: collections.OrderedDict = collections.OrderedDict()
        self.spam_marked: dict[str, list] = {}   # name -> when you marked one of their messages as spam
        self.near: dict[str, list] = {}   # name family -> hop counts of its recent messages from its usual ways in
        self.dev_names: collections.OrderedDict = collections.OrderedDict()   # companion key -> [[name, first, last]]
        self.fam_names: dict[str, set] = {}   # name family -> the names in it heard from their usual ways in
        self.heard_recent: dict[str, collections.deque] = {}   # channel -> (name, text, sender's time, heard) for reactions
        self.clocks: dict[str, list] = {}    # name family -> [time heard, how far its device clock was out]
        self.dirs: dict[str, dict] = {}      # name family -> the hops nearest the sender it is heard by, and copies seen
        self._adv_logged: dict[str, float] = {}
        # channels heard: counts per day for every channel tag, named where the name is known or worked out
        self.chan_heard: dict = {}
        self.chan_cands: dict[str, float] = {}   # #names mentioned in readable messages, to try against traffic
        self.chan_ok: dict[str, int] = {}        # times a candidate name decrypted a message (2 = confirmed)
        self._chan_by_hash: Optional[dict] = None
        # the newest advert written to the evidence log, saved; adverts read again at start (the week's backfill)
        # that the last run already wrote are not written twice
        self.sigstore_seen: dict = {}   # Sigstore's newest verified root and file versions, when its list was read
        self.adv_ev_mark = 0.0
        self._adv_prev_mark = 0.0
        self.label_at: dict[str, float] = {}   # when you labelled each message, shown with it on the page
        self.blocks: dict[str, dict] = {}
        self.suppressed: dict[str, float] = {}
        # Airtime by kind, per minute (added up as packets arrive, so the page never walks every packet), and the
        # times of requests and anonymous requests for spotting clockwork polling.
        self.kind_min: collections.OrderedDict = collections.OrderedDict()
        self.req_times: collections.deque = collections.deque(maxlen=5000)   # (ts, type, from, to, way in): the latest requests are enough to see polling
        self._kind_seen: collections.OrderedDict = collections.OrderedDict()
        self.source_watch: dict = {}     # congestion holds it would make (watch only) or made, for the FloodGuard page
        self.type_events: collections.deque = collections.deque(maxlen=60000)   # (ts, type, first repeater, packet id)
        self._type_seen: collections.OrderedDict = collections.OrderedDict()
        self.type_suggest: dict[str, dict] = {}
        self.signer_keys: collections.OrderedDict = collections.OrderedDict()   # key id -> public key, from adverts (memory only)
        self.signer_bind: dict[str, str] = {}      # key id -> the known person you trusted it as
        self.signer_suggest: dict[str, dict] = {}
        self.signed_stats: dict[str, dict] = {}    # day -> counts only
        self._signed_ids: dict[str, set] = {}      # day -> key ids heard (memory only), for the count of signers
        self._signed_ok: dict[str, dict] = {}      # key id -> {"name", "n"} while a suggestion builds up
        self.route_suggest: dict[str, dict] = {}   # routes SpamGuard suggests blocking (not saved: re-worked out)
        # Duplicate blocks you removed (or cleared): the copies seen up to then are forgiven, so the next
        # message with that text counts as a first copy again. {text or "w:word|word": time released}
        self.released: dict[str, float] = {}
        self.allow_hops: set[str] = set()
        self.allow_senders: set[str] = set()
        self.trust_on: dict[str, dict] = {}      # name -> {channel: when}: trusted on those channels only
        self.mark_counts: dict[str, list] = {}   # name -> [spam marks, genuine marks, last mark]
        self.spam_texts: dict[str, float] = {}   # fingerprints of messages you marked as spam
        self.trust_review: dict[str, float] = {}  # names trusted before 6.44, waiting for you to confirm
        self._trust_warned: dict[str, float] = {}
        self.allow_texts: set[str] = set()
        self.engine_on_seen = False   # openHop's rule engine has been on while SpamGuard had rules in it
        self.engine_off = False       # ...and is now off: you switched it off
        self.verdict_done: dict[str, dict] = {}   # what your last answers did, so they can be taken back (saved; keyed by a short hash, never the text)
        self.extra_channels: dict[str, str] = {}
        self.watch_channels: set[str] = set()   # channels you read without blocking anything on them
        self.botsafe_channels: set[str] = set()   # channels where only spam bots don't trip is blocked
        self.way_names: dict[str, dict] = {}   # first repeater -> known names that came in that way, with when (a week)
        self.way_new: dict[str, list] = {}     # first repeater -> when new names first came in that way (an hour)
        self.openhop_channels: dict[str, str] = {}
        self.settings: dict[str, Any] = {}  # changes made on the web page
        self.settings_history: collections.deque[dict] = collections.deque(maxlen=SETTINGS_HISTORY_MAX)
        self._hist_last: Optional[dict] = None   # the values last recorded, to spot what changed
        self.neighbours_ok: Optional[float] = None   # when openHop's neighbour list was last read
        self.oh_mode: Optional[str] = None   # openHop's own mode: forward (repeating), monitor or no_tx
        self.oh_mode_ts = 0.0
        self.next_rule_id = RULE_ID_BASE
        self.activity: collections.deque[dict] = collections.deque(maxlen=300)
        self.catches: collections.deque[float] = collections.deque(maxlen=50000)
        self.stats = collections.Counter()
        self.last_poll_ok: Optional[float] = None
        self.last_error: Optional[str] = None
        self.last_sync: Optional[float] = None
        self.sync_pending = False
        self.evidence: Optional[EvidenceLog] = None
        self.reset_at = 0.0   # when "Start again from scratch" was last used
        self.view_marks: dict[str, float] = {}   # lists you cleared on the page: hide what came before
        self.hidden_sources: dict[str, float] = {}   # Spam sources rows you removed (back if spam comes again)
        self.monitor_since = 0.0   # when SpamGuard last went into Monitor (for switching to Protect by itself)
        self.genuine_marks: list[float] = []   # when you last said a message wasn't spam
        self.profiles: dict[str, dict] = {}     # saved settings profiles, by name
        self.profile_in_use: Optional[str] = None
        self.started = time.time()
        self.loop_beat: Optional[float] = None    # end of the last check loop, success or not
        self.loop_count = 0
        self.wake = threading.Event()        # set by the live packet feed to check straight away
        self.live = {"state": "off", "since": None, "packets": 0}
        self.poll_ms: Optional[int] = None
        self.openhop_ms: Optional[int] = None
        self.errors: collections.deque[float] = collections.deque(maxlen=500)
        self.openhop_down_since: Optional[float] = None
        self.rules_seen: Optional[int] = None     # SpamGuard rules found in openHop at the last check
        self.rules_expected: Optional[int] = None
        self.last_verify = 0.0
        self.self_heals = 0
        self._last_save = 0.0
        self.clusters: dict[int, dict] = {}
        # Learnt network shape: route -> [first_seen, last_seen, good, bad]; hash -> last time it relayed
        self.routes: dict[str, list] = {}
        self.stem_memory: dict[str, float] = {}
        self.relays: dict[str, float] = {}
        self.forged: dict[tuple, dict] = {}   # (route, first hop) -> made-up names that arrived wearing that first hop, and when
        # Names seen sending genuine messages: name -> [first_seen, last_seen, genuine messages]
        self.known: dict[str, list] = {}
        self._important = False  # something worth saving to the SD card straight away
        self.removed_sender_blocks: list = []
        # Messages held from normal-looking names: the likely mistakes, shown on the page
        self.held: collections.deque[dict] = collections.deque(maxlen=60)
        # Hourly history for the overview: hour -> {m: messages, c: spam stopped, x: spam let through,
        # g: genuine-looking held, a: airtime saved (ms), h: {first repeater: spam}}
        self.hist: dict[str, dict] = {}
        self.daily: dict[str, dict] = {}   # local date -> counts for the held messages summary (kept about ten weeks)
        self.hist_mark = 0.0          # newest message already counted (so restarts don't count twice)
        # FloodGuard: every packet heard or sent in the last 15 minutes as (time, airtime ms, flood?, hops,
        # sent by us?, stopped by FloodGuard?), the current limit, and the hops flood packets normally take.
        # Replay guard: recent channel messages, (channel, text) -> (first heard, sender, the sender's own clock)
        self._texts: collections.OrderedDict = collections.OrderedDict()
        self.resends: collections.deque = collections.deque(maxlen=2000)   # (time, airtime ms, first copy's packet) of accidental double sends
        self.retries: collections.deque = collections.deque(maxlen=2000)   # when a repeat followed a first copy this repeater never passed on
        self.echoed: collections.OrderedDict = collections.OrderedDict()   # packets heard again after another repeater passed them on
        self.last_sends: collections.OrderedDict = collections.OrderedDict()   # (name, channel, text) -> (time, packet)
        self.machine: collections.deque = collections.deque(maxlen=2000)   # (time, airtime ms, kind) of machine-traffic messages
        self.pubbots: collections.deque = collections.deque(maxlen=2000)   # (time, airtime ms) of bot-shaped messages on Public
        self.resend_new: list = []   # resends not yet turned into a short hold
        self.replays: collections.deque = collections.deque(maxlen=5000)   # when replays were heard
        # Replay watch (experimental): when each packet was first heard, kept far longer than openHop's own
        # duplicate memory, and what was flagged. Flags only; nothing is held because of them.
        self.rw_seen: collections.OrderedDict[bytes, int] = collections.OrderedDict()
        self.rw_adv: dict[str, int] = {}     # node key -> newest advert time heard
        self.rw_way: collections.OrderedDict[bytes, str] = collections.OrderedDict()   # first repeater it came by (not saved)
        self.rw_flags: collections.deque = collections.deque(maxlen=300)
        self._rw_saved = 0.0
        self._rw_loaded = False
        self.air: collections.deque = collections.deque()
        self._dmg_share = 0.0   # damaged copies' share of the airtime in the last five minutes
        self._pulses: collections.deque = collections.deque()
        self._air_mark = 0.0
        # Interference watch: openHop's noise-floor samples (time, dBm) for the last hour, the hours' medians
        # live in hist ("nf"), and the current episode / past episodes in self.jam.
        self.nf: collections.deque = collections.deque()
        self._nf_hour: dict[str, list] = {}
        self.jam: dict = {"mark": 0.0, "since": None, "peak": 0.0, "above_since": 0.0, "below_since": 0.0,
                          "episodes": [], "backfilled": 0.0, "fetched": 0.0}
        self._hop_pending: collections.deque = collections.deque(maxlen=20000)
        self.fg: dict = {"limit": None, "since": 0.0, "last_step": 0.0, "mark": 0.0, "peak": 0.0, "episodes": 0,
                         "busy_since": 0.0, "calm_since": 0.0, "v61": 1}
        self.fg_hops: dict[str, dict[int, int]] = {}   # hour -> {hop count: flood packets} outside floods
        self.fg_adv: dict[str, dict[int, int]] = {}    # the same for adverts only
        # The same counts for every hour, flood or not, kept for two days. Used only when a repeater is so busy
        # that it has too few quiet hours to learn from (the stores above), as on a busy mesh.
        self.fg_hops_all: dict[str, dict[int, int]] = {}
        self.fg_adv_all: dict[str, dict[int, int]] = {}
        self.fg["learnt"] = {}
        self.radio: dict = {}         # openHop's radio settings, for airtime
        self.me: dict = {}            # this repeater: name, hash, location
        self.repeaters: dict = {"ts": 0, "list": []}   # repeaters openHop has heard adverts from
        # Routes that repeater adverts took to reach us: "PUBKEY|A>B>C" -> [count, last seen, lat, lon, name].
        # An advert says exactly where it started, so these teach SpamGuard which repeater each route
        # code really is in each part of the mesh. Not saved: openHop keeps a week of packets, which
        # are read back after each start (backfill_adverts).
        self.adv_routes: dict[str, list] = {}
        self._adv_seen: collections.OrderedDict = collections.OrderedDict()
        self._adv_stamp = 0
        self._adv_backfill = 0.0   # when the last week of adverts was last read from openHop (0 = not yet)
        self.public_reps: dict = {"ts": 0, "list": [], "error": None}  # from the public MeshCore map (optional)
        self._public_busy = False
        self.rule_ids: dict[str, int] = {}   # ids of shared rules (e.g. "let known people through")
        # What openHop actually did with each channel message, from its packet records (every copy):
        # packet hash -> [any copy transmitted, any copy dropped by a policy rule]
        self.verdict: collections.OrderedDict[str, list] = collections.OrderedDict()
        self.cfg: dict[str, Any] = {}
        self._load_state()
        if getattr(self, "_trust_moved", 0):
            n = self._trust_moved
            self.note(f"Trust works differently from this version: {n} name{'s' if n != 1 else ''} you trusted before "
                      f"{'are' if n != 1 else 'is'} waiting for you to confirm on the Overview")
            self._important = True
        if getattr(self, "_restored_from_backup", False):
            self.note("The saved state was damaged (perhaps by a power cut), so SpamGuard carried on from its last good copy")
        self.rebuild_cfg()
        self._load_public_reps()
        for name in self.removed_sender_blocks:
            self.note(f"Removed the block on the name \"{name}\": SpamGuard now only blocks spam behaviour, "
                      "not named people. Muting someone is best done in your own MeshCore app.")
            self._important = True
        if not self.known and self.sender_history:
            # First start of a version with known people: begin with the names heard in the
            # last day that don't look made-up, so people aren't all strangers after an update.
            for name, h in self.sender_history.items():
                if name and name != "?" and not is_obfuscated(name, name=True) \
                        and name_score(name, self.name_res, bool(self.cfg.get("punct_names"))) < self.cfg["name_score_threshold"]:
                    self.known[name] = [h["first"], h["first"], h["count"]]

    def current_level(self) -> int:
        """The protection level: set on the page, else in the config file; an older sensitivity choice
        (relaxed, balanced or strict) stands for 0, 50 or 100."""
        for src in (self.settings, self.file_cfg):
            if src.get("level") is not None:
                try:
                    return max(0, min(100, int(src["level"])))
                except (TypeError, ValueError):
                    pass
            if src.get("sensitivity") in SENSITIVITY_LEVEL:
                return SENSITIVITY_LEVEL[src["sensitivity"]]
        return 50

    def own_level_values(self) -> list[dict]:
        """Values the protection level would set that you have set yourself to something else."""
        lv = level_values(self.cfg.get("level", 50))
        out = []
        for k, v in lv.items():
            mine = self.settings.get(k, self.file_cfg.get(k))
            if mine is not None and mine != v:
                out.append({"key": k, "label": META_BY_KEY[k]["label"], "yours": mine, "level": v,
                            "unit": META_BY_KEY[k].get("unit"), "file": k not in self.settings})
        return out

    # ---- configuration layering: defaults < protection level < config file < web page
    # Limits shifted a little on each repeater (see vary_limits): a whole number of steps, or a share of the value.
    VARY = {"repeat_max": 1, "slow_repeat_max": 1, "name_budget_max": 2, "link_campaign_names": 1,
            "repeat_block_seconds": 0.2, "slow_repeat_hold_seconds": 0.2, "slow_repeat_window_seconds": 0.15,
            "dedupe_seconds": 0.15, "block_ttl_seconds": 0.15, "known_min_minutes": 0.25}
    VARY_PERIOD = 7 * 86400

    def varied_values(self, base: dict, now: float) -> dict:
        """This repeater's own shift of some limits around the level, from its private id and the week, so it is
        the same all week and after a restart, different on every repeater, and never readable from the code."""
        r = random.Random(hashlib.sha256(f"{self.instance_id}|{int(now // self.VARY_PERIOD)}".encode()).digest())
        out = {}
        for k, spread in sorted(self.VARY.items()):
            v = int(base[k])
            nv = v + r.randint(-spread, spread) if isinstance(spread, int) else int(round(v * (1 + r.uniform(-spread, spread))))
            m = META_BY_KEY[k]
            out[k] = max(m.get("min", nv), min(m.get("max", nv), nv))
        # keep the limits that depend on each other in order
        out["name_budget_max"] = max(out["name_budget_max"], out["repeat_max"] + 5, 8)
        out["slow_repeat_window_seconds"] = max(out["slow_repeat_window_seconds"], out["slow_repeat_hold_seconds"])
        out["block_ttl_seconds"] = max(out["block_ttl_seconds"], out["repeat_block_seconds"])
        return out

    def rebuild_cfg(self):
        level = self.current_level()
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))
        cfg.update(level_values(level))
        if {**cfg, **self.file_cfg, **self.settings}.get("vary_limits", True):
            now = time.time()
            cfg.update(self.varied_values(cfg, now))   # anything you set yourself still wins, below
            self._vary_week = int(now // self.VARY_PERIOD)
        cfg.update(self.file_cfg)
        cfg.update(self.settings)
        cfg["level"] = level
        cfg["sensitivity"] = level_sensitivity(level)
        # FloodGuard's learnt values, for the settings you haven't set yourself
        for k, v in ((getattr(self, "fg", None) or {}).get("learnt") or {}).items():
            if k in FG_AUTO_KEYS and k not in self.settings and k not in self.file_cfg:
                cfg[k] = v
        if cfg.get("mode") not in ("monitor", "protect"):
            cfg["mode"] = "monitor"
        channels = dict(cfg.get("channels") or {})
        for tag in cfg.get("hashtag_channels") or []:
            channels[tag if tag.startswith("#") else "#" + tag] = hashtag_secret(tag)
        channels.update(self.extra_channels)
        cfg["channels"] = channels
        self.cfg = cfg
        self.allow_hops |= {h.upper() for h in cfg.get("allow_hops") or []}
        self.allow_senders |= set(cfg.get("allow_senders") or [])
        self.allow_texts |= set(cfg.get("allow_texts") or [])
        self.trusted_nets = parse_networks(cfg.get("trusted_networks"))[:20]
        self.name_res = [re.compile(p, re.I) for p in (cfg.get("random_name_patterns") or [])[:20]
                         if not name_pattern_problem(p)]
        if cfg.get("evidence_log"):
            if self.evidence is None or self.evidence.folder != cfg["evidence_dir"]:
                self.evidence = EvidenceLog(cfg["evidence_dir"])
        elif self.evidence is not None:
            self.evidence.flush(force=True, keep_days=cfg["evidence_days"])
            self.evidence = None
        self._chan_by_hash = None   # the channels read may have changed: work out the names to try again
        self._chh_cache = None
        self._history_note()

    def _hist_view(self) -> dict:
        """The values the settings history follows: mode, pause, level, and every setting chosen by hand."""
        v = {"mode": self.cfg.get("mode"), "paused": bool(self.cfg.get("paused")), "level": self.cfg.get("level")}
        for k in sorted(self.settings):
            if k in META_BY_KEY:
                v[k] = self.settings[k]
        return v

    def _hist_value(self, k: str, v: Any) -> str:
        if k == "mode":
            return {"monitor": "Monitor only", "protect": "Protect"}.get(v, str(v))
        if k == "paused":
            return "paused" if v else "running"
        if k == "level" and isinstance(v, int):
            return f"{v} ({level_name(v)})"
        m = META_BY_KEY.get(k) or {}
        if isinstance(v, bool):
            return "on" if v else "off"
        if isinstance(v, (list, tuple, set)):
            return f"{len(v)} entr{'y' if len(v) == 1 else 'ies'}"
        if m.get("type") == "choice":
            return next((str(lab) for val, lab, *_ in m.get("choices") or [] if val == v), str(v))
        return str(v)[:60]

    def change_effect(self, ts: float, now: Optional[float] = None) -> Optional[dict]:
        """What the day after a settings change looked like against the day before, from the hourly counts: messages
        heard, spam stopped, spam that got through, and ordinary-looking messages held. Counts only, and other things
        change from day to day, so it is a pointer and never a verdict. None until a full day has passed."""
        now = now or time.time()
        if ts + 86400 > now:
            return None
        def day(a: float, b: float) -> dict:
            t = {"m": 0, "c": 0, "x": 0, "g": 0}
            for k, v in self.hist.items():
                if a <= int(k) < b:
                    for f in t:
                        t[f] += int(v.get(f, 0) or 0)
            return t
        before, after = day(ts - 86400, ts), day(ts, ts + 86400)
        return {"before": before, "after": after, "enough": before["m"] >= 20 and after["m"] >= 20}

    def _history_note(self):
        """Record what changed since the last look: page changes, automatic ones and settings put back to default."""
        try:
            now_v = self._hist_view()
        except Exception:
            return
        old, by = self._hist_last, _hist_who() or "SpamGuard"
        if old is None and self.__dict__.get("_hist_saved"):
            # the first look after a start: compare with what was running before, so a change made in the config
            # file or by an update shows too
            old, by, self._hist_saved = self._hist_saved, "At start-up (config file or update)", None
        self._hist_last = now_v
        if old is None or old == now_v:
            return
        ts = time.time()
        for k in sorted(set(old) | set(now_v)):
            if old.get(k) == now_v.get(k):
                continue
            label = {"mode": "Mode", "paused": "Pause", "level": "Protection level"}.get(k) \
                or (META_BY_KEY.get(k) or {}).get("label") or k
            back = k not in now_v
            new = self.cfg.get(k) if back else now_v[k]
            self.settings_history.appendleft({
                "ts": round(ts), "key": k, "label": str(label),
                "old": None if k not in old else self._hist_value(k, old[k]),
                "new": self._hist_value(k, new) + (" (default)" if back else ""), "by": by})

    def _find_event(self, body: dict) -> Optional[Event]:
        pk = str(body.get("packet") or "")
        sender, text = body.get("sender"), body.get("text")
        for e in reversed(self.events):
            if (pk and e.packet == pk) or (not pk and e.sender == sender and e.text == text):
                return e
        return None

    def why_through(self, body: dict) -> Optional[str]:
        """For spam you mark that wasn't stopped: a short, general reason it got through. Settings that applied to
        the message are stated plainly; reasons worked out from what had been heard before it say "probably".
        None when it was stopped, or the message is too old to say."""
        e = self._find_event(body)
        if e is None:
            return None
        c = self.cfg
        mode = e.mode_then or ("pause" if c.get("paused") else c["mode"])
        if mode == "pause":
            return "It got through because SpamGuard was paused."
        if e.matched and mode != "protect":
            return "SpamGuard spotted it, but it was on Monitor only, so nothing was stopped. Protect stops these."
        if e.matched:
            return None
        ch = e.channel or "Public"
        cm = e.chan_then or ("watch" if ch in self.watch_channels else "botsafe" if ch in self.botsafe_channels else "full")
        if cm == "watch":
            return f"It got through because {ch} was set to Count only. Choose Block spam for that channel to stop spam there."
        trust = e.trust_then or ("everywhere" if e.sender in self.allow_senders else
                                  "channel" if ch in (self.trust_on.get(e.sender) or {}) else "none")
        if trust != "none":
            return "It got through because that name was trusted" + (" on this channel" if trust == "channel" else "") + "."
        if e.exempt:
            return ("It got through because something you let through covers it: an allowed phrase, a trusted key or "
                    "this repeater's own messages.")
        if e.known_then:
            return ("It probably got through because that name was one SpamGuard knew, and it doesn't stop what known "
                    "names say the first time.")
        earlier = sum(1 for x in self.events if x.ts < e.ts and x.sender == e.sender)
        same = sum(1 for x in self.events if x.ts < e.ts and x.norm == e.norm)
        if not earlier and not same:
            return ("It probably got through because it was the first sighting: a new name, and nothing like it had "
                    "been heard yet.")
        if same and cm == "botsafe":
            return (f"It probably got through because {ch} was bot-safe, so repeated messages aren't stopped there. "
                    "Choose Block spam for that channel if it has no bots.")
        if same:
            return "It probably got through because it hadn't been repeated enough yet to look like spam."
        return "It probably got through because nothing about it matched what SpamGuard stops yet."

    def _label_ref(self, body: dict) -> dict:
        """When and on which channel the marked message was heard, so a label in the evidence log can be matched to
        its message and replayed with the trust it gave."""
        out = {}
        pk = str(body.get("packet") or "")
        sender, text = body.get("sender"), body.get("text")
        for e in reversed(self.events):
            if (pk and e.packet == pk) or (not pk and e.sender == sender and e.text == text):
                out = {"msg_ts": round(e.ts, 2), "channel": e.channel}
                break
        if not out.get("channel") and body.get("channel") in self.cfg["channels"]:
            out["channel"] = body.get("channel")
        return out

    def ev(self, record: dict):
        if self.evidence is not None:
            self.evidence.add(record)

    def log_messages(self, events):
        """Write settled messages to the evidence log (after campaigns have had time to show)."""
        if self.evidence is None:
            return
        now = time.time()
        for e in events:
            if e.logged or now - e.ts < 120:
                continue
            e.logged = True
            if e.packet:
                if e.packet in self.logged_packets:
                    continue  # already logged before a restart
                self.logged_packets[e.packet] = None
                while len(self.logged_packets) > 3000:
                    self.logged_packets.popitem(last=False)
            h = self.sender_history.get(e.sender, {})
            b = self.blocks.get(e.matched) if e.matched else None
            cc = self.clusters.get(e.campaign) if e.campaign is not None else None
            self.ev({"type": "msg", "ts": round(e.ts, 2), "packet": e.packet, "channel": e.channel,
                     "sender": e.sender, "shape": name_shape(e.sender), "text": e.text,
                     "path": e.path, "hops": len(e.path), "name_score": e.name_score, "random": e.random, "garbage": e.garbage,
                     "machine": e.machine,
                     "obfuscated": e.obfuscated, "trusted": e.sender in self.allow_senders, "known": self.is_known(e.sender),
                     "known_then": e.known_then, "in_passing": e.in_passing, "exempt": e.exempt, "own": self.is_own(e),
                     "sender_count_24h": h.get("count"), "sender_first_seen": round(h.get("first", e.ts), 2),
                     "campaign_senders": len(cc["senders"]) if cc else 0,
                     "origin_known": bool(e.path) and self.known_origin(e.first_hop),
                     "seen_after_s": round(e.seen_at - e.ts, 1),
                     "caught_by": e.matched, "caught_kind": b["kind"] if b else None,
                     "openhop_forwarded": (self.verdict.get(e.packet) or [None, None])[0],
                     "openhop_policy_dropped": (self.verdict.get(e.packet) or [None, None])[1],
                     "openhop_dropped_by": (list(self.verdict.get(e.packet) or []) + [None, None, None])[2],
                     "openhop_rule": (list(self.verdict.get(e.packet) or []) + [None] * 4)[3],
                     "caught_source": b.get("source") if b else None,
                     "spoofed": (b.get("spoof") or {}).get("of") if b else None,
                     "sent_offset_s": round(e.ts - e.sent_ts, 1) if e.sent_ts else None,
                     "hash_bytes": len(e.path[0]) // 2 if e.path else None,
                     "rssi": e.rssi, "snr": e.snr, "neighbour": self.last_hop_neighbour(e.path),
                     "route_stem": self.route_key(e.path),
                     "direction": e.direction, "copy": e.copy, "reaction": e.reaction,
                     "way_known": e.way_known, "new_via": e.new_via, "replay_watch": e.replay_watch,
                     "mode": "paused" if self.cfg.get("paused") else self.cfg["mode"]})

    def snapshot_settings(self, why: str):
        self.ev({"type": "settings", "why": why, "version": VERSION,
                 "sensitivity": self.cfg["sensitivity"], "level": self.cfg.get("level"), "mode": self.cfg["mode"],
                 "paused": bool(self.cfg.get("paused")),
                 "settings": {m["key"]: self.cfg.get(m["key"]) for m in SETTINGS_META},
                 "experiments": self.experiments_summary()})

    def note(self, msg: str, journal: bool = True):
        if journal:  # routine duplicate notes stay off the system log (fewer SD card writes)
            log.warning(msg)
        self.activity.appendleft({"ts": time.time(), "msg": msg})
        self.ev({"type": "note", "msg": msg})

    # ---- state ----
    def _load_state(self):
        """Load the saved state, falling back to the last good copy. A file that can't be applied (wrong shape,
        a value of the wrong type) is skipped and the next one tried, so SpamGuard never fails to start."""
        path = self.file_cfg.get("state_file", DEFAULT_CONFIG["state_file"])
        fresh = {k: (copy.copy(v) if isinstance(v, (dict, list, set, collections.deque)) else v)
                 for k, v in self.__dict__.items()}
        failed, loaded = [], False
        for p in state_order(path):
            try:
                st = read_state_file(p)
                sch = st.get("state_schema", 0)   # 0: saved before 6.54, which had no number; read as usual
                if not isinstance(sch, int) or isinstance(sch, bool) or sch < 0:
                    raise ValueError(f"unknown saved-data layout {sch!r}")
                if sch > STATE_SCHEMA:
                    # Saved by a newer SpamGuard (a rollback). Read what this version knows, but keep the file as
                    # it was, once, so going forward again loses nothing.
                    keep = f"{p}.layout{sch}.keep"
                    if not os.path.exists(keep):
                        shutil.copy2(p, keep)
                self._apply_state(st)
                self._state_newer = sch if sch > STATE_SCHEMA else None
            except FileNotFoundError:
                continue
            except Exception as e:
                log.warning("Could not load %s: %s", p, e)
                failed.append(p)
                self.__dict__.clear()
                self.__dict__.update({k: (copy.copy(v) if isinstance(v, (dict, list, set, collections.deque)) else v)
                                      for k, v in fresh.items()})
                continue
            if failed:
                log.warning("The state file was damaged; carried on from the last good copy")
                self._restored_from_backup = True
            loaded = True
            break
        if failed and not loaded:
            # Neither copy could be read. They are about to be replaced by a fresh start, so keep them aside
            # (one set only) for anyone who wants to look at what went wrong.
            for p in failed:
                try:
                    shutil.copyfile(p, p + ".unreadable")
                    os.chmod(p + ".unreadable", 0o600)
                except OSError:
                    pass
            self._state_unreadable = True

    def _apply_state(self, st: dict):
        now = time.time()
        self.blocks = {k: v for k, v in st.get("blocks", {}).items() if v.get("expires", 0) > now}
        # 5.10 briefly had blocks on a sender's name; SpamGuard judges behaviour, not people, so they go.
        self.removed_sender_blocks = [v.get("value") for k, v in self.blocks.items() if v.get("kind") == "sender"]
        self.blocks = {k: v for k, v in self.blocks.items() if v.get("kind") != "sender"}
        self.suppressed = {k: v for k, v in st.get("suppressed", {}).items() if v > now}
        self.released = {k: v for k, v in st.get("released", {}).items() if v > now - 86400}
        self.allow_hops = set(st.get("allow_hops", []))
        self.allow_senders = set(st.get("allow_senders", []))
        self.trust_on = {str(n): {str(c): float(t) for c, t in v.items() if isinstance(t, (int, float))}
                         for n, v in (st.get("trust_on") or {}).items() if isinstance(v, dict) and v}
        self.mark_counts = {str(n): [int(v[0]), int(v[1]), float(v[2])] for n, v in (st.get("mark_counts") or {}).items()
                            if isinstance(v, list) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v)}
        self.spam_texts = {str(k): float(v) for k, v in (st.get("spam_texts") or {}).items() if isinstance(v, (int, float))}
        self.verdict_done = {}
        vd = st.get("verdict_done")
        for k, v in (list(vd.items())[-self.UNDO_KEEP:] if isinstance(vd, dict) else []):
            if not (isinstance(k, str) and len(k) <= 40 and isinstance(v, dict)):
                continue
            t = v.get("t")
            if not isinstance(t, (int, float)) or t < now - self.UNDO_DAYS * 86400:
                continue
            rec = {"t": float(t)}
            if isinstance(v.get("block"), str) and len(v["block"]) <= 120:
                rec["block"] = v["block"]
            if isinstance(v.get("let_in"), str) and len(v["let_in"]) <= 200:
                rec["let_in"] = v["let_in"]
            if len(rec) > 1:
                self.verdict_done[k] = rec
        sid = st.get("undo_salt_id")
        self._undo_salt_id_saved = sid[:16] if isinstance(sid, str) and re.fullmatch(r"[0-9a-f]{1,16}", sid) else ""
        lost = st.get("undo_lost_at")
        self.undo_lost_at = float(lost) if isinstance(lost, (int, float)) and not isinstance(lost, bool) and lost > 0 else 0
        self.trust_review = {str(k): float(v) for k, v in (st.get("trust_review") or {}).items() if isinstance(v, (int, float))}
        if not st.get("trust_v") and self.allow_senders:
            # Before 6.44 one "Not spam" tap trusted a name everywhere for good, so a spammer could be trusted by a
            # slip. Names trusted from the page wait for you to confirm them (names in the config file are kept).
            # Regulars SpamGuard knows still get through as known people meanwhile.
            keep = set((getattr(self, "file_cfg", None) or {}).get("allow_senders") or [])
            moved = sorted(self.allow_senders - keep)
            if moved:
                self.trust_review = {n: now for n in moved}
                self.allow_senders -= set(moved)
                self._trust_moved = len(moved)
        self.allow_texts = set(st.get("allow_texts", []))
        self.engine_on_seen = bool(st.get("engine_on_seen"))
        self.extra_channels = dict(st.get("extra_channels", {}))
        self.watch_channels = {str(c) for c in st.get("watch_channels") or [] if isinstance(c, str)}
        self.botsafe_channels = {str(c) for c in st.get("botsafe_channels") or [] if isinstance(c, str)}
        pr = st.get("probe_results")
        self.probe_results = {str(k): v for k, v in pr.items() if isinstance(v, dict)} if isinstance(pr, dict) else {}
        bw = st.get("botsafe_why")
        self.botsafe_why = {str(k): str(v) for k, v in bw.items() if k in self.botsafe_channels} if isinstance(bw, dict) else {}
        rf = st.get("rw_flags")
        if isinstance(rf, list):
            self.rw_flags.extend(f for f in rf[-300:] if isinstance(f, dict) and isinstance(f.get("ts"), (int, float)))
        ra = st.get("rw_adv")
        if isinstance(ra, dict):
            self.rw_adv = {str(k): int(v) for k, v in ra.items() if isinstance(v, (int, float))}
        wn = st.get("way_names")
        if isinstance(wn, dict):
            self.way_names = {str(k): {str(n): float(t) for n, t in v.items() if isinstance(t, (int, float))}
                              for k, v in wn.items() if isinstance(v, dict)}
        bc = st.get("bot_casts")
        if isinstance(bc, dict):
            self.bot_casts = {str(n): {"ts": [float(t) for t in (r.get("ts") or []) if isinstance(t, (int, float))][-20:],
                                       "path": [str(h) for h in (r.get("path") or [])][:3] or None,
                                       "tagged": r.get("tagged") if isinstance(r.get("tagged"), (int, float)) else None}
                              for n, r in list(bc.items())[-200:] if isinstance(r, dict)}
        sl = st.get("stage_log")
        if isinstance(sl, dict):
            self.stage_log = {str(n): [[int(e[0]), str(e[1]), str(e[2])] for e in v if isinstance(e, list) and len(e) == 3
                                       and isinstance(e[0], (int, float))][-self.STAGE_LOG_KEEP:]
                              for n, v in list(sl.items())[-500:] if isinstance(v, list)}
        br = st.get("botsafe_review")
        if isinstance(br, list):
            self.botsafe_review = {str(c) for c in br if c in self.botsafe_channels}
        else:
            # Saved before 6.55: an earlier version could switch on bot-safe from traffic alone. Those it
            # can't tell from your own choices, so they are listed for you to look at; nothing is changed by itself.
            self.botsafe_review = {c for c in self.botsafe_channels if not BOT_CHANNEL_RE.search(c.lstrip("#"))}
        self.settings_history = collections.deque(
            [h for h in st.get("settings_history") or [] if isinstance(h, dict) and isinstance(h.get("ts"), (int, float))
             and isinstance(h.get("label"), str)][:SETTINGS_HISTORY_MAX], maxlen=SETTINGS_HISTORY_MAX)
        sq = st.get("save_seq")
        self.save_seq = sq if isinstance(sq, int) and not isinstance(sq, bool) and 0 <= sq < 2 ** 53 else 0
        ck = st.get("chan_key")
        self.chan_key = ck if isinstance(ck, dict) and isinstance(ck.get("key"), str) else None
        hl = st.get("hist_last")
        self._hist_saved = hl if isinstance(hl, dict) else None
        settings = {}
        for k, v in (st.get("settings") or {}).items():
            k = LEGACY_KEYS.get(k, k)
            if k == "action":  # v4 and earlier
                settings["mode"] = "protect" if v == "drop" else "monitor"
            elif k in META_BY_KEY or k in EXTRA_TUNABLES:
                settings[k] = v
        # A value you have since changed in the config file wins over one set earlier on the page
        seen = st.get("file_seen") if isinstance(st.get("file_seen"), dict) else {}
        self.file_took_over = sorted(k for k in settings if k in seen and k in self.file_cfg and self.file_cfg[k] != seen[k])
        for k in self.file_took_over:
            settings.pop(k)
        self.settings = settings
        self.next_rule_id = int(st.get("next_rule_id", RULE_ID_BASE))
        self.activity.extend(st.get("activity", [])[:300])
        if self.file_took_over:
            self.note("The config file changed since these were set on the page, so the file's values are used: "
                      + ", ".join(self.file_took_over))
        self.catches.extend(t for t in st.get("catches", []) if t > now - 86400)
        self.routes = {k: v for k, v in (st.get("routes") or {}).items() if isinstance(v, list) and len(v) == 4}
        self.relays = dict(st.get("relays") or {})
        self.logged_packets = collections.OrderedDict((p, None) for p in (st.get("logged_packets") or [])[-3000:])
        try:
            self.adv_ev_mark = self._adv_prev_mark = min(float(st.get("adv_ev_mark") or 0), now + 60)
        except (TypeError, ValueError):
            pass
        ch = st.get("chan_heard")
        if isinstance(ch, dict):
            for k, e in list(ch.items())[:200]:
                if isinstance(e, dict) and isinstance(e.get("days"), dict) and isinstance(e.get("hash"), int):
                    days = {d: [int(v[0]), int(v[1]), list(v[2])[:500] if len(v) > 2 and isinstance(v[2], list) else []]
                            for d, v in e["days"].items() if isinstance(v, list) and len(v) >= 2}
                    self.chan_heard[str(k)] = {"name": e.get("name") if isinstance(e.get("name"), str) else None,
                                               "hash": e["hash"] & 0xFF, "first": float(e.get("first") or 0),
                                               "last": float(e.get("last") or 0), "days": days}
        cc = st.get("chan_cands")
        if isinstance(cc, dict):
            self.chan_cands = {str(k)[:32].lower(): float(v) for k, v in list(cc.items())[:300]
                               if isinstance(v, (int, float)) and HASHTAG_RE.fullmatch(str(k))}
        co = st.get("chan_ok")
        if isinstance(co, dict):
            self.chan_ok = {str(k): int(v) for k, v in list(co.items())[:300] if isinstance(v, int)}
        ss = st.get("sigstore_seen")
        if isinstance(ss, dict) and all(isinstance(ss.get(k, 0), int) for k in ("timestamp", "snapshot", "targets")) \
                and (ss.get("root") is None or isinstance(ss.get("root"), dict)):
            self.sigstore_seen = ss
        self.counted_packets = collections.OrderedDict((p, None) for p in (st.get("counted_packets") or [])[-3000:])
        self.known = {k: v for k, v in (st.get("known_senders") or {}).items() if isinstance(v, list) and len(v) == 3}
        self.rule_ids = {k: int(v) for k, v in (st.get("rule_ids") or {}).items()}
        self.hist = {k: v for k, v in (st.get("hist") or {}).items() if isinstance(v, dict) and int(k) > now - 8 * 86400}
        self.daily = {str(k): {str(a): int(b) for a, b in v.items() if isinstance(b, (int, float))}
                      for k, v in (st.get("daily") or {}).items() if isinstance(v, dict)}
        self._day_seed()
        self.hist_mark = float(st.get("hist_mark") or 0)
        fg = st.get("floodguard") or {}
        if isinstance(fg, dict):
            self.fg.update({k: v for k, v in fg.items() if k in ("limit", "since", "last_step", "mark", "peak", "episodes", "learn_start", "ready", "learnt", "learnt_at", "welcomed", "relearn", "v61", "busy_site", "long_watch", "long_last")})
            if not isinstance(self.fg.get("learnt"), dict):
                self.fg["learnt"] = {}
            self.fg_hops = {k: {int(h): int(n) for h, n in v.items()} for k, v in (fg.get("hops") or {}).items()
                            if isinstance(v, dict) and int(k) > now - 8 * 86400}
            self.fg_adv = {k: {int(h): int(n) for h, n in v.items()} for k, v in (fg.get("adv") or {}).items()
                           if isinstance(v, dict) and int(k) > now - 8 * 86400}
            self.fg_hops_all = {k: {int(h): int(n) for h, n in v.items()} for k, v in (fg.get("hops_all") or {}).items()
                                if isinstance(v, dict) and int(k) > now - 2 * 86400}
            self.fg_adv_all = {k: {int(h): int(n) for h, n in v.items()} for k, v in (fg.get("adv_all") or {}).items()
                               if isinstance(v, dict) and int(k) > now - 2 * 86400}
        if not fg.get("v61") if isinstance(fg, dict) else True:
            # 6.1 learns FloodGuard's values from this repeater's own traffic: values set by hand in 6.0
            # are cleared once, so it starts from its own. Whether FloodGuard is on or off is kept.
            fg_keys = [m["key"] for m in SETTINGS_META if m["group"] == "FloodGuard" and m["key"] != "floodguard"]
            cleared = [k for k in fg_keys if k in self.settings]
            for k in cleared:
                self.settings.pop(k, None)
            if cleared:
                self.activity.appendleft({"ts": now, "msg": "FloodGuard now learns its own settings from this repeater's traffic, "
                                          "so the FloodGuard values set in 6.0 were cleared. You can set them again on the "
                                          "FloodGuard page once it has learnt."})
        self.fg["v61"] = 1
        jm = st.get("interference") or {}
        if isinstance(jm, dict):
            self.jam.update({k: v for k, v in jm.items() if k in ("mark", "since", "peak", "episodes", "backfilled")})
            self.jam["episodes"] = [e for e in (self.jam.get("episodes") or []) if isinstance(e, dict)][-50:]
        self.reset_at = float(st.get("reset_at") or 0)
        self.monitor_since = float(st.get("monitor_since") or 0)
        self.view_marks = {k: float(v) for k, v in (st.get("view_marks") or {}).items()}
        self.hidden_sources = {k: float(v) for k, v in (st.get("hidden_sources") or {}).items() if float(v) > now - 8 * 86400}
        self.genuine_marks = [float(t) for t in (st.get("genuine_marks") or []) if float(t) > now - 7 * 86400]
        sm = st.get("stem_memory")
        self.stem_memory = {k: float(v) for k, v in sm.items()
                            if isinstance(k, str) and STEM_KEY.fullmatch(k) and isinstance(v, (int, float)) and not isinstance(v, bool)
                            and math.isfinite(v) and now - self.STEM_MEMORY_DAYS * 86400 < float(v) <= now + 3600
                            } if isinstance(sm, dict) else {}
        al = st.get("auto_level")
        self._auto_level = {k: v for k, v in al.items() if k in ("up", "down", "back", "below", "last", "armed") and isinstance(v, (int, float))} if isinstance(al, dict) else {}
        self.profiles = {k: v for k, v in (st.get("profiles") or {}).items() if isinstance(v, dict)}
        self.profile_in_use = st.get("profile_in_use") if st.get("profile_in_use") in self.profiles else None
        self.held.extend(h for h in (st.get("held") or []) if isinstance(h, dict) and h.get("ts", 0) > now - 86400)
        for name, v in (st.get("senders") or {}).items():
            if isinstance(v, list) and len(v) in (2, 3):
                last = float(v[2]) if len(v) == 3 else float(v[0])
                if last > now - 86400:
                    self.sender_history[name] = {"first": v[0], "count": int(v[1]), "last": last, "hops": set()}
        self.homes = {str(k): {str(h): int(n) for h, n in v.items()} for k, v in (st.get("homes") or {}).items()
                      if isinstance(v, dict)}
        # When each repeater was first heard, kept across restarts: the settling rule must not treat every repeater as
        # brand new for six hours after SpamGuard restarts.
        self.node_first = {}
        for k, v in (st.get("node_first") or {}).items():
            if isinstance(k, str) and isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v <= now + 60:
                self.node_first[k] = float(v)
        self.pos_hist = {}
        for k, v in (st.get("pos_hist") or {}).items():
            try:
                pts = [[float(a), round(float(b), 4), round(float(c), 4)] for a, b, c in v][-3:]
            except (TypeError, ValueError):
                continue
            if pts:
                self.pos_hist[str(k).upper()] = pts
        self.on_watch = {str(k): dict(v) for k, v in (st.get("on_watch") or {}).items()
                         if isinstance(v, dict) and isinstance(v.get("since"), (int, float)) and isinstance(v.get("clean_from"), (int, float))}
        self.last_way = {str(k): [float(v[0]), str(v[1])] for k, v in (st.get("last_way") or {}).items()
                         if isinstance(v, list) and len(v) == 2 and isinstance(v[0], (int, float))}
        self.last_full = {str(k): [float(v[0]), [str(h) for h in v[1]][:20], v[2] if isinstance(v[2], (int, float)) else None, bool(v[3])]
                          for k, v in (st.get("last_full") or {}).items()
                          if isinstance(v, list) and len(v) == 4 and isinstance(v[0], (int, float)) and isinstance(v[1], list)}
        self.route_log = {str(k): {"last": float(v.get("last") or 0),
                                   **{w: {str(n): float(t) for n, t in (v.get(w) or {}).items() if isinstance(t, (int, float))}
                                      for w in ("spam", "spoof", "known")}}
                          for k, v in (st.get("route_log") or {}).items() if isinstance(v, dict)}
        self.sentences = {str(k): {"text": str(v.get("text") or "")[:300], "ch": str(v.get("ch") or "Public"),
                                   "last": str(v.get("last") or "")[:300],
                                   "names": {str(n): float(t) for n, t in (v.get("names") or {}).items() if isinstance(t, (int, float))}}
                          for k, v in (st.get("sentences") or {}).items() if isinstance(v, dict)}
        self.sentence_quiet = {str(k): float(t) for k, t in (st.get("sentence_quiet") or {}).items()
                               if isinstance(t, (int, float)) and t > now - self.SENTENCE_DAYS * 86400}
        self.offences = {str(k): [float(t) for t in v if t > now - 2 * 86400][-20:] for k, v in (st.get("offences") or {}).items()
                         if isinstance(v, list)}
        for k, v in (st.get("slow_sends") or {}).items():
            if isinstance(v, dict) and v.get("who") and isinstance(v.get("ts"), list):
                ts = [float(t) for t in v["ts"] if float(t) > now - 172800]
                if ts:
                    self.slow_sends[k] = {"who": str(v["who"]), "ch": v.get("ch"), "snip": str(v.get("snip") or ""), "ts": ts[-40:],
                                          "last": str(v.get("last") or "")[:300],
                                          "words": [str(w)[:40] for w in (v.get("words") or [])][:60],
                                          "hops": [str(h)[:8] for h in (v.get("hops") or [])][:5]}
        if isinstance(st.get("text_sense"), dict):
            self.sense.load(st["text_sense"])
            self.sense_learned = {str(k): str(v) for k, v in (st["text_sense"].get("learned") or {}).items()}
        for k, v in (st.get("dev_names") or {}).items():
            if re.fullmatch(r"[0-9A-F]{64}", str(k)) and isinstance(v, list):
                rows = [[str(x[0])[:40], float(x[1]), float(x[2])] for x in v
                        if isinstance(x, list) and len(x) == 3 and isinstance(x[1], (int, float)) and isinstance(x[2], (int, float))
                        and float(x[2]) > now - self.DEV_DAYS * 86400]
                if rows:
                    self.dev_names[str(k)] = rows[-self.DEV_NAMES_MAX:]
        for k, v in (st.get("links_dismissed") or {}).items():
            if isinstance(v, (int, float)) and re.fullmatch(r"[0-9a-f]{10}", str(k)):
                self.links_dismissed[str(k)] = float(v)
        for k, v in (st.get("name_links") or {}).items():
            if isinstance(v, dict) and isinstance(v.get("after"), list) and float(v.get("ts") or 0) > now - 8 * 86400:
                self.name_links[str(k)] = {"after": [str(x) for x in v["after"]][:10], "ts": float(v["ts"])}
        for k, v in (st.get("signer_bind") or {}).items():
            if isinstance(k, str) and isinstance(v, str) and re.fullmatch(r"[0-9A-F]{16}", k):
                self.signer_bind[k] = v[:60]
        for d, v in (st.get("signed_stats") or {}).items():
            if isinstance(v, dict) and re.fullmatch(r"\d{4}-\d\d-\d\d", str(d)):
                self.signed_stats[str(d)] = {k: int(v.get(k) or 0) for k in ("n", "ok", "bad", "unk", "ids")}
        day8 = now - 8 * 86400
        for k, v in (st.get("clocks") or {}).items():
            if isinstance(v, list):
                d = [[int(x[0]), int(x[1])] + ([str(x[2])[:8]] if len(x) == 3 and isinstance(x[2], str) else [])
                     for x in v if isinstance(x, list) and len(x) in (2, 3)
                     and all(isinstance(y, int) and not isinstance(y, bool) for y in x[:2]) and 0 < x[0] <= now + 60
                     and abs(x[1]) < 10 ** 10][-20:]
                if d:
                    self.clocks[str(k)[:40]] = d
        for k, v in list((st.get("dirs") or {}).items())[-3000:]:
            d = self._clean_dir(v, now)
            if d:
                self.dirs[str(k)[:40]] = d
        self.count_ping = float(st.get("count_ping") or 0) if isinstance(st.get("count_ping"), (int, float)) else 0
        aut = st.get("auto_update_tried")
        if isinstance(aut, dict) and isinstance(aut.get("version"), str) and isinstance(aut.get("ts"), (int, float)):
            self.auto_update_tried = {"version": aut["version"][:20], "ts": float(aut["ts"]),
                                      "tries": max(1, min(9, int(aut.get("tries") or 1))) if isinstance(aut.get("tries"), int) else 1}
        for k, v in (st.get("fam_names") or {}).items():
            if isinstance(v, list):
                names = {str(x)[:40] for x in v if isinstance(x, str) and x}
                if names:
                    self.fam_names[str(k)[:40]] = set(sorted(names)[:8])
        for k, v in (st.get("near") or {}).items():
            if isinstance(v, list):
                d = [int(x) for x in v if isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= 64][-30:]
                if d:
                    self.near[str(k)] = d
        for k, v in (st.get("spam_marked") or {}).items():
            if isinstance(v, list):
                ts = [float(t) for t in v if isinstance(t, (int, float)) and math.isfinite(t) and 0 < t <= now + 60][-20:]
                if ts:
                    self.spam_marked[str(k)] = ts
        for k, v in (st.get("sender_paths") or {}).items():
            if isinstance(v, dict):
                d = {str(pk): {str(dk): int(dn) for dk, dn in pv.items() if float(dk) > day8}
                     for pk, pv in v.items() if isinstance(pv, dict)}
                d = {pk: pv for pk, pv in d.items() if pv}
                if d:
                    self.sender_paths[str(k)] = d
        for k, v in (st.get("held_names") or {}).items():
            if isinstance(v, dict):
                d = {str(dk): [int(x) for x in dv][:2] for dk, dv in v.items()
                     if isinstance(dv, list) and len(dv) == 2 and float(dk) > day8}
                if d:
                    self.held_names[str(k)] = d
        for k, v in (st.get("labels") or {}).items():
            if v in ("spam", "not_spam"):
                self.labels[str(k)] = v
        self.label_at = {str(k): float(t) for k, t in (st.get("label_at") or {}).items() if str(k) in self.labels}
        if isinstance(st.get("level_preview"), dict):
            self.level_preview = st["level_preview"]
            self._preview_tried = float(self.level_preview.get("ran") or self.level_preview.get("failed") or 0)
        for b in self.blocks.values():
            b.setdefault("hits", 0)
            b.setdefault("source", "manual" if b.get("manual") else ("hop" if b.get("kind") == "hop" else "campaign"))
            if b.get("kind") == "hop":
                b.setdefault("paths", {})
            if "id" not in b:
                b["id"] = self._new_id()

    SAVE_EVERY = 900          # routine saves: slow learning lost in a power cut is learnt again from openHop
    SAVE_URGENT_GAP = 30      # important changes noticed by the checking loop: at most one save this often

    def _save_state(self, force=False, final=False):
        """Written straight away for important changes, otherwise at most every 15 minutes, compressed, to spare
        the SD card. Short-lived duplicate rules don't count: losing them in a power cut is harmless.
        A clean stop (restart, update) always saves."""
        now = time.time()
        if final and self.cfg.get("replay_watch") and self.rw_seen:
            self._rw_save()
        if not force and now - self._last_save < self.SAVE_EVERY:
            return
        if not final and now - getattr(self, "_save_failed_at", 0) < 30:
            return   # failed a moment ago (card full or read-only?): try again shortly rather than on every check
        path = (self.cfg.get("state_file") or self.file_cfg.get("state_file", DEFAULT_CONFIG["state_file"])) + ".gz"
        important = self._important
        t_save = time.monotonic()
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            if os.path.lexists(tmp):
                os.remove(tmp)
            self.save_seq = self.__dict__.get("save_seq", 0) + 1   # which save is newest, whatever the file dates say
            raw = json.dumps(self.state_dict(), separators=(",", ":")).encode("utf-8")
            data = gzip.compress(raw, compresslevel=6, mtime=0)   # about a sixth of the size: far less written
            self.state_bytes = (len(raw), len(data))
            self.save_ms = round((time.monotonic() - t_save) * 1000)
            # readable by SpamGuard only: it holds private channel keys and recent messages
            with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())   # on the card before it replaces the old copy (at most every few minutes)
            if os.path.exists(path):
                os.replace(path, path + ".bak")   # the last good copy, in case this one is ever damaged
            os.replace(tmp, path)
            try:   # and the rename itself on the card, so a power cut straight after can't undo it
                dfd = os.open(os.path.dirname(path) or ".", os.O_RDONLY)
                try:
                    os.fsync(dfd)
                finally:
                    os.close(dfd)
            except OSError:
                pass
        except Exception as e:
            log.warning("Could not save state: %s", e)
            self._important = self._important or important   # still to be saved: try again soon
            self._save_failed_at, self._save_error = now, str(e)[:200]
            self._save_failures = getattr(self, "_save_failures", 0) + 1
            return
        self._last_save = now
        self._important = False
        self._save_failures, self._save_error = 0, None

    def state_dict(self) -> dict:
        """Everything SpamGuard has learnt, as saved to its state file (and handed to the plugin when moving)."""
        now = time.time()
        return {
                    "version": VERSION,
                    "state_schema": STATE_SCHEMA,
                    "save_seq": self.__dict__.get("save_seq", 0),
                    "chan_key": self.__dict__.get("chan_key"),
                    "blocks": self.blocks,
                    "suppressed": self.suppressed,
                    "released": self.released,
                    "allow_hops": sorted(self.allow_hops),
                    "allow_senders": sorted(self.allow_senders),
                    "trust_on": self.trust_on,
                    "trust_v": 2,
                    "trust_review": self.trust_review,
                    "mark_counts": dict(list(self.mark_counts.items())[-2000:]),
                    "verdict_done": {k: v for k, v in list(self.verdict_done.items())[-self.UNDO_KEEP:]
                                     if float(v.get("t") or 0) > time.time() - self.UNDO_DAYS * 86400},
                    "undo_salt_id": self.__dict__.get("_undo_salt_id") or getattr(self, "_undo_salt_id_saved", ""),
                    "undo_lost_at": getattr(self, "undo_lost_at", 0),
                    "spam_texts": dict(list(self.spam_texts.items())[-3000:]),
                    "allow_texts": sorted(self.allow_texts),
                    "engine_on_seen": bool(getattr(self, "engine_on_seen", False)),
                    "extra_channels": self.extra_channels,
                    "watch_channels": sorted(getattr(self, "watch_channels", ())),
                    "botsafe_channels": sorted(getattr(self, "botsafe_channels", ())),
                    "botsafe_why": self.__dict__.get("botsafe_why") or {},
                    "probe_results": self.__dict__.get("probe_results") or {},
                    "botsafe_review": sorted(self.__dict__.get("botsafe_review") or ()),
                    "way_names": {k: {n: round(t) for n, t in v.items()} for k, v in list(self.way_names.items())[-300:]},
                    "stage_log": dict(list((self.__dict__.get("stage_log") or {}).items())[-500:]),
                    "bot_casts": {n: {"ts": [round(t) for t in r["ts"]], "path": r.get("path"), "tagged": r.get("tagged")}
                                  for n, r in list((self.__dict__.get("bot_casts") or {}).items())[-200:]},
                    "rw_flags": list(self.rw_flags), "rw_adv": dict(list(self.rw_adv.items())[-5000:]),
                    "settings_history": list(getattr(self, "settings_history", ())),
                    "hist_last": self.__dict__.get("_hist_last"),
                    "settings": self.settings,
                    "file_seen": {k: self.file_cfg.get(k, "(not in the file)") for k in self.settings},
                    "next_rule_id": self.next_rule_id,
                    "activity": list(self.activity)[:300],
                    "catches": [t for t in self.catches if t > now - 86400],
                    "routes": self.routes,
                    "relays": self.relays,
                    "logged_packets": list(self.logged_packets), "adv_ev_mark": round(self.adv_ev_mark, 2),
                    "chan_heard": self.chan_heard, "chan_cands": {k: round(v) for k, v in self.chan_cands.items()},
                    "chan_ok": self.chan_ok,
                    **({"sigstore_seen": self.sigstore_seen} if self.sigstore_seen else {}),
                    "counted_packets": list(self.counted_packets),
                    "known_senders": self.known,
                    "held": list(self.held),
                    "hist": self.hist,
                    "daily": self.daily,
                    "hist_mark": self.hist_mark,
                    "interference": {k: self.jam.get(k) for k in ("mark", "since", "peak", "episodes", "backfilled")},
                    "floodguard": {**{k: self.fg.get(k) for k in ("limit", "since", "last_step", "mark", "peak", "episodes", "learn_start", "ready", "learnt", "learnt_at", "welcomed", "relearn", "v61", "busy_site", "long_watch", "long_last")},
                                   "hops": self.fg_hops, "adv": self.fg_adv,
                                   "hops_all": self.fg_hops_all, "adv_all": self.fg_adv_all},
                    "reset_at": getattr(self, "reset_at", 0.0),
                    "monitor_since": getattr(self, "monitor_since", 0.0),
                    "view_marks": getattr(self, "view_marks", {}),
                    "hidden_sources": getattr(self, "hidden_sources", {}),
                    "genuine_marks": getattr(self, "genuine_marks", [])[-50:],
                    "auto_level": getattr(self, "_auto_level", {}),
                    "stem_memory": dict(sorted(getattr(self, "stem_memory", {}).items(), key=lambda kv: -kv[1])[:200]),
                    "profiles": self.profiles, "profile_in_use": self.profile_in_use,
                    "rule_ids": self.rule_ids,
                    "senders": {k: [round(v["first"], 1), v["count"], round(float(v.get("last") or v["first"]), 1)]
                                for k, v in list(self.sender_history.items())[-3000:]},
                    "name_links": self.name_links,
                    "links_dismissed": {k: v for k, v in self.links_dismissed.items() if v > time.time() - 7 * 86400},
                    "signer_bind": dict(list(self.signer_bind.items())[-500:]),
                    "signed_stats": self.signed_stats,
                    "held_names": dict(list(self.held_names.items())[-3000:]),
                    "sender_paths": dict(list(self.sender_paths.items())[-self.SENDER_PATHS_MAX:]),
                    "labels": dict(list(self.labels.items())[-1000:]),
                    "near": {k: v[-30:] for k, v in list(self.near.items())[-3000:] if v},
                    "fam_names": {k: sorted(v)[:8] for k, v in list(self.fam_names.items())[-3000:] if v},
                    "dev_names": {k: v for k, v in list(self.dev_names.items())[-4000:]},
                    "clocks": {k: v[-20:] for k, v in list(self.clocks.items())[-3000:] if v},
                    "dirs": dict(list(self.dirs.items())[-3000:]),
                    "spam_marked": {k: [round(t, 1) for t in v[-20:]] for k, v in list(self.spam_marked.items())[-2000:]
                                    if v and v[-1] > time.time() - 30 * 86400},
                    "label_at": {k: round(self.label_at[k], 1) for k in list(self.labels)[-1000:] if k in self.label_at},
                    "level_preview": self.level_preview,
                    "auto_update_tried": self.auto_update_tried,
                    "count_ping": round(float(self.count_ping or 0), 1),
                    "offences": {k: [round(t, 1) for t in v[-20:]] for k, v in list(self.offences.items())[-500:]},
                    "homes": dict(list(self.homes.items())[-3000:]),
                    "pos_hist": dict(list(self.pos_hist.items())[-3000:]),
                    "node_first": {k: round(v) for k, v in list(self.node_first.items())[-3000:]},
                    "on_watch": dict(list(self.on_watch.items())[-500:]),
                    "last_way": dict(list(self.last_way.items())[-3000:]),
                    "last_full": dict(list(self.last_full.items())[-1500:]),
                    "sentences": dict(list(self.sentences.items())[-self.SENTENCES_MAX:]),
                    "sentence_quiet": {k: round(t, 1) for k, t in list(self.sentence_quiet.items())[-500:]},
                    "route_log": dict(list(self.route_log.items())[-self.ROUTES_MAX:]),
                    "slow_sends": {k: {"who": v["who"], "ch": v["ch"], "snip": v["snip"], "last": v.get("last") or "",
                                       "words": v.get("words") or [], "hops": v.get("hops") or [],
                                       "ts": [round(t, 1) for t in v["ts"][-40:]]}
                                   for k, v in list(self.slow_sends.items())[-1500:]},
                    **({"text_sense": dict(self.sense.to_dict(), learned=dict(list(self.sense_learned.items())[-1000:]))}
                       if (self.cfg.get("text_sense") or self.sense.n[1] > 0) else {}),
                }

    def reset_all(self):
        """Back to a fresh install, keeping only Monitor/Protect and channels you added. Nothing recorded is
        thrown away (activity, charts and the evidence log are all kept), but the page only shows what
        happens after the reset, so old and new don't get mixed up.
        Removed blocks don't wait 24 hours: detection starts again straight away."""
        mode = self.cfg.get("mode", "monitor")
        self.reset_at = time.time()
        n = len(self.blocks)
        self.blocks.clear()
        self.suppressed.clear()
        self.signer_bind.clear()
        self.signer_suggest.clear()
        self._signed_ok.clear()
        self.allow_hops.clear()
        self.allow_senders.clear()
        self.trust_on.clear()
        self.mark_counts.clear()
        self.verdict_done.clear()
        self.spam_texts.clear()
        self.trust_review.clear()
        self.allow_texts.clear()
        self.on_watch.clear()
        self.sentences.clear()
        kept = {k: v for k, v in self.settings.items() if k in KEEP_ON_RESET}
        self.settings = dict(kept, **({"mode": mode} if mode != DEFAULT_CONFIG["mode"] else {}))
        self.routes.clear()
        self.stem_memory.clear()
        self.relays.clear()
        self.adv_routes.clear()
        self._adv_stamp += 1
        self.clusters.clear()
        self.held.clear()
        self.rule_ids.clear()
        # FloodGuard starts again too: what it learnt, its flood limit and its learning days. (The noise
        # measurements and recorded interference stay: they're a record, not a setting.)
        self.fg.update(limit=None, learnt={}, learnt_at=None, ready=None, relearn=None, learn_start=None,
                       episodes=0, peak=0.0, start_now=None, welcomed=None)
        self.fg_hops.clear()
        self.fg_adv.clear()
        self._hop_pending.clear()
        for e in self.events:            # recent messages are judged again under the fresh rules
            e.matched = None
        self.rebuild_cfg()
        # Same starting point as a new install reading openHop's recent traffic: names heard in the
        # last day that don't look made-up count as known, so regulars aren't all held at first.
        self.known = {}
        for name, h in self.sender_history.items():
            if name and name != "?" and not is_obfuscated(name, name=True) \
                    and name_score(name, self.name_res, bool(self.cfg.get("punct_names"))) < self.cfg["name_score_threshold"]:
                self.known[name] = [h["first"], h["first"], h["count"]]
        self.note(f"Started again from scratch: {n} block{'' if n == 1 else 's'}, all settings and exceptions "
                  f"cleared ({'Protect' if mode == 'protect' else 'Monitor'} mode kept)")
        self._important = True

    def _new_id(self) -> int:
        used = set()
        for b in self.blocks.values():
            used.add(b.get("id"))
            used.update((b.get("paths") or {}).values())
            used.update((b.get("allow_ids") or {}).values())
            used.update((b.get("ids") or {}).values())
            used.update((b.get("size_ids") or {}).values())
        used.update(self.rule_ids.values())
        while self.next_rule_id in used:
            self.next_rule_id += 1
        rid = self.next_rule_id
        self.next_rule_id += 1
        if self.next_rule_id > RULE_ID_BASE + 90000:
            self.next_rule_id = RULE_ID_BASE
        return rid

    # ---- openHop API ----
    def _api(self, method: str, path: str, body: Optional[dict] = None, timeout: float = 15) -> Any:
        url = self.cfg["openhop_url"].rstrip("/") + path
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Accept", "application/json")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if self.cfg.get("api_key"):
            req.add_header("X-API-Key", self.cfg["api_key"])
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=timeout) as r:
            res = json.loads(r.read().decode() or "{}")
        self.openhop_ms = round((time.time() - t0) * 1000)
        if isinstance(res, dict) and res.get("success") is False:
            raise RuntimeError(res.get("error") or res.get("message") or "API error")
        return res

    # ---- allow-list helpers ----
    def hop_allowed(self, hop: str) -> bool:
        return any(hops_related(hop, a) for a in self.allow_hops)

    def text_allowed(self, text: str) -> bool:
        """A message you let through by its text: it has to be mostly that text, so wrapping spam round an allowed
        phrase doesn't make the spam exempt."""
        low = text.casefold()
        size = len(re.sub(r"\s+", " ", MENTION.sub(" ", low)).strip())
        return any(a.casefold() in low and size <= 2 * len(a.strip()) + 20 for a in self.allow_texts if a)

    # ---- matching (mirrors the openHop rules SpamGuard writes) ----
    @staticmethod
    def _starts_cond(hops: list) -> list:
        """Rule conditions that are true only when a route STARTS with these repeaters, in this order. openHop
        compares a route with a list in order, first repeater first, so "not before these, and before the next
        code up" pins the start of the route down."""
        hops = [str(h).upper() for h in hops]
        if len(hops) == 1 and len(hops[0]) < 6:
            upper = [hops[0] + "00"]     # just above this code and below any longer code that starts the same
        else:                            # the next code up, carrying when a code is already the highest
            upper = list(hops)
            while upper and upper[-1] == "F" * len(upper[-1]):
                upper.pop()
            if upper:
                upper[-1] = f"{int(upper[-1], 16) + 1:0{len(upper[-1])}X}"
            else:
                upper = None
        return [{"field": "path_hashes", "op": "gte", "value": hops}] + \
            ([{"field": "path_hashes", "op": "lt", "value": upper}] if upper else [])

    @staticmethod
    def _starts_at(path, value: str) -> bool:
        """SpamGuard's own version of the same test: is this repeater the first on the route?"""
        p0, v = str(path[0]).upper(), str(value).upper()
        return len(p0) <= len(v) and p0 == v[:len(p0)]

    def hop_mode(self, b: dict) -> str:
        return b.get("match") or self.cfg.get("hop_match_mode", "starts_known")

    # ---- known people ----
    TRUST_WARN_SECONDS = 12 * 3600

    def trusted_here(self, name: str, channel) -> bool:
        """Trusted on this channel only (from marking a held message there as not spam)."""
        return bool(name) and channel in (self.trust_on.get(name) or ())

    def is_known(self, name: str) -> bool:
        if name in self.allow_senders:
            return True
        if name in self.on_watch:
            return False   # on watch: treated as a stranger until their messages look normal again
        if getattr(self, "offences", None) and name in self.offences and self.repeat_offender(name):
            return False   # held for repeating twice today: not let through blocks as a known person for now
        v = self.known.get(name)
        return bool(v) and v[2] >= int(self.cfg.get("known_min_msgs", 1)) \
            and time.time() - v[0] >= 60 * int(self.cfg.get("known_min_minutes", 0))

    def earned_known(self, name: str) -> bool:
        """Has this name earned the known pass, whatever has happened since (being held for repeating, or put on
        watch, takes the pass away for a while but doesn't make them a stranger)."""
        v = self.known.get(name)
        return name in self.allow_senders or (bool(v) and v[2] >= int(self.cfg.get("known_min_msgs", 1))
                                              and time.time() - v[0] >= 60 * int(self.cfg.get("known_min_minutes", 0)))

    SETTLED_DAYS = 7      # known this long, with this many messages, before keyboard junk from the name is let through
    SETTLED_MSGS = 10

    def settled(self, name: str) -> bool:
        """A long-standing known name. Junk-text rules let only these through, so a name that earned the known pass
        quickly (a sleeper) can't use it to send keyboard junk."""
        if name in self.allow_senders:
            return True
        v = self.known.get(name)
        now = time.time()
        if any(t > now - 30 * 86400 for t in self.spam_marked.get(name, ())) or self.repeat_offender(name):
            return False   # you marked their message as spam, or they keep tripping limits: no long-standing pass
        return self.is_known(name) and bool(v) and v[2] >= self.SETTLED_MSGS \
            and now - v[0] >= self.SETTLED_DAYS * 86400

    def settled_list(self) -> list[str]:
        return [n for n in self.known_list() if self.settled(n)]

    def known_list(self) -> list[str]:
        """The names written to openHop for 'let known people through' (most recently heard kept)."""
        names = [k for k in self.known if self.is_known(k)]
        names = sorted(names, key=lambda k: -self.known[k][1])[:2000]
        # Never "Unknown": openHop gives that name to every message without a "Name: " prefix.
        return sorted((set(names) | {n for n in self.allow_senders if n}) - {"Unknown"})

    def _held_in_passing(self, e: Event) -> bool:
        """Held only because it passed THROUGH a blocked repeater partway along its route
        (spam starts at the blocked repeater itself)."""
        b = self.blocks.get(e.matched) if e.matched else None
        return bool(b and b["kind"] == "hop" and self.gated(b) and e.path and not self._same_hop(e.path[0], b["value"]))

    def _wrongly_caught_regular(self, e: Event) -> bool:
        """Someone who has chatted for over an hour under a normal-looking name, caught only by a route
        block or a campaign text: keep getting to know them, so one wrong block can't lock regulars out."""
        b = self.blocks.get(e.matched) if e.matched else None
        return bool(b) and b.get("source") in ("rotation", "campaign") and self.established(e.sender) \
            and not (e.random or e.obfuscated or e.garbage)

    def learn_sender(self, e: Event, spam: bool):
        """Count a genuine message towards its sender becoming known."""
        if spam or e.random or e.obfuscated or not e.sender or e.sender in ("?", "Unknown"):
            return
        if noise_name(e.sender) and e.sender not in self.allow_senders:
            return   # keyboard-mashed throwaway names never earn the known-people pass by sending a few quiet messages
        if e.matched and not self._held_in_passing(e) and not self._wrongly_caught_regular(e):
            return
        if e.sender not in self.allow_senders and self._said_before(e):
            return   # the same message again, or nearly: saying one thing over and over doesn't earn the known pass
        for b in self.blocks.values():  # never learn from messages that START at a blocked repeater
            if b["kind"] == "hop" and e.path and self._same_hop(e.path[0], b["value"]):
                if self.cfg.get("newcomer_relief"):
                    # Experimental: a newcomer who is not random, disguised or repeating, and whose messages have also
                    # arrived by other ways in, is not kept a stranger just because a blocked repeater is nearest to them.
                    if self._other_route_messages(e.sender, b["value"]) >= 2:
                        continue
                return
        was = self.is_known(e.sender)
        v = self.known.get(e.sender)
        if v is None:
            self.known[e.sender] = [e.ts, e.ts, 1]
        elif e.ts > v[1]:  # messages read again after a restart are older: don't count twice
            v[1] = e.ts
            v[2] += 1
        if not was and self.is_known(e.sender):
            self._important = True

    # ---- history for the overview ----
    def airtime_ms(self, length: int) -> float:
        """LoRa time on air for one packet with openHop's radio settings (0 if unknown)."""
        r = self.radio
        try:
            sf, bw, cr = int(r["spreading_factor"]), float(r["bandwidth"]), int(r["coding_rate"])
        except (KeyError, TypeError, ValueError):
            return 0.0
        if not (5 <= sf <= 12 and bw > 0 and length > 0):
            return 0.0
        cr = cr - 4 if cr > 4 else cr          # 5..8 means 4/5..4/8
        tsym = (2 ** sf) / bw * 1000
        de = 1 if tsym > 16 else 0
        pre = int(r.get("preamble_length") or 8)
        n = 8 + max(math.ceil((8 * length - 4 * sf + 28 + 16) / (4 * (sf - 2 * de))) * (cr + 4), 0)
        return (pre + 4.25 + n) * tsym

    # ---- FloodGuard ----
    # Floods of encrypted packets with a new identity each time can't be told apart by sender or text, and
    # their routes can be padded. What a sender can't fake is how busy this repeater's own radio is, so
    # FloodGuard measures that from every packet openHop hears and sends (whatever its type), and while
    # flood traffic keeps the radio too busy it stops passing on flood packets that have come a long way.
    FG_WINDOW = 300            # busy is measured over five minutes
    FG_SUSTAIN = 60            # and has to last a minute before FloodGuard steps in
    FG_STEP_SECONDS = 120      # it tightens at most once every two minutes
    FG_MIN_FLOOD_SHARE = 0.6   # only when most of the airtime is flood traffic
    FG_MIN_PACKETS = 20        # and there's enough of it to judge
    FG_DEFAULT_REACH = 15      # longest normal route, until it has learnt this mesh's
    FG_DAMAGED_MAX = 0.25      # damaged copies are set aside from the flood share up to this part of the airtime;
                               # more than that counts as flood traffic, so junk with a bad check can't hide a flood
    FG_RULE_RE = re.compile(r"^Policy blocked packet \(rule (\d+)")

    def fg_rule_ids(self) -> set:
        return {self.rule_ids[k] for k in ("flood:limit", "flood:unscoped", "flood:advert") if k in self.rule_ids}

    def fg_over(self, hops: int, ptype: int, route: int) -> bool:
        """Whether one of FloodGuard's rules, as they stand now, covers a flood packet."""
        c = self.cfg
        if not c.get("floodguard"):
            return False
        lim = self.fg.get("limit")
        u, a = int(c.get("flood_max_unscoped") or 0), int(c.get("flood_max_advert") or 0)
        return bool((lim and hops >= lim) or (u and route == ROUTE_FLOOD and hops >= u)
                    or (a and ptype == PAYLOAD_TYPE_ADVERT and hops >= a))

    def fg_observe(self, p: dict):
        """One packet openHop heard or sent: the airtime it took (twice if this repeater passed it on),
        whether it was a flood packet, how far it had come, and whether a FloodGuard rule stopped it.
        Each packet is counted once, also across restarts."""
        try:
            ts = float(p.get("timestamp") or 0)
            length, route, ptype = int(p.get("length") or 0), int(p.get("route", -1)), int(p.get("type", -1))
        except (TypeError, ValueError):
            return
        counted = ts <= self.fg["mark"]       # already in the hourly counts before a restart
        if counted and ts <= self._air_mark:
            return
        self._air_mark = max(self._air_mark, ts)
        ms = self.airtime_ms(length) if length > 0 else 0.0
        sent = bool(p.get("transmitted"))
        tx_failed = "tx failed" in str(p.get("drop_reason") or "").lower()
        if tx_failed:
            self.tx_fails.append(ts)       # openHop tried to send and the radio didn't
        elif sent:
            self.tx_ok_at = max(self.tx_ok_at or 0.0, ts)
            self.tx_oks.append(ts)
        if (sent or tx_failed) and "lbt_attempts" in p:   # this packet's own outcome, not a neighbour's
            try:
                self.lbt.append((ts, max(0, int(p.get("lbt_attempts") or 0)), bool(p.get("lbt_channel_busy")),
                                 int(p.get("route", -1)) in (ROUTE_TRANSPORT_FLOOD, ROUTE_FLOOD)))
            except (TypeError, ValueError):
                pass
        local = "rssi" in p and not p.get("rssi") and not p.get("snr") and not p.get("rx_radio_id")
        on_air = ms if local else ms * (2 if sent else 1)
        flood = route in (ROUTE_TRANSPORT_FLOOD, ROUTE_FLOOD)
        hops = len(parse_path(p.get("original_path")))
        m = self.FG_RULE_RE.match(str(p.get("drop_reason") or ""))
        stopped = bool(m) and int(m.group(1)) in self.fg_rule_ids()
        wd_stopped = bool(m) and int(m.group(1)) in self.wardrive_rule_ids()
        dd_stopped = bool(m) and int(m.group(1)) in self.damaged_rule_ids()
        wd_heard = False
        if ptype == PAYLOAD_TYPE_GRP_TXT and self.cfg.get("wardrive_block") and not local:
            try:
                first = int(str(p.get("payload") or "")[:2], 16)
                wd_heard = any(channel_hash_byte(k) == first for k in self.wardrive_channels().values())
            except ValueError:
                pass
        damaged = keyed = False
        if ptype == PAYLOAD_TYPE_GRP_TXT and not local and self.cfg.get("channels"):
            try:
                state = group_text_state(bytes.fromhex(p.get("payload") or ""), self.cfg["channels"])
            except ValueError:
                state = "other"
            keyed, damaged = state != "other", state == "bad"
        self.air.append((ts, on_air, flood, route in (2, 3), damaged))
        while self.air and (self.air[0][0] < time.time() - 900 or len(self.air) > 20000):
            self.air.popleft()
        if counted:
            return
        self.fg["mark"] = ts
        hour = str(int(ts // 3600 * 3600))
        h = self.hist.setdefault(hour, {"m": 0, "c": 0, "x": 0, "g": 0, "a": 0.0, "h": {}})
        h["ar"] = round(h.get("ar", 0) + on_air)
        if not local:
            h["pk"] = h.get("pk", 0) + 1
            if 0 <= ptype <= 15:   # packets and airtime by kind, per hour, for FloodGuard's breakdown
                kt = h.setdefault("kt", {}).setdefault(str(ptype), [0, 0])
                kt[0] += 1
                kt[1] = round(kt[1] + ms)
        if keyed:
            h["gp"] = h.get("gp", 0) + 1            # channel packets we hold a key for
        if damaged:
            h["dp"] = h.get("dp", 0) + 1            # ...whose check value failed: damaged copies
            h["dr"] = round(h.get("dr", 0) + on_air)
        if dd_stopped:
            h["ds"] = h.get("ds", 0) + 1            # damaged copies this repeater did not pass on
        if flood:
            h["af"] = round(h.get("af", 0) + on_air)
        if wd_heard or wd_stopped:
            h["wh"] = h.get("wh", 0) + 1
        if wd_stopped:
            h["ws"] = h.get("ws", 0) + 1
        if stopped:
            h["fc"] = h.get("fc", 0) + 1
            self._day_bump(ts, "fc")
            h["fs"] = round(h.get("fs", 0) + ms)
            hp = h.setdefault("fhp", {})   # how far the stopped packets had come, kept so a later version can replay the limit
            hp[str(min(hops, 15))] = hp.get(str(min(hops, 15)), 0) + 1
            why = {self.rule_ids.get(f"flood:{k}"): n for k, n in (("limit", "fcl"), ("unscoped", "fcu"), ("advert", "fca"))}.get(int(m.group(1)))
            if why:   # hours counted before 6.19 only have the total
                h[why] = h.get(why, 0) + 1
            if why == "fcl":   # the busy limit alone, kept apart: a what-if about the busy level must not count other stops
                hl = h.setdefault("fhpl", {})
                hl[str(min(hops, 15))] = hl.get(str(min(hops, 15)), 0) + 1
            path = parse_path(p.get("original_path"))
            if path:   # the first repeater on the route: where the flood came into the mesh
                fh = h.setdefault("fh", {})
                if path[0] in fh or len(fh) < 60:
                    fh[path[0]] = fh.get(path[0], 0) + 1
        elif flood and sent and not local and self.fg_over(hops, ptype, route):
            h["fx"] = h.get("fx", 0) + 1   # over a limit but passed on: Monitor, or before the rule landed
        if flood and not local:
            # Learnt only once it's clear the radio wasn't flooded at the time (see fg_decide).
            self._hop_pending.append((ts, hour, hops, ptype == PAYLOAD_TYPE_ADVERT))

    def fg_can_act(self) -> bool:
        """FloodGuard holds packets back only once it has finished its first learning AND knows how far flood
        packets normally come on this repeater (or you set the lowest hop limit yourself). Until then it only
        counts, because a made-up guess can be shorter than a busy mesh's ordinary routes."""
        return bool(self.fg.get("ready")) and (self.fg_reach() is not None or "flood_hop_floor" in self.settings)

    def fg_load(self, now: float) -> tuple[float, float, int]:
        """(% of the last five minutes the radio was busy, share of that which was flood traffic, flood packets).
        Damaged copies (channel packets whose check value fails) take airtime like anything else, so they
        count towards busy, but they are nobody's flood: up to FG_DAMAGED_MAX of the airtime they are left
        out of the flood share, and any more than that counts as flood traffic."""
        while self.air and self.air[0][0] < now - 900:
            self.air.popleft()
        tot = fl = direct = dmg = 0.0
        n = nd = 0
        for ts, ms, flood, routed, damaged in self.air:
            if now - self.FG_WINDOW <= ts <= now:
                tot += ms
                if routed:
                    direct += ms   # busy counts it, but it can't dilute the share: routed packets are never held back
                elif damaged and flood:
                    dmg += ms
                    nd += 1
                if flood:
                    fl += ms
                    n += 1
        keep = min(dmg, self.FG_DAMAGED_MAX * tot)      # the part set aside
        n_eff = n - (int(round(nd * keep / dmg)) if dmg else 0)
        base = tot - direct - keep
        self._dmg_share = round(dmg / tot, 3) if tot else 0.0
        return (min(100.0, 100.0 * tot / (self.FG_WINDOW * 1000)),
                max(0.0, fl - keep) / base if base > 0 else 0.0, max(0, n_eff))

    def _fg_compact(self, now: float):
        """Route counts older than a day and a bit are folded into one entry per day (the last day stays
        hourly for fg_reach). Only calm traffic is ever stored, so the learnt values come out the same, and
        the state file written to the SD card stays small."""
        cut = now - 26 * 3600
        for store in (self.fg_hops, self.fg_adv):
            for k in [k for k in store if int(k) < cut and int(k) % 86400]:
                day = str(int(k) // 86400 * 86400)
                merged = store.setdefault(day, {})
                for h, n in store.pop(k).items():
                    merged[h] = merged.get(h, 0) + n
            for k in [k for k in store if int(k) < now - 8 * 86400]:
                del store[k]
        for store in (self.fg_hops_all, self.fg_adv_all):
            for k in [k for k in store if int(k) < now - 2 * 86400]:
                del store[k]

    def fg_reach(self) -> Optional[int]:
        """How many hops nearly all (95%) flood packets have travelled when they reach this repeater on an
        ordinary day, from the last 24 hours outside floods. None until it has heard enough to say."""
        now = time.time()
        cut = now - 86400
        quiet = 0.7 * float(self.cfg.get("flood_busy_percent") or 15)
        counts: dict[int, int] = {}
        self._fg_compact(now)
        for k, v in list(self.fg_hops.items()):
            if int(k) < now - 8 * 86400:
                del self.fg_hops[k]
            # Hours with a flood in them (or this hour, which may be starting one) don't say what's normal.
            elif int(k) >= cut - 3600 and float((self.hist.get(k) or {}).get("bz") or 0) < quiet:
                for hops, n in v.items():
                    counts[hops] = counts.get(hops, 0) + n
        total = sum(counts.values())
        q = 0.95
        self.fg["reach_all"] = False
        if total < 200:
            # Too few quiet hours: a repeater that is busy most of the time (where long routes are often normal
            # and the radio is rarely below the quiet line). Take every hour of the last day instead, and a
            # little lower in the range so that a flood's padded routes can't pull it up much.
            counts = {}
            for k, v in list(self.fg_hops_all.items()):
                if int(k) >= cut - 3600:
                    for hops, n in v.items():
                        counts[hops] = counts.get(hops, 0) + n
            total = sum(counts.values())
            if total < 200:
                return None
            q = 0.90
            self.fg["reach_all"] = True
        run = 0
        for hops in sorted(counts):
            run += counts[hops]
            if run >= q * total:
                return hops
        return max(counts)

    def fg_decide(self, now: Optional[float] = None) -> bool:
        """Start, tighten or lift the flood limit. True when openHop's rules need to change."""
        now = now or time.time()
        c, f = self.cfg, self.fg
        if not self.airtime_ms(40):
            f["busy_now"] = None
            return False
        busy, share, n = self.fg_load(now)
        f["busy_now"], f["share_now"] = round(busy, 1), round(share, 2)
        # How busy the radio got, per hour, for the Overview (measured whether FloodGuard is on or not).
        if self.air:
            h = self.hist.setdefault(str(int(now // 3600 * 3600)), {"m": 0, "c": 0, "x": 0, "g": 0, "a": 0.0, "h": {}})
            h["bz"] = max(float(h.get("bz") or 0), round(busy, 1))
        # How far flood packets normally come: learnt from packets heard at least five minutes ago, and
        # only while the radio is quiet, so a flood's padded routes never count as normal.
        calm = busy < 0.7 * float(c.get("flood_busy_percent") or 15) and not f.get("limit")
        while self._hop_pending and self._hop_pending[0][0] < now - self.FG_WINDOW:
            _, hour, hops, advert = self._hop_pending.popleft()
            for store in (self.fg_hops_all, self.fg_adv_all) if advert else (self.fg_hops_all,):
                hh = store.setdefault(hour, {})
                hh[hops] = hh.get(hops, 0) + 1
            if calm:
                for store in (self.fg_hops, self.fg_adv) if advert else (self.fg_hops,):
                    hh = store.setdefault(hour, {})
                    hh[hops] = hh.get(hops, 0) + 1
        if not c.get("floodguard"):
            if f.get("limit"):
                f["limit"] = None
                self.note("FloodGuard is off, so its flood limit was removed")
                return True
            return False
        learnt = self.fg_learn(now)   # may set this mesh's own level and limits
        level, floor = float(c["flood_busy_percent"]), int(c["flood_hop_floor"])
        flooding = busy >= level and share >= self.FG_MIN_FLOOD_SHARE and n >= self.FG_MIN_PACKETS
        # The busier the radio, the tighter: two hops less for every five points above the level.
        reach = self.fg_reach()
        start = max(floor, (reach if reach is not None else self.FG_DEFAULT_REACH) + 1)
        target = max(floor, start - 2 * int((busy - level) // 5)) if flooding else None
        changed = learnt
        can = self.fg_can_act()
        if "can_act" in f and can != f["can_act"]:   # started or stopped being able to hold packets back: rules change between log-only and drop
            changed = True
        f["can_act"] = can
        if flooding:
            f["calm_since"] = 0.0
            f["busy_since"] = f.get("busy_since") or now
            if not f.get("limit"):
                recent = [t for t in self._pulses if t > now - 1800]
                sustain = self.FG_SUSTAIN if len(recent) < 2 else self.FG_SUSTAIN // 3   # bursts that keep coming back
                if now - f["busy_since"] >= sustain:
                    # Starts just past the routes it normally hears, then tightens a step at a time.
                    f.update(limit=start, since=now, last_step=now, peak=busy, episodes=int(f.get("episodes") or 0) + 1)
                    self._urgent_sync = True
                    acting = c["mode"] == "protect" and not c.get("paused") and self.fg_can_act()
                    self.note(f"FloodGuard: the radio is {busy:.0f}% busy, {share:.0%} of it flood traffic. "
                              + (f"Flood packets that have already come {start} or more hops are not passed on until it calms down."
                                 if acting else
                                 f"Flood packets from {start} or more hops would be held back, but "
                                 + ("FloodGuard is still learning" if not f.get("ready") else
                                    "FloodGuard hasn't yet heard enough traffic to know how far packets normally come"
                                    if c["mode"] == "protect" and not c.get("paused") else "SpamGuard is in Monitor")
                                 + ", so it only counts them and passes everything on."))
                    changed = True
            elif target < f["limit"] and now - f["last_step"] >= self.FG_STEP_SECONDS:
                f.update(limit=max(target, f["limit"] - 2), last_step=now)
                self._urgent_sync = True
                acting = c["mode"] == "protect" and not c.get("paused") and self.fg_can_act()
                self.note(f"FloodGuard: still {busy:.0f}% busy, so flood packets from {f['limit']} or more hops away are now "
                          + ("held back too." if acting else "counted too (nothing is held back yet)."))
                changed = True
            if f.get("limit"):
                f["peak"] = max(float(f.get("peak") or 0), busy)
        else:
            if f.get("busy_since") and not f.get("limit") and now - f["busy_since"] < self.FG_SUSTAIN:
                self._pulses.append(now)   # a burst that ended before FloodGuard stepped in
                while len(self._pulses) > 20:
                    self._pulses.popleft()
            f["busy_since"] = 0.0
            if f.get("limit"):
                if busy < level * 0.7:
                    f["calm_since"] = f.get("calm_since") or now
                    if now - f["calm_since"] >= int(c["flood_calm_minutes"]) * 60:
                        mins = max(1, round((now - float(f.get("since") or now)) / 60))
                        self.note(f"FloodGuard: the radio is quiet again ({busy:.0f}% busy, at most {float(f.get('peak') or 0):.0f}%), "
                                  f"so the flood limit was lifted after {mins} minutes.")
                        f.update(limit=None, calm_since=0.0)
                        changed = True
                else:
                    f["calm_since"] = 0.0
        self.fg_long_watch(now)
        if changed and (not f.get("limit") or f.get("since") == now):
            self._important = True   # started or lifted: save now. A step tighter waits for the next 5-minute save.
        return changed

    FG_LONG_AFTER = 2 * 86400   # a limit on this long is worth a look
    FG_LONG_CHECK = 6 * 3600    # looked at every six hours while it lasts
    FG_LONG_STEP = 5            # the busy level it would raise by, a step at a time
    FG_LONG_SPAM = 20           # this many messages caught in a day means spam is active: it would not raise

    def fg_long_watch(self, now: float):
        """Watch only. When the flood limit has been on for more than two days, write down what a small, capped
        raise of the busy level would have done, and why not if it would not. Nothing is changed: the record
        (evidence log, FloodGuard page, diagnostics) is what a later version is tuned from."""
        f, c = self.fg, self.cfg
        w = f.get("long_watch")
        if not f.get("limit") or not c.get("floodguard"):
            if isinstance(w, dict):   # the limit is gone: keep a short summary, drop the live watch
                f["long_last"] = {"started": w.get("started"), "ended": now, "checks": w.get("checks", 0),
                                  "would_raise": w.get("would_raise", 0), "stopped": w.get("stopped", 0)}
                self.ev({"type": "floodguard_watch", "event": "ended", "on_hours": round((now - float(w.get("started") or now)) / 3600, 1),
                         "checks": w.get("checks", 0), "would_raise": w.get("would_raise", 0)})
                f.pop("long_watch", None)
            return
        since = float(f.get("since") or now)
        if now - since < self.FG_LONG_AFTER:
            return
        if not isinstance(w, dict):
            w = f["long_watch"] = {"started": since, "checks": 0, "last": 0.0, "would_raise": 0, "stopped": 0}
            self.note("FloodGuard's limit has been on for over two days. SpamGuard is only measuring what a small, capped rise would have changed, and changes nothing.")
        if now - float(w.get("last") or 0) < self.FG_LONG_CHECK:
            return
        w["last"] = now
        w["checks"] = int(w.get("checks") or 0) + 1
        day = now - 86400
        level = float(c.get("flood_busy_percent") or 15)
        caught, stopped, msgs = self._hist_sum("c", day), self._hist_sum("fc", day), self._hist_sum("m", day)
        proposed = min(float(self.BUSY_SITE_CEILING), level + self.FG_LONG_STEP)
        if proposed <= level:
            verdict = "at_ceiling"
        elif caught >= self.FG_LONG_SPAM:
            verdict = "spam_active"
        else:
            verdict = "would_raise"
            w["would_raise"] = int(w.get("would_raise") or 0) + 1
        w["stopped"] = stopped
        hours_now = hours_rise = freed = freed_other = freed_unknown = 0
        by_hops: collections.Counter = collections.Counter()
        by_hops_all: collections.Counter = collections.Counter()
        for k, v in self.hist.items():
            if int(k) >= day:
                for hp, n in (v.get("fhpl") or {}).items():
                    by_hops[str(hp)] += int(n)
                for hp, n in (v.get("fhp") or {}).items():
                    by_hops_all[str(hp)] += int(n)
            if int(k) < day or v.get("bz") is None:
                continue
            bz = float(v["bz"])
            hours_now += bz >= level
            if bz >= proposed:
                hours_rise += 1
            elif bz >= level:
                # only stops by the busy limit would have been left alone; the other limits are not about busy
                split = int(v.get("fcl") or 0) + int(v.get("fcu") or 0) + int(v.get("fca") or 0)
                freed += int(v.get("fcl") or 0)
                freed_other += int(v.get("fcu") or 0) + int(v.get("fca") or 0)
                # an hour counted before the reasons were split, or only partly split (an update mid-hour): the rest is not known
                freed_unknown += max(0, int(v.get("fc") or 0) - split)
        w["last_verdict"] = {"verdict": verdict, "level": level, "proposed": proposed if verdict == "would_raise" else None, "at": now}
        self.ev({"type": "floodguard_watch", "event": "check", "verdict": verdict, "on_hours": round((now - since) / 3600, 1),
                 "limit": f.get("limit"), "level": level, "proposed": proposed if verdict == "would_raise" else None,
                 "busy": f.get("busy_now"), "flood_share": f.get("share_now"), "peak": f.get("peak"),
                 "stopped_24h": stopped, "caught_24h": caught, "messages_24h": msgs,
                 # hour by hour over the last day: hours at or over the level now, hours still over at the proposed
                 # level, and messages FloodGuard stopped in hours the proposed level would have left alone
                 "hours_over_now": hours_now, "hours_over_proposed": hours_rise, "stopped_in_freed_hours": freed,
                 "stopped_in_freed_hours_other_limits": freed_other, "stopped_in_freed_hours_unknown": freed_unknown,
                 # numbers only, like the rest of this record: the page names the way in, the log does not
                 "top_way_in_share": (self.fg_understanding(now)["entry"] or [{}])[0].get("share"),
                 "thin_data": bool(self.fg_understanding(now)["warning"]),
                 "stopped_by_hops": dict(sorted(by_hops.items(), key=lambda kv: int(kv[0]))),
                 "stopped_by_hops_all_limits": dict(sorted(by_hops_all.items(), key=lambda kv: int(kv[0])))})

    # ---- FloodGuard learning: how busy this radio normally gets and how far packets normally come
    @staticmethod
    def _quantile(counts: dict, q: float) -> Optional[int]:
        total = sum(counts.values())
        run = 0
        for h in sorted(counts):
            run += counts[h]
            if run >= q * total:
                return h
        return max(counts) if counts else None

    def fg_learnt_values(self, now: float) -> dict:
        """What the last week of calm traffic says the automatic settings should be (only those it has
        heard enough to judge), each kept inside its safe range."""
        c = self.cfg
        cut = max(now - 7 * 86400, float(self.fg.get("learn_start") or 0))   # nothing from before a re-learn
        level = float(c.get("flood_busy_percent") or 15)
        def calm(k):
            return float((self.hist.get(k) or {}).get("bz") or 0) < 0.7 * level and not (self.hist.get(k) or {}).get("fc")
        busy = sorted(float(v["bz"]) for k, v in self.hist.items()
                      if int(k) >= cut and v.get("bz") is not None and float(v["bz"]) < level and not v.get("fc"))
        def merged(store):
            out: dict[int, int] = {}
            for k, v in store.items():
                if int(k) >= cut and calm(k):
                    for h, n in v.items():
                        out[h] = out.get(h, 0) + n
            return out
        hops, adv = merged(self.fg_hops), merged(self.fg_adv)
        # Too few quiet hours (a busy repeater): learn the route limits from every hour of the last two days.
        def every(store):
            return {h: sum(v.get(h, 0) for k, v in store.items() if int(k) >= cut)
                    for h in {h for k, v in store.items() if int(k) >= cut for h in v}}
        if sum(hops.values()) < 500:
            hops = every(self.fg_hops_all)
        if sum(adv.values()) < 50:
            adv = every(self.fg_adv_all)
        new = {}
        if len(busy) >= 48:   # two days of hours, busiest five minutes of each
            # Twice a normal busy hour, and comfortably above the busiest genuine five minutes it heard.
            new["flood_busy_percent"] = round(max(2 * busy[int(0.9 * (len(busy) - 1))], 1.25 * busy[int(0.99 * (len(busy) - 1))]))
            self.fg.pop("busy_site", None)
        else:
            # Hours below the limit were too few to judge. That is what a repeater in a busy place looks like
            # (the radio sits above the starting limit most of the time), and it would never learn a higher
            # limit if only quiet hours counted. So take every hour and use the middle one, which a flood that
            # lasts a few hours can't move. Twice a typical hour, as above.
            # Hours FloodGuard flagged as a flood are left out, and if flood hours are most of what it heard, it
            # learns nothing at all from them (a flood that long must not become "normal"). The busy limit it
            # sets this way stops at BUSY_SITE_CEILING, below the top of the usual range.
            window = [v for k, v in self.hist.items() if int(k) >= cut and v.get("bz") is not None]
            every = sorted(float(v["bz"]) for v in window if not v.get("fc"))
            flood_share = 1 - len(every) / len(window) if window else 0
            if len(every) >= 48 and flood_share <= 0.5:
                new["flood_busy_percent"] = min(self.BUSY_SITE_CEILING, round(2 * every[len(every) // 2]))
                self.fg["busy_site"] = True
            else:
                self.fg.pop("busy_site", None)
        # How much it had to go on, for FloodGuard's page: hours of radio use, flood packets and adverts measured
        self.fg["learn_sample"] = {"hours": len(busy), "busy_site": bool(self.fg.get("busy_site")),
                                   "flood_packets": int(sum(hops.values())), "adverts": int(sum(adv.values()))}
        if sum(hops.values()) >= 500:
            new["flood_max_unscoped"] = 2 * self._quantile(hops, 0.99)
        if sum(adv.values()) >= 50:
            new["flood_max_advert"] = self._quantile(adv, 0.99) + 2
        return {k: max(FG_AUTO_KEYS[k][0], min(FG_AUTO_KEYS[k][1], int(v))) for k, v in new.items()}

    BUSY_SITE_CEILING = 30   # a limit learnt on a permanently busy radio never goes above this (the usual range reaches 40)
    FG_DAILY_STEP = {"flood_busy_percent": 5, "flood_max_unscoped": 4, "flood_max_advert": 2}

    def fg_learn(self, now: float) -> bool:
        """Three days of learning first (FloodGuard only counts meanwhile), then the automatic settings
        are set from what this repeater heard, and checked again once a day, moving a little at a time.
        A setting you set yourself is never changed. True when openHop's rules need to change."""
        f, c = self.fg, self.cfg
        if not f.get("learn_start"):
            f["learn_start"] = now
            if not f.get("welcomed"):
                f["welcomed"] = 1
                self.note(f"FloodGuard is on and learning this repeater's traffic for {FG_LEARN_DAYS} days. Meanwhile it "
                          "only stops floods that have come further than it would ever allow.")
        relearn = bool(f.get("relearn"))
        if (not f.get("ready") or relearn) and now - float(f["learn_start"]) < FG_LEARN_DAYS * 86400:
            return False
        if f.get("learnt_at") and now - float(f["learnt_at"]) < 86400:
            return False
        new = self.fg_learnt_values(now)
        first = not f.get("ready") or relearn
        if first and not new and now - float(f["learn_start"]) < 7 * 86400 and not f.get("start_now"):
            return False   # heard too little to judge yet: keep learning, for up to a week
        learnt = f.setdefault("learnt", {})
        if not first:   # after the first time (or a fresh start), small daily steps only
            for k, v in list(new.items()):
                old = learnt.get(k, DEFAULT_CONFIG[k])
                step = self.FG_DAILY_STEP[k]
                new[k] = max(old - step, min(old + step, v))
        auto = {k: v for k, v in new.items() if k not in self.settings}
        changed = {k: v for k, v in auto.items() if learnt.get(k) != v}
        learnt.update(new)
        f["learnt_at"] = now
        f.pop("start_now", None)
        words = {"flood_busy_percent": lambda v: f"steps in above {v}% busy",
                 "flood_max_unscoped": lambda v: f"flood packets with no region stop after {v} hops",
                 "flood_max_advert": lambda v: f"adverts stop after {v} hops"}
        if first and relearn:
            f.pop("relearn", None)
            what = "; ".join(words[k](auto.get(k, self.cfg.get(k))) for k in FG_AUTO_KEYS if k in auto)
            self.note(f"FloodGuard has learnt this repeater's traffic again: {what or 'too little traffic to learn from, so it keeps the recommended values'}.")
        elif first:
            f["ready"] = now
            what = "; ".join(words[k](self.cfg.get(k) if k in self.settings else auto.get(k, c.get(k)))
                             + (" (yours)" if k in self.settings else "" if k in auto else " (recommended)") for k in FG_AUTO_KEYS)
            self.note(f"FloodGuard has learnt this repeater's traffic and now acts: {what}. Settings you set yourself are kept"
                      + ("." if new else ". It heard too little to learn from, so it uses the recommended values.")
                      + (" The radio here is busy most of the time, so it set its busy limit from that rather than from quiet hours." if f.get("busy_site") and "flood_busy_percent" in auto else ""))
        elif changed:
            self.note("FloodGuard adjusted to this mesh's recent traffic: " + "; ".join(words[k](v) for k, v in changed.items()) + ".")
        self.rebuild_cfg()
        self._important = True
        return True

    # ---- Interference watch ----
    JAM_SUSTAIN = 300      # the rise has to last five minutes
    JAM_CLEAR = 600        # and be gone for ten before an episode ends

    def nf_ingest(self, rows: list):
        """openHop's noise-floor samples (oldest first). On a node with several radios, only the busiest
        radio's samples are used, so two receivers on two bands aren't mixed."""
        rids = collections.Counter(r.get("radio_id") for r in rows if isinstance(r, dict))
        rid = rids.most_common(1)[0][0] if rids else None
        for r in rows:
            try:
                ts, v = float(r["timestamp"]), float(r["noise_floor_dbm"])
            except (KeyError, TypeError, ValueError):
                continue
            if r.get("radio_id") != rid or ts <= self.jam["mark"] or not -160 < v < -20:
                continue
            self.jam["mark"] = ts
            self.nf.append((ts, v))
            hour = str(int(ts // 3600 * 3600))
            raw = self._nf_hour.setdefault(hour, [])
            raw.append(v)
            h = self.hist.setdefault(hour, {"m": 0, "c": 0, "x": 0, "g": 0, "a": 0.0, "h": {}})
            h["nf"] = round(statistics.median(raw), 1)
            h["nfx"] = round(max(float(h.get("nfx", -999)), v), 1)
        cut = time.time() - 3600
        while self.nf and self.nf[0][0] < cut:
            self.nf.popleft()
        for k in [k for k in self._nf_hour if int(k) < cut - 3600]:
            del self._nf_hour[k]

    def fetch_noise(self):
        """New samples every two minutes; once at start, the last week in the background (for the baseline)."""
        now = time.time()
        if not self.cfg.get("interference_watch", True) or now - self.jam.get("fetched", 0) < 120:
            return
        self.jam["fetched"] = now
        if now - float(self.jam.get("backfilled") or 0) > 6 * 86400 and not getattr(self, "_nf_busy", False):
            self._nf_busy = True
            def work():
                try:
                    res = self._api("GET", "/api/noise_floor_history?hours=168&limit=25000", timeout=60)
                    rows = res.get("data", res) if isinstance(res, dict) else res
                    if isinstance(rows, dict):
                        rows = rows.get("history") or rows.get("data") or []
                    with self.lock:
                        self.nf_ingest(rows or [])
                        self.jam["backfilled"] = time.time()
                except Exception as e:
                    log.debug("noise floor history not available: %s", e)
                finally:
                    self._nf_busy = False
            threading.Thread(target=work, daemon=True).start()
            return
        try:
            res = self._api("GET", "/api/noise_floor_history?hours=1&limit=400", timeout=15)
            rows = res.get("data", res) if isinstance(res, dict) else res
            if isinstance(rows, dict):
                rows = rows.get("history") or rows.get("data") or []
            with self.lock:
                self.nf_ingest(rows or [])
        except Exception as e:
            log.debug("noise floor not available: %s", e)

    def nf_baseline(self, now: float) -> Optional[float]:
        """This site's normal noise level: the median of the hourly medians over the last week, leaving out
        hours with interference and the current hour. None until there are at least six hours."""
        this_hour = int(now // 3600 * 3600)
        vals = [float(v["nf"]) for k, v in self.hist.items()
                if v.get("nf") is not None and not v.get("ie") and now - 7 * 86400 <= int(k) < this_hour]
        return round(statistics.median(vals), 1) if len(vals) >= 6 else None

    def nf_now(self, now: float) -> Optional[float]:
        vals = [v for ts, v in self.nf if now - 300 <= ts <= now]
        return round(statistics.median(vals), 1) if len(vals) >= 5 else None

    @staticmethod
    def range_share(db: float) -> int:
        """Roughly how much of its normal hearing range a receiver keeps with this much extra noise."""
        return max(1, min(100, round(100 * 10 ** (-max(0.0, db) / 20))))

    def jam_decide(self, now: Optional[float] = None) -> None:
        now = now or time.time()
        j, c = self.jam, self.cfg
        if not c.get("interference_watch", True):
            return
        base, cur = self.nf_baseline(now), self.nf_now(now)
        j["baseline"], j["current"] = base, cur
        if base is None or cur is None:
            return
        rise, level = cur - base, float(c.get("interference_db") or 10)
        freq = (self.radio or {}).get("frequency")
        on = f" on {float(freq) / 1e6:.3f} MHz" if isinstance(freq, (int, float)) and freq > 1e6 else \
            (f" on {float(freq):.3f} MHz" if isinstance(freq, (int, float)) and freq else "")
        hour = str(int(now // 3600 * 3600))
        # A flood also lifts the measured noise (packets on air), but then the radio is busy with traffic it
        # can decode; a carrier drowns traffic instead. So a flood being contained doesn't count.
        flooding = bool(self.fg.get("limit")) or float(self.fg.get("busy_now") or 0) >= float(c.get("flood_busy_percent") or 15)
        if not j.get("since"):
            if rise >= level and not flooding:
                j["above_since"] = j.get("above_since") or now
                if now - j["above_since"] >= self.JAM_SUSTAIN:
                    j.update(since=j["above_since"], peak=rise, below_since=0.0)
                    self.hist.setdefault(hour, {"m": 0, "c": 0, "x": 0, "g": 0, "a": 0.0, "h": {}})["ie"] = 1
                    self.note(f"Interference: the noise{on} is {rise:.0f} dB above normal ({cur:.0f} dBm, normally "
                              f"{base:.0f} dBm), so this repeater hears about {self.range_share(rise)}% as far as usual. "
                              "Usually faulty equipment nearby, or jamming.")
                    self._important = True
            else:
                j["above_since"] = 0.0
            return
        # during an episode
        self.hist.setdefault(hour, {"m": 0, "c": 0, "x": 0, "g": 0, "a": 0.0, "h": {}})["ie"] = 1
        j["peak"] = max(float(j.get("peak") or 0), rise)
        if rise < level / 2:
            j["below_since"] = j.get("below_since") or now
            if now - j["below_since"] >= self.JAM_CLEAR:
                start, end = float(j["since"]), float(j["below_since"])
                ep = {"start": round(start), "end": round(end), "peak_db": round(float(j["peak"]), 1),
                      "baseline": base, "freq": freq}
                # packets heard during the episode against the same hours on other days
                heard = sum(v.get("pk", 0) for k, v in self.hist.items() if start - 3600 < int(k) <= end)
                hours = max(1, len([k for k in self.hist if start - 3600 < int(k) <= end]))
                usual = [v.get("pk", 0) for k, v in self.hist.items() if not v.get("ie") and v.get("pk") is not None]
                if usual:
                    ep["heard_vs_usual"] = round(100 * (heard / hours) / max(1e-9, statistics.median(usual)))
                j["episodes"] = (j.get("episodes") or [])[-49:] + [ep]
                mins = max(1, round((end - start) / 60))
                self.note(f"Interference over: the noise{on} was raised for {mins} minutes, at most {ep['peak_db']:.0f} dB "
                          f"above normal. Recorded with its times on the FloodGuard page.")
                j.update(since=None, peak=0.0, above_since=0.0, below_since=0.0)
                self._important = True
        else:
            j["below_since"] = 0.0

    def jam_status(self) -> dict:
        j = self.jam
        base, cur = j.get("baseline"), j.get("current")
        rise = round(cur - base, 1) if base is not None and cur is not None else None
        return {"enabled": bool(self.cfg.get("interference_watch", True)), "baseline": base, "current": cur, "rise": rise,
                "range": self.range_share(rise) if rise is not None else None, "level": self.cfg.get("interference_db"),
                "since": j.get("since"), "peak": round(float(j.get("peak") or 0), 1) if j.get("since") else None,
                "learning": base is None, "episodes": list(reversed(j.get("episodes") or []))[:20],
                "freq": (self.radio or {}).get("frequency")}

    def coding_rate(self) -> Optional[int]:
        """The radio's coding rate as the second number of 4/x (5 to 8), or None when openHop hasn't said."""
        try:
            cr = int((getattr(self, "radio", None) or {}).get("coding_rate"))
        except (TypeError, ValueError):
            return None
        return cr if 5 <= cr <= 8 else None

    def damaged_stats(self, now: Optional[float] = None) -> dict:
        """Damaged copies heard in the last 24 hours: channel packets we hold a key for whose check value fails."""
        now = now or time.time()
        gp = dp = ar = dr = ds = 0
        for k, v in self.hist.items():
            if now - 86400 <= int(k) <= now:
                ds += v.get("ds", 0)
                gp += v.get("gp", 0)
                dp += v.get("dp", 0)
                ar += v.get("ar", 0)
                dr += v.get("dr", 0)
        return {"packets": gp, "damaged": dp, "dropped": ds, "dropping": bool(self.cfg.get("drop_damaged")),
                "packet_share": round(100 * dp / gp, 1) if gp >= 20 else None,
                "air_share": round(100 * dr / ar, 1) if ar > 0 and gp >= 20 else None,
                "now_share": round(100 * self._dmg_share, 1)}

    def _long_watch_view(self) -> Optional[dict]:
        f = self.fg
        w, last = f.get("long_watch"), f.get("long_last")
        if isinstance(w, dict):
            lv = w.get("last_verdict") or {}
            return {"active": True, "started": w.get("started"), "checks": w.get("checks", 0), "would_raise": w.get("would_raise", 0),
                    "verdict": lv.get("verdict"), "proposed": lv.get("proposed"), "stopped": w.get("stopped", 0)}
        if isinstance(last, dict):
            return {"active": False, **{k: last.get(k) for k in ("started", "ended", "checks", "would_raise", "stopped")}}
        return None

    def fg_status(self) -> dict:
        c, f = self.cfg, self.fg
        reach = self.fg_reach()
        ls = float(f.get("learn_start") or 0)
        return {"enabled": bool(c.get("floodguard")), "radio_known": bool(self.airtime_ms(40)),
                "learning": bool(c.get("floodguard")) and (not f.get("ready") or bool(f.get("relearn"))),
                "relearning": bool(f.get("relearn")),
                "acting": bool(c.get("floodguard")) and self.fg_can_act() and c["mode"] == "protect" and not c.get("paused"),
                "waiting_reach": bool(c.get("floodguard")) and bool(f.get("ready")) and reach is None
                                 and "flood_hop_floor" not in self.settings and c["mode"] == "protect" and not c.get("paused"),
                "reach_all": bool(f.get("reach_all")) and reach is not None,
                "learn_start": ls or None, "learn_until": ls + FG_LEARN_DAYS * 86400 if ls else None,
                "learn_days": FG_LEARN_DAYS, "learnt": dict(f.get("learnt") or {}), "learnt_at": f.get("learnt_at"),
                "long_watch": self._long_watch_view(), "learn_sample": dict(f.get("learn_sample") or {}), "regions": getattr(self, "oh_regions", None),
                "stopped_24h": self._hist_sum("fc", time.time() - 86400), "stopped_7d": self._hist_sum("fc", time.time() - 7 * 86400),
                "auto": sorted(k for k in FG_AUTO_KEYS if k not in self.settings and k not in self.file_cfg),
                "busy": f.get("busy_now"), "flood_share": f.get("share_now"), "level": c.get("flood_busy_percent"),
                "limit": f.get("limit") if c.get("floodguard") else None, "since": f.get("since") if f.get("limit") else None,
                "peak": f.get("peak") if f.get("limit") else None, "episodes": int(f.get("episodes") or 0),
                "reach": reach, "floor": c.get("flood_hop_floor"), "damaged": self.damaged_stats(), "coding_rate": self.coding_rate(),
                "unscoped": int(c.get("flood_max_unscoped") or 0) if c.get("floodguard") else 0,
                "advert": int(c.get("flood_max_advert") or 0) if c.get("floodguard") else 0,
                "rules": sorted(self.fg_rule_ids()) if c.get("floodguard") and (f.get("limit") or c.get("flood_max_unscoped") or c.get("flood_max_advert")) else [],
                "source_holds": c.get("source_holds") or "off", "breakdown": self._breakdown_cached(),
                "who_loses": self.fg_who_loses() if c.get("floodguard") else None,
                "understanding": self.fg_understanding() if c.get("floodguard") else None,
                "oh_adverts": getattr(self, "oh_adverts", None)}

    MIX_FAMILIES = (("repeats", "Repeated messages", ("repeat", "slowrepeat", "replay", "dedupe")),
                    ("campaigns", "Campaigns and links", ("campaign", "links", "sense")),
                    ("names", "Names and look-alikes", ("imposter", "spoof")),
                    ("routes", "Routes and repeaters", ("hop", "rotation")),
                    ("bots", "Bots and junk", ("pubbot", "junk")))

    def block_mix(self, now: Optional[float] = None) -> dict:
        """How many messages each kind of rule stopped in the last 7 days, grouped by rule family. Counts only: it
        says nothing about how often a rule was right. Worked out from the evidence log and not guessed: with no
        log, or nothing heard, it says it was not measured."""
        now = now or time.time()
        c = getattr(self, "_mix_cache", None)
        if c and now - c[0] < 60:
            return c[1]
        out: dict = {"measured": False, "total": 0, "families": []}
        if self.evidence is not None:
            try:
                raw, _src = self._q_rows(7)
            except Exception:
                raw = []
            heard = [m for m in raw if m.get("text") and not m.get("own")]
            if heard:
                fam_of = {src: (key, lab) for key, lab, srcs in self.MIX_FAMILIES for src in srcs}
                tally: dict = {}
                for m in heard:
                    if not m.get("caught_by"):
                        continue
                    src = str(m.get("caught_source") or "other")
                    key, lab = fam_of.get(src, ("other", "Other rules"))
                    f = tally.setdefault(key, {"key": key, "label": lab, "n": 0, "rules": collections.Counter()})
                    f["n"] += 1
                    f["rules"][src] += 1
                total = sum(f["n"] for f in tally.values())
                fams = sorted(tally.values(), key=lambda f: -f["n"])
                for f in fams:
                    f["share"] = round(100 * f["n"] / total) if total else 0
                    f["rules"] = [{"rule": k, "n": n} for k, n in f["rules"].most_common(4)]
                out = {"measured": True, "total": total, "heard": len(heard), "families": fams}
        self._mix_cache = (now, out)
        return out

    def fg_understanding(self, now: Optional[float] = None) -> dict:
        """What FloodGuard can say about congestion right now, for reading and the evidence log only: which way in
        most of the last hour's airtime came, one plain line, and a warning when the figures are too thin to trust.
        Nothing here changes any limit."""
        now = now or time.time()
        bd = self._breakdown_cached()
        f = self.fg
        busy = f.get("busy_now")
        level = float(self.cfg.get("flood_busy_percent") or 15)
        entry = [{"hop": e["hop"], "share": e["share"], "main": e["main"]} for e in (bd.get("entry") or [])[:3]]
        warn = None
        if not bd.get("packets") or bd.get("packets", 0) < 50:
            warn = "Too few packets heard in the last hour to say where the airtime goes."
        elif not self.airtime_ms(40):
            warn = "The radio settings are not known, so airtime is not worked out."
        elif sum(e["share"] for e in entry) == 0:
            warn = "Airtime by way in is not recorded yet."
        if busy is None:
            line = "Not enough yet to say how busy the radio is."
        elif float(busy) < level:
            line = f"The radio is not congested ({busy}% busy, the limit steps in above {level:g}%)."
        elif entry:
            top = entry[0]
            line = (f"The radio is {busy}% busy. Most airtime in the last hour, {top['share']}%, came in through "
                    f"{top['hop']}, mostly {top['main']}.")
        else:
            line = f"The radio is {busy}% busy, and the way in is not known."
        return {"line": line, "entry": entry, "warning": warn, "busy": busy, "packets": bd.get("packets", 0)}

    def fg_who_loses(self, now: Optional[float] = None) -> dict:
        """Who lost messages to FloodGuard in the last 7 days: names whose messages openHop did not pass on because
        of its hop limit while the radio was busy. Worked out from the evidence log, at most once a minute. Spam
        is left out: this is for spotting real people being cut off, and for nothing else."""
        now = now or time.time()
        c = getattr(self, "_wl_cache", None)
        if c and now - c[0] < 60:
            return c[1]
        try:
            raw, _src = self._q_rows(7)
        except Exception:
            raw = []
        who: dict = {}
        total = 0
        for m in raw:
            if m.get("own") or not m.get("text") or m.get("caught_by"):
                continue
            if not (m.get("openhop_policy_dropped") and m.get("openhop_forwarded") is False and m.get("openhop_dropped_by") == "floodguard"):
                continue
            if m.get("random") or m.get("obfuscated") or (m.get("campaign_senders") or 0) >= 2:
                continue
            total += 1
            w = who.setdefault(str(m.get("sender") or "?"), {"name": str(m.get("sender") or "?"), "n": 0, "d1": 0, "last": 0.0, "hop": ""})
            w["n"] += 1
            w["d1"] += (m.get("ts") or 0) >= now - 86400
            if (m.get("ts") or 0) >= w["last"]:
                w["last"] = float(m.get("ts") or 0)
                w["hop"] = str((m.get("path") or [""])[0])
        out = {"total": total, "names": len(who), "rows": sorted(who.values(), key=lambda w: (-w["n"], -w["last"]))[:8]}
        self._wl_cache = (now, out)
        return out

    def _breakdown_cached(self) -> dict:
        """The breakdown, worked out at most every 30 seconds: the page asks for status every few seconds."""
        now = time.time()
        bc = getattr(self, "_bd_cache", None)
        if not bc or now - bc[0] > 30:
            bc = self._bd_cache = (now, self.fg_breakdown(now))
        return bc[1]

    def _held_day(self, e: Event) -> Optional[list]:
        """[messages, copies held] for this name on the day of this message, or None for our own messages."""
        if not e.sender or e.sender == "?" or e.local:
            return None
        day = str(int(time.mktime(time.localtime(e.ts)[:3] + (0, 0, 0, 0, 0, -1))))
        d = self.held_names.get(e.sender)
        if d is None:
            if len(self.held_names) >= 3000:   # forget the names heard longest ago
                old = min(self.held_names, key=lambda n: max(self.held_names[n]))
                del self.held_names[old]
            d = self.held_names[e.sender] = {}
        if day not in d:
            for k in [k for k in d if float(k) < e.ts - 8 * 86400]:
                del d[k]
        return d.setdefault(day, [0, 0])

    SENDER_PATHS_MAX = 300      # names whose routes are remembered for the map
    SENDER_PATH_HOPS = 4        # how much of each route: enough to place where it entered the mesh
    SENDER_MIN_HELD = 2         # copies held over 7 days before a name's routes are remembered

    def repeat_spammer(self, name: str, now: Optional[float] = None) -> bool:
        """A name with at least two copies held in the last 7 days, or one that carried on another name's
        repeat count (or was carried on from). Only used to place them on the map, never to block anything."""
        if not name or name == "?":
            return False
        now = time.time() if now is None else now
        if name in self.name_links or any(name in v.get("after", []) for v in self.name_links.values()):
            return True
        d = self.held_names.get(name) or {}
        return sum(v[1] for k, v in d.items() if float(k) >= now - 7 * 86400) >= self.SENDER_MIN_HELD

    def _note_sender_path(self, e: Event):
        if not e.path or e.local or not self.repeat_spammer(e.sender, e.ts):
            return
        day = str(int(time.mktime(time.localtime(e.ts)[:3] + (0, 0, 0, 0, 0, -1))))
        d = self.sender_paths.pop(e.sender, None) or {}
        self.sender_paths[e.sender] = d        # most recently heard last
        k = ">".join(e.path[:self.SENDER_PATH_HOPS])
        if k not in d and len(d) >= 40:
            return
        days = d.setdefault(k, {})
        days[day] = days.get(day, 0) + 1
        for pk in list(d):
            for dk in [dk for dk in d[pk] if float(dk) < e.ts - 8 * 86400]:
                del d[pk][dk]
            if not d[pk]:
                del d[pk]
        while len(self.sender_paths) > self.SENDER_PATHS_MAX:
            self.sender_paths.pop(next(iter(self.sender_paths)))

    def most_held(self, now: float) -> list:
        """The names with the most copies held over the last 7 days, with how much they send, and any
        names that carried on another's repeat count, so one person behind several names shows as one."""
        cut = time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1)) - 6 * 86400
        rows = []
        linked = {a for v in self.name_links.values() for a in v.get("after", [])}
        for name, d in self.held_names.items():
            days = {k: v for k, v in d.items() if float(k) >= cut}
            held = sum(v[1] for v in days.values())
            if not held and name not in self.name_links and name not in linked:
                continue
            active = sum(1 for v in days.values() if v[0])
            today = d.get(str(int(time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1)))), [0, 0])
            rows.append({"name": name, "held": held, "messages": sum(v[0] for v in days.values()),
                         "days": active, "per_day": round(sum(v[0] for v in days.values()) / max(1, active)),
                         "today": today[1]})
        # group linked names: a name that carried on from others takes their rows
        by = {r["name"]: r for r in rows}
        for name, link in self.name_links.items():
            if link.get("ts", 0) < now - 7 * 86400:
                continue
            head = by.get(name)
            for a in link.get("after", []):
                r = by.pop(a, None) if a != name else None
                if r is None:
                    continue
                if head is None:
                    head = by[name] = {"name": name, "held": 0, "messages": 0, "days": 0, "per_day": 0, "today": 0}
                for f in ("held", "messages", "today"):
                    head[f] += r[f]
                head["days"] = max(head["days"], r["days"])
                head.setdefault("also", []).append(a)
                head["also"].extend(r.get("also", []))
            if head is not None and head.get("also"):
                head["per_day"] = round(head["messages"] / max(1, head["days"]))
        return sorted((r for r in by.values() if r["held"]), key=lambda r: (-r["held"], -r["today"]))[:8]

    def _people_block(self, b: Optional[dict]) -> bool:
        """A block of a kind that can catch genuine people (repeater, route, link, lockdown), so what it
        catches without looking like spam is counted as held, not stopped. A block you added yourself is
        your own decision about what is spam, so what it catches counts as stopped."""
        return bool(b) and b["kind"] in PEOPLE_KINDS and b.get("source") != "manual"

    def _count(self, e: Event):
        # The same counts again per channel, so the Overview graphs can show one channel at a time.
        hour = str(int(e.ts // 3600 * 3600))
        f = ("m", "c", "x", "g")
        b0 = self.hist.get(hour) or {}
        before = [b0.get(k, 0) for k in f]
        self._count_all(e)
        h = self.hist.get(hour)
        if not h or not e.channel:
            return
        d = [h.get(k, 0) - n for k, n in zip(f, before)]
        if not any(d):
            return
        chs = h.setdefault("ch", {})
        if e.channel not in chs and len(chs) >= 20:
            return
        c = chs.setdefault(e.channel, {})
        for k, n in zip(f, d):
            if n:
                c[k] = c.get(k, 0) + n

    def _count_all(self, e: Event):
        if e.ts <= self.hist_mark:
            return  # already counted before a restart
        self.hist_mark = e.ts
        hour = str(int(e.ts // 3600 * 3600))
        h = self.hist.setdefault(hour, {"m": 0, "c": 0, "x": 0, "g": 0, "a": 0.0, "h": {}})
        h["m"] += 1
        hn = self._held_day(e)
        if hn is not None:
            hn[0] += 1
        if e.matched and hn is not None and e.path:
            # count this copy as held first, so the copy that makes a name a repeat spammer is placed too
            hn[1] += 1
            self._note_sender_path(e)
            hn[1] -= 1
        else:
            self._note_sender_path(e)
        b = self.blocks.get(e.matched) if e.matched else None
        cc = self.clusters.get(e.campaign) if e.campaign is not None else None
        spammy = e.random or e.obfuscated or bool(cc and cc.get("strong"))
        v = self.verdict.get(e.packet) if e.packet else None
        protecting = self.cfg["mode"] == "protect" and not self.cfg.get("paused")
        if v is not None and protecting and e.matched and v[0] and self.rule_action(b or {}) == "drop":
            # SpamGuard had a block for it, but openHop passed a copy on anyway
            e.leaked = True
            if self._people_block(b) and not spammy:
                return  # a genuine-looking message that wasn't actually held
            h["x"] += 1
            if b and b.get("created", e.ts) + 15 < e.ts:  # the block was already in openHop: a real leak
                h["l"] = h.get("l", 0) + 1
            hop = e.first_hop
            h["h"][hop] = h["h"].get(hop, 0) + 1
            self._note_route(h, e)  # spam that got through still entered the mesh somewhere: show it on the map
            return
        if e.matched:
            if self._people_block(b) and not spammy:
                h["g"] += 1
                return
            h["c"] += 1
            self._day_bump(e.ts, "c")
            self._day_bump(e.ts, self._day_kind(b))
            if hn is not None:
                hn[1] += 1
            if self.cfg["mode"] == "protect" and not self.cfg.get("paused"):
                h["a"] = round(h["a"] + self.airtime_ms(e.length), 1)
        elif spammy and not self.is_known(e.sender):
            h["x"] += 1  # a known name with an odd-looking handle isn't spam
        else:
            return
        hop = e.first_hop
        h["h"][hop] = h["h"].get(hop, 0) + 1
        self._note_route(h, e)
        if len(self.hist) > 200:
            for k in sorted(self.hist)[:-192]:
                del self.hist[k]

    @staticmethod
    def windows(now: float) -> tuple:
        """Where the Overview's "24 h" and "7 days" figures start, so they equal the sums of the graphs beside them:
        the 24 hourly columns, and the 7 calendar days (today and the six before)."""
        this_hour = int(now // 3600 * 3600)
        day0 = time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1)) - 6 * 86400
        return this_hour - 23 * 3600, day0

    def _note_route(self, h: dict, e: Event):
        """Whole routes, so the map can work out where the spam really entered the mesh."""
        if not e.path:
            return
        ps = h.setdefault("p", {})
        k = ">".join(e.path)
        if k in ps or len(ps) < 100:
            ps[k] = ps.get(k, 0) + 1
            # who sent it, as a short code (never the name), so the map can count senders as well
            who = hashlib.sha1(e.sender.encode(), usedforsecurity=False).hexdigest()[:6]
            ss = h.setdefault("s", {}).setdefault(k, [])
            if who not in ss and len(ss) < 20:
                ss.append(who)

    DAILY_KEEP = 75

    @staticmethod
    def _day_key(ts: float) -> str:
        return time.strftime("%Y-%m-%d", time.localtime(ts))

    def _day_bump(self, ts: float, key: str, n: int = 1) -> None:
        d = self.daily.setdefault(self._day_key(ts), {})
        d[key] = d.get(key, 0) + n
        if len(self.daily) > self.DAILY_KEEP + 10:
            for k in sorted(self.daily)[:-self.DAILY_KEEP]:
                del self.daily[k]

    def _day_kind(self, b: Optional[dict]) -> str:
        """Broad kind of a block for the summary: kc = text, name and link campaigns, kr = routes and repeaters,
        anything else is counted in the total only."""
        if not b:
            return "ko"
        if b.get("kind") in ("hop", "route", "stem", "suffix", "ptype") or b.get("source") in ("hop", "rotation", "type-auto", "source-auto"):
            return "kr"
        if b.get("kind") in ("text", "words", "repeat", "burst", "imposter", "links"):
            return "kc"
        return "ko"

    def _day_seed(self) -> None:
        """Days that the hourly history still holds but the daily counts don't (the first run after an update): totals only."""
        have = set(self.daily)
        add: dict[str, dict] = {}
        for k, v in self.hist.items():
            try:
                day = self._day_key(int(k))
            except (ValueError, OverflowError, OSError):
                continue
            if day in have:
                continue
            d = add.setdefault(day, {"seeded": 1})
            d["c"] = d.get("c", 0) + int(v.get("c") or 0)
            d["fc"] = d.get("fc", 0) + int(v.get("fc") or 0)
        self.daily.update(add)

    def held_summary(self, now: Optional[float] = None) -> dict:
        """Counts for the last 7 days, this calendar month and the one before: held, released by you, share released,
        blocks that ran out, and a broad split. Counts only, never a name or a message. Held by a block or a
        FloodGuard rule; 'released' is a held message whose sender you let in."""
        now = time.time() if now is None else now
        lt = time.localtime(now)
        this_m = time.strftime("%Y-%m", lt)
        py, pm = (lt.tm_year, lt.tm_mon - 1) if lt.tm_mon > 1 else (lt.tm_year - 1, 12)
        prev_m = f"{py:04d}-{pm:02d}"
        week = {self._day_key(now - i * 86400) for i in range(7)}

        def total(days):
            t = {"held": 0, "released": 0, "expired": 0, "campaigns": 0, "flood": 0, "routes": 0, "days": 0, "seeded_days": 0}
            for k, d in self.daily.items():
                if k not in days:
                    continue
                t["days"] += 1
                t["seeded_days"] += 1 if d.get("seeded") else 0
                t["held"] += d.get("c", 0) + d.get("fc", 0)
                t["flood"] += d.get("fc", 0)
                t["campaigns"] += d.get("kc", 0)
                t["routes"] += d.get("kr", 0)
                t["released"] += d.get("rl", 0)
                t["expired"] += d.get("bx", 0)
            t["other"] = max(0, t["held"] - t["flood"] - t["campaigns"] - t["routes"])
            t["share_released"] = round(100 * t["released"] / t["held"], 1) if t["held"] else None
            return t
        keys = list(self.daily)
        return {"week": total(week), "month": total({k for k in keys if k.startswith(this_m)}),
                "prev": total({k for k in keys if k.startswith(prev_m)}),
                "labels": {"month": time.strftime("%B %Y", lt), "prev": time.strftime("%B %Y", time.struct_time((py, pm, 1, 0, 0, 0, 0, 1, -1)))},
                "since": min(keys) if keys else None}

    def metrics(self) -> dict:
        now = time.time()
        # Everything is kept, but after "Start again from scratch" the page counts from the reset hour on.
        shown_from = int(getattr(self, "reset_at", 0) // 3600 * 3600)
        hist = {k: v for k, v in self.hist.items() if int(k) >= shown_from} if shown_from else self.hist
        cut24, cut7 = self.windows(now)
        def tot(cut):
            t = {"m": 0, "c": 0, "x": 0, "g": 0, "a": 0.0, "l": 0, "fc": 0, "fx": 0, "fs": 0.0, "wh": 0, "ws": 0,
                 "fcl": 0, "fcu": 0, "fca": 0, "ds": 0}
            for k, v in hist.items():
                if int(k) >= cut:
                    for f in t:
                        t[f] += v.get(f, 0)
            spam = t["c"] + t["x"]
            t["spam"] = spam
            t["stop_rate"] = round(100 * t["c"] / spam) if spam else None
            t["spam_share"] = round(100 * spam / t["m"]) if t["m"] else None
            return t
        this_hour = int(now // 3600 * 3600)
        hourly = []
        for i in range(23, -1, -1):
            v = hist.get(str(this_hour - i * 3600), {})
            hourly.append({"t": this_hour - i * 3600, "c": v.get("c", 0), "x": v.get("x", 0), "m": v.get("m", 0),
                           "fc": v.get("fc", 0), "fx": v.get("fx", 0), "bz": v.get("bz"),
                           "fcl": v.get("fcl", 0), "fcu": v.get("fcu", 0), "fca": v.get("fca", 0),
                           "ds": v.get("ds", 0), "ws": v.get("ws", 0),
                           "nf": v.get("nf"), "nfx": v.get("nfx"), "ie": bool(v.get("ie")),
                           "af": round(100 * v.get("af", 0) / v["ar"]) if v.get("ar") else None})
        daily = []
        for i in range(6, -1, -1):
            day0 = time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1)) - i * 86400
            c = x = m = fc = fx = ar = sa = fs = 0
            bz = None
            for k, v in hist.items():
                if day0 <= int(k) < day0 + 86400:
                    c += v.get("c", 0)
                    x += v.get("x", 0)
                    m += v.get("m", 0)
                    fc += v.get("fc", 0)
                    fx += v.get("fx", 0)
                    ar += v.get("ar", 0)
                    sa += v.get("a", 0)
                    fs += v.get("fs", 0)
                    if v.get("bz") is not None:
                        bz = max(bz or 0, v["bz"])
            daily.append({"t": day0, "c": c, "x": x, "m": m, "fc": fc, "fx": fx, "bz": bz,
                          "ar": round(ar), "sa": round(sa), "fs": round(fs)})
        by_hour = [0] * 24  # spam by hour of day, last 7 days
        sources: dict[str, dict] = {}
        fsrc: dict[str, dict] = {}   # where FloodGuard's stopped flood packets came into the mesh
        for k, v in hist.items():
            t = int(k)
            if t < cut7:
                continue
            for hop, n in (v.get("fh") or {}).items():
                s7 = fsrc.setdefault(hop, {"hop": hop, "d7": 0, "d1": 0, "last": 0})
                s7["d7"] += n
                if t >= cut24:
                    s7["d1"] += n
                s7["last"] = max(s7["last"], t)
        flood_sources = sorted(fsrc.values(), key=lambda s: (-s["d7"], -s["d1"]))[:10]
        for s7 in flood_sources:
            s7["candidates"] = self.repeaters_for(s7["hop"])
        for k, v in hist.items():
            t = int(k)
            if t < cut7:
                continue
            by_hour[time.localtime(t).tm_hour] += v.get("c", 0) + v.get("x", 0)
            for hop, n in (v.get("h") or {}).items():
                s7 = sources.setdefault(hop, {"hop": hop, "d7": 0, "d1": 0, "last": 0})
                s7["d7"] += n
                if t >= cut24:
                    s7["d1"] += n
                s7["last"] = max(s7["last"], t)
        # Per channel, for the Overview's channel picker. Only hours counted since v5.16 carry a split.
        ch_since = min((int(k) for k, v in hist.items() if "ch" in v), default=None)
        names = set((self.cfg.get("channels") or {}).keys())
        for k, v in hist.items():
            if int(k) >= cut7:
                names |= set((v.get("ch") or {}).keys())
        per_ch = {}
        for name in sorted(names, key=lambda n: (n != "Public", n.lower())):
            def one(v, name=name):
                return (v.get("ch") or {}).get(name) or {}
            hr = []
            for r in hourly:
                c = one(hist.get(str(r["t"]), {}))
                hr.append({"t": r["t"], "c": c.get("c", 0), "x": c.get("x", 0), "m": c.get("m", 0)})
            dy = []
            for r in daily:
                c = x = m = 0
                for k, v in hist.items():
                    if r["t"] <= int(k) < r["t"] + 86400:
                        o = one(v)
                        c += o.get("c", 0)
                        x += o.get("x", 0)
                        m += o.get("m", 0)
                dy.append({"t": r["t"], "c": c, "x": x, "m": m})
            bh = [0] * 24
            t24 = {"m": 0, "c": 0, "x": 0}
            for k, v in hist.items():
                t = int(k)
                o = one(v)
                if t >= cut7:
                    bh[time.localtime(t).tm_hour] += o.get("c", 0) + o.get("x", 0)
                if t >= cut24:
                    for f in t24:
                        t24[f] += o.get(f, 0)
            per_ch[name] = {"hourly": hr, "daily": dy, "by_hour": bh, "d1": t24}
        hidden = getattr(self, "hidden_sources", {}) or {}
        top = sorted((s7 for s7 in sources.values() if s7["last"] > hidden.get(s7["hop"], 0)),
                     key=lambda s: (-s["d7"], -s["d1"]))[:15]
        # Worked out on the background map thread (map_refresh); never computed here, under the lock.
        ent = (getattr(self, "_geo", None) or {}).get("ent") or {"entries": [], "unplaced": {"d1": 0, "d7": 0},
                                                                  "likely": {}, "working": True}
        entries = [e for e in ent["entries"]
                   if not any((e.get("last") or 0) <= hidden.get(c, 0) for c in e["codes"] + [e["code"]])]
        for e in entries:
            e["blocked"] = any(f"hop:{c}" in self.blocks for c in e["codes"] + [e["code"]])
        for s7 in top:
            s7["blocked"] = f"hop:{s7['hop']}" in self.blocks
            s7["allowed"] = self.hop_allowed(s7["hop"]) if s7["hop"] != "DIRECT" else False
            s7["candidates"] = self.repeaters_for(s7["hop"])
            s7["likely"] = ent["likely"].get(s7["hop"])
        return {"d1": tot(cut24), "d7": tot(cut7), "hourly": hourly, "daily": daily, "by_hour": by_hour,
                "sources": top, "flood_sources": flood_sources, "most_held": self.most_held(now),
                "entries": entries, "unplaced": ent["unplaced"],
                "senders": ent.get("senders") or [], "senders_unplaced": ent.get("senders_unplaced") or 0,
                "copies": ent.get("copies") or [], "advertised": ent.get("advertised") or [],
                "learned": ent.get("learned", 0), "advert_routes": ent.get("advert_routes", 0),
                "map_working": bool(ent.get("working")),
                "rulecheck_fix": self.openhop_rulecheck_fix(),
                "rulecheck_where": "container" if openhop_in_container() else install_kind(),
                "map_directory": bool(self.cfg.get("map_directory")), "public_repeaters": len(self.public_reps["list"]),
                "public_error": self.public_reps.get("error"),
                "me": self.me, "radio_known": bool(self.airtime_ms(40)),
                "since": min((int(k) for k in hist), default=None),
                "channels": per_ch, "channels_since": ch_since, "floodguard": self.fg_status(),
                "interference": self.jam_status(),
                "wardrive": {"enabled": bool(self.cfg.get("wardrive_block")), "channels": sorted(self.wardrive_channels()),
                             "checked_text": sorted(self.wardrive_collisions()),
                             "rules": sorted(self.wardrive_rule_ids()) if self.cfg.get("wardrive_block") else []}}

    LINK_KM = 130        # longest plausible single LoRa link between repeaters
    UNKNOWN_COST = 60    # cost of leaving a hop unplaced (no repeater with that code nearby)
    NEAR_KM = 30         # a repeater this close to a known one could be its neighbour by that code

    @staticmethod
    def parse_advert(payload: bytes) -> Optional[dict]:
        """MeshCore advert: public key (32), time (4), signature (64), then flags, and the location
        (two signed 32-bit millionths of a degree) when flag 0x10 is set, then the name."""
        if len(payload) < 101:
            return None
        key = payload[:32].hex().upper()
        flags = payload[100]
        node_type = flags & 0x0F
        lat = lon = None
        i = 101
        if flags & 0x10:
            if len(payload) < i + 8:
                return None
            lat, lon = struct.unpack_from("<ii", payload, i)
            lat, lon = lat / 1e6, lon / 1e6
            i += 8
        if flags & 0x20:
            i += 2
        if flags & 0x40:
            i += 2
        name = payload[i:].split(b"\0")[0].decode("utf-8", "replace")[:40] if flags & 0x80 else ""
        return {"key": key, "type": node_type, "lat": lat, "lon": lon, "name": name,
                "time": struct.unpack_from("<I", payload, 32)[0]}

    DEV_NAMES_MAX = 8          # names kept per device
    DEV_DAYS = 30              # how long a device's names are remembered after it was last heard

    def note_device_name(self, payload: bytes, adv: dict, ts: float):
        """A companion's advert names the device by its key. Only an advert correctly signed by that key counts,
        so nobody can add a name to someone else's device. A name change keeps the device's history."""
        key = adv.get("key") or ""
        name = str(adv.get("name") or "").strip()[:40]
        if not re.fullmatch(r"[0-9A-F]{64}", key) or not name:
            return
        names = self.dev_names.get(key)
        cur = next((x for x in names or () if x[0] == name), None)
        if cur is not None and cur is names[-1] and ts - cur[2] < 1800:
            cur[2] = max(cur[2], ts)     # the same name again soon: no need to check the signature again
            return
        if verify_signed(payload[:32], payload[36:100], payload[:36] + payload[100:]) != "ok":
            return
        if names is None:
            names = self.dev_names[key] = []
        else:
            self.dev_names.move_to_end(key)
        if cur is not None:
            cur[2] = max(cur[2], ts)
            names.remove(cur)
            names.append(cur)
        else:
            if names and names[-1][0] != name:
                self.stats["renames"] = self.stats.get("renames", 0) + 1
            names.append([name, ts, ts])
            del names[:-self.DEV_NAMES_MAX]
        while len(self.dev_names) > 4000:
            self.dev_names.popitem(last=False)

    def device_names(self, name: str, now: Optional[float] = None) -> dict:
        """For one name: the other names its devices have used lately, and how many devices use it."""
        now = now or time.time()
        cut = now - self.DEV_DAYS * 86400
        keys = [k for k, v in self.dev_names.items() if any(x[0] == name and x[2] >= cut for x in v)]
        also: dict[str, float] = {}
        for k in keys:
            for n, _first, last in self.dev_names[k]:
                if n != name and last >= cut:
                    also[n] = max(also.get(n, 0), last)
        return {"also": sorted(also, key=lambda n: -also[n])[:6], "devices": len(keys)}

    def learn_advert(self, p: dict):
        """Remember the route a fixed node's advert (repeater or room server, with a location) took."""
        try:
            adv = self.parse_advert(bytes.fromhex(p.get("payload") or ""))
        except ValueError:
            return
        if adv and adv["type"] == 1 and adv["name"]:
            self.note_device_name(bytes.fromhex(p.get("payload") or ""), adv, float(p.get("timestamp") or time.time()))
        try:
            pts = float(p.get("timestamp") or time.time())
        except (TypeError, ValueError):
            pts = time.time()
        fresh = pts > self._adv_prev_mark   # not already written by the last run
        if adv and adv["type"] == 1 and adv["name"] and self.cfg.get("spoof_watch") and fresh:
            # A companion's advert (signed by its own key in standard MeshCore): where it was heard from, for the
            # copied-name check to learn from later. At most once every 30 minutes per companion.
            t = time.time()
            if self._adv_logged.get(adv["key"], 0) < t - 1800:
                self._adv_logged[adv["key"]] = t
                while len(self._adv_logged) > 3000:
                    self._adv_logged.pop(next(iter(self._adv_logged)))
                path = parse_path(p.get("original_path"))
                self.ev({"type": "advert", "ts": round(float(p.get("timestamp") or t), 2), "name": adv["name"],
                         "key": adv["key"][:8], "adv_time": adv.get("time"), "path": path, "hops": len(path)})
                self.adv_ev_mark = max(self.adv_ev_mark, pts)
        if adv and adv["type"] in (2, 3) and re.fullmatch(r"[0-9A-F]{64}", adv["key"] or "") and adv["lat"] is not None \
                and self.evidence is not None and (adv["lat"] or adv["lon"]) and abs(adv["lat"]) <= 90 and abs(adv["lon"]) <= 180 \
                and fresh:
            # A repeater's (or room server's) advert, with the location it gives out publicly and the route it took,
            # so a replay of the evidence log can work out the map as the repeater did. Once a day per route.
            path = parse_path(p.get("original_path"))
            lk = adv["key"][:12] + "|" + ">".join(path)
            t = time.time()
            if self._adv_logged.get(lk, 0) < t - 86400:
                self._adv_logged[lk] = t
                while len(self._adv_logged) > 3000:
                    self._adv_logged.pop(next(iter(self._adv_logged)))
                self.ev({"type": "advert", "node": "repeater" if adv["type"] == 2 else "room",
                         "ts": round(float(p.get("timestamp") or t), 2), "name": adv["name"], "key": adv["key"][:12],
                         "lat": round(adv["lat"], 3), "lon": round(adv["lon"], 3), "path": path, "hops": len(path)})
                self.adv_ev_mark = max(self.adv_ev_mark, pts)
        if adv and adv["type"] in (2, 3) and re.fullmatch(r"[0-9A-F]{64}", adv["key"] or ""):
            try:
                ts = float(p.get("timestamp") or time.time())
            except (TypeError, ValueError):
                ts = time.time()
            self.node_ids[adv["key"]] = max(self.node_ids.pop(adv["key"], 0.0), ts)
            self.node_first.setdefault(adv["key"], ts)
            while len(self.node_first) > 5000:
                self.node_first.pop(next(iter(self.node_first)))
            while len(self.node_ids) > 5000:
                self.node_ids.popitem(last=False)
        if not adv or adv["type"] not in (2, 3) or adv["lat"] is None:
            return
        if not (adv["lat"] or adv["lon"]) or abs(adv["lat"]) > 90 or abs(adv["lon"]) > 180:
            return
        path = parse_path(p.get("original_path"))
        rk = adv["key"] + "|" + ">".join(path)
        seen = str(p.get("packet_hash") or p.get("id")) + "|" + rk
        if seen in self._adv_seen:
            return
        self._adv_seen[seen] = None
        while len(self._adv_seen) > 20000:
            self._adv_seen.popitem(last=False)
        ts = float(p.get("timestamp") or time.time())
        v = self.adv_routes.get(rk)
        if v:
            v[0] += 1
            v[1] = max(v[1], ts)
            v[2], v[3], v[4] = adv["lat"], adv["lon"], adv["name"]
        else:
            self.adv_routes[rk] = [1, ts, adv["lat"], adv["lon"], adv["name"]]
            self._adv_stamp += 1
            if len(self.adv_routes) > 15000:
                for k, _ in sorted(self.adv_routes.items(), key=lambda kv: kv[1][1])[:2000]:
                    del self.adv_routes[k]

    def _rep_index(self) -> dict:
        idx = getattr(self, "_rep_idx", None)
        stamp = (self.repeaters["ts"], self.public_reps["ts"] if self.cfg.get("map_directory") else 0)
        if idx is None or idx[0] != stamp:
            located = [r for r in self.repeaters["list"] if r.get("lat") is not None and r.get("lon") is not None]
            if self.cfg.get("map_directory"):
                have = {r["key"] for r in self.repeaters["list"]}
                located += [r for r in self.public_reps["list"] if r["key"] not in have]
            by: dict[str, list] = {}
            for r in located:
                for n in (2, 4, 6):
                    by.setdefault(r["key"][:n], []).append(r)
            for v in by.values():
                v.sort(key=lambda r: -r["seen"])
            idx = (stamp, located, {}, by)
            self._rep_idx = idx
        return idx

    def _cands(self, code: str) -> list:
        return self._rep_index()[3].get(code, [])

    @staticmethod
    def _km(a, b) -> float:
        la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
        h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
        return 6371 * 2 * math.asin(min(1.0, math.sqrt(h)))

    def _fit_chain(self, path: list, fixed: Optional[dict] = None, anchor: Optional[tuple] = None):
        """Place each route code at a repeater so that every hop is within radio range of the next,
        walking back from this repeater. 'fixed' hops are already known; 'anchor' is where the
        message started (known for adverts), which stops the chain being squeezed towards us.
        Returns (cost, [(index, repeater), ...])."""
        me = (float(self.me["lat"]), float(self.me["lon"]))
        fixed = fixed or {}
        n = len(path)
        states = {("me", 0): (0.0, me, [])}
        for i in range(n - 1, -1, -1):
            if i in fixed:
                cs = [fixed[i]]
            else:
                cs = self._cands(path[i])[:40]
                if anchor:
                    cs = [r for r in cs if self._km(anchor, (r["lat"], r["lon"])) <= self.LINK_KM * (i + 1)
                          and self._km(me, (r["lat"], r["lon"])) <= self.LINK_KM * (n - i)]
            skip = self.UNKNOWN_COST * (3 if i in fixed else 1)
            nxt = {}
            for (sid, gap), (cost, pos, placed) in states.items():
                k2, c2 = (sid, gap + 1), cost + skip
                if k2 not in nxt or c2 < nxt[k2][0]:
                    nxt[k2] = (c2, pos, placed)
                for r in cs:
                    d = self._km(pos, (r["lat"], r["lon"]))
                    if d > self.LINK_KM * (gap + 1):
                        continue
                    k2, c2 = (r["key"], 0), cost + d
                    if k2 not in nxt or c2 < nxt[k2][0]:
                        nxt[k2] = (c2, (r["lat"], r["lon"]), placed + [(i, r)])
            states = dict(sorted(nxt.items(), key=lambda kv: kv[1][0])[:60])
        if anchor:
            best = None
            for (_sid, gap), (cost, pos, placed) in states.items():
                d = self._km(pos, anchor)
                if d > self.LINK_KM * (gap + 1):
                    continue
                if best is None or cost + d < best[0]:
                    best = (cost + d, placed)
            return best or (float("inf"), [])
        cost, _, placed = min(states.values(), key=lambda v: v[0])
        return cost, placed

    REACH_DEFAULT_KM = 30   # how far a repeater hears, when its adverts haven't shown it yet

    def reach_km(self, key: str) -> float:
        r = (getattr(self, "_reach_table", None) or {}).get(key)
        return float(min(max(r, 5.0), self.LINK_KM)) if r is not None else float(self.REACH_DEFAULT_KM)

    def _learned(self) -> dict:
        """(route code, the code after it, or 'ME') -> the repeater it is, learnt from advert routes.
        Built in the background by learn_step(); this only hands back the latest table."""
        return getattr(self, "_learned_table", {})

    def learn_step(self, work_s: float = 0.3, rest_s: float = 0.3, until: float = 0.0) -> bool:
        """Fit advert routes not yet fitted (or last fitted on an earlier day), a little at a time,
        resting between batches so polling and the web page never wait; then rebuild the table.
        Each advert route is fitted anchored at the advert's own location (so the chain can't be
        squeezed towards us) and votes for the repeater at each hop; the advert's own repeater votes
        twice for its code next to the first hop. A code counts as learnt in a context only when one
        repeater has at least 3 votes and 80% of them. Tested on a week of real adverts: a code learnt
        this way matched the repeater the advert itself named 87% of the time.
        Runs on the background map thread, never under self.lock. Returns True if anything changed."""
        me = self.me or {}
        if me.get("lat") is None or me.get("lon") is None:
            return False
        fits = self.__dict__.setdefault("_adv_fits", {})      # route -> (day fitted, votes)
        day = int(time.time() // 86400)
        with self.lock:
            routes = dict(self.adv_routes)
        pending = [rk for rk in routes if rk not in fits] + [rk for rk in routes if rk in fits and fits[rk][0] != day]
        t0 = time.time()
        done = 0
        for rk in pending:
            cnt, last, lat, lon, name = routes[rk]
            path = rk.partition("|")[2]
            path = path.split(">") if path else []
            out = []
            if path and len(path) <= 24:
                _, placed = self._fit_chain(path, anchor=(lat, lon))
                out = [((path[i], path[i + 1] if i + 1 < len(path) else "ME"),
                        {"key": r["key"], "name": r.get("name") or "", "lat": r["lat"], "lon": r["lon"]}) for i, r in placed]
            fits[rk] = (day, out)
            done += 1
            if time.time() - t0 > work_s:
                if until and time.time() > until:
                    break
                time.sleep(rest_s)
                t0 = time.time()
        for rk in [rk for rk in fits if rk not in routes]:
            del fits[rk]
        built = getattr(self, "_learned_built", 0.0)
        if not done and time.time() - built < 300 and getattr(self, "_learned_stamp", None) == self._adv_stamp:
            return False
        votes: dict[tuple, collections.Counter] = {}
        reps: dict[str, dict] = {}
        horizon = time.time() - 14 * 86400
        for rk, (cnt, last, lat, lon, name) in routes.items():
            if last < horizon:
                continue
            key, _, ps = rk.partition("|")
            path = ps.split(">") if ps else []
            reps[key] = {"key": key, "name": name, "lat": lat, "lon": lon}
            code = key[:len(path[0])] if path else key[:2]
            votes.setdefault((code, path[0] if path else "ME"), collections.Counter())[key] += 2 * cnt
            for ctx, r in fits.get(rk, (0, []))[1]:
                reps.setdefault(r["key"], r)
                votes.setdefault(ctx, collections.Counter())[r["key"]] += cnt
        learned = {}
        for ctx, c in votes.items():
            (k, top), total = c.most_common(1)[0], sum(c.values())
            if top >= 3 and top >= 0.8 * total:
                learned[ctx] = reps[k]
        self._learned_table = learned
        # How far each learnt repeater hears: the distance from each advert's own location to the repeater that first
        # passed it on. Spam handed to a repeater came from somewhere within about that distance of it.
        heard: dict[str, list] = {}
        for rk, (_cnt, last, lat, lon, _name) in routes.items():
            if last < horizon:
                continue
            ps = rk.partition("|")[2]
            path = ps.split(">") if ps else []
            if not path:
                continue
            y = learned.get((path[0], path[1] if len(path) > 1 else "ME"))
            if y and y["key"] != rk.partition("|")[0]:
                heard.setdefault(y["key"], []).append(self._km((lat, lon), (y["lat"], y["lon"])))
        self._reach_table = {k: sorted(v)[int(1.0 * (len(v) - 1))] for k, v in heard.items() if len(v) >= 3}
        self._learned_built = time.time()
        self._learned_stamp = self._adv_stamp
        return True

    def map_refresh(self, rest_s: float = 0.3):
        """Learn from new adverts, then work out the spam entry points for the map. Both are slow on a
        Pi, so they run here, on the background map thread, outside self.lock; the web page shows the
        latest result (self._geo) instead of computing it on every request."""
        changed = self.learn_step(rest_s=rest_s)
        geo = self.__dict__.setdefault("_geo", {"ts": 0.0, "ent": None})
        if not changed and geo["ent"] is not None and time.time() - geo["ts"] < 60:
            return
        now = time.time()
        with self.lock:
            hist = {k: {"p": dict(v.get("p") or {}), "s": {pk: list(pv) for pk, pv in (v.get("s") or {}).items()}}
                    for k, v in self.hist.items()}
            spammers = {n: {pk: dict(pv) for pk, pv in d.items()} for n, d in self.sender_paths.items()
                        if self.repeat_spammer(n, now)}
            links = {n: list(v.get("after", [])) for n, v in self.name_links.items() if v.get("ts", 0) >= now - 7 * 86400}
            dirs = {k: {"who": d.get("who"), "up": d.get("up"), "copies": [list(c) for c in d["copies"]]}
                    for k, d in self.dirs.items() if d.get("who") and any(c[2] == "red" for c in d["copies"])}
            held = {b.get("who") for b in self.blocks.values() if b["kind"] == "imposter"}
        cut24, cut7 = self.windows(now)
        ent = self.spam_entries(cut24, cut7, hist, spammers, links)
        ent["copies"] = self.copy_places(dirs, held, now)
        geo["ent"] = ent
        geo["ts"] = time.time()

    def _place_level(self, r: dict) -> dict:
        """A resolved route as a place on the map, with how sure it is and the area the sender can be in: the first
        repeater confirmed by the next (certain); one hop before a known repeater (likely, an area near it); or
        fitted by distance alone (rough guess)."""
        level = "certain" if r["kind"] == "id" and r.get("sure") else "likely" if r["kind"] == "next" else "guess"
        return {"lat": r["lat"], "lon": r["lon"], "name": r.get("name") or "", "code": r.get("code") or "", "kind": r["kind"],
                "level": level, "sure": level != "guess", "radius_km": round(self.reach_km(r["key"]))}

    def copy_places(self, dirs: dict, held: set, now: float) -> list:
        """For the map: where probable copies of a name entered the mesh, next to where the real person is usually
        heard from. Only copies SpamGuard was confident about (red), in the last week."""
        out = []
        for d in dirs.values():
            red = [c for c in d["copies"] if c[2] == "red" and now - c[0] < self.DIR_KEEP and len(c) == 5 and c[4]]
            if not red:
                continue
            at: dict = {}
            for c in red:
                r = self.resolve_path(c[4].split(">"))
                if not r:
                    continue
                a = at.setdefault(r["key"], dict(self._place_level(r), n=0, last=0.0))
                a["n"] += 1
                a["last"] = max(a["last"], c[0])
            if not at:
                continue
            real = self.resolve_path(d["up"].split(">")) if d.get("up") else None
            placed = sorted(at.values(), key=lambda a: -a["n"])[:3]
            out.append({"name": d["who"], "n": len(red), "last": max(c[0] for c in red), "held": d["who"] in held,
                        "at": placed, "unplaced": len(red) - sum(a["n"] for a in placed),
                        "real": self._place_level(real) if real else None})
        out.sort(key=lambda x: -x["n"])
        return out[:12]

    def map_loop(self, stop: threading.Event):
        while not stop.is_set():
            try:
                self.map_refresh()
            except Exception as e:
                log.debug("map refresh failed: %s", e)
            stop.wait(5)

    def resolve_path(self, path: list, distrust: frozenset = frozenset()) -> Optional[dict]:
        """Work out where a message entered the mesh. Route codes are short and shared by many
        repeaters, so a code on its own could be anywhere in the country. Codes are looked up in what
        repeater adverts have taught us, in the context of the next code along:
        - kind 'id': the first code is a repeater we've learnt, and it's in radio range of the next
          hop (a repeater can advertise any location, so a claimed location far from its real
          neighbours isn't believed);
        - kind 'next': the first repeater isn't known but the one it handed the message to is, so the
          message entered one hop from there ('claims' names an advert that gave a far-off location);
        - kind 'guess': neither is known; the hops are fitted so each is in radio range of the next.
        """
        me = self.me or {}
        if me.get("lat") is None or me.get("lon") is None or not path:
            return None
        cache = self._rep_index()[2]
        learned = self._learned()
        stamp = id(learned)
        key = (">".join(path), distrust)
        if key in cache and cache[key][0] == stamp:
            return cache[key][1]
        def ctx(i):
            return (path[i], path[i + 1] if i + 1 < len(path) else "ME")
        x = learned.get(ctx(0))
        y = learned.get(ctx(1)) if len(path) > 1 else None
        z = learned.get(ctx(2)) if len(path) > 2 else None
        if y and z and self._km((y["lat"], y["lon"]), (z["lat"], z["lon"])) > self.LINK_KM:
            y = None   # out of radio range of the repeater after it: a code that only looks like a known one
        res = None
        far = bool(x and y and self._km((x["lat"], x["lon"]), (y["lat"], y["lon"])) > 2 * self.NEAR_KM)
        if x and not far and x["key"] not in distrust:
            # Sure only when the repeater it handed the message to is known too, and in range: a first code on its
            # own can be one the sender picked, and a short code is shared by repeaters all over the country.
            res = {"kind": "id", "key": x["key"], "name": x.get("name") or "", "lat": x["lat"], "lon": x["lon"],
                   "index": 0, "code": path[0], "sure": bool(y), "checked": bool(y)}
        elif y:
            res = {"kind": "next", "key": y["key"], "name": y.get("name") or "", "lat": y["lat"], "lon": y["lon"],
                   "index": 0, "code": path[0], "sure": True, "claims": (x.get("name") or "") if x else ""}
        else:
            fixed = {i: learned[ctx(i)] for i in range(len(path)) if ctx(i) in learned}
            if x and 0 in fixed:
                del fixed[0]                     # don't believe a location its neighbours contradict
            _, placed = self._fit_chain(path, fixed=fixed)
            placed = [(i, r) for i, r in placed if not (x and r["key"] == x["key"])]
            if placed:
                i, r = min(placed, key=lambda t: t[0])
                res = {"kind": "guess", "key": r["key"], "name": r.get("name") or "", "lat": r["lat"], "lon": r["lon"],
                       "index": i, "code": path[i], "sure": False}
        if res is not None and x and res["kind"] != "id":
            res["claims"] = x.get("name") or ""
        if res is not None:
            res["far"] = far
            res["x_key"] = x["key"] if x else None
            res["y"] = (y["lat"], y["lon"], y["key"]) if y else None
        if len(cache) > 5000:
            cache.clear()
        cache[key] = (stamp, res)
        return res

    def _area_groups(self, pts: list) -> list:
        """Group (lat, lon, weight, ...) points by area: each joins the first group whose centre is
        within AREA_KM, heaviest first."""
        groups: list[list] = []
        for p in sorted(pts, key=lambda p: -p[2]):
            for g in groups:
                if self._km(self._geomedian(g), p) <= self.AREA_KM:
                    g.append(p)
                    break
            else:
                groups.append([p])
        return groups

    @staticmethod
    def _geomedian(pts: list) -> tuple:
        """Weighted geometric median of (lat, lon, weight): the point closest to all of them."""
        w = sum(p[2] for p in pts)
        c = (sum(p[0] * p[2] for p in pts) / w, sum(p[1] * p[2] for p in pts) / w)
        for _ in range(50):
            sx = sy = sw = 0.0
            for p in pts:
                d = max(0.5, SpamGuard._km(c, p))
                sx += p[0] * p[2] / d
                sy += p[1] * p[2] / d
                sw += p[2] / d
            c = (sx / sw, sy / sw)
        return c

    ROUTE_CHECK_HOURS = (1, 6)     # local time, night: the mesh is quiet
    ROUTE_CHECK_BUSY = 10.0        # never while the radio is busy for this percent of the time or more
    ROUTE_CHECK_AGAIN = 7 * 86400  # each repeater and neighbour pair is checked at most once a week

    def route_check_plan(self) -> list:
        """Traces worth sending: for spam areas whose first code is shared or looks made up, each repeater using
        that code (heard here) against each repeater the spam was handed to. The trace follows the spam's own route
        out from here, names the one repeater to test by 4 bytes of its key (so repeaters sharing a code can't
        answer for it), and comes back the same way. Only routes whose every repeater is known can be checked."""
        ent = (self.__dict__.get("_geo") or {}).get("ent") or {}
        learned = self._learned()
        done = self.__dict__.get("probe_results") or {}
        now = time.time()
        plan = []
        for e in ent.get("entries") or []:
            cc = e.get("code_check") or {}
            if e.get("kind") != "area" or not cc or cc.get("verdict") == "next":
                continue
            code = str(e.get("code") or "").upper()
            keys = sorted({k.upper() for k, t in list(self.node_ids.items()) if t > now - self.NODE_ID_WINDOW and k.upper().startswith(code)}
                          | {k.partition("|")[0].upper() for k in self.adv_routes if k.upper().startswith(code)})
            for rt in e.get("routes") or []:
                path = [h.upper() for h in str(rt.get("path") or "").split(">")]
                if len(path) < 2:
                    continue
                back = []
                for i in range(1, len(path)):
                    r = learned.get((path[i], path[i + 1] if i + 1 < len(path) else "ME"))
                    if not r:
                        back = None
                        break
                    back.append(str(r["key"]).upper())
                if not back:
                    continue
                out = list(reversed(back))          # from this repeater's neighbour out to the second repeater
                for k in keys:
                    if len(k) < 8:
                        continue
                    pair = f"{k[:8]}>{path[1]}"
                    if pair in done and now - done[pair].get("ts", 0) < self.ROUTE_CHECK_AGAIN:
                        continue
                    plan.append({"pair": pair, "key": k, "next": path[1], "code": code,
                                 "path": [h[:8] for h in out + [k] + back]})
        seen, uniq = set(), []
        for p in plan:
            if p["pair"] not in seen:
                seen.add(p["pair"])
                uniq.append(p)
        return uniq[:20]

    def route_check_step(self, now: Optional[float] = None) -> Optional[dict]:
        """Send at most one route trace, if switched on, at night, with the radio quiet and under the hourly limit.
        Needs openHop's route trace (POST /api/trace); until openHop offers it, nothing is sent."""
        c = self.cfg
        if not c.get("route_checks"):
            return None
        now = now or time.time()
        st = self.__dict__.setdefault("route_check_state", {"api": None, "api_ts": 0.0, "sent": []})
        if st.get("api") is False and now - st.get("api_ts", 0) < 86400:
            return None
        hour = time.localtime(now).tm_hour
        if not (self.ROUTE_CHECK_HOURS[0] <= hour < self.ROUTE_CHECK_HOURS[1]):
            return None
        busy = self.fg.get("busy_now")
        if busy is None or float(busy) >= self.ROUTE_CHECK_BUSY or self.fg.get("limit"):
            return None
        st["sent"] = [t for t in st.get("sent") or [] if now - t < 3600]
        if len(st["sent"]) >= int(c.get("route_checks_per_hour") or 2):
            return None
        plan = self.route_check_plan()
        if not plan:
            return None
        p = plan[0]
        st["sent"].append(now)
        res = {"key": p["key"], "next": p["next"], "code": p["code"], "ts": now, "ok": False}
        try:
            got = self._api("POST", "/api/trace", {"path": p["path"], "hash_bytes": 4, "timeout": 30}, timeout=40)
            data = (got.get("data") if isinstance(got, dict) else None) or {}
            st["api"], st["api_ts"] = True, now
            res["ok"] = bool(data.get("complete", True))
            res["snr"] = [s2 for s2 in (data.get("snr") or data.get("snrs") or []) if isinstance(s2, (int, float))][:16]
        except urllib.error.HTTPError as e:
            if e.code in (404, 405, 501):
                st["api"], st["api_ts"] = False, now   # openHop doesn't offer route traces yet: ask again tomorrow
                st["sent"].pop()
                return None
            res["error"] = f"openHop answered {e.code}"
        except Exception as e:
            res["error"] = str(e)[:80]   # no answer: that repeater didn't pass it on, or the route has changed
        self.__dict__.setdefault("probe_results", {})[p["pair"]] = res
        while len(self.probe_results) > 200:
            self.probe_results.pop(min(self.probe_results, key=lambda k2: self.probe_results[k2].get("ts", 0)))
        self.ev({"type": "route_check", "key": p["key"][:8], "next": p["next"], "ok": res["ok"], "snr": res.get("snr")})
        self.dirty = True
        return res

    def route_check_status(self) -> dict:
        st = self.__dict__.get("route_check_state") or {}
        pr = self.__dict__.get("probe_results") or {}
        return {"on": bool(self.cfg.get("route_checks")), "api": st.get("api"),
                "recent": sorted(({"key": v["key"][:8], "next": v["next"], "code": v.get("code"), "ok": v.get("ok"),
                                   "ts": v.get("ts"), "error": v.get("error")} for v in pr.values()),
                                 key=lambda r: -(r["ts"] or 0))[:12],
                "waiting": len(self.route_check_plan()) if self.cfg.get("route_checks") else 0}

    def overlap_area(self, pts: list, share: float = 0.8) -> Optional[tuple]:
        """Where a sender can be heard by the repeaters it reached first: the part of the map inside the hearing
        circles of repeaters carrying at least `share` of its messages (a stray route or two is allowed). pts are
        (lat, lon, hearing km, messages). Returns (lat, lon, radius km) of that overlap, or None when there's no
        overlap or fewer than two repeaters."""
        pts = [p for p in pts if p[3] > 0]
        if len(pts) < 2:
            return None
        tot = sum(p[3] for p in pts)
        lat0 = sum(p[0] * p[3] for p in pts) / tot
        lon0 = sum(p[1] * p[3] for p in pts) / tot
        span = max(p[2] for p in pts) + max(self._km((lat0, lon0), (p[0], p[1])) for p in pts)
        step = max(1.0, span / 30)
        kx = 111.2 * math.cos(math.radians(lat0))
        inside = []
        n = int(span / step)
        for i in range(-n, n + 1):
            for j in range(-n, n + 1):
                q = (lat0 + i * step / 111.2, lon0 + j * step / kx)
                if sum(p[3] for p in pts if self._km(q, (p[0], p[1])) <= p[2]) >= share * tot:
                    inside.append(q)
        if not inside:
            return None
        c = (sum(q[0] for q in inside) / len(inside), sum(q[1] for q in inside) / len(inside))
        return c[0], c[1], max(self._km(c, q) for q in inside) + step

    def adv_neighbours(self) -> dict:
        """From repeater adverts: each repeater's key -> the codes of the repeaters that first passed its adverts on
        (its neighbours), and every pair of codes seen next to each other on an advert route."""
        got = self.__dict__.get("_advnb")
        if got and got[0] == self._adv_stamp:
            return got[1]
        nb: dict = {}
        pairs: set = set()
        for rk in list(self.adv_routes):
            key, _, ps = rk.partition("|")
            path = [h.upper() for h in ps.split(">")] if ps else []
            if path:
                nb.setdefault(key.upper(), set()).add(path[0])
                full = [key[:len(path[0])].upper()] + path
                pairs.update(zip(full, full[1:]))
        out = {"nb": nb, "pairs": pairs}
        self._advnb = (self._adv_stamp, out)
        return out

    def code_check(self, code: str, seconds: list) -> dict:
        """Which of the repeaters using a first code could really have handed spam to the second repeaters. A code
        none of them has ever been next to (in adverts or route checks) was most likely made up, or belongs to a
        repeater that has never advertised here."""
        code = (code or "").upper()
        if not code or code == "DIRECT":
            return {}
        an = self.adv_neighbours()
        now = time.time()
        keys = {k for k, t in list(self.node_ids.items()) if t > now - self.NODE_ID_WINDOW and k.upper().startswith(code)}
        keys |= {k.partition("|")[0] for k in self.adv_routes if k.upper().startswith(code)}
        listed = {str(r.get("key") or "").upper(): r for r in list(self.repeaters.get("list") or [])}
        keys |= {k for k in listed if k.startswith(code)}   # the same repeaters code_share counts, so the two always agree
        names = {}
        for rk, v in list(self.adv_routes.items()):
            names.setdefault(rk.partition("|")[0].upper(), v[4] if len(v) > 4 else "")
        sec = {c.upper() for c in seconds if c}
        probed = self.__dict__.get("probe_results") or {}
        nextto = []
        for k in sorted(keys):
            ku = k.upper()
            seen = an["nb"].get(ku, set()) & sec
            conf = [r for r in probed.values() if r.get("key", "").upper() == ku and r.get("ok") and r.get("next", "").upper() in sec]
            if seen or conf:
                nextto.append({"name": names.get(ku) or ku[:8], "confirmed": bool(conf), "key": ku})
        near_keys = {n["key"] for n in nextto}   # matched on the full key: two repeaters can share a name
        ranked = sorted(keys, key=lambda k: (k.upper() not in near_keys, k))
        recs = []
        for k in ranked[:8]:
            r = listed.get(k.upper()) or {}
            lat, lon = r.get("lat"), r.get("lon")
            recs.append({"name": names.get(k.upper()) or r.get("name") or k[:8],
                         "lat": round(float(lat), 4) if isinstance(lat, (int, float)) else None,
                         "lon": round(float(lon), 4) if isinstance(lon, (int, float)) else None,
                         "next": k.upper() in near_keys,
                         "first_heard": self.node_first.get(k) or self.node_first.get(k.upper()),
                         "loc": self.location_note(k)})
        relayed = any((code, c) in an["pairs"] for c in sec)
        verdict = "next" if nextto else "unlisted" if relayed else "made_up" if keys else "unknown"
        return {"code": code, "same": len(keys), "names": [names.get(k.upper()) or k[:8] for k in sorted(keys)][:6],
                "next_to": [{k: v for k, v in n.items() if k != "key"} for n in nextto[:4]], "verdict": verdict, "cands": recs, "cands_total": len(keys)}

    def route_points(self, path: list) -> list:
        """A route drawn on the map, from where it entered to this repeater: [lat, lon, known] per hop that could be
        placed (known: learnt from adverts in this context; otherwise placed by distance only)."""
        me = self.me or {}
        if me.get("lat") is None or not path or len(path) > 24:
            return []
        learned = self._learned()
        fixed = {i: learned[(path[i], path[i + 1] if i + 1 < len(path) else "ME")] for i in range(len(path))
                 if (path[i], path[i + 1] if i + 1 < len(path) else "ME") in learned}
        try:
            _, placed = self._fit_chain(path, fixed=fixed)
        except Exception:
            return []
        pts = [[round(r["lat"], 4), round(r["lon"], 4), i in fixed] for i, r in sorted(placed, key=lambda t: t[0])]
        return pts + [[round(float(me["lat"]), 4), round(float(me["lon"]), 4), True]]

    ID_AREA_KM = 45      # a learnt first repeater further than this from where its code's spam is handed on isn't believed
    AREA_KM = 40         # neighbours of one source further apart than this are treated as separate sources
    SURE_SPREAD_KM = 35  # an area is sure when 2+ known neighbours sit within this of its centre

    def spam_entries(self, cut24: float, cut7: float, hist: Optional[dict] = None,
                     spammers: Optional[dict] = None, links: Optional[dict] = None) -> dict:
        """Where spam entered the mesh over the last 7 days.
        Learnt repeaters are entries of their own. Spam whose first repeater is unknown (often the
        spammer's own node, never advertised) is placed from the known repeaters it was handed to:
        for each first code those are grouped by area, and each group's centre is where it entered.
        A group is 'sure' when at least two different known repeaters agree (median distance from
        the centre within SURE_SPREAD_KM). In a test on real adverts with the first repeater hidden,
        sure groups were within 30 km of the true spot 91% of the time. 'exact' counts sure messages."""
        if hist is None:
            hist = self.hist
        entries: dict[str, dict] = {}
        unplaced = {"d1": 0, "d7": 0}
        by_code: dict[str, collections.Counter] = {}
        nexts: dict[str, dict] = {}     # first code -> neighbour key -> [lat, lon, d7, d1, last, name, claims]

        # Check each learnt first repeater against everything else its code's spam tells us. A repeater
        # can advertise any location, and a short code can belong to a real repeater elsewhere as well as
        # to the spammer's unlisted one. So for each first code, the known repeaters its spam is handed
        # to are grouped by area; when the main group is sure (2+ different repeaters agreeing), a
        # learnt repeater for that code more than ID_AREA_KM from its centre isn't believed. Failing
        # that, one whose spam is mostly handed to repeaters out of its range isn't believed either.
        check: dict[str, list] = {}
        ys: dict[str, dict] = {}
        xs: dict[str, set] = {}
        for k, v in hist.items():
            if int(k) < cut7:
                continue
            for ps, n in (v.get("p") or {}).items():
                r = self.resolve_path(ps.split(">"))
                if not r:
                    continue
                code = ps.split(">")[0]
                if r.get("x_key"):
                    xs.setdefault(code, set()).add(r["x_key"])
                if r.get("y"):
                    yl = ys.setdefault(code, {}).setdefault(r["y"][2], [r["y"][0], r["y"][1], 0])
                    yl[2] += n
                if r.get("far"):
                    check.setdefault(r["x_key"], [0, 0])[1] += n
                elif r["kind"] == "id" and r.get("checked"):
                    check.setdefault(r["key"], [0, 0])[0] += n
        distrust = set(k for k, (ok, bad) in check.items() if bad > ok)
        reps_by_key = {r["key"]: r for r in self._learned().values()}
        for code, pts in ys.items():
            groups = self._area_groups([(p[0], p[1], p[2], kk) for kk, p in pts.items()])
            if not groups:
                continue
            main = max(groups, key=lambda g: sum(p[2] for p in g))
            c = self._geomedian(main)
            ds = sorted(self._km(c, p) for p in main)
            if len(main) < 2 or ds[len(ds) // 2] > self.SURE_SPREAD_KM:
                continue
            for xk in xs.get(code, ()):
                x = reps_by_key.get(xk)
                if x and self._km(c, (x["lat"], x["lon"])) > self.ID_AREA_KM:
                    distrust.add(xk)
        distrust = frozenset(distrust)

        def entry(k, r, sure):
            return entries.setdefault(k, {"key": k, "name": r["name"], "lat": r["lat"], "lon": r["lon"], "code": r["code"],
                                          "d1": 0, "d7": 0, "exact": 0, "before": collections.Counter(), "codes": collections.Counter(),
                                          "last": 0, "kind": r.get("kind", "guess"), "near": [], "claims": [], "spread_km": None,
                                          "_s7": set(), "_s1": set(), "_sec": collections.Counter()})
        counted_senders = False

        for k, v in hist.items():
            t = int(k)
            if t < cut7:
                continue
            recent = t >= cut24
            for ps, n in (v.get("p") or {}).items():
                path = ps.split(">")
                whos = set((v.get("s") or {}).get(ps) or [])
                counted_senders = counted_senders or bool(whos)
                r = self.resolve_path(path, distrust)
                if not r:
                    unplaced["d7"] += n
                    if recent:
                        unplaced["d1"] += n
                    continue
                if r["kind"] == "next":
                    nb = nexts.setdefault(path[0], {}).setdefault(r["key"], [r["lat"], r["lon"], 0, 0, 0, r["name"], collections.Counter(),
                                                                           set(), set(), collections.Counter(), collections.Counter()])
                    if len(path) > 1:
                        nb[9][path[1]] += n
                    nb[10][ps] += n
                    nb[2] += n
                    nb[3] += n if recent else 0
                    nb[4] = max(nb[4], t)
                    nb[7] |= whos
                    if recent:
                        nb[8] |= whos
                    if r.get("claims"):
                        nb[6][r["claims"]] += n
                    continue
                e = entry(r["key"], r, r["sure"])
                e["d7"] += n
                e["_s7"] |= whos
                if recent:
                    e["d1"] += n
                    e["_s1"] |= whos
                if r["sure"]:
                    e["exact"] += n
                if r["index"]:
                    e["before"][r["index"]] += n
                e["codes"][path[0]] += n
                if len(path) > 1:
                    e["_sec"][path[1]] += n
                e["last"] = max(e["last"], t)
                by_code.setdefault(path[0], collections.Counter())[r["key"]] += n
        for code, nbs in nexts.items():
            groups: list[list] = []
            for nk, nb in sorted(nbs.items(), key=lambda kv: -kv[1][2]):
                for g in groups:
                    c = self._geomedian([(p[1][0], p[1][1], p[1][2]) for p in g])
                    if self._km(c, (nb[0], nb[1])) <= self.AREA_KM:
                        g.append((nk, nb))
                        break
                else:
                    groups.append([(nk, nb)])
            for gi, g in enumerate(groups):
                c = self._geomedian([(p[1][0], p[1][1], p[1][2]) for p in g])
                ds = sorted(self._km(c, (p[1][0], p[1][1])) for p in g)
                spread = ds[len(ds) // 2]
                sure = len(g) >= 2 and spread <= self.SURE_SPREAD_KM
                k = f"area:{code}:{gi}"
                d7, d1 = sum(p[1][2] for p in g), sum(p[1][3] for p in g)
                claims = collections.Counter()
                for p in g:
                    claims.update(p[1][6])
                seconds = collections.Counter()
                routes = collections.Counter()
                for p in g:
                    seconds.update(p[1][9])
                    routes.update(p[1][10])
                # narrower than the circle around the middle: where every repeater it reached could hear it
                ov = self.overlap_area([(p[1][0], p[1][1], self.reach_km(p[0]), p[1][2]) for p in g])
                cc = self.code_check(code, list(seconds))
                entries[k] = {"key": k, "name": "", "lat": c[0], "lon": c[1], "code": code, "d1": d1, "d7": d7,
                              "code_check": cc, "seconds": [s2 for s2, _ in seconds.most_common(6)],
                              "routes": [{"path": rp, "n": rn, "pts": self.route_points(rp.split(">"))}
                                         for rp, rn in routes.most_common(3)] if d7 >= 3 else [],
                              "_s7": set().union(*[p[1][7] for p in g]), "_s1": set().union(*[p[1][8] for p in g]),
                              "exact": d7 if sure else 0, "before": collections.Counter(), "codes": collections.Counter({code: d7}),
                              "last": max(p[1][4] for p in g), "kind": "area",
                              "near": [p[1][5] for p in sorted(g, key=lambda p: -p[1][2])[:4]],
                              "claims": [n for n, _ in claims.most_common(2)], "spread_km": round(spread),
                              # the sender is within hearing of the repeaters it handed spam to
                              "radius_km": round(max(spread, min(self.reach_km(p[0]) for p in g)))}
                if ov:   # tested: halves how far the middle is from the sender; the circle stays no bigger
                    entries[k].update({"lat": ov[0], "lon": ov[1], "radius_km": max(3, min(round(ov[2]), entries[k]["radius_km"])),
                                       "overlap": len(g),
                                       "wide_km": entries[k]["radius_km"], "wide_at": [c[0], c[1]]})
                if cc.get("verdict") in ("made_up", "unlisted"):
                    entries[k]["claims"] = []   # don't name a repeater the code can't have been
                by_code.setdefault(code, collections.Counter())[k] += d7
        out = []
        for e in sorted(entries.values(), key=lambda e: -e["d7"])[:25]:
            s7, s1 = e.pop("_s7", set()), e.pop("_s1", set())
            # senders are only counted from this version on; older hours only have message counts
            e["s7"], e["s1"] = (len(s7), len(s1)) if counted_senders else (None, None)
            e["codes"] = [c for c, _ in e["codes"].most_common(8)]
            e["blocked"] = any(f"hop:{c}" in self.blocks for c in e["codes"] + [e["code"]])
            e["typical_before"] = e["before"].most_common(1)[0][0] if e["before"] else 0
            del e["before"]
            e["shared"] = self.code_share(e["code"], e["key"])
            e["attribution"] = self.attribution(e, e.pop("_sec", None))
            e["loc"] = self.location_note(e["key"]) if e.get("kind") != "area" else None
            if e.get("radius_km") is None:
                e["radius_km"] = round(self.reach_km(e["key"]))
            # certain: the first repeater, confirmed by the one after it; likely: an area the sender must be in,
            # from the known repeaters it handed spam to; guess: hops fitted by distance alone
            e["level"] = "certain" if e["kind"] == "id" and e["exact"] >= e["d7"] / 2 else "likely" if e["kind"] == "area" else "guess"
            out.append(e)
        names = {e["key"]: e for e in out}
        likely = {}
        for code, cnt in by_code.items():
            k, n = cnt.most_common(1)[0]
            if k in names:
                e = names[k]
                likely[code] = {"name": e["name"] or (e["near"][0] if e["near"] else ""), "key": k,
                                "exact": e["kind"] == "id" and e["code"] == code}
        senders, senders_unplaced = self.spam_senders(spammers or {}, links or {}, cut24, cut7, distrust)
        # spam names that have also sent an advert: where that advert says it is, and its route. Names can be copied,
        # so this is a clue, never proof.
        advertised = []
        spam_names = set(spammers or {})
        if spam_names:
            for rk, v in list(self.adv_routes.items()):
                if len(v) > 4 and v[4] in spam_names and v[1] >= cut7 and v[2] is not None and v[3] is not None \
                        and len(advertised) < 12:
                    route = rk.partition("|")[2]
                    advertised.append({"name": v[4], "lat": v[2], "lon": v[3], "last": v[1], "route": route,
                                       "pts": self.route_points(route.split(">")) if route else []})
        return {"entries": out, "advertised": advertised, "unplaced": unplaced, "likely": likely, "senders": senders,
                "bots": self.bots_view(),
                "senders_unplaced": senders_unplaced,
                "learned": len(self._learned()), "advert_routes": len(self.adv_routes)}

    SENDER_MIN_MESSAGES = 3     # a repeat spammer heard fewer times than this in 7 days isn't placed

    # ---- the quarantine: every channel message in one list, with what SpamGuard did and why ----
    Q_REASON = {"repeat": "The same message again and again from this name",
                "botmark": "You marked this name as a bot",
                "slowrepeat": "The same message many times today from this name",
                "sense": "Several messages from this name that read like spam you marked",
                "replay": "An old message sent again by another device",
                "dedupe": "A copy of a message already sent under another name",
                "campaign": "The same message sent under several names",
                "hop": "Came through a repeater sending a burst of made-up names",
                "suffix": "Came the same way as a repeater sending spam",
                "route": "Started on a route you blocked",
                "stem": "Came in on a route a spammer keeps using behind changing first repeaters",
                "rotation": "Came from a repeater that keeps changing its identity",
                "links": "A link from a name SpamGuard doesn't know, during spam",
                "lockdown": "Sent during a short lockdown for a big flood",
                "manual": "Matches a block you added",
                "budget": "Far more messages from this name than anyone normally sends",
                "linkhost": "A link to a site several new names are posting",
                "imposter": "A known name arriving from somewhere new during spam",
                "junk": "Random keyboard symbols from a name SpamGuard doesn't know",
                "spoof": "A copy of a nearby person's name, arriving from far away"}
    Q_STATUSES = ("stopped", "held", "letthrough", "notpassed", "genuine")
    Q_UNLISTED_NEW = "A new arrival"          # left off Missed spam by newcomer_quiet (experimental)
    Q_UNLISTED_BOTSAFE = "On a Bot-safe channel"   # left off Missed spam: copied greetings are normal there

    def _q_classify(self, m: dict) -> tuple:
        """(status, reason) for one message: stopped (spam SpamGuard held back), held (possibly genuine,
        caught up in a block meant for spam), letthrough (looked like spam but went out), or genuine."""
        src, kind = m.get("caught_source"), m.get("caught_kind")
        spammy = bool(m.get("random") or m.get("obfuscated") or (m.get("campaign_senders") or 0) >= 2)
        if m.get("caught_by"):
            people = kind in PEOPLE_KINDS and src not in ("manual", "junk")
            sender = str(m.get("sender") or "")
            # A keyboard-mash name, or one you marked as spam in the last month, isn't a real person caught by mistake
            marked = getattr(self, "spam_marked", {}).get(sender, ())
            if people and not spammy and not noise_name(sender) and not PUNCT_NAME.fullmatch(sender) \
                    and not any(t > float(m.get("ts") or 0) - 30 * 86400 for t in marked):
                return "held", (self.Q_REASON.get(src) if src in ("junk", "spoof") else None) or self.Q_REASON.get(kind) \
                    or self.Q_REASON.get(src) or "Held by a block meant for spam"
            return "stopped", self.Q_REASON.get(src) or self.Q_REASON.get(kind) or "Matched a spam block"
        if m.get("openhop_policy_dropped") and m.get("openhop_forwarded") is False:
            # SpamGuard had no block for it, but openHop didn't pass it on: say which kind of rule stopped it
            by, rk, text = m.get("openhop_dropped_by"), str(m.get("openhop_rule") or ""), str(m.get("text") or "")
            if by == "floodguard":
                return "notpassed", "FloodGuard did not pass it on: it had come a long way while the radio was busy. This is about airtime, not spam"
            if rk.startswith("pubbot") or (rk in ("", "None") and bot_shaped(text)
                                           and self.is_public_channel(m.get("channel") or "Public")):
                return "stopped", "A bot message on Public. Bots are kept off Public"
            if rk.startswith("machine"):
                return "stopped", "A machine message, not chat"
            if spammy:
                return "stopped", "Stopped by a rule in openHop"
            if rk == "other":
                return "notpassed", "Stopped by one of openHop's own rules, not SpamGuard's"
            if by == "rule":
                return "held", "Stopped by one of SpamGuard's rules in openHop, but it may be from a real person"
            return "notpassed", "openHop didn't pass it on"
        if spammy and not m.get("known") and not m.get("obfuscated"):
            text = str(m.get("text") or "")
            if (m.get("channel") or "Public") in self.botsafe_channels:
                return "genuine", self.Q_UNLISTED_BOTSAFE + ", where many names sending the same words is normal. Passed on as normal"
            if self.cfg.get("newcomer_quiet") and int(m.get("way_known") or 0) >= 1 and int(m.get("new_via") or 99) < 2 \
                    and not URL.search(text) and not WEB_ADDRESS.search(text):
                return "genuine", self.Q_UNLISTED_NEW + " that came in the way people SpamGuard knows come in. Passed on as normal"
        if spammy and not m.get("known"):
            why = ("Hidden or look-alike characters in the name" if m.get("obfuscated")
                   else "The same message as other names" if (m.get("campaign_senders") or 0) >= 2
                   else "A made-up looking name")
            return "letthrough", why + ", but nothing had repeated yet"
        if m.get("machine"):
            return "genuine", "Looks like a program talking (a bridge or tunnel), not chat. Not held for that reason"
        return "genuine", "Passed on as normal"

    def _q_rows(self, days: int) -> tuple:
        """The messages of the last `days` days, newest last: from the evidence log when it is on (kept
        parsed per day file until the file changes), otherwise what is still in memory."""
        cut = time.time() - days * 86400
        if self.evidence is None:
            rows = []
            with self.lock:
                for e in list(self.events):
                    if e.ts < cut or not e.text:
                        continue
                    b = self.blocks.get(e.matched) if e.matched else None
                    cc = self.clusters.get(e.campaign) if e.campaign is not None else None
                    rows.append({"ts": e.ts, "packet": e.packet, "sender": e.sender, "text": e.text, "path": list(e.path),
                                 "channel": e.channel, "random": e.random, "obfuscated": e.obfuscated,
                                 "known": self.is_known(e.sender), "campaign_senders": len(cc["senders"]) if cc else 0,
                                 "identity": self.identity_of(e),
                                 "caught_by": e.matched, "caught_kind": b["kind"] if b else None,
                                 "caught_source": b.get("source") if b else None, "own": self.is_own(e), "machine": e.machine,
                                 "copy": e.copy, "reaction": e.reaction, "way_known": e.way_known, "new_via": e.new_via,
                                 "replay_watch": e.replay_watch,
                                 "openhop_policy_dropped": (self.verdict.get(e.packet) or [None, None])[1],
                                 "openhop_dropped_by": (list(self.verdict.get(e.packet) or []) + [None, None, None])[2],
                                 "openhop_forwarded": (self.verdict.get(e.packet) or [None])[0],
                                 "openhop_rule": (list(self.verdict.get(e.packet) or []) + [None] * 4)[3]})
            return rows, "memory"
        self.evidence.flush(force=True)
        cache = self.__dict__.setdefault("_q_cache", {})
        first = time.strftime("%Y-%m-%d", time.localtime(cut))
        keep = ("ts", "packet", "sender", "text", "path", "channel", "random", "obfuscated", "known", "campaign_senders",
                "caught_by", "caught_kind", "caught_source", "own", "machine", "identity", "copy", "reaction", "garbage",
                "way_known", "new_via", "replay_watch", "openhop_policy_dropped", "openhop_dropped_by", "openhop_forwarded",
                "openhop_rule")
        rows = []
        files = [f for f in self.evidence.files() if os.path.basename(f)[:10] >= first]
        for f in files:
            try:
                stt = os.stat(f)
            except OSError:
                continue
            got = cache.get(f)
            if not got or got[0] != (stt.st_mtime, stt.st_size):
                parsed = []
                try:
                    with open(f, encoding="utf-8") as fh:
                        for ln in fh:
                            if '"type": "msg"' not in ln:
                                continue
                            try:
                                m = json.loads(ln)
                            except ValueError:
                                continue
                            parsed.append({k: m.get(k) for k in keep})
                except OSError:
                    continue
                got = cache[f] = ((stt.st_mtime, stt.st_size), parsed)
            rows.extend(r for r in got[1] if (r.get("ts") or 0) >= cut)
        for f in [f for f in cache if f not in files]:
            del cache[f]
        return rows, "evidence"

    def quarantine(self, body: dict) -> dict:
        """One list of channel messages, like a mail quarantine. Filters: status, words, route codes (where
        it entered the mesh), names (a repeat spammer), 1 or 7 days, and copies of one message grouped."""
        status = body.get("status") or "all"
        if status not in ("all", "review", "reviewed", "matched", "unlisted") + self.Q_STATUSES:
            raise ValueError("Unknown filter")
        packets = {str(x) for x in (body.get("packets") or [])[:500] if x}
        days = 7 if int(body.get("days") or 1) >= 7 else 1
        q = str(body.get("q") or "").strip().lower()[:80]
        codes = {str(c).upper() for c in (body.get("codes") or []) if c}
        names = {str(n) for n in (body.get("names") or []) if n}
        grouped = bool(body.get("group", True))
        limit = max(20, min(500, int(body.get("limit") or 100)))
        raw, source = self._q_rows(days)
        counts = {k: 0 for k in self.Q_STATUSES}
        counts["review"] = counts["reviewed"] = counts["matched"] = 0
        counts["unlisted_new"] = counts["unlisted_botsafe"] = 0
        ask_missed = bool(self.cfg.get("review_missed"))
        picked = []
        wait_ts: list = []   # when each message still waiting for your answer was heard
        # What you have already answered: a message and its copies leave "To review" once any one of them is marked
        lab_of = lambda m: (self.labels.get(str(m.get("packet") or ""))   # noqa: E731
                            or self.labels.get(f"{m.get('sender')}|{m.get('text') or ''}"))
        same = lambda m: (m.get("channel"), normalise(str(m.get("text") or ""))[:120])   # noqa: E731
        # a spam answer covers copies from any name; any other answer (not spam, spoofed) only that name's copies
        answered = {same(m) for m in raw if m.get("text") and lab_of(m) == "spam"}
        answered_by = {(same(m), m.get("sender")) for m in raw if m.get("text") and lab_of(m) and lab_of(m) != "spam"}
        # ...and so do reworded copies of a message you said was spam (a campaign that changes a little each time)
        th = max(0.5, self.cfg["similarity"] / 100.0)
        spam_like = list({normalise(str(m["text"])): shingles(normalise(str(m["text"]))) for m in raw
                          if m.get("text") and lab_of(m) == "spam" and len(normalise(str(m["text"]))) >= 20}.values())[-30:]
        like_memo: dict[str, bool] = {}

        def like_spam(m) -> bool:
            n = normalise(str(m.get("text") or ""))
            if n not in like_memo:
                sh = shingles(n)
                like_memo[n] = len(n) >= 20 and any(self._similar(sh, s, th) for s in spam_like)
            return like_memo[n]
        # copies of a message one name kept repeating that went out before the limit was reached
        repeated = {(m.get("sender"), normalise(str(m.get("text") or ""))) for m in raw
                    if m.get("caught_source") in ("repeat", "slowrepeat", "replay", "sense")}
        rw_by = {f["packet"]: f for f in self.rw_flags if f.get("packet")} if self.cfg.get("replay_watch") else {}
        for m in raw:
            if m.get("own") or not m.get("text"):
                continue
            path = m.get("path") or []
            if names and m.get("sender") not in names:
                continue
            if packets and str(m.get("packet") or "") not in packets:
                continue
            st, why = self._q_classify(m)
            unlisted = "new" if why.startswith(self.Q_UNLISTED_NEW) else "botsafe" if why.startswith(self.Q_UNLISTED_BOTSAFE) else None
            if unlisted:
                counts["unlisted_" + unlisted] += 1
            if status == "unlisted" and not unlisted:
                continue
            if st == "genuine" and (m.get("sender"), normalise(str(m.get("text") or ""))) in repeated:
                st, why = "letthrough", "An earlier copy of a message this name kept repeating"
            if codes and not (path and str(path[0]).upper() in codes and (st != "genuine" or names)):
                continue
            if q and q not in (str(m.get("sender")) + " " + str(m.get("text"))).lower():
                continue
            # Once you have answered a message it is listed under Answered only, so nothing is shown to you twice
            # SpamGuard matching it to one of your answers is kept apart from your own answers
            done = same(m) in answered or (same(m), m.get("sender")) in answered_by or bool(lab_of(m))
            like = not done and st in ("held", "letthrough") and bool(spam_like) and like_spam(m)
            # To review: held messages (someone genuine may be caught), and of those that went out only the
            # garbled ones and links. Messages already sent can't be called back, and most of the rest turn out to
            # be ordinary chat, so they wait under Missed spam unless you ask to review them too
            todo = not done and not like and (st == "held" or (st == "letthrough" and
                                                               bool(ask_missed or m.get("garbage") or m.get("obfuscated")
                                                                    or URL.search(str(m.get("text") or "")))))
            counts["reviewed"] += done
            counts["matched"] += like
            counts["review"] += todo
            if todo and m.get("ts"):
                wait_ts.append(float(m["ts"]))
            counts[st] += not (done or like)
            if status == "reviewed":
                if not done:
                    continue
            elif status == "matched":
                if not like:
                    continue
            elif status == "unlisted":
                pass
            elif done or like or (status == "review" and not todo) or (status not in ("all", "review") and st != status):
                continue
            picked.append((m, st, why, like))
        picked.sort(key=lambda t: -(t[0].get("ts") or 0))
        rows, index = [], {}
        groups: list = []   # (channel, shingles, group number): similar messages in this list share a number

        def group_of(m) -> int:
            n = normalise(str(m.get("text") or ""))
            sh = shingles(n)
            for ch, gsh, gid in groups:
                if ch == m.get("channel") and (gsh == sh or (len(n) >= 8 and self._similar(sh, gsh, 0.6))):
                    return gid
            groups.append((m.get("channel"), sh, len(groups)))
            return len(groups) - 1
        over: list = []   # what did not fit under the row limit, so an incident can say how much of it is not shown
        over_capped = False   # more than the list below could hold: counts of what is not shown are then "at least"
        for m, st, why, like in picked:
            text = str(m.get("text") or "")
            key = (st, m.get("channel"), normalise(text)[:120]) if grouped else id(m)
            if key in index:
                r = index[key]
                r["copies"] += 1
                if m.get("sender") not in r["_names"]:
                    r["_names"].add(m.get("sender"))
                continue
            if len(rows) >= limit:
                if len(over) < 2000:
                    over.append((m, st))
                else:
                    over_capped = True
                continue
            path = m.get("path") or []
            r = index[key] = {"ts": m.get("ts"), "sender": m.get("sender"), "text": text[:300], "channel": m.get("channel"),
                              "path": ">".join(path) or "direct", "first_hop": path[0] if path else None,
                              "status": st, "why": why, "matched": m.get("caught_by"), "packet": m.get("packet"),
                              "route": self.route_history(path, who=m.get("sender") or "") if self.cfg.get("spoof_check") else None,
                              "copies": 1, "_names": {m.get("sender")}, "group": group_of(m),
                              "known": bool(m.get("known")), "spammer": self.repeat_spammer(m.get("sender") or ""),
                              "marks": self._marks_of(str(m.get("sender") or "")) if m.get("sender") and m.get("sender") != "?" else None,
                              "machine": m.get("machine"), "identity": m.get("identity"), "like": "spam" if like else None,
                              "copy": self._copy_row(m.get("copy")),
                              "reaction": m.get("reaction") if isinstance(m.get("reaction"), dict) else None,
                              "replay_watch": rw_by.get(str(m.get("packet") or "")) or (m.get("replay_watch") if isinstance(m.get("replay_watch"), dict) else None),
                              "not_passed": (m.get("openhop_dropped_by") or "rule") if m.get("openhop_policy_dropped") and not m.get("caught_by") else None,
                              "label": self.labels.get(str(m.get("packet") or "")) or self.labels.get(f"{m.get('sender')}|{text}"),
                              "label_at": self.label_at.get(str(m.get("packet") or "")) or self.label_at.get(f"{m.get('sender')}|{text}")}
            r["undo"] = self._undo_view(m, r["label"])
            rows.append(r)
        for r in rows:
            nm = r.pop("_names")
            r["senders"] = len(nm)
            r["_all"] = {n for n in nm if n}
            r["names"] = sorted(r["_all"])[:6]
            r["evidence"] = self._q_evidence(r)
        def find_group(m) -> Optional[int]:
            n = normalise(str(m.get("text") or ""))
            sh = shingles(n)
            for ch, gsh, gid in groups:
                if ch == m.get("channel") and (gsh == sh or (len(n) >= 8 and self._similar(sh, gsh, 0.6))):
                    return gid
            return None
        self._q_incidents(rows, over, find_group, over_capped)
        # similar messages side by side, so a group can be answered together; newest group first
        newest: dict = {}
        for r in rows:
            newest[r["group"]] = max(newest.get(r["group"], 0), r["ts"] or 0)
        rows.sort(key=lambda r: (-newest[r["group"]], r["group"], -(r["ts"] or 0)))
        size = collections.Counter(r["group"] for r in rows)
        for r in rows:
            r["group_size"] = size[r["group"]]
        msgs = sum(r["copies"] for r in rows)
        now = time.time()
        # how long answers have been waiting: the oldest one, and how many have waited more than a day
        wait = {"oldest": min(wait_ts), "over_day": sum(1 for t in wait_ts if now - t > 86400)} if wait_ts else None
        return {"source": source, "days": days, "counts": counts, "groups": len({r["group"] for r in rows}), "messages": msgs, "total": sum(counts[k] for k in self.Q_STATUSES),
                "shown": len(picked), "rows": rows, "mode": "paused" if self.cfg.get("paused") else self.cfg["mode"], "review_wait": wait}

    UNDO_KEEP, UNDO_DAYS = 200, 14

    @property
    def undo_salt(self) -> Optional[bytes]:
        """A random secret for this copy of SpamGuard, kept in a small private file next to the state file (never
        inside it, and never in diagnostics), so a copy of just the saved data cannot be used to test a guessed
        message against the undo keys. None when the file cannot be written: the older unsalted key is used then.
        A secret that is missing or damaged while saved answers exist is not replaced quietly: the loss is
        remembered and shown on the Health page, because answers kept under the old secret can't be taken back."""
        cached = getattr(self, "_undo_salt", None)
        if cached is not None:
            return bytes.fromhex(cached) if cached else None
        path = os.path.splitext((getattr(self, "cfg", None) or {}).get("state_file") or self.file_cfg.get("state_file")
                                or DEFAULT_CONFIG["state_file"])[0] + ".undo-salt"
        salt, damaged = "", False
        try:
            with open(path) as f:
                salt = f.read().strip()
            damaged = not re.fullmatch(r"[0-9a-f]{32}", salt)
        except OSError:
            pass
        made_new = False
        if damaged:
            try:
                os.replace(path, path + ".bad")   # keep what was there; it may still be recoverable by hand
            except OSError:
                pass
        if not re.fullmatch(r"[0-9a-f]{32}", salt):
            salt = secrets.token_hex(16)
            made_new = True
            try:
                os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w") as f:
                    f.write(salt)
            except OSError:
                salt = ""
                self._undo_salt_unsaved = True   # Health says so: answers kept under an earlier secret can't be taken back either
        else:
            try:
                if os.stat(path).st_mode & 0o077:
                    os.chmod(path, 0o600)   # private to this account, whatever a restore or a copy did to it
            except OSError:
                pass
        self._undo_salt = salt
        sid = hashlib.sha256(bytes.fromhex(salt)).hexdigest()[:8] if salt else ""
        self._undo_salt_id = sid
        saved = getattr(self, "_undo_salt_id_saved", "")
        if salt and saved and saved != sid and not getattr(self, "undo_lost_at", 0):
            self.undo_lost_at = time.time()
            self.note("The secret that goes with your saved answers was " + ("damaged" if damaged else "missing" if made_new else "different")
                      + " when SpamGuard started, so answers given before now can't be taken back (new ones can).")
        return bytes.fromhex(salt) if salt else None

    @staticmethod
    def _undo_raw(packet, sender, text) -> bytes:
        return (str(packet or "") or f"{sender}|{text}").encode("utf-8", "replace")

    @staticmethod
    def _undo_key_legacy(packet, sender, text) -> str:
        """The unsalted key used before 6.62.0. Still looked up, so answers given before the update can be taken
        back; nothing new is saved under it (unless the salt file cannot be written)."""
        return "u" + hashlib.sha1(SpamGuard._undo_raw(packet, sender, text), usedforsecurity=False).hexdigest()[:15]

    def _undo_key(self, packet, sender, text) -> str:
        """The key an answer's effects are kept under: a short keyed hash, so no message text is ever saved and
        a copy of the saved data alone cannot confirm a guessed message. Pseudonymous, not anonymous."""
        salt = self.undo_salt
        if not salt:
            return self._undo_key_legacy(packet, sender, text)
        return "u" + hmac.new(salt, self._undo_raw(packet, sender, text), hashlib.sha256).hexdigest()[:15]

    def _undo_did(self, key: str, legacy: Optional[str] = None) -> dict:
        """What the answer under this key did. Falls back to the older unsalted key (answers given before 6.62.0
        age out after fourteen days), then to a block stamped with the answer, so taking it back still works
        after the saved record has been trimmed."""
        for k in (key, legacy):
            did = self.verdict_done.get(k) if k else None
            if did:
                return did
        for bk, b in self.blocks.items():
            if b.get("answer") in (key, legacy) and b.get("answer") and b.get("source") in ("manual", "botmark"):
                return {"block": bk}
        return {}

    def _undo_remember(self, key: str, did: dict, block: Optional[str] = None):
        if block and block in self.blocks:
            self.blocks[block]["answer"] = key
        did = dict(did, t=time.time())
        self.verdict_done.pop(key, None)
        self.verdict_done[key] = did
        while len(self.verdict_done) > self.UNDO_KEEP:
            self.verdict_done.pop(next(iter(self.verdict_done)))

    def _undo_view(self, m: dict, label) -> Optional[dict]:
        """What taking back the answer on a message would lift, and what would stay. A reading only."""
        if not label:
            return None
        did = self._undo_did(self._undo_key(m.get("packet"), m.get("sender"), m.get("text")),
                             self._undo_key_legacy(m.get("packet"), m.get("sender"), m.get("text")))
        lift, stays = [], []
        bk = did.get("block")
        b = self.blocks.get(bk) if bk else None
        if b and b.get("source") in ("manual", "botmark"):
            lift.append(self.describe(b))
        caught = self.blocks.get(m.get("caught_by")) if m.get("caught_by") else None
        if caught and m.get("caught_by") != bk:
            stays.append(self.describe(caught))
        return {"lift": lift[:3], "trust": did.get("let_in") if did.get("let_in") in self.allow_senders else None, "stays": stays[:3]}

    def _q_evidence(self, r: dict) -> dict:
        """Short facts for and against a message being spam, from what is already known about it (nothing new is
        measured here). Shown on the incident screen so an answer can be weighed."""
        pro, con = [], []
        if r.get("copies", 1) > 1:
            pro.append(f"{r['copies']} copies from {r.get('senders', 1)} name{'' if r.get('senders', 1) == 1 else 's'}")
        if r.get("matched"):
            pro.append("It matched one of SpamGuard's blocks")
        if r.get("spammer"):
            pro.append("This name has had repeated messages held this week")
        rt = r.get("route") or {}
        if (rt.get("spam", 0) + rt.get("spoof", 0)) > 0:
            pro.append("Other unknown names sent spam the same way")
        if r.get("copy"):
            pro.append("The name looks like a copy of another")
        if r.get("replay_watch"):
            pro.append("Possible replay of an earlier message")
        if r.get("like"):
            pro.append("A reworded copy of a message you marked spam")
        if r.get("label") == "spam":
            pro.append("You marked it spam")
        if r.get("known"):
            con.append("A name SpamGuard knows from genuine messages")
        if r.get("identity") == "signed":
            con.append("Signed by the key tied to this name")
        if rt.get("known", 0) > 0:
            con.append("Known people used the same route")
        if r.get("reaction"):
            con.append("An emoji reaction, not a repeat")
        if r.get("label") == "not_spam":
            con.append("You said it was not spam")
        if r.get("not_passed"):
            con.append("openHop stopped it for its own reasons, not SpamGuard")
        return {"for": pro, "against": con}

    def _q_incidents(self, rows: list, over: Optional[list] = None, find_group=None, over_capped: bool = False) -> None:
        """Join rows into incidents: similar messages, and the unknown names that sent them. A name SpamGuard knows
        never joins two incidents together, so a genuine person can't pull unrelated messages into one. Only
        for display and answering together: nothing is held or blocked because of it."""
        parent = list(range(len(rows)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        def join(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[max(ra, rb)] = min(ra, rb)
        first_group, first_name = {}, {}
        for i, r in enumerate(rows):
            join(i, first_group.setdefault(r["group"], i))
            if r.get("known") or r.get("status") == "genuine":
                continue
            for n in r["_all"]:
                if n not in ("?", "Unknown"):
                    join(i, first_name.setdefault(n, i))
        comp: dict = {}
        for i, r in enumerate(rows):
            comp.setdefault(find(i), []).append(r)
        # messages past the row limit that would belong to an incident: counted, never listed
        more: collections.Counter = collections.Counter()
        if over and find_group:
            by_group = {r["group"]: find(i) for i, r in enumerate(rows)}
            by_name = {}
            for i, r in enumerate(rows):
                if not (r.get("known") or r.get("status") == "genuine"):
                    for n in r["_all"]:
                        by_name.setdefault(n, find(i))
            for m, st in over:
                gid = find_group(m)
                root = by_group.get(gid) if gid is not None else None
                n = m.get("sender")
                if root is None and n not in (None, "?", "Unknown") and not m.get("known") and st != "genuine":
                    root = by_name.get(n)
                if root is not None:
                    more[root] += 1
        for root, members in comp.items():
            names, chans, hops, status = set(), set(), collections.Counter(), collections.Counter()
            for r in members:
                names |= r["_all"]
                if r.get("channel"):
                    chans.add(r["channel"])
                if r.get("first_hop"):
                    hops[r["first_hop"]] += r["copies"]
                status[r["status"]] += 1
            tss = [r["ts"] or 0 for r in members]
            info = {"incident": min(r["group"] for r in members), "incident_rows": len(members),
                    "incident_messages": sum(r["copies"] for r in members), "incident_names": len(names),
                    "incident_first": min(tss), "incident_last": max(tss), "incident_channels": sorted(chans)[:4],
                    "incident_hops": hops.most_common(3), "incident_status": dict(status),
                    "incident_kinds": len({r["group"] for r in members}), "incident_more": more.get(root, 0),
                    "incident_more_capped": bool(over_capped)}
            # what your earlier answers on all the names here add up to (counts only, no names)
            mk = [m_ for m_ in (self._marks_of(n) for n in names if n and n != "?") if m_]
            if mk:
                info["incident_marks"] = {"names": len(mk), "spam": sum(m_["spam"] for m_ in mk), "genuine": sum(m_["genuine"] for m_ in mk),
                                          "mixed": sum(1 for m_ in mk if m_["mixed"])}
            here = [r.get("label") for r in members if r.get("label")]
            if here:   # answers on exactly these messages, apart from answers on the same names elsewhere
                info["incident_here"] = {"spam": sum(1 for x in here if x == "spam"), "genuine": sum(1 for x in here if x == "not_spam")}
            camp = self._incident_campaign(names)
            for r in members:
                r.update(info)
                if camp:
                    r["campaign"] = dict(camp)
        # how much of the list each campaign covers
        cov: dict = {}
        for r in rows:
            c = r.get("campaign")
            if c:
                e = cov.setdefault(c["id"], {"incidents": set(), "messages": 0})
                e["incidents"].add(r["incident"])
                e["messages"] += r["copies"]
        for r in rows:
            c = r.get("campaign")
            if c:
                c["incidents"], c["messages"] = len(cov[c["id"]]["incidents"]), cov[c["id"]]["messages"]
        for r in rows:
            r.pop("_all", None)

    def _incident_campaign(self, names: set) -> Optional[dict]:
        """The campaign link group an incident's names belong to, if any: the strong group with most names in
        common, else a weak (repeater-only) one. Groups you set aside never appear here. Reading only."""
        best, key = None, None
        for g in self._campaign_groups():
            shared = len(names & set(g.get("all_names") or ()))
            if not shared:
                continue
            k = (g["strong"], shared)
            if key is None or k > key:
                best, key = g, k
        if not best:
            return None
        return {"id": best["id"], "strong": bool(best["strong"]), "reasons": [x["text"] for x in best["reasons"][:3]],
                "campaigns": len(best["campaigns"]), "names": best["name_count"], "shared": key[1]}

    def to_review(self) -> int:
        """How many messages are waiting for your answer (worked out at most once a minute)."""
        at, n = getattr(self, "_review_count", (0, 0))
        if time.time() - at > 60:
            try:
                n = self.quarantine({"status": "review", "limit": 20})["counts"]["review"]
                self._review_count_failed = None
            except Exception as e:   # keep the last good count, and say it couldn't be refreshed
                if not getattr(self, "_review_count_failed", None):
                    log.warning("Couldn't count the messages to review: %s", e)
                self._review_count_failed = time.time()
            self._review_count = (time.time(), n)
        return n

    def give_verdict(self, body: dict) -> dict:
        """Your answer on one message: spam, not spam, or take the answer back. You give the answer and SpamGuard
        chooses what to do about it, and says what it did."""
        if not isinstance(body, dict) or body.get("verdict") not in ("spam", "not_spam", "spoofed", "bot", "none"):
            raise ValueError("Say whether the message is spam or not")
        if body.get("verdict") == "not_spam" and body.get("trust") not in (None, "none", "channel", "everywhere"):
            raise ValueError("Trust the name nowhere, on this channel, or everywhere")
        v, status = body["verdict"], body.get("status")
        sender, text = str(body.get("sender") or ""), str(body.get("text") or "")
        item = {k: body.get(k) for k in ("sender", "text", "path", "packet", "channel")}
        doubt = None if body.get("confirm") else self._mark_doubt(v, sender, text, body)
        if doubt:
            # The answer goes against strong evidence: ask once before acting on it (a slip of the finger is easy).
            return {"ok": False, "confirm": doubt}
        if v == "spam" and text:
            self.spam_texts[self._text_print(text)] = time.time()
            while len(self.spam_texts) > 3000:
                self.spam_texts.pop(next(iter(self.spam_texts)))
        key = self._undo_key(body.get("packet"), sender, text)
        legacy = self._undo_key_legacy(body.get("packet"), sender, text)
        self._review_count = (0, 0)
        did = dict(self._undo_did(key, legacy))
        # Taking an answer back is two steps (lift the block, stop trusting the name), and it is not all-or-nothing:
        # each step is tried on its own, and whatever could not be done stays on record for the next try.
        left, failed = dict(did), []
        if did.get("block"):
            if (self.blocks.get(did["block"]) or {}).get("source") in ("manual", "botmark"):
                try:
                    self.action("unblock", {"key": did["block"]})
                    left.pop("block", None)
                except Exception:
                    failed.append("the block")
            else:
                left.pop("block", None)   # already gone, or no longer this answer's: nothing to lift
        if did.get("let_in"):
            try:
                self.action("unallow_sender", {"sender": did["let_in"]})
                left.pop("let_in", None)
            except Exception:
                failed.append("the trust")
        for k in (key, legacy):
            self.verdict_done.pop(k, None)
        if failed:
            self.verdict_done[key] = dict(left, t=float(did.get("t") or time.time()))
            return {"ok": False, "partial": True,
                    "message": "Part of that could not be taken back (" + " and ".join(failed) + "). Nothing else was changed: try again to finish it."}
        if v == "none":
            self.action("label", dict(item, label="none"))
            return {"ok": True, "message": "Answer taken back" + (", and what it did was undone." if did else ".")}
        if v == "bot":
            return self._bot_verdict(item, key)
        if v == "spoofed":
            b2 = dict(item)
            msg = self.action("spoofed", b2).get("message", "")
            did = {"block": b2["_held"]} if b2.get("_held") else {}
            if did:
                self._undo_remember(key, did, did["block"])
            return {"ok": True, "message": msg.rstrip(".") + ".", "undo": True}
        msg = self.action("label", dict(item, label=v)).get("message", "").split(". Labels are kept")[0].split(". Turn on the evidence")[0]
        msg = msg.replace("Labelled as spam", "Marked as spam").replace("Labelled as fine", "Marked as not spam")
        did = {}
        if sender and v in ("spam", "not_spam"):
            mc = self.mark_counts.setdefault(sender, [0, 0, 0.0])
            mc[0 if v == "spam" else 1] += 1
            mc[2] = time.time()
            self.mark_counts[sender] = self.mark_counts.pop(sender)   # most recently marked last (kept when trimming)
        if v == "spam" and sender and (sender in self.allow_senders or sender in self.trust_on):
            # Spam under a trusted name: that trust was a mistake, or someone is using the name. Either way it
            # stops; People still shows them, and marking one of their messages not spam trusts them again.
            self.allow_senders.discard(sender)
            self.trust_on.pop(sender, None)
            self.note(f"'{sender}' is no longer trusted: you marked one of their messages as spam")
            msg += f". '{sender}' is no longer trusted"
        if v == "spam" and status in ("letthrough", "genuine") and sender not in self.allow_senders and not self.is_known(sender):
            had, t0 = set(self.blocks), time.time()
            try:
                self.action("mark_spam", dict(item))
                new = [k for k, b in self.blocks.items() if k not in had or (b.get("source") == "manual" and b["created"] >= t0)]
                if new:
                    did["block"] = new[0]
                    msg += ". Copies of it are now stopped"
            except ValueError:
                pass   # too short to block by its words: the answer is still recorded
        elif v == "spam" and status in ("held", "stopped") and sender not in self.allow_senders and not self.is_known(sender) \
                and (self.blocks.get(str(body.get("matched") or "")) or {}).get("kind") not in ("text", "words", "repeat", "burst"):
            # Held, but by something that only lasts a while (a repeater or route block): its words are held as well,
            # so the answer still counts once that block has gone.
            had, t0 = set(self.blocks), time.time()
            try:
                self.action("mark_spam", dict(item, _quiet_label=True))
                new = [k for k, b in self.blocks.items() if k not in had or (b.get("source") == "manual" and b["created"] >= t0)]
                if new:
                    did["block"] = new[0]
                    msg += ". Copies of it will be stopped after the block holding it now has gone"
            except ValueError:
                pass
        elif v == "not_spam" and status in ("held", "stopped") and sender:
            self._day_bump(time.time(), "rl")   # you let a held message's sender in
            fresh = sender not in self.allow_senders and not self.trusted_here(sender, body.get("channel") or "Public")
            trust = body.get("trust") or "channel"
            msg += ". " + self.action("not_spam", dict(item, matched=body.get("matched"), trust=trust)).get("message", "")
            msg += " That message was already stopped, so it can't be sent again."
            if fresh and trust != "none":
                did["let_in"] = sender
        elif v == "not_spam" and sender and body.get("trust") in ("channel", "everywhere"):
            fresh = sender not in self.allow_senders and not self.trusted_here(sender, body.get("channel") or "Public")
            msg += ". " + self._grant_trust(sender, body.get("channel"), body["trust"])
            if fresh:
                did["let_in"] = sender
        if did:
            self._undo_remember(key, did, did.get("block"))
        return {"ok": True, "message": msg.rstrip(".") + ".", "undo": True}

    def _grant_trust(self, sender: str, channel: Optional[str], how: str) -> str:
        """Let a name through: on one channel, or everywhere. A separate choice from saying a message was fine."""
        ch = channel if channel in self.cfg["channels"] else None
        if how == "everywhere" or not ch:
            self.allow_senders.add(sender)
            return f"'{sender}' is now trusted everywhere."
        self.trust_on.setdefault(sender, {})[ch] = time.time()
        return f"'{sender}' is now trusted on {ch}."

    BOT_MARK_DAYS = 7

    def _bot_verdict(self, item: dict, key: str) -> dict:
        """Your answer: this name is a bot. Not spam, so its words aren't blocked from anyone else and it doesn't
        teach the spam checks. On a channel that blocks spam, that one name is held there for a week; bot-safe and
        Count only channels leave bots alone, so nothing else changes there."""
        sender = str(item.get("sender") or "")
        if not sender or sender in ("?", "Unknown"):
            raise ValueError("Which name is the bot?")
        ch = item.get("channel") if item.get("channel") in self.cfg["channels"] else "Public"
        self.action("label", dict(item, label="bot"))
        if ch in self.watch_channels or ch in self.botsafe_channels:
            how = "Count only" if ch in self.watch_channels else "bot-safe"
            return {"ok": True, "undo": True, "message": f"Marked '{sender}' as a bot. {ch} is {how}, so bots are left alone there."}
        if (self.trust_on.get(sender) or {}).pop(ch, None) is not None and not self.trust_on.get(sender):
            self.trust_on.pop(sender, None)
        bk = "botmark:" + hashlib.sha1(f"{sender}|{ch}".encode(), usedforsecurity=False).hexdigest()[:10]
        self.suppressed.pop(bk, None)
        self._add_block(bk, "burst", sender, "You marked this name as a bot", "botmark", channel=ch,
                        ttl=self.BOT_MARK_DAYS * 86400, from_ts=time.time())
        self._undo_remember(key, {"block": bk}, bk)
        self._important = self.sync_pending = self._urgent_sync = True
        self.note(f"'{sender[:24]}' marked as a bot: held on {ch} for a week")
        return {"ok": True, "undo": True,
                "message": f"Marked '{sender}' as a bot: it is held on {ch} for a week. Its words aren't blocked for anyone "
                           f"else. To let bots through on {ch}, choose Bot-safe for it; to let this one through, trust it."}

    @staticmethod
    def _text_print(text: str) -> str:
        """A message's words, for spotting the same text again (case, spacing and punctuation ignored)."""
        return hashlib.sha1(" ".join(re.findall(r"\w+", text.casefold()))[:120].encode(), usedforsecurity=False).hexdigest()[:16]

    def _mark_doubt(self, v: str, sender: str, text: str, body: dict) -> Optional[str]:
        """A question to ask before acting on an answer that goes against strong evidence, or None."""
        mc = self.mark_counts.get(sender) or [0, 0, 0.0]
        if v == "not_spam":
            b = self.blocks.get(str(body.get("matched") or "")) or {}
            if text and self._text_print(text) in self.spam_texts:
                return "You marked this same message as spam before. Mark it as not spam anyway?"
            if mc[0]:
                return (f"You've marked {mc[0]} of {sender}'s messages as spam before. "
                        "Mark this one as not spam anyway?")
            if b.get("source") in ("campaign", "linkhost") and b.get("kind") in ("text", "words", "links"):
                return ("This message is part of a campaign SpamGuard saw from several names. "
                        "Mark it as not spam anyway?")
            if b.get("kind") == "imposter" and b.get("source") == "spoof":
                return (f"SpamGuard thinks this was someone else using the name {sender}: it came from a direction "
                        "and a device they don't normally use. Mark it as not spam and trust the name anyway?")
        elif v == "spam" and sender:
            if mc[1] >= 2:
                return f"You've marked {mc[1]} of {sender}'s messages as not spam before. Mark this one as spam anyway?"
            k = self.known.get(sender)
            if k and self.is_known(sender) and int(k[2] or 0) >= 30 and time.time() - float(k[0] or time.time()) >= 14 * 86400:
                return (f"{sender} has sent {int(k[2])} messages over {int((time.time() - float(k[0])) // 86400)} days. "
                        "If someone is using their name, answer 'Spoofed' instead. Mark as spam anyway?")
        return None

    def messages_for(self, body: dict) -> dict:
        """The spam behind a point on the map (route codes), or everything from a repeat spammer (names)."""
        if not body.get("codes") and not body.get("names"):
            raise ValueError("Which repeater or sender?")
        r = self.quarantine({"codes": body.get("codes"), "names": body.get("names"), "days": 7, "group": False,
                             "limit": 150})
        return {"source": r["source"], "total": r["shown"],
                "messages": [{"ts": x["ts"], "sender": x["sender"], "text": x["text"][:200], "path": x["path"],
                              "channel": x["channel"], "caught": x["status"] == "stopped"} for x in r["rows"]]}

    def spam_senders(self, spammers: dict, links: dict, cut24: float, cut7: float,
                     distrust: frozenset = frozenset()) -> tuple:
        """Where each repeat spammer is heard from. Names that carried on each other's repeat count are one
        sender. Every message they sent counts here (not only the copies held), because it is where they
        are that matters, not what they said. A sender heard first by several repeaters is shown as one
        area: the middle of those repeaters, with a radius reaching most of them. They are probably
        somewhere all of them can hear."""
        parent: dict[str, str] = {}

        def root(n):
            while parent.get(n, n) != n:
                n = parent[n]
            return n
        for n, after in links.items():
            for a in after:
                if a in spammers or n in spammers:
                    parent[root(a)] = root(n)
        groups: dict[str, list] = {}
        for n in spammers:
            groups.setdefault(root(n), []).append(n)
        out, unplaced = [], 0
        for head, names in groups.items():
            pts: dict[str, list] = {}
            n7 = n1 = 0
            for name in names:
                for pk, days in spammers[name].items():
                    c7 = sum(v for k, v in days.items() if float(k) >= cut7 - 86400)
                    c1 = sum(v for k, v in days.items() if float(k) >= cut24 - 86400)
                    if not c7:
                        continue
                    n7 += c7
                    n1 += c1
                    r = self.resolve_path(pk.split(">"), distrust)
                    if not r or not r.get("sure"):
                        continue
                    p = pts.setdefault(r["key"], [r["lat"], r["lon"], 0, r["name"] or "", r["code"], r["kind"]])
                    p[2] += c7
            if n7 < self.SENDER_MIN_MESSAGES:
                continue
            if not pts:
                unplaced += 1
                continue
            ps = sorted(pts.values(), key=lambda p: -p[2])
            c = self._geomedian([(p[0], p[1], p[2]) for p in ps]) if len(ps) > 1 else (ps[0][0], ps[0][1])
            # reach most of the repeaters, weighted by how often each heard them first
            ds = sorted((self._km(c, (p[0], p[1])), p[2]) for p in ps)
            acc, need, radius = 0, 0.8 * sum(w for _, w in ds), 0.0
            for d, w in ds:
                acc += w
                radius = d
                if acc >= need:
                    break
            names_sorted = sorted(names, key=lambda x: -sum(sum(d.values()) for d in spammers[x].values()))
            out.append({"key": "sender:" + hashlib.sha1(head.encode(), usedforsecurity=False).hexdigest()[:8],
                        "names": names_sorted[:5], "lat": c[0], "lon": c[1],
                        # within hearing of the repeaters that heard them first, not just between them
                        "radius_km": round(min(max(radius, 3.0, min(self.reach_km(k) for k in pts)), self.AREA_KM), 1),
                        "d7": n7, "d1": n1,
                        "repeaters": [{"name": p[3], "code": p[4], "n": p[2], "lat": p[0], "lon": p[1],
                                       "kind": p[5]} for p in ps[:6]],
                        "spread": len(ps) > 1 and ds[-1][0] > 2 * self.AREA_KM})
        out.sort(key=lambda x: -x["d7"])
        return out[:12], unplaced

    def attribution(self, e: dict, seconds=None) -> dict:
        """How far a map entry can be pinned on one repeater: confirmed, probable, ambiguous or unresolved. A one-byte
        code is shared by many repeaters, so a match on the code alone proves nothing. Confirmed needs the repeater
        after it to agree and no other repeater heard here to share the code. Where several could have handed the
        spam on, the answer is ambiguous and the entry names none of them. For the map only: it never feeds a block,
        a rule or any repeater's standing. Missing adverts are not evidence against a candidate."""
        code, kind = e.get("code") or "", e.get("kind")
        sh = e.get("shared") or {}
        others = int(sh.get("others") or 0)
        sec = list(seconds) if seconds else list(e.get("seconds") or [])
        cc = e.get("code_check") if kind == "area" else self.code_check(code, sec)
        cc = cc or {}
        names = [n for n in (cc.get("names") or []) if n][:6]
        if kind == "area":
            return {"state": "unresolved", "why": "The first repeater is not on any list: this is the area the sender must be in, not a repeater.",
                    "code": code, "candidates": []}
        if kind != "id" or e.get("exact", 0) < e.get("d7", 0) / 2:
            return {"state": "unresolved", "why": "Placed from distances alone, so no repeater is named.", "code": code, "candidates": []}
        if cc.get("verdict") in ("made_up", "unlisted"):
            return {"state": "unresolved", "why": "No repeater using this code has been seen next to the repeaters the spam was handed to.",
                    "code": code, "candidates": names}
        if not others:
            return {"state": "confirmed", "why": "The repeater after it agrees, and no other repeater heard here uses this code.",
                    "code": code, "candidates": []}
        nxt = cc.get("next_to") or []
        if cc.get("verdict") == "next" and len(nxt) == 1:
            return {"state": "probable", "why": f"{others} other repeater{'s' if others != 1 else ''} heard here use{'' if others != 1 else 's'} this code, "
                    "but only this one has been seen next to the repeaters the spam was handed to.", "code": code, "candidates": names}
        cands = [dict({k: v for k, v in c.items() if k != "first_heard"},
                      late=bool(c.get("first_heard") and e.get("last") and c["first_heard"] > float(e["last"])))
                 for c in (cc.get("cands") or [])]
        res = {"state": "ambiguous", "why": f"{others + 1} repeaters heard here use this code and the route does not tell them apart.",
               "code": code, "candidates": [n["name"] for n in nxt] or names, "cands": cands,
               "cands_total": int(cc.get("cands_total") or 0)}
        if self.cfg.get("route_narrowing"):
            # Experimental: say how much independent support each possible repeater has. Still a list of possibilities, never a verdict.
            for c in cands:
                signs = []
                if c.get("next"):
                    signs.append("seen next to the repeaters the spam was handed to")
                if (c.get("loc") or {}).get("state") == "steady":
                    signs.append("location steady")
                if not c.get("late"):
                    signs.append("heard here before the spam")
                c["signs"] = signs
            cands.sort(key=lambda c: -len(c["signs"]))
            res["narrowed"] = bool(cands) and (len(cands) < 2 or len(cands[0]["signs"]) > len(cands[1]["signs"]))
        return res

    def code_share(self, code: str, key: Optional[str] = None, now: Optional[float] = None, settled: bool = False) -> dict:
        """Other repeaters heard here (in adverts, or in openHop's list) whose ID starts with this route
        code, and how many of them have no location, so the map can say when a pin could be one of
        several. Only repeaters this one has heard count: a short code is shared by many repeaters
        across the country, but only those in radio range could have carried the spam. Works offline."""
        if not code or code == "DIRECT":
            return {"others": 0, "unlocated": 0}
        now = time.time() if now is None else now
        code = code.upper()
        heard = {k for k, t in list(self.node_ids.items()) if t > now - self.NODE_ID_WINDOW and k.startswith(code)
                 and not (settled and self.node_first.get(k, 0) > now - self.NODE_SETTLE)}
        heard |= {str(r.get("key") or "") for r in list(self.repeaters.get("list") or [])
                  if str(r.get("key") or "").startswith(code)
                  and not (settled and self.node_first.get(str(r.get("key") or ""), 0) > now - self.NODE_SETTLE)}
        heard.discard("")
        if key:
            heard.discard(key)
        located = {r["key"] for r in self._cands(code)}
        return {"others": len(heard), "unlocated": len(heard - located)}

    def rule_ceiling(self) -> int:
        """The most rules SpamGuard writes: the setting, but never outside 20..500 even if the config file says so."""
        try:
            v = int(self.cfg["max_total_rules"])
        except (TypeError, ValueError):
            v = int(DEFAULT_CONFIG["max_total_rules"])
        return max(20, min(500, v))

    NODE_SETTLE = 6 * 3600   # a repeater's adverts heard this long before it can make a code look shared for blocking

    def code_confidence(self, code: str, settled: bool = False) -> str:
        """How surely a route code points at one repeater: "confirmed" (exactly one repeater heard here has
        it), "probable" (none heard, so the code is only known from routes) or "ambiguous" (two or more
        repeaters heard here share it). settled: leave out repeaters first heard in the last few hours, so a
        burst of made-up repeater adverts can't make a code look shared just before spam comes through it."""
        n = self.code_share(code, settled=settled)["others"]
        return "ambiguous" if n >= 2 else "confirmed" if n == 1 else "probable"

    def repeaters_for(self, hop: str) -> list:
        """Repeaters openHop has heard adverts from whose key starts with this route code.
        Short codes are shared by many repeaters, so this can be several."""
        if not hop or hop == "DIRECT":
            return []
        out = [r for r in self.repeaters["list"] if r["key"].startswith(hop)]
        return sorted(out, key=lambda r: -r["seen"])[:6]

    def _public_reps_path(self) -> str:
        st = self.cfg.get("state_file") or self.file_cfg.get("state_file", DEFAULT_CONFIG["state_file"])
        return os.path.join(os.path.dirname(st), "public-repeaters.json")

    def _load_public_reps(self):
        try:
            with open(self._public_reps_path()) as f:
                d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get("list"), list):
                self.public_reps = {"ts": float(d.get("ts") or 0), "list": d["list"], "error": None}
        except Exception:
            pass

    @staticmethod
    def _iso_ts(v) -> float:
        """Seconds since 1970 from the map's ISO dates, or 0 if missing or nonsense (nodes with no clock send 1970)."""
        if isinstance(v, (int, float)):
            t = float(v) / (1000 if v > 1e11 else 1)
        elif isinstance(v, str):
            try:
                t = float(calendar.timegm(time.strptime(v[:19], "%Y-%m-%dT%H:%M:%S")))
            except (ValueError, OverflowError):
                return 0.0
        else:
            return 0.0
        return t if 1577836800 <= t <= time.time() + 86400 else 0.0   # 2020 .. tomorrow

    @staticmethod
    def _same_radio(params, radio: Optional[dict]) -> bool:
        """False only when both sides say which radio settings they use and they can't hear each other."""
        if not isinstance(params, dict) or not radio:
            return True
        def num(x):
            try:
                return float(x)
            except (TypeError, ValueError):
                return None
        mf, nf = num(radio.get("frequency")), num(params.get("freq"))
        mb, nb = num(radio.get("bandwidth")), num(params.get("bw"))
        ms, ns = num(radio.get("spreading_factor")), num(params.get("sf"))
        if mf and mf > 1e5:
            mf /= 1e6                     # Hz -> MHz
        if mb and mb > 1000:
            mb /= 1000                    # Hz -> kHz
        if mf and nf and abs(mf - nf) > 0.05:
            return False
        if mb and nb and abs(mb - nb) > 0.5:
            return False
        if ms and ns and ms != ns:
            return False
        return True

    @staticmethod
    def parse_public_map(nodes, me: Optional[dict] = None, radius_km: float = 600,
                         radio: Optional[dict] = None, max_age_days: float = 90) -> list:
        """Repeaters (type 2) with a location from the public MeshCore map's node list: near us, on our
        radio settings and heard from in the last few months. One odd entry never spoils the rest."""
        if isinstance(nodes, dict):
            nodes = nodes.get("nodes") or nodes.get("data") or []
        out = []
        here = (float(me["lat"]), float(me["lon"])) if me and me.get("lat") is not None and me.get("lon") is not None else None
        oldest = time.time() - max_age_days * 86400
        for n in nodes if isinstance(nodes, list) else []:
            try:
                if not isinstance(n, dict) or str(n.get("type")) != "2":
                    continue
                key = str(n.get("public_key") or "").upper()
                lat, lon = n.get("lat", n.get("adv_lat")), n.get("lon", n.get("adv_lon"))
                if not re.fullmatch(r"[0-9A-F]{8,64}", key) or not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
                    continue
                if not (lat or lon) or abs(lat) > 90 or abs(lon) > 180:
                    continue
                if here and SpamGuard._km(here, (lat, lon)) > radius_km:
                    continue
                if not SpamGuard._same_radio(n.get("params"), radio):
                    continue
                seen = SpamGuard._iso_ts(n.get("last_advert")) or SpamGuard._iso_ts(n.get("updated_date"))
                if seen and seen < oldest:
                    continue
                out.append({"key": key, "name": str(n.get("adv_name") or "")[:40], "lat": float(lat), "lon": float(lon),
                            "seen": seen, "src": "map"})
            except Exception:
                continue
        return out

    # ---- what each protection level would have done, replayed from the evidence log
    PREVIEW_EVERY = 86400          # once a day
    PREVIEW_SPAN = 2 * 86400       # over the last two days
    PREVIEW_MIN_MESSAGES = 200     # fewer than this and a suggestion would be guesswork
    PREVIEW_FIRM_MARKS = 5         # until you have marked this many messages, the suggestion is an early guess...
    PREVIEW_EARLY_CAP = 70         # ...and never tougher than this

    def refresh_level_preview(self, force: bool = False):
        """Once a day, in the background at low priority: replay the last two days of the evidence log at
        each protection level, so the page can say what each level would have held. Nothing is changed."""
        if self._preview_busy or self.evidence is None or getattr(self, "standby", None) \
                or not self.cfg.get("level_preview", True):
            return
        now = time.time()
        if not force and now - self._preview_tried < self.PREVIEW_EVERY:
            return
        script = os.path.join(HERE, "replay.py")
        if not os.path.exists(script):
            return
        self._preview_tried = now
        self.evidence.flush(force=True)
        first_day = time.strftime("%Y-%m-%d", time.localtime(now - self.PREVIEW_SPAN - 86400))
        files = [f for f in self.evidence.files() if os.path.basename(f)[:10] >= first_day]
        if not files:
            return
        c = self.cfg
        # Only channels a replay can read without their keys: Public and hashtag channels. Private channel
        # keys never leave SpamGuard, so those messages are left out rather than misread.
        readable = [n for n, k in c["channels"].items() if n.startswith("#") or k == PUBLIC_CHANNEL_KEY]
        # your own settings, apart from the ones the level sets, and your exceptions: never keys or tokens
        base = {k: c[k] for k in profile_keys() if k in c and k not in PRESETS["balanced"]}
        base.update({"allow_hops": sorted(self.allow_hops), "allow_senders": sorted(self.allow_senders),
                     "allow_texts": sorted(self.allow_texts), "hashtag_channels": list(c.get("hashtag_channels") or [])})
        self._preview_busy = True

        def work():
            import tempfile
            folder = tempfile.mkdtemp(prefix="sg-preview-")
            started = time.time()
            try:
                path = os.path.join(folder, "base.json")
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(base, f)
                cmd = [sys.executable, script, "--levels", ",".join(map(str, PREVIEW_LEVELS)), "--json",
                       "--since", str(int(now - self.PREVIEW_SPAN)), "--base", path,
                       "--only-channels", ",".join(readable), *files]
                if shutil.which("nice"):
                    cmd = ["nice", "-n", "19", *cmd]   # the radio's work always comes first
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800, cwd=folder)
                if r.returncode != 0:
                    raise RuntimeError((r.stderr or "").strip().splitlines()[-1:] or "replay failed")
                rep = json.loads(r.stdout.strip().splitlines()[-1])
                rep["ran"], rep["took"] = time.time(), round(time.time() - started)
                rep["suggested"] = suggest_level(rep)
                with self.lock:
                    self.level_preview = rep
                    self._save_state(force=True)
            except Exception as e:
                log.warning("Could not work out what each protection level would do: %s", e)
                with self.lock:
                    self.level_preview = dict(self.level_preview or {}, error="It couldn't be worked out this time. "
                                              "It will try again tomorrow.", failed=time.time())
            finally:
                shutil.rmtree(folder, ignore_errors=True)
                self._preview_busy = False

        threading.Thread(target=work, daemon=True, name="level-preview").start()

    def label_of(self, m: dict) -> Optional[str]:
        return self.labels.get(str(m.get("packet") or "")) or self.labels.get(f"{m.get('sender', '')}|{m.get('text', '')}")

    def preview_summary(self) -> dict:
        p = self.level_preview or {}
        marked = len(self.labels)
        out = {"running": bool(self._preview_busy), "enabled": self.evidence is not None,
               "switched_on": bool(self.cfg.get("level_preview", True)), "marked": marked,
               "ran": p.get("ran"), "error": p.get("error") if (p.get("failed") or 0) > (p.get("ran") or 0) else None,
               "route_auto": bool(self.cfg.get("route_auto")),
               "source_holds": self.cfg.get("source_holds") in ("watch", "on") and bool(self.cfg.get("floodguard"))}
        if p.get("levels"):
            out.update({k: p.get(k) for k in ("from", "to", "messages", "skipped", "labelled_spam", "labelled_fine", "took")})
            # your marks show straight away, not only after the next daily run
            out["levels"] = [dict(lv, check_items=[dict(m, label=self.label_of(m)) for m in lv.get("check_items") or []])
                             for lv in p["levels"]]
            sug = p.get("suggested")
            out["early"] = sug is not None and marked < self.PREVIEW_FIRM_MARKS
            out["suggested"] = min(sug, self.PREVIEW_EARLY_CAP) if out["early"] else sug
        return out

    def my_level_values(self) -> dict:
        """The values the level would set that you have set yourself (on the page or in the config file)."""
        return {k: self.settings.get(k, self.file_cfg.get(k)) for k in PRESETS["balanced"]
                if self.settings.get(k, self.file_cfg.get(k)) is not None}

    def refresh_public_map(self, force: bool = False):
        """Once a day, in the background, if switched on."""
        if not self.cfg.get("map_directory") or self._public_busy:
            return
        if not force and time.time() - self.public_reps["ts"] < 86400:
            return
        self._public_busy = True

        def work():
            try:
                req = urllib.request.Request(PUBLIC_MAP_URL, headers={"Accept": "application/json",
                                                                       "User-Agent": f"SpamGuard/{VERSION}"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    nodes = json.loads(r.read().decode("utf-8", "replace"))
                reps = self.parse_public_map(nodes, self.me, radio=self.radio)
                self.public_reps = {"ts": time.time(), "list": reps, "error": None}
                tmp = self._public_reps_path() + ".tmp"
                with open(tmp, "w") as f:
                    json.dump({"ts": self.public_reps["ts"], "list": reps}, f)
                os.replace(tmp, self._public_reps_path())
                log.info("Public MeshCore map: %d repeaters with a location nearby", len(reps))
            except Exception as e:
                self.public_reps["error"] = str(e)[:200]
                self.public_reps["ts"] = time.time() - 86400 + 3600  # try again in an hour
                log.info("Public MeshCore map not available: %s", e)
            finally:
                self._public_busy = False

        threading.Thread(target=work, daemon=True).start()

    def refresh_own_identities(self, force: bool = False):
        """This repeater's own companions (and room servers), from openHop, every 5 minutes. Their messages
        start here (no path), and SpamGuard leaves them alone."""
        now = time.time()
        if not force and now - getattr(self, "_own_checked", 0) < 300:
            return
        self._own_checked = now
        try:
            res = self._api("GET", "/api/identities", timeout=10)
            data = res.get("data", res) if isinstance(res, dict) else {}
        except Exception as e:
            log.debug("openHop identities not available: %s", e)
            return
        own: dict[str, dict] = {}
        for comp in data.get("configured_companions") or []:
            settings = comp.get("settings") or {}
            pk = str(comp.get("public_key") or "")
            for nm in {str(comp.get("name") or "").strip(), str(settings.get("node_name") or "").strip()}:
                if nm:
                    own[nm] = {"name": nm, "kind": "companion", "id": pk[:12].upper(), "hash": comp.get("hash")}
        for rs in data.get("configured") or []:
            settings = rs.get("settings") or {}
            pk = str(rs.get("public_key") or "")
            for nm in {str(rs.get("name") or "").strip(), str(settings.get("node_name") or "").strip()}:
                if nm:
                    own.setdefault(nm, {"name": nm, "kind": rs.get("type") or "room server", "id": pk[:12].upper(),
                                        "hash": rs.get("hash")})
        if set(own) != set(getattr(self, "own_names", {}) or {}):
            if own:
                self.note("This repeater's own companions: " + ", ".join(sorted(own)) + ". Their messages are never blocked.",
                          journal=False)
        self.own_names = own

    def own_summary(self) -> list[dict]:
        """One entry per own identity (its ID), with every name it goes by."""
        by: dict[str, dict] = {}
        for o in (getattr(self, "own_names", None) or {}).values():
            k = o.get("id") or o["name"]
            ent = by.setdefault(k, {"name": o["name"], "names": [], "kind": o.get("kind"), "id": o.get("id")})
            ent["names"].append(o["name"])
        for ent in by.values():
            ent["names"].sort()
            ent["name"] = " / ".join(ent["names"])
        return sorted(by.values(), key=lambda o: o["name"])

    def is_own(self, e) -> bool:
        """A message this repeater sent itself: it has no path, and the name is one of its own companions."""
        return getattr(e, "local", False) or (not e.path and e.sender in (getattr(self, "own_names", None) or {}))

    def _note_oh_adverts(self, rp: dict):
        """openHop's own advert limits (a token bucket per sender and a penalty box), from its config, and how
        many adverts they have stopped, from its statistics where this openHop has them."""
        if "advert_rate_limit" not in rp:
            self.oh_adverts = {"available": False}
            return
        rate, pen = rp.get("advert_rate_limit") or {}, rp.get("advert_penalty_box") or {}
        out = {"available": True, "on": bool(rate.get("enabled")), "penalty": bool(pen.get("enabled")),
               "per_hours": round(float(rate.get("refill_interval_seconds") or 36000) / 3600, 1),
               "burst": int(rate.get("bucket_capacity") or 2), "ts": time.time()}
        try:
            r = self._api("GET", "/api/advert_rate_limit_stats", timeout=10)
            d = r.get("data", r) if isinstance(r, dict) else {}
            stt = d.get("stats") or {}
            if isinstance(stt, dict) and "adverts_dropped" in stt:
                out.update(allowed=int(stt.get("adverts_allowed") or 0), dropped=int(stt.get("adverts_dropped") or 0),
                           penalties=len(d.get("active_penalties") or {}), tier=(d.get("adaptive") or {}).get("current_tier"))
        except Exception as e:
            log.debug("openHop advert statistics not available: %s", e)
        self.oh_adverts = out

    def _note_oh_mode(self, rp: dict):
        m = str((rp or {}).get("mode") or "").strip().lower()
        self.oh_mode = m if m in ("forward", "monitor", "no_tx") else None
        self.oh_mode_ts = self.oh_mode_ok = time.time()

    def oh_mode_now(self) -> Optional[str]:
        """openHop's mode if read in the last few minutes; an old reading isn't treated as current."""
        return self.oh_mode if time.time() - (getattr(self, "oh_mode_ok", None) or 0) <= OH_MODE_DUE else None

    def refresh_oh_mode(self):
        """openHop's own mode, every two minutes: when it isn't repeating, SpamGuard's blocks have nothing to stop."""
        if time.time() - self.oh_mode_ts < 120:
            return
        self.oh_mode_ts = time.time()
        try:
            st = self._api("GET", "/api/stats")
            st = st.get("data", st) if isinstance(st, dict) else {}
            self._note_oh_mode((st.get("config") or {}).get("repeater") or {})
        except Exception as e:
            log.debug("openHop mode not available: %s", e)

    def refresh_openhop_info(self, force: bool = False):
        """Radio settings (for airtime) and the repeater directory (for the map), at most every 30 min."""
        now = time.time()
        if not force and now - self.repeaters["ts"] < 1800:
            return
        self.repeaters["ts"] = now
        try:
            st = self._api("GET", "/api/stats")
            st = st.get("data", st) if isinstance(st, dict) else {}
            conf = st.get("config") or {}
            self.radio = dict(conf.get("radio") or {})
            rp = conf.get("repeater") or {}
            self._note_oh_mode(rp)
            self.me = {"name": conf.get("node_name") or rp.get("node_name") or st.get("site_name") or "", "hash": str(st.get("local_hash") or "").upper(),
                       "lat": rp.get("latitude"), "lon": rp.get("longitude")}
            self._note_oh_adverts(rp)
        except Exception as e:
            log.debug("openHop stats not available: %s", e)
        try:
            # Only how many regions are set up, for FloodGuard's hint about floods with no region. Their names and
            # keys are never read or kept.
            tk = self._api("GET", "/api/transport_keys", timeout=10)
            self.oh_regions = int(tk.get("count") if isinstance(tk, dict) and tk.get("count") is not None
                                  else len(tk.get("data") or []) if isinstance(tk, dict) else 0)
        except Exception as e:
            self.oh_regions = None
            log.debug("openHop regions not available: %s", e)
        if (self.me or {}).get("lat") is None:
            self.repeaters["ts"] = now - 1800 + 60     # no location yet (openHop busy?): try again in a minute
        try:
            res = self._api("GET", "/api/adverts_by_contact_type?contact_type=Repeater&hours=336&limit=3000")
            rows = res.get("data", []) if isinstance(res, dict) else []
            seen: dict[str, dict] = {}
            for r in rows:
                key = str(r.get("pubkey") or "").upper()
                if not key:
                    continue
                prev = seen.get(key)
                ts = float(r.get("last_seen") or r.get("timestamp") or 0)
                lat, lon = r.get("latitude"), r.get("longitude")
                ok = isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and (lat or lon)
                if prev is None or ts > prev["seen"]:
                    seen[key] = {"key": key, "name": r.get("node_name") or "", "seen": ts,
                                 "lat": lat if ok else (prev or {}).get("lat"), "lon": lon if ok else (prev or {}).get("lon")}
            self.repeaters["list"] = list(seen.values())
            self._note_positions(rows)
        except Exception as e:
            log.debug("openHop repeater list not available: %s", e)

    POS_MOVED_KM = 5.0   # a repeater that advertises somewhere this far from before has moved, or is not where it says

    def _note_positions(self, rows):
        """Remember where each repeater has said it is, at most three places apiece, so the map can say
        "location steady" or "moved". A note for the operator only: it never counts for or against anyone."""
        for r in sorted((x for x in rows if isinstance(x, dict)), key=lambda x: float(x.get("last_seen") or x.get("timestamp") or 0)):
            key = str(r.get("pubkey") or "").upper()
            lat, lon = r.get("latitude"), r.get("longitude")
            if not key or not (isinstance(lat, (int, float)) and isinstance(lon, (int, float))) or not (lat or lon):
                continue
            ts = float(r.get("last_seen") or r.get("timestamp") or 0)
            hist = self.pos_hist.pop(key, [])
            if not hist or self._km((hist[-1][1], hist[-1][2]), (lat, lon)) > 0.5:
                hist.append([ts, round(float(lat), 4), round(float(lon), 4)])
                del hist[:-3]
            self.pos_hist[key] = hist   # most recently updated last
        while len(self.pos_hist) > 3000:
            self.pos_hist.pop(next(iter(self.pos_hist)))

    def location_note(self, key: str, now: Optional[float] = None) -> Optional[dict]:
        """What is known about whether this repeater has stayed where it says it is. None when too little is known."""
        hist = self.pos_hist.get(str(key or "").upper()) or []
        now = time.time() if now is None else now
        if len(hist) >= 2:
            km = self._km((hist[-2][1], hist[-2][2]), (hist[-1][1], hist[-1][2]))
            if km >= self.POS_MOVED_KM:
                return {"state": "moved", "km": round(km), "ts": hist[-1][0], "from": hist[-2][0]}
        if hist and now - hist[0][0] >= 86400:
            return {"state": "steady", "days": int((now - hist[0][0]) // 86400), "ts": hist[0][0]}
        return None

    def _spammy(self, e: Event) -> bool:
        cc = self.clusters.get(e.campaign) if e.campaign is not None else None
        matched = bool(e.matched) and not self._held_in_passing(e)
        return e.random or e.obfuscated or matched or bool(cc and cc.get("suspect"))

    STEM_EXTRA_HOPS = 2      # how much longer than the spam's own route a changing-identity block still covers
    LEARNING_KEEP_DAYS = 7   # a name that never became known is dropped this long after it was last heard
    QUIET_DAYS = 14          # a known name not heard for this long is listed under "Not heard lately"

    def forget_old_names(self):
        now = time.time()
        horizon = now - int(self.cfg.get("known_days", 30)) * 86400
        for k in [k for k, v in self.known.items() if v[1] < horizon]:
            del self.known[k]
        # Names that turned up once or twice and never came back (most throwaway names) don't linger
        young = now - self.LEARNING_KEEP_DAYS * 86400
        for k in [k for k, v in self.known.items() if v[1] < young and k not in self.allow_senders
                  and k not in self.on_watch and not self.is_known(k)]:
            del self.known[k]
        for k in [k for k, v in self.last_way.items() if v[0] < horizon]:
            del self.last_way[k]
        for k in [k for k, v in self.last_full.items() if v[0] < horizon]:
            del self.last_full[k]
        scut = now - self.SENTENCE_DAYS * 86400
        for k in [k for k, v in self.sentences.items() if max(v["names"].values(), default=0) < scut]:
            del self.sentences[k]
        cut = now - self.ROUTE_KEEP_DAYS * 86400
        for k in list(self.route_log):
            r = self.route_log[k]
            for w in ("spam", "spoof", "known"):
                r[w] = {n: t for n, t in r[w].items() if t >= cut}
            if not (r["spam"] or r["spoof"] or r["known"]):
                del self.route_log[k]
        if len(self.known) > 5000:  # keep the 5,000 most recently heard
            self.known = dict(sorted(self.known.items(), key=lambda kv: -kv[1][1])[:5000])
        casts = self.__dict__.get("bot_casts") or {}
        for k in [k for k, r in casts.items() if not r.get("ts") or r["ts"][-1] < now - 7 * 86400]:
            del casts[k]   # a bot tag lasts a week after its last broadcast

    def release_duplicate(self, b: dict):
        """Forgive the copies of a duplicate block's message seen so far, instead of holding the block
        off: the next copy counts as a first copy again, and repeats after it are held back as usual."""
        v = b.get("value")
        k = "w:" + "|".join(v) if isinstance(v, list) else str(v)
        self.released[k] = time.time()

    def _released(self, e) -> bool:
        for k, ts in self.released.items():
            if e.ts > ts:
                continue
            if k.startswith("w:"):
                if all(w in e.text for w in k[2:].split("|")):
                    return True
            elif k in e.text:
                return True
        return False

    def covers_everyone(self, b: dict) -> bool:
        """Blocks that also stop people SpamGuard knows: these can't be kept for ever."""
        return b["kind"] in ("text", "words") or (b["kind"] == "hop" and self.hop_mode(b) == "contains")

    def _spam_mark_on_name(self, sender: str, path, channel, now: float) -> str:
        """Your spam mark on a known name. Through a repeater that name never uses, it is most likely a copy:
        hold the name from there and leave the real person alone ("copy"). Otherwise the name itself sent it:
        it stops counting as known, so it no longer passes the checks that let known people through ("known")."""
        if sender in ("?", "Unknown") or sender in self.allow_senders or not self.is_known(sender):
            return ""
        hops = [h for h in (path if isinstance(path, list) else str(path or "").replace(",", ">").split(">")) if h]
        hop = str(hops[0]).strip().upper() if hops else ""
        hm = self._family_homes(sender)
        if re.fullmatch(r"[0-9A-F]{2,6}", hop) and sum(hm.values()) >= 5 \
                and not any(h == hop or hops_related(hop, h) for h in hm):
            self.hold_copy(sender, hop, channel, f"Marked by you: copies of {sender} through repeater {hop}")
            return "copy"
        self.put_on_watch(sender, "You said one of their messages was spam", now)
        return "known"

    # ---- on watch: a name that sent spam is treated as a stranger, and comes off by itself ----
    WATCH_DAYS = 7           # normal days needed the first time
    WATCH_DAYS_MAX = 28      # ...and at most, after repeated holds
    WATCH_MIN_MSGS = 3       # ordinary messages needed in that time (silence alone proves nothing)
    WATCH_FORGET_DAYS = 45   # a name not heard for this long is taken off the list
    WATCH_SOURCES = ("repeat", "slowrepeat", "replay", "sense", "budget", "campaign", "junk", "manual")

    def usual_ways(self, name: str) -> list[str]:
        """The repeaters a name is normally first heard through, most used first: those it has used more than a
        handful of times. Empty until enough has been heard to say."""
        hm = self.homes.get(name) or {}
        total = sum(hm.values())
        if total < 5:
            return []
        return [h for h, n in sorted(hm.items(), key=lambda kv: -kv[1]) if n >= max(2, total // 10)]

    def put_on_watch(self, name: str, why: str, now: Optional[float] = None) -> bool:
        """Treat a name as a stranger (no known pass) until its messages have looked normal for a while.
        What it has built up is kept, so it is known again as soon as it comes off."""
        now = now or time.time()
        if not name or name in ("?", "Unknown"):
            return False
        w = self.on_watch.get(name)
        if w:
            w.update(clean_from=now, need=min(self.WATCH_DAYS_MAX, int(w.get("need", self.WATCH_DAYS)) * 2),
                     times=int(w.get("times", 1)) + 1, why=why, last_hold=now, ok=0)
            return False
        self.on_watch[name] = {"since": now, "clean_from": now, "need": self.WATCH_DAYS, "times": 1, "why": why,
                               "last_hold": now, "ok": 0}
        while len(self.on_watch) > 500:
            self.on_watch.pop(next(iter(self.on_watch)))
        self.note(f"'{name}' is on watch: {why[0].lower() + why[1:]}. Treated as a stranger until their messages look normal again")
        self._important = True
        return True

    def review_watch(self, events, now: float) -> bool:
        """Look at what on-watch names have sent since last time. A message of theirs held for what it did
        (repeating, flooding, spam text) starts the wait again and makes it longer; enough ordinary days and
        messages take them off watch. Holds through a repeater they never use don't count: that is more likely
        someone copying the name."""
        changed = False
        if not self.on_watch:
            return False
        for e in events:
            w = self.on_watch.get(e.sender)
            if not w or e.ts <= max(w.get("seen", 0), w["since"]):
                continue
            w["seen"] = e.ts
            b = self.blocks.get(e.matched) if e.matched else None
            ways = self.usual_ways(e.sender)
            usual = not ways or not e.path or any(e.first_hop == h or hops_related(e.first_hop, h) for h in ways)
            if b is not None and b.get("source") in self.WATCH_SOURCES and usual:
                if e.ts - w.get("last_hold", 0) > 3600:   # one burst of holds counts once
                    w["need"] = min(self.WATCH_DAYS_MAX, int(w.get("need", self.WATCH_DAYS)) * 2)
                    w["times"] = int(w.get("times", 1)) + 1
                w.update(clean_from=e.ts, last_hold=e.ts, ok=0)
                changed = True
            elif b is None and usual:
                w["ok"] = int(w.get("ok", 0)) + 1
        for name, w in list(self.on_watch.items()):
            last = max(w.get("seen", 0), w["since"])
            if now - w["clean_from"] >= int(w.get("need", self.WATCH_DAYS)) * 86400 and int(w.get("ok", 0)) >= self.WATCH_MIN_MSGS:
                self.on_watch.pop(name)
                self.note(f"'{name}' is off watch: {int(w.get('need', self.WATCH_DAYS))} days of ordinary messages")
                self._important = changed = True
            elif now - last > self.WATCH_FORGET_DAYS * 86400:
                self.on_watch.pop(name)
                changed = True
        return changed

    # ---- sentences reused by throwaway names (experimental) ----
    SENTENCE_WORDS = 5
    SENTENCE_NAMES = 2
    SENTENCE_DAYS = 14
    ANSWER_IDLE = 86400         # idle_answer_holds: a hold from a Spam answer that has caught nothing for this long is let go
    SENTENCE_IDLE = 2 * 86400   # a sentence hold that has caught nothing for this long is let go (see _expire_blocks)
    SENTENCES_MAX = 3000

    @staticmethod
    def sentence_key(text: str) -> Optional[str]:
        """A sentence compared without case, punctuation, mentions or the exact link, or None when it is too
        short to judge: greetings and short replies never count."""
        t = SpamGuard._sentence_norm(text)
        return t if len(t.split()) >= SpamGuard.SENTENCE_WORDS else None

    @staticmethod
    def _sentence_norm(text: str) -> str:
        t = re.sub(r"https?://\S+", " link ", strip_mentions(text or "").lower())
        return " ".join(re.sub(r"[^\w\s]", " ", t).split())

    def forget_sentence(self, text: str) -> None:
        """You took a text block off: stop remembering that wording, so it isn't held again straight away."""
        frag = self._sentence_norm(text)
        if len(frag) >= 8:
            for k in [k for k in self.sentences if frag in k]:
                del self.sentences[k]

    def _note_sentence(self, e) -> None:
        """Remember which unknown names sent a longer sentence. Known and trusted names are never counted."""
        if not e.sender or e.sender in ("?", "Unknown") or e.exempt or e.reaction or e.sender in self.allow_senders \
                or self.is_known(e.sender) or e.text in self.allow_texts:
            return
        k = self.sentence_key(e.text)
        if not k:
            return
        v = self.sentences.pop(k, None) or {"text": strip_mentions(e.text).strip()[:300], "ch": e.channel or "Public", "names": {}}
        v["names"].pop(e.sender, None)
        v["names"][e.sender] = e.ts
        v["last"] = strip_mentions(e.text).strip()[:300]   # the newest wording, which the hold must still match
        while len(v["names"]) > 20:
            v["names"].pop(next(iter(v["names"])))
        self.sentences[k] = v   # most recent last
        while len(self.sentences) > self.SENTENCES_MAX:
            self.sentences.pop(next(iter(self.sentences)))

    # ---- does a route look real? (experimental, display only) ----
    ROUTE_KEEP_DAYS = 7
    ROUTES_MAX = 800
    ROUTE_NAMES_MAX = 20
    SIGNAL_OFF_DB = 15

    def route_key(self, path) -> Optional[str]:
        """The stretch of a path after the first repeater: the part a copied name cannot choose freely. The first
        repeater, which it can, is left out. None for a short path."""
        p = [str(h).upper() for h in (path or [])]
        return ">".join(p[1:3]) if len(p) >= 3 else None

    def _note_route_stretch(self, e) -> None:
        """Remember who was held, marked spoofed or known on a stretch of route. Names only, for a few days."""
        k = self.route_key(e.path)
        if not k or e.local or e.replay:
            return
        known = e.sender in self.allow_senders or self.is_known(e.sender)
        w = "known" if known else ("spam" if e.matched and not e.exempt else None)
        if w:
            self._route_add(k, w, e.sender, e.ts)

    def _route_add(self, key: str, what: str, name: str, ts: float) -> None:
        r = self.route_log.get(key)
        if r is None:
            if len(self.route_log) >= self.ROUTES_MAX:
                old = min(self.route_log, key=lambda x: self.route_log[x]["last"])
                del self.route_log[old]
            r = self.route_log[key] = {"last": ts, "spam": {}, "spoof": {}, "known": {}}
        r["last"] = max(r["last"], ts)
        d = r[what]
        d.pop(name, None)
        d[name] = ts
        while len(d) > self.ROUTE_NAMES_MAX:
            d.pop(next(iter(d)))

    def route_history(self, path, who: str = "") -> Optional[dict]:
        """How many different names, in the last days, were held or marked spoofed on this stretch of route, and
        how many known people used it. Counts of names only."""
        k = self.route_key(path)
        if not k:
            return None
        r = self.route_log.get(k)
        cut = time.time() - self.ROUTE_KEEP_DAYS * 86400
        n = lambda w: sum(1 for a, t in (r[w] if r else {}).items() if t >= cut and a != who)   # noqa: E731
        return {"route": k, "spam": n("spam"), "spoof": n("spoof"), "known": n("known")}

    def refresh_neighbours(self, force: bool = False):
        """The repeaters this node hears directly, from openHop's neighbour links, at most every 5 minutes."""
        now = time.time()
        if not self.cfg.get("spoof_check") and self.evidence is None:
            return
        if not force and now - self.neighbours_ts < 300:
            return
        self.neighbours_ts = now
        try:
            res = self._api("GET", "/api/neighbor_links?active_within_seconds=3600&limit=500", timeout=10)
            rows = (res.get("data") or {}).get("links") if isinstance(res, dict) else None
            if not isinstance(rows, list):
                return
            out = {}
            for r in rows:
                h = str(r.get("peer_hash") or "").upper()
                if h and r.get("active"):
                    out[h] = {"rssi": r.get("ewma_rssi"), "snr": r.get("ewma_snr"), "n": int(r.get("sample_count") or 0)}
            self.neighbours = out
            self.neighbours_ok = now
        except Exception as e:
            log.debug("openHop neighbour links not available: %s", e)

    def last_hop_neighbour(self, path) -> Optional[bool]:
        """Is the last repeater on the path one this node hears directly? It has to be, because it is the one that
        sent the packet here. None when openHop's neighbour list isn't available."""
        if not path or not self.neighbours:
            return None
        last = str(path[-1]).upper()
        return any(last == h or hops_related(last, h) for h in self.neighbours)

    def route_status(self, name: str) -> dict:
        """Green, amber or red for the route this name was last heard by, with the reasons in words. Grey when
        there isn't enough history to judge. A guide only: nothing is held because of it."""
        lf = self.last_full.get(name)
        ways = self.usual_ways(name)
        if not lf or not ways:
            return {"level": "grey", "why": "Not enough heard from this name to judge its route", "signs": []}
        if lf[3]:
            return {"level": "green", "why": "Signed by the key you tied to this name", "signs": []}
        path = lf[1]
        signs = []
        first = path[0] if path else ""
        d = self.dirs.get(self.name_family(name))
        if d and d["n"] >= self.DIR_MIN and len(path) >= 3:
            if any(self._hop_in(h, d["bad"]) for h in path[:3]):
                signs.append("It came the same way as a copy of this name")
            if not any(self._hop_in(h, d["h"]) for h in path[1:self.DIR_HOPS]):
                signs.append("It came from a direction this name's messages don't normally come from")
        elif first and not any(first == h or hops_related(first, h) for h in ways):
            signs.append("It came in by a way this name doesn't normally use")
        nb = self.last_hop_neighbour(path)
        if nb is False:
            signs.append("Its last repeater isn't one your node hears directly, so the start of the route is probably made up")
        elif nb and lf[2] is not None:
            last = str(path[-1]).upper()
            ref = next((v["rssi"] for h, v in self.neighbours.items() if last == h or hops_related(last, h)), None)
            if isinstance(ref, (int, float)) and abs(lf[2] - ref) >= self.SIGNAL_OFF_DB:
                signs.append("The signal is unlike that repeater's usual, so it may be a different transmitter")
        rh = self.route_history(path, who=name)
        if rh and rh["spam"] + rh["spoof"] >= 2 and rh["known"] == 0:
            signs.append(f"Other unknown names sent spam by the same route this week ({rh['spam'] + rh['spoof']}), and no known people use it")
        level = "green" if not signs else "amber" if len(signs) == 1 else "red"
        why = {"green": "Nothing about the route looks wrong", "amber": signs[0] if signs else "",
               "red": "Probably a copy. " + ". ".join(signs)}[level]
        return {"level": level, "why": why, "signs": signs}

    def hold_copy(self, sender: str, hop: str, channel, reason: str) -> str:
        """Hold a known name from one repeater for a week, leaving the real person alone everywhere else."""
        ch = channel if channel in self.cfg["channels"] or channel == ALL_CHANNELS else "Public"
        key = "imposter:" + hashlib.sha1(f"{sender}|{hop}".encode(), usedforsecurity=False).hexdigest()[:10]
        self.suppressed.pop(key, None)
        self._add_block(key, "imposter", hop, reason, "manual", channel=ch, ttl=7 * 86400, extra={"who": sender})
        return key

    HELD_MIN = 3   # copies held in a week before a name that hasn't earned the known pass is shown as Held

    def spam_record(self, name: str, now: Optional[float] = None) -> dict:
        """What SpamGuard has had to do about a name in the last week, for the People page: copies held out of
        messages heard, holds in place now, how often a hold had to follow a change in how the message was
        written, and names that carried on the same message. Counts and names only."""
        now = now or time.time()
        d = self.held_names.get(name) or {}
        week = [v for k, v in d.items() if float(k) >= now - 7 * 86400]
        msgs, held = sum(v[0] for v in week), sum(v[1] for v in week)
        holds = [b for b in self.blocks.values() if (b["kind"] in ("repeat", "imposter") and b.get("who") == name)
                 or (b["kind"] == "burst" and b.get("value") == name)]
        linked = list(self.name_links.get(name, {}).get("after", [])) + \
            [n for n, v in self.name_links.items() if name in v.get("after", [])]
        offender = self.repeat_offender(name, now)
        is_held = not self.earned_known(name) and name not in self.allow_senders and (
            offender or any(b.get("source") != "manual" for b in holds) or (held >= self.HELD_MIN and held * 2 >= msgs))
        return {"held": is_held, "msgs": msgs, "copies": held, "offender": offender,
                "holds": [self.describe(b) for b in holds][:5],
                "until": max((b["expires"] for b in holds), default=None),
                "dodges": sum(int(b.get("dodges") or 0) for b in holds),
                "linked": list(dict.fromkeys(n for n in linked if n != name))[:5],
                "marked": sum(1 for t in self.spam_marked.get(name, ()) if t > now - 30 * 86400)}

    def standing(self, name: str) -> tuple:
        """(standing, the reason in plain words) for the People page."""
        v = self.known.get(name) or [None, None, 0]
        rec = self.spam_record(name)
        if rec["held"] and name not in self.on_watch:
            bits = [f"{rec['copies']} of {rec['msgs']} messages held in the last 7 days"] if rec["msgs"] else []
            if rec["offender"]:
                bits.append("keeps sending the same message")
            if rec["dodges"]:
                bits.append(f"changed how it is written {rec['dodges']} time{'s' if rec['dodges'] != 1 else ''} after being held")
            if rec["linked"]:
                bits.append("carried on from another name")
            if rec["marked"]:
                bits.append(f"you marked {rec['marked']} as spam")
            return "held", "Held for sending spam: " + ", ".join(bits or ["a hold is in place"]) + ". Never let through blocks"
        days = int((time.time() - v[0]) // 86400) if v[0] else 0
        heard = (f"Heard for {days} day{'s' if days != 1 else ''}" if days else "First heard today") + \
            f", {v[2]} ordinary message{'s' if v[2] != 1 else ''}"
        if name in self.allow_senders:
            return "trusted", "You trust this name. Always let through"
        w = self.on_watch.get(name)
        if w:
            return "watch", f"{w.get('why', 'On watch')}. Treated as a stranger until their messages look normal again"
        if self.repeat_offender(name):
            return "learning", heard + ". Held twice today for repeating, so not let through blocks for now"
        if self.settled(name):
            return "settled", heard + ". Long-standing"
        if self.is_known(name):
            return "known", heard + ". Let through blocks meant for strangers"
        return "learning", heard + ". Not yet let through blocks"

    NEW_ARRIVAL_DAYS = 7
    PEOPLE_SHOW = ("active", "new", "worth", "copied", "check", "watch", "held", "marked", "mixed", "renames", "trusted", "known",
                   "learning", "quiet", "all")

    STAGE_LOG_DAYS = 30
    STAGE_LOG_KEEP = 8
    STAGE_CHECK_SECONDS = 600

    def _stage_key_of(self, n: str, now: float) -> str:
        v = self.known.get(n) or [None, None, 0]
        st = ("trusted" if n in self.allow_senders or n in self.trust_on else "watch" if n in self.on_watch
              else "held" if self.spam_record(n, now)["held"]
              else "learning" if not self.is_known(n) else "known")
        quiet = st == "known" and (v[1] or 0) < now - self.QUIET_DAYS * 86400
        key = self._stage(n, st, v, quiet, now, None, self.on_watch.get(n), None)["key"]
        return "learning" if key == "new" else key   # new and learning are one stage for the history

    def record_stages(self, now: float) -> None:
        """A short history of when a name moved from one stage to another (at most a few entries each, thirty days).
        A reading only: it never changes how a name is treated. Checked every ten minutes."""
        if now - float(self.__dict__.get("_stage_at") or 0) < self.STAGE_CHECK_SECONDS:
            return
        self._stage_at = now
        seen = self.__dict__.setdefault("stage_seen", {})
        log = self.__dict__.setdefault("stage_log", {})
        names = set(self.known) | {n for n in self.allow_senders if n} | set(self.trust_on) | set(self.on_watch)
        for n in names:
            try:
                key = self._stage_key_of(n, now)
            except Exception as e:   # a history extra: never get in the way
                log.debug("Stage check skipped for a name: %s", e)
                continue
            prev = seen.get(n)
            if prev is not None and prev != key:
                log.setdefault(n, []).append([round(now), prev, key])
                del log[n][:-self.STAGE_LOG_KEEP]
            seen[n] = key
        for n in [n for n in seen if n not in names]:
            seen.pop(n, None)
        cut = now - self.STAGE_LOG_DAYS * 86400
        for n in list(log):
            log[n] = [e for e in log[n] if e[0] >= cut]
            if not log[n]:
                del log[n]
        while len(log) > 500:
            log.pop(next(iter(log)))

    STAGE_WORDS = {"trusted": "trusted", "held": "held", "watch": "put on watch", "known": "known", "quiet": "known but quiet",
                   "learning": "learning"}

    def stage_history(self, n: str) -> list:
        """The recent moves of one name, newest last, each with a plain reason."""
        out = []
        for ts, a, b in (self.__dict__.get("stage_log") or {}).get(n, [])[-5:]:
            why = ("you trusted it" if b == "trusted" else "SpamGuard held its messages for spam" if b == "held"
                   else "the hold ended, so it went on watch" if b == "watch" and a == "held"
                   else "put on watch" if b == "watch"
                   else "it behaved normally for long enough" if a == "watch" and b in ("known", "learning")
                   else "became known from genuine messages" if b == "known" and a == "learning"
                   else "not heard for a while" if b == "quiet"
                   else "heard again" if a == "quiet" and b == "known"
                   else "your trust ended" if a == "trusted"
                   else "")
            out.append({"at": ts, "from": self.STAGE_WORDS.get(a, a), "to": self.STAGE_WORDS.get(b, b), "why": why})
        return out

    def _stage(self, n: str, st: str, v, quiet: bool, now: float, forget_at, w, sp) -> dict:
        """Where a name is in its life with SpamGuard, in plain words: what it means, and what ends it. A reading
        of what is already known about the name; it changes nothing about how the name is treated."""
        days = int(self.cfg.get("known_days", 30))
        new = bool(v[0] and v[0] >= now - self.NEW_ARRIVAL_DAYS * 86400)
        if st == "trusted":
            return {"key": "trusted", "label": "Trusted", "meaning": "You trust this name, so it is never held or forgotten.", "ends": None}
        if st == "held":
            until = (sp or {}).get("until")
            return {"key": "held", "label": "Held", "ends": until,
                    "meaning": "Messages from this name are being held for spam. The hold ends by itself once the spam stops, and the name then goes on watch."}
        if st == "watch":
            return {"key": "watch", "label": "On watch", "ends": w["clean_from"] + int(w.get("need", self.WATCH_DAYS)) * 86400 if w else None,
                    "meaning": "It was held before. After enough normal days it goes back to known; more spam starts a hold again."}
        if st == "learning":
            return {"key": "new" if new else "learning", "label": "New" if new else "Learning", "ends": forget_at,
                    "meaning": ("First heard this week. " if new else "") + f"SpamGuard hasn't learnt this name yet. If it never becomes known it is forgotten {self.LEARNING_KEEP_DAYS} days after it was last heard."}
        if quiet:
            return {"key": "quiet", "label": "Known, quiet", "ends": forget_at,
                    "meaning": f"A known name not heard for {self.QUIET_DAYS} days. It is forgotten {days} days after it was last heard."}
        return {"key": "known", "label": "Known", "ends": forget_at,
                "meaning": f"Known from genuine messages. It is forgotten {days} days after it was last heard."}

    def people(self, body: Optional[dict] = None) -> dict:
        """The People page: everyone SpamGuard has heard, with standing and why, the usual ways in and the last
        route heard. Searched, filtered, sorted and cut to one screenful here, so the page never has to load
        everyone. Names and repeater codes only, never messages."""
        body = body if isinstance(body, dict) else {}
        show = body.get("show") if body.get("show") in self.PEOPLE_SHOW else "active"
        sort = body.get("sort") if body.get("sort") in ("recent", "name", "msgs", "warmth") else "recent"
        q = str(body.get("q") or "").strip().lower()[:80]
        limit = max(1, min(100, int(_num(body.get("limit"), 20))))
        offset = max(0, int(_num(body.get("offset"), 0)))
        now = time.time()
        quiet_before = now - self.QUIET_DAYS * 86400
        names = dict.fromkeys(self.known)
        names.update(dict.fromkeys(n for n in self.allow_senders if n))
        names.update(dict.fromkeys(self.trust_on))
        names.update(dict.fromkeys(n for n, mc in self.mark_counts.items() if mc[0] and mc[1]))   # marked both ways: worth a look
        names.update(dict.fromkeys(self.on_watch))
        copied = self._copied_names(now)
        names.update(dict.fromkeys(copied))   # someone using the name stays on the list even after you forget it
        checking = self._new_direction_names(now) - copied   # a new direction (amber), nothing probable yet
        cut_dev = now - self.DEV_DAYS * 86400
        renamed: set = set()   # names whose device has used another name lately
        for v in self.dev_names.values():
            recent = [x[0] for x in v if x[2] >= cut_dev]
            if len(set(recent)) > 1:
                renamed.update(recent)
        counts = dict.fromkeys(self.PEOPLE_SHOW, 0)
        rows = []
        for n in names:
            v = self.known.get(n) or [None, None, 0]
            st = ("trusted" if n in self.allow_senders or n in self.trust_on else "watch" if n in self.on_watch
                  else "held" if self.spam_record(n, now)["held"]
                  else "learning" if not self.is_known(n) else "known")
            quiet = st == "known" and (v[1] or 0) < quiet_before
            groups = ["all", "quiet" if quiet else st]
            if st != "learning" and not quiet:
                groups.append("active")
            if n in copied:
                groups.append("copied")
            if v[0] and v[0] >= now - self.NEW_ARRIVAL_DAYS * 86400:
                groups.append("new")   # first heard this week: new arrivals, kept apart from everyone else
            if n in checking:
                groups.append("check")
            if n in renamed:
                groups.append("renames")
            mc = self.mark_counts.get(n) or (0, 0)
            if mc[0]:
                groups.append("marked")
                if mc[1]:
                    groups.append("mixed")
            if q and q not in n.lower():
                continue
            heat = self.warmth(n, self.standing(n)[0], now)["score"]
            if heat >= 50:
                groups.append("worth")   # the bar's amber and red: worth a look, or probably spam
            for grp in groups:
                counts[grp] += 1
            if show in groups:
                rows.append((n, v, st, quiet, heat))
        if sort == "name":
            rows.sort(key=lambda r: (not r[0][:1].isalnum(), r[0].lower()))   # names starting with a symbol go last
        elif sort == "msgs":
            rows.sort(key=lambda r: -r[1][2])
        elif sort == "warmth":
            rows.sort(key=lambda r: (-r[4], 0 if r[0] in copied else 1, -(r[1][1] or 0)))   # most likely spam first
        elif show == "new":
            rows.sort(key=lambda r: -(r[1][0] or 0))   # newest arrivals first
        else:
            # copied names first, then on watch, then held, then most recently heard
            rows.sort(key=lambda r: (0 if r[0] in copied else {"watch": 1, "held": 2}.get(r[2], 3), -(r[1][1] or 0)))
        total = len(rows)
        letters: list = []
        if sort == "name" and total > limit:   # where each first letter starts, so the page can jump to it
            for i, r in enumerate(rows):
                ch = r[0][:1].upper()
                ch = ch if ch.isalnum() else "#"
                if not letters or letters[-1][0] != ch:
                    if ch == "#" and any(x[0] == "#" for x in letters):
                        continue
                    letters.append([ch, i])
        out = []
        for n, v, st, quiet, _heat in rows[offset:offset + limit]:
            st2, why = self.standing(n)
            hm = self.homes.get(n) or {}
            ways = self.usual_ways(n)
            usual = ways[:3]
            lw = self.last_way.get(n)
            first = lw[1].split(">")[0] if lw and lw[1] else ""
            w = self.on_watch.get(n)
            forget_at = None
            if st == "learning":
                forget_at = (v[1] or now) + self.LEARNING_KEEP_DAYS * 86400
            elif st == "known":
                forget_at = (v[1] or now) + int(self.cfg.get("known_days", 30)) * 86400
            la = self.lookalike_names(n, now, scores=True) if w else None
            sp = self.spam_record(n, now) if st == "held" else None
            out.append({"name": n, "standing": st2, "quiet": quiet, "why": why, "msgs": v[2], "first": v[0], "last": v[1],
                        "stage": self._stage(n, st, v, quiet, now, forget_at, w, sp),
                        "bot": bool(((self.__dict__.get("bot_casts") or {}).get(n) or {}).get("tagged")),
                        "bot_why": self.bot_why(n),
                        "history": self.stage_history(n),
                        "known": self.is_known(n), "trusted": n in self.allow_senders,
                        "trusted_on": sorted(self.trust_on.get(n) or ()) if n not in self.allow_senders else [],
                        "marks": self._marks_of(n), "progress": self._known_progress(n, v, now) if st == "learning" else None,
                        "usual": usual, "ways": sorted(hm.items(), key=lambda kv: -kv[1])[:5],
                        "last_route": lw[1] if lw else None, "last_route_at": lw[0] if lw else None,
                        # heard by a way in they have hardly ever used: possibly someone copying the name
                        "unusual": bool(ways and first and not any(first == h or hops_related(first, h) for h in ways)),
                        "forget_at": forget_at,
                        "route": self.route_status(n) if self.cfg.get("spoof_check") else None,
                        "copies": self.copy_record(n, now) if self.cfg.get("spoof_watch") else None,
                        "warmth": self.warmth(n, st2, now),
                        "device": self.device_names(n, now),
                        "spam": sp,
                        "lookalikes": [x[0] for x in la] if la is not None else None,
                        "lookalike_pct": [x[1] for x in la] if la is not None else None,
                        "watch": ({"since": w["since"], "need": int(w.get("need", self.WATCH_DAYS)),
                                   "days": max(0, min(int(w.get("need", self.WATCH_DAYS)), int((now - w["clean_from"]) // 86400))),
                                   "ok": int(w.get("ok", 0)), "min_msgs": self.WATCH_MIN_MSGS, "times": int(w.get("times", 1)),
                                   "due": w["clean_from"] + int(w.get("need", self.WATCH_DAYS)) * 86400} if w else None)})
        return {"rows": out, "total": total, "counts": counts, "show": show, "sort": sort, "offset": offset, "letters": letters[:40],
                "limit": limit, "keep_learning_days": self.LEARNING_KEEP_DAYS, "keep_known_days": int(self.cfg.get("known_days", 30)),
                "quiet_days": self.QUIET_DAYS}

    def _trust_review_rows(self) -> list:
        """Names trusted before 6.44 waiting for you, with what you'd want to know before trusting them again."""
        out = []
        for n in sorted(self.trust_review)[:50]:
            mc = self.mark_counts.get(n) or [0, 0, 0.0]
            k = self.known.get(n)
            out.append({"name": n, "known": self.is_known(n), "msgs": int(k[2]) if k else 0,
                        "last": float(k[1]) if k and k[1] else None, "spam_marks": mc[0]})
        return out

    LOOKALIKE_DAYS = 7
    LOOKALIKE_RATIO = 0.7

    @staticmethod
    def _lookalike_key(name: str) -> str:
        return re.sub(r"[^a-z0-9]", "", strip_emoji(name).lower())

    def lookalike_names(self, name: str, now: Optional[float] = None, limit: int = 10, scores: bool = False) -> list:
        """Other names heard this week that look like this one (the same words with a symbol or letter changed),
        not trusted and not already on watch: offered so a family of lookalike names can be watched in one go.
        A suggestion only; nothing changes until you choose it."""
        now = now or time.time()
        key = self._lookalike_key(name)
        if len(key) < 6:
            return []
        out = []
        for n, v in self.known.items():
            if n == name or n in self.on_watch or n in self.allow_senders or n in (getattr(self, "own_names", None) or {}):
                continue
            if not v[1] or now - float(v[1]) > self.LOOKALIKE_DAYS * 86400:
                continue
            k2 = self._lookalike_key(n)
            if len(k2) >= 6:
                r = difflib.SequenceMatcher(None, key, k2).ratio()
                if r >= self.LOOKALIKE_RATIO:
                    out.append((float(v[1]), n, round(100 * r)))
        out = sorted(out, reverse=True)[:limit]
        return [(n, pct) for _, n, pct in out] if scores else [n for _, n, _ in out]

    def _copied_names(self, now: float) -> set:
        """Names someone else has probably used (red) in the last week."""
        out = set()
        for d in self.dirs.values():
            if d.get("who") and any(c[2] == "red" and now - c[0] < self.DIR_KEEP for c in d["copies"]):
                out.add(d["who"])
        return out

    def _new_direction_names(self, now: float) -> set:
        """Names heard from a new direction (amber or red) in the last week."""
        out = set()
        for d in self.dirs.values():
            if d.get("who") and any(c[2] in ("amber", "red") and now - c[0] < self.DIR_KEEP for c in d["copies"]):
                out.add(d["who"])
        return out

    WARMTH_BASE = {"trusted": 5, "settled": 10, "known": 15, "learning": 40, "watch": 60, "held": 85}

    def warmth(self, name: str, standing: str, now: Optional[float] = None) -> dict:
        """How likely this name's own messages are spam, 0 (cool, an ordinary settled person) to 100 (hot), with the
        reasons. Someone copying the name doesn't warm it: that is shown separately, as it isn't the person's doing."""
        now = now or time.time()
        score = self.WARMTH_BASE.get(standing, 40)
        why = []
        mc = self.mark_counts.get(name) or [0, 0, 0.0]
        if mc[0]:
            score += min(45, 15 * int(mc[0]))
            why.append("marked as spam by you")
        if mc[1]:
            score -= min(30, 10 * int(mc[1]))
            why.append("marked not spam by you")
        rec = self.spam_record(name, now)
        if rec["msgs"] and rec["copies"]:
            score += round(40 * rec["copies"] / rec["msgs"])
            why.append("some of its messages were held")
        if rec["offender"]:
            score += 20
            why.append("keeps sending the same message")
        if name in self.allow_senders:
            score = min(score, 15)
        score = max(0, min(100, score))
        level = "green" if score < 25 else "yellow" if score < 50 else "amber" if score < 75 else "red"
        return {"score": score, "level": level, "why": why[:3]}

    def _marks_of(self, name: str) -> Optional[dict]:
        """Your marks on this name's messages, and whether they disagree (some spam, some not)."""
        mc = self.mark_counts.get(name)
        if not mc:
            return None
        return {"spam": mc[0], "genuine": mc[1], "last": mc[2], "mixed": mc[0] > 0 and mc[1] > 0}

    def _known_progress(self, name: str, v, now: float) -> dict:
        """How far a name still being learnt is from being known: messages and time still needed."""
        need_msgs = int(self.cfg.get("known_min_msgs", 1))
        need_min = int(self.cfg.get("known_min_minutes", 0))
        first = float(v[0] or now)
        return {"msgs": int(v[2] or 0), "need_msgs": need_msgs,
                "minutes": max(0, int((now - first) // 60)), "need_minutes": need_min}

    def gated(self, b: dict) -> bool:
        """Blocks that let known people through (written after the 'known people' rule)."""
        return b["kind"] in ("links", "lockdown", "route", "stem") or (b["kind"] == "hop" and self.hop_mode(b) in ("contains_known", "starts_known")) \
            or (b["kind"] in ("text", "words") and (b.get("source") == "manual" or b.get("gate")))

    def block_matches(self, b: dict, e: Event) -> bool:
        if b["kind"] == "ptype":
            return False   # not a channel message: nothing SpamGuard reads is matched by it
        if e.channel in self.watch_channels:
            return False   # a channel you chose to read without blocking
        if e.channel in self.botsafe_channels and b.get("source") in BOT_TRIP_SOURCES:
            return False   # bot-safe channel: only spam bots don't set off
        if b.get("source") == "junk" and not (b.get("only_channel") and e.channel != b["only_channel"]) \
                and any(w in e.text for w in b["value"]) and not (self.settled(e.sender) and not e.unverified):
            return True   # keyboard junk in the text: only long-standing known names get past it
        if self.gated(b) and self.is_known(e.sender) and not e.unverified:
            return False
        if b["kind"] == "lockdown":
            return True
        if b["kind"] == "links":
            if b.get("only_channel") and e.channel != b["only_channel"]:
                return False
            return any(w in e.text for w in b["value"]) or any(w in e.sender for w in b.get("names") or ())
        if b["kind"] == "hop":
            if b.get("only_channel") and e.channel != b["only_channel"]:
                return False
            if self.hop_mode(b) == "starts_known":
                return bool(e.path) and self._starts_at(e.path, b["value"])
            if self.hop_mode(b) in ("contains", "contains_known"):
                return b["value"] in e.path
            return ">".join(e.path) in (b.get("paths") or {})
        if b["kind"] == "route":
            if b.get("only_channel") and e.channel != b["only_channel"]:
                return False
            # The same test as the rule in openHop: the route starts with these repeaters, in this order.
            return len(e.path) >= len(b["value"]) and all(self._same_hop(p, h) for p, h in zip(e.path, b["value"]))
        if b["kind"] == "stem":   # the route after the first repeater, whatever the first repeater claims to be
            if b.get("only_channel") and e.channel != b["only_channel"]:
                return False
            return len(b["value"]) + 1 <= len(e.path) <= b.get("max_hops", 10 ** 6) \
                and all(any(self._same_hop(p, h) for p in e.path) for h in b["value"])
        if b["kind"] in ("repeat", "burst", "imposter", "text", "words") and not self._on_block_channel(b, e):
            return False   # the same channels as the rule written to openHop
        if b["kind"] == "repeat":
            return e.sender == b.get("who") and any(t in e.text for t in self.block_texts(b))
        if b["kind"] == "burst":   # (not "sender": that name belongs to 5.10's removed name blocks)
            return e.sender == b["value"]
        if b["kind"] == "imposter":
            # anywhere on the route, as the rule in openHop reads it (it can't yet ask for the first repeater only)
            return e.sender == b.get("who") and any(self._same_hop(p, b["value"]) for p in e.path)
        if b.get("sender") and e.sender == b["sender"]:
            return False  # the original sender may re-send their own message
        if b["kind"] == "words":
            return all(w in e.text for w in b["value"])
        if b["kind"] == "suffix":
            suf = b["value"]
            return (len(e.path) == len(suf) + 1 and all(h in e.path for h in suf)
                    and e.first_hop not in self.allowed_origins(b))
        return any(t in e.text for t in self.block_texts(b))

    REPLAY_MIN_GAP = 30          # a copy within seconds is the mesh's own echo, not a replay
    REPLAY_MEMORY = 86400        # how long messages are remembered
    REPLAY_CLOCK_OFF = 6 * 3600  # a device clock this far out counts as wrong

    RW_GAP = 600            # heard again at least ten minutes after it first passed
    RW_KEEP = 40000         # packets remembered (about a day or more on a busy repeater)
    RW_SAVE_EVERY = 6 * 3600
    RW_ADV_SLACK = 120      # an advert this much older than the newest one heard from that node

    def _rw_file(self) -> str:
        return (self.cfg.get("state_file") or self.file_cfg.get("state_file", DEFAULT_CONFIG["state_file"])) + ".replays"

    def _rw_load(self) -> None:
        """The packet memory from the last run, so a packet replayed after a restart is still recognised."""
        self._rw_loaded = True
        try:
            with open(self._rw_file(), "rb") as f:
                data = f.read(self.RW_KEEP * 10 + 16)
        except OSError:
            return
        for i in range(0, len(data) - 9, 10):
            self.rw_seen[data[i:i + 6]] = struct.unpack("<I", data[i + 6:i + 10])[0]
        while len(self.rw_seen) > self.RW_KEEP:
            self.rw_seen.popitem(last=False)

    def _rw_save(self) -> None:
        """Six bytes of each packet's id and when it was first heard: written every few hours and on a clean stop
        (about 400 KB at most), so it adds little to SD card wear."""
        self._rw_saved = time.time()
        path = self._rw_file()
        try:
            data = b"".join(k + struct.pack("<I", max(0, min(int(t), 2 ** 32 - 1))) for k, t in self.rw_seen.items())
            tmp = path + ".tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, path)
        except OSError as ex:
            log.debug("couldn't save the replay memory: %s", ex)

    def _rw_flag(self, kind: str, p: dict, gap: float, first_way: Optional[str] = None, **extra) -> dict:
        path = parse_path(p.get("original_path"))
        hop = path[0] if path else "DIRECT"
        f = {"ts": round(float(p.get("timestamp") or time.time()), 1), "kind": kind, "gap": int(gap),
             "packet": str(p.get("packet_hash") or ""), "hop": hop, "hops": len(path),
             "first_way": first_way, "same_way": None if first_way is None else first_way == hop, **extra}
        self.rw_flags.append(f)
        self.ev(dict({"type": "replay", "path": path}, **f))
        return f

    def _rw_packet(self, p: dict, ptype: int) -> None:
        """Replay watch: the same packet heard again long after it first passed (openHop forgets packets after an
        hour or 1,000 packets, then passes a replayed one on as new), or an advert older than one already heard from
        that node. Flagged and counted only."""
        if not self._rw_loaded:
            self._rw_load()
        h = str(p.get("packet_hash") or "")
        try:
            k = bytes.fromhex(h[:12])
            ts = float(p.get("timestamp") or 0)
        except (ValueError, TypeError):
            return
        if len(k) < 6 or not ts:
            return
        first = self.rw_seen.get(k)
        if first is None:
            self.rw_seen[k] = int(ts)
            while len(self.rw_seen) > self.RW_KEEP:
                self.rw_seen.popitem(last=False)
            path0 = parse_path(p.get("original_path"))
            self.rw_way[k] = path0[0] if path0 else "DIRECT"
            while len(self.rw_way) > self.RW_KEEP:
                self.rw_way.popitem(last=False)
        elif ts - first >= self.RW_GAP and not p.get("is_duplicate") and not any(x["packet"] == h for x in self.rw_flags):
            extra = {}
            if ptype == PAYLOAD_TYPE_GRP_TXT:
                try:
                    dec = decrypt_group_text(bytes.fromhex(p.get("payload") or ""), self.cfg["channels"])
                except ValueError:
                    dec = None
                if dec:
                    extra = {"sender": dec.get("sender") or "?", "channel": dec.get("channel")}
                    if dec.get("signed"):
                        self._rw_flag("signed", p, ts - first, self.rw_way.get(k), **extra)
                        return
            elif ptype == PAYLOAD_TYPE_ADVERT:
                adv = self.parse_advert(bytes.fromhex(p.get("payload") or ""))
                if adv:
                    extra = {"sender": adv.get("name") or adv["key"][:8]}
            self._rw_flag("packet", p, ts - first, self.rw_way.get(k), **extra)
            return
        if ptype == PAYLOAD_TYPE_ADVERT and first is None:
            adv = self.parse_advert(bytes.fromhex(p.get("payload") or ""))
            at = int((adv or {}).get("time") or 0)
            if adv and at and adv.get("key"):
                newest = self.rw_adv.get(adv["key"])
                if newest is not None and at < newest - self.RW_ADV_SLACK:
                    self._rw_flag("advert", p, newest - at, sender=adv.get("name") or adv["key"][:8])
                elif newest is None or at > newest:
                    self.rw_adv[adv["key"]] = at
                    while len(self.rw_adv) > 5000:
                        self.rw_adv.pop(next(iter(self.rw_adv)))
        if time.time() - self._rw_saved >= self.RW_SAVE_EVERY and self._rw_saved:
            self._rw_save()
        elif not self._rw_saved:
            self._rw_saved = time.time()

    def replay_watch_status(self) -> Optional[dict]:
        if not self.cfg.get("replay_watch"):
            return None
        now = time.time()
        week = [f for f in self.rw_flags if now - f["ts"] < 7 * 86400]
        days = [0] * 7
        for f in week:
            if f["kind"] != "advert":   # old adverts are mostly a repeater's clock going back: counted, not charted
                days[6 - min(6, max(0, int((now - f["ts"]) // 86400)))] += 1
        return {"on": True, "packet": sum(1 for f in week if f["kind"] == "packet"),
                "signed": sum(1 for f in week if f["kind"] == "signed"),
                "advert": sum(1 for f in week if f["kind"] == "advert"), "days": days,
                "latest": [{k: f.get(k) for k in ("ts", "kind", "gap", "sender", "channel", "hop", "hops", "first_way", "same_way")}
                           for f in reversed(week) if f["kind"] != "advert"][:5],
                "remembered": len(self.rw_seen)}

    WAY_DAYS = 7
    WAY_NAMES_MAX = 40

    def _note_way(self, e: Event, first: bool) -> None:
        """How familiar this message's way in is: how many names SpamGuard knows came in by the same first repeater
        this week, and how many new names came in that way in the last hour (campaigns arrive as bursts of new names)."""
        fh, ts = e.first_hop or "DIRECT", e.ts
        wn = self.way_names.get(fh) or {}
        e.way_known = sum(1 for n, t in wn.items() if n != e.sender and ts - t < self.WAY_DAYS * 86400)
        wl = self.way_new.setdefault(fh, [])
        if first:
            wl.append(ts)
        wl[:] = [t for t in wl if ts - t < 3600][-50:]
        e.new_via = len(wl)
        if self.is_known(e.sender) and e.sender not in ("?", "Unknown"):
            wn = self.way_names.setdefault(fh, {})
            wn.pop(e.sender, None)
            wn[e.sender] = ts
            for n in [n for n, t in wn.items() if ts - t >= self.WAY_DAYS * 86400]:
                del wn[n]
            while len(wn) > self.WAY_NAMES_MAX:
                wn.pop(next(iter(wn)))
            self.way_names.pop(fh, None)
            self.way_names[fh] = wn   # most recently used last
            while len(self.way_names) > 300:
                self.way_names.pop(next(iter(self.way_names)))
        while len(self.way_new) > 300:
            self.way_new.pop(next(iter(self.way_new)))

    def replay_of(self, e: Event) -> bool:
        """Is this an old message sent again by another device? It must match a message first heard at
        least half a minute earlier (same channel, same text) from the same name or a cut-short copy of it,
        carry a different send time, and either have a badly wrong clock or the cut-short name. A person
        re-sending their own message gets a new, correct time and their full name, so isn't caught."""
        content = longest_piece(strip_mentions(e.text)).strip()
        if len(content) < 12:
            return False
        k = (e.channel, normalise(content))
        prev = self._texts.get(k)
        if prev is None or e.ts - prev[0] > self.REPLAY_MEMORY:
            self._texts[k] = (e.ts, e.sender, e.sent_ts)
            self._texts.move_to_end(k)
            while len(self._texts) > 5000:
                self._texts.popitem(last=False)
            return False
        first, who, sent = prev
        if e.ts - first < self.REPLAY_MIN_GAP or e.sent_ts == sent:
            return False
        cut_short = e.sender != who and len(e.sender.encode()) >= 12 and who.startswith(e.sender)
        clock_off = abs(e.ts - e.sent_ts) > self.REPLAY_CLOCK_OFF
        return (e.sender == who and clock_off) or cut_short

    def _caught_by_text(self, e) -> bool:
        b = self.blocks.get(e.matched) if e.matched else None
        return bool(b) and b["kind"] in ("text", "words", "repeat")

    REACT_KEEP = 200            # messages kept per channel to check reactions against
    REACT_HOURS = 6

    def verify_reaction(self, e) -> Optional[dict]:
        """For a message in an emoji reaction's shape: whether its code matches a message from the named person
        heard here on the same channel in the last few hours. Only then is it treated as a reaction."""
        parts = reaction_parts(e.text)
        if not parts:
            return None
        name, emoji, code = parts
        for who, text, sent, heard in reversed(self.heard_recent.get(e.channel or "", ())):
            if who != name or heard < e.ts - self.REACT_HOURS * 3600 or heard > e.ts + 5:
                continue
            for d in (0, -1, 1, -2, 2):
                if reaction_code(text, sent + d) == code:
                    self.stats["reactions"] = self.stats.get("reactions", 0) + 1
                    return {"to": name, "emoji": emoji}
        return None

    def _match_event(self, e: Event, count: bool = True):
        if self.is_own(e):
            return   # openHop never applies SpamGuard's blocks to the repeater's own messages
        # Same order openHop checks the rules in (see build_rules).
        rank = {"manual": 0, "hop": 1, "campaign": 2, "dedupe": 3, "rotation": 9}
        for key, b in sorted(self.blocks.items(), key=lambda kv: (10 if self.gated(kv[1]) else rank.get(kv[1].get("source"), 2),
                                                                   -kv[1]["created"])):
            if e.ts >= b["created"] - 1 and self.block_matches(b, e):
                e.matched = key
                if count:
                    if b.get("source") == "dedupe" and not b.get("announced"):
                        b["announced"] = True
                        self.note(f"Stopped a copy sent under another name: {self.describe(b)}")
                        self.ev({"type": "block", "event": "start", "key": key, "kind": b["kind"], "value": b["value"],
                                 "source": "dedupe", "reason": b.get("reason"), "exempt_sender": b.get("sender")})
                    b["hits"] = b.get("hits", 0) + 1
                    b["last_hit"] = e.ts
                    if e.random or e.garbage or noise_name(e.sender) or self.repeat_offender(e.sender, e.ts) \
                            or any(t > e.ts - 30 * 86400 for t in self.spam_marked.get(e.sender, ())):
                        b["last_spam"] = e.ts   # caught something that looks like spam, not just anyone
                    if b["kind"] == "imposter" and b.get("source") == "spoof":
                        # still catching copies: keep holding, for a few hours at most
                        b["expires"] = max(b["expires"], min(e.ts + self.SPOOF_HOLD_KEEP, b["created"] + self.SPOOF_HOLD_MAX))
                    self.stats["caught"] += 1
                    self.catches.append(e.ts)
                return

    # ---- ingest ----
    def ingest(self, packets: list[dict]) -> int:
        now = time.time()
        new = 0
        for p in sorted(packets, key=lambda x: x.get("timestamp") or 0):
            try:
                ptype = int(p.get("type", -1))
            except (TypeError, ValueError):
                continue
            self.fg_observe(p)
            self._type_note(p, ptype)
            self._kind_note(p, ptype)
            self._note_hash_size(p)
            if self.cfg.get("replay_watch"):
                try:
                    self._rw_packet(p, ptype)
                except Exception as ex:   # watching must never stop a packet being checked
                    log.debug("replay watch failed: %s", ex)
            if ptype == PAYLOAD_TYPE_ADVERT:
                if self.cfg.get("signed_watch"):
                    self._note_signer_key(p)
                self.learn_advert(p)
                continue
            if ptype != PAYLOAD_TYPE_GRP_TXT:
                continue
            key = str(p.get("packet_hash") or p.get("id"))
            if "transmitted" in p or "drop_reason" in p:
                v = self.verdict.setdefault(key, [False, False, None])
                v[0] = v[0] or bool(p.get("transmitted"))
                v[1] = v[1] or str(p.get("drop_reason") or "").startswith("Policy blocked")
                if len(v) < 3:
                    v.append(None)
                fm = self.FG_RULE_RE.match(str(p.get("drop_reason") or ""))
                if fm and not v[2]:
                    rid = int(fm.group(1))
                    v[2] = "floodguard" if rid in self.fg_rule_ids() else "rule"
                    # Which rule, so Messages can say why: one of SpamGuard's (by its key) or one of openHop's own
                    v[3:] = [next((k for k, i in self.rule_ids.items() if i == rid), "other")]
                while len(self.verdict) > 5000:
                    self.verdict.popitem(last=False)
            if key in self.seen_packets:
                self._note_echo(key, p)
                continue
            self.seen_packets[key] = now
            try:
                payload = bytes.fromhex(p.get("payload") or "")
            except ValueError:
                continue
            dec = decrypt_group_text(payload, self.cfg["channels"])
            if self.cfg.get("channel_discovery", True):
                try:
                    self._chan_note(payload, dec, float(p.get("timestamp") or now))
                except Exception as ex:   # counting must never stop a message being checked
                    log.debug("channel count failed: %s", ex)
            self.stats["channel_messages"] += 1
            if not dec:
                self.stats["unreadable"] += 1
                continue
            ts = float(p.get("timestamp") or now)
            e = Event(ts, parse_path(p.get("original_path")), dec["sender"] or "?", dec["text"], dec["channel"])
            e.packet = str(p.get("packet_hash") or "")
            e.rssi = _signal(p.get("rssi"))
            e.snr = _signal(p.get("snr"))
            # openHop records what this repeater sends itself with no path and no received signal
            e.local = (not e.path and "rssi" in p and "snr" in p and not p.get("rx_radio_id")
                       and not p.get("rssi") and not p.get("snr"))
            try:
                e.length = int(p.get("length") or 0) or len(payload) + 2 + len(e.path) * max(1, len((e.path or ["00"])[0]) // 2)
            except (TypeError, ValueError):
                e.length = len(payload)
            e.seen_at = now
            e.sent_ts = int(dec.get("sent") or 0)
            key_trusted = bool(dec.get("signed")) and bool(self.cfg.get("signed_watch")) \
                and self._note_signed(dec["signed"], e, key, key in self.counted_packets)
            e.keyed = key_trusted
            e.exempt = self.text_allowed(e.text) or self.is_own(e) or key_trusted or self.trusted_here(e.sender, e.channel)
            e.reaction = self.verify_reaction(e)
            # A name you've tied to a signing key only counts as that person when the message carries their
            # signature. Anything else under the name is treated as a stranger, so copying the name gets nothing.
            e.unverified = bool(self.cfg.get("signed_watch")) and not key_trusted and not e.local \
                and e.sender.casefold() in {v.casefold() for v in self.signer_bind.values()}
            e.replay = bool(self.cfg.get("replay_guard", True)) and not e.local and not e.exempt and self.replay_of(e)
            trusted = e.sender in self.allow_senders or self.trusted_here(e.sender, e.channel)
            e.name_score = name_score(e.sender, self.name_res, bool(self.cfg.get("punct_names")))
            if self.cfg.get("punct_names") and e.name_score >= self.cfg["name_score_threshold"] and key not in self.counted_packets \
                    and name_score(e.sender, self.name_res) < self.cfg["name_score_threshold"]:
                self._hist_bump(e.ts, "xn")   # counted as made up only because of the experimental check
            # Unreadable text only counts from names SpamGuard doesn't know: a regular whose radio sends
            # one garbled message is not a spammer.
            e.garbage = e.garbage and bool(self.cfg.get("detect_garbage", True)) and not trusted \
                and not self.is_known(e.sender)
            e.random = not trusted and (e.name_score >= self.cfg["name_score_threshold"] or e.obfuscated or e.garbage)
            h = self.sender_history.setdefault(e.sender, {"first": ts, "count": 0, "hops": set()})
            h["last"] = max(float(h.get("last") or 0), ts)
            if e.way_known is None and not e.local:
                self._note_way(e, first=not h["count"] and not self.is_known(e.sender))
            if e.random and not e.local:
                self.note_forged(e, ts)
            if trusted and e.first_hop not in h["hops"] and h["hops"] and not any(
                    hops_related(e.first_hop, x) for x in h["hops"]) \
                    and now - self._trust_warned.get(e.sender, 0) >= self.TRUST_WARN_SECONDS:
                # At most twice a day for one name: someone who moves about would otherwise fill the Activity list.
                self._trust_warned[e.sender] = now
                self.note(f"Trusted name '{e.sender}' arrived from a new place (first hop {e.first_hop}) - "
                          "names can be faked, so check this is really them")
            again = key in self.counted_packets  # read again after a restart: don't count it twice
            if not again and e.replay:
                self.stats["replays"] = self.stats.get("replays", 0) + 1
                self.replays.append(e.ts)
            if not again and not e.replay:   # a replayed copy says nothing about who is genuine
                h["count"] += 1
                self.counted_packets[key] = None
                while len(self.counted_packets) > 3000:
                    self.counted_packets.popitem(last=False)
            h["hops"].add(e.first_hop)
            if e.known_then is None:
                e.known_then = self.is_known(e.sender)
            if e.mode_then is None:
                e.mode_then = "pause" if self.cfg.get("paused") else self.cfg["mode"]
            if e.chan_then is None:
                ch0 = e.channel or "Public"
                e.chan_then = "watch" if ch0 in self.watch_channels else "botsafe" if ch0 in self.botsafe_channels else "full"
            if e.trust_then is None:
                e.trust_then = ("everywhere" if e.sender in self.allow_senders else
                                "channel" if (e.channel or "Public") in (self.trust_on.get(e.sender) or {}) else "none")
            if not e.replay and not e.local:
                self._note_slow_send(e)
            self._match_event(e, count=not again)
            if not again and not e.replay and not e.local and not e.exempt and not e.reaction:
                self._note_resend(e, key)
            if not again and not e.replay and not e.local:
                self._note_pubbot(e, key)
                self._note_broadcast(e)
            if not again and not e.local and e.machine:
                self._note_machine(e)
            if not e.replay and not e.local and not again:
                self._sense_note(e)
            if not again and not e.replay and not e.local and e.sender and e.sender not in ("?", "Unknown"):
                self._note_direction(e)
            if not again and e.sent_ts and e.sender and e.text:
                hr = self.heard_recent.setdefault(e.channel or "", collections.deque(maxlen=self.REACT_KEEP))
                hr.append((e.sender, e.text, e.sent_ts, e.ts))
                while len(self.heard_recent) > 40:
                    self.heard_recent.pop(next(iter(self.heard_recent)))
            if not again and not e.local and e.sent_ts and e.sender and not e.matched:
                ck = self.clocks.setdefault(self.name_family(e.sender), [])
                ck.append([round(e.ts), round(e.ts - e.sent_ts), e.first_hop or ""])
                del ck[:-20]
                while len(self.clocks) > 3000:
                    self.clocks.pop(next(iter(self.clocks)))
            if e.sender and e.sender not in ("?", "Unknown") and e.path and not e.local:
                self.last_way.pop(e.sender, None)
                self.last_way[e.sender] = [e.ts, ">".join(e.path[:4])]   # most recently heard last
                while len(self.last_way) > 3000:
                    self.last_way.pop(next(iter(self.last_way)))
                self.last_full.pop(e.sender, None)
                self.last_full[e.sender] = [e.ts, list(e.path[:20]), e.rssi, bool(e.keyed)]
                while len(self.last_full) > 1500:
                    self.last_full.pop(next(iter(self.last_full)))
                self._note_route_stretch(e)
            if not again and not e.replay and not e.local:
                self._note_sentence(e)
            if not e.matched and not again and not e.replay:
                home = h.setdefault("home", {})
                home[e.first_hop] = home.get(e.first_hop, 0) + 1   # where this person is usually heard from
                if e.path and not e.local and not e.unverified and not self._far_from_home(e) \
                        and not self._quarantined(e) \
                        and (e.first_hop in self.homes.get(e.sender, {}) or not self.attack_on(e.ts)):
                    near = self.near.setdefault(self.name_family(e.sender), [])
                    near.append(len(e.path))
                    del near[:-30]
                    fn = self.fam_names.setdefault(self.name_family(e.sender), set())
                    if len(fn) < 8:
                        fn.add(e.sender)
                    hm = self.homes.pop(e.sender, {})
                    hm[e.first_hop] = hm.get(e.first_hop, 0) + 1
                    if len(hm) > 8:   # keep the eight ways in heard most
                        hm = dict(sorted(hm.items(), key=lambda kv: -kv[1])[:8])
                    self.homes[e.sender] = hm   # most recently heard last
                    while len(self.homes) > 3000:
                        self.homes.pop(next(iter(self.homes)))
                    while len(self.near) > 3000:
                        self.near.pop(next(iter(self.near)))
                    while len(self.fam_names) > 3000:
                        self.fam_names.pop(next(iter(self.fam_names)))
            e.in_passing = self._held_in_passing(e)
            b = self.blocks.get(e.matched) if e.matched else None
            # Only blocks that hold PEOPLE back (repeater, route, link, lockdown), not spam-text blocks
            if b and not again and b["kind"] in PEOPLE_KINDS and b.get("source") != "junk" \
                    and not e.random and not e.obfuscated:
                self.held.append({"ts": e.ts, "sender": e.sender, "text": e.text[:160], "channel": e.channel,
                                  "path": ">".join(e.path) or "direct", "matched": e.matched,
                                  "packet": e.packet, "why": self.describe(b)})
            self.events.append(e)
            new += 1
        while len(self.seen_packets) > 5000:
            self.seen_packets.popitem(last=False)
        horizon = now - max(self.cfg["long_window_seconds"], self.cfg["dedupe_seconds"], self.cfg["window_seconds"],
                            3600) - 60   # the link-campaign check looks back an hour
        while self.events and self.events[0].ts < horizon:
            self.events.popleft()
        # Forget a name a day after it was last heard, not a day after it was first heard: a regular who is
        # still chatting must not turn back into a newcomer at the 24-hour mark.
        for s in [s for s, h in self.sender_history.items() if float(h.get("last") or h["first"]) < now - 86400]:
            del self.sender_history[s]
        if len(self.sender_history) > self.HISTORY_MAX:   # a flood of made-up names: keep the most recently heard
            drop = sorted(self.sender_history, key=lambda n: float(self.sender_history[n].get("last")
                                                                  or self.sender_history[n]["first"]))
            for s in drop[:len(self.sender_history) - int(self.HISTORY_MAX * 0.8)]:
                del self.sender_history[s]
        keep = max(int(self.cfg.get("slow_repeat_window_seconds", 86400)), 3600) + 3600
        for k in [k for k, v in self.slow_sends.items() if not v["ts"] or v["ts"][-1] < now - keep]:
            del self.slow_sends[k]
        return new

    # Blocks that mean several names are spamming at once (not one person repeating themselves)
    ATTACK_SOURCES = ("campaign", "hop", "rotation", "route-auto", "hop-route", "auto-lockdown", "lockdown", "linkhost", "budget")

    def attack_on(self, now: Optional[float] = None) -> bool:
        """Whether spam from several names is being stopped right now (within the last hour)."""
        now = now or time.time()
        for b in self.blocks.values():
            src = b.get("source")
            if src == "dedupe":
                if (b.get("last_hit") or 0) > now - 3600:   # copy-paste blocks sit quietly until they catch a copy
                    return True
            elif (src in self.ATTACK_SOURCES or b["kind"] == "lockdown") \
                    and max(b["created"], b.get("last_hit") or 0) > now - 3600:
                return True
        return False

    REPEAT_OFFENCES = 2   # repeat holds started against one name within a day before it is treated more strictly

    def repeat_offender(self, name: str, now: Optional[float] = None) -> bool:
        """A name SpamGuard has already had to hold for repeating, more than once, in the last day."""
        now = now or time.time()
        return sum(1 for t in self.offences.get(name, ()) if t > now - 86400) >= self.REPEAT_OFFENCES

    def _copied_from_elsewhere(self, who: str, hops) -> bool:
        """A known name whose messages all came in through repeaters that person is never heard through: most likely
        someone copying the name, so the person themselves shouldn't be held or marked as a repeat offender."""
        # hops: first repeater -> how many of these very messages came that way. They may already have been
        # counted as a usual way in when they arrived, so take them off before judging.
        if isinstance(hops, dict):
            seen = {h: n for h, n in hops.items() if h}
        else:
            seen = dict.fromkeys((h for h in hops if h), 0)
        if not seen or not self.is_known(who):
            return False
        hm = {h: n - seen.get(h, 0) for h, n in (self.homes.get(who) or {}).items()}
        hm = {h: n for h, n in hm.items() if n > 0}
        if sum(hm.values()) < 5:
            return False
        return all(h not in hm and not any(hops_related(h, x) for x in hm) for h in seen)

    LOCAL_HOPS = 4    # a name nearly always heard within this many hops counts as local
    FAR_HOPS = 8      # ...and its name arriving from this far, through a repeater it never uses, looks copied

    SPOOF_HOLD_KEEP = 3600   # a copy-hold that keeps catching things lasts this much longer each time
    SPOOF_HOLD_MAX = 4 * 3600   # ...but no longer than this from when it started

    def name_family(self, who: str) -> str:
        """Names that differ only by spaces, dashes, dots or capitals ("Sam-Lowmesh", "Sam Lowmesh") are one person
        for the copied-name check. Names with no letters or digits stay as they are."""
        f = re.sub(r"[^0-9a-z]", "", str(who or "").casefold())
        return f if len(f) >= 4 else str(who or "")

    def _family_homes(self, who: str) -> dict:
        hm: dict = {}
        for n in self.fam_names.get(self.name_family(who), ()) or (who,):
            for h, c in (self.homes.get(n) or {}).items():
                hm[h] = hm.get(h, 0) + c
        return hm

    def _usual_hops(self, who: str) -> Optional[int]:
        d = sorted(self.near.get(self.name_family(who)) or ())
        return d[int(0.9 * (len(d) - 1))] if len(d) >= 6 else None

    def _local(self, who: str) -> bool:
        u = self._usual_hops(who)
        return u is not None and u <= self.LOCAL_HOPS

    def _far_from_home(self, e) -> bool:
        """A local name (usually a few hops away) suddenly arriving from far off through a repeater it is never
        heard through: someone copying the name from elsewhere on the mesh, not the person. Experimental."""
        if not self.cfg.get("spoof_watch") or not e.path or len(e.path) < self.FAR_HOPS or not self._local(e.sender):
            return False
        hm = self._family_homes(e.sender)
        return e.first_hop not in hm and not any(hops_related(e.first_hop, x) for x in hm)

    def _quarantined(self, e) -> bool:
        """A far arrival through a repeater this person (or a near-identical name) is never heard through. It must
        not count towards who the person is, or a copy could rewrite their usual ways in within a few messages."""
        if not self.cfg.get("spoof_watch") or not e.path or len(e.path) < self.FAR_HOPS:
            return False
        hm = self._family_homes(e.sender)
        near = self.near.get(self.name_family(e.sender)) or []
        if len(near) < 3 or sum(hm.values()) < 3 or not self._local(e.sender):
            return False
        return e.first_hop not in hm and not any(hops_related(e.first_hop, x) for x in hm)

    CLOCK_OFF = 86400   # a device clock this far out, under a name whose own device keeps good time

    def _other_device(self, e) -> bool:
        """The name's device clock is far out, but the same name (or family) was heard with a good clock in the
        last week: a different device using the name. Experimental."""
        if not self.cfg.get("spoof_watch") or not e.sent_ts or abs(e.ts - e.sent_ts) < self.CLOCK_OFF:
            return False
        return any(abs(off) < 600 and e.ts - t < 7 * 86400
                   for t, off, *_ in self.clocks.get(self.name_family(e.sender), ()))

    def _good_clock_via(self, who: str, hop: str) -> bool:
        """This person's own device (its clock right) has been heard through this repeater in the last month."""
        now = time.time()
        return any(len(x) > 2 and x[2] and (x[2] == hop or hops_related(x[2], hop)) and abs(x[1]) < 600
                   and now - x[0] < 30 * 86400 for x in self.clocks.get(self.name_family(who), ()))

    def _forget_way_in(self, who: str, hop: str) -> None:
        """A repeater a copy of this name came through is not one of the person's usual ways in."""
        for n in self.fam_names.get(self.name_family(who), ()) or (who,):
            hm = self.homes.get(n)
            if hm:
                for h in [h for h in hm if h == hop or hops_related(h, hop)]:
                    hm.pop(h, None)

    def _two_places(self, e, window) -> bool:
        """The same name (or family) heard nearby through a usual way in, and from far off through somewhere it
        never uses, within ten minutes: the far one is the copy. Experimental."""
        if not self.cfg.get("spoof_watch") or not e.path or len(e.path) < self.FAR_HOPS:
            return False
        hm = self._family_homes(e.sender)
        if e.first_hop in hm or any(hops_related(e.first_hop, x) for x in hm):
            return False
        fam = self.name_family(e.sender)
        return any(x is not e and self.name_family(x.sender) == fam and abs(x.ts - e.ts) <= 600 and x.path
                   and len(x.path) <= self.LOCAL_HOPS and x.first_hop in hm and not x.matched for x in window)

    # Which way a name's messages come from. The first repeater alone is not enough: people near each other share
    # it, so a copy of a name can arrive by the very repeater the real person uses. The few hops after it differ.
    DIR_MIN = 8            # messages learnt before a name's direction is judged
    DIR_DAYS = 2           # ... and the days they came on: a burst on one day doesn't make a baseline
    DIR_HOPS = 4           # the hops nearest the sender that make up its direction
    DIR_PROMOTE_DAYS = 2   # a new direction seen on this many days, with nothing against it, becomes usual
    DIR_KEEP = 7 * 86400   # copies remembered this long for the People page
    COPY_WAY_TTL = 3 * 86400   # a copy held by a repeater the real person never uses

    @staticmethod
    def _clean_dir(v, now: float) -> Optional[dict]:
        """A saved direction record, checked field by field (the state file is not trusted)."""
        if not isinstance(v, dict):
            return None
        def counts(x, lim):   # noqa: E306
            if not isinstance(x, dict):
                return {}
            out = {str(h)[:20]: int(n) for h, n in x.items()
                   if isinstance(n, int) and not isinstance(n, bool) and 0 < n < 10 ** 9}
            return dict(sorted(out.items(), key=lambda kv: -kv[1])[:lim])
        hexes = lambda x: [str(h)[:6].upper() for h in x if isinstance(h, str) and HEX_HOP.fullmatch(str(h)[:6].upper())][:8] \
            if isinstance(x, list) else []   # noqa: E731
        d = {"h": counts(v.get("h"), 24), "all": counts(v.get("all"), 64), "p": counts(v.get("p"), 8),
             "n": int(v["n"]) if isinstance(v.get("n"), int) and not isinstance(v.get("n"), bool) and v["n"] >= 0 else 0,
             "dd": sorted({int(x) for x in v["dd"] if isinstance(x, int) and not isinstance(x, bool) and 0 < x < 10 ** 6})[-3:]
             if isinstance(v.get("dd"), list) else None,
             "last": float(v["last"]) if isinstance(v.get("last"), (int, float)) and 0 <= v["last"] <= now + 60 else 0.0,
             "pend": {}, "bad": hexes(v.get("bad")), "auto": hexes(v.get("auto")), "copies": [],
             "who": str(v["who"])[:40] if isinstance(v.get("who"), str) else "",
             "up": str(v["up"])[:140] if isinstance(v.get("up"), str) else ""}
        for k, days in (v.get("pend") or {}).items() if isinstance(v.get("pend"), dict) else ():
            if isinstance(days, list):
                d["pend"][str(k)[:20]] = [int(x) for x in days if isinstance(x, int) and not isinstance(x, bool)][-4:]
        for c in v.get("copies") or [] if isinstance(v.get("copies"), list) else ():
            if isinstance(c, list) and len(c) in (4, 5) and isinstance(c[0], (int, float)) and now - c[0] < SpamGuard.DIR_KEEP \
                    and isinstance(c[1], str) and c[2] in ("amber", "red") and isinstance(c[3], list):
                d["copies"].append([float(c[0]), c[1][:30], c[2], [str(x)[:12] for x in c[3]][:4]]
                                   + ([c[4][:140]] if len(c) == 5 and isinstance(c[4], str) else []))
        d["copies"] = d["copies"][-30:]
        if d["dd"] is None:   # saved before 6.46: a baseline that was already being judged stays judged
            d["dd"] = [0, 1] if d["n"] >= SpamGuard.DIR_MIN else []
        return d if d["n"] or d["copies"] else None

    def _dir_rec(self, who: str, create: bool = False) -> Optional[dict]:
        fam = self.name_family(who)
        d = self.dirs.get(fam)
        if d is None and create:
            while len(self.dirs) >= 3000:
                self.dirs.pop(next(iter(self.dirs)))
            d = self.dirs[fam] = {"h": {}, "all": {}, "p": {}, "n": 0, "last": 0.0, "pend": {}, "bad": [], "auto": [], "copies": [],
                                  "dd": []}
        return d

    @staticmethod
    def _hop_in(hop: str, hops) -> bool:
        return hop in hops or any(hops_related(hop, x) for x in hops)

    def _direction(self, e) -> Optional[str]:
        """"usual" when one of the hops just after the first is one this name's messages normally take, "new" when
        none is, None when there is not enough history (or the copied-name check is off)."""
        if not self.cfg.get("spoof_watch") or not e.path or len(e.path) < 3 or e.local:
            return None
        d = self.dirs.get(self.name_family(e.sender))
        if not d or d["n"] < self.DIR_MIN or len(d.get("dd") or ()) < self.DIR_DAYS:
            return None
        return "usual" if any(self._hop_in(h, d["h"]) for h in e.path[1:self.DIR_HOPS]) else "new"

    def _learn_direction(self, e, d: Optional[dict] = None) -> None:
        d = d or self._dir_rec(e.sender, create=True)
        def bump(c, k, lim):   # noqa: E306
            c[k] = c.pop(k, 0) + 1
            if len(c) > lim:
                c.pop(min(c, key=c.get))
        for h in e.path[:self.DIR_HOPS]:
            bump(d["h"], h, 24)
        for h in e.path[:20]:
            bump(d["all"], h, 64)
        bump(d["p"], ">".join(e.path[:2]), 8)
        d["up"] = ">".join(e.path[:20])   # a recent route of the real person's, for the map
        day = int(e.ts // 86400)
        dd = d.setdefault("dd", [])
        if day not in dd:
            dd.append(day)
            del dd[:-3]
        d["n"] += 1
        d["last"] = max(d["last"], e.ts)

    def _copy_signs(self, e, d: dict) -> dict:
        """Why a message from a new direction may be someone else using the name. Red signs are strong enough to
        hold the copy; amber ones are shown, never acted on."""
        red, amber = [], ["new"]
        if self._other_device(e):
            red.append("device")
        way = [h for h in e.path[:3] if self._hop_in(h, d["bad"])]
        if way:
            red.append("earlier" if any(self._hop_in(h, d["auto"]) for h in way) else "marked")
        rh = self.route_history(e.path, who=e.sender)
        if rh and rh["spam"] + rh["spoof"] >= 2 and rh["known"] == 0:
            amber.append("route")
        return {"level": "red" if red else "amber", "signs": red + amber}

    def _copy_hop(self, who: str, path) -> Optional[str]:
        """The repeater to hold a copy of this name by: the first on its route that the real person's messages never
        pass through, so the person is untouched wherever they are heard from. None when there isn't one."""
        d = self.dirs.get(self.name_family(who)) or {}
        mine = set(d.get("all") or {}) | set(self._family_homes(who))
        for h in list(path or [])[:3]:
            if h and h != "DIRECT" and not self._hop_in(h, mine):
                return h
        return None

    def _release_way(self, e) -> None:
        """The name's own device (its clock right), still by one of its usual directions, heard by a way that was
        held as a copy's: the person's route has changed. Stop treating that way as a copy's, and let an automatic
        hold on it go. (A copy with its clock put right, from its own direction, doesn't end the hold.)"""
        d = self.dirs.get(self.name_family(e.sender))
        if not d or not d["auto"] or not e.sent_ts or abs(e.ts - e.sent_ts) >= 600 or not e.path:
            return
        ways = [h for h in d["auto"] if self._hop_in(h, e.path[:3])]   # (ways you marked yourself stay marked)
        if not ways or not any(self._hop_in(h, d["h"]) for h in e.path[1:self.DIR_HOPS] if h not in ways) or not any(abs(off) < 600 for _t, off, *_r in self.clocks.get(self.name_family(e.sender), ())):
            return
        d["auto"] = [h for h in d["auto"] if h not in ways]
        d["bad"] = [h for h in d["bad"] if h not in ways]
        for k, b in self.blocks.items():
            if b["kind"] == "imposter" and b.get("source") == "spoof" and b.get("who") == e.sender \
                    and any(self._hop_in(str(b["value"]), [h]) for h in ways):
                b["expires"] = min(b["expires"], e.ts)
                self.suppressed[k] = e.ts + 86400   # not made again from the copies still in view
                self.note(f"'{e.sender}' was heard from their own device by a way held as a copy's, so that hold ends")

    def _note_direction(self, e) -> None:
        """Judge and learn the direction of one message (once, when it is first read)."""
        self._release_way(e)
        e.direction = self._direction(e)
        if not e.direction:
            if self.cfg.get("spoof_watch") and e.path and len(e.path) >= 3 and not e.local and not e.matched \
                    and not e.unverified and not self._quarantined(e) and not self._far_from_home(e):
                self._learn_direction(e)
            return
        d = self.dirs[self.name_family(e.sender)]
        if e.direction == "usual":
            if not e.matched and not e.unverified:
                self._learn_direction(e, d)
            return
        e.copy = self._copy_signs(e, d)
        d["who"] = e.sender
        d["copies"] = [c for c in d["copies"] if e.ts - c[0] < self.DIR_KEEP][-29:] + \
            [[e.ts, ">".join(e.path[:3]), e.copy["level"], e.copy["signs"], ">".join(e.path[:20])]]
        if e.copy["level"] == "red" or e.matched or "route" in e.copy["signs"]:
            return   # (a direction other names' spam has used doesn't settle in as this name's own)
        # A real change of route (a move, a new repeater) settles in: seen on two days with nothing against it.
        key = ">".join(e.path[1:3])
        days = d["pend"].setdefault(key, [])
        day = int(e.ts // 86400)
        if day not in days:
            days.append(day)
            del days[:-4]
        while len(d["pend"]) > 12:
            d["pend"].pop(next(iter(d["pend"])))
        if len(days) >= self.DIR_PROMOTE_DAYS:
            d["pend"].pop(key, None)
            self._learn_direction(e, d)

    COPY_SIGNS = {"device": "It was sent from a different device than the one this name normally uses",
                  "marked": "You marked a copy of this name that came the same way",
                  "earlier": "An earlier copy of this name came the same way",
                  "new": "It came from a direction this name's messages don't normally come from",
                  "route": "Other unknown names sent spam by the same route this week"}

    def _copy_row(self, c) -> Optional[dict]:
        """A message's copy signs in words, for the Messages page (saved records are checked, not trusted)."""
        if not isinstance(c, dict) or c.get("level") not in ("amber", "red"):
            return None
        signs = [self.COPY_SIGNS[x] for x in c.get("signs") or [] if isinstance(x, str) and x in self.COPY_SIGNS]
        return {"level": c["level"], "signs": signs[:4]}

    def copy_record(self, name: str, now: Optional[float] = None) -> Optional[dict]:
        """For the People page: the ways this name is usually heard from, and messages in the last week that came
        from somewhere else, grouped by where they came from, each with a level."""
        now = now or time.time()
        d = self.dirs.get(self.name_family(name))
        if not d:
            return None
        usual = [{"route": k, "n": n} for k, n in sorted(d["p"].items(), key=lambda kv: -kv[1])[:4]]
        groups: dict = {}
        for ts, route, level, signs, *_ in d["copies"]:
            if now - ts >= self.DIR_KEEP:
                continue
            k = ">".join(route.split(">")[:2])
            g = groups.setdefault(k, {"route": k, "n": 0, "red": 0, "last": 0, "signs": []})
            g["n"] += 1
            g["red"] += level == "red"
            g["last"] = max(g["last"], ts)
            for x in signs:
                if x not in g["signs"]:
                    g["signs"].append(x)
        others = sorted(groups.values(), key=lambda g: (-g["red"], -g["last"]))[:4]
        short = {"device": "a different device", "marked": "the same way as a copy you marked",
                 "earlier": "the same way as an earlier copy", "route": "a route spam uses"}
        for g in others:
            g["level"] = "red" if g["red"] else "amber"
            g["signs"] = [short[x] for x in g["signs"] if x in short][:3]
        holds = [{"hop": str(b["value"]), "until": b["expires"]} for b in self.blocks.values()
                 if b["kind"] == "imposter" and b.get("who") == name and b["expires"] > now][:3]
        return {"usual": usual, "others": others, "learnt": d["n"], "holds": holds,
                "red": sum(g["red"] for g in others), "amber": sum(g["n"] - g["red"] for g in others)}

    BUSY_HOME_PEOPLE = 5   # known people who usually start at a repeater before one sign can't block it alone

    def _busy_home(self, hop: str) -> bool:
        n = 0
        for who, hm in self.homes.items():
            if hm.get(hop, 0) >= 3 and self.is_known(who):
                n += 1
                if n >= self.BUSY_HOME_PEOPLE:
                    return True
        return False

    def _unlearn_homes(self, who: str, hops) -> None:
        """Take back usual-way-in counts that came from messages now judged to be someone copying the name."""
        hm = self.homes.get(who)
        if not hm:
            return
        for h, n in hops.items():
            if h in hm:
                left = hm[h] - max(1, n)
                if left > 0:
                    hm[h] = left
                else:
                    hm.pop(h)

    def _offence(self, name: str, now: float) -> None:
        self.offences.setdefault(name, []).append(now)
        del self.offences[name][:-20]
        while len(self.offences) > 500:
            self.offences.pop(next(iter(self.offences)))

    def _sense_label(self, key: str, text: str, lab: str) -> None:
        """Learn from (or forget) one of your marks. Always runs, so marks made before switching it on still count."""
        if not text.strip():
            return
        old = self.sense_learned.pop(key, None)
        if old in ("spam", "not_spam"):
            self.sense.learn(text, 1 if old == "spam" else 0, -3.0)
        if lab in ("spam", "not_spam"):
            self.sense.learn(text, 1 if lab == "spam" else 0, 3.0)
            self.sense_learned[key] = lab
            while len(self.sense_learned) > 1000:
                self.sense_learned.pop(next(iter(self.sense_learned)))

    def _sense_note(self, e) -> None:
        """Score one message. A spam-like one is remembered against its name (a hold needs several,
        see the check in decide); anything else teaches the model what ordinary chat here looks like."""
        c = self.cfg
        if not c.get("text_sense") or e.exempt or e.reaction or e.sender in self.allow_senders or len(e.text.strip()) < 14 \
                or self.earned_known(e.sender):
            return   # people SpamGuard knows are never held by it
        if e.packet in self.sense_seen:
            return
        self.sense_seen[e.packet] = None
        while len(self.sense_seen) > 3000:
            self.sense_seen.popitem(last=False)
        if self.label_of({"packet": e.packet, "sender": e.sender, "text": e.text}) == "spam":
            return
        sn = self.sense
        if sn.ready():
            sc = sn.score(e.text)
            if sc >= sn.line():
                lst = self.sense_sends.setdefault(f"{e.sender}|{e.channel}", [])
                if not lst or e.ts - lst[-1]["ts"] >= 20 or lst[-1]["text"] != e.text:
                    lst.append({"ts": e.ts, "text": e.text})
                    del lst[:-12]
                    while len(self.sense_sends) > 500:
                        self.sense_sends.pop(next(iter(self.sense_sends)))
                return
            if not e.matched:
                sn.note_ham(sc)
        if not e.matched:
            sn.learn(e.text, 0)

    def is_public_channel(self, name: str) -> bool:
        return (self.cfg.get("channels") or {}).get(name) == PUBLIC_CHANNEL_KEY

    def _hist_bump(self, ts: float, key: str) -> None:
        """Small per-hour counters (kept 8 days with the rest of the history) that the advisor judges from."""
        hour = str(int(ts // 3600 * 3600))
        h = self.hist.setdefault(hour, {"m": 0, "c": 0, "x": 0, "g": 0, "a": 0.0, "h": {}})
        h[key] = int(h.get(key) or 0) + 1

    def _hist_sum(self, key: str, since: float = 0.0) -> int:
        return sum(int(v.get(key) or 0) for k, v in self.hist.items() if int(k) >= since)

    def advisor(self) -> dict:
        """Suggestions only. Each family is ready once the numbers it depends on have settled: at least 3 days of
        traffic, 200 messages, and an hourly busy-time figure that moved less than 10 percent when the newest day was
        added. Nothing here changes a setting."""
        now = time.time()
        c = self.cfg
        hrs = {int(k): v for k, v in self.hist.items() if (v.get("m") or 0) > 0}
        msgs = sum(int(v["m"]) for v in hrs.values())
        days = (now - min(hrs)) / 86400 if hrs else 0.0
        days = min(days, 8.0)

        def p95(vals):
            vals = sorted(vals)
            return vals[min(len(vals) - 1, int(0.95 * len(vals)))] if vals else 0

        allv = [int(v["m"]) for v in hrs.values()]
        older = [int(v["m"]) for k, v in hrs.items() if k < now - 86400]
        moved = None
        if older and p95(older):
            moved = abs(p95(allv) - p95(older)) / p95(older)
        steady = days >= 3 and msgs >= 200 and moved is not None and moved <= 0.10
        if steady:
            traffic_note = "Your traffic has settled."
        elif days < 3 or msgs < 200:
            traffic_note = f"Gathering: {days:.1f} of 3 days and {msgs} of 200 messages."
        else:
            traffic_note = "Your busy-time figure is still moving, so this keeps watching."
        prog = min(1.0, days / 3.0, msgs / 200.0)
        fams = []
        # protection level: the existing preview does the work
        pv = self.preview_summary()
        sug = pv.get("suggested")
        cur = int(c.get("level", 50))
        lvl = {"key": "level", "label": "Protection level", "ready": bool(steady and pv.get("levels")), "progress": round(prog, 2),
               "status": traffic_note, "suggestion": None}
        if lvl["ready"] and sug is not None and not pv.get("early") and int(sug) != cur:
            lvl["suggestion"] = {"text": f"Try {level_name(sug)} ({sug}) instead of {level_name(cur)} ({cur}).",
                                 "why": "It is where spam stops and people chatting normally aren't held, from the messages you marked.",
                                 "set": {"level": int(sug)}}
        elif lvl["ready"] and pv.get("early"):
            lvl["status"] = traffic_note + " Mark at least 5 held messages to firm up the level suggestion."
        fams.append(lvl)
        d3 = now - 3 * 86400
        # Public bot filter
        pb = self._hist_sum("pb", d3)
        f = {"key": "public_bots", "label": "Bots on Public", "ready": False, "progress": round(prog, 2), "suggestion": None}
        if not c.get("public_bots"):
            f["status"] = "Off. Switch it on in count-only mode to find out how many bot messages Public gets."
        elif c.get("public_bots_log_only", False):
            f["ready"] = bool(steady)
            if not steady:
                f["status"] = traffic_note
            elif pb >= 5:
                f["status"] = f"Counted {pb} bot messages on Public in the last 3 days."
                f["suggestion"] = {"text": "Start stopping them.", "why": f"{pb} bot messages on Public in 3 days. Turn off 'count only' in the settings.",
                                   "set": {"public_bots_log_only": False}}
            else:
                f["status"] = f"Only {pb} bot messages on Public in 3 days. Not worth stopping yet."
        else:
            f["ready"] = True
            f["status"] = f"Stopping them. {pb} seen in the last 3 days."
        fams.append(f)
        # reworded spam
        marks = sum(1 for v in self.labels.values() if v == "spam")
        sw = self._hist_sum("sw", d3)
        sh = self._hist_sum("sh", d3)
        f = {"key": "text_sense", "label": "Reworded spam", "ready": False, "progress": round(min(1.0, marks / 5.0), 2), "suggestion": None}
        if not c.get("text_sense"):
            f["status"] = "Off." + (" You have marked enough spam for it to learn from." if marks >= 5 else f" Mark {5 - marks} more spam messages first.")
        elif c.get("text_sense_log_only", True):
            f["ready"] = marks >= 5
            if marks < 5:
                f["status"] = f"Learning: {marks} of 5 spam marks."
            elif sw == 0:
                f["status"] = "Nothing has looked like reworded spam in the last 3 days, so there is nothing to act on."
            else:
                f["status"] = f"It would have held {sw} time{'s' if sw != 1 else ''} in the last 3 days. Check the Activity notes first."
                if sw >= 3 and steady:
                    f["suggestion"] = {"text": "Check its notes, then let it hold.", "why": f"{sw} would-have-held records. Read them in Activity; if they are all spam, turn off 'record only'.",
                                       "set": None}
        else:
            f["ready"] = True
            f["status"] = f"Holding for real. Held {sh} time{'s' if sh != 1 else ''} in the last 3 days."
        fams.append(f)
        # double sends
        rs, rt = self._hist_sum("rs", d3), self._hist_sum("rt", d3)
        f = {"key": "quick_resend_hold", "label": "Double sends", "ready": bool(steady), "progress": round(prog, 2), "suggestion": None}
        if c.get("quick_resend_hold"):
            f["status"] = f"Stopping repeats. {rs} double sends and {rt} retries in the last 3 days."
        elif not steady:
            f["status"] = traffic_note
        elif rs >= 10 and rt <= rs * 0.3:
            f["status"] = f"{rs} double sends in 3 days, only {rt} retries."
            f["suggestion"] = {"text": "Stop the repeat sends.", "why": f"{rs} double sends cost airtime, and few look like genuine retries ({rt}).",
                               "set": {"quick_resend_hold": True}}
        else:
            f["status"] = f"{rs} double sends and {rt} retries in 3 days. Not enough to be worth stopping."
        fams.append(f)
        return {"days": round(days, 1), "messages": msgs, "steady": steady, "families": fams,
                "note": "Suggestions only. Nothing changes until you press the button."}

    def _xp_count(self, events) -> None:
        """New arrivals left off Missed spam, counted once each message has settled (campaigns have had time to show)."""
        if not self.cfg.get("newcomer_quiet"):
            return
        now = time.time()
        for e in events:
            if e.xp_counted or now - e.ts < 120 or e.local:
                continue
            e.xp_counted = True
            cc = self.clusters.get(e.campaign) if e.campaign is not None else None
            m = {"caught_by": e.matched, "random": e.random, "obfuscated": e.obfuscated, "known": self.is_known(e.sender),
                 "campaign_senders": len(cc["senders"]) if cc else 0, "channel": e.channel, "text": e.text,
                 "way_known": e.way_known, "new_via": e.new_via, "machine": e.machine}
            if self._q_classify(m)[1].startswith(self.Q_UNLISTED_NEW):
                self._hist_bump(e.ts, "xq")

    def experimental_week(self) -> dict:
        """What each experimental setting did in the last 7 days, shown next to it, so you can judge whether to keep it."""
        d = time.time() - 7 * 86400
        c = self.cfg
        rw = sum(1 for f in self.rw_flags if f["ts"] >= d)
        n = {"punct_names": self._hist_sum("xn", d), "newcomer_quiet": self._hist_sum("xq", d),
             "replay_watch": rw, "renew_holds": self._hist_sum("xr", d)}
        text = {"punct_names": "{} message{} came from names of that shape and counted as made up",
                "newcomer_quiet": "{} message{} from new arrivals left off Missed spam",
                "replay_watch": "{} packet{} flagged as possible replays",
                "renew_holds": "{} hold{} renewed while still catching spam"}
        return {k: {"on": bool(c.get(k)), "n": v, "text": "Last 7 days: " + text[k].format(v, "" if v == 1 else "s") + "."}
                for k, v in n.items()}

    def experiments_summary(self) -> dict:
        """What the experiments saw over the history kept, for the evidence log and the advisor."""
        d = time.time() - 3 * 86400
        return {"public_bots_3d": self._hist_sum("pb", d), "sense_would_hold_3d": self._hist_sum("sw", d), "sense_held_3d": self._hist_sum("sh", d),
                "double_sends_3d": self._hist_sum("rs", d), "retries_3d": self._hist_sum("rt", d)}

    def _note_pubbot(self, e, packet_key) -> None:
        """A bot command or bot reply on Public: counted with the airtime it used. Nothing is stopped here;
        the rules (when switched on and not record-only) do that in openHop."""
        if not self.cfg.get("public_bots") or self.is_own(e) or not self.is_public_channel(e.channel):
            return
        if not bot_shaped(e.text):
            self._note_template_bot(e)
            return
        v = self.verdict.get(packet_key) or [False]
        ms = self.airtime_ms(e.length) * (2 if v[0] else 1)
        self.stats["pubbots"] += 1
        self.stats["pubbot_ms"] += int(ms)
        self.pubbots.append((e.ts, ms))
        self._hist_bump(e.ts, "pb")

    BOT_CAST_GAP = 600         # the same text on Public and another channel within this many seconds is one broadcast
    BOT_CAST_MIN = 3           # broadcasts in a week, over at least two days, before a name counts as a bot
    BOT_CAST_CHARS = 25        # shorter messages ("test", greetings) never count

    def _note_broadcast(self, e) -> None:
        """Experimental: a name that posts one long message to Public and to another channel within minutes, on
        several occasions over more than one day, is a scheduled bot (daily notices, facts, weather). Tagged
        as a bot for People and the map; with hold, its Public posts are held for a day at a time."""
        mode = self.cfg.get("bot_broadcasts") or "off"
        if mode not in ("watch", "hold") or not e.sender or e.sender in ("?", "Unknown") or self.is_own(e) \
                or e.reaction or len(e.norm) < self.BOT_CAST_CHARS:
            return
        sent = self.__dict__.setdefault("_cast_sent", collections.OrderedDict())
        k = (e.sender, e.norm)
        prev = [x for x in sent.pop(k, []) if e.ts - x[0] <= self.BOT_CAST_GAP]
        chans = {c for _, c in prev}
        cast = bool(prev) and e.channel not in chans and (self.is_public_channel(e.channel)
                                                          or any(self.is_public_channel(c) for c in chans))
        sent[k] = (prev + [(e.ts, e.channel)])[-6:]
        while len(sent) > 3000:
            sent.popitem(last=False)
        if not cast:
            return
        casts = self.__dict__.setdefault("bot_casts", {})
        rec = casts.setdefault(e.sender, {"ts": [], "path": None, "tagged": None})
        if not rec["ts"] or e.ts - rec["ts"][-1] > self.BOT_CAST_GAP:   # one broadcast to three channels counts once
            rec["ts"] = [t for t in rec["ts"] if t > e.ts - 7 * 86400] + [e.ts]
        rec["path"] = list(e.path[:3]) or rec["path"]
        while len(casts) > 200:
            casts.pop(min(casts, key=lambda n: casts[n]["ts"][-1] if casts[n]["ts"] else 0))
        days = {int(t // 86400) for t in rec["ts"]}
        if len(rec["ts"]) < self.BOT_CAST_MIN or len(days) < 2:
            return
        if not rec["tagged"]:
            rec["tagged"] = e.ts
            mins = sorted(int(t % 86400) // 60 for t in rec["ts"])
            at = f" at about {mins[len(mins) // 2] // 60:02d}:{mins[len(mins) // 2] % 60:02d} UTC" if mins[-1] - mins[0] <= 45 else ""
            self.note(f"'{str(e.sender)[:24]}' posts the same message to Public and other channels{at}, like a scheduled bot"
                      + (". Its Public posts are now held for a day at a time; trust the name to let them through."
                         if mode == "hold" else ". Tagged as a bot (watch only)."))
            self._important = True
        if mode != "hold" or e.sender in self.allow_senders or self.trusted_here(e.sender, "Public"):
            return
        public = next((n for n in self.cfg["channels"] if self.is_public_channel(n)), "Public")
        bk = "pubbot:" + hashlib.sha1(f"{e.sender}|{public}|cast".encode(), usedforsecurity=False).hexdigest()[:10]
        if bk in self.blocks or self.suppressed.get(bk, 0) > time.time():
            return
        if self._add_block(bk, "burst", e.sender, "Posts the same message to Public and other channels, like a scheduled bot",
                           "pubbot", channel=public, ttl=86400, from_ts=e.ts):
            self._important = self.sync_pending = self._urgent_sync = True

    def rule_report(self, days: int = 7) -> list:
        """How each block has done over the last week, for the Blocks page: messages it caught, how many names,
        how many of those you said were spam and how many not spam, how long it holds, and whether it is still
        catching anything. Counts only; it never changes a block. Worked out at most every two minutes."""
        at, cached = getattr(self, "_rr_cache", (0.0, []))
        if time.time() - at < 120:
            return cached
        try:
            rows, _src = self._q_rows(days)
        except Exception as e:   # a display extra: keep the last report
            log.warning("Couldn't work out how the blocks are doing: %s", e)
            return cached
        by: dict = {}
        for r in rows:
            k = r.get("caught_by")
            if not k or r.get("own"):
                continue
            e = by.setdefault(k, {"key": k, "kind": r.get("caught_kind"), "messages": 0, "names": set(), "spam": 0, "genuine": 0,
                                  "first": r["ts"], "last": r["ts"]})
            e["messages"] += 1
            e["names"].add(r.get("sender"))
            e["first"], e["last"] = min(e["first"], r["ts"]), max(e["last"], r["ts"])
            lab = self.labels.get(str(r.get("packet") or "")) or self.labels.get(f"{r.get('sender')}|{r.get('text')}")
            if lab == "spam":
                e["spam"] += 1
            elif lab == "not_spam":
                e["genuine"] += 1
        now = time.time()
        out = []
        for e in by.values():
            b = self.blocks.get(e["key"])
            e["names"] = len(e["names"])
            e["repeats"] = max(0, e["messages"] - e["names"])   # catches of a name already caught by this block
            e["spam_rate"] = round(100 * e["spam"] / (e["spam"] + e["genuine"])) if e["spam"] + e["genuine"] else None
            e["age_days"] = round((now - b["created"]) / 86400, 1) if b else None
            e["live"] = bool(b)
            e["describe"] = self.describe(b) if b else None
            e["hold_hours"] = round((b["expires"] - b["created"]) / 3600, 1) if b and b["expires"] - now < PERMANENT_SECONDS / 2 else None
            e["renewed"] = int(b.get("renewed") or 0) if b else 0
            e["catching"] = e["last"] > now - 86400
            out.append(e)
        out.sort(key=lambda x: -x["messages"])
        out = out[:15]
        self._rr_cache = (time.time(), out)
        return out

    def quality_report(self, days: int = 7) -> dict:
        """How well the blocks and holds did against what you answered, over the last week: caught, missed,
        wrongly held, and how much got through before the first catch. Every figure counts only messages you
        answered, so each one is a floor, never an accuracy rate. Reading only: nothing here changes a rule.
        Worked out at most every two minutes."""
        at, cached = getattr(self, "_qr_cache", (0.0, None))
        if cached is not None and time.time() - at < 120:
            return cached
        try:
            rows, src = self._q_rows(days)
        except Exception as e:   # a display extra: keep the last report
            log.warning("Couldn't work out how well SpamGuard is doing: %s", e)
            return cached or {}
        rows = [r for r in rows if not r.get("own")]
        first_catch: dict = {}
        for r in rows:
            if r.get("caught_by"):
                first_catch[r.get("sender")] = min(first_catch.get(r.get("sender"), r["ts"]), r["ts"])
        fam: dict = {}
        said = {"spam": 0, "not_spam": 0}
        caught = missed = wrong = through = 0
        for r in rows:
            lab = self.labels.get(str(r.get("packet") or "")) or self.labels.get(f"{r.get('sender')}|{r.get('text')}")
            if lab in said:
                said[lab] += 1
            held = bool(r.get("caught_by"))
            if held:
                caught += 1
                f = fam.setdefault(r.get("caught_kind") or "other", {"kind": r.get("caught_kind") or "other", "caught": 0, "spam": 0, "genuine": 0})
                f["caught"] += 1
                if lab == "spam":
                    f["spam"] += 1
                elif lab == "not_spam":
                    f["genuine"] += 1
                    wrong += 1
            elif lab == "spam":
                missed += 1
                if r.get("sender") in first_catch and r["ts"] < first_catch[r.get("sender")]:
                    through += 1
        out = {"days": days, "read": len(rows), "caught": caught, "answered": said, "missed": missed, "wrongly_held": wrong,
               "through_before_first_catch": through, "families": sorted(fam.values(), key=lambda f: -f["caught"])[:8],
               "from": src}
        self._qr_cache = (time.time(), out)
        return out

    def bot_why(self, name: str) -> Optional[dict]:
        """Why a name is tagged as a scheduled bot, in numbers: broadcasts, days, the usual time, and whether its
        Public posts are being held. Reading only."""
        rec = (self.__dict__.get("bot_casts") or {}).get(name)
        if not rec or not rec.get("tagged") or not rec.get("ts"):
            return None
        ts = rec["ts"]
        mins = sorted(int(t % 86400) // 60 for t in ts)
        mid = mins[len(mins) // 2]
        return {"casts": len(ts), "days": len({int(t // 86400) for t in ts}),
                "at": f"{mid // 60:02d}:{mid % 60:02d}" if mins[-1] - mins[0] <= 45 else None,
                "held": any(b.get("source") == "pubbot" and b.get("value") == name for b in self.blocks.values()),
                "mode": self.cfg.get("bot_broadcasts") or "off"}

    def bots_view(self, now: Optional[float] = None) -> list:
        """Names tagged as scheduled bots this week, with where they usually come in, for People and the map."""
        now = time.time() if now is None else now
        out = []
        for name, rec in list((getattr(self, "bot_casts", None) or {}).items()):
            if not rec.get("tagged") or not rec["ts"] or rec["ts"][-1] < now - 7 * 86400:
                continue
            r = self.resolve_path(rec.get("path") or []) if rec.get("path") else None
            out.append({"name": name, "casts": len(rec["ts"]), "last": rec["ts"][-1], "code": (rec.get("path") or [""])[0],
                        "lat": (r or {}).get("lat"), "lon": (r or {}).get("lon"), "level": (r or {}).get("kind"),
                        "held": any(b.get("source") == "pubbot" and b.get("value") == name for b in self.blocks.values())})
        return sorted(out, key=lambda x: -x["last"])[:20]

    TEMPLATE_BOT_SENDS = 3     # different messages from one name on one fixed text with a changing part, in a day

    def _note_template_bot(self, e) -> None:
        """A name on Public sending one fixed text with a short changing part (a welcome bot greeting each newcomer):
        a bot. Held on Public for a day when bots are kept off Public; counted only when that is record-only."""
        if not e.sender or e.sender in ("?", "Unknown") or e.reaction or e.sender in self.allow_senders \
                or self.trusted_here(e.sender, e.channel) or len(e.text) < 20:
            return
        rec = self.__dict__.setdefault("_tmpl_sent", collections.OrderedDict())
        lst = rec.pop(e.sender, [])
        lst = [x for x in lst if e.ts - x[0] < 86400][-10:]
        same = {e.text}
        key = None
        for _ts, t in lst:
            k = shared_template(e.text, t)
            if k and (key is None or k == key):
                key = k
                same.add(t)
        lst.append((e.ts, e.text))
        rec[e.sender] = lst
        while len(rec) > 2000:
            rec.popitem(last=False)
        if key is None or len(same) < self.TEMPLATE_BOT_SENDS:
            return
        self.stats["pubbots"] += 1
        self._hist_bump(e.ts, "pb")
        bk = "pubbot:" + hashlib.sha1(f"{e.sender}|{e.channel}".encode(), usedforsecurity=False).hexdigest()[:10]
        if self.cfg.get("public_bots_log_only", False) or bk in self.blocks or self.suppressed.get(bk, 0) > time.time():
            return
        if self._add_block(bk, "burst", e.sender, "Sends the same text with one part changed, like a bot", "pubbot",
                           channel=e.channel, ttl=86400, from_ts=e.ts):
            self.note(f"'{str(e.sender)[:24]}' sends the same message with one part changed, like a bot, so it is held on "
                      f"{e.channel} for a day (bots are kept off Public). Trust the name to let it through.")
            self._important = self.sync_pending = self._urgent_sync = True   # written to openHop on the next pass

    def _note_machine(self, e) -> None:
        """Machine traffic on a channel (for example a Reticulum bridge): counted with its airtime and mentioned
        once a day. Held only where you chose to stop machine messages (experimental, off by default); otherwise this
        only makes it visible. The ordinary checks still apply to it as to anything else."""
        ms = self.airtime_ms(e.length)
        self.stats["machine"] = self.stats.get("machine", 0) + 1
        self.machine.append((e.ts, ms, e.machine))
        self._hist_bump(e.ts, "mt")
        today = time.strftime("%Y-%m-%d", time.localtime(e.ts))
        stop = e.channel in self.machine_channels()
        if stop and e.sender and e.sender not in ("?", "Unknown") and not self.is_own(e) and not self.is_known(e.sender) \
                and e.sender not in self.allow_senders and not self.trusted_here(e.sender, e.channel):
            # a name SpamGuard knows isn't held for a day over one odd-looking message (2 genuine marks, 26 Nov)
            key = "machine:" + hashlib.sha1(f"{e.sender}|{e.channel}".encode(), usedforsecurity=False).hexdigest()[:10]
            if self.suppressed.get(key, 0) <= time.time() and self._add_block(
                    key, "burst", e.sender, "Sends messages that look like a program, not chat", "machine",
                    channel=e.channel, ttl=86400, from_ts=e.ts):
                self._important = self.sync_pending = self._urgent_sync = True   # written to openHop on the next pass
        if getattr(self, "_machine_noted", "") != today:
            self._machine_noted = today
            self.note(f"Heard messages from '{str(e.sender)[:24]}' on {e.channel} that look like a program, not chat "
                      "(a Reticulum bridge, say). " + ("Stopped there, as you chose under Experimental." if stop
                                                       else "Counted, not held for that."))

    def _note_echo(self, key, p) -> None:
        """The same packet heard again with this repeater's code in its path and more repeaters after it: another
        repeater received it from us and passed it on, so it did mesh."""
        h = str((self.me or {}).get("hash") or "")
        if not h:
            return
        path = parse_path(p.get("original_path"))
        for i, x in enumerate(path):
            if i < len(path) - 1 and hops_related(x, h):
                nxt = path[i + 1]   # the repeater that took it from us: each different one is one more that heard it
                seen = self.echoed.setdefault(key, set())
                if not any(hops_related(nxt, y) for y in seen):
                    seen.add(nxt)
                self.echoed.move_to_end(key)
                while len(self.echoed) > 3000:
                    self.echoed.popitem(last=False)
                return

    def _note_resend(self, e, packet_key) -> None:
        """The same name sending the same message again within a couple of minutes under a new packet (an
        accidental double send). The first copy is left alone; the airtime of the extra copy is counted."""
        c = self.cfg
        if not c.get("quick_resend", True) or e.sender in self.allow_senders or self.is_own(e):
            return
        content = longest_piece(strip_mentions(e.text)).strip()
        if not content:
            return
        k = (e.sender, e.channel, normalise(content))
        prev = self.last_sends.get(k)
        self.last_sends[k] = (e.ts, packet_key)
        self.last_sends.move_to_end(k)
        while len(self.last_sends) > 2000:
            self.last_sends.popitem(last=False)
        if not prev or prev[1] == packet_key or not 0 <= e.ts - prev[0] <= int(c.get("quick_resend_seconds", 45)):
            return
        first = self.verdict.get(prev[1])
        if first is not None and not first[0] and not first[1]:
            # This repeater never passed the first copy on (and no rule of this repeater's stopped it on purpose),
            # so the repeat is someone trying to be heard. A copy stopped by a rule was stopped as unwanted, so
            # another copy of it is not a retry.
            self.stats["retries"] += 1
            self.retries.append(e.ts)
            self._hist_bump(e.ts, "rt")
            return
        v = self.verdict.get(packet_key) or [False]
        ms = self.airtime_ms(e.length) * (2 if v[0] else 1)
        self.stats["resends"] += 1
        self._hist_bump(e.ts, "rs")
        self.stats["resend_ms"] += int(ms)
        self.resends.append((e.ts, ms, prev[1]))
        if not self.is_known(e.sender):
            # A regular repeating themselves is retrying to be heard; counted above, never held.
            self.resend_new.append((e.sender, e.channel, content, e.ts))

    def _note_slow_send(self, e) -> None:
        """Remember each separate send of a long message by one name, for the day-long repeat limit. Copies
        of one send that arrive by different routes a moment apart count once."""
        c = self.cfg
        if not c.get("slow_repeat", True) or e.exempt or e.reaction or e.sender in self.allow_senders:
            return
        tt = random_tail_template(e.text)
        if tt:
            # Every copy carries a different made-up token, so no two are the same message: count them by what
            # is left once the token is taken out.
            tkey = f"{e.sender}|{e.channel}|T" + hashlib.sha1(tt[0].encode(), usedforsecurity=False).hexdigest()[:11]
            trec = self.slow_sends.get(tkey)
            if trec is None:
                trec = self.slow_sends[tkey] = {"who": e.sender, "ch": e.channel, "snip": tt[1][:int(c["text_rule_chars"])], "ts": []}
                while len(self.slow_sends) > 1500:
                    self.slow_sends.pop(next(iter(self.slow_sends)))
            if trec["ts"] and abs(e.ts - trec["ts"][-1]) < 8:    # the same send heard by two routes
                trec["ts"][-1] = max(trec["ts"][-1], e.ts)
            elif not trec["ts"] or e.ts > trec["ts"][-1]:
                trec["ts"].append(e.ts)
                del trec["ts"][:-40]
        link = first_link(e.text)
        if link:
            # The same link again and again, whatever is written round it: count it by the link
            lkey = f"{e.sender}|{e.channel}|L" + hashlib.sha1(link.lower().encode(), usedforsecurity=False).hexdigest()[:11]
            lrec = self.slow_sends.get(lkey)
            if lrec is None:
                lrec = self.slow_sends[lkey] = {"who": e.sender, "ch": e.channel, "snip": link[:int(c["text_rule_chars"])], "ts": []}
                while len(self.slow_sends) > 1500:
                    self.slow_sends.pop(next(iter(self.slow_sends)))
            if lrec["ts"] and abs(e.ts - lrec["ts"][-1]) < 60:    # the same send heard by two routes
                lrec["ts"][-1] = max(lrec["ts"][-1], e.ts)
            elif not lrec["ts"] or e.ts > lrec["ts"][-1]:
                lrec["ts"].append(e.ts)
                del lrec["ts"][:-40]
        content = longest_piece(strip_mentions(e.text)).strip()
        if len(content) < int(c.get("dedupe_min_chars", 30)):
            # A short message: counted over the day as well, with a higher limit, only if it is more than a single
            # word, and only for a name that hasn't earned the known pass (people say "radio check" a lot).
            if c.get("repeat_discount"):
                content = NUMBER_TAIL.sub("", content)   # a number tacked on the end, changed every copy, does not make a new message
            short = normalise(content)
            if len(short) < 8 or len(short.split()) < 2 or self.earned_known(e.sender):
                return
            plain = max(WORD_RUN.findall(content) or [content], key=len)   # the words, without the marks round them
            self._slow_count(f"{e.sender}|{e.channel}|S" + hashlib.sha1(short.encode(), usedforsecurity=False).hexdigest()[:11],
                             e, content, plain[:int(c["text_rule_chars"])], 8)
            return
        # "www" adds nothing to what a message says, and adding or dropping it shouldn't make a new message
        norm = " ".join(w for w in normalise(content).split() if w != "www")
        if len(norm) < 12:
            return
        key = f"{e.sender}|{e.channel}|" + hashlib.sha1(norm.encode(), usedforsecurity=False).hexdigest()[:12]
        words = sorted(set(norm.split()))
        if key not in self.slow_sends and not link:   # a message with a link is already counted by its link
            key = self._slow_near(e, words) or key
        part = max(re.split(r"(?i)\bwww\b\.?", content), key=len)  # so the held text matches with or without "www."
        rec = self._slow_count(key, e, content, middle_chunk(part, c["text_rule_chars"]), 120)
        if "words" not in rec:
            rec["words"] = words[:60]
            keys = self._near_keys(f"{e.sender}|{e.channel}|")
            if key not in keys:
                keys.append(key)

    def _said_before(self, e) -> bool:
        """Has this name already sent this message, or nearly this message, earlier today?"""
        c = self.cfg
        content = longest_piece(strip_mentions(e.text)).strip()
        pre = f"{e.sender}|{e.channel}|"
        if len(content) < int(c.get("dedupe_min_chars", 30)):
            if c.get("repeat_discount"):
                content = NUMBER_TAIL.sub("", content)
            short = normalise(content)
            if len(short) < 8 or len(short.split()) < 2:
                return False
            key = pre + "S" + hashlib.sha1(short.encode(), usedforsecurity=False).hexdigest()[:11]
        else:
            norm = " ".join(w for w in normalise(content).split() if w != "www")
            key = pre + hashlib.sha1(norm.encode(), usedforsecurity=False).hexdigest()[:12]
            if key not in self.slow_sends:
                key = self._slow_near(e, sorted(set(norm.split()))) or key
        rec = self.slow_sends.get(key)
        return bool(rec) and any(t < e.ts - 120 for t in rec["ts"])

    PASS_MIN_MSGS = 10  # ordinary messages before a name is safe from being held by name for repeating
    BIG_FLOOD_NAMES = 30   # made-up names in two minutes that start a lockdown even while they are paused
    BIG_LOCKDOWNS_PER_HOUR = 4   # 15-minute lockdowns for a real flood while automatic ones are paused
    NEAR_SHARE = 0.75   # of the longer message's words
    NEAR_WORDS = 6   # only longer messages: short ones differ in few words anyway

    def _slow_near(self, e, words: list) -> Optional[str]:
        """The key of a long message this name already sent that this one is nearly a copy of, if any: most of
        the words the same, whatever was added, dropped or moved. On test and other channels, messages that
        carry several numbers (range-test replies, readings) are left alone."""
        mine = set(words)
        if len(mine) < self.NEAR_WORDS or ((e.channel or "Public") != "Public"
                                           and len(re.findall(r"\d+", strip_mentions(e.text))) >= 3):
            return None   # off Public, several numbers: a reading or an automatic reply, where the numbers are the message
        pre = f"{e.sender}|{e.channel}|"
        best, best_share = None, self.NEAR_SHARE
        keys = self._near_keys(pre)
        for k in list(keys):
            rec = self.slow_sends.get(k)
            if rec is None:
                keys.remove(k)   # dropped from the day's count since
                continue
            theirs = rec.get("words")
            if not theirs or rec["who"] != e.sender:
                continue
            theirs = set(theirs)
            share = len(mine & theirs) / max(len(mine), len(theirs))
            if share >= best_share:
                best, best_share = k, share
        return best

    def _near_keys(self, pre: str) -> list:
        """The long messages one name has sent on one channel today, looked up directly so a check costs the
        same on a busy day as a quiet one (built from the saved count the first time it is needed)."""
        idx = getattr(self, "_near_idx", None)
        if idx is None:
            idx = self._near_idx = {}
            for k, rec in self.slow_sends.items():
                if rec.get("words"):
                    idx.setdefault(k.rsplit("|", 1)[0] + "|", []).append(k)
        return idx.setdefault(pre, [])

    def _slow_count(self, key: str, e, content: str, snip: str, same_send: int) -> dict:
        rec = self.slow_sends.get(key)
        if rec is None:
            rec = self.slow_sends[key] = {"who": e.sender, "ch": e.channel, "snip": snip, "ts": []}
            while len(self.slow_sends) > 1500:
                self.slow_sends.pop(next(iter(self.slow_sends)))
        if rec["ts"] and abs(e.ts - rec["ts"][-1]) < same_send:
            rec["ts"][-1] = max(rec["ts"][-1], e.ts)
        elif not rec["ts"] or e.ts > rec["ts"][-1]:
            rec["ts"].append(e.ts)
            del rec["ts"][:-40]
            rec["last"] = content[:300]   # the newest wording, which a hold must still match
            if e.first_hop and e.first_hop not in rec.setdefault("hops", []):
                rec["hops"] = (rec["hops"] + [e.first_hop])[-5:]   # the ways in these copies used
        return rec

    # ---- detection ----
    def _similar(self, a: frozenset, b: frozenset, th: float) -> bool:
        if not a or not b:
            return False
        small, big = (a, b) if len(a) <= len(b) else (b, a)
        if len(small) / len(big) < th * 0.5:
            return False
        inter = len(a & b)
        # containment: a spam line padded with extra words still matches its original
        return inter / len(small) >= th and inter / len(a | b) >= th * 0.6

    def find_campaigns(self, events: list[Event]) -> dict[int, dict]:
        """Group near-identical messages from different senders (survives added words, case, look-alikes).
        Incremental: each distinct message is compared with the others once, not on every check."""
        groups: dict[str, list[Event]] = {}
        for e in events[-400:]:
            if e.norm and not e.exempt and not e.reaction and len(e.norm) >= 8:
                groups.setdefault(e.norm, []).append(e)
        th = self.cfg["similarity"] / 100.0
        cache = getattr(self, "_sim", None)
        if cache is None or cache["th"] != th:
            cache = self._sim = {"th": th, "sh": {}, "edges": {}}
        sh, edges = cache["sh"], cache["edges"]
        for k in [k for k in sh if k not in groups]:  # forget messages that left the window
            del sh[k]
            for n in edges.pop(k, ()):
                edges.get(n, set()).discard(k)
        for k in groups:
            if k in sh:
                continue
            s_k = shingles(k)
            for other, s_o in sh.items():
                if self._similar(s_k, s_o, th):
                    edges.setdefault(k, set()).add(other)
                    edges.setdefault(other, set()).add(k)
            sh[k] = s_k
        keys = list(groups)
        index = {k: i for i, k in enumerate(keys)}
        parent = list(range(len(keys)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for k, ns in edges.items():
            for n in ns:
                if k in index and n in index:
                    parent[find(index[k])] = find(index[n])
        clusters: dict[int, dict] = {}
        for i, k in enumerate(keys):
            c = clusters.setdefault(find(i), {"events": [], "senders": set(), "hops": collections.Counter()})
            for e in groups[k]:
                c["events"].append(e)
                c["senders"].add(e.sender)
                c["hops"][e.first_hop] += 1
        out = {}
        for cid, c in clusters.items():
            if len(c["senders"]) >= 2:
                for e in c["events"]:
                    e.campaign = cid
                out[cid] = c
        return out

    def analyse(self) -> dict:
        now = time.time()
        c = self.cfg
        win = [e for e in self.events if e.ts >= now - c["window_seconds"]]
        long_win = [e for e in self.events if e.ts >= now - c["long_window_seconds"]]
        for e in long_win:
            e.campaign = None
        campaigns = self.find_campaigns(long_win)
        for cc in campaigns.values():
            # Several regulars saying the same thing ("evening all") is a conversation, not spam:
            # a campaign needs at least two senders that look made-up, disguised or brand new.
            if self.cfg.get("repeat_discount"):
                # sending the very same message again earns no standing: count a name's exact repeats here as one
                per, said = collections.Counter(e.sender for e in cc["events"]), {}
                for e in cc["events"]:
                    said.setdefault(e.sender, set()).add(e.norm)
                sus = {e.sender for e in cc["events"] if self.suspect(e, per[e.sender] - len(said[e.sender]) + 1)}
            else:
                sus = {e.sender for e in cc["events"] if self.suspect(e)}
            cc["suspect"] = len(sus) >= min(2, len(cc["senders"]))
            strong = {e.sender for e in cc["events"] if (e.random or e.obfuscated or noise_name(e.sender))
                      and e.sender not in self.allow_senders and not self.is_known(e.sender)}
            cc["strong"] = len(strong) >= 2
        campaign_senders = {cid: cc["senders"] for cid, cc in campaigns.items()
                            if len(cc["senders"]) >= c["text_distinct_senders"] and cc["suspect"]}
        hops: dict[str, dict] = {}

        def hop(k):
            return hops.setdefault(k, {"msgs": 0, "senders": set(), "random": set(), "garbage": set(), "new": set(),
                                       "campaign": set(), "random_long": set(), "caught": 0})

        for e in long_win:
            if e.random:
                hop(e.first_hop)["random_long"].add(e.sender)
        for e in win:
            h = hop(e.first_hop)
            h["msgs"] += 1
            h["senders"].add(e.sender)
            if e.matched:
                h["caught"] += 1
            if e.random:
                h["random"].add(e.sender)
            if e.garbage:
                h["garbage"].add(e.sender)
            hist = self.sender_history.get(e.sender, {"first": e.ts, "count": 1})
            if (hist["count"] <= 2 and hist["first"] >= now - c["window_seconds"]
                    and e.sender not in self.allow_senders):
                h["new"].add(e.sender)
            if e.campaign in campaign_senders:
                h["campaign"].add(e.sender)
        return {"window": win, "long": long_win, "hops": hops, "campaigns": campaigns}

    def suspect(self, e: Event, same: int = 1) -> bool:
        if e.sender in self.allow_senders:
            return False
        if e.random or e.obfuscated:
            return True
        h = self.sender_history.get(e.sender)
        return h is None or h["count"] - max(0, same - 1) <= 2

    @staticmethod
    def _rule_text(common: Optional[str], originals: list[str], minimum: int = 14) -> Optional[str]:
        """Shared text worked out with mentions removed: keep one unbroken piece that really
        appears in every message, so the openHop 'contains' rule matches them."""
        if not common:
            return None
        piece = longest_piece(common)
        ok = weighted_len(piece) >= minimum and all(piece in t for t in originals)
        return piece if ok else None

    def hop_signals(self, h: dict) -> list[str]:
        c = self.cfg
        why = []
        if len(h["random"]) >= c["hop_random_senders"]:
            g = len(h.get("garbage") or ())
            why.append(f"{len(h['random'])} random-looking names" + (f" ({g} sending unreadable text)" if g else ""))
        if len(h["new"]) >= c["hop_new_senders"]:
            why.append(f"{len(h['new'])} brand-new names")
        if len(h["campaign"]) >= c["hop_campaign_senders"]:
            why.append(f"{len(h['campaign'])} names sending the same spam")
        if len(h["random_long"]) >= c["hop_random_senders_long"]:
            why.append(f"{len(h['random_long'])} random names over {round(c['long_window_seconds'] / 3600, 1)} h")
        return why

    def _add_block(self, key, kind, value, reason, source, channel=None, ttl=None, from_ts=None,
                   action=None, match=None, sender=None, extra=None, full=None) -> bool:
        now = time.time()
        expires = (from_ts or now) + (ttl or self.cfg["block_ttl_seconds"])
        if kind in ("text", "words"):
            expires = min(expires, now + TEXT_BLOCK_MAX_SECONDS)
        if expires <= now:
            return False
        b = self.blocks.get(key)
        if b is not None and full and self._cover_text(b, full):
            if expires >= b["expires"]:
                b["expires"] = expires
            return True
        if b is None and full and kind in ("text", "repeat"):
            extra = dict(extra or {}, alts=self._pieces_for(kind, full, exclude=value))
        if b is None:
            self._urgent_sync = True   # a new hold goes to openHop straight away; tidying up can wait (SYNC_BATCH_SECONDS)
            self.blocks[key] = {"id": self._new_id(), "kind": kind, "value": value, "channel": channel,
                                "reason": reason, "source": source, "created": now, "expires": expires,
                                "hits": 0, "last_hit": None, "action": action, "match": match,
                                "manual": source == "manual", "sender": sender}
            if extra:
                self.blocks[key].update(extra)
            if kind == "hop":
                self.blocks[key]["paths"] = {}
            if kind == "suffix":
                self.blocks[key]["user_allowed"] = []
                self.blocks[key]["allow_ids"] = {}
            # The copy-paste guard sets one up for most longer messages, so it stays quiet until it
            # actually stops a copy (see _match_event); everything else is noted straight away.
            if source != "dedupe":
                self.note(f"Started blocking {self.describe(self.blocks[key])}: {reason[0].lower() + reason[1:]}")
                self._important = True
                self.ev({"type": "block", "event": "start", "key": key, "kind": kind, "value": value,
                         "source": source, "reason": reason, "exempt_sender": sender})
            return True
        if expires >= b["expires"]:
            b["expires"] = expires
            if b.get("source") != "manual":
                b["reason"] = reason
            # A dedupe rule that turns out to be a campaign is promoted (longer life).
            if source == "campaign" and b.get("source") == "dedupe":
                b["source"] = "campaign"
                b["sender"] = None  # a campaign has no "original sender" to let through
        return False

    ALTS_MAX = 4

    def _pieces_for(self, kind: str, full: str, exclude=None) -> list[str]:
        """Extra pieces a text or repeat hold also matches. A repeat hold only ever stops one name, so its pieces
        can be shorter than a text hold's, which stops anyone SpamGuard doesn't know."""
        c = self.cfg
        n = int(c["text_rule_chars"])
        if kind == "repeat":
            ps = text_pieces(full, n, 12, 2)
        else:
            ps = text_pieces(full, n, max(int(c["min_rule_chars"]), 20), 3)
        ex = str(exclude or "")
        return [p for p in ps if not ex or (p not in ex and ex not in p)][:2]

    def block_texts(self, b: dict) -> list[str]:
        """The texts a hold matches: its own, and its extra pieces. When openHop's rule allowance is nearly used
        up, only the newest extra piece is kept, so many holds at once can't crowd other rules out."""
        alts = [a for a in (b.get("alts") or []) if a]
        return [b["value"]] + (alts[-1:] if getattr(self, "_rules_tight", False) else alts)

    def _cover_text(self, b: dict, full: str) -> bool:
        """A text or repeat hold that no longer matches the newest copy of its message takes pieces of that copy as
        well. True when it changed."""
        if b.get("kind") not in ("text", "repeat") or not isinstance(b.get("value"), str):
            return False
        if any(t in full for t in self.block_texts(b)):
            return False
        new = self._pieces_for(b["kind"], full)
        if not new:
            return False
        alts = [a for a in (b.get("alts") or []) if a not in new] + new
        b["alts"] = alts[-self.ALTS_MAX:]
        b["dodges"] = int(b.get("dodges") or 0) + 1   # shown on the People page as evidence
        return True

    def describe(self, b: dict) -> str:
        if b["kind"] == "hop":
            m = self.hop_mode(b)
            if m == "contains_known":
                return f"anything via repeater {b['value']}, except people it knows" + (
                    f" (only on {b['only_channel']})" if b.get("only_channel") else "")
            if m == "starts_known":
                return f"messages starting at repeater {b['value']}, except people it knows" + (
                    f" (only on {b['only_channel']})" if b.get("only_channel") else "")
            how = "messages starting at" if m == "exact_paths" else "anything via"
            return f"{how} repeater {b['value']}" + (f" (only on {b['only_channel']})" if b.get("only_channel") else "")
        if b["kind"] == "route":
            return f"messages that started on route {'>'.join(b['value'])}, except people it knows" + (
                f" (only on {b['only_channel']})" if b.get("only_channel") else "")
        if b["kind"] == "stem":
            return f"messages that came in on route {'>'.join(b['value'])} behind any first repeater, except people it knows"
        if b["kind"] == "ptype":
            return f"flooded {TYPE_SURGE.get(b['value']['ptype'], 'packets')} that came in through repeater {b['value']['hop']}"
        if b["kind"] == "links":
            if b.get("source") == "linkhost":
                return f"links to {str(b['value'][0]).rstrip('/')} from names SpamGuard doesn't know"
            if b.get("source") == "junk":
                return "keyboard-symbol junk (in the message or the name) on Public from names SpamGuard doesn't know"
            return "links from names SpamGuard doesn't know"
        if b["kind"] == "burst":
            return f"everything from {b['value'] or 'senders with no name'} for a while" + self._on_where(b)
        if b["kind"] == "imposter":
            sp = b.get("spoof") or {}
            return f"messages under the name {b.get('who')} arriving through repeater {b['value']}" + (
                f" (copied name: usually {sp.get('usual_hops')} hops away" + (f" via {sp['usual_via']}" if sp.get("usual_via") else "")
                + ")" if sp else "") + (" on every channel" if b.get("channel") == ALL_CHANNELS else "")
        if b["kind"] == "lockdown":
            return "lockdown: channel messages from names SpamGuard doesn't know"
        if b["kind"] == "suffix":
            route = ">".join(b["value"])
            return (f"new repeaters sending via {route}" if route
                    else "new repeaters right next to yours")
        if b["kind"] == "repeat":
            after = b.get("after") or []
            return f"more copies of \"{' '.join(str(b['value']).split())}\" from {b.get('who')}" + (
                f" (carrying on from {', '.join(after)})" if after else "")
        but = f" (except from {b['sender']})" if b.get("sender") else ""
        but += " on every channel" if b.get("channel") == ALL_CHANNELS else ""
        if b["kind"] == "words":
            return "messages containing all of " + ", ".join(f"\"{w}\"" for w in b["value"]) + but
        return f"text \"{b['value']}\"" + but

    @staticmethod
    def _on_where(b: dict) -> str:
        ch = b.get("channel")
        return " on every channel" if ch == ALL_CHANNELS else (f" on {ch}" if ch else "")

    def _pick_channel(self, body: dict) -> str:
        """The channel an action from the page is for: one SpamGuard reads, every channel, or Public."""
        ch = body.get("channel")
        return ch if ch == ALL_CHANNELS or ch in self.cfg["channels"] else "Public"

    def _drop_narrower(self, key: str) -> int:
        """When one of your blocks now covers every channel, your copies of it on single channels go."""
        b = self.blocks.get(key)
        if not b or b.get("channel") != ALL_CHANNELS:
            return 0
        same = [k for k, o in self.blocks.items() if k != key and o.get("source") == "manual" and o["kind"] == b["kind"]
                and o.get("value") == b.get("value") and o.get("who") == b.get("who") and o.get("channel") != ALL_CHANNELS]
        for k in same:
            b["expires"] = max(b["expires"], self.blocks[k]["expires"])
            self.blocks.pop(k, None)
        return len(same)

    # ---- your own decisions, carried between two SpamGuards ----
    DECISION_KINDS = ("text", "burst", "imposter", "hop", "route")
    DECISIONS_MAX = 2000

    def export_decisions(self) -> dict:
        """Your own blocks, mutes and exceptions, to load into another SpamGuard. Channels go by name only (never
        their keys), and nothing SpamGuard learnt by itself is included."""
        now = time.time()
        with self.lock:
            blocks = []
            for b in self.blocks.values():
                if b.get("source") != "manual" or b["kind"] not in self.DECISION_KINDS or b["expires"] <= now:
                    continue
                d = {"kind": b["kind"], "value": b["value"], "seconds_left": int(b["expires"] - now),
                     "permanent": b["expires"] - now > PERMANENT_SECONDS / 2}
                for f in ("who", "sender", "action", "match", "only_channel"):
                    if b.get(f):
                        d[f] = b[f]
                if b["kind"] in self.CHANNEL_KINDS:
                    d["channel"] = b.get("channel") or "Public"
                if b["kind"] == "burst" and str(b.get("reason") or "").startswith("Muted"):
                    d["mute"] = True
                blocks.append(d)
            return {"format": "spamguard-decisions", "version": 1, "exported": int(now),
                    "blocks": blocks, "allow_senders": sorted(self.allow_senders),
                    "allow_texts": sorted(self.allow_texts), "allow_hops": sorted(self.allow_hops)}

    BACKUP_MAX_LABELS = 1000

    def export_backup(self) -> dict:
        """A private backup of your answers: what you marked spam or not spam, what each answer did (so it can still
        be taken back), and the secret those saved answers are keyed with. It holds message text and the secret, so
        the page says to keep it somewhere safe and never share it."""
        now = time.time()
        with self.lock:
            salt = ""
            try:
                raw = self.undo_salt
                salt = raw.hex() if raw and not self.__dict__.get("_undo_salt_unsaved") else (raw.hex() if raw else "")
            except Exception:
                salt = ""
            return {"format": "spamguard-backup", "version": 1, "exported": int(now), "undo_salt": salt,
                    "answers": {k: v for k, v in list(self.labels.items())[-self.BACKUP_MAX_LABELS:]},
                    "answered_at": {k: round(self.label_at[k], 1) for k in list(self.labels)[-self.BACKUP_MAX_LABELS:] if k in self.label_at},
                    "undo": {k: v for k, v in list(self.verdict_done.items())[-self.UNDO_KEEP:]
                             if float(v.get("t") or 0) > now - self.UNDO_DAYS * 86400}}

    def import_backup(self, data) -> dict:
        """Puts a backup of answers back. It only adds: answers and records you already have are kept as they are.
        The secret is restored only when this SpamGuard has lost its own (so earlier answers can be taken back again),
        never over a working one."""
        if not isinstance(data, dict) or data.get("format") != "spamguard-backup":
            raise ValueError("That file isn't a SpamGuard backup")
        if not isinstance(data.get("version"), int) or data["version"] > 1:
            raise ValueError("That backup is from a newer SpamGuard; update this one first")
        ans, when, undo = data.get("answers", {}), data.get("answered_at", {}), data.get("undo", {})
        if not isinstance(ans, dict) or not isinstance(when, dict) or not isinstance(undo, dict) \
                or len(ans) > self.BACKUP_MAX_LABELS * 2 or len(undo) > self.UNDO_KEEP * 2:
            raise ValueError("That backup is damaged or far bigger than SpamGuard makes")
        now = time.time()
        added = recs = 0
        secret = "kept"
        with self.lock:
            for k, v in ans.items():
                if isinstance(k, str) and 0 < len(k) <= 600 and v in ("spam", "not_spam") and k not in self.labels:
                    self.labels[k] = v
                    t = when.get(k)
                    self.label_at[k] = float(t) if isinstance(t, (int, float)) and not isinstance(t, bool) and 0 < t <= now else now
                    added += 1
            while len(self.labels) > self.BACKUP_MAX_LABELS:
                old, _ = self.labels.popitem(last=False)
                self.label_at.pop(old, None)
            for k, v in undo.items():
                if not (isinstance(k, str) and len(k) <= 40 and isinstance(v, dict)) or k in self.verdict_done:
                    continue
                t = v.get("t")
                if not isinstance(t, (int, float)) or isinstance(t, bool) or t < now - self.UNDO_DAYS * 86400 or t > now:
                    continue
                rec = {"t": float(t)}
                if isinstance(v.get("block"), str) and len(v["block"]) <= 120:
                    rec["block"] = v["block"]
                if isinstance(v.get("let_in"), str) and len(v["let_in"]) <= 200:
                    rec["let_in"] = v["let_in"]
                if len(rec) > 1:
                    self.verdict_done[k] = rec
                    recs += 1
            while len(self.verdict_done) > self.UNDO_KEEP:
                self.verdict_done.pop(next(iter(self.verdict_done)))
            salt = data.get("undo_salt")
            if isinstance(salt, str) and re.fullmatch(r"[0-9a-f]{32}", salt):
                if getattr(self, "undo_lost_at", 0) or self.__dict__.get("_undo_salt_unsaved"):
                    path = os.path.splitext(self.cfg.get("state_file") or DEFAULT_CONFIG["state_file"])[0] + ".undo-salt"
                    try:
                        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
                        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                        with os.fdopen(fd, "w") as f:
                            f.write(salt)
                        self._undo_salt = salt
                        self._undo_salt_id = hashlib.sha256(bytes.fromhex(salt)).hexdigest()[:8]
                        self._undo_salt_id_saved = self._undo_salt_id
                        self.undo_lost_at = 0
                        self._undo_salt_unsaved = False
                        secret = "restored"
                    except OSError:
                        secret = "could not be saved"
        self._important = True
        return {"ok": True, "answers_added": added, "records_added": recs, "secret": secret,
                "message": f"Added {added} answer{'s' if added != 1 else ''} and {recs} record{'s' if recs != 1 else ''}."
                           + (" The secret that goes with your saved answers was restored, so earlier answers can be taken back again." if secret == "restored" else "")
                           + (" The secret could not be saved: check that the folder next to the saved data is writable." if secret == "could not be saved" else "")}

    def import_decisions(self, data) -> dict:
        """Adds another SpamGuard's exported decisions to this one. Nothing here is removed or shortened: a block
        you already have keeps whichever end is later, and one for a channel this SpamGuard doesn't read is
        left out and counted."""
        if not isinstance(data, dict) or data.get("format") != "spamguard-decisions":
            raise ValueError("That file isn't a SpamGuard decisions export")
        if not isinstance(data.get("version"), int) or data["version"] > 1:
            raise ValueError("That export is from a newer SpamGuard; update this one first")
        blocks = data.get("blocks") or []
        lists = {f: data.get(f) or [] for f in ("allow_senders", "allow_texts", "allow_hops")}
        if not isinstance(blocks, list) or not all(isinstance(v, list) for v in lists.values()):
            raise ValueError("That export is damaged")
        if len(blocks) > self.DECISIONS_MAX or any(len(v) > self.ACTION_LIST_MAX for v in lists.values()):
            raise ValueError("That export is far bigger than SpamGuard makes")

        def text(v, lo=1, hi=200):
            if not isinstance(v, str) or not lo <= len(v.strip()) <= hi or any(ord(c) < 32 for c in v):
                raise ValueError
            return v

        now = time.time()
        added = kept = skipped = bad = 0
        no_channel: set[str] = set()
        with self.lock:
            for d in blocks:
                try:
                    if not isinstance(d, dict) or d.get("kind") not in self.DECISION_KINDS:
                        raise ValueError
                    kind = d["kind"]
                    ch = d.get("channel") or "Public"
                    if kind in self.CHANNEL_KINDS and ch != ALL_CHANNELS and ch not in self.cfg["channels"]:
                        no_channel.add(text(ch, 1, 60))
                        skipped += 1
                        continue
                    only = d.get("only_channel")
                    if only is not None and only not in self.cfg["channels"]:
                        no_channel.add(text(only, 1, 60))
                        skipped += 1
                        continue
                    left = d.get("seconds_left")
                    if not isinstance(left, int) or isinstance(left, bool) or left < 60:
                        raise ValueError
                    ttl = PERMANENT_SECONDS if d.get("permanent") is True else min(left, PERMANENT_SECONDS)
                    act = d.get("action")
                    if act not in (None, "drop", "log_only"):
                        raise ValueError
                    extra: dict = {"only_channel": only} if only else {}
                    match = None
                    if kind == "text":
                        value = text(d.get("value"), 5, self.ACTION_TEXT_MAX)
                        key, reason = text_key(value), "Added by you (imported)"
                        sender = text(d["sender"], 1, 100) if d.get("sender") else None
                    elif kind == "burst":
                        value = text(d.get("value"), 1, 100)
                        if value in ("?", "Unknown"):
                            raise ValueError
                        key = "mute:" + hashlib.sha1(f"{value}|{ch}".encode(), usedforsecurity=False).hexdigest()[:10]
                        reason, sender = "Muted by you (imported)", None
                    elif kind == "imposter":
                        value = text(d.get("value"), 2, 6).upper()
                        who = text(d.get("who"), 1, 100)
                        if not HEX_HOP.fullmatch(value) or who in ("?", "Unknown"):
                            raise ValueError
                        key = "imposter:" + hashlib.sha1(f"{who}|{value}".encode(), usedforsecurity=False).hexdigest()[:10]
                        reason, sender = f"Held by you: copies of {who} through repeater {value} (imported)", None
                        extra["who"] = who
                    elif kind == "hop":
                        value = text(d.get("value"), 2, 6).upper()
                        if not HEX_HOP.fullmatch(value):
                            raise ValueError
                        match = d.get("match")
                        if match not in (None, "exact_paths", "contains", "contains_known", "starts_known"):
                            raise ValueError
                        key, reason, sender = f"hop:{value}", "Added by you (imported)", None
                        if match == "contains":   # also stops known people, so never kept for ever
                            ttl = min(ttl, TEXT_BLOCK_MAX_SECONDS)
                    else:
                        if not isinstance(d.get("value"), list):
                            raise ValueError
                        value = parse_route(">".join(text(h, 2, 6) for h in d["value"]))
                        key, reason, sender = "route:" + ">".join(value), "Added by you (imported)", None
                except (ValueError, TypeError, KeyError):
                    bad += 1
                    continue
                have = self.blocks.get(key)
                if have is not None:
                    have["expires"] = max(have["expires"], min(now + ttl, now + TEXT_BLOCK_MAX_SECONDS)
                                          if self.covers_everyone(have) else now + ttl)
                    if have["kind"] in self.CHANNEL_KINDS and ch == ALL_CHANNELS:
                        have["channel"] = ALL_CHANNELS
                    have["source"], have["manual"] = "manual", True
                    kept += 1
                else:
                    self.suppressed.pop(key, None)
                    if not self._add_block(key, kind, value, reason, "manual",
                                           channel=ch if kind in self.CHANNEL_KINDS else None, ttl=ttl,
                                           action=act, match=match, sender=sender, extra=extra or None):
                        bad += 1
                        continue
                    if kind == "imposter":
                        self._forget_way_in(extra["who"], value)
                    added += 1
                self._drop_narrower(key)
            before = (len(self.allow_senders), len(self.allow_texts), len(self.allow_hops))
            for name in lists["allow_senders"]:
                if isinstance(name, str) and 0 < len(name) <= 100 and len(self.allow_senders) < self.ACTION_LIST_MAX:
                    self.allow_senders.add(name)
            for t in lists["allow_texts"]:
                if isinstance(t, str) and 3 <= len(t.strip()) <= self.ACTION_TEXT_MAX and len(self.allow_texts) < self.ACTION_LIST_MAX:
                    self.allow_texts.add(t.strip())
            for h in lists["allow_hops"]:
                if isinstance(h, str) and HEX_HOP.fullmatch(h.upper()) and len(self.allow_hops) < self.ACTION_LIST_MAX:
                    self.allow_hops.add(h.upper())
            allowed = sum(after - b4 for after, b4 in zip(
                (len(self.allow_senders), len(self.allow_texts), len(self.allow_hops)), before))
            self.note(f"Imported decisions from another SpamGuard: {added} new, {kept} already here, {allowed} exceptions")
            self._important = True
            self._save_state(force=True)
            self.sync_policy(force=True)
        parts = [f"{added} new block{'s' if added != 1 else ''}"]
        if kept:
            parts.append(f"{kept} you already had (kept the later end)")
        if allowed:
            parts.append(f"{allowed} new exception{'s' if allowed != 1 else ''}")
        msg = "Imported " + ", ".join(parts) + "."
        if skipped:
            msg += (f" Left out {skipped} for channels this SpamGuard doesn't read ({', '.join(sorted(no_channel)[:5])}). "
                    "Add those channels here and import again to bring them in.")
        if bad:
            msg += f" {bad} entr{'ies' if bad != 1 else 'y'} couldn't be read and were skipped."
        return {"ok": True, "message": msg, "added": added, "kept": kept, "skipped": skipped, "bad": bad,
                "exceptions": allowed}

    def learn_paths(self, events) -> bool:
        added = False
        cap = int(self.cfg.get("max_paths_per_hop", 50))
        for e in events:
            if not e.path:
                continue
            b = self.blocks.get(f"hop:{e.first_hop}")
            if not b or self.hop_mode(b) != "exact_paths":
                continue
            paths = b.setdefault("paths", {})
            ps = ">".join(e.path)
            if ps in paths or ps in b.get("ignored_paths", []) or len(paths) >= cap:
                continue
            paths[ps] = self._new_id()
            self._important = True
            self.note(f"Repeater {e.first_hop}: learnt spam route {ps}")
            added = True
        return added

    # ---- learnt network shape (for identity-changing repeaters) ----
    def record_routes(self, events):
        """Remember which repeaters normally start routes (good traffic) and which ones relay."""
        now = time.time()
        for e in events:
            if e.recorded or now - e.ts < 120:  # wait until campaigns are known
                continue
            e.recorded = True
            self._count(e)
            if not e.path:  # heard directly: no route to learn, but the sender still counts
                self.learn_sender(e, self._spammy(e))
                continue
            for h in e.path[1:]:
                self.relays[h] = max(self.relays.get(h, 0), e.ts)
            spam = e.random or e.obfuscated or e.campaign is not None or (
                e.matched in self.blocks and self.blocks[e.matched].get("source") != "dedupe")
            self.learn_sender(e, self._spammy(e))
            r = self.routes.setdefault(">".join(e.path), [e.ts, e.ts, 0, 0])
            r[1] = max(r[1], e.ts)
            r[3 if spam else 2] += 1
        self.forget_old_names()
        self.record_stages(now)
        horizon = now - self.cfg["route_memory_days"] * 86400
        if len(self.routes) > 5000 or any(v[1] < horizon for v in list(self.routes.values())[:50]):
            self.routes = {k: v for k, v in self.routes.items() if v[1] >= horizon}
            self.routes = dict(sorted(self.routes.items(), key=lambda kv: -kv[1][1])[:5000])
            self.relays = {k: v for k, v in self.relays.items() if v >= horizon}

    STEM_MEMORY_DAYS = 7    # a route that was blocked this recently is blocked again after fewer new names
    STEM_REARM_NAMES = 2

    FORGED_FOR = 6 * 3600   # a first hop that spam has worn is not trusted on that route for this long
    FORGED_NAMES = 3        # it takes this many different made-up names, so one odd device name changes nothing

    def forged_hop(self, suf: str, first: str, now: float) -> bool:
        """Has spam been arriving on this route wearing this first hop?"""
        seen = self.forged.get((suf, first))
        return bool(seen) and sum(1 for t in seen.values() if t > now - self.FORGED_FOR) >= self.FORGED_NAMES

    def note_forged(self, e: Event, ts: float) -> None:
        """Spam can put a trusted repeater's code at the front of its path. If several made-up names from
        nobody established arrive wearing a first hop that is otherwise trusted, that code stops getting a
        free pass on that route for a while, so the copied code buys the spammer nothing."""
        if len(e.path) < 2 or not e.random or self.established(e.sender) or not self.known_origin(e.first_hop):
            return
        self.forged.setdefault((">".join(e.path[1:]), e.first_hop), {})[e.sender] = ts
        if len(self.forged) > 2000:
            keep = ts - self.FORGED_FOR
            self.forged = {k: {n: t for n, t in v.items() if t >= keep} for k, v in self.forged.items()}
            self.forged = {k: v for k, v in self.forged.items() if v}
            if len(self.forged) > 2000:   # still too many within the window: keep the most recent
                recent = sorted(self.forged, key=lambda k: max(self.forged[k].values()), reverse=True)[:1500]
                self.forged = {k: self.forged[k] for k in recent}

    def identity_of(self, e: Event) -> str:
        """How far a sender's identity can be trusted: "key" (signed by a key you trust), "copied" (a name
        you tied to a key, but not signed by it), "name" (a name you trust or know, which anyone could copy)
        or "unknown"."""
        if e.keyed:
            return "key"
        if e.unverified:
            return "copied"
        if e.sender in self.allow_senders or self.is_known(e.sender):
            return "name"
        return "unknown"

    def known_origin(self, hop: str) -> bool:
        """A repeater with a genuine history: it relays other traffic, or has sent normal messages."""
        if self.hop_allowed(hop) or hop in self.relays:
            return True
        good = sum(v[2] for k, v in self.routes.items() if k.split(">", 1)[0] == hop)
        return good >= 2

    def allowed_origins(self, b: dict) -> set:
        """Known repeaters that have sent genuine traffic along this route (plus any you allowed)."""
        suf = ">".join(b["value"])
        out = set(b.get("user_allowed", []))
        now = time.time()
        for k, v in self.routes.items():
            first, _, rest = k.partition(">")
            if rest == suf and v[2] > 0 and self.known_origin(first) \
                    and not self.forged_hop(suf, first, now):
                out.add(first)
        return out

    def established(self, name: str) -> bool:
        """Someone who has been chatting for a while under this name (whether or not they're 'known' yet)."""
        h = self.sender_history.get(name)
        return bool(h) and h["count"] >= 5 and h["first"] <= time.time() - 3600

    def rotation_candidates(self, window, campaigns=None) -> dict:
        """Routes receiving spam from several never-seen first repeaters. Only messages that really look
        like spam count: made-up or disguised names, or a campaign SpamGuard found suspicious (several
        regulars saying "good evening" is a conversation, not a campaign)."""
        campaigns = campaigns or {}
        out: dict[tuple, dict] = {}
        for e in window:
            if not e.path or self.known_origin(e.first_hop) or self.established(e.sender):
                continue
            sus_campaign = e.campaign is not None and (campaigns.get(e.campaign) or {}).get("suspect")
            if not (e.random or e.obfuscated or sus_campaign):
                continue
            d = out.setdefault(tuple(e.path[1:]), {"origins": set(), "senders": set()})
            d["origins"].add(e.first_hop)
            d["senders"].add(e.sender)
        return out

    def narrow_route(self, hop: str, h: dict, window, why: list[str]) -> Optional[tuple]:
        """When the only sign against a repeater is brand-new names and at least 80% of them started on one
        route (the first two repeaters), that route and how many names. Anything else (made-up names, a
        spam campaign, names spread over several routes, or a route too short to name) returns None and the
        whole repeater is blocked as before."""
        if len(why) != 1 or not why[0].endswith("brand-new names") or f"hop:{hop}" in self.blocks:
            return None
        per: dict[tuple, set] = {}
        for e in window:
            if e.first_hop == hop and e.sender in h["new"]:
                if len(e.path) < 2:
                    return None
                per.setdefault(tuple(e.path[:2]), set()).add(e.sender)
        if not per:
            return None
        route, names = max(per.items(), key=lambda kv: len(kv[1]))
        if len(names) < 0.8 * len(h["new"]) or len({len(x) for x in route}) != 1:
            return None
        return route, len(names)

    def _note_signer_key(self, p: dict):
        """Remember the public key in an advert, so a signed message can be checked against it. Kept in memory only."""
        try:
            adv = self.parse_advert(bytes.fromhex(p.get("payload") or ""))
        except ValueError:
            return
        if not adv:
            return
        kid = adv["key"][:16].upper()
        self.signer_keys[kid] = bytes.fromhex(adv["key"])
        self.signer_keys.move_to_end(kid)
        while len(self.signer_keys) > 6000:
            self.signer_keys.popitem(last=False)

    def _note_signed(self, s: dict, e, key: str, again: bool) -> bool:
        """Count and check one signed message. Returns True when it is correctly signed by a key you trusted as
        this sender, which exempts the message from spam rules. Never holds anything back. Only counts and short
        key ids are kept, never what anyone said."""
        kid = s["kid"]
        res = verify_signed(self.signer_keys.get(kid), s["sig"], s["cover"])
        bound = self.signer_bind.get(kid)
        trusted = res == "ok" and bool(bound) and bound.casefold() == e.sender.casefold()
        if again or e.local:
            return trusted
        day = time.strftime("%Y-%m-%d", time.localtime(e.ts))
        st = self.signed_stats.setdefault(day, {"n": 0, "ok": 0, "bad": 0, "unk": 0, "ids": 0})
        st["n"] += 1
        st[{"ok": "ok", "bad": "bad", "unknown": "unk"}[res]] += 1
        ids = self._signed_ids.setdefault(day, set())
        ids.add(kid)
        st["ids"] = max(st["ids"], len(ids))
        for old in [d for d in self.signed_stats if d < time.strftime("%Y-%m-%d", time.localtime(e.ts - 30 * 86400))]:
            self.signed_stats.pop(old, None)
            self._signed_ids.pop(old, None)
        h = self.hist.setdefault(str(int(e.ts // 3600 * 3600)), {"m": 0, "c": 0, "x": 0, "g": 0, "a": 0.0, "h": {}})
        h["sg"] = h.get("sg", 0) + 1
        h["sa"] = round(h.get("sa", 0) + self.airtime_ms(SIGNED_TRAILER) * (2 if (self.verdict.get(key) or [False])[0] else 1))
        if res == "ok" and not bound:
            o = self._signed_ok.get(kid)
            if not o or o["name"] != e.sender:
                o = self._signed_ok[kid] = {"name": e.sender, "n": 0}
            o["n"] += 1
            while len(self._signed_ok) > 300:
                self._signed_ok.pop(next(iter(self._signed_ok)))
        return trusted

    def signer_suggestions(self, now: float):
        """Suggest trusting a signing key once a name SpamGuard already knows has sent several correctly signed
        messages with it. Never trusts anything by itself."""
        taken = {v.casefold() for v in self.signer_bind.values()}
        keys_per_name = collections.Counter(o["name"].casefold() for o in self._signed_ok.values())
        out = {}
        for kid, o in self._signed_ok.items():
            if kid in self.signer_bind or o["n"] < SIGNED_TRUST_MIN or not self.is_known(o["name"]):
                continue
            if keys_per_name[o["name"].casefold()] > 1:
                continue   # two keys signing as one name: one of them is not them, so SpamGuard doesn't pick
            if o["name"].casefold() in taken or self.suppressed.get("signer:" + kid, 0) > now:
                continue
            out[kid] = {"name": o["name"], "n": o["n"]}
            if len(out) >= SIGNED_SUGGEST_MAX:
                break
        self.signer_suggest = out

    def signed_summary(self) -> dict:
        """Counts for the Overview: today, the last seven days, and how much airtime signatures use (last 24 hours)."""
        now = time.time()
        today = time.strftime("%Y-%m-%d", time.localtime(now))
        week = [time.strftime("%Y-%m-%d", time.localtime(now - i * 86400)) for i in range(7)]
        def total(days):
            t = {"n": 0, "ok": 0, "bad": 0, "unk": 0}
            for d in days:
                for k in t:
                    t[k] += int((self.signed_stats.get(d) or {}).get(k, 0))
            t["signers"] = max([int((self.signed_stats.get(d) or {}).get("ids", 0)) for d in days] or [0])
            return t
        sa = ar = 0
        for hr in range(25):
            h = self.hist.get(str(int((now - hr * 3600) // 3600 * 3600))) or {}
            sa += h.get("sa", 0)
            ar += h.get("ar", 0)
        return {"on": bool(self.cfg.get("signed_watch")), "today": total([today]), "week": total(week),
                "airtime": round(100 * sa / ar, 1) if ar else None, "verify": _eddsa is not None}

    def _type_note(self, p: dict, ptype: int):
        """Count a flooded request, anonymous request or group data packet by the first repeater it came through.
        Each packet is counted once. Packets this repeater sent itself, and direct (routed) packets, never count."""
        if ptype not in TYPE_SURGE:
            return
        try:
            route, ts = int(p.get("route", -1)), float(p.get("timestamp") or 0)
        except (TypeError, ValueError):
            return
        if route not in (ROUTE_TRANSPORT_FLOOD, ROUTE_FLOOD) or ("rssi" in p and not p.get("rssi") and not p.get("snr")
                                                                  and not p.get("rx_radio_id")):
            return
        path = parse_path(p.get("original_path"))
        if not path:
            return
        pid = str(p.get("packet_hash") or p.get("id") or f"{ts}:{ptype}:{path[0]}")
        if pid in self._type_seen:
            return
        self._type_seen[pid] = ts
        while len(self._type_seen) > 20000:
            self._type_seen.popitem(last=False)
        self.type_events.append((ts, ptype, path[0].upper(), pid))
        horizon = time.time() - TYPE_SURGE_LONG_SECONDS
        while self.type_events and self.type_events[0][0] < horizon:
            self.type_events.popleft()

    def _kind_note(self, p: dict, ptype: int):
        """Airtime by kind of packet and the repeater it entered through, for FloodGuard's breakdown. For
        requests the one-byte codes of who it is from and to; for anonymous requests the start of the sender's
        key, which they carry in the clear. Never contents. Packets this repeater sent itself don't count."""
        if "rssi" in p and not p.get("rssi") and not p.get("snr") and not p.get("rx_radio_id"):
            return
        try:
            ts, length = float(p.get("timestamp") or 0), int(p.get("length") or 0)
        except (TypeError, ValueError):
            return
        pid = str(p.get("packet_hash") or p.get("id") or "")
        if not pid or pid in self._kind_seen:
            return
        self._kind_seen[pid] = None
        while len(self._kind_seen) > 30000:
            self._kind_seen.popitem(last=False)
        path = parse_path(p.get("original_path"))
        try:
            pl = bytes.fromhex(str(p.get("payload") or "")[:70])
        except ValueError:
            pl = b""
        src = dst = akey = ""
        if ptype in (0, 1, 2, 8) and len(pl) >= 2:
            dst, src = pl[:1].hex().upper(), pl[1:2].hex().upper()
        elif ptype == 7 and len(pl) >= 33:
            dst, akey = pl[:1].hex().upper(), pl[1:5].hex().upper()
        ms = self.airtime_ms(length) if length > 0 else 0.0
        radio = str(p.get("rx_radio_id") or "")[:24]
        hop = path[0].upper() if path else ""
        base = hop[:2] or "direct"
        mk = int(ts // 60 * 60)
        b = self.kind_min.get(mk)
        if b is None:
            b = self.kind_min[mk] = {"n": 0, "ms": 0.0, "k": {}, "e": {}, "a": {}, "r": {}, "pb": {}, "tm": 0}
            if len(self.kind_min) > 1 and next(reversed(self.kind_min)) != mk:   # out of order: keep minutes sorted
                self.kind_min = collections.OrderedDict(sorted(self.kind_min.items()))
            cut = time.time() - 3660
            while self.kind_min and next(iter(self.kind_min)) < cut:
                self.kind_min.popitem(last=False)
            b = self.kind_min.get(mk) or b
        b["n"] += 1
        b["ms"] += ms
        k = b["k"].setdefault(ptype, [0, 0.0])
        k[0] += 1
        k[1] += ms
        e = b["e"].setdefault(base, [0, 0.0, hop, {}])
        e[0] += 1
        e[1] += ms
        e[3][ptype] = e[3].get(ptype, 0) + max(ms, 0.001)   # airtime by kind through this way in
        if len(hop) > len(e[2]):
            e[2] = hop
        if radio:
            r = b["r"].setdefault(radio, [0, 0.0])
            r[0] += 1
            r[1] += ms
        if ptype in self.SOURCE_HOLD_KINDS and hop:
            pb = b["pb"].setdefault((ptype, hop[:2]), [0, 0.0, hop])
            pb[0] += 1
            pb[1] += ms
            if len(hop) > len(pb[2]):
                pb[2] = hop
        if akey:
            a = b["a"].setdefault(akey, [0, {}, {}])
            a[0] += 1
            a[1][dst] = a[1].get(dst, 0) + 1
            a[2][base] = a[2].get(base, 0) + 1
        if ptype in (0, 7):
            me = str((getattr(self, "me", None) or {}).get("hash") or "")[:2].upper()
            if me and dst == me:
                b["tm"] += 1
            if akey or src:
                self.req_times.append((ts, ptype, akey or src, dst, base))

    @staticmethod
    def _every(times: list) -> Optional[int]:
        """Seconds between sends when they come like clockwork (at least six, evenly spaced), else None."""
        if len(times) < 6:
            return None
        gaps = [b - a for a, b in zip(times, times[1:]) if b - a > 0.5]
        if len(gaps) < 5:
            return None
        mid = statistics.median(gaps)
        if mid < 2 or statistics.pstdev(gaps) > 0.25 * mid:
            return None
        return int(round(mid))

    def fg_breakdown(self, now: Optional[float] = None, secs: int = 3600) -> dict:
        """What the last hour's airtime went on: each kind of packet, the repeaters most of it came in through,
        anonymous requests by sender key, requests sent to this repeater, and anything sent like clockwork."""
        now = now or time.time()
        cut = now - secs
        mins = [b for m, b in self.kind_min.items() if cut - 60 < m <= now]
        total = sum(b["ms"] for b in mins)
        kinds: dict = {}
        entry: dict = {}
        anon: dict = {}
        radios: dict = {}
        me = str((getattr(self, "me", None) or {}).get("hash") or "")[:2].upper()
        to_me = sum(b["tm"] for b in mins)
        kind_via: dict = {}   # kind -> way in -> airtime
        for b in mins:
            for pt, (n, ms) in b["k"].items():
                k = kinds.setdefault(pt, [0, 0.0])
                k[0] += n
                k[1] += ms
            for base, (n, ms, hop, pk) in b["e"].items():
                for pt, v in pk.items():
                    kv = kind_via.setdefault(pt, {})
                    kv[base] = kv.get(base, 0.0) + v
                en = entry.setdefault(base, {"packets": 0, "ms": 0.0, "kinds": collections.Counter(), "hop": hop})
                en["packets"] += n
                en["ms"] += ms
                en["kinds"].update(pk)
                if len(hop) > len(en["hop"]):
                    en["hop"] = hop
            for key, (n, to, via) in b["a"].items():
                a = anon.setdefault(key, {"packets": 0, "to": collections.Counter(), "entry": collections.Counter()})
                a["packets"] += n
                a["to"].update(to)
                a["entry"].update(via)
            for radio, (n, ms) in b["r"].items():
                rr = radios.setdefault(radio, [0, 0.0])
                rr[0] += n
                rr[1] += ms
        polls: dict = {}
        for ts, pt, who, dst, base in self.req_times:
            if cut <= ts <= now:
                polls.setdefault((pt, who, dst, base), []).append(ts)
        rows = mins
        clock = []
        for (pt, who, dst, base), times in polls.items():
            ev = self._every(sorted(times))
            if ev:
                clock.append({"kind": PTYPE_LABEL.get(pt, f"type {pt}"), "from": who, "anon": pt == 7, "to": dst,
                              "to_me": bool(me) and dst == me, "entry": base, "every": ev, "packets": len(times)})
        clock.sort(key=lambda r: -r["packets"])
        return {"minutes": secs // 60, "airtime_s": round(total / 1000, 1), "packets": sum(b["n"] for b in rows), "me": me or None,
                "kinds": sorted(({"kind": PTYPE_LABEL.get(pt, f"type {pt}"), "ptype": pt, "packets": v[0],
                                  "airtime_s": round(v[1] / 1000, 1), "share": round(100 * v[1] / total) if total else 0,
                                  "via": self._shares({(entry[bs]["hop"] if bs in entry else bs) or "direct": x for bs, x in (kind_via.get(pt) or {}).items()})}
                                 for pt, v in kinds.items()), key=lambda r: -r["airtime_s"]),
                "entry": [{"hop": v["hop"] if v["hop"] else "direct", "packets": v["packets"], "airtime_s": round(v["ms"] / 1000, 1),
                           "share": round(100 * v["ms"] / total) if total else 0,
                           "main": PTYPE_LABEL.get(v["kinds"].most_common(1)[0][0], "?"),
                           "mix": self._shares({PTYPE_LABEL.get(pt, f"type {pt}"): x for pt, x in v["kinds"].items()})}
                          for _b, v in sorted(entry.items(), key=lambda kv: -kv[1]["ms"])[:6]],
                "anon": [{"key": k, "packets": v["packets"], "to": v["to"].most_common(1)[0][0],
                          "to_me": bool(me) and v["to"].most_common(1)[0][0] == me, "entry": v["entry"].most_common(1)[0][0]}
                         for k, v in sorted(anon.items(), key=lambda kv: -kv[1]["packets"])[:6]],
                "to_me": to_me, "clockwork": clock[:6],
                # Only when openHop says which radio heard each packet, and more than one did: never guessed.
                "radios": [{"radio": k, "packets": v[0], "airtime_s": round(v[1] / 1000, 1),
                            "busy": round(100 * v[1] / (secs * 1000), 1)} for k, v in sorted(radios.items())] if len(radios) > 1 else [],
                "hours": [{"hour": int(k), "kinds": {PTYPE_LABEL.get(int(pt), f"type {pt}"): v for pt, v in (self.hist[k].get("kt") or {}).items()}}
                          for k in sorted(self.hist) if int(k) >= now - 86400 and self.hist[k].get("kt")],
                "holds": self.source_holds_view(now), "lbt": self.lbt_view(now, secs)}

    @staticmethod
    def _shares(d: dict, top: int = 6) -> list:
        """{name: amount} as the biggest few, each with its percentage of the whole."""
        tot = sum(d.values()) or 1
        return [{"name": k, "share": round(100 * v / tot)} for k, v in sorted(d.items(), key=lambda kv: -kv[1])[:top]]

    def campaign_links(self, camps: dict, full: bool = False) -> list:
        """How spam campaigns link up, for reading only: nothing here ever holds or blocks anything. Two campaigns
        are linked when they share names (strong if two or more), when one name took over another's repeats or two
        names came from one device (strong), or when most of their copies came in through the same repeater (weak).
        Groups are built from strong links only, so one strong pair never lends its confidence to a campaign joined
        by a weak link; a weak link is shown on its own, as possibly related. Each says why, and can be hidden
        for 7 days."""
        cs = [(cid, cc) for cid, cc in camps.items() if cc.get("senders")][:40]
        if not cs:
            return []
        dev_of: dict = {}
        cut = time.time() - self.DEV_DAYS * 86400
        for key, rows in self.dev_names.items():
            for n, _f, last in rows:
                if last >= cut:
                    dev_of.setdefault(n, set()).add(key)
        took = {(a, b) for a, v in self.name_links.items() for b in v.get("after", [])}
        parent = list(range(len(cs)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        why: dict = {}

        def link(i, j, text, strong):
            if strong:
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[ri] = rj
            why.setdefault((min(i, j), max(i, j)), []).append((text, strong))
        top = [(cc["hops"].most_common(1)[0] if cc.get("hops") else (None, 0)) for _c, cc in cs]
        for i in range(len(cs)):
            si = cs[i][1]["senders"]
            for j in range(i + 1, len(cs)):
                sj = cs[j][1]["senders"]
                both = si & sj
                if both:
                    link(i, j, f"{len(both)} name{'s' if len(both) != 1 else ''} sent both", len(both) >= 2)
                pairs = [(a, b) for a in si for b in sj if (a, b) in took or (b, a) in took]
                if pairs:
                    link(i, j, f"'{pairs[0][0][:24]}' and '{pairs[0][1][:24]}' took over each other's repeats", True)
                dev = [(a, b) for a in si - both for b in sj - both if dev_of.get(a, set()) & dev_of.get(b, set())]
                if dev:
                    link(i, j, f"'{dev[0][0][:24]}' and '{dev[0][1][:24]}' came from the same device", True)
                hi, hj = top[i], top[j]
                if hi[0] and hi[0] == hj[0] and hi[1] * 2 >= len(cs[i][1]["events"]) and hj[1] * 2 >= len(cs[j][1]["events"]):
                    link(i, j, f"most copies of both came in through {hi[0]}", False)
        groups: dict = {}
        for i in range(len(cs)):
            groups.setdefault(find(i), []).append(i)
        sets = [(sorted(m), True) for m in groups.values() if len(m) >= 2]
        # weak links that join two separate strong groups (or lone campaigns): each pair on its own
        pairs: dict = {}
        for (i, j), rs in why.items():
            if find(i) != find(j) and rs:
                pairs.setdefault(tuple(sorted((find(i), find(j)))), set())
        for ri, rj in pairs:
            sets.append((sorted(groups[ri] + groups[rj]), False))
        out = []
        for members, strong in sets:
            mset = set(members)
            if strong:
                reasons = [r for (a, b), rs in why.items() if a in mset and b in mset for r in rs]
            else:   # only the links between the two sides
                reasons = [r for (a, b), rs in why.items() if a in mset and b in mset and find(a) != find(b) for r in rs]
            texts = sorted(cs[i][1]["events"][-1].text[:60] for i in members)
            gid = hashlib.sha1(("" if strong else "weak|").encode() + "|".join(texts).encode(), usedforsecurity=False).hexdigest()[:10]
            if self.links_dismissed.get(gid, 0) > time.time() - 7 * 86400:
                continue
            names = collections.Counter()
            hops = collections.Counter()
            for i in members:
                for e in cs[i][1]["events"]:
                    names[e.sender] += 1
                hops.update(cs[i][1]["hops"])
            seen = set()
            rs = []
            for t, st in sorted(reasons, key=lambda r: not r[1]):
                if t not in seen:
                    seen.add(t)
                    rs.append({"text": t, "strong": st})
            tot = sum(hops.values()) or 1
            ts = [t for i in members for e in cs[i][1]["events"] if (t := getattr(e, "ts", None))]
            in_camps = collections.Counter(n for i in members for n in cs[i][1]["senders"])
            out.append({"id": gid, "strong": strong, "reasons": rs[:6],
                        "first": round(min(ts)) if ts else None, "last": round(max(ts)) if ts else None,
                        "overlap": [n for n, k in in_camps.most_common(8) if k >= 2],
                        "repeater_only": all("came in through" in r["text"] for r in rs),
                        "campaigns": [{"example": cs[i][1]["events"][-1].text[:80], "copies": len(cs[i][1]["events"]),
                                       "names": len(cs[i][1]["senders"])} for i in members][:8],
                        "names": [n for n, _c in names.most_common(8)], "name_count": len(names),
                        "hops": [{"hop": h, "share": round(100 * c / tot)} for h, c in hops.most_common(4)]})
            if full:   # for matching incidents to a campaign group; never sent to the page
                out[-1]["all_names"] = sorted(names)[:400]
        out.sort(key=lambda g: (not g["strong"], -g["name_count"]))
        return out[:8]

    def _campaign_groups(self) -> list:
        """The campaign link groups with every name in them, worked out at most once a minute."""
        at, groups = getattr(self, "_cg_cache", (0.0, []))
        if time.time() - at > 60:
            try:
                groups = self.campaign_links(self.clusters, full=True)
            except Exception as e:   # a display extra: never get in the way of the list
                log.warning("Couldn't work out campaign links for Messages: %s", e)
                groups = []
            self._cg_cache = (time.time(), groups)
        return groups

    SOURCE_HOLD_SHARE = 0.35    # one repeater's share of all airtime, for one kind, before it counts as over its budget
    SOURCE_HOLD_PACKETS = 20
    SOURCE_HOLD_SECONDS = 600
    SOURCE_HOLD_MAX = 3
    SOURCE_HOLD_KINDS = (0, 6, 7)   # requests, group data, anonymous requests; never channel text, direct or control

    def source_over_budget(self, now: float) -> dict:
        """While the radio is congested: repeaters using more than their share of airtime for one kind of packet."""
        busy, share, n = self.fg_load(now)
        level = float(self.cfg.get("flood_busy_percent") or 15)
        if busy < level or n < self.FG_MIN_PACKETS:
            return {}
        cut = now - self.FG_WINDOW
        tot = 0.0
        per: dict = {}
        for m, b in self.kind_min.items():
            if cut - 60 < m <= now:
                tot += b["ms"]
                for key, (n, ms, hop) in b["pb"].items():
                    v = per.setdefault(key, [0, 0.0, hop])
                    v[0] += n
                    v[1] += ms
                    if len(hop) > len(v[2]):
                        v[2] = hop
        out = {}
        for (pt, _b), (cnt, ms, hop) in per.items():
            if tot and cnt >= self.SOURCE_HOLD_PACKETS and ms >= self.SOURCE_HOLD_SHARE * tot and not self.hop_allowed(hop):
                out[f"ptype:{pt}:{hop}"] = {"ptype": pt, "hop": hop, "packets": cnt, "share": round(100 * ms / tot),
                                            "busy": round(busy), "label": PTYPE_LABEL.get(pt, f"type {pt}")}
        return out

    def source_holds_view(self, now: float) -> list:
        return [dict(v, key=k, active=k in self.blocks) for k, v in sorted(self.source_watch.items(), key=lambda kv: -kv[1]["last"])
                if v["last"] > now - 86400][:10]

    def _advert_jump(self, base: str, n: int, now: float) -> bool:
        """Far more adverts through this neighbour in the last ten minutes than it usually passes on (its average
        over the rest of the last two hours)."""
        before = sum(1 for ts, pt, hop, _ in self.type_events
                     if pt == 4 and hop[:2] == base and now - TYPE_SURGE_LONG_SECONDS <= ts < now - TYPE_SURGE_SECONDS)
        usual = before / max(1, (TYPE_SURGE_LONG_SECONDS - TYPE_SURGE_SECONDS) / TYPE_SURGE_SECONDS)
        return n >= ADVERT_SURGE_TIMES * max(usual, 1)

    def type_surges(self, now: float) -> dict:
        """Kinds of packet where one first repeater sent most of what was flooded in, and a lot of it: over the
        last ten minutes (a burst), or over the last two hours at half the number (a slow, steady flood).
        Counts only; these packets are encrypted."""
        need = max(5, int(self.cfg.get("type_surge_packets", 40)))
        out = {}
        for secs, floor in ((TYPE_SURGE_SECONDS, need), (TYPE_SURGE_LONG_SECONDS, max(10, need // 2))):
            cutoff = now - secs
            total: collections.Counter = collections.Counter()
            per: collections.Counter = collections.Counter()
            slots: dict = {}
            longest: dict = {}
            for ts, ptype, hop, _pid in self.type_events:
                if ts >= cutoff:
                    base = hop[:2]   # the one-byte and longer forms of one repeater count together
                    total[ptype] += 1
                    per[(ptype, base)] += 1
                    slots.setdefault((ptype, base), set()).add(int(ts // 900))
                    if len(hop) > len(longest.get((ptype, base), "")):
                        longest[(ptype, base)] = hop
            cands = [(k, n, False) for k, n in per.items() if n >= floor and n >= 0.6 * total[k[0]]
                     and (k[0] not in TYPE_SUGGEST_ONLY or (secs == TYPE_SURGE_SECONDS and self._advert_jump(k[1], n, now)))]
            # A flood spread over a few repeaters: none has most of it, but together they carry nearly all of it.
            single = {k[0] for k, _, _ in cands}
            for ptype, tot in total.items():
                if tot < 2 * floor or ptype in single or ptype in TYPE_SUGGEST_ONLY:
                    continue
                top = sorted(((n, k) for k, n in per.items() if k[0] == ptype), reverse=True)[:TYPE_GROUP_MAX]
                if sum(n for n, _ in top) >= 0.75 * tot and all(n >= 0.15 * tot and n >= floor // 2 for n, _ in top):
                    cands += [(k, n, True) for n, k in top]
            for k, n, grouped in cands:
                hop = longest[k]
                key = f"ptype:{k[0]}:{hop}"
                steady = secs != TYPE_SURGE_LONG_SECONDS or len(slots[k]) >= 4   # a slow flood is steady
                if key in out or not steady or self.hop_allowed(hop) or key in self.blocks or self.suppressed.get(key, 0) > now:
                    continue
                out[key] = {"ptype": k[0], "hop": hop, "packets": n, "share": round(100 * n / total[k[0]]),
                            "label": TYPE_SURGE[k[0]], "minutes": secs // 60, "grouped": grouped}
        return out

    def route_surges(self, now: float) -> dict:
        """Routes (the first two repeaters) that suddenly carry many brand-new names. Looks at names, routes and
        timing only, never at what a message says. People SpamGuard knows, and routes already blocked, don't count."""
        c = self.cfg
        need = max(2, int(c.get("route_surge_names", 8)))
        cutoff = now - ROUTE_SURGE_SECONDS
        groups: dict[tuple, dict] = {}
        for e in self.events:
            if e.ts < cutoff or len(e.path) < 2:
                continue
            g = groups.setdefault(tuple(e.path[:2]), {"names": set(), "new": set(), "msgs": 0})
            g["msgs"] += 1
            if e.sender in self.allow_senders or self.is_known(e.sender):
                continue
            g["names"].add(e.sender)
            h = self.sender_history.get(e.sender)
            if h is None or h["count"] <= 2:
                g["new"].add(e.sender)
        out = {}
        for route, g in groups.items():
            if len(g["new"]) < need or len(g["new"]) < 0.6 * len(g["names"]):
                continue
            key = "route:" + ">".join(route)
            if key in self.blocks or f"hop:{route[0]}" in self.blocks or self.hop_allowed(route[0]):
                continue
            if self.suppressed.get(key, 0) > now:
                continue
            out[key] = {"route": list(route), "names": len(g["new"]), "messages": g["msgs"]}
        return out

    def decide(self) -> bool:
        if self.cfg.get("vary_limits") and int(time.time() // self.VARY_PERIOD) != getattr(self, "_vary_week", None):
            self.rebuild_cfg()   # a new week: this repeater's limits shift again
        c = self.cfg
        now = time.time()
        a = self.analyse()
        self.clusters = a["campaigns"]
        changed = False

        def want(key, kind, value, reason, source, channel=None, ttl=None, from_ts=None, sender=None, full=None):
            nonlocal changed
            if self.suppressed.get(key, 0) > now:
                return False
            if source in BOT_TRIP_SOURCES and (channel or "Public") in self.botsafe_channels:
                return False   # bot-safe channel: bots set this off just by working
            if self._add_block(key, kind, value, reason, source, channel, ttl, from_ts, sender=sender, full=full):
                changed = True
                return True
            return False

        if c.get("signed_watch"):
            self.signer_suggestions(now)
        elif self.signer_suggest:
            self.signer_suggest = {}

        # 0. Sentences several unknown names have sent, remembered for a fortnight (experimental).
        if c.get("remember_sentences"):
            cut = now - self.SENTENCE_DAYS * 86400
            for k, v in list(self.sentences.items()):
                if sum(1 for t in v["names"].values() if t >= cut) >= self.SENTENCE_NAMES and len(v["text"]) >= c["min_rule_chars"]:
                    key = "sentence:" + hashlib.sha1(k.encode(), usedforsecurity=False).hexdigest()[:10]
                    if self.sentence_quiet.get(key, 0) >= max(v["names"].values()):
                        continue   # let go for catching nothing, and not sent again since
                    if want(key, "text", v["text"], f"Sent by {len(v['names'])} different unknown names in the last fortnight",
                         "campaign", channel=v["ch"], from_ts=max(v["names"].values()), ttl=self.SENTENCE_DAYS * 86400,
                         full=v.get("last") or None):
                        self.blocks[key]["gate"] = True   # written after the known-people rule: people it knows get through
                    sb, newest = self.blocks.get(key), v.get("last") or ""
                    if sb and newest and not any(t in newest for t in self.block_texts(sb)):
                        # The newest copy is written so that no piece of the hold fits it: hold its longer words
                        # together instead, wherever they fall in the message.
                        ws = list(dict.fromkeys(w for w in re.findall(r"[^\W\d_]{5,}", newest)))
                        ws = [w for w in ws if w in sorted(ws, key=len, reverse=True)[:5]]
                        if len(ws) >= 4:
                            wkey = "sentencew:" + hashlib.sha1("|".join(ws).encode(), usedforsecurity=False).hexdigest()[:10]
                            if self.sentence_quiet.get(wkey, 0) < max(v["names"].values()) and want(wkey, "words", ws, f"Sent by {len(v['names'])} different unknown names in the last fortnight",
                                    "campaign", channel=v["ch"], from_ts=max(v["names"].values()), ttl=self.SENTENCE_DAYS * 86400):
                                self.blocks[wkey]["gate"] = True

        # 1. Spam campaigns: same/similar text from several names -> block the shared text.
        if c.get("enable_text_rules", True):
            for cc in a["campaigns"].values():
                if len(cc["senders"]) < c["text_distinct_senders"] or not cc.get("suspect"):
                    continue
                originals = list(dict.fromkeys(e.text for e in cc["events"]))
                raws = [strip_mentions(t) for t in originals]
                last = max(e.ts for e in cc["events"])
                common = self._rule_text(common_substring(raws, c["min_rule_chars"]), originals, c["min_rule_chars"])
                ws = common_words(raws, c["min_rule_chars"]) if len(raws) > 1 else None
                long_ttl = int(c.get("spam_text_days", 0) * 86400) if cc.get("strong") else 0
                ttl = max(long_ttl, c["block_ttl_seconds"]) if long_ttl else None
                if common:
                    want(text_key(common), "text", common,
                         f"Sent under {len(cc['senders'])} different names", "campaign",
                         channel=cc["events"][-1].channel, from_ts=last, ttl=ttl)
                if ws and (not common or len(common) < 0.6 * len(strip_emoji(raws[-1]))):
                    # Copies differ: also match on shared words, which survives emoji moving around.
                    want("words:" + hashlib.sha1("|".join(ws).encode(), usedforsecurity=False).hexdigest()[:10], "words", ws,
                         f"Sent under {len(cc['senders'])} different names, with small changes",
                         "campaign", channel=cc["events"][-1].channel, from_ts=last, ttl=ttl)
                # compared without spaces, so punctuation dropped into the middle of words changes nothing
                norms = {normalise(t).replace(" ", "") for t in originals}
                bare = {re.sub(r"\s+", " ", t if self.cfg.get("repeat_discount") else unicodedata.normalize("NFKC", t)).strip() for t in originals}   # as openHop sees them when on: full-width letters differ too
                if len(originals) >= 3 and len(norms) == 1 and max(len(normalise(t)) for t in originals) >= 30 and len(bare) >= 3 \
                        and "lockdown" not in self.blocks and self.suppressed.get("lockdown", 0) <= now:
                    # Every copy is the same message with its letters changed (capitals flipped, invisible characters
                    # sprinkled in), so no text rule can match the next one: hold names SpamGuard doesn't know briefly.
                    self.auto_lockdowns = [t for t in getattr(self, "auto_lockdowns", []) if t > now - 3600]
                    if len(self.auto_lockdowns) < 2:
                        self.auto_lockdowns.append(now)
                        self._add_block("lockdown", "lockdown", None,
                                        f"Automatic 15-minute lockdown: the same message from {len(cc['senders'])} names, "
                                        "disguised differently each time so no text rule can match it", "auto-lockdown", ttl=900)
                        self._important = True
                        self.note(f"The same message is arriving from {len(cc['senders'])} names with its letters changed each "
                                  "time: only people SpamGuard knows get through for 15 minutes")
                        changed = True
                if not common and not ws and cc.get("strong"):
                    # Variants share no usable text (heavy obfuscation): block each variant seen.
                    # Only when made-up or disguised names are involved: short everyday messages
                    # ("evening all") are often similar without sharing text.
                    for raw in raws[-5:]:
                        snip = middle_chunk(longest_piece(raw), c["text_rule_chars"])
                        if weighted_len(snip) >= c["min_rule_chars"]:
                            want(text_key(snip), "text", snip, "Variant of a spam campaign", "campaign",
                                 channel=cc["events"][-1].channel, from_ts=last)

        # 2. Duplicate suppression: the first copy gets through, repeats do not.
        if c.get("dedupe_enabled", False):
            variants: dict[str, dict] = {}
            for e in a["long"]:
                if e.ts >= now - c["dedupe_seconds"] and not e.exempt and not e.reaction and e.sender not in self.allow_senders \
                        and not self._caught_by_text(e) and len(e.norm) >= c["dedupe_min_chars"] * 0.6 \
                        and not (self.released and self._released(e)):
                    v = variants.setdefault(e.norm, {"raws": set(), "last": 0, "ch": e.channel, "senders": set()})
                    v["raws"].add(e.text)
                    v["senders"].add(e.sender)
                    v["last"] = max(v["last"], e.ts)
            for _norm, v in variants.items():
                if len(v["raws"]) < 2:
                    continue
                originals = sorted(v["raws"])
                raws = [strip_mentions(t) for t in originals]
                only = next(iter(v["senders"])) if len(v["senders"]) == 1 else None  # one person editing their own message
                common = self._rule_text(common_substring(raws, c["min_rule_chars"]), originals, c["min_rule_chars"])
                if common:
                    want(text_key(common), "text", common, "Re-sent with small changes", "dedupe",
                         channel=v["ch"], ttl=c["dedupe_seconds"], from_ts=v["last"], sender=only)
                ws = common_words(raws, c["min_rule_chars"])
                if ws and (not common or len(common) < 0.6 * len(strip_emoji(raws[-1]))):
                    want("words:" + hashlib.sha1("|".join(ws).encode(), usedforsecurity=False).hexdigest()[:10], "words", ws,
                         "Re-sent with emoji or symbols changed", "dedupe",
                         channel=v["ch"], ttl=c["dedupe_seconds"], from_ts=v["last"], sender=only)
            # Oldest first, so the rule remembers who sent the message originally.
            first: dict[str, Event] = {}
            last: dict[str, float] = {}
            for e in a["long"]:
                if e.ts < now - c["dedupe_seconds"]:
                    continue
                content = longest_piece(strip_mentions(e.text))
                if e.exempt or e.reaction or e.sender in self.allow_senders or len(content) < c["dedupe_min_chars"] \
                        or self._caught_by_text(e) or (self.released and self._released(e)):
                    continue  # already stopped by a text block: a second rule for the same message adds nothing
                snip = middle_chunk(content, c["text_rule_chars"])
                n = int(c["text_rule_chars"])
                if len(snip) < n <= len(content.strip()):
                    # whole words from the middle came out too short: take the characters as they come
                    body = content.strip()
                    snip = body[(len(body) - n) // 2:][:n]
                # A duplicate rule goes by duplicate suppression's own two lengths (which can go down to 5),
                # not by the shortest text a campaign rule may match.
                if len(snip) < min(c["min_rule_chars"], c["text_rule_chars"], c["dedupe_min_chars"]):
                    continue
                first.setdefault(snip, e)
                last[snip] = e.ts
            for snip, e in first.items():
                want(text_key(snip), "text", snip, "Copies under other names are blocked", "dedupe",
                     channel=e.channel, ttl=c["dedupe_seconds"], from_ts=last[snip], sender=e.sender)

        # 2b. One name sending the same message over and over: let the first few copies through, then stop
        # further copies of that message from that name for a while. (Never anything else they say.)
        if c.get("repeat_guard", True):
            groups: dict[tuple, list] = {}
            for e in a["long"]:
                if e.ts < now - c["repeat_window_seconds"] or e.exempt or e.reaction or e.sender in self.allow_senders:
                    continue
                content = longest_piece(strip_mentions(e.text)).strip()
                if len(content) < 8:
                    continue
                groups.setdefault((e.sender, e.channel, normalise(content)), []).append((e, content))
            for (who, ch, _), evs in groups.items():
                if len({x[0].packet for x in evs}) <= int(c["repeat_max"]):
                    continue
                snip = middle_chunk(evs[-1][1], c["text_rule_chars"])
                key = "repeat:" + hashlib.sha1(f"{who}|{snip}".encode(), usedforsecurity=False).hexdigest()[:10]
                if self.suppressed.get(key, 0) > now:
                    continue
                fresh = key not in self.blocks
                if self._add_block(key, "repeat", snip, f"Sent {len(evs)} times in a few minutes", "repeat",
                                   channel=ch, ttl=int(c["repeat_block_seconds"]), from_ts=evs[-1][0].ts,
                                   extra={"who": who}, full=evs[-1][1]):
                    changed = True
                    ways_in = collections.Counter(x[0].first_hop for x in evs)
                    if self._copied_from_elsewhere(who, ways_in):
                        self._unlearn_homes(who, ways_in)
                    elif fresh:
                        self._offence(who, now)

        # 2b'-r. Accidental double send: the first copy went out, so hold any further identical copy from that
        # name for a short while.
        pending, self.resend_new = self.resend_new, []
        if c.get("quick_resend", True) and c.get("quick_resend_hold", False) and c.get("repeat_guard", True):
            for who, ch, content, ts in pending:
                if len(content) < 6:
                    continue   # counted, but a hold on a word or two would match too much of what they say next
                snip = middle_chunk(content, c["text_rule_chars"])
                key = "resend:" + hashlib.sha1(f"{who}|{snip}".encode(), usedforsecurity=False).hexdigest()[:10]
                if self.suppressed.get(key, 0) > now:
                    continue
                if self._add_block(key, "repeat", snip, "Sent twice in a row", "repeat",
                                   channel=ch, ttl=int(c["quick_resend_seconds"]), from_ts=ts, extra={"who": who}):
                    changed = True

        # 2b''. Slow repeating: the same long message from one name, spread over hours so the quick check above
        # never sees it. Counts separate sends over a day; further copies are held for a few hours, and one
        # gets through each time the hold ends while they keep at it. Only repeats are counted, never content.
        if c.get("slow_repeat", True):
            win_s = int(c["slow_repeat_window_seconds"])
            # A name that takes over sending the same message after another name has stopped (someone
            # changing their name to start the count again) carries on that name's count. Two people who
            # post the same thing at overlapping times are still counted separately.
            same: dict[str, list] = {}
            for skey, rec in self.slow_sends.items():
                if skey.rsplit("|", 2)[-1][:1] in ("T", "L"):
                    continue   # counted per name only (a made-up code, or a link), never carried to another
                same.setdefault(skey.rsplit("|", 2)[-1] + "|" + str(rec["ch"]), []).append(rec)
            for skey, rec in self.slow_sends.items():
                recent = [t for t in rec["ts"] if t >= now - win_s]
                if not recent:
                    continue
                own = len(recent)
                after = []
                for other in same.get(skey.rsplit("|", 2)[-1] + "|" + str(rec["ch"]), ()):
                    if other is rec or not other["ts"] or other["ts"][-1] >= recent[0]:
                        continue
                    theirs = [t for t in other["ts"] if t >= now - win_s]
                    if theirs:
                        recent = theirs + recent
                        if other["who"] not in after:
                            after.append(other["who"])
                limit = int(c["slow_repeat_max"])
                is_short = skey.rsplit("|", 2)[-1].startswith("S")
                if is_short:
                    limit = 2 * limit + 2   # short messages: people do say the same few words more than once a day
                if self.repeat_offender(rec["who"], now):
                    limit = max(1, limit - 1)   # held for repeating before: one fewer copy before holding
                if len(recent) <= limit:
                    continue
                reason = f"Sent {len(recent)} times today" + ("" if own == len(recent) else ", partly under another name")
                if skey.rsplit("|", 2)[-1].startswith("T"):
                    reason = f"Sent {len(recent)} times today, each ending in a different made-up code"
                elif skey.rsplit("|", 2)[-1].startswith("L"):
                    reason = f"Sent the same link {len(recent)} times today"
                key = "slowrepeat:" + hashlib.sha1(skey.encode(), usedforsecurity=False).hexdigest()[:10]
                if self.suppressed.get(key, 0) > now:
                    continue
                fresh = key not in self.blocks
                # A name held for repeating before is held until its sends have aged out of the window: the
                # usual hold ends with one free copy, and that is the copy they keep coming back for.
                hold = int(c["slow_repeat_hold_seconds"])
                if self.repeat_offender(rec["who"], now):
                    hold = max(hold, min(win_s, 2 * 86400))
                if self._add_block(key, "repeat", rec["snip"], reason, "slowrepeat",
                                   channel=rec["ch"], ttl=hold, from_ts=max(recent),
                                   extra={"who": rec["who"], "after": after[:5]} if after else {"who": rec["who"]},
                                   full=rec.get("last") or None):
                    changed = True
                    if fresh:
                        self._offence(rec["who"], now)
                    if not fresh and not self.earned_known(rec["who"]) and not any(t > now - 3600 for t in self.offences.get(rec["who"], ())):
                        # Already held, and the hold had to take in a new copy: counts as being held again (once an
                        # hour at most).
                        self._offence(rec["who"], now)
                # A name that keeps being held for sending a link has the whole site held too: its next
                # picture is a new address, so counting copies of one link could never catch the first.
                if skey.rsplit("|", 2)[-1].startswith("L") and self.repeat_offender(rec["who"], now):
                    host = rec["snip"].split("/", 1)[0].lower() + "/"
                    hkey = "slowhost:" + hashlib.sha1(f"{rec['who']}|{rec['ch']}|{host}".encode(), usedforsecurity=False).hexdigest()[:10]
                    if self.suppressed.get(hkey, 0) <= now and "." in host and self._add_block(
                            hkey, "repeat", host, f"Keeps sending links to {host[:-1]} and has been held for repeating before",
                            "slowrepeat", channel=rec["ch"], ttl=hold, from_ts=max(recent),
                            extra={"who": rec["who"]}):
                        changed = True
                # A name held for repeating before that is still sending the same message far past the limit is held
                # by name on that channel for the same time. Never a name that has earned the known pass, so copying
                # a real person's name can't get them held this way.
                hb, newest = self.blocks.get(key), rec.get("last") or ""
                adrift = bool(hb and newest and not any(t in newest for t in self.block_texts(hb)))   # the hold can't follow it
                # ... or the hold has already had to follow a change in the wording twice
                # Someone SpamGuard knows well is never held by name for repeating themselves, only the repeated text
                # is. A name with only a handful of ordinary messages behind it hasn't earned that yet.
                kv = self.known.get(rec["who"]) or [now, now, 0]
                earned = self.earned_known(rec["who"]) and int(kv[2]) >= self.PASS_MIN_MSGS
                persist = (self.repeat_offender(rec["who"], now) and own > 2 * int(c["slow_repeat_max"])) or adrift \
                    or int((hb or {}).get("dodges") or 0) >= 2
                newly = self.earned_known(rec["who"]) and not earned   # has the pass, but only just
                home = (self.sender_history.get(rec["who"]) or {}).get("home") or {}
                scattered = len([h for h in rec.get("hops") or () if home.get(h, 0) < 3]) >= 3
                if newly and scattered:
                    newly = False   # the copies came in by three or more ways the name never uses: not them, hold the name
                # for them, only when the copies were changed to get round the hold, not for plain repetition
                if newly and (adrift or int((hb or {}).get("dodges") or 0) >= 2) and rec["who"] not in self.allow_senders:
                    # It may be them, or someone using the name: hold the name only through the repeaters these
                    # copies came in by, so the person still gets through any other way.
                    for hop in rec.get("hops") or ():
                        ikey = "imposter:" + hashlib.sha1(f"{rec['who']}|{hop}".encode(), usedforsecurity=False).hexdigest()[:10]
                        if self.suppressed.get(ikey, 0) <= now and self._add_block(
                                ikey, "imposter", hop, f"Their name sent the same message {own} times today through this repeater",
                                "slowrepeat", channel=rec["ch"], ttl=hold, from_ts=max(recent), extra={"who": rec["who"]}):
                            changed = True
                if persist and (not self.earned_known(rec["who"]) or (not earned and scattered)) \
                        and rec["who"] not in self.allow_senders:
                    pkey = "persist:" + hashlib.sha1(f"{rec['who']}|{rec['ch']}".encode(), usedforsecurity=False).hexdigest()[:10]
                    if self.suppressed.get(pkey, 0) <= now and self._add_block(
                            pkey, "burst", rec["who"], f"Sent the same message {own} times today and was held for it before",
                            "slowrepeat", channel=rec["ch"], ttl=hold, from_ts=max(recent)):
                        changed = True
                if after and len(recent) > int(c["slow_repeat_max"]):
                    old = self.name_links.get(rec["who"], {}).get("after", [])
                    self.name_links[rec["who"]] = {"after": (old + [a for a in after if a not in old])[:10], "ts": now}

        # 2b'-x. One name sending several different messages that each read like spam you marked.
        # The messages are all different, so the repeat counts above never see them together. What they share
        # is held for that name only (or just recorded, in the record-only mode).
        if c.get("text_sense"):
            win_s = int(c["slow_repeat_window_seconds"])
            for skey in list(self.sense_sends):
                lst = [x for x in self.sense_sends[skey] if x["ts"] >= now - win_s]
                if not lst:
                    del self.sense_sends[skey]
                    continue
                self.sense_sends[skey] = lst
                distinct = list(dict.fromkeys(x["text"] for x in lst))
                if len(distinct) < int(c["text_sense_count"]):
                    continue
                who, ch = skey.rsplit("|", 1)
                piece = common_substring([longest_piece(strip_mentions(t)).strip() for t in distinct],
                                         int(c.get("min_rule_chars", 14)))
                if not piece:
                    continue
                snip = middle_chunk(piece, 60)
                key = "sense:" + hashlib.sha1(f"{who}|{ch}|{snip}".encode(), usedforsecurity=False).hexdigest()[:10]
                if self.suppressed.get(key, 0) > now:
                    continue
                reason = f"Sent {len(distinct)} different messages today that read like spam you marked"
                if c.get("text_sense_log_only", True):
                    if self.sense_logged.get(key, 0) < now - 86400:
                        self.sense_logged[key] = now
                        self.stats["sense_would_hold"] = self.stats.get("sense_would_hold", 0) + 1
                        self._hist_bump(now, "sw")
                        self.ev({"type": "sense", "who": who, "value": snip, "count": len(distinct), "held": False})
                        self.note(f"Would have held a shared piece of {len(distinct)} spam-like messages from one name (record-only)")
                    continue
                fresh = key not in self.blocks
                if self._add_block(key, "repeat", snip, reason, "sense", channel=ch,
                                   ttl=int(c["slow_repeat_hold_seconds"]), from_ts=max(x["ts"] for x in lst),
                                   extra={"who": who}):
                    changed = True
                    if fresh:
                        self._hist_bump(now, "sh")
                        self.ev({"type": "sense", "who": who, "value": snip, "count": len(distinct), "held": True})
                        self._offence(who, now)

        # 2b'. Replays: further copies of an old message being sent again, from that name only.
        if c.get("replay_guard", True):
            for e in a["long"]:
                if not e.replay or e.matched:
                    continue
                content = longest_piece(strip_mentions(e.text)).strip()
                snip = middle_chunk(content, c["text_rule_chars"])
                key = "replay:" + hashlib.sha1(f"{e.sender}|{snip}".encode(), usedforsecurity=False).hexdigest()[:10]
                if self.suppressed.get(key, 0) > now:
                    continue
                if self._add_block(key, "repeat", snip, "An old message being sent again by another device", "replay",
                                   channel=e.channel, ttl=6 * 3600, from_ts=e.ts, extra={"who": e.sender}):
                    changed = True

        # 2c. A campaign block that keeps catching regulars (people SpamGuard knows, heard from where they
        # usually are) is ordinary chat, not spam: stop it. Someone copying a regular's name usually comes
        # from somewhere else, so that doesn't count.
        for key, b in list(self.blocks.items()):
            if b.get("source") != "campaign":
                continue
            caught = {e.sender for e in a["long"] if e.matched == key and self.is_known(e.sender)
                      and (self.sender_history.get(e.sender, {}).get("home") or {}).get(e.first_hop, 0) >= 3}
            if len(caught) >= 3:
                self.blocks.pop(key)
                self.suppressed[key] = now + 86400
                self.note(f"Stopped blocking {self.describe(b)}: it was catching {len(caught)} regulars, so it looks like ordinary chat")
                changed = True

        # 2d. A big flood of made-up names through many repeaters at once: a short automatic lockdown
        # (only people SpamGuard knows get through) until single-repeater blocks can catch up.
        if c.get("auto_lockdown", True) and c.get("enable_hop_rules", True) and "lockdown" not in self.blocks \
                and self.suppressed.get("lockdown", 0) > now:
            # Automatic lockdowns are paused: a flood now gets narrower holds on the repeaters it comes in by,
            # so pausing them can't be used to buy two free hours.
            recent = [e for e in a["window"] if e.ts >= now - 120 and e.random and not self.is_known(e.sender)]
            big_names, big_entries = len({e.sender for e in recent}), len({e.first_hop for e in recent})
            self.big_lockdowns = [t for t in getattr(self, "big_lockdowns", []) if t > now - 3600]
            # The pause is against a trickle keeping newcomers out all day. A real flood (many made-up names every
            # two minutes, each by a different way in, so no repeater can be held) still gets a short lockdown, again
            # if it is still going when one ends, up to a few an hour; smaller spam earlier can't use that up.
            if big_names >= self.BIG_FLOOD_NAMES and big_entries >= 10 and len(self.big_lockdowns) < self.BIG_LOCKDOWNS_PER_HOUR:
                self.big_lockdowns.append(now)
                self._add_block("lockdown", "lockdown", None,
                                f"Automatic 15-minute lockdown: {big_names} made-up names through {big_entries} repeaters in two minutes",
                                "auto-lockdown", ttl=900)
                self._important = True
                self.note(f"Very large flood ({big_names} made-up names) while automatic lockdowns were paused: "
                          "only people SpamGuard knows get through for 15 minutes")
                changed = True
            elif big_names >= 12 and big_entries >= 6:
                per = collections.Counter(e.first_hop for e in recent)
                for hop, n in per.items():
                    if n >= 2 and hop and hop != "DIRECT" and not self.hop_allowed(hop) and not self._busy_home(hop):
                        want(f"hop:{hop}", "hop", hop, f"{n} made-up names in a flood while automatic lockdowns are paused",
                             "lockdown-entry", ttl=900)
        if c.get("auto_lockdown", True) and "lockdown" not in self.blocks and self.suppressed.get("lockdown", 0) <= now:
            recent = [e for e in a["window"] if e.ts >= now - 120 and e.random and not self.is_known(e.sender)]
            names = {e.sender for e in recent}
            entries = {e.first_hop for e in recent}
            self.auto_lockdowns = [t for t in getattr(self, "auto_lockdowns", []) if t > now - 3600]
            if len(names) >= 12 and len(entries) >= 6 and len(self.auto_lockdowns) >= 2:
                # Two automatic lockdowns in an hour already: a few made-up names every quarter of an hour could
                # otherwise keep newcomers out all day. The other blocks carry on; you can still start one by hand.
                self.suppressed["lockdown"] = now + 7200
                self.note("Not starting a third automatic lockdown within an hour, so newcomers aren't kept out all day. "
                          "Automatic lockdowns are paused for two hours; you can still start one by hand")
                self._important = True
            elif len(names) >= 12 and len(entries) >= 6:
                self.auto_lockdowns.append(now)
                self._add_block("lockdown", "lockdown", None,
                                f"Automatic 15-minute lockdown: {len(names)} made-up names through {len(entries)} repeaters in two minutes",
                                "auto-lockdown", ttl=900)
                self._important = True
                self.note(f"Flood of {len(names)} made-up names through {len(entries)} repeaters: only people SpamGuard knows get through for 15 minutes")
                changed = True

        # 3. Source repeater blocking.
        if c.get("enable_hop_rules", True):
            for hop, h in a["hops"].items():
                if hop == "DIRECT" or self.hop_allowed(hop):
                    continue
                why = self.hop_signals(h)
                if why and self.suppressed.get(f"hop:{hop}", 0) > now:
                    # You took the block on this repeater off, so it isn't put back. If made-up names keep coming
                    # the same way, hold just that route (the repeater and the one after it) instead.
                    nxt = collections.Counter(tuple(e.path[:2]) for e in a["window"]
                                              if e.first_hop == hop and len(e.path) >= 2 and e.random
                                              and not self.is_known(e.sender))
                    if nxt and nxt.most_common(1)[0][1] >= 3:
                        pair, n = nxt.most_common(1)[0]
                        want("route:" + ">".join(pair), "route", list(pair),
                             f"{n} made-up names on this route (you removed the block on repeater {hop})",
                             "hop-route", ttl=int(c.get("hop_block_ttl_seconds", 7200)))
                    continue
                if why:
                    # Only brand-new names, nearly all on one route: block that route, which is narrower than
                    # everything through the repeater, and leave other routes through it alone.
                    narrow = self.narrow_route(hop, h, a["window"], why) if c.get("hop_prefer_route", True) else None
                    if narrow:
                        route, n = narrow
                        want("route:" + ">".join(route), "route", list(route),
                             f"{n} brand-new names started on this route (narrower than blocking repeater {hop})",
                             "hop-route", ttl=int(c.get("hop_block_ttl_seconds", 7200)))
                        continue
                    # A code several repeaters share can't say which of them the spam came through, so one sign
                    # alone is not enough to block everything with that code; it needs a second, independent one.
                    # The signs about names (made-up, brand-new) can all come from one spammer, so here they count
                    # as one; the same spam from several names is the sign that stands on its own.
                    lone = len(why) < 2 or len(h["campaign"]) < c["hop_campaign_senders"]
                    if lone and f"hop:{hop}" not in self.blocks and self._busy_home(hop):
                        # Many people SpamGuard knows start here: made-up names sent with a faked first repeater could
                        # otherwise get it blocked for every newcomer behind it. Hold just the route the spam uses
                        # (the repeater and the one after it), and wait for a second sign before the whole repeater.
                        nxt = collections.Counter(tuple(e.path[:2]) for e in a["window"]
                                                  if e.first_hop == hop and len(e.path) >= 2 and e.random
                                                  and not self.is_known(e.sender))
                        if nxt:
                            pair, n = nxt.most_common(1)[0]
                            if n >= 3:
                                want("route:" + ">".join(pair), "route", list(pair),
                                     f"{n} made-up names on this route, through a repeater many people you know use",
                                     "hop-route", ttl=int(c.get("hop_block_ttl_seconds", 7200)))
                        if self.suppressed.get("busy:" + hop, 0) <= now:
                            self.suppressed["busy:" + hop] = now + 3600
                            self.note(f"Held back from blocking repeater {hop}: {why[0]}, but it's the usual way in for many "
                                      "people SpamGuard knows, so it needs a second sign")
                        continue
                    if len(why) < 2 and len(hop) <= 2 and f"hop:{hop}" not in self.blocks \
                            and self.code_confidence(hop, settled=True) == "ambiguous":
                        if self.suppressed.get("shared:" + hop, 0) <= now:
                            self.suppressed["shared:" + hop] = now + 3600
                            self.note(f"Held back from blocking code {hop}: {why[0]}, but several repeaters heard here "
                                      "share that code, so it needs a second sign before everything with it is blocked")
                        continue
                    reason = why[0][0].upper() + why[0][1:] + (f" (and {len(why) - 1} other sign{'s' if len(why) > 2 else ''})" if len(why) > 1 else "")
                    want(f"hop:{hop}", "hop", hop, reason, "hop", ttl=int(c.get("hop_block_ttl_seconds", 7200)))

        # 3b. A route that suddenly carries many brand-new names (a spammer who keeps changing names but
        # always starts on the same first repeaters): suggest blocking it, or do so if you allowed that.
        if c.get("route_surge", True):
            found = self.route_surges(now)
            ttl = int(c.get("route_surge_ttl", 7200))
            auto = sum(1 for b in self.blocks.values() if b.get("source") == "route-auto")
            for key, d in found.items():
                if c.get("route_auto") and auto < ROUTE_AUTO_MAX:
                    want(key, "route", d["route"],
                         f"{d['names']} brand-new names started on this route within {ROUTE_SURGE_SECONDS // 60} minutes",
                         "route-auto", ttl=ttl)
                    auto += 1
                    found = {k: v for k, v in found.items() if k != key}
            for key in list(self.route_suggest):
                if key not in found:
                    del self.route_suggest[key]
            for key, d in found.items():
                if key not in self.route_suggest:
                    self.note(f"Route {'>'.join(d['route'])} suddenly carries {d['names']} brand-new names. Open Blocks to see the suggestion.")
                    self._important = True
                self.route_suggest[key] = dict(d, first=self.route_suggest.get(key, {}).get("first", now))
        elif self.route_suggest:
            self.route_suggest = {}

        # 3c. A flood of requests or group data (not channel text) coming through one first repeater.
        if c.get("type_surge", True):
            found = self.type_surges(now)
            ttl = int(c.get("route_surge_ttl", 7200))
            auto = sum(1 for b in self.blocks.values() if b.get("source") == "type-auto")
            for key, d in list(found.items()):
                if c.get("type_auto") and auto < TYPE_AUTO_MAX and d["ptype"] not in TYPE_SUGGEST_ONLY:
                    want(key, "ptype", {"ptype": d["ptype"], "hop": d["hop"]},
                         f"{d['packets']} flooded {d['label']} ({d['share']}% of those heard) came through this repeater in {d['minutes']} minutes",
                         "type-auto", ttl=ttl)
                    auto += 1
                    del found[key]
            for key in list(self.type_suggest):
                if key not in found:
                    del self.type_suggest[key]
            for key, d in found.items():
                if key not in self.type_suggest:
                    self.note(f"Repeater {d['hop']} suddenly floods in {d['packets']} {d['label']}. Open Blocks to see the suggestion.")
                    self._important = True
                self.type_suggest[key] = dict(d, first=self.type_suggest.get(key, {}).get("first", now))
        elif self.type_suggest:
            self.type_suggest = {}

        # 3d. Congestion (experimental): one entry repeater over its airtime budget for one kind of packet.
        mode = c.get("source_holds") if c.get("source_holds") in ("watch", "on") else "off"
        if mode != "off" and c.get("floodguard"):
            for key, d in self.source_over_budget(now).items():
                w = self.source_watch.get(key)
                held = sum(1 for b in self.blocks.values() if b.get("source") == "source-auto")
                act = mode == "on" and held < self.SOURCE_HOLD_MAX and key not in self.blocks \
                    and self.suppressed.get(key, 0) <= now
                if w is None or now - w["last"] > 3600:
                    self.note(f"FloodGuard: repeater {d['hop']} used {d['share']}% of the airtime on {d['label']} while the radio was "
                              f"{d['busy']}% busy. " + ("Held for ten minutes." if act else "Watch only, so nothing was held."
                                                        if mode == "watch" else "Not held: three such holds are already on."))
                    self.source_watch[key] = dict(d, first=now, last=now, times=1 + int((w or {}).get("times", 0)), watch=mode == "watch")
                else:
                    w.update(d, last=now, watch=mode == "watch")
                if act:
                    want(key, "ptype", {"ptype": d["ptype"], "hop": d["hop"]},
                         f"{d['share']}% of the airtime on {d['label']} through this repeater while the radio was {d['busy']}% busy",
                         "source-auto", ttl=self.SOURCE_HOLD_SECONDS)
            while len(self.source_watch) > 50:
                self.source_watch.pop(min(self.source_watch, key=lambda k: self.source_watch[k]["last"]))

        if self.learn_paths(a["long"]):
            changed = True

        # 4. A spammer whose repeater keeps changing identity: unknown first repeaters, same onward route.
        self.record_routes(a["long"])
        self._xp_count(a["long"])
        self.log_messages(a["long"])
        if self.evidence is not None:
            self.evidence.flush(keep_days=c["evidence_days"])
        if c.get("enable_rotation_guard", True):
            linked = set()
            for b in self.blocks.values():
                if b["kind"] == "hop":
                    linked |= {tuple(p.split(">")[1:]) for p in (b.get("paths") or {})}
            for suf, d in self.rotation_candidates(a["window"], a["campaigns"]).items():
                need = 2 if suf in linked else c["rotate_first_hops"]
                if len(suf) <= 1 and suf not in linked:
                    need *= 2   # a route of one repeater next to yours carries a lot of genuine traffic: be surer
                # Never block a route that people who have been chatting for a while depend on.
                regulars = {e.sender for e in a["long"] if e.path and tuple(e.path[1:]) == suf
                            and self.established(e.sender) and not e.random}
                if len(regulars) >= 3:
                    continue
                if len(d["origins"]) >= need and len(d["senders"]) >= 2:
                    route = ">".join(suf)
                    where = f"via {route}" if suf else "directly next to your repeater"
                    want(f"suffix:{route}", "suffix", list(suf),
                         f"{len(d['origins'])} never-seen repeaters sent spam {where}"
                         + (" (same route as a blocked spam repeater)" if suf in linked else ""), "rotation")
            # The same, but the first repeater is ignored: a spammer can write any first repeater into the start of
            # a path (even a real, trusted one), so the route after it is what counts. Only made-up names count,
            # and a route that regular chatters depend on is never blocked.
            names_needed = int(c.get("rotate_first_hops", 3)) + 2
            stems: dict[tuple, set] = {}
            stem_len: dict[tuple, int] = {}   # the longest route the made-up names used
            regs: dict[tuple, set] = {}
            for e in a["window"]:
                if len(e.path) < 3 or e.sender in self.allow_senders:
                    continue
                st = tuple(e.path[1:3])
                if self.established(e.sender) and not e.random:
                    regs.setdefault(st, set()).add(e.sender)
                elif not self.is_known(e.sender) and (e.random or e.obfuscated or noise_name(e.sender)):
                    stems.setdefault(st, set()).add(e.sender)
                    stem_len[st] = max(stem_len.get(st, 0), len(e.path))
            mem = self.stem_memory
            for st, names in stems.items():
                key = "stem:" + ">".join(st)
                # A route that was blocked in the last few days comes back after fewer names: the same spam keeps
                # arriving one new name at a time once the first block has run out.
                need = min(names_needed, self.STEM_REARM_NAMES) if 0 <= now - mem.get(">".join(st), -1e18) < self.STEM_MEMORY_DAYS * 86400 else names_needed
                if len(names) >= need and len(regs.get(st, ())) < 3 and key not in self.blocks:
                    if want(key, "stem", list(st),
                            f"{len(names)} made-up names came in on route {'>'.join(st)} behind a first repeater that keeps changing",
                            "rotation", ttl=int(c.get("hop_block_ttl_seconds", 7200))):
                        # Held only on routes about as long as the spam's: a genuine message that merely passes
                        # through the same repeaters on a much longer journey is left alone.
                        self.blocks[key]["max_hops"] = stem_len[st] + self.STEM_EXTRA_HOPS
                        mem[">".join(st)] = now      # only a block that was really made is remembered
                if len(mem) > 400:
                    self.stem_memory = mem = dict(sorted(mem.items(), key=lambda kv: -kv[1])[:200])
            # A trusted person heard through a blocked route: let their repeater through.
            for e in a["window"]:
                if e.sender in self.allow_senders and e.path:
                    b = self.blocks.get("suffix:" + ">".join(e.path[1:]))
                    if b and e.first_hop not in b.setdefault("user_allowed", []):
                        b["user_allowed"].append(e.first_hop)
                        self._important = True
                        self.note(f"Let repeater {e.first_hop} through on route {'>'.join(e.path[1:]) or '(direct)'} "
                                  f"because trusted '{e.sender}' uses it")
                        changed = True

        # 5a. One name sending far more than anyone normally does, whatever it says (each message new, so
        # none of the repeat limits counts them).
        if c.get("name_budget", True):
            sends: dict[tuple, dict] = {}
            ways: dict[tuple, collections.Counter] = {}
            for e in a["long"]:
                if e.ts < now - 600 or e.exempt or e.local or (e.sender and e.sender in self.allow_senders):
                    continue
                # copies of the same line within a minute (a resend, or heard twice) count once
                sends.setdefault((e.sender, e.channel), {})[(e.text, int(e.ts // 60))] = e.ts
                w = ways.setdefault((e.sender, e.channel), collections.Counter())
                w[e.first_hop] += 1
            for (who, ch), d in sends.items():
                if len(d) <= int(c["name_budget_max"]):
                    continue
                hops = ways.get((who, ch), collections.Counter())
                if self._copied_from_elsewhere(who, hops):
                    # A known name flooding in only from places that person never uses: hold the name from those
                    # repeaters (like a borrowed name), never the name everywhere, and don't count it against them.
                    # Those messages were counted as a usual way in when they arrived: take that back.
                    self._unlearn_homes(who, hops)
                    for hop in sorted(h for h in hops if h):
                        key = "imposter:" + hashlib.sha1(f"{who}|{hop}".encode(), usedforsecurity=False).hexdigest()[:10]
                        if self.suppressed.get(key, 0) <= now and self._add_block(
                                key, "imposter", hop, f"Their name sent {len(d)} messages in ten minutes, all through a "
                                "repeater they never use", "imposter", channel=ch, ttl=int(c["repeat_block_seconds"]),
                                from_ts=max(d.values()), extra={"who": who}):
                            changed = True
                    continue
                before = sum(max(0, n - hops.get(h, 0)) for h, n in (self.homes.get(who) or {}).items())
                if self.is_known(who) and before >= 5 and hops and all(HEX_HOP.fullmatch(str(h or "")) for h in hops):
                    # A person SpamGuard knows, flooding through a repeater they do use: it may be them, or someone
                    # copying the name and that repeater's code. Hold the name through the repeaters the flood
                    # used only, so the person still gets through any other way, and don't count it against them.
                    for hop in sorted(hops):
                        key = "imposter:" + hashlib.sha1(f"{who}|{hop}".encode(), usedforsecurity=False).hexdigest()[:10]
                        if self.suppressed.get(key, 0) <= now and self._add_block(
                                key, "imposter", hop, f"Their name sent {len(d)} messages in ten minutes through this repeater, "
                                "far more than anyone normally does", "budget", channel=ch,
                                ttl=int(c["repeat_block_seconds"]), from_ts=max(d.values()), extra={"who": who}):
                            changed = True
                    continue
                key = "budget:" + hashlib.sha1(f"{who}|{ch}".encode(), usedforsecurity=False).hexdigest()[:10]
                if self.suppressed.get(key, 0) > now:
                    continue
                fresh = key not in self.blocks
                if self._add_block(key, "burst", who, f"Sent {len(d)} messages in ten minutes, far more than anyone normally does",
                                   "budget", channel=ch, ttl=int(c["repeat_block_seconds"]), from_ts=max(d.values())):
                    changed = True
                    if fresh:
                        self._offence(who, now)

        # 5b. Several names SpamGuard doesn't know posting links to the same site, a different link each time.
        if c.get("link_campaign", True):
            sites: dict[tuple, dict] = {}
            for e in list(self.events):
                if e.ts < now - 3600 or e.exempt or e.local or self.is_known(e.sender):
                    continue
                host = link_host(e.text)
                if host:
                    sites.setdefault((e.channel, host), {})[e.sender] = e.ts
            for (ch, host), who in sites.items():
                if len(who) >= int(c["link_campaign_names"]):
                    want(f"linkhost:{host}", "links", [host + "/"], f"{len(who)} names it doesn't know posted links to {host} within an hour",
                         "linkhost", channel=ch, ttl=int(c["block_ttl_seconds"]), from_ts=max(who.values()))

        # 5c. While several names are spamming, a known name heard through a repeater it has never used may be
        # someone copying it: hold that name from there for a while (its usual ways in still work).
        calm = not self.attack_on(now)
        if c.get("imposter_guard", True):
            # Where the spam itself is coming in: real people's routes vary a lot, so a new way in alone means
            # little. A known name turning up through the very repeater the spam enters by is what a copy looks like.
            spam_in = {x.first_hop for x in a["long"] if x.ts > now - 3600 and x.path and not x.local and (
                x.random or x.obfuscated or (x.matched and not self._people_block(self.blocks.get(x.matched))))}
            fam_on = bool(c.get("spoof_watch"))
            for e in a["window"]:
                if e.matched or not e.path or e.local or e.exempt:
                    continue
                device = self._other_device(e)
                # Another device under the name, from a direction the name never comes from, even by a first
                # repeater the real person shares: the hops after it give the copy away.
                other_way = fam_on and device and e.direction == "new"
                if not self.is_known(e.sender) and not (fam_on and self._local(e.sender)) and not other_way:
                    continue   # (with the copied-name check on, a new spelling of a nearby person's name counts too)
                # This name's recent messages from here may already have been counted as a usual way in.
                here = sum(1 for x in a["window"] if x.sender == e.sender and x.first_hop == e.first_hop)
                base = self._family_homes(e.sender) if fam_on else (self.homes.get(e.sender) or {})
                hm = {h: n - (here if h == e.first_hop else 0) for h, n in base.items()}
                hm = {h: n for h, n in hm.items() if n > 0}
                mine = any(h == e.first_hop or hops_related(e.first_hop, h) for h in hm)
                hop = e.first_hop
                if mine and other_way:
                    hop = self._copy_hop(e.sender, e.path)
                    if not hop:
                        continue   # every repeater on its route is one the real person uses: show it, hold nothing
                elif mine and (not device or self._good_clock_via(e.sender, e.first_hop)):
                    continue   # a usual way in, and (for a wrong clock) one their own device is heard through
                if not device and sum(hm.values()) < 5:
                    continue
                far = device or self._far_from_home(e) or self._two_places(e, a["window"])
                if far:
                    pass   # a local name from far away, through a repeater it never uses: a copy, attack or not
                elif calm:
                    # No attack on: only a name with a long history, from a repeater it has never used, sending
                    # something spam-shaped (keyboard junk or a link) looks like a copy.
                    if sum(hm.values()) < 10 or not (any(ch in e.text for ch in JUNK_CHARS) or first_link(e.text)):
                        continue
                elif not any(e.first_hop == x or hops_related(e.first_hop, x) for x in spam_in):
                    continue
                key = "imposter:" + hashlib.sha1(f"{e.sender}|{hop}".encode(), usedforsecurity=False).hexdigest()[:10]
                if self.suppressed.get(key, 0) > now:
                    continue
                if hop == e.first_hop:
                    self._unlearn_homes(e.sender, {e.first_hop: here})
                extra = {"who": e.sender}
                if far:
                    fhm = self._family_homes(e.sender)
                    usual = self._usual_hops(e.sender)
                    via = max(fhm, key=fhm.get) if fhm else None
                    two = not device and self._two_places(e, a["window"])
                    extra["spoof"] = {"of": e.sender, "hops": len(e.path), "via": hop, "usual_hops": usual,
                                      "usual_via": via, "why": "device" if device else "two places" if two else "far"}
                    if device:
                        if hop == e.first_hop:
                            self._forget_way_in(e.sender, e.first_hop)
                        dr = self._dir_rec(e.sender, create=True)
                        if hop not in dr["bad"]:
                            dr["bad"] = (dr["bad"] + [hop])[-8:]
                        if hop not in dr["auto"]:
                            dr["auto"] = (dr["auto"] + [hop])[-8:]
                        why = (f"Copied name: {e.sender} sent from a different device than the one they usually use; "
                               f"this came {len(e.path)} hops via {hop}")
                    else:
                        why = (f"Copied name: {e.sender} is usually {usual if usual is not None else 'a few'} hops away"
                               + (f" via {via}" if via else "") + f"; this came {len(e.path)} hops via {e.first_hop}"
                               + (", while they were also heard nearby" if two else ""))
                else:
                    why = ("A well-known name sending something spam-shaped through a repeater it has never used" if calm
                           else "A known name heard through the repeater spam is coming in by, which it has never used")
                # Held by a repeater the real person never passes through, a copy can be held for days without
                # touching them; copies tend to come back in bursts hours apart.
                ttl = self.COPY_WAY_TTL if other_way and hop != e.first_hop else int(c["repeat_block_seconds"])
                if self._add_block(key, "imposter", hop, why, "spoof" if far else "imposter", channel=e.channel,
                                   ttl=ttl, from_ts=e.ts, extra=extra):
                    changed = True

        # 5d. A name tied to a signing key, arriving unsigned (or signed by another key) through a repeater that
        # person is never heard through: someone copying the name. Hold that name from there; openHop can't
        # check signatures, so this is how the copy is kept out there too.
        if c.get("signed_watch"):
            for e in a["window"]:
                if not e.unverified or not e.path or e.exempt:
                    continue
                hm = self.homes.get(e.sender) or {}
                if e.first_hop in hm or any(hops_related(e.first_hop, x) for x in hm):
                    continue   # their usual way in: may be them on a device that doesn't sign
                key = "imposter:" + hashlib.sha1(f"{e.sender}|{e.first_hop}".encode(), usedforsecurity=False).hexdigest()[:10]
                if self.suppressed.get(key, 0) > now:
                    continue
                if self._add_block(key, "imposter", e.first_hop,
                                   "Their name, without the signature of the key you trust as theirs, from a repeater they never use",
                                   "imposter", channel=e.channel, ttl=int(c["repeat_block_seconds"]), from_ts=e.ts,
                                   extra={"who": e.sender}):
                    changed = True

        # 5. Links from names SpamGuard doesn't know.
        hl = c.get("hold_links", "campaign")
        cur = self.blocks.get("links:new")
        if cur and cur.get("source") == "links" and cur.get("links_mode") != hl:
            self.blocks.pop("links:new")  # setting changed: start again under the new setting
            changed = True
        if hl == "always":
            want("links:new", "links", list(LINK_MARKS), "Links are always held unless the sender is known", "links",
                 ttl=PERMANENT_SECONDS)
        elif hl == "campaign":
            busy = [max(b["created"], b.get("last_hit") or 0) for b in self.blocks.values()
                    if b.get("source") == "campaign" and b["kind"] in ("text", "words") and not b.get("gate")]
            latest = max(busy, default=0)
            if latest > now - 3600:
                want("links:new", "links", list(LINK_MARKS),
                     "A spam campaign is under way, so links are held unless the sender is known", "links",
                     ttl=3600, from_ts=latest)
        if "links:new" in self.blocks:
            self.blocks["links:new"].setdefault("links_mode", hl)
            if self.blocks["links:new"].get("source") == "links" and self.blocks["links:new"]["value"] != LINK_MARKS:
                self.blocks["links:new"]["value"] = list(LINK_MARKS)   # made by an older version
                changed = True

        # 5b. Keyboard-symbol junk on Public: a standing block, so it works on the first message from a new
        # name (one-off junk never gives a second message to learn from). Known people pass first.
        if c.get("symbol_junk", True):
            jv = list(JUNK_CHARS) + (list(LOOKALIKE_CHARS) if c.get("lookalike_junk", True) else []) \
                + (list(PACKED_MARKS) if c.get("packed_text_junk") else [])
            if "junk:symbols" in self.blocks and self.blocks["junk:symbols"].get("source") == "junk" \
                    and self.blocks["junk:symbols"]["value"] != jv:
                self.blocks["junk:symbols"]["value"] = jv   # made by an older version, or the setting changed
                changed = True
            if "junk:symbols" not in self.blocks and self.suppressed.get("junk:symbols", 0) <= now \
                    and self._add_block("junk:symbols", "links", jv,
                                        "Keyboard-symbol junk on Public is held unless the sender is known", "junk",
                                        ttl=PERMANENT_SECONDS,
                                        extra={"only_channel": "Public", "names": list(JUNK_NAME_CHARS)}):
                changed = True
            elif "junk:symbols" in self.blocks:
                self.blocks["junk:symbols"].setdefault("names", list(JUNK_NAME_CHARS))
        elif self.blocks.pop("junk:symbols", None):
            changed = True

        changed = self._expire_blocks(now) or changed
        changed = self.review_watch(a["long"], now) or changed
        self._save_state(force=self._important and time.time() - self._last_save >= self.SAVE_URGENT_GAP)
        return changed

    KEEP_SOURCES = ("hop", "rotation", "slowrepeat", "repeat", "campaign", "links", "linkhost", "budget")
    KEEP_KINDS = ("hop", "stem", "route", "links", "text", "words", "repeat", "burst")
    KEEP_RECENT = 1800   # caught spam in the last half hour
    KEEP_STEP = 3600     # kept another hour each time
    KEEP_MAX = 86400     # a day from when it was made, at most
    RENEW_RECENT = 6 * 3600     # renew_holds: caught spam within the last six hours
    RENEW_STEP_MAX = 12 * 3600  # renewed for its own length, half a day at most each time
    RENEW_MAX = 7 * 86400       # never more than a week from when it was made

    def _expire_blocks(self, now: float) -> bool:
        """Remove blocks whose time is up (also when detection itself failed this round)."""
        changed = False
        # Blocks that stop everyone, people SpamGuard knows included, never last more than a week from now
        # (a repeater block on 'anything passing through', or text). Others can be kept until removed.
        for b in self.blocks.values():
            if self.covers_everyone(b) and b["expires"] - now > TEXT_BLOCK_MAX_SECONDS + 60:
                b["expires"] = now + TEXT_BLOCK_MAX_SECONDS
        for b in self.blocks.values():
            # A block still catching spam when its time is up is kept a little longer, so a campaign that is still
            # running doesn't get through the gap until the block is made again. Never longer than a day in all.
            if b["expires"] <= now and b.get("source") in self.KEEP_SOURCES and b["kind"] in self.KEEP_KINDS \
                    and float(b.get("last_spam") or 0) >= now - self.KEEP_RECENT and now < float(b.get("created") or now) + self.KEEP_MAX:
                b["expires"] = min(now + self.KEEP_STEP, float(b.get("created") or now) + self.KEEP_MAX)
        # Experimental: a hold that caught spam in the last few hours is renewed for its own length again when it
        # ends, up to a week from when it was made, so a campaign that pauses for a few hours doesn't find it gone.
        if self.cfg.get("renew_holds"):
            for b in self.blocks.values():
                made = float(b.get("created") or now)
                if b["expires"] <= now and b.get("source") in self.KEEP_SOURCES and b["kind"] in self.KEEP_KINDS \
                        and float(b.get("last_spam") or 0) >= now - self.RENEW_RECENT and now < made + self.RENEW_MAX:
                    life = max(self.KEEP_STEP, min(self.RENEW_STEP_MAX, float(b.get("ttl") or (b["expires"] - made))))
                    b["expires"] = min(now + life, made + self.RENEW_MAX)
                    b["renewed"] = int(b.get("renewed") or 0) + 1
                    self._hist_bump(now, "xr")
                    if b["renewed"] == 1:
                        self.note(f"Kept blocking {self.describe(b)}: it is still catching spam, so it was renewed")
        # A sentence hold that has caught nothing for two days is let go instead of waiting out its fortnight. It comes
        # back if the sentence is sent again. One that another rule already covers is not judged: it catches nothing
        # only because the other rule gets there first.
        covered = getattr(self, "_cover", None) or ()
        for k, b in self.blocks.items():
            if k.startswith(("sentence:", "sentencew:")) and b["expires"] > now and now - max(
                    float(b.get("created") or now), float(b.get("last_hit") or 0)) > self.SENTENCE_IDLE \
                    and not (b["kind"] == "text" and all((k, i) in covered for i in range(len(self.block_texts(b))))):
                b["expires"] = now
                self.sentence_quiet[k] = now
        # Experimental: a text hold made from your Spam answer that has caught nothing for a day is let go.
        if self.cfg.get("idle_answer_holds"):
            for b in self.blocks.values():
                if b.get("source") == "manual" and b["kind"] == "text" and b.get("answer") and b["expires"] > now \
                        and now - max(float(b.get("created") or now), float(b.get("last_hit") or 0)) > self.ANSWER_IDLE:
                    b["expires"] = now
        for k in [k for k, t in self.sentence_quiet.items() if t < now - self.SENTENCE_DAYS * 86400]:
            del self.sentence_quiet[k]
        # A bot or machine hold on a name ends once you trust that name there (from a Not spam answer, say).
        for b in self.blocks.values():
            if b.get("source") in ("pubbot", "machine") and b["expires"] > now and (
                    b.get("value") in self.allow_senders or self.trusted_here(b.get("value"), b.get("channel") or "Public")):
                b["expires"] = now
        for k in [k for k, b in self.blocks.items() if b["expires"] <= now]:
            b = self.blocks.pop(k)
            if b.get("source") != "dedupe":
                self._important = True
                self._day_bump(now, "bx")
                if b.get("kind") == "ptype":
                    # Requests and group data aren't messages, so they are counted from the packets heard instead
                    v = b.get("value") or {}
                    hop = str(v.get("hop") or "").upper()
                    n = sum(1 for ts, pt, h, _ in self.type_events if pt == v.get("ptype") and b["created"] <= ts <= now
                            and (h.startswith(hop) or hop.startswith(h)))
                    self.note(f"Stopped blocking {self.describe(b)} (ended after holding {n} packet{'' if n == 1 else 's'})")
                else:
                    self.note(f"Stopped blocking {self.describe(b)} (expired after {b.get('hits', 0)} catches)")
            changed = True
        for k in [k for k, v in self.suppressed.items() if v <= now]:
            del self.suppressed[k]
        for k in [k for k, v in self.released.items() if v < now - 86400]:
            del self.released[k]
        return changed

    def _stage_failed(self, stage: str, err: Exception) -> None:
        """One part of the check failed: the rest still runs. Logged in full once every ten minutes per part."""
        now = time.time()
        fails = self.__dict__.setdefault("stage_errors", {})
        last = fails.get(stage)
        fails[stage] = {"ts": now, "error": f"{type(err).__name__}: {err}"[:200],
                        "count": (last or {}).get("count", 0) + 1, "logged": (last or {}).get("logged", 0)}
        if now - fails[stage]["logged"] > 600:
            fails[stage]["logged"] = now
            log.exception("%s failed (the other checks still run)", stage)

    # ---- policy sync ----
    def rule_action(self, b: dict) -> str:
        a = b.get("action") or ("drop" if self.cfg["mode"] == "protect" else "log_only")
        return "drop" if a == "drop" else "log_only"

    def build_rules(self) -> list[dict]:
        main, tail = self.build_rule_sets()
        return main + tail

    def _text_cover(self) -> set:
        """Text pieces whose rule would never be the one to match, because an earlier rule of equal or wider reach
        already holds a piece of text that sits inside them (the same channels, the same action, no sender left out).
        Such a rule is left out of openHop's list and comes back by itself if the rule covering it goes away.
        Rules placed before the known-people rule can cover those after it, never the other way round."""
        cap = max(2, self.rule_ceiling())
        kept: list[tuple[str, frozenset, str]] = []
        skip: set = set()
        seen = 0
        rank = {"manual": 0, "hop": 1, "campaign": 2, "dedupe": 3}
        for gated in (False, True):
            items = sorted(((k, b) for k, b in self.blocks.items() if b["kind"] == "text" and isinstance(b.get("value"), str)
                            and bool(self.gated(b)) == gated), key=lambda kv: (rank.get(kv[1].get("source"), 2), -kv[1]["created"]))
            pieces = []
            for key, b in items:
                chc = self._channel_hash_cond(b)
                if chc is None:
                    continue
                reach = frozenset([chc["value"]] if chc["op"] == "equals" else chc["value"])
                action = self.rule_action(b)
                for i, t in enumerate(self.block_texts(b)):
                    if not t:
                        continue
                    seen += 1
                    # Only rules well inside the allowance are trusted to cover others: a rule the limit might drop must not.
                    pieces.append((len(t), seen, key, i, t, reach, action, seen <= cap // 2 and (gated or not b.get("sender"))))
            pieces.sort(key=lambda x: (x[0], x[1]))
            for _, _, key, i, t, reach, action, covers in pieces:
                if any(kt in t and reach <= kr and action == ka for kt, kr, ka in kept):
                    skip.add((key, i))
                elif covers:
                    kept.append((t, reach, action))
        return skip

    def build_rule_sets(self) -> tuple[list[dict], list[dict]]:
        """The rule sets, each rule checked first: a rule openHop could read as "match everything" (an empty or
        nested group, a missing field, an unknown operator or action) is left out and reported, never sent."""
        main, tail = self._build_rule_sets_raw()
        bad: list[tuple[str, str]] = []
        out = []
        for rules in (main, tail):
            keep = []
            for r in rules:
                why = rule_problem(r)
                if why:
                    bad.append((str(r.get("name") or r.get("id") or "?")[:80], why))
                else:
                    keep.append(r)
            out.append(keep)
        ids = [r.get("id") for r in out[0] + out[1]]
        if len(ids) != len(set(ids)):
            seen: set = set()
            for rules in out:
                for r in list(rules):
                    if r.get("id") in seen:
                        rules.remove(r)
                        bad.append((str(r.get("name"))[:80], "has the same id as another rule"))
                    seen.add(r.get("id"))
        sig = tuple(sorted(bad))
        if sig != getattr(self, "_bad_rules_sig", ()):
            self._bad_rules_sig = sig
            for name, why in bad[:5]:
                self.note(f"Left a rule out of openHop's list because it {why}: {name}. Please report this.")
        self.bad_rules = bad
        return out[0], out[1]

    def _build_rule_sets_raw(self) -> tuple[list[dict], list[dict]]:
        """(rules placed before your own openHop rules, rules placed after them).
        Rotation blocks contain 'allow' exceptions, so they go after your rules and never
        override anything you have set up yourself."""
        self.hops_stale = 0
        self._route_prep()
        # Rules the holds would need with every extra piece: past 70% of the allowance, each keeps only its newest.
        need = sum(1 + len(b.get("alts") or []) if b["kind"] in ("text", "repeat") else
                   len(b["value"]) if isinstance(b.get("value"), list) and b["kind"] == "links" else 1
                   for b in self.blocks.values())
        self._rules_tight = need > 0.7 * self.rule_ceiling()
        if self.cfg.get("paused"):
            self._cover = set()
            return [], []
        self._cover = self._text_cover()
        tail: list[dict] = []
        for key, b in sorted(self.blocks.items(), key=lambda kv: kv[1]["id"]):
            if b["kind"] != "suffix":
                continue
            per = [self._hop_forms(h) for h in b["value"]]
            sizes = [z for z in self._sizes_now if all(z in f for f, _, _ in per)]
            self._route_count(any(nw for _, nw, _ in per), any(sh for _, _, sh in per), bool(sizes))
            ids = b.setdefault("allow_ids", {})
            origins = sorted(self.allowed_origins(b))[: int(self.cfg["max_origins_per_route"])]
            for size in sizes:
                suf = [f[size] for f, _, _ in per]
                first = size == sizes[0]
                tag = "" if first else f"@{size}"
                for o in origins:
                    # an exception only ever lets more through, so it is shortened freely
                    oh = o.upper()[: 2 * size] if len(o) >= 2 * size else None
                    if oh is None:
                        continue
                    if first:
                        if o not in ids:
                            ids[o] = self._new_id()
                        aid = ids[o]
                    else:
                        aid = self._size_id(b, f"allow:{o}{tag}")
                    tail.append({"id": aid, "name": f"{RULE_PREFIX}{key}:allow:{o}{tag}", "enabled": True,
                                 "if": {"all": [
                                     {"field": "payload_type", "op": "equals", "value": PAYLOAD_TYPE_GRP_TXT},
                                     {"field": "path_hashes", "op": "equals", "value": [oh] + suf}]},
                                 "then": {"action": "allow"}})
                tail.append({"id": b["id"] if first else self._size_id(b, str(size)),
                             "name": f"{RULE_PREFIX}{key}{tag}" + self._rule_label(b), "enabled": True,
                             "if": {"all": [
                                 {"field": "payload_type", "op": "equals", "value": PAYLOAD_TYPE_GRP_TXT},
                                 {"field": "hop_count", "op": "equals", "value": len(suf) + 1}]
                                 + [{"field": "path_hashes", "op": "contains", "value": h} for h in suf]},
                             "then": {"action": self.rule_action(b)}})
        # Hard ceiling on everything SpamGuard writes, however many blocks a spam wave creates: too many
        # rules can overload openHop (a tester saw its database lock up at ~740 rules from a similar tool).
        # Repeater, links and lockdown blocks (and their known-people rule) come first; the main list,
        # whose oldest duplicate rules go first, gets what is left. Trimming the tail from the end drops
        # the newest blocks first and never an 'allow' without the block below it.
        cap = self.rule_ceiling()
        # FloodGuard's rules sit straight after the known-people rule, so channel messages from people
        # SpamGuard knows always get through, and before the other blocks, so the rule limit never drops them.
        gated, flood = self._build_gated(), self._build_flood()
        if flood:
            k = next((i for i, r in enumerate(gated) if str(r.get("name", "")).endswith("known-people")), None)
            gated = (gated[:k + 1] + flood + gated[k + 1:]) if k is not None else [self._known_rule()] + flood
        tail = self._not_own(tail + gated)
        # Standing rules are never pushed out by the limit, however many blocks a spam wave creates: the
        # wardriving rule, FloodGuard's rules and the known-people rule they rely on. They count towards
        # the limit; the blocks share what is left.
        wd = self._not_own(self._build_wardrive() + self._build_damaged() + self._build_public_bots() + self._build_machine())
        keep_ids = {r["id"] for r in flood}
        if flood:
            keep_ids.add(self._rid("known:*"))
        # Your own blocks and a lockdown are left out only after every automatic one: they are the most deliberate.
        mine = set()
        for b in self.blocks.values():
            if b.get("source") == "manual" or b["kind"] == "lockdown":
                mine |= set((b.get("ids") or {}).values()) | ({b["id"]} if b.get("id") is not None else set())
        budget = max(0, cap - len(wd))
        left_out = 0
        if len(tail) > budget:
            for protect in (keep_ids | mine, keep_ids):
                while len(tail) > budget:
                    drop = next((i for i in range(len(tail) - 1, -1, -1) if tail[i]["id"] not in protect), None)
                    if drop is None:
                        break
                    del tail[drop]
                    left_out += 1
            if len(tail) == 1 and "known-people" in str(tail[0].get("name")):
                tail = []
        if left_out and left_out != self.stats.get("rules_left_out"):
            self.note(f"Rule limit ({cap}) reached - {left_out} of the newest automatic blocks were left out of openHop")
        self.stats["rules_left_out"] = left_out
        main = wd + self._not_own(self._build_main(max(0, cap - len(tail) - len(wd))))
        main, tail = self._not_watched_only(main), self._not_watched_only(tail)
        return self._botsafe(main), self._botsafe(tail)

    def _botsafe(self, rules: list[dict]) -> list[dict]:
        """Bot-safe channels: rules from blocks bots set off just by working don't apply there."""
        secrets = [self.cfg["channels"][c] for c in sorted(self.botsafe_channels) if c in self.cfg["channels"]]
        if not secrets:
            return rules
        ids = set()
        for b in self.blocks.values():
            if b.get("source") in BOT_TRIP_SOURCES or b.get("kind") in BOT_TRIP_SOURCES:
                ids.add(b.get("id"))
                ids.update((b.get("size_ids") or {}).values())
        for k in ("pubbot", "machine", "template"):
            ids.update(v for rk, v in self.rule_ids.items() if rk.startswith(k))
        return self._not_watched_only(rules, secrets, only=ids)

    def _not_watched_only(self, rules: list[dict], secrets: Optional[list] = None, only: Optional[set] = None) -> list[dict]:
        """Channels you chose to read without blocking: no rule about channel messages applies on them. With
        only, just those rules (by id), for bot-safe channels."""
        if secrets is None:
            secrets = [self.cfg["channels"][c] for c in sorted(self.watch_channels) if c in self.cfg["channels"]]
        if not secrets:
            return rules
        out = []
        for r in rules:
            if only is not None and r.get("id") not in only:
                out.append(r)
                continue
            conds = (r.get("if") or {}).get("all")
            if (r.get("then") or {}).get("action") not in ("drop", "log_only") or not isinstance(conds, list) or not any(
                    c.get("field") == "payload_type" and c.get("value") == PAYLOAD_TYPE_GRP_TXT for c in conds):
                out.append(r)
                continue
            ch = next((c for c in conds if c.get("field") == "channel_hash"), None)
            if ch is None:
                conds.extend({"field": "channel_hash", "op": "not_equals", "value": x} for x in secrets)
            elif ch.get("op") == "in":
                ch["value"] = [x for x in ch["value"] if x not in secrets]
                if not ch["value"]:
                    continue
            elif ch.get("op") == "equals" and ch.get("value") in secrets:
                continue
            out.append(r)
        return out

    @staticmethod
    def _not_own(rules: list[dict]) -> list[dict]:
        """SpamGuard's blocks never apply to messages this repeater sends itself (its own companions and
        room servers): openHop tells the rules so (local_transmission), and that can't be faked over the air.
        'not_equals true' also matches on an older openHop that doesn't say, so nothing is lost there."""
        for r in rules:
            if (r.get("then") or {}).get("action") in ("drop", "log_only"):
                conds = r.setdefault("if", {}).setdefault("all", [])
                if not any(c.get("field") == "local_transmission" for c in conds):
                    conds.append({"field": "local_transmission", "op": "not_equals", "value": True})
        return rules

    def _rid(self, key: str) -> int:
        if key not in self.rule_ids:
            self.rule_ids[key] = self._new_id()
        return self.rule_ids[key]

    # ---- wardriving pings
    MAPPER_PREFIX = "@[MapperBot]"   # how MeshMapper pings start
    MAPPER_PREFIXES = ("@[MapperBot]", "MM:")   # MeshRank shows current MeshMapper pings as "MM:..."

    WARDRIVE_CHANNEL = "#wardriving"   # the channel MeshMapper uses; not configurable

    def wardrive_channels(self) -> dict[str, str]:
        """The wardriving channel to leave unrepeated, name -> key."""
        return {self.WARDRIVE_CHANNEL: hashtag_secret(self.WARDRIVE_CHANNEL)}

    def wardrive_collisions(self) -> list[str]:
        """Wardriving channels whose one-byte channel code is shared with a channel openHop can read. A packet
        only carries that byte, so for those the rule also checks the message looks like a MeshMapper ping."""
        known = dict(self.cfg.get("channels") or {})
        known.update(getattr(self, "openhop_channels", {}) or {})
        out = []
        for name, key in self.wardrive_channels().items():
            hb = channel_hash_byte(key)
            if any(channel_hash_byte(k) == hb and k.lower() != key for k in known.values() if isinstance(k, str)):
                out.append(name)
        return out

    def _build_wardrive(self) -> list[dict]:
        """Don't repeat wardriving pings (off by default). Only readable messages on those channels; this
        repeater's own companions are never affected (_not_own)."""
        c = self.cfg
        if not c.get("wardrive_block"):
            return []
        act = "drop" if c["mode"] == "protect" else "log_only"
        clash = set(self.wardrive_collisions())
        rules = []
        for name, key in sorted(self.wardrive_channels().items()):
            conds = [{"field": "payload_type", "op": "equals", "value": PAYLOAD_TYPE_GRP_TXT},
                     {"field": "channel_hash", "op": "equals", "value": key},
                     {"field": "channel_decryptable", "op": "equals", "value": True}]
            if name not in clash:
                rules.append({"id": self._rid(f"wardrive:{key}"), "name": f"{RULE_PREFIX}wardriving pings on {name}",
                              "enabled": True, "if": {"all": conds}, "then": {"action": act}})
                continue
            # The engine only nests one level, so a shared channel code gets one rule per ping form.
            for i, pre in enumerate(self.MAPPER_PREFIXES):
                rid_key = f"wardrive:{key}" if i == 0 else f"wardrive:{key}:{i}"
                rules.append({"id": self._rid(rid_key), "name": f"{RULE_PREFIX}wardriving pings on {name}",
                              "enabled": True, "if": {"all": conds + [{"field": "channel_message_body",
                                                                      "op": "starts_with", "value": pre}]},
                              "then": {"action": act}})
        return rules

    def _build_public_bots(self) -> list[dict]:
        """Keep bots off Public (opt-in, and only counting at first): one rule per bot shape, Public only,
        readable messages only. This repeater's own companions are never affected (_not_own)."""
        c = self.cfg
        if not c.get("public_bots") or c.get("public_bots_log_only", False):
            return []
        act = "drop" if c["mode"] == "protect" and not c.get("paused") else "log_only"
        rules = []
        for i, (op, vals) in enumerate(PUBLIC_BOT_SHAPES):
            conds = [{"field": "payload_type", "op": "equals", "value": PAYLOAD_TYPE_GRP_TXT},
                     {"field": "channel_hash", "op": "equals", "value": PUBLIC_CHANNEL_KEY},
                     {"field": "channel_decryptable", "op": "equals", "value": True}]
            conds += [{"field": "channel_message_body", "op": op, "value": v} for v in vals]
            rules.append({"id": self._rid(f"pubbot:{i}"), "name": f"{RULE_PREFIX}bots on Public ({i + 1})",
                          "enabled": True, "if": {"all": conds}, "then": {"action": act}})
        return rules

    def machine_channels(self) -> list[str]:
        """The channels where machine messages are stopped (experimental, off by default)."""
        scope = self.cfg.get("machine_block") or "off"
        if scope == "public":
            return [n for n in self.cfg["channels"] if self.is_public_channel(n)] or ["Public"]
        if scope == "all":
            return sorted(n for n in self.cfg["channels"] if n not in self.watch_channels)
        return []

    def _build_machine(self) -> list[dict]:
        """Stop Reticulum traffic carried over a channel from its first message: one rule on the chosen channels.
        Other machine messages can't be described to openHop by their shape, so those are held per name instead
        (_note_machine). This repeater's own companions are never affected (_not_own)."""
        chans = self.machine_channels()
        keys = list(dict.fromkeys(self.cfg["channels"].get(n, PUBLIC_CHANNEL_KEY) for n in chans))
        if not keys:
            return []
        act = "drop" if self.cfg["mode"] == "protect" and not self.cfg.get("paused") else "log_only"
        chc = {"field": "channel_hash", "op": "equals", "value": keys[0]} if len(keys) == 1 else \
            {"field": "channel_hash", "op": "in", "value": keys}
        return [{"id": self._rid("machine:rns"), "name": f"{RULE_PREFIX}machine messages (Reticulum)", "enabled": True,
                 "if": {"all": [{"field": "payload_type", "op": "equals", "value": PAYLOAD_TYPE_GRP_TXT}, chc,
                                {"field": "channel_decryptable", "op": "equals", "value": True},
                                {"field": "channel_message_body", "op": "starts_with", "value": "RNS:"}]},
                 "then": {"action": act}}]

    def damaged_rule_ids(self) -> set:
        return {v for k, v in self.rule_ids.items() if k.startswith("damaged:")}

    def _build_damaged(self) -> list[dict]:
        """Don't pass on damaged copies of Public messages (off by default): flood packets on Public that
        openHop cannot read although it holds the key. Only Public, only flood packets, and never without the
        rule-check fix, because a stale rule check could judge a good packet unreadable."""
        c = self.cfg
        if not c.get("drop_damaged") or self.openhop_rulecheck_fix() is False:
            return []
        act = "drop" if c["mode"] == "protect" and not c.get("paused") else "log_only"
        return [{"id": self._rid(f"damaged:{PUBLIC_CHANNEL_KEY}"), "name": f"{RULE_PREFIX}damaged copies on Public",
                 "enabled": True,
                 "if": {"all": [{"field": "payload_type", "op": "equals", "value": PAYLOAD_TYPE_GRP_TXT},
                                {"field": "route_type", "op": "in", "value": [ROUTE_TRANSPORT_FLOOD, ROUTE_FLOOD]},
                                {"field": "channel_hash", "op": "equals", "value": PUBLIC_CHANNEL_KEY},
                                {"field": "channel_decryptable", "op": "equals", "value": False}]},
                 "then": {"action": act}}]

    def wardrive_rule_ids(self) -> set:
        return {v for k, v in self.rule_ids.items() if k.startswith("wardrive:")}

    def _trusted_on_rules(self) -> list[dict]:
        """Names trusted on one channel only: one 'allow' rule per such channel, just before the known-people rule."""
        per: dict[str, list] = {}
        for name, chans in sorted(self.trust_on.items()):
            for ch in chans:
                if ch in self.cfg["channels"]:
                    per.setdefault(ch, []).append(name)
        return [{"id": self._rid(f"trusted-on:{ch}"), "name": f"{RULE_PREFIX}trusted-on:{ch}", "enabled": True,
                 "if": {"all": [{"field": "payload_type", "op": "equals", "value": PAYLOAD_TYPE_GRP_TXT},
                                {"field": "channel_decryptable", "op": "equals", "value": True},
                                {"field": "channel_hash", "op": "equals", "value": self.cfg["channels"][ch]},
                                {"field": "channel_sender", "op": "in", "value": names}]},
                 "then": {"action": "allow"}} for ch, names in sorted(per.items())][:20]

    def _known_rule(self) -> dict:
        return {"id": self._rid("known:*"), "name": f"{RULE_PREFIX}known-people", "enabled": True,
                "if": {"all": [{"field": "payload_type", "op": "equals", "value": PAYLOAD_TYPE_GRP_TXT},
                               {"field": "channel_decryptable", "op": "equals", "value": True},
                               {"field": "channel_sender", "op": "in", "value": "@spamguard.known_senders"}]},
                "then": {"action": "allow"}}

    def _build_flood(self) -> list[dict]:
        """FloodGuard's rules: the flood limit while a flood is being contained, and the fixed hop limits
        for unscoped flood packets and adverts (MeshCore's flood.max.unscoped and flood.max.advert).
        They look only at how a packet travels (flood or direct, hops so far, adverts), never at who
        sent it or what it says. Direct (routed) packets are never touched."""
        c = self.cfg
        if not c.get("floodguard"):
            return []
        act = "drop" if c["mode"] == "protect" and self.fg_can_act() else "log_only"
        flood = {"field": "route_type", "op": "in", "value": [ROUTE_TRANSPORT_FLOOD, ROUTE_FLOOD]}
        rules = []

        def cap(key: str) -> tuple:
            """(hops, action) for a fixed hop limit. While FloodGuard is still learning it already stops packets
            beyond the loosest limit learning could ever pick (or the one you set yourself), so a new install is
            protected from the start without ever being stricter than it will end up."""
            v = int(c.get(key) or 0)
            if self.fg_can_act() or not v:
                return v, act
            prot = "drop" if c["mode"] == "protect" else "log_only"
            if key in self.settings or key in self.file_cfg:
                return v, prot
            return max(v, FG_AUTO_KEYS[key][1]), prot
        lim = self.fg.get("limit")
        if lim:
            rules.append({"id": self._rid("flood:limit"), "name": f"{RULE_PREFIX}flood-limit (floodguard, {lim}+ hops)",
                          "enabled": True, "if": {"all": [flood, {"field": "hop_count", "op": "gte", "value": int(lim)}]},
                          "then": {"action": act}})
        u, u_act = cap("flood_max_unscoped")
        if u:
            rules.append({"id": self._rid("flood:unscoped"),
                          "name": f"{RULE_PREFIX}flood-max-unscoped (floodguard, {u}+ hops)", "enabled": True,
                          "if": {"all": [{"field": "route_type", "op": "equals", "value": ROUTE_FLOOD},
                                         {"field": "hop_count", "op": "gte", "value": u}]},
                          "then": {"action": u_act}})
        a, a_act = cap("flood_max_advert")
        if a:
            rules.append({"id": self._rid("flood:advert"),
                          "name": f"{RULE_PREFIX}flood-max-advert (floodguard, {a}+ hops)", "enabled": True,
                          "if": {"all": [flood, {"field": "payload_type", "op": "equals", "value": PAYLOAD_TYPE_ADVERT},
                                         {"field": "hop_count", "op": "gte", "value": a}]},
                          "then": {"action": a_act}})
        return rules

    def _build_gated(self) -> list[dict]:
        """Blocks that let known people through: first one 'allow' rule for names on SpamGuard's known
        list (an openHop object), then the blocks themselves. openHop stops at the first rule that matches,
        so a known name never reaches the blocks below it. One rule each, whatever the number of channels:
        they apply to every channel openHop can read (SpamGuard gives openHop its channel keys)."""
        gated = sorted(((k, b) for k, b in self.blocks.items() if self.gated(b)), key=lambda kv: kv[1]["id"])
        if not gated:
            return []
        readable = [{"field": "payload_type", "op": "equals", "value": PAYLOAD_TYPE_GRP_TXT},
                    {"field": "channel_decryptable", "op": "equals", "value": True}]
        rules: list[dict] = []
        junk = [(k, b) for k, b in gated if b.get("source") == "junk"]
        if junk:
            # Long-standing known names first, then the junk-text rules, then everyone else SpamGuard knows.
            rules.append({"id": self._rid("known:settled"), "name": f"{RULE_PREFIX}known-settled", "enabled": True,
                          "if": {"all": readable + [{"field": "channel_sender", "op": "in",
                                                     "value": "@spamguard.settled_senders"}]},
                          "then": {"action": "allow"}})
            for key, b in junk:
                ids = b.setdefault("ids", {})
                for w in b["value"]:
                    rk = f"*|{w}"
                    if rk not in ids:
                        ids[rk] = self._new_id()
                    rules.append({"id": ids[rk], "name": f"{RULE_PREFIX}{key}:{w}" + self._rule_label(b), "enabled": True,
                                  "if": {"all": readable + self._channel_cond(b)
                                         + [{"field": "channel_message_body", "op": "contains", "value": w}]},
                                  "then": {"action": self.rule_action(b)}})
        rules.extend(self._trusted_on_rules())
        rules.append(self._known_rule())
        for key, b in gated:
            ids = b.setdefault("ids", {})
            only = self._channel_cond(b)
            if b["kind"] == "links":
                conds = [] if b.get("source") == "junk" else \
                    [(w, [{"field": "channel_message_body", "op": "contains", "value": w}]) for w in b["value"]]
                conds += [(f"name{w}", [{"field": "channel_sender", "op": "contains", "value": w}]) for w in b.get("names") or ()]
            elif b["kind"] == "hop":
                forms, nw, sh = self._hop_forms(b["value"])
                self._route_count(nw, sh, bool(forms))
                if not forms:
                    continue
                first = min(forms)
                if self.hop_mode(b) == "starts_known":
                    conds = [("" if z == first else f"{z}b", self._starts_cond([forms[z]])) for z in sorted(forms)]
                else:
                    conds = [("" if z == first else f"{z}b", [{"field": "path_hashes", "op": "contains", "value": forms[z]}])
                             for z in sorted(forms)]
            elif b["kind"] in ("route", "stem"):
                # A route block is the start of a route, in order. A stem is a stretch after any first repeater:
                # openHop can check that a route passes through those repeaters but not where, so the rule asks
                # for all of them. SpamGuard's own records use the same tests, so they say what the repeater did.
                per = [self._hop_forms(h) for h in b["value"]]
                sizes = [z for z in self._sizes_now if all(z in f for f, _, _ in per)]
                self._route_count(any(nw for _, nw, _ in per), any(sh for _, _, sh in per), bool(sizes))
                if not sizes:
                    continue
                bound = [{"field": "hop_count", "op": "lte", "value": int(b["max_hops"])}] if b["kind"] == "stem" and b.get("max_hops") else []
                if b["kind"] == "route":   # the start of the route, in order
                    conds = [("" if z == sizes[0] else f"{z}b", self._starts_cond([f[z] for f, _, _ in per])) for z in sizes]
                else:
                    conds = [("" if z == sizes[0] else f"{z}b", [{"field": "path_hashes", "op": "contains", "value": f[z]} for f, _, _ in per] + bound)
                             for z in sizes]
            elif b["kind"] in ("text", "words"):
                chc = self._channel_hash_cond(b)
                if chc is None:
                    continue
                words = b["value"] if b["kind"] == "words" else [b["value"]]
                covered = getattr(self, "_cover", None) or ()
                conds = [] if (key, 0) in covered and b["kind"] == "text" else [("", [chc]
                          + [{"field": "channel_message_body", "op": "contains", "value": w} for w in words])]
                if b["kind"] == "text":
                    conds += [(f"alt{i}", [chc, {"field": "channel_message_body", "op": "contains", "value": a}])
                              for i, a in enumerate(self.block_texts(b)[1:]) if (key, i + 1) not in covered]
            else:  # lockdown
                conds = [("", [])]
            for sub, extra in conds:
                rk = f"*|{sub}"
                if rk not in ids:
                    ids[rk] = self._new_id()
                rules.append({"id": ids[rk], "name": f"{RULE_PREFIX}{key}" + (f":{sub}" if sub else "") + self._rule_label(b),
                              "enabled": True, "if": {"all": readable + only + extra},
                              "then": {"action": self.rule_action(b)}})
        return rules

    RULE_ORIGIN = {"manual": "yours", "dedupe": "duplicate", "repeat": "repeating", "slowrepeat": "repeating all day", "sense": "reads like marked spam", "replay": "replayed", "campaign": "campaign",
                   "rotation": "changing identity", "hop": "auto", "type-auto": "auto", "source-auto": "congestion", "pubbot": "bot on Public", "botmark": "you marked a bot", "machine": "machine messages",
                   "auto-lockdown": "auto lockdown", "lockdown": "yours",
                   "budget": "too many", "linkhost": "link campaign", "imposter": "copied name?", "junk": "symbol junk", "spoof": "copied name"}

    @staticmethod
    def _named_channels(objs: dict) -> dict[str, str]:
        """Channels openHop's policy settings already name, with their keys (objects.channels, as a
        name -> key map or a list of {name, secret}). Offered on the page so you can pick the ones
        SpamGuard should read without looking keys up again. Keys never leave this machine's page."""
        out: dict[str, str] = {}
        ch = objs.get("channels") if isinstance(objs, dict) else None
        items = ch.items() if isinstance(ch, dict) else ((None, x) for x in ch) if isinstance(ch, (list, tuple)) else ()
        for name, v in items:
            if isinstance(v, dict):
                name = v.get("name") or name
                v = v.get("secret") or v.get("key") or v.get("psk") or v.get("channel_secret")
            if isinstance(name, str) and name.strip() and isinstance(v, str) \
                    and re.fullmatch(r"[0-9a-f]{32}|[0-9a-f]{64}", v.strip().lower()):
                out[name.strip()[:40]] = v.strip().lower()
        return out

    def rule_numbers(self, b: dict) -> list:
        """The openHop rule ids for a block. openHop's packet feed says "Policy blocked packet (rule N)"."""
        ids = list((b.get("ids") or {}).values()) if self.gated(b) else \
            [b.get("id")] + list((b.get("paths") or {}).values()) + list((b.get("size_ids") or {}).values())
        return sorted({i for i in ids if isinstance(i, int)})

    def _rule_label(self, b: dict) -> str:
        """A readable tail for the rule name, so openHop's packet list says what stopped a packet and
        whether it was a block you added or one SpamGuard made. Rule ids don't change with it."""
        origin = self.RULE_ORIGIN.get(b.get("source"), "auto")
        kind = b.get("kind")
        v = b.get("value")
        if kind == "text":
            what = 'text "' + re.sub(r"\s+", " ", str(v))[:24] + '"'
        elif kind == "repeat":
            what = "repeats by " + str(b.get("who") or "")[:20]
        elif kind == "hop":
            what = "via " + str(v)
        elif kind == "route":
            what = "route " + ">".join(v)
        elif kind == "stem":
            what = "route after the first repeater " + ">".join(v)
        elif kind == "ptype":
            what = f"{TYPE_SURGE.get(v['ptype'], 'packets')} via {v['hop']}"
        elif kind == "words":
            what = "words " + "+".join(str(w) for w in v)[:24]
        elif kind == "burst":
            what = "everything from " + (str(v)[:20] or "no name")
        elif kind == "imposter":
            what = f"{str(b.get('who') or '')[:20]} via {v}"
        elif kind == "links" and b.get("source") == "linkhost":
            what = "links to " + str(v[0]).rstrip("/")[:24]
        elif kind == "links" and b.get("source") == "junk":
            what = "symbol junk"
        else:
            what = str(kind or "")
        where = f" on {b['only_channel']}" if b.get("only_channel") else ""
        return f" ({origin}) {what}{where}".rstrip()

    CHANNEL_KINDS = ("text", "words", "burst", "imposter", "repeat")

    def _block_channels(self, b: dict) -> list[str]:
        """The channels a channel-message block covers: its own channel (Public when none was recorded),
        or every channel SpamGuard reads when you chose all of them."""
        ch = b.get("channel") or "Public"
        if ch == ALL_CHANNELS or (self.cfg.get("cross_channel_blocks") and b.get("source") not in ("manual", "dedupe")):
            out = sorted(self.cfg["channels"])   # every channel: you chose it, or you let automatic blocks follow spam across channels
        else:
            out = [ch] if ch in self.cfg["channels"] or ch == "Public" else []
        if b.get("source") in BOT_TRIP_SOURCES:
            out = [c for c in out if c not in self.botsafe_channels]
        return out

    def _channel_hash_cond(self, b: dict) -> dict | None:
        """The openHop condition for a block's channels, or None when none of them is read any more."""
        secrets = list(dict.fromkeys(self.cfg["channels"].get(c, PUBLIC_CHANNEL_KEY) for c in self._block_channels(b)))
        if not secrets:
            return None
        if len(secrets) == 1:
            return {"field": "channel_hash", "op": "equals", "value": secrets[0]}
        return {"field": "channel_hash", "op": "in", "value": secrets}

    def _on_block_channel(self, b: dict, e: "Event") -> bool:
        return e.channel in self._block_channels(b)

    def _channel_cond(self, b: dict) -> list[dict]:
        """A block you limited to one channel only applies there."""
        ch = b.get("only_channel")
        secret = self.cfg["channels"].get(ch) if ch else None
        return [{"field": "channel_hash", "op": "equals", "value": secret}] if secret else []

    def _build_main(self, limit: int | None = None) -> list[dict]:
        rank = {"manual": 0, "hop": 1, "campaign": 2, "dedupe": 3}
        order = sorted(((k, b) for k, b in self.blocks.items() if b["kind"] != "suffix" and not self.gated(b)),
                       key=lambda kv: (rank.get(kv[1].get("source"), 2), -kv[1]["created"]))
        rules: list[dict] = []
        limit = self.rule_ceiling() if limit is None else max(0, min(limit, 500))
        for key, b in order:
            if len(rules) >= limit:
                break
            if b["kind"] == "hop" and self.hop_mode(b) == "exact_paths":
                for ps, pid in sorted((b.get("paths") or {}).items(), key=lambda kv: kv[1]):
                    per = [self._hop_forms(h) for h in ps.split(">")]
                    sizes = [z for z in self._sizes_now if all(z in f for f, _, _ in per)]
                    self._route_count(any(nw for _, nw, _ in per), any(sh for _, _, sh in per), bool(sizes))
                    for size in sizes:
                        first = size == sizes[0]
                        tag = "" if first else f"@{size}"
                        rules.append({"id": pid if first else self._size_id(b, f"{ps}{tag}"),
                                      "name": f"{RULE_PREFIX}{key}:{ps}{tag}" + self._rule_label(b), "enabled": True,
                                      "if": {"all": [
                                          {"field": "payload_type", "op": "equals", "value": PAYLOAD_TYPE_GRP_TXT},
                                          {"field": "path_hashes", "op": "equals", "value": [f[size] for f, _, _ in per]}]
                                          + self._channel_cond(b)},
                                      "then": {"action": self.rule_action(b)}})
                continue
            if b["kind"] == "ptype":
                forms, nw, sh = self._hop_forms(b["value"]["hop"])
                self._route_count(nw, sh, bool(forms))
                first = min(forms) if forms else None
                for size in sorted(forms):
                    tag = "" if size == first else f"@{size}"
                    rules.append({"id": b["id"] if size == first else self._size_id(b, str(size)),
                                  "name": f"{RULE_PREFIX}{key}{tag}" + self._rule_label(b), "enabled": True,
                                  "if": {"all": [
                                      {"field": "payload_type", "op": "equals", "value": b["value"]["ptype"]},
                                      {"field": "route_type", "op": "in", "value": [ROUTE_TRANSPORT_FLOOD, ROUTE_FLOOD]},
                                      {"field": "path_hashes", "op": "contains", "value": forms[size]}]},
                                  "then": {"action": self.rule_action(b)}})
                continue
            if b["kind"] == "hop":
                forms, nw, sh = self._hop_forms(b["value"])
                self._route_count(nw, sh, bool(forms))
                first = min(forms) if forms else None
                for size in sorted(forms):
                    tag = "" if size == first else f"@{size}"
                    rules.append({"id": b["id"] if size == first else self._size_id(b, str(size)),
                                  "name": f"{RULE_PREFIX}{key}{tag}" + self._rule_label(b), "enabled": True,
                                  "if": {"all": [
                                      {"field": "payload_type", "op": "equals", "value": PAYLOAD_TYPE_GRP_TXT},
                                      {"field": "path_hashes", "op": "contains", "value": forms[size]}]
                                      + self._channel_cond(b)},
                                  "then": {"action": self.rule_action(b)}})
                continue
            if b["kind"] in ("burst", "imposter"):
                chc = self._channel_hash_cond(b)
                if chc is None:
                    continue
                base = [{"field": "payload_type", "op": "equals", "value": PAYLOAD_TYPE_GRP_TXT}, chc] \
                    + sender_conds(b["value"] if b["kind"] == "burst" else b.get("who"))
                if b["kind"] == "burst":
                    rules.append({"id": b["id"], "name": f"{RULE_PREFIX}{key}" + self._rule_label(b), "enabled": True,
                                  "if": {"all": base}, "then": {"action": self.rule_action(b)}})
                    continue
                forms, nw, sh = self._hop_forms(b["value"])
                self._route_count(nw, sh, bool(forms))
                first = min(forms) if forms else None
                for size in sorted(forms):
                    tag = "" if size == first else f"@{size}"
                    rules.append({"id": b["id"] if size == first else self._size_id(b, str(size)),
                                  "name": f"{RULE_PREFIX}{key}{tag}" + self._rule_label(b), "enabled": True,
                                  "if": {"all": base + [{"field": "path_hashes", "op": "contains", "value": forms[size]}]},
                                  "then": {"action": self.rule_action(b)}})
                continue
            chc = self._channel_hash_cond(b) if b["kind"] in ("words", "text", "repeat") else None
            if b["kind"] in ("words", "text", "repeat") and chc is None:
                continue
            if b["kind"] == "words":
                cond = {"all": [
                    {"field": "payload_type", "op": "equals", "value": PAYLOAD_TYPE_GRP_TXT}, chc]
                    + [{"field": "channel_message_body", "op": "contains", "value": w} for w in b["value"]]}
            else:
                cond = {"all": [
                    {"field": "payload_type", "op": "equals", "value": PAYLOAD_TYPE_GRP_TXT}, chc,
                    {"field": "channel_message_body", "op": "contains", "value": b["value"]}]}
            if b["kind"] in ("text", "words") and b.get("sender"):
                cond["all"] += sender_conds(b["sender"], negate=True)
            if b["kind"] == "repeat":
                cond["all"] += sender_conds(b.get("who"))
            covered = getattr(self, "_cover", None) or ()
            if (key, 0) not in covered:
                rules.append({"id": b["id"], "name": f"{RULE_PREFIX}{key}" + self._rule_label(b), "enabled": True,
                              "if": cond, "then": {"action": self.rule_action(b)}})
            if b["kind"] in ("text", "repeat"):
                # The other pieces of the same message: any one of them holds it.
                for i, a in enumerate(self.block_texts(b)[1:]):
                    if (key, i + 1) in covered:
                        continue
                    alt = {"all": [x if x.get("field") != "channel_message_body" else
                                   {"field": "channel_message_body", "op": "contains", "value": a} for x in cond["all"]]}
                    rules.append({"id": self._size_id(b, f"alt{i}"), "name": f"{RULE_PREFIX}{key}:alt{i}" + self._rule_label(b),
                                  "enabled": True, "if": alt, "then": {"action": self.rule_action(b)}})
        if len(rules) >= limit and not self.stats.get("rule_limit_warned"):
            self.stats["rule_limit_warned"] = 1
            self.note(f"Rule limit ({limit}) reached - oldest duplicate rules were left out")
        return rules[:limit]

    # ---- which SpamGuard is in charge of this repeater ----
    @property
    def instance_id(self) -> str:
        """A random id for this copy of SpamGuard, kept next to its state file (never in it, so a copy
        that imports another's state still has its own id)."""
        if getattr(self, "_instance_id", None):
            return self._instance_id
        path = os.path.splitext((getattr(self, "cfg", None) or {}).get("state_file") or self.file_cfg.get("state_file")
                                or DEFAULT_CONFIG["state_file"])[0] + ".instance.json"
        iid = None
        try:
            with open(path) as f:
                iid = str(json.load(f).get("id") or "") or None
        except (OSError, ValueError):
            pass
        if not iid:
            iid = os.urandom(6).hex()
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w") as f:
                    json.dump({"id": iid}, f)
            except OSError:
                pass
        self._instance_id = iid
        return iid

    def owner_marker(self, state: str = "active", to: Optional[str] = None) -> dict:
        m = {"id": self.instance_id, "kind": install_kind(), "host": socket.gethostname()[:40],
             "version": VERSION, "state": state, "ts": round(time.time())}
        if to:
            m["to"] = to
        return m

    def describe_owner(self, o: dict) -> str:
        what = KIND_NAMES.get(str(o.get("kind")), "another copy")
        host = str(o.get("host") or "")
        return f"{what}{' on ' + host if host else ''}"

    @staticmethod
    def is_our_rule(r: dict) -> bool:
        """SpamGuard's own rules: its name prefix and one of its rule numbers. A rule of yours that merely has a
        similar name is left alone."""
        rid = r.get("id")
        if isinstance(rid, str) and rid.isdigit():
            rid = int(rid)   # however openHop hands the number back
        return (str(r.get("name", "")).startswith(RULE_PREFIX) and isinstance(rid, int) and not isinstance(rid, bool)
                and rid >= RULE_ID_BASE)

    @staticmethod
    def _lease_ts(owner: Optional[dict]) -> float:
        """When the other SpamGuard last checked in. A time that can't be read, or is in the future, counts as
        long ago, so a damaged marker can never lock this SpamGuard out."""
        ts = _num((owner or {}).get("ts"), 0.0)
        return ts if 0 < ts <= time.time() + 300 else 0.0

    def _lease_blocks_me(self, owner: Optional[dict]) -> bool:
        """True while another copy of SpamGuard holds this repeater."""
        if not isinstance(owner, dict) or not owner.get("id") or owner.get("id") == self.instance_id:
            return False
        if time.time() - self._lease_ts(owner) >= LEASE_SECONDS:
            return False  # it stopped refreshing: it has gone
        if owner.get("state") == "released":
            return bool(owner.get("to")) and owner.get("to") != self.instance_id
        return True

    @property
    def sync_pending(self) -> bool:
        return self.__dict__.get("_sync_pending", False)

    @sync_pending.setter
    def sync_pending(self, v) -> None:
        # Every request for new rules is counted, so one made while the rules are being written isn't lost.
        if v:
            self.__dict__["_sync_seq"] = self.__dict__.get("_sync_seq", 0) + 1
        self.__dict__["_sync_pending"] = bool(v)

    LIGHT_OPS = frozenset({"label", "not_spam", "preview_now", "dismiss_route", "dismiss_signer", "dismiss_type",
                           "clear_history", "hide_source"})
    SYNC_BATCH_SECONDS = 120   # changes that only loosen or tidy the rules wait this long to go together

    def request_sync(self) -> None:
        """After a change on the page: save and write the rules as soon as possible. With the main loop running
        that is done there, a moment later, so the page answers straight away instead of waiting for the state
        file to be written and openHop to take the new rules (several seconds on a small Pi)."""
        self._important = True
        self.sync_pending = True
        self._force_sync = True
        if getattr(self, "_loop_alive", False):
            self.wake.set()
        else:
            self._save_state(force=True)
            self.sync_policy(force=True)

    def sync_policy(self, force: bool = False) -> bool:
        """Read openHop's rules, work out SpamGuard's, write them if they differ. The lock is held only while
        working them out, never while waiting for openHop, so the page and the detection don't queue behind it."""
        if getattr(self, "retired", False):
            return False
        t0 = time.monotonic()
        res = self._api("GET", "/api/policy")
        with self.lock:
            seq = self.__dict__.get("_sync_seq", 0)
            plan = self._sync_plan(res, force)
        if not plan:
            return False
        pe, n_ours, n_user = plan
        self._api("POST", "/api/policy", {"policy_engine": pe})
        with self.lock:
            self.rules_expected = self.rules_seen = n_ours
            self.last_sync = self.rules_confirmed = time.time()   # openHop accepted the write
            self.sync_ms = round((time.monotonic() - t0) * 1000)   # for Health: how long a rule write takes
            if self.__dict__.get("_sync_seq", 0) == seq:
                self.sync_pending = False
        log.info("Policy synced: %d SpamGuard rule(s), %d of your own rule(s), mode=%s%s",
                 n_ours, n_user, self.cfg["mode"], " (PAUSED)" if self.cfg.get("paused") else "")
        return True

    def _sync_plan(self, res, force: bool):
        """The policy to write, with how many of the rules are SpamGuard's and yours, or None if nothing to write."""
        data = res.get("data", res)
        pe = dict(data.get("policy_engine") or {})
        objs0 = pe.get("objects") if isinstance(pe.get("objects"), dict) else {}
        self.openhop_channels = self._named_channels(objs0)
        owner = objs0.get(OWNER_KEY) if isinstance(objs0.get(OWNER_KEY), dict) else None
        if self._lease_blocks_me(owner):
            if not getattr(self, "standby", None):
                self.note(f"Another SpamGuard ({self.describe_owner(owner)}) is already looking after this repeater, "
                          "so this one is waiting and won't change openHop's rules")
            self.standby = dict(owner)
            self.sync_pending = False
            self.last_sync = time.time()
            return False
        if getattr(self, "standby", None) or (owner and owner.get("id") != self.instance_id):
            prev = getattr(self, "standby", None) or owner
            self.note(f"Took over this repeater from {self.describe_owner(prev)}")
        self.standby = None
        now = time.time()
        refresh_owner = (not owner or owner.get("id") != self.instance_id or owner.get("state") != "active"
                         or now - self._lease_ts(owner) > LEASE_REFRESH)
        existing = [r for r in (pe.get("rules") or []) if isinstance(r, dict)]
        user_rules = [r for r in existing if not self.is_our_rule(r)]
        ours_now = [r for r in existing if self.is_our_rule(r)]
        self.rules_seen = len(ours_now)
        self.rules_checked = time.time()
        main, tail = self.build_rule_sets()
        ours_new = main + tail
        # Outside Protect SpamGuard's rules only record (log_only), and openHop stops at the first rule that
        # matches, so they go after yours there: a drop of yours must still win while SpamGuard is only watching.
        after = bool(self.cfg.get("rules_after_yours")) or self.cfg["mode"] != "protect" or bool(self.cfg.get("paused"))
        self.rule_summary = {"after_yours": after, "yours": len(user_rules),
                             "rules": [[r.get("id"), r.get("name"), (r.get("then") or {}).get("action"), plain_rule(r)] for r in ours_new]}
        # openHop's rule engine: SpamGuard switches it on the first time it needs it. If it is later found off,
        # you switched it off, so it stays off and Health says so (with a button to switch it back on).
        engine_off = bool(ours_new) and not pe.get("enabled")
        self.engine_off = engine_off and self.engine_on_seen
        needs_enable = engine_off and not self.engine_on_seen
        # The known-people list lives in openHop as an object (@spamguard.known_senders).
        objects = dict(pe.get("objects") or {}) if isinstance(pe.get("objects"), dict) else {}
        obj_now = objects.get("spamguard")
        obj_new = {"known_senders": self.known_list()} if any(
            r.get("then", {}).get("action") == "allow" and "known-people" in str(r.get("name")) for r in tail) else None
        if obj_new is not None and any(str(r.get("name", "")).endswith("known-settled") for r in tail):
            obj_new["settled_senders"] = self.settled_list()
        if obj_new is None:
            objects.pop("spamguard", None)
        else:
            objects["spamguard"] = obj_new
        # The channel keys SpamGuard reads, as one openHop object group, so openHop can read those channels and
        # SpamGuard's rules need not be repeated for every channel (a few hundred channels used to mean a few
        # hundred copies of some rules).
        groups = dict(objects.get("channel_hash_groups") or {}) if isinstance(objects.get("channel_hash_groups"), dict) else {}
        keys_now = groups.get("spamguard")
        keys_new = sorted(set(self.cfg["channels"].values())) if ours_new else None
        if keys_new:
            groups["spamguard"] = keys_new
        else:
            groups.pop("spamguard", None)
        if groups:
            objects["channel_hash_groups"] = groups
        else:
            objects.pop("channel_hash_groups", None)
        objects[OWNER_KEY] = self.owner_marker() if refresh_owner else owner
        pe["objects"] = objects
        # Where SpamGuard's rules sit: normally before your own (so a broad 'allow' of yours can't let spam
        # past), or after them if you asked for that (Advanced, Timing).
        want = (user_rules + main + tail) if after else (main + user_rules + tail)
        same_order = [r.get("id") for r in existing] == [r.get("id") for r in want]
        if not force and not needs_enable and obj_now == obj_new and keys_now == keys_new and not refresh_owner \
                and same_order and json.dumps(ours_now, sort_keys=True) == json.dumps(ours_new, sort_keys=True):
            self.sync_pending = False
            self.rules_confirmed = now   # read back from openHop and exactly what SpamGuard wants there
            return False
        if not force and self.rules_expected is not None and len(ours_now) != self.rules_expected:
            self.self_heals += 1
            self.note(f"openHop had {len(ours_now)} SpamGuard rules instead of {self.rules_expected} - put them back")
        pe["rules"] = want
        if needs_enable:
            pe["enabled"] = True
            self.note("Switched on openHop's rule engine, which SpamGuard's blocks need")
        if ours_new:
            if pe.get("enabled"):
                self.engine_on_seen = True
            pe.setdefault("default_action", "allow")
        return pe, len(ours_new), len(user_rules)

    # ---- loop ----
    def _note_newest(self, packets):
        """Track the newest packet openHop lists (any kind): how late it is, and when it last moved. A packet
        stamped well in the future is ignored for this, and if openHop's clock steps back the reading point
        follows, so SpamGuard never stops reading new packets because of one odd timestamp."""
        stamps = [_num(p.get("timestamp")) for p in packets or [] if isinstance(p, dict)]
        if stamps:   # how far ahead openHop's clock runs (another machine may be a little fast)
            ahead = self.__dict__.setdefault("_oh_ahead", collections.deque(maxlen=21))
            ahead.append(max(stamps) - time.time())
        limit = self._cursor_limit()
        if self.last_packet_ts is not None and self.last_packet_ts > limit:
            self.last_packet_ts = time.time() - 30
        newest = max((ts for ts in stamps if ts <= limit), default=0) or None
        if newest and (self.last_packet_ts is None or newest > self.last_packet_ts):
            if self.last_packet_ts is not None:  # a packet we haven't seen before: how old is it already?
                self.lag_samples.append((time.time(), max(0.0, time.time() - newest)))
            self.last_packet_ts = newest
            self.heard_at = time.time()
        elif self.heard_at is None:
            self.heard_at = time.time()

    def _cursor_limit(self) -> float:
        """The latest packet time SpamGuard will read from: now, plus how far ahead openHop's clock usually runs
        (the middle of recent readings, so one odd timestamp can't move it), plus a minute."""
        a = sorted(self.__dict__.get("_oh_ahead") or ())
        lead = a[len(a) // 2] if len(a) >= 5 else 0.0   # a few readings first, so one odd one can't decide it
        return time.time() + max(0.0, lead) + self.CURSOR_AHEAD

    CURSOR_AHEAD = 60
    HISTORY_MAX = 20000   # names remembered from the last day (a flood of made-up names can't grow it further)

    def fetch_packets(self) -> list:
        """Ask openHop only for packets newer than the newest one already seen (usually a handful),
        instead of its 500 most recent every few seconds. The query is ordered and bounded by time
        only, so openHop's database answers it straight from its timestamp index. (Filtering by
        packet type in the query makes SQLite walk every channel message ever stored.) Channel
        messages are picked out here. Older openHop versions fall back to the recent packet list."""
        limit = int(self.cfg["fetch_limit"])
        if self.use_filtered is not False:
            if self.last_packet_ts is not None and self.last_packet_ts > self._cursor_limit():
                self.last_packet_ts = time.time() - 30   # openHop's clock stepped back: read from now
            if self.last_packet_ts is None:
                since = time.time() - self.cfg["long_window_seconds"]
            else:
                since = self.last_packet_ts - 30  # rows are saved in arrival order; small overlap for safety
            try:
                res = self._api("GET", f"/api/filtered_packets?start_timestamp={since:.3f}&limit={limit}")
                packets = res.get("data", []) if isinstance(res, dict) else res
                if self.use_filtered is None:
                    log.info("Reading only new packets from openHop")
                self.use_filtered = True
                packets = packets or []
                self._note_newest(packets)
                return packets
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise
                log.info("This openHop has no filtered packet list; reading recent packets instead")
                self.use_filtered = False
        res = self._api("GET", f"/api/recent_packets?limit={limit}")
        packets = res.get("data", []) if isinstance(res, dict) else res
        self._note_newest(packets)
        return packets or []

    def backfill_adverts(self):
        """Once after starting, read the last week of adverts from openHop so the map can place spam
        straight away instead of waiting for adverts to arrive. Asking openHop for a whole week of one
        packet type takes it over 30 seconds on a Pi, so this runs in the background, 12 hours at a
        time, newest first. If a slice fails, the whole read is tried again an hour later."""
        if self._adv_backfill and (self._adv_backfill > 1 or time.time() + self._adv_backfill < 3600):
            return
        if getattr(self, "_adv_backfill_busy", False):
            return
        self._adv_backfill_busy = True

        def work():
            ok, total, end = True, 0, time.time()
            try:
                for _ in range(14):
                    start = end - 43200
                    rows = None
                    for _attempt in range(2):
                        try:
                            res = self._api("GET", f"/api/filtered_packets?type={PAYLOAD_TYPE_ADVERT}"
                                                   f"&start_timestamp={start:.0f}&end_timestamp={end:.0f}&limit=5000",
                                            timeout=60)
                            rows = res.get("data", []) if isinstance(res, dict) else (res or [])
                            break
                        except Exception as e:
                            log.debug("advert backfill slice failed: %s", e)
                            time.sleep(5)
                    if rows is None:
                        ok = False
                    else:
                        with self.lock:
                            for p in rows:
                                if int(p.get("type", -1)) == PAYLOAD_TYPE_ADVERT:
                                    self.learn_advert(p)
                        total += len(rows)
                    end = start
                    time.sleep(1)
                log.info("Read %d recent adverts from openHop to learn route codes", total)
            finally:
                self._adv_backfill = 2.0 if ok else -time.time()
                self._adv_backfill_busy = False

        threading.Thread(target=work, daemon=True).start()

    def poll_once(self):
        for task in (self.refresh_openhop_info, self.refresh_oh_mode, self.chan_rotate, self.route_check_step, self.refresh_neighbours, self.refresh_own_identities, self.refresh_public_map,
                     self.refresh_level_preview, self.backfill_adverts, self.fetch_noise):
            fails = self.__dict__.setdefault("task_fails", {})
            try:
                task()
                fails.pop(task.__name__, None)
            except Exception as e:
                f = fails.setdefault(task.__name__, {"since": time.time(), "n": 0})
                f["n"] += 1
                f["error"] = str(e)[:160]
                (log.warning if f["n"] in (5, 100) else log.debug)("%s failed: %s", task.__name__, e)
        if getattr(self, "retired", False):
            return
        if getattr(self, "standby", None):
            # Another SpamGuard is in charge: read nothing, change nothing, just check often whether
            # it has handed over or stopped.
            if time.time() - self.last_verify > 15:
                self.last_verify = time.time()
                self.sync_policy()
            self.write_runtime()
            return
        packets = self.fetch_packets()
        with self.lock:
            self.ingest(packets)
            try:
                if self.decide():
                    self.sync_pending = True
            except Exception as e:
                self._stage_failed("Spam detection", e)
                if self._expire_blocks(time.time()):
                    self.sync_pending = True
                self._save_state(force=self._important and time.time() - self._last_save >= self.SAVE_URGENT_GAP)
            try:
                if self.fg_decide():
                    self.sync_pending = True
            except Exception as e:
                self._stage_failed("FloodGuard", e)
            sig = self.route_sig()
            if sig != self._route_sig:
                # hop sizes in use or shared hop bytes changed: rebuild (only written if the rules differ)
                self._route_sig = sig
                self.sync_pending = True
            try:
                self.jam_decide()
            except Exception as e:
                self._stage_failed("Interference watch", e)
        self.last_poll_ok = time.time()
        self.last_error = None
        due = self.last_sync is None or time.time() - self.last_sync >= self.cfg["min_sync_seconds"]
        forced = bool(self.__dict__.get("_force_sync"))
        # Only a new hold or a tighter flood limit is written at once. Holds ending, people becoming known and the
        # like wait and go together, so a small Pi isn't rewriting openHop's rule file every minute.
        if due and not forced and not getattr(self, "_urgent_sync", False) and self.last_sync is not None \
                and time.time() - self.last_sync < self.SYNC_BATCH_SECONDS:
            due = False
        if (self.sync_pending and (due or forced)) or self.last_sync is None:
            self._force_sync = False
            self._urgent_sync = False
            self.sync_policy(force=forced or self.last_sync is None)
        elif time.time() - self.last_verify > 60:
            # Once a minute make sure openHop still has exactly our rules (e.g. after an openHop
            # restart, a restore, or someone editing policies) and put them back if not.
            self.sync_policy()
        if self._important and (forced or time.time() - self._last_save >= self.SAVE_URGENT_GAP):
            with self.lock:
                self._save_state(force=True)   # a change made on the page at once; the loop's own at most every 30 s
        if time.time() - self.last_verify > 60:
            self.last_verify = time.time()
        self.write_runtime()

    AUTO_MIN_SECONDS = 24 * 3600      # watch at least a day
    AUTO_QUIET_SECONDS = 72 * 3600    # a quiet repeater switches after three days anyway (nothing to lose)
    AUTO_MIN_SPAM = 10                # or as soon as it has seen this much spam it would have stopped
    AUTO_MAX_HELD = 3                 # too many genuine-looking messages held: leave it to you

    def auto_protect_status(self) -> Optional[dict]:
        """Whether SpamGuard will switch itself from Monitor to Protect, when, and what it's waiting for."""
        c = self.cfg
        if c.get("mode") != "monitor" or not c.get("auto_protect", True):
            return None
        now = time.time()
        since = self.monitor_since or self.started
        spam = sum(1 for t in self.catches if t >= since)
        held = sum(1 for h in self.held if h.get("ts", 0) >= since)
        marked = sum(1 for t in self.genuine_marks if t >= since)
        due = since + (self.AUTO_MIN_SECONDS if spam >= self.AUTO_MIN_SPAM else self.AUTO_QUIET_SECONDS)
        waiting = None
        if c.get("paused"):
            waiting = "paused"
        elif marked:
            waiting = "you marked a message it would have blocked as genuine, so it's leaving the switch to you"
        elif held > self.AUTO_MAX_HELD:
            waiting = f"{held} genuine-looking messages were held; check Possibly genuine first"
        return {"since": since, "due": max(due, now) if not waiting else None, "spam": spam, "held": held,
                "waiting": waiting}

    def _maybe_auto_protect(self):
        if time.time() - getattr(self, "_auto_checked", 0) < 300:
            return
        self._auto_checked = time.time()
        s = self.auto_protect_status()
        if not s or s["waiting"] or time.time() < s["due"]:
            return
        with self.lock:
            hours = round((time.time() - s["since"]) / 3600)
            self.settings["mode"] = "protect"
            prev = _set_hist_who("Switched by itself after watching")
            try:
                self.rebuild_cfg()
            finally:
                _set_hist_who(prev)
            self.note(f"Switched to Protect after {hours} hours of watching: it would have stopped "
                      f"{s['spam']} spam message{'' if s['spam'] == 1 else 's'}, none marked genuine.")
            self.snapshot_settings("switched to Protect by itself")
            self._save_state(force=True)
            self.sync_policy(force=True)

    AUTO_LEVEL_UP = 10            # most points it tightens in one step
    AUTO_LEVEL_DOWN = 5           # most points it loosens in one step
    AUTO_LEVEL_UP_GAP = 1800      # at least this long between tightening steps
    AUTO_LEVEL_DOWN_GAP = 86400   # and a day between loosening steps
    AUTO_LEVEL_LOOSEN_AFTER = 3 * 86400   # the suggestion must stay lower this long before it loosens

    def auto_level_status(self) -> dict:
        """What Auto level is doing, for the page."""
        c = self.cfg
        al = getattr(self, "_auto_level", {}) or {}
        return {"on": bool(c.get("level_auto")), "max": int(c.get("level_auto_max", 80)),
                "last": al.get("last") or None, "waiting": al.get("waiting"),
                # what the latest check would do against what the level is now, for "would have done versus did"
                "seen": al.get("seen") if isinstance(al.get("seen"), dict) else None}

    def _maybe_auto_level(self, now: Optional[float] = None):
        """Runs Auto level, and writes down what it would have done against what it did whenever that changes, so
        a quiet Auto can be checked later: the level, the suggestion, the target after the ceiling, whether it
        moved, and the reason it held still. A record only, it changes nothing."""
        before = getattr(self, "_auto_level_checked", 0)
        lvl = int(self.cfg.get("level", 50))
        self._auto_level_step(now)
        if getattr(self, "_auto_level_checked", 0) == before:
            return
        al = self.__dict__.setdefault("_auto_level", {})
        seen = al.get("seen") if isinstance(al.get("seen"), dict) else None
        if not seen:
            return
        did = int(self.cfg.get("level", 50)) != lvl
        sig = (seen.get("target"), al.get("waiting"))
        if not did and sig == al.get("_sig"):
            return   # a move is always written; holding still only when the target or the reason changes
        al["_sig"] = sig
        self.ev({"type": "auto_level", "level": lvl, "suggested": seen.get("suggested"), "target": seen.get("target"),
                 "early": bool(seen.get("early")), "moved_to": int(self.cfg.get("level", 50)) if did else None,
                 "held_because": None if did else al.get("waiting")})

    def _auto_level_step(self, now: Optional[float] = None):
        """Follow the level suggestion in small steps, if switched on. Tighten quickly, loosen slowly, never past
        the ceiling, hold still after a message was marked fine, and step back once if a tightening was followed
        by a message marked fine. Looks only at counts and your own marks."""
        c = self.cfg
        if not c.get("level_auto") or c.get("paused"):
            return
        now = now or time.time()
        if now - getattr(self, "_auto_level_checked", 0) < 600:
            return
        self._auto_level_checked = now
        al = self.__dict__.setdefault("_auto_level", {})
        fam = next((f for f in self.advisor().get("families", []) if f.get("key") == "level"), None)
        pv = self.preview_summary()
        sug = pv.get("suggested")
        early_ok = bool(c.get("level_auto_early"))
        if not fam or not fam.get("ready") or sug is None or (pv.get("early") and not early_ok):
            al["waiting"] = "gathering enough traffic and marks to suggest a level"
            return
        cur, cap = int(c.get("level", 50)), int(c.get("level_auto_max", 80))
        target = min(int(sug), cap)
        if pv.get("early"):
            # Blind to genuine messages held until you mark some: a guess may firm the level up a little while spam is
            # heavy, but never past the early cap, and never eases it below Balanced (or below where you left it).
            target = max(min(target, self.PREVIEW_EARLY_CAP), min(cur, 50))
        fine = [t for t in self.genuine_marks if t >= now - 86400]
        fine += [t for k, t in self.label_at.items() if self.labels.get(k) == "not_spam" and t >= now - 86400]
        newest_fine = max(fine) if fine else 0
        al["seen"] = {"ts": now, "level": cur, "suggested": int(sug), "target": target, "early": bool(pv.get("early"))}
        new, why = None, ""
        if newest_fine and al.get("armed") and al.get("up", 0) and newest_fine > al["up"]:
            # One step back per tightening: "armed" is switched off here and only a new tightening switches it on again,
            # so a run of fine marks cannot walk the level down step by step.
            new, why = max(0, cur - self.AUTO_LEVEL_DOWN), "a message was marked fine after the last tightening"
            al["back"], al["armed"] = now, False
        elif target > cur:
            al["below"] = None
            if newest_fine:
                al["waiting"] = "holding still: you marked a message as fine in the last day"
                return
            if now - al.get("up", 0) < self.AUTO_LEVEL_UP_GAP:
                return
            new, why = min(target, cur + self.AUTO_LEVEL_UP), "spam is getting through at this level"
            al["up"] = now
            al["armed"] = True
        elif target < cur:
            al["below"] = al.get("below") or now
            if now - al["below"] < self.AUTO_LEVEL_LOOSEN_AFTER:
                al["waiting"] = "a gentler level has been suggested, waiting to be sure it lasts"
                return
            if now - al.get("down", 0) < self.AUTO_LEVEL_DOWN_GAP:
                return
            new, why = max(target, cur - self.AUTO_LEVEL_DOWN), "a gentler level has held up for days"
            al["down"] = now
        else:
            al["below"] = None
            al["waiting"] = None
            return
        if new is None or new == cur:
            return
        with self.lock:
            self.settings["level"] = new
            self.settings.pop("sensitivity", None)
            al["last"], al["waiting"] = now, None
            prev = _set_hist_who("Auto level")
            try:
                self.rebuild_cfg()
            finally:
                _set_hist_who(prev)
            self.note(f"Auto level moved the protection level from {cur} ({level_name(cur)}) to {new} ({level_name(new)}): {why}. "
                      "Drag the slider yourself to take over.")
            self._important = True
            self.snapshot_settings("moved by Auto level")
            self._save_state(force=True)
            self.sync_policy(force=True)

    def _maybe_guard_frontend(self):
        """As a plugin, SpamGuard's small doorway page shows up in openHop's list of main web pages. It isn't
        a dashboard, so if someone picks it, put openHop's own dashboard back (checked once a minute)."""
        if not IN_PLUGIN or time.time() - getattr(self, "_frontend_checked", 0) < 60:
            return
        self._frontend_checked = time.time()
        try:
            res = self._api("GET", "/api/web_frontends", timeout=10)
            data = res.get("data", res) if isinstance(res, dict) else {}
            if data.get("selected_id") == f"plugin:{PLUGIN_ID}":
                self._api("POST", "/api/update_web_config", {"web": {"web_path": None}}, timeout=15)
                self.note("openHop's main web page had been set to SpamGuard, which would hide openHop's dashboard. "
                          "Put openHop's own dashboard back.")
        except Exception:
            pass

    # ---- moving to the openHop plugin ----
    def _maybe_check_plugins(self):
        """Every 10 minutes, see whether this openHop can run plugins and whether SpamGuard's plugin is
        already installed (normal and Docker installs only)."""
        if IN_PLUGIN or time.time() - getattr(self, "_plugins_checked", 0) < 600:
            return
        self._plugins_checked = time.time()
        try:
            res = self._api("GET", "/api/plugins", timeout=10)
            items = res.get("plugins") or res.get("data") or []
            if isinstance(items, dict):
                items = list(items.values())
            ids = {str(p.get("id")) for p in items if isinstance(p, dict)}
            self.openhop_plugins = {"supported": True, "installed": PLUGIN_ID in ids}
        except urllib.error.HTTPError as e:
            self.openhop_plugins = {"supported": False if e.code == 404 else "down" if e.code == 503 else None,
                                    "installed": False, "error": None if e.code in (404, 503) else f"HTTP {e.code}"}
        except Exception as e:
            # openHop not answering (often just still starting): try again in 30 seconds, not 10 minutes.
            self._plugins_checked = time.time() - 570
            self.openhop_plugins = {"supported": None, "installed": False, "error": str(e)[:80]}

    def move_summary(self) -> dict:
        p = getattr(self, "openhop_plugins", None) or {}
        st = getattr(self, "move_state", None)
        why = None
        if IN_PLUGIN:
            why = "already the plugin"
        elif p.get("supported") is False:
            why = ("This openHop is too old for plugins. Update openHop to 1.1.2 or later (its dashboard's update "
                   "option, or manage.sh upgrade), then come back here.")
        elif p.get("supported") == "down":
            why = ("openHop can run plugins, but its plugin manager isn't running (common after updating openHop). "
                   "On the Pi run: sudo systemctl enable --now openhop-plugin-manager. If that says the service "
                   "doesn't exist, see the plugin guide's \"Plugin manager isn't running\" section.")
        elif p.get("supported") is None:
            why = "Checking whether this openHop can run plugins..." if not p else \
                  ("openHop isn't answering yet, so SpamGuard couldn't check whether it can run plugins. It will try "
                   "again in a moment." if not str(p.get("error") or "").startswith("HTTP") else
                   f"Couldn't check whether this openHop can run plugins ({p.get('error')}).")
        return {"possible": why is None and not (st and st.get("running")), "why_not": why,
                "plugin_installed": bool(p.get("installed")), "state": st}

    def _move_step(self, msg: str, running: bool = True, ok: Optional[bool] = None):
        self.move_state = {"running": running, "message": msg, "ok": ok, "ts": time.time()}
        if ok is not None:
            self.note(("Moved to the openHop plugin: " if ok else "Couldn't move to the openHop plugin: ") + msg)

    def start_move_to_plugin(self) -> dict:
        if (getattr(self, "openhop_plugins", None) or {}).get("supported") is not True:
            self._plugins_checked = 0       # the last check failed or is old news: look again now
            self._maybe_check_plugins()
        s = self.move_summary()
        if not s["possible"]:
            raise ValueError(s["why_not"] or "A move is already under way.")
        if getattr(self, "standby", None):
            raise ValueError("This SpamGuard is waiting while another one looks after the repeater.")
        self._handover_key = os.urandom(16).hex()
        self._handover_until = time.time() + 900
        self._move_step("Getting the plugin for this version...")
        threading.Thread(target=self._move_to_plugin, daemon=True, name="move").start()
        return {"ok": True, "message": "Moving SpamGuard into openHop as a plugin. This takes a minute or two; "
                                       "this page shows how it's going."}

    def _plugin_state(self) -> Optional[str]:
        """openHop's state for SpamGuard's plugin (RUNNING, DISABLED, ...), or None if it isn't installed."""
        try:
            res = self._api("GET", "/api/plugins", timeout=10)
            items = res.get("plugins") or res.get("data") or []
            if isinstance(items, dict):
                items = list(items.values())
            for p in items:
                if isinstance(p, dict) and p.get("id") == PLUGIN_ID:
                    return str(p.get("state") or "")
        except Exception:
            pass
        return None

    def _address_seen_by_openhop(self) -> str:
        """The address openHop (and so the plugin, which runs where openHop runs) can reach this SpamGuard on:
        127.0.0.1 next to a native openHop, or this container's address on the network it shares with openHop."""
        host = urllib.parse.urlparse(self.cfg.get("openhop_url") or "").hostname or "127.0.0.1"
        if host in ("127.0.0.1", "localhost", "::1"):
            return "127.0.0.1"
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((socket.gethostbyname(host), 9))
                return s.getsockname()[0]
        except Exception:
            return "127.0.0.1"

    def _plugin_api(self, method: str, path: str, body: Optional[dict] = None, timeout: float = 60) -> dict:
        res = self._api(method, path, body, timeout=timeout)
        return res if isinstance(res, dict) else {}

    def _upload_wheel(self, name: str, data: bytes) -> dict:
        boundary = "----spamguard" + os.urandom(8).hex()
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"wheel\"; filename=\"{name}\"\r\n"
                f"Content-Type: application/octet-stream\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request(self.cfg["openhop_url"].rstrip("/") + "/api/plugins/install", data=body, method="POST")
        req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
        req.add_header("Accept", "application/json")
        if self.cfg.get("api_key"):
            req.add_header("X-API-Key", self.cfg["api_key"])
        with urllib.request.urlopen(req, timeout=600) as r:
            res = json.loads(r.read().decode() or "{}")
        if isinstance(res, dict) and res.get("success") is False:
            raise RuntimeError(res.get("error") or "openHop couldn't install the plugin")
        return res

    def _plugin_runtime(self) -> dict:
        r = self._plugin_api("GET", f"/api/plugins/runtime?id={PLUGIN_ID}", timeout=15)
        for k in ("runtime", "data"):
            if isinstance(r.get(k), dict):
                return r[k]
        return r

    def _move_to_plugin(self):
        try:
            name = f"openhop_spamguard-{plugin_version()}-py3-none-any.whl"
            url = self.cfg.get("plugin_wheel_url") or \
                f"https://github.com/{self._repo()}/releases/download/v{VERSION}/{name}"
            with urllib.request.urlopen(url, timeout=120) as r:
                wheel = r.read()
            if not self.cfg.get("plugin_wheel_url"):
                self._check_release_file(VERSION, name, wheel)
            self._move_step("Installing the plugin in openHop (it sets up its own copy, which can take a minute)...")
            was_running = self._plugin_state() == "RUNNING"
            started = time.time()
            self._upload_wheel(name, wheel)
            port = int(self.cfg.get("listen_port") or 8091)
            c = self.cfg
            config = {"api_key": c.get("api_key", ""), "openhop_url": c.get("openhop_url"),
                      "mode": c.get("mode", "monitor"), "sensitivity": c.get("sensitivity", "balanced"),
                      "level": c.get("level", 50), "listen_port": port, "hashtag_channels": list(c.get("hashtag_channels") or []),
                      "import_from": f"http://{self._address_seen_by_openhop()}:{port}/handover?key={self._handover_key}"}
            if c.get("listen_api_key"):
                config["listen_api_key"] = c["listen_api_key"]
            if c.get("allowed_hosts"):
                config["allowed_hosts"] = list(c["allowed_hosts"])
            self._move_step("Copying the settings across...")
            self._plugin_api("POST", "/api/plugins/settings", {"id": PLUGIN_ID, "config": config, "restart": False})
            self._move_step("Starting the plugin...")
            self._plugin_api("POST", "/api/plugins/enable", {"id": PLUGIN_ID})
            try:
                self._plugin_api("POST", "/api/plugins/start", {"id": PLUGIN_ID})
            except Exception:
                pass  # enabling usually starts it already
            if was_running:  # it was already running (in standby): restart it so it picks up this copy's data
                try:
                    self._plugin_api("POST", "/api/plugins/restart", {"id": PLUGIN_ID}, timeout=30)
                except Exception:
                    pass
            self._move_step("Waiting for the plugin to pick up what this SpamGuard has learnt...")
            plugin_id, deadline = None, time.time() + 300
            while time.time() < deadline:
                try:
                    rt = self._plugin_runtime()
                    # not left over from an older move (plugins before 5.24 don't say when they imported)
                    fresh = "imported_at" not in rt or float(rt.get("imported_at") or 0) >= started - 5
                    if rt.get("imported") and fresh and rt.get("state") == "standby" and rt.get("instance"):
                        plugin_id = rt["instance"]
                        break
                except Exception:
                    pass
                time.sleep(3)
            if not plugin_id:
                raise RuntimeError("the plugin didn't report back within 5 minutes; this SpamGuard carries on as "
                                   "before. Check the plugin's log in openHop (System > Plugins).")
            self._move_step("Handing over...")
            with self.lock:
                self._save_state(force=True)
                res = self._api("GET", "/api/policy")
                pe = dict(res.get("data", res).get("policy_engine") or {})
                objects = dict(pe.get("objects") or {}) if isinstance(pe.get("objects"), dict) else {}
                objects[OWNER_KEY] = self.owner_marker("released", to=plugin_id)
                pe["objects"] = objects
                self._api("POST", "/api/policy", {"policy_engine": pe})
                self.retired = True
            self._handover_key = None
            if install_kind() == "normal":
                folder = os.path.dirname(self.cfg.get("state_file") or DEFAULT_CONFIG["state_file"])
                req = os.path.join(folder, "update-request")
                if os.path.exists("/etc/systemd/system/openhop-spamguard-update.path"):
                    with open(req + ".tmp", "w") as f:
                        json.dump({"action": "retire", "asked": time.time()}, f)
                    os.replace(req + ".tmp", req)
                    msg = ("Done. The plugin is looking after the repeater now and this copy is switching off. "
                           "Reload this page in a minute: the plugin's page takes over at the same address.")
                else:
                    msg = ("Done. The plugin is looking after the repeater now. Stop this copy: "
                           "sudo systemctl disable --now openhop-spamguard")
            else:
                msg = "Done. The plugin is looking after the repeater now. You can remove this container."
            self._move_step(msg, running=False, ok=True)
        except Exception as e:
            self._handover_key = None
            self._move_step(str(e)[:300], running=False, ok=False)
            log.error("Move to the openHop plugin failed: %s", e)

    def release_on_stop(self):
        """The plugin, stopped cleanly by openHop (disabled or uninstalled), lets go of the repeater at once,
        so a normal install switched back on can take over straight away. A restart takes it back."""
        if getattr(self, "standby", None) or getattr(self, "retired", False):
            return
        try:
            res = self._api("GET", "/api/policy", timeout=2)
            pe = dict(res.get("data", res).get("policy_engine") or {})
            objects = dict(pe.get("objects") or {}) if isinstance(pe.get("objects"), dict) else {}
            if (objects.get(OWNER_KEY) or {}).get("id") == self.instance_id:
                objects[OWNER_KEY] = self.owner_marker("released")
                pe["objects"] = objects
                self._api("POST", "/api/policy", {"policy_engine": pe}, timeout=2)
        except Exception:
            pass

    def handover_state(self, key: str) -> Optional[dict]:
        """The one-time copy of everything learnt, for the plugin taking over (needs the key from the move)."""
        want = getattr(self, "_handover_key", None)
        if not want or time.time() > getattr(self, "_handover_until", 0) or not hmac.compare_digest(str(key), want):
            return None
        with self.lock:
            return self.state_dict()

    def watchdog_loop(self, stop: threading.Event, limit: float = 300):
        """Plugin and Docker installs have no systemd watchdog: if the checking loop ever stalls, exit so
        openHop (or Docker) starts SpamGuard again."""
        while not stop.wait(30):
            last = self.loop_beat or self.started
            if time.time() - last > limit:
                log.error("SpamGuard's checking loop has been stuck for %d s; restarting", time.time() - last)
                self._save_state(force=True)
                os._exit(70)

    @staticmethod
    def _imported_at() -> float:
        try:
            with open(os.path.join(os.environ.get("OPENHOP_PLUGIN_DATA") or ".", "imported.json")) as f:
                return float(json.load(f).get("at") or 0)
        except (OSError, ValueError, TypeError, AttributeError):
            return 0.0

    def write_runtime(self, extra: Optional[dict] = None):
        """As an openHop plugin, keep a short status note openHop's dashboard (and a moving SpamGuard) can read."""
        if not IN_PLUGIN:
            return
        sb = getattr(self, "standby", None)
        note = {"instance": self.instance_id, "version": VERSION, "web_page_port": int(self.cfg.get("listen_port") or 8091),
                "state": "retired" if getattr(self, "retired", False) else "standby" if sb else "active",
                "imported": os.path.exists(os.path.join(os.environ.get("OPENHOP_PLUGIN_DATA") or ".", "imported.json")),
                "imported_at": self._imported_at(),
                "message": (f"Waiting: another SpamGuard ({self.describe_owner(sb)}) is looking after this repeater."
                            if sb else "Protecting this repeater.")}
        if extra:
            note.update(extra)
        if note == getattr(self, "_runtime_note", None):
            return
        self._runtime_note = note
        data = os.environ.get("OPENHOP_PLUGIN_DATA") or os.path.dirname(self.cfg.get("state_file") or ".")
        try:
            tmp = os.path.join(data, "runtime.json.tmp")
            with open(tmp, "w") as f:
                json.dump(note, f)
            os.replace(tmp, os.path.join(data, "runtime.json"))
        except OSError:
            pass

    def run(self, stop: threading.Event):
        threading.Thread(target=self.map_loop, args=(stop,), daemon=True, name="map").start()
        threading.Thread(target=self.live_feed_loop, args=(stop,), daemon=True, name="live").start()
        if install_kind() != "normal":
            threading.Thread(target=self.watchdog_loop, args=(stop,), daemon=True, name="watchdog").start()
        self._loop_alive = True   # changes made on the page are saved and written by this loop from now on
        while not stop.is_set():
            t0 = time.time()
            for task in (self._maybe_check_update, self._maybe_count, self._maybe_fix_openhop, self._maybe_check_plugins,
                         self._maybe_guard_frontend, self._maybe_auto_protect, self._maybe_auto_level):
                try:
                    task()
                except Exception as e:
                    self._stage_failed(task.__name__.lstrip("_").replace("maybe_", "").replace("_", " ").capitalize(), e)
            try:
                self.poll_once()
                self.openhop_down_since = None
            except urllib.error.HTTPError as e:
                self.errors.append(time.time())
                self.last_error = (f"openHop refused the API key (HTTP {e.code}) - check api_key in the config"
                                   if e.code in (401, 403) else f"openHop returned HTTP {e.code}")
                log.error(self.last_error)
            except (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError) as e:
                self.errors.append(time.time())
                self.openhop_down_since = self.openhop_down_since or time.time()
                reason = getattr(e, "reason", None) or "no answer within 15 seconds"
                self.last_error = f"Cannot reach openHop at {self.cfg['openhop_url']} ({reason})"
                if self.last_poll_ok is None and time.time() - self.started < 180:
                    if not getattr(self, "_waiting_logged", False):
                        log.info("Waiting for openHop to start...")
                        self._waiting_logged = True
                else:
                    log.error(self.last_error)
            except Exception as e:
                self.errors.append(time.time())
                self.last_error = str(e)
                log.error("Poll failed: %s", e)
            self.poll_ms = round((time.time() - t0) * 1000)
            self.loop_beat = time.time()
            self.loop_count += 1
            # Tell systemd the loop is alive. If this stops (a hang), systemd restarts SpamGuard.
            sd_notify("WATCHDOG=1")
            woke = self.wake.wait(self.cfg["poll_seconds"])
            self.wake.clear()
            if woke and not stop.is_set():
                # let the other copies of a burst arrive, and never check more than about once a second
                stop.wait(max(0.4, 1.0 - (time.time() - t0)))
        self._loop_alive = False   # stopping: a change from now on is saved and written straight away

    # ---- openHop's live packet feed (a nudge to check now; the timed check stays the source of truth) ----
    def _ws_open(self):
        """Open openHop's /ws/packets websocket with the API token. Returns the socket, or raises."""
        u = urllib.parse.urlparse(self.cfg["openhop_url"])
        tls = u.scheme == "https"
        host, port = u.hostname or "127.0.0.1", u.port or (443 if tls else 80)
        sock = socket.create_connection((host, port), timeout=15)
        if tls:
            import ssl
            ctx = ssl.create_default_context()
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2   # refuse anything older than TLS 1.2
            sock = ctx.wrap_socket(sock, server_hostname=host)
        key = base64.b64encode(os.urandom(16)).decode()
        path = (u.path.rstrip("/") or "") + "/ws/packets"
        req = (f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nX-API-Key: {self.cfg.get('api_key', '')}\r\n\r\n")
        sock.sendall(req.encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = sock.recv(1024)
            if not chunk or len(head) > 16384:
                sock.close()
                raise ConnectionError("no websocket handshake")
            head += chunk
        status = head.split(b"\r\n", 1)[0]
        if b" 101" not in status:
            sock.close()
            raise PermissionError(status.decode(errors="replace")[:60])
        return sock, head.split(b"\r\n\r\n", 1)[1]

    @staticmethod
    def _ws_send(sock, opcode: int, payload: bytes = b""):
        mask = os.urandom(4)
        n = len(payload)
        hdr = bytes([0x80 | opcode]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack(">H", n))
        sock.sendall(hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def live_feed_loop(self, stop: threading.Event):
        """Wake the checking loop whenever openHop broadcasts a packet. Any failure just means waiting for
        the normal timed check; it retries quietly with a growing pause."""
        pause = 5
        while not stop.is_set():
            if not self.cfg.get("live_feed", True):
                self.live.update(state="off", since=None)
                stop.wait(30)
                continue
            sock = None
            try:
                sock, buf = self._ws_open()
                sock.settimeout(95)      # openHop pings every 30 s; silence for longer means a dead link
                self.live.update(state="on", since=time.time())
                pause = 5
                frag = b""

                def need(n, sock=sock):
                    nonlocal buf
                    while len(buf) < n:
                        chunk = sock.recv(65536)
                        if not chunk:
                            raise ConnectionError("closed")
                        buf += chunk
                    out, buf = buf[:n], buf[n:]
                    return out

                while not stop.is_set():
                    b0, b1 = need(2)
                    op, n = b0 & 0x0F, b1 & 0x7F
                    if n == 126:
                        n = struct.unpack(">H", need(2))[0]
                    elif n == 127:
                        n = struct.unpack(">Q", need(8))[0]
                    if n > 4 * 1024 * 1024:
                        raise ConnectionError("frame too large")
                    mask = need(4) if b1 & 0x80 else None
                    data = need(n)
                    if mask:
                        data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
                    if op == 8:
                        if len(data) >= 2 and struct.unpack(">H", data[:2])[0] == 1008:
                            raise PermissionError("openHop refused the API token for its live feed")
                        raise ConnectionError("closed by openHop")
                    if op == 9:
                        self._ws_send(sock, 10, data)
                        continue
                    if op in (1, 2, 0):
                        frag += data
                        if not b0 & 0x80:
                            continue
                        msg, frag = frag, b""
                        if b'"type": "ping"' in msg[:40] or b'"type":"ping"' in msg[:40]:
                            self._ws_send(sock, 1, b'{"type": "pong"}')
                        elif b'"packet"' in msg[:40]:
                            self.live["packets"] += 1
                            self.wake.set()
            except PermissionError as e:
                # openHop answered but wouldn't upgrade (too old for the feed, or the token was refused)
                self.live.update(state="unavailable", since=None, why=str(e))
                pause = 600
            except Exception as e:
                if self.live.get("state") == "on":
                    log.info("openHop's live packet feed dropped (%s); checking on the timer until it's back", e)
                self.live.update(state="reconnecting", since=None)
            finally:
                if sock:
                    try:
                        sock.close()
                    except OSError:
                        pass
            stop.wait(pause)
            pause = min(pause * 2, 600)

    # ---- health ----
    def _chan_try(self, payload: bytes) -> tuple:
        """A message on a channel SpamGuard doesn't read: try the #names people have mentioned and the well-known
        ones whose tag matches. A name counts once two messages decrypt with it. Returns (name, sender) or
        (None, None). The text is not kept; the sender only as today's short code, for counting names."""
        if self._chan_by_hash is None:
            by: dict = {}
            for n in list(CHANNEL_STARTERS) + list(self.chan_cands):
                if n not in self.cfg["channels"]:
                    by.setdefault(channel_hash_byte(hashtag_secret(n)), []).append(n)
            self._chan_by_hash = by
        dg = self.__dict__.setdefault("chan_diag", {"tries": 0, "found": 0, "skipped": 0, "since": time.time()})
        cands = self._chan_by_hash.get(payload[0], [])
        dg["skipped"] += max(0, len(cands) - 8)
        for n in cands[:8]:
            dg["tries"] += 1
            got = decrypt_group_text(payload, {n: hashtag_secret(n)})
            if got:
                self.chan_ok[n] = self.chan_ok.get(n, 0) + 1
                if self.chan_ok[n] == 2:
                    dg["found"] += 1
                if self.chan_ok[n] >= 2:
                    return n, got.get("sender")
        return None, None

    def _chan_note(self, payload: bytes, dec: Optional[dict], ts: float) -> None:
        """Count one channel message under its channel: its name when known, otherwise its one-byte tag."""
        if not payload:
            return
        h = payload[0]
        if dec:
            name, sender = dec.get("channel"), dec.get("sender")
            for tag in HASHTAG_RE.findall(dec.get("text") or "")[:3]:
                t = tag.lower()
                if t not in self.chan_cands and t not in self.cfg["channels"]:
                    self._chan_by_hash = None
                self.chan_cands[t] = ts
            while len(self.chan_cands) > 300:
                self.chan_cands.pop(min(self.chan_cands, key=self.chan_cands.get))
        else:
            name, sender = self._chan_try(payload)
        k = f"n:{name}" if name else f"h:{h:02x}"
        e = self.chan_heard.get(k)
        if e is None:
            if len(self.chan_heard) >= 200:
                return
            e = self.chan_heard[k] = {"name": name, "hash": h, "first": ts, "last": ts, "days": {}}
        e["last"] = max(e["last"], ts)
        day = time.strftime("%Y-%m-%d", time.localtime(ts))
        d = e["days"].setdefault(day, [0, 0, []])
        d[0] += 1
        today = time.strftime("%Y-%m-%d")
        if sender and day == today:   # a late packet from another day is counted, but its sender isn't coded
            sh = self._chan_code(k, sender, today)
            if sh not in d[2] and len(d[2]) < 500:
                d[2].append(sh)
                d[1] += 1

    def _chan_code(self, chan: str, sender: str, day: str) -> str:
        """A short code for counting different senders on one channel today. Keyed with a random key that is
        replaced every day, so codes can't be matched across channels or days; earlier days keep only the count."""
        self.chan_rotate(day)
        key = self.__dict__.get("chan_key")
        if not key:
            key = self.chan_key = {"day": day, "key": os.urandom(16).hex()}
        return hmac.new(bytes.fromhex(key["key"]), f"{chan}\n{sender}".encode("utf-8", "replace"),
                        hashlib.sha256).hexdigest()[:8]

    def chan_rotate(self, today: Optional[str] = None) -> None:
        """Once the day changes, by the Pi's clock: drop the key and every earlier day's sender codes, keeping the
        counts. Runs with the regular checks, so it happens even when no channel message arrives after midnight."""
        today = today or time.strftime("%Y-%m-%d")
        key = self.__dict__.get("chan_key")
        if key and key.get("day") == today:
            return
        self.chan_key = None
        for e in self.chan_heard.values():
            for dd, v in e["days"].items():
                if dd != today and len(v) > 2 and v[2]:
                    v[2] = []

    def _chan_tidy(self, now: float) -> None:
        """Channels not heard for 30 days are retired (the ones SpamGuard reads stay); days older than 30 go."""
        cut = time.strftime("%Y-%m-%d", time.localtime(now - CHANNEL_KEEP_DAYS * 86400))
        for k, e in list(self.chan_heard.items()):
            if e["last"] < now - CHANNEL_KEEP_DAYS * 86400 and e.get("name") not in self.cfg["channels"]:
                del self.chan_heard[k]
                continue
            for day in [x for x in e["days"] if x < cut]:
                del e["days"][day]
        for n, t in list(self.chan_cands.items()):
            if t < now - CHANNEL_KEEP_DAYS * 86400:
                del self.chan_cands[n]
                self.chan_ok.pop(n, None)
                self._chan_by_hash = None

    def private_channels(self) -> list:
        """Channels read with their own key rather than a hashtag's: their names are private, like people's names,
        and their keys never leave the Pi."""
        out = []
        for n, k in self.cfg["channels"].items():
            if n == "Public":
                continue
            try:
                if str(k).lower() != hashtag_secret(n).lower():
                    out.append(n)
            except Exception:
                out.append(n)
        return sorted(out)

    def bot_name(self, name: str) -> Optional[str]:
        """Why a channel's name says it is a bot, test or service channel, or None. Only this sets bot-safe by itself
        or asks before full blocking: traffic alone is a hint, never proof."""
        if not name or name == "Public":
            return None
        m = BOT_CHANNEL_RE.search(name.lstrip("#"))
        if m:
            return f"its name has '{m.group(0).lower()}' in it, which suggests bots, tests or an automatic service"
        return None

    def bot_channel(self, name: str) -> Optional[str]:
        """Why a channel looks like it carries mostly bots, tests or automatic services, or None. From its name, or
        from its traffic: a busy channel where each name sends a lot (bots repeat, people chat)."""
        if not name or name == "Public":
            return None
        why = self.bot_name(name)
        if why:
            return why
        e = self.chan_heard.get(f"n:{name}")
        if e:
            recent = sorted(e["days"].items())[-7:]
            msgs, names = sum(v[0] for _d, v in recent), sum(v[1] for _d, v in recent)
            if msgs >= 140 and names and msgs / names >= 20:
                return "a few names send most of its messages, as bots do"
        return None

    def _bot_channel_watch(self, names: list) -> str:
        """Channels just added that look like bot channels get bot-safe protection, unless the guard is off."""
        if self.cfg.get("bot_channel_guard", "ask") == "off":
            return ""
        bots = [n for n in names if self.bot_name(n)]
        for n in bots:
            self.botsafe_channels.add(n)
            self.watch_channels.discard(n)
            self.__dict__.setdefault("botsafe_why", {})[n] = "name"
        if not bots:
            return ""
        why = self.bot_name(bots[0]) or ""
        return (f". {', '.join(bots[:3])}{' and others' if len(bots) > 3 else ''} looks like a bot or test channel ({why}), "
                "so it gets bot-safe protection: spam like links, junk and copied names is blocked, and bots are left "
                "alone. If it's an ordinary channel, choose Block spam for it below")

    def _channels_heard_cached(self, now: float) -> list:
        got = getattr(self, "_chh_cache", None)
        if not got or now - got[0] > 60:
            got = self._chh_cache = (now, self.channels_heard(now) if self.cfg.get("channel_discovery", True) else [])
        return got[1]

    def channels_heard(self, now: float) -> list:
        """Every channel heard in the last 30 days, busiest first over the last 7 days."""
        self._chan_tidy(now)
        days = [time.strftime("%Y-%m-%d", time.localtime(now - i * 86400)) for i in range(13, -1, -1)]
        known = {channel_hash_byte(v): n for n, v in self.cfg["channels"].items()}
        out = []
        for e in self.chan_heard.values():
            name = e.get("name")
            spark = [e["days"].get(dd, [0, 0])[0] for dd in days]
            d7 = sum(spark[-7:])
            d30 = sum(v[0] for v in e["days"].values())
            if not d30:
                continue
            kind = "read" if name in self.cfg["channels"] else "found" if name else "unnamed"
            out.append({"name": name or f"Unnamed ({e['hash']:02X})", "kind": kind, "d7": d7, "d30": d30,
                        "names_day": max([v[1] for k2, v in e["days"].items() if k2 in days[-7:]] or [0]),
                        "last": round(e["last"]), "spark": spark,
                        "shares": known.get(e["hash"]) if kind == "unnamed" else None,
                        "bots": self.bot_channel(name) if name else None,
                        "bots_by": ("name" if self.bot_name(name) else "traffic") if name and self.bot_channel(name) else None,
                        "watch": name in self.watch_channels if kind == "read" else None,
                        "botsafe": name in self.botsafe_channels if kind == "read" else None})
        listed = {r["name"] for r in out}
        for name in self.cfg["channels"]:   # channels SpamGuard reads are always listed, even before a message
            if name not in listed:
                out.append({"name": name, "kind": "read", "d7": 0, "d30": 0, "names_day": 0, "last": None,
                            "spark": [0] * 14, "shares": None, "bots": self.bot_channel(name),
                            "bots_by": "name" if self.bot_name(name) else None,
                            "watch": name in self.watch_channels, "botsafe": name in self.botsafe_channels})
        out.sort(key=lambda r: (-r["d7"], -r["d30"], r["name"]))
        return out

    def lbt_view(self, now: float, secs: int = 3600) -> Optional[dict]:
        """How often this repeater had to wait for a clear channel before sending, from openHop's listen-before-talk
        readings. None unless a send has waited in the last day (listen-before-talk off, or nothing to show).
        A crowded channel or nearby interference shows here; on its own it proves nothing about floods."""
        if not any(t > now - 86400 and (n or busy) for t, n, busy, _f in self.lbt):
            return None
        rows = [r for r in self.lbt if r[0] > now - secs]
        waited = [r for r in rows if r[1] or r[2]]
        return {"sends": len(rows), "waited": len(waited), "share": round(100 * len(waited) / len(rows)) if rows else 0,
                "most_tries": max((r[1] for r in rows), default=0) + 1 if rows else 0,
                "flood_waited": sum(1 for r in waited if r[3])}

    def send_counts(self, now: float) -> tuple[int, int]:
        """(failed, sent) transmits in the last 15 minutes, as openHop reported them."""
        return (sum(1 for t in self.tx_fails if t > now - 900),
                sum(1 for t in self.tx_oks if t > now - 900))

    def power_status(self, now: float) -> Optional[dict]:
        """The Pi's power, from vcgencmd get_throttled (checked at most once a minute). None when this
        isn't a Raspberry Pi or vcgencmd can't be run."""
        when, res = self._power
        if now - when < 60:
            return res
        res = None
        try:
            out = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=3).stdout
            m = re.search(r"0x([0-9a-fA-F]+)", out)
            if m:
                bits = int(m.group(1), 16)
                res = {"now": bool(bits & 0x1), "throttled_now": bool(bits & 0x4),
                       "since_boot": bool(bits & 0x10000), "throttled_since_boot": bool(bits & 0x40000)}
        except (OSError, subprocess.SubprocessError):
            res = None
        self._power = (now, res)
        return res

    def radio_failing(self, now: float) -> int:
        """How many transmits failed in the last 15 minutes with none succeeding since the first of them
        (0 when the radio looks fine). Three or more in a row means the radio is gone, not a busy channel."""
        fails = [t for t in self.tx_fails if t > now - 900]
        if len(fails) < 3 or (self.tx_ok_at and self.tx_ok_at >= fails[0]):
            return 0
        return len(fails)

    def _note_hash_size(self, p: dict):
        """openHop sends each hop as 1, 2 or 3 bytes (its path.hash.mode). Remember the size the newest
        routed packets use, so the route rules are written at that size."""
        first = parse_path(p.get("original_path"))[:1]
        if first and len(first[0]) in (2, 4, 6):
            self.hash_size = len(first[0]) // 2
            try:
                ts = float(p.get("timestamp") or time.time())
            except (TypeError, ValueError):
                ts = time.time()
            self.hop_sizes[self.hash_size] = max(self.hop_sizes.get(self.hash_size, 0.0), ts)

    HOP_SIZE_WINDOW = 86400          # a hop size counts as in use for a day after it was last seen
    NODE_ID_WINDOW = 14 * 86400      # a repeater heard in an advert counts for two weeks

    def hop_sizes_in_use(self, now: Optional[float] = None) -> list[int]:
        """Hop sizes routed packets used in the last day, plus the newest one. Each sender picks its own
        size, so one mesh can carry 1-byte and 2-byte hops at once; route blocks are written at each."""
        now = time.time() if now is None else now
        sizes = {s for s, t in self.hop_sizes.items() if t > now - self.HOP_SIZE_WINDOW}
        sizes.add(self.hash_size)
        return sorted(sizes)

    def _route_prep(self, now: Optional[float] = None):
        """Before writing route rules: the sizes in use, and how many known repeaters start with each
        1, 2 and 3-byte prefix (from their adverts)."""
        now = time.time() if now is None else now
        self._sizes_now = self.hop_sizes_in_use(now)
        idx: collections.Counter = collections.Counter()
        for k, t in self.node_ids.items():
            if t > now - self.NODE_ID_WINDOW:
                for n in (2, 4, 6):
                    idx[k[:n]] += 1
        self._id_index = idx
        self.hops_narrowed = 0
        self.hops_shared = 0

    def route_sig(self, now: Optional[float] = None) -> tuple:
        """What route rules depend on besides the blocks: the sizes in use and the hop bytes known repeaters use.
        When it changes the rules are rebuilt (openHop's policy is only written if they differ)."""
        now = time.time() if now is None else now
        idx: collections.Counter = collections.Counter()
        for k, t in self.node_ids.items():
            if t > now - self.NODE_ID_WINDOW:
                for n in (2, 4, 6):
                    idx[k[:n]] += 1
        return tuple(self.hop_sizes_in_use(now)), frozenset(idx)

    def _hop_forms(self, value: str) -> tuple[dict[int, str], bool, bool]:
        """A learnt hop at each size in use, as {size: hop}, plus (narrowed, shared).
        A hop learnt longer is shortened, unless another repeater heard in adverts starts with those
        same bytes: the short form would stop that repeater's traffic too, so it is left out (narrowed).
        A hop already at a size that two or more known repeaters share is still written, being the only
        form there is, and reported (shared). Nothing here ever makes a block match more repeaters."""
        idx = getattr(self, "_id_index", None)
        if idx is None:
            idx = collections.Counter()
        sizes = getattr(self, "_sizes_now", None) or [self.hash_size]
        value = (value or "").upper()
        forms: dict[int, str] = {}
        narrowed = shared = False
        for size in sizes:
            n = 2 * size
            if len(value) < n:
                continue
            form = value[:n]
            if len(value) > n:
                if idx[form] - idx[value[:6]] > 0:
                    narrowed = True
                    continue
            elif idx[form] >= 2:
                shared = True
            forms[size] = form
        return forms, narrowed, shared

    def _route_count(self, narrowed: bool, shared: bool, written: bool):
        if narrowed:
            self.hops_narrowed += 1
        if shared:
            self.hops_shared += 1
        if not written and not narrowed:
            self.hops_stale += 1

    def _size_id(self, b: dict, key: str) -> int:
        sids = b.setdefault("size_ids", {})
        if key not in sids:
            sids[key] = self._new_id()
        return sids[key]

    def _other_route_messages(self, sender: str, blocked: str) -> int:
        """How many of this name's messages were heard coming in by a first repeater other than the blocked one."""
        hm = dict(self.homes.get(sender) or {})
        for hop, n in ((self.sender_history.get(sender) or {}).get("home") or {}).items():
            hm[hop] = max(hm.get(hop, 0), int(n))   # the same messages are in both records, so take the larger, never the sum
        return sum(int(n) for hop, n in hm.items() if not self._same_hop(hop, blocked))

    @staticmethod
    def _same_hop(a: str, b: str) -> bool:
        """Two hops match when they agree on the bytes both have (a 2-byte hop starts with its 1-byte form)."""
        m = min(len(a or ""), len(b or ""))
        return m > 0 and a[:m] == b[:m]

    def health(self) -> dict:
        now = time.time()
        c = self.cfg
        sysr = system_readings(c.get("evidence_dir", "/var/lib/openhop_spamguard"))
        restarts = systemd_value("openhop-spamguard", "NRestarts")
        # systemd says "inactive" for a service it has never heard of, so only believe it when openHop's service
        # really is installed on this machine (openHop may run in Docker or on another computer).
        openhop_state = (systemd_value("openhop-repeater", "ActiveState")
                         if systemd_value("openhop-repeater", "LoadState") == "loaded" else None)
        watchdog = bool(os.environ.get("WATCHDOG_USEC"))
        errors_hour = sum(1 for t in self.errors if t > now - 3600)
        problems, warnings = [], []
        stale_after = max(30, c["poll_seconds"] * 3 + 20)
        if self.loop_beat is None:
            if now - self.started > 60:
                problems.append("SpamGuard has not finished a single check since it started.")
        elif now - self.loop_beat > stale_after:
            problems.append(f"SpamGuard's checking stopped {round(now - self.loop_beat)} seconds ago."
                            + (" systemd will restart it automatically." if watchdog else ""))
        if self.openhop_down_since and now - self.openhop_down_since > 120:
            problems.append(f"openHop has not answered for {round((now - self.openhop_down_since) / 60)} minutes. "
                            "Existing blocks stay in place, but nothing new is being checked.")
        elif self.last_error and "API key" in self.last_error:
            problems.append(self.last_error)
        if getattr(self, "_state_unreadable", False):
            warnings.append("SpamGuard's saved data could not be read, so it started afresh. The unreadable files "
                            "were kept next to it, ending in .unreadable.")
        if getattr(self, "_state_newer", None):
            warnings.append("SpamGuard's saved data was written by a newer version. This version read what it "
                            "understands; the file as it was is kept next to it, ending in .keep.")
        if getattr(self, "_restored_from_backup", False) and now - self.started < 7 * 86400:
            warnings.append("SpamGuard's saved data was damaged when it started (often a power cut), so it carried on "
                            "from the last good copy. Changes from the last few minutes before that may be missing: "
                            + ("it has saved a fresh copy since." if self._last_save else "it hasn't saved a fresh copy yet."))
        if getattr(self, "_save_failures", 0):
            warnings.append(f"SpamGuard couldn't save its data ({self._save_error}). It keeps trying; until it works, a "
                            "restart would lose recent changes. A full or read-only SD card is the usual cause.")
        jobs = {"refresh_openhop_info": "reading openHop's settings", "refresh_neighbours": "reading the neighbour list",
                "refresh_own_identities": "reading this repeater's own identities", "refresh_public_map": "reading the public map",
                "fetch_noise": "reading the radio's noise level", "backfill_adverts": "reading adverts",
                "refresh_level_preview": "working out the level preview", "route_check_step": "route checks",
                "refresh_oh_mode": "reading openHop's mode", "chan_rotate": "renewing the daily channel codes"}
        for name, f in sorted((getattr(self, "task_fails", None) or {}).items()):
            if f["n"] >= 5 and now - f["since"] > 300:
                warnings.append(f"Part of SpamGuard's background work ({jobs.get(name, name)}) has been failing for "
                                f"{self.fmt_secs(now - f['since'])}. The rest keeps working. Details are in the log.")
        if getattr(self, "engine_off", False):
            problems.append("openHop's rule engine is switched off, so SpamGuard is not blocking anything. "
                            "Switch it on again here or in openHop's policy settings.")
        lag = self.openhop_lag()
        if lag is not None and lag >= c.get("lag_warn_seconds", 30):
            warnings.append(f"openHop's packet list is running about {self.fmt_secs(lag)} behind real time, so SpamGuard "
                            "sees new spam that much later and a few copies get through before a block starts. "
                            "SpamGuard's own checks are quick; the delay is in openHop saving packets. "
                            "Restarting openHop clears it for a while.")
        jam = self.jam if self.cfg.get("interference_watch", True) else {}
        if jam.get("since") and jam.get("baseline") is not None and jam.get("current") is not None:
            rise = jam["current"] - jam["baseline"]
            warnings.append(f"Interference on the radio channel for {self.fmt_secs(now - float(jam['since']))}: the noise is "
                            f"{rise:.0f} dB above this site's normal, so the repeater hears only about {self.range_share(rise)}% "
                            "as far as usual. The FloodGuard page has the details.")
        commands: dict[int, str] = {}   # warning number -> a command to show with a Copy button
        bad = getattr(self, "bad_rules", None) or []
        if bad:
            warnings.append(f"{len(bad)} rule{'s were' if len(bad) != 1 else ' was'} left out of openHop's list because "
                            f"{'they' if len(bad) != 1 else 'it'} could have been read as matching every packet "
                            f"(first: {bad[0][0]}, which {bad[0][1]}). Everything else is protected as usual. "
                            "Please report this.")
        rfix = self.openhop_rulecheck_fix()
        if rfix is False:
            cmd = fix_command("rule")
            lead = ("Recommended: openHop has a known bug (reported to openHop) that occasionally lets blocked spam "
                    "through, or drops a genuine message. "
                    + (f"openHop {OPENHOP_FIXED_IN} and later fix this, so updating openHop is the best cure. "
                       if OPENHOP_FIXED_IN else ""))
            if cmd:
                commands[len(warnings)] = cmd
                warnings.append(lead + "Running this one command on the Pi (or whichever computer runs openHop) fixes it. "
                                "It changes one line, keeps a backup, and can be undone with --undo.")
            elif install_kind() == "normal":
                warnings.append(lead + "Press Apply openHop fix below. It changes one line, keeps a backup, and can be undone.")
            else:
                warnings.append(lead + "openHop runs in a container here, so the fix can't be applied from outside it. "
                                "Until openHop releases its own fix, blocks are less reliable: the leak count on the "
                                "Messages page shows how often it happens.")
        elif rfix is None and IN_PLUGIN:
            warnings.append("SpamGuard couldn't check openHop for a known bug that can let blocked spam through "
                            "(openHop's files weren't where it looked). If blocked spam still appears on the mesh, "
                            "this may be why; the leak count on the Messages page shows it.")
        fix = self.openhop_speed_fix()
        hint = fix_hint("speed")
        if fix is False and hint and lag is not None and lag >= c.get("lag_warn_seconds", 30):
            # Only worth doing when openHop is actually falling behind; most repeaters keep up without it.
            cmd = fix_command("speed")
            if cmd:
                commands[len(warnings)] = cmd
                warnings.append("openHop's speed fix isn't in place, and it would help openHop keep up. Run this on the "
                                "Pi (or whichever computer runs openHop); it keeps a backup and can be undone.")
            else:
                warnings.append("openHop's speed fix isn't in place (an openHop upgrade puts the old setting back), and it "
                                f"would help openHop keep up. To apply it, {hint}")
        quiet = c.get("quiet_warn_minutes", 20) * 60
        if self.heard_at and self.last_error is None and now - self.heard_at > quiet and now - self.started > quiet:
            warnings.append(f"openHop hasn't reported any new packets for {round((now - self.heard_at) / 60)} minutes. "
                            "If its own packet list has stopped too, its radio may have stopped receiving: "
                            + ("restart openHop's container." if IN_DOCKER else
                               "restart openHop (sudo systemctl restart openhop-repeater)."))
        radio = self.radio_failing(now)
        if radio:
            problems.append(f"openHop's radio isn't transmitting: {radio} sends failed in the last 15 minutes and none "
                            "got out. Messages from your own companion won't leave the repeater, and nothing is "
                            "being repeated. If the radio is a USB board, it has probably dropped off the Pi: check "
                            "the cable and the power supply (a weak supply often makes USB radios disconnect), then "
                            + ("restart openHop's container." if IN_DOCKER else
                               "restart openHop (sudo systemctl restart openhop-repeater)."))
        power = self.power_status(now)
        if power and power["now"]:
            warnings.append("The Pi's power is too low right now (under-voltage). That makes USB devices drop off and "
                            "transmits fail, so check the power supply first: use the official 5.1 V 3 A supply, "
                            "a short good-quality USB cable, or a powered USB hub for the radio and any SDR dongle.")
        elif power and power["since_boot"]:
            warnings.append("The Pi's power dipped too low at some point since it booted. Radio drop-outs and failed "
                            "transmits can come from that, so check the power supply if they keep happening.")
        failed, sent = self.send_counts(now)
        if not radio and failed >= 3 and failed * 5 >= failed + sent:
            warnings.append(f"{failed} of {failed + sent} transmits failed in the last 15 minutes, though some got out. "
                            "Messages from your companion and some relayed packets are being lost. Check the Pi's power "
                            "and the radio's USB cable, and see if the radio is busy with interference.")
        try:
            _ = self.undo_salt   # reads the secret now, so a lost one shows up without waiting for the next answer
        except Exception:
            pass
        if self.__dict__.get("_undo_salt_unsaved"):
            warnings.append("SpamGuard could not save the secret that goes with your saved answers, so it is using an older, weaker key. "
                            "Answers kept under an earlier secret can't be taken back from the page. Check that the folder next to the "
                            "saved data is writable by SpamGuard.")
        lost = getattr(self, "undo_lost_at", 0)
        if lost and now - lost < self.UNDO_DAYS * 86400:
            warnings.append("The secret that goes with your saved answers was missing or changed, so answers given before "
                            f"{time.strftime('%d %b', time.localtime(lost))} can't be taken back from the page (answers given since can). "
                            "If you restored a backup, restore the file next to the saved data that ends in .undo-salt too, or load a SpamGuard backup file under Settings, Backup and reset. "
                            "This message goes away after 14 days.")
        if self.hops_stale:
            in_use = " and ".join(f"{z}-byte" for z in self.hop_sizes_in_use())
            warnings.append(f"{self.hops_stale} route block(s) were learnt from shorter hops than the mesh is using now "
                            f"({in_use} hops). They stay off until that route is seen again at a size in use.")
        if self.hops_narrowed:
            warnings.append(f"{self.hops_narrowed} route block(s) were not written in their shorter form, because another "
                            "repeater this one has heard starts with the same bytes and would have been blocked too. "
                            "They still apply to the longer hops they were learnt from.")
        if self.hops_shared:
            warnings.append(f"{self.hops_shared} route block(s) are on a 1-byte hop that more than one repeater heard here "
                            "uses, so they may also stop traffic through those other repeaters. Blocks learnt from "
                            "2-byte hops don't have this problem.")
        if self.rules_expected is not None and self.rules_seen is not None and self.rules_seen != self.rules_expected:
            warnings.append("openHop's rules don't match SpamGuard's. They will be put back within a minute.")
        if openhop_state and openhop_state not in ("active", "reloading", "activating"):
            problems.append(f"The openHop repeater service is {openhop_state}.")
        if sysr.get("temp_c", 0) >= 80:
            problems.append(f"The Pi is very hot ({sysr['temp_c']} °C) and may be slowing down.")
        elif sysr.get("temp_c", 0) >= 70:
            warnings.append(f"The Pi is running warm ({sysr['temp_c']} °C).")
        if sysr.get("disk_free_mb", 10 ** 6) < 200:
            warnings.append(f"Only {sysr['disk_free_mb']} MB of disk space left.")
        if sysr.get("mem_avail_pct", 100) < 10:
            warnings.append(f"The Pi is low on memory ({sysr['mem_avail_pct']}% free).")
        if self.poll_ms and self.poll_ms > c["poll_seconds"] * 1000:
            warnings.append(f"Each check is taking {self.poll_ms / 1000:.1f} s, longer than the {c['poll_seconds']} s interval.")
        if errors_hour >= 20:
            warnings.append(f"{errors_hour} errors talking to openHop in the last hour.")
        for stage, f in sorted((getattr(self, "stage_errors", None) or {}).items()):
            if now - f["ts"] < 900:
                (problems if stage == "Spam detection" else warnings).append(
                    f"{stage} hit an error; the other checks keep running. Details are in the log.")
        if not watchdog and restarts is not None and install_kind() == "normal":
            warnings.append("Automatic restart-on-hang is not active. Re-run the installer to enable it.")
        state = "bad" if problems else ("warn" if warnings else "ok")
        return {"state": state, "problems": problems, "warnings": warnings, "engine_off": bool(getattr(self, "engine_off", False)),
                "commands": [commands.get(i) for i in range(len(warnings))],
                "uptime": round(now - self.started), "restarts": int(restarts) if (restarts or "").isdigit() else None,
                "watchdog": watchdog, "last_check": self.loop_beat, "checks": self.loop_count,
                "check_ms": self.poll_ms, "openhop_ms": self.openhop_ms, "openhop_service": openhop_state,
                "openhop_ok": self.last_error is None and self.last_poll_ok is not None,
                "rules_expected": self.rules_expected, "rules_seen": self.rules_seen, "self_heals": self.self_heals,
                "live_feed": self.live.get("state"), "live_packets": self.live.get("packets", 0),
                "errors_hour": errors_hour, "last_error": self.last_error,
                "undo_secret": {"saved": not self.__dict__.get("_undo_salt_unsaved"),
                                "lost_at": getattr(self, "undo_lost_at", 0) or None},
                "last_heard": self.last_packet_ts, "openhop_lag_s": None if lag is None else round(lag),
                "openhop_speed_fix": fix, "openhop_rulecheck_fix": rfix, "openhop_fixed_in": OPENHOP_FIXED_IN,
                "kind": install_kind(), "last_sync": self.last_sync, "last_save": self._last_save or None,
                "status_ms": getattr(self, "status_ms", None), "evidence_mb": self._evidence_mb(),
                "save_failures": getattr(self, "_save_failures", 0), "state_bytes": getattr(self, "state_bytes", None),
                "save_ms": getattr(self, "save_ms", None), "sync_ms": getattr(self, "sync_ms", None), "restored_from_backup": bool(getattr(self, "_restored_from_backup", False)),
                "jobs_failing": sorted(k for k, f in (getattr(self, "task_fails", None) or {}).items() if f["n"] >= 5),
                "released_week": sum(1 for k, v in self.labels.items() if v == "not_spam" and float(self.label_at.get(k) or 0) > now - 7 * 86400),
                "can_apply_fix": install_kind() == "normal"
                and os.path.exists("/etc/systemd/system/openhop-spamguard-update.path"),
                "fresh": self.freshness(now), **sysr}

    DIAG_HEALTH = ("check_ms", "cpus", "disk_free_mb", "engine_off", "errors_hour", "evidence_mb", "jobs_failing", "kind",
                   "live_feed", "load", "mem_avail_pct", "openhop_lag_s", "openhop_ms", "openhop_ok", "openhop_service",
                   "pi_uptime", "released_week", "restarts", "restored_from_backup", "rss_mb", "rules_expected",
                   "rules_seen", "save_failures", "save_ms", "self_heals", "state", "state_bytes", "status_ms", "sync_ms",
                   "uptime", "watchdog")

    def diagnostics(self) -> dict:
        """What someone helping you needs, with nothing that identifies the mesh or its people: no names, messages,
        keys, channel names, routes, locations or addresses. Settings that hold text or lists show only whether
        they are set. Shown to you in full before you save it."""
        now = time.time()
        c = self.cfg
        with self.lock:
            svc = self.health()
            prot = self.protection(svc)

            def val(k, v):
                m = META_BY_KEY.get(k) or {}
                if isinstance(v, bool) or isinstance(v, (int, float)) or m.get("type") == "choice":
                    return v
                if isinstance(v, (list, tuple, set, dict)):
                    return f"{len(v)} entries"
                return "(set)" if v else "(empty)"
            hist = []
            for h in list(self.settings_history)[:50]:
                k = h.get("key")
                plain = k in ("mode", "paused", "level") or (META_BY_KEY.get(k) or {}).get("type") in ("bool", "int", "float", "choice")
                hist.append({"ts": h.get("ts"), "setting": h.get("label"), "by": h.get("by") if not str(h.get("by", "")).startswith("Profile")
                             else "A profile", "old": h.get("old") if plain else "(changed)", "new": h.get("new") if plain else "(changed)"})
            return {
                "schema": DIAG_SCHEMA,
                "made": time.strftime("%Y-%m-%d %H:%M:%S %Z", time.localtime(now)),
                "spamguard": VERSION, "floodguard": FLOODGUARD_VERSION, "install": install_kind(),
                "python": sys.version.split()[0], "machine": platform.machine(),
                "mode": c["mode"], "paused": bool(c.get("paused")), "level": c.get("level"),
                "openhop_mode": self.oh_mode_now(),
                "settings": {m["key"]: val(m["key"], c.get(m["key"])) for m in SETTINGS_META},
                "counts": {"channels_read": len(c["channels"]), "channels_private": len(self.private_channels()),
                           "channels_count_only": len(self.watch_channels),
                           "channels_bot_safe": len(self.botsafe_channels), "blocks": len(self.blocks),
                           "known_people": len(self.known_list()), "messages_in_memory": len(self.events),
                           "channels_heard": len(self.chan_heard)},
                "health": {k: svc.get(k) for k in self.DIAG_HEALTH if k in svc},
                "problems": len(svc.get("problems") or []), "warnings": len(svc.get("warnings") or []),
                # what they say, cut short: SpamGuard's own wording, so nothing personal
                "problem_text": [str(x)[:160] for x in svc.get("problems") or []][:5],
                "warning_text": [str(x)[:160] for x in svc.get("warnings") or []][:5],
                "freshness": [{k: f[k] for k in ("part", "age_s", "state")} for f in svc.get("fresh") or []],
                "protection": {"state": prot["state"], "parts": [{"part": p["part"], "state": p["state"]} for p in prot["parts"]]},
                # FloodGuard's own state: what it learnt and from how much, and whether a limit is on (counts only)
                "floodguard_state": (lambda g: {k: g.get(k) for k in ("learning", "relearning", "acting", "learnt", "learnt_at",
                                                                      "learn_sample", "auto", "limit", "since", "peak", "episodes",
                                                                      "reach", "stopped_24h", "stopped_7d", "unscoped", "advert")})(self.fg_status()),
                "settings_changes": hist,
            }

    def freshness(self, now: Optional[float] = None) -> list[dict]:
        """When each part last did its job, oldest worry first on the page: packets, checks, neighbours, radio,
        rules, saves. 'due' is how long each may go quiet before it's worth a look."""
        now = now or time.time()
        c = self.cfg
        nf_last = max((ts for ts, _v in list(self.nf)[-20:]), default=None) if self.nf else None
        parts = [("packets", "Packets heard from openHop", getattr(self, "heard_at", None), c.get("quiet_warn_minutes", 20) * 60),
                 ("check", "SpamGuard's own check", self.loop_beat, max(30, c["poll_seconds"] * 3 + 20)),
                 ("neighbours", "Neighbour list", getattr(self, "neighbours_ok", None), 1800),
                 ("radio", "Radio noise reading", nf_last if c.get("interference_watch", True) else None, 900),
                 ("rules", "Rules confirmed in openHop", getattr(self, "rules_confirmed", None), RULES_CONFIRM_DUE),
                 ("ohmode", "openHop's mode read", getattr(self, "oh_mode_ok", None), OH_MODE_DUE),
                 ("sync", "Rules last written", self.last_sync, None),
                 ("save", "Data saved to the SD card", self._last_save or None, self.SAVE_EVERY * 2 + 120)]
        out = []
        for key, label, ts, due in parts:
            age = None if ts is None else max(0, round(now - ts))
            state = "none" if ts is None else ("late" if due and age > due else "ok")
            out.append({"part": key, "label": label, "ts": ts, "age_s": age, "state": state})
        return out

    def protection(self, svc: Optional[dict] = None) -> dict:
        """Am I protected right now? One line for the Overview, with the parts that decide it."""
        now = time.time()
        c = self.cfg
        svc = svc or self.health()
        fg = self.fg_status()
        stale = max(30, c["poll_seconds"] * 3 + 20)
        checking = self.loop_beat is not None and now - self.loop_beat <= stale
        oh_ok = bool(svc.get("openhop_ok")) and not (self.openhop_down_since and now - self.openhop_down_since > 120)
        rules_ok = None if self.rules_expected is None or self.rules_seen is None else self.rules_seen == self.rules_expected
        conf = getattr(self, "rules_confirmed", None)
        ohm = self.oh_mode_now()
        overdue = rules_ok is True and (conf is None or now - conf > RULES_CONFIRM_DUE)
        parts = [
            {"part": "mode", "label": "Mode",
             "state": "bad" if c.get("paused") else ("ok" if c["mode"] == "protect" else "warn"),
             "text": "Paused" if c.get("paused") else ("Protect" if c["mode"] == "protect" else "Monitor only, nothing is stopped")},
            {"part": "openhop", "label": "openHop",
             "state": "bad" if not oh_ok or getattr(self, "engine_off", False) else "ok",
             "text": ("Rule engine switched off" if getattr(self, "engine_off", False) else
                      "Connected" if oh_ok else "Not answering")},
            {"part": "check", "label": "Checking", "state": "ok" if checking else "bad", "ts": self.loop_beat,
             "text": "Running" if checking else "Stopped"},
            {"part": "rules", "label": "Rules in openHop", "ts": conf,
             "state": "warn" if overdue else ("none" if rules_ok and not self.rules_seen else "ok") if rules_ok
             else ("warn" if rules_ok is False else "none"),
             "text": ("Not confirmed lately" if overdue else ("None in place" if not self.rules_seen else
                      f"{self.rules_seen} confirmed") if rules_ok else
                      "Being put back" if rules_ok is False else "Not checked yet")},
            {"part": "sync", "label": "Last written", "ts": self.last_sync, "state": "ok" if self.last_sync else "none",
             "text": "" if self.last_sync else "Not yet"},
            {"part": "repeating", "label": "openHop repeating", "ts": getattr(self, "oh_mode_ok", None),
             "state": {"forward": "ok", "monitor": "warn", "no_tx": "warn"}.get(ohm or "", "none"),
             "text": {"forward": "Yes", "monitor": "No, openHop is on Monitor", "no_tx": "No, openHop is on No TX"}
             .get(ohm or "", "Not known lately" if self.oh_mode else "Not known yet")},
            {"part": "floodguard", "label": "FloodGuard",
             "state": ("off" if not fg["enabled"] else "info" if fg["learning"] else "ok" if fg["acting"] else "info"),
             "text": ("Off" if not fg["enabled"] else "Learning, counting only" if fg["learning"] else
                      "Acting on floods" if fg["acting"] else "Counting only")},
        ]
        if any(p["state"] == "bad" for p in parts if p["part"] in ("openhop", "check")) or c.get("paused") \
                or getattr(self, "engine_off", False):
            state, line = "bad", "Not protected right now"
        elif ohm in ("monitor", "no_tx"):
            state, line = "idle", "openHop isn't repeating, so there's nothing to stop"
        elif c["mode"] != "protect":
            state, line = "watch", "Watching only: spam is marked but not stopped"
        elif rules_ok is False or overdue:
            state, line = "partly", ("Protected, but openHop's rules haven't been confirmed lately" if overdue
                                     else "Protected, with something to look at")
        else:
            state, line = "ok", "Protected"
        why = next((p["label"] + ": " + p["text"] for p in parts if p["state"] == "bad"), None)
        return {"state": state, "line": line, "why": why, "parts": parts}

    def _evidence_mb(self) -> Optional[float]:
        if self.evidence is None:
            return None
        try:
            return round(sum(os.path.getsize(f) for f in self.evidence.files()) / 1e6, 1)
        except OSError:
            return None

    # ---- updates from GitHub (only installed when asked) ----
    @staticmethod
    def _vtuple(v: str) -> tuple:
        return tuple(int(x) for x in re.findall(r"\d+", v or "")[:4])

    def _repo(self) -> str:
        r = str(self.cfg.get("update_repo") or UPDATE_REPO).strip()
        return r if re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", r) and "__" not in r else ""

    def check_update(self) -> dict:
        """Ask GitHub for the newest release. Only ever reads; installing is a separate, manual step."""
        info = dict(self.update_info)
        repo = self._repo()
        info["checked"] = time.time()
        if not repo:
            info["error"] = "No update source is set (update_repo in the config file)."
            self.update_info = info
            return info
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                     headers={"Accept": "application/vnd.github+json",
                                              "User-Agent": f"openhop-spamguard/{VERSION}"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                rel = json.loads(r.read().decode("utf-8", "replace"))
            info.update({"latest": str(rel.get("tag_name") or "").lstrip("v") or None,
                         "notes": str(rel.get("body") or "")[:4000], "url": str(rel.get("html_url") or ""),
                         "error": None, "published": self._release_ts(rel.get("published_at"))})
        except urllib.error.HTTPError as e:
            if e.code == 404:  # no GitHub "release" made yet: fall back to the newest version tag
                try:
                    treq = urllib.request.Request(f"https://api.github.com/repos/{repo}/tags?per_page=100",
                                                  headers={"Accept": "application/vnd.github+json",
                                                           "User-Agent": f"openhop-spamguard/{VERSION}"})
                    with urllib.request.urlopen(treq, timeout=15) as r:
                        tags = [t.get("name", "") for t in json.loads(r.read().decode("utf-8", "replace"))]
                    tags = [t for t in tags if re.fullmatch(r"v?\d+(\.\d+){1,3}", t)]
                    if tags:
                        best = max(tags, key=self._vtuple)
                        info.update({"latest": best.lstrip("v"), "notes": "", "error": None,
                                     "url": f"https://github.com/{repo}/blob/{best}/CHANGELOG.md"})
                    else:
                        info["error"] = "No versions published yet."
                except Exception:
                    info["error"] = "No versions published yet."
            else:
                # 403/429: GitHub allows 60 API calls an hour per internet address (shared by everyone
                # behind the same router or mobile network). The ordinary release page has no such limit.
                info.update(self._latest_from_web(repo, f"GitHub answered HTTP {e.code}."))
        except Exception:
            info.update(self._latest_from_web(repo, "Couldn't reach GitHub (is the Pi online?)."))
        if info.get("latest") and info.get("latest") != (self.update_info.get("seen") or {}).get("version"):
            info["seen"] = {"version": info["latest"], "ts": time.time()}   # when this version was first noticed
        self.update_info = info
        return info

    @staticmethod
    def _release_ts(v) -> Optional[float]:
        try:
            return datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _latest_from_web(repo: str, error: str) -> dict:
        """github.com/<repo>/releases/latest redirects to the newest release's page."""
        try:
            req = urllib.request.Request(f"https://github.com/{repo}/releases/latest", method="HEAD",
                                         headers={"User-Agent": f"openhop-spamguard/{VERSION}"})
            with urllib.request.urlopen(req, timeout=15) as r:
                final = r.geturl()
            m = re.search(r"/releases/tag/v?(\d+(?:\.\d+){1,3})$", final)
            if m:
                return {"latest": m.group(1), "notes": "", "url": final, "error": None}
        except Exception:
            pass
        return {"error": error}

    COUNT_EVERY = 86400

    def _maybe_count(self):
        """Once a day, fetch the newest release's checksum list and throw it away. GitHub counts downloads of a
        release file, which is the only way the developer can see roughly how many repeaters run SpamGuard.
        Nothing is sent: no name, key, location or identifier. Off with its own setting, and off whenever
        looking for new versions is set to only when you press Check."""
        c = self.cfg
        now = time.time()
        if not c.get("count_install", True) or c.get("update_check", "daily") != "daily" or not self._repo() \
                or now - self.started < 300 or now - float(self.count_ping or 0) < self.COUNT_EVERY:
            return
        self.count_ping = now
        self._important = True
        url = f"https://github.com/{self._repo()}/releases/latest/download/SHA256SUMS"

        def go():
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "openhop-spamguard"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    r.read(65536)
            except Exception as e:   # being counted never matters to how SpamGuard works
                log.debug("count ping failed: %s", e)
        threading.Thread(target=go, daemon=True, name="count").start()

    AUTO_UPDATE_WAIT = 2 * 3600    # a new version must have been out this long before it installs by itself
    AUTO_UPDATE_EVERY = 6 * 3600   # how often to look while automatic updates are on
    AUTO_UPDATE_RETRY = 86400      # a version that failed to install by itself three times is tried again after a day
    AUTO_UPDATE_TRIES = 3          # tries in a row before that, AUTO_UPDATE_GAP apart
    AUTO_UPDATE_GAP = 1200

    def _maybe_check_update(self):
        # Turning off "Look for new versions" stops all contact with GitHub except when you press a button,
        # so automatic updates wait while it is off.
        auto = bool(self.cfg.get("auto_update")) and self.cfg.get("update_check", "daily") == "daily"
        if auto:
            self._maybe_auto_update()
        if self.cfg.get("update_check", "daily") != "daily" or self._update_checking:
            return
        last = self.update_info.get("checked")
        if (last and time.time() - last < (self.AUTO_UPDATE_EVERY if auto else 86400)) or time.time() - self.started < 120:
            return
        self._update_checking = True

        def go():
            try:
                self.check_update()
            finally:
                self._update_checking = False
        threading.Thread(target=go, daemon=True).start()

    def auto_update_due(self, now: Optional[float] = None) -> Optional[str]:
        """The version to install by itself now, if any: automatic updates on, a newer version that has been out a
        while (so a faulty release can be withdrawn first), this install able to update itself, and that version
        not already tried in the last day."""
        now = now or time.time()
        i = self.update_info
        latest = i.get("latest")
        if not self.cfg.get("auto_update") or self.cfg.get("update_check", "daily") != "daily" \
                or not latest or self._vtuple(latest) <= self._vtuple(VERSION):
            return None
        if managed_update() or not (IN_PLUGIN or os.path.exists("/etc/systemd/system/openhop-spamguard-update.path")):
            return None
        out_since = i.get("published") or (i.get("seen") or {}).get("ts")
        if not out_since or now - float(out_since) < self.AUTO_UPDATE_WAIT:
            return None
        t = self.auto_update_tried
        if t.get("version") == latest:
            tries = int(t.get("tries") or 1)
            wait = self.AUTO_UPDATE_RETRY if tries >= self.AUTO_UPDATE_TRIES else self.AUTO_UPDATE_GAP
            if now - float(t.get("ts") or 0) < wait:
                return None
        if (getattr(self, "plugin_update", None) or {}).get("state") == "running":
            return None
        return latest

    def _maybe_auto_update(self):
        want = self.auto_update_due()
        if not want:
            return
        t = self.auto_update_tried
        tries = int(t.get("tries") or 0) + 1 if t.get("version") == want else 1
        if tries > self.AUTO_UPDATE_TRIES:
            tries = 1   # a day has passed since the last round of tries
        self.auto_update_tried = {"version": want, "ts": time.time(), "tries": tries}
        self._save_state(force=True)
        self.note(f"Installing version {want} automatically (automatic updates are on"
                  + (f", try {tries} of {self.AUTO_UPDATE_TRIES}" if tries > 1 else "") + ")")
        try:
            self.update_action("install_update", {"version": want, "auto": True})
        except Exception as e:
            self.note(f"Automatic update to {want} didn't start: {e}")

    # ---- progress shown while an update installs ----
    # Stage words in the installer's output, and how far through the update each one means (a guide, not
    # a measurement: openHop doesn't say how many steps there will be).
    UPDATE_STAGES = (("collecting", 38), ("downloading", 46), ("building wheel", 55),
                     ("installing collected packages", 72), ("successfully installed", 86))

    @staticmethod
    def clean_output_line(raw: Any) -> str:
        """One line of installer output made safe to show: no escape codes or control characters."""
        t = re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]", "", str(raw or ""))
        t = re.sub(r"[\x00-\x1f\x7f]+", " ", t)
        return re.sub(r"\s+", " ", t).strip()[:140]

    def _update_step(self, message: Optional[str] = None, pct: Optional[float] = None,
                     line: Optional[str] = None, state: str = "running"):
        """Record how far the update has got. The percentage only ever goes up; the last two lines of the
        installer's output are kept."""
        cur = dict(getattr(self, "plugin_update", None) or {})
        lines = list(cur.get("lines") or [])
        line = self.clean_output_line(line) if line else ""
        if line:
            lines = (lines + [line])[-2:]
        done = int(cur.get("pct") or 0)
        if pct is not None:
            done = max(done, int(pct))
        self.plugin_update = {"state": state, "ts": time.time(),
                              "message": cur.get("message", "") if message is None else message,
                              "pct": min(done, 99 if state == "running" else 100), "lines": lines,
                              "version": cur.get("version"), "auto": cur.get("auto")}
        if state == "failed" and cur.get("state") != "failed":
            why = self.plugin_update["message"] or "no reason given"
            self.note(f"Update to v{cur.get('version') or '?'} didn't finish"
                      + (" (automatic)" if cur.get("auto") else "") + f": {why}"
                      + (" It is tried again by itself shortly." if cur.get("auto") else ""))

    def _on_install_line(self, raw: Any):
        line = self.clean_output_line(raw)
        if not line:
            return
        self._install_lines = getattr(self, "_install_lines", 0) + 1
        low = line.lower()
        pct = min(36 + self._install_lines // 3, 70)       # creeps up while pip works through its steps
        for word, at in self.UPDATE_STAGES:
            if word in low:
                pct = max(pct, at)
        self._update_step(pct=pct, line=line)

    def _follow_install_progress(self, stop: threading.Event):
        """Read openHop's live feed of the plugin install (its /api/plugins/progress stream) and keep the
        last lines of it. Reconnects until the upload has finished; it never changes anything in openHop."""
        seen, fresh = 0, "&fresh=1"
        while not stop.is_set():
            try:
                req = urllib.request.Request(
                    self.cfg["openhop_url"].rstrip("/") + f"/api/plugins/progress?id={PLUGIN_ID}&since={seen}{fresh}")
                if self.cfg.get("api_key"):
                    req.add_header("X-API-Key", self.cfg["api_key"])
                with urllib.request.urlopen(req, timeout=20) as r:
                    for raw in r:
                        if stop.is_set():
                            return
                        raw = raw.decode("utf-8", "replace").strip()
                        if not raw.startswith("data:"):
                            continue
                        ev = json.loads(raw[5:])
                        if ev.get("type") == "line":
                            seen += 1
                            self._on_install_line(ev.get("line"))
                        elif ev.get("type") == "done" and ev.get("state") in ("complete", "error"):
                            return
            except Exception as e:
                log.debug("install progress feed: %s", e)
            fresh = ""
            stop.wait(1.0)

    PREFLIGHT_NETWORK = ("retrying", "could not fetch url", "failed to establish", "connection", "temporary failure",
                         "name or service not known", "timed out", "ssl", "proxy")

    def plugin_preflight(self, wheel: bytes) -> Optional[str]:
        """Before openHop removes the running version: will the new version's libraries install from ready-made
        builds on this machine? When the newest version of one only comes as source code, openHop would compile
        it, which on a small Pi can take longer than openHop waits and leave SpamGuard uninstalled. Returns a
        plain-language reason, or None when all is well or it can't tell (no network, no pip), so only a clear
        answer ever stops an update."""
        import zipfile
        import tempfile
        import io
        try:
            with zipfile.ZipFile(io.BytesIO(wheel)) as z:
                meta = next((n for n in z.namelist() if n.endswith(".dist-info/METADATA")), None)
                text = z.read(meta).decode("utf-8", "replace") if meta else ""
        except Exception:
            return None
        reqs = [m.group(1).strip() for m in re.finditer(r"(?m)^Requires-Dist:\s*([^;\r\n]+?)\s*$", text)]
        if not reqs:
            return None
        names = ", ".join(sorted({re.split(r"[<>=!~ \[]", q, maxsplit=1)[0] for q in reqs}))
        # Ask pip for exactly what openHop's install would fetch: the newest version of each library. A new
        # release often comes out as source code first, with ready-made builds for small machines following
        # a day or so later; only the newest version counts, since that is the one openHop would compile.
        tmp = tempfile.mkdtemp(prefix="spamguard-preflight-")
        try:
            try:
                r = subprocess.run([sys.executable, "-m", "pip", "download", "--no-deps",
                                    "--disable-pip-version-check", "--retries", "1", "--timeout", "15", "-d", tmp, *reqs],
                                   capture_output=True, text=True, timeout=300)
            except (subprocess.TimeoutExpired, OSError):
                return None
            got = os.listdir(tmp) if os.path.isdir(tmp) else []
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        out = ((r.stdout or "") + (r.stderr or "")).lower()
        if r.returncode != 0:
            if any(w in out for w in self.PREFLIGHT_NETWORK) or "no matching distribution" not in out:
                return None
            return ("Update stopped before anything was changed. This machine can't get one of SpamGuard's "
                    f"libraries ({names}), so openHop couldn't install the new version. Press Update anyway if "
                    "you'd rather try, or install the plugin file from openHop's Plugins page.")
        source = sorted({re.split(r"-\d", f, maxsplit=1)[0] for f in got if not f.endswith(".whl")})
        if not source:
            return None
        return ("Update stopped before anything was changed. A new version of " + ", ".join(source) + " (one of "
                "SpamGuard's libraries) has come out without a ready-made build for this machine yet, so openHop "
                "would have to compile it. On a small Pi that can take longer than openHop waits and leave "
                "SpamGuard uninstalled. Ready-made builds usually follow within a day, so try again tomorrow, or "
                "press Update anyway if you'd rather wait for the compile.")

    def _check_release_file(self, version: str, name: str, data: bytes) -> None:
        """A file downloaded from a GitHub release must match that release's published checksum list, or it
        isn't installed. (A download from a plugin_wheel_url you set in the config is yours to vouch for.)"""
        url = f"https://github.com/{self._repo()}/releases/download/v{version.lstrip('v')}/SHA256SUMS"
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                sums = r.read(1_000_000).decode("utf-8", "replace")
        except Exception as e:
            raise ValueError(f"Couldn't get the release's checksum list to check the download ({e})") from None
        want = {ln.split()[-1].lstrip("*"): ln.split()[0].lower() for ln in sums.splitlines() if len(ln.split()) >= 2}
        if name not in want:
            raise ValueError(f"The release's checksum list doesn't include {name}, so it wasn't installed")
        if hashlib.sha256(data).hexdigest() != want[name]:
            raise ValueError(f"The download of {name} doesn't match the release's checksum, so it wasn't installed")

    RELEASE_WORKFLOW = ".github/workflows/release.yml"

    def _sigstore_root(self) -> Optional[dict]:
        """Sigstore's published keys, for a build record signed with keys newer than those built in. Read at most
        once a day; None if Sigstore can't be reached."""
        got = getattr(self, "_sigstore_cache", None)
        if got and time.time() - got[0] < 86400:
            return got[1]
        try:
            trust, keep = fetch_sigstore_root(seen=self.sigstore_seen)
            self.sigstore_seen = keep   # so older files can't be passed off later
            self._important = True
        except Exception as e:
            log.warning("Couldn't read Sigstore's published keys: %s", e)
            trust = None
        self._sigstore_cache = (time.time(), trust)
        return trust

    def _check_build_attestation(self, name: str, data: bytes) -> None:
        """Before installing, ask GitHub for the build attestation of this exact file and check it: a provenance
        record naming the file's checksum and this project's release workflow, signed with a certificate from
        Sigstore's certificate authority and recorded in its public log (attestation_ok). A file someone uploaded
        by hand, or changed, has none and isn't installed."""
        digest = hashlib.sha256(data).hexdigest()
        repo = self._repo()
        url = f"https://api.github.com/repos/{repo}/attestations/sha256:{digest}"
        req = urllib.request.Request(url, headers={"User-Agent": "SpamGuard-updater", "Accept": "application/vnd.github+json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                got = json.loads(r.read(4_000_000).decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise ValueError(f"GitHub has no build record for {name}, so it wasn't installed") from None
            raise ValueError(f"Couldn't check the build record with GitHub (HTTP {e.code}); it is tried again later") from None
        except Exception as e:
            raise ValueError(f"Couldn't check the build record with GitHub ({e}); it is tried again later") from None
        if attestation_ok(got, digest, repo, self.RELEASE_WORKFLOW, more=self._sigstore_root):
            return
        raise ValueError(f"The build record for {name} didn't check out, so it wasn't installed")

    def start_plugin_update(self, want: str, force: bool = False, auto: bool = False) -> dict:
        """As an openHop plugin: fetch the new version's plugin file, hand it to openHop, and ask openHop to
        restart SpamGuard on it. Settings and everything learnt stay in the plugin's data folder."""
        if (getattr(self, "plugin_update", None) or {}).get("state") == "running":
            return {"ok": True, "message": "Already updating."}
        self._install_lines = 0
        self.plugin_update = {"state": "running", "message": f"Getting version {want}...", "ts": time.time(),
                              "pct": 2, "lines": [], "version": want, "auto": auto}

        def work():
            stop = threading.Event()
            try:
                name = f"openhop_spamguard-{plugin_version(want)}-py3-none-any.whl"
                url = (self.cfg.get("plugin_wheel_url") or
                       f"https://github.com/{self._repo()}/releases/download/v{{version}}/{{name}}")
                with urllib.request.urlopen(url.format(version=want, name=name), timeout=120) as r:
                    total = int(r.headers.get("Content-Length") or 0)
                    buf = bytearray()
                    while True:
                        chunk = r.read(65536)
                        if not chunk:
                            break
                        buf += chunk
                        if total:
                            self._update_step(pct=3 + 30 * len(buf) / total)
                    wheel = bytes(buf)
                if not self.cfg.get("plugin_wheel_url"):
                    self._check_release_file(want, name, wheel)
                    if self.cfg.get("plugin_verify_build", True):
                        self._update_step("Checking GitHub's build record for this version...", pct=33)
                        self._check_build_attestation(name, wheel)
                if not force and self.cfg.get("plugin_preflight", True):
                    self._update_step("Checking the update can install on this machine...", pct=34)
                    why = self.plugin_preflight(wheel)
                    if why:
                        self._update_step(why, state="failed")
                        self.plugin_update["can_force"] = True
                        log.warning("Plugin update to %s not started: %s", want, why)
                        return
                self._update_step("openHop is installing the new version (this can take a minute)...", pct=35)
                threading.Thread(target=self._follow_install_progress, args=(stop,), daemon=True,
                                 name="install-progress").start()
                try:
                    self._upload_wheel(name, wheel)
                finally:
                    stop.set()
                self._update_step(f"Restarting on version {want}; this page reconnects by itself.", pct=90)
                self._save_state(force=True)
                self._plugin_api("POST", "/api/plugins/restart", {"id": PLUGIN_ID}, timeout=30)
            except Exception as e:
                stop.set()
                # A restart that cut our own request short is the update working, not failing.
                if not isinstance(e, (ConnectionError, TimeoutError, socket.timeout, urllib.error.URLError)) \
                        or self.plugin_update.get("message", "").startswith("Getting"):
                    self._update_step(f"Update failed: {str(e)[:200]}", state="failed")
                    log.error("Plugin update failed: %s", e)
        threading.Thread(target=work, daemon=True, name="plugin-update").start()
        if not auto:
            self.note(f"Update to v{want} requested from the web page")
        return {"ok": True, "message": f"Updating to v{want}. SpamGuard restarts in a minute or two; this page reconnects by itself."}

    def update_status(self) -> dict:
        if IN_PLUGIN:
            return dict(getattr(self, "plugin_update", None) or {})
        folder = os.path.dirname(self.cfg.get("state_file") or DEFAULT_CONFIG["state_file"])
        out = {}
        try:
            with open(os.path.join(folder, "update-status.json")) as f:
                out = json.load(f)
        except Exception:
            pass
        out["requested"] = os.path.exists(os.path.join(folder, "update-request"))
        return out

    def set_forget_status(self) -> dict:
        """What "Look after itself" would turn on: the settings that act without asking, so a repeater can be left
        alone. Automatic updates only where SpamGuard can update itself and looks for new versions."""
        c = self.cfg
        can_update = bool((IN_PLUGIN or os.path.exists("/etc/systemd/system/openhop-spamguard-update.path"))
                          and c.get("update_check", "daily") == "daily" and not managed_update())
        # The evidence log is what the daily level suggestion is worked out from, so Auto level needs it.
        want = {"auto_protect": True, "level_auto": True, "level_auto_early": True, "evidence_log": True, "route_auto": True}
        if can_update:
            want["auto_update"] = True
        missing = [k for k, v in want.items() if bool(c.get(k)) != v]
        return {"on": not missing, "missing": missing, "turn_on": {**want, "set_forget_prompt": False}, "can_update": can_update,
                "offer": bool(c.get("set_forget_prompt", True)) and bool(missing) and not c.get("paused")}

    def update_summary(self) -> dict:
        i = self.update_info
        latest = i.get("latest")
        return {"current": VERSION, "latest": latest, "notes": i.get("notes"), "url": i.get("url"),
                "checked": i.get("checked"), "error": i.get("error"), "repo": self._repo(),
                "available": bool(latest) and self._vtuple(latest) > self._vtuple(VERSION),
                "auto_check": self.cfg.get("update_check", "daily") == "daily",
                "auto_update": bool(self.cfg.get("auto_update")),
                "auto_update_prompt": bool(self.cfg.get("auto_update_prompt", True)),
                "count_install": bool(self.cfg.get("count_install", True)) and self.cfg.get("update_check", "daily") == "daily",
                "installer_ready": IN_PLUGIN or os.path.exists("/etc/systemd/system/openhop-spamguard-update.path"),
                "docker": IN_DOCKER, "docker_update": DOCKER_UPDATE, "plugin": IN_PLUGIN,
                "managed_update": managed_update(),
                "status": self.update_status()}

    def update_action(self, op: str, body: dict) -> dict:
        if op == "check_update":
            info = self.check_update()
            if info.get("error"):
                return {"ok": False, "message": info["error"]}
            s = self.update_summary()
            return {"ok": True, "message": f"Version {s['latest']} is available." if s["available"]
                    else f"You have the latest version ({VERSION})."}
        # install_update: hand the request to the root-owned updater (see update.sh)
        want = str(body.get("version") or self.update_info.get("latest") or "").lstrip("v")
        if not re.fullmatch(r"\d+(\.\d+){1,3}", want):
            raise ValueError("Press Check first, so SpamGuard knows which version to install.")
        vt = lambda v: tuple(int(x) for x in re.findall(r"\d+", v)[:4])   # noqa: E731
        if vt(want) < vt(VERSION):
            raise ValueError(f"The page only installs newer versions than this one ({VERSION}). To go back to an "
                             "older one, run the updater on the Pi itself.")
        if managed_update():
            raise ValueError(managed_update())
        if IN_PLUGIN:
            return self.start_plugin_update(want, force=bool(body.get("force")), auto=bool(body.get("auto")))
        if not os.path.exists("/etc/systemd/system/openhop-spamguard-update.path"):
            raise ValueError("The updater isn't set up on this Pi yet. Run the installer once by hand: sudo bash install.sh")
        folder = os.path.dirname(self.cfg.get("state_file") or DEFAULT_CONFIG["state_file"])
        tmp = os.path.join(folder, "update-request.tmp")
        with open(tmp, "w") as f:
            json.dump({"version": "v" + want, "asked": time.time()}, f)
        os.replace(tmp, os.path.join(folder, "update-request"))
        if not body.get("auto"):
            self.note(f"Update to v{want} requested from the web page")
        return {"ok": True, "message": f"Updating to v{want}. SpamGuard restarts in a minute or two; this page reconnects by itself."}

    def request_openhop_fix(self, why: str = "") -> dict:
        """Ask the root-owned updater to (re-)apply the openHop rule-check fix."""
        if install_kind() != "normal":
            hint = fix_hint("rule")
            raise ValueError(("To apply it, " + hint) if hint else
                             "openHop runs in a container here, so this fix can't be applied from outside it.")
        if not os.path.exists("/etc/systemd/system/openhop-spamguard-update.path"):
            raise ValueError("The updater isn't set up on this Pi yet. Run: sudo bash /opt/openhop_spamguard/tune-openhop.sh")
        folder = os.path.dirname(self.cfg.get("state_file") or DEFAULT_CONFIG["state_file"])
        req = os.path.join(folder, "update-request")
        if os.path.exists(req):
            return {"ok": True, "message": "Already in progress."}
        tmp = req + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"action": "openhop-fix", "asked": time.time()}, f)
        os.replace(tmp, req)
        self._fix_requested = time.time()
        self._rfix_cache = None
        self.note("Applying the openHop rule-check fix" + (f" ({why})" if why else "") + "; openHop restarts for a few seconds")
        return {"ok": True, "message": "Applying the openHop fix. openHop restarts for a few seconds."}

    def _maybe_fix_openhop(self):
        """If an openHop update has removed the rule-check fix, put it back (once an hour at most)."""
        if not self.cfg.get("openhop_autofix", True) or install_kind() != "normal":
            return
        if time.time() - getattr(self, "_fix_requested", 0) < 3600 or time.time() - self.started < 120:
            return
        if self.openhop_rulecheck_fix() is False and os.path.exists("/etc/systemd/system/openhop-spamguard-update.path"):
            try:
                self.request_openhop_fix("openHop no longer had it, probably after an openHop update")
            except Exception as e:
                log.info("Could not request the openHop fix: %s", e)
                self._fix_requested = time.time()

    def openhop_rulecheck_fix(self) -> Optional[bool]:
        """True if openHop's rule checker is safe (patched by tune-openhop.sh, or fixed upstream),
        False if it has the id()-keyed decrypt cache that can let blocked spam through, None if unknown."""
        now = time.time()
        cached = getattr(self, "_rfix_cache", None)
        if cached and now - cached[0] < 300:
            return cached[1]
        result = None
        try:
            paths = glob.glob(self.cfg.get("openhop_dir", "/opt/openhop_repeater") + "/**/repeater/policy_engine.py",
                              recursive=True)[:1]
            if not paths and IN_PLUGIN:
                # A plugin may run in openHop's own Python, wherever that was installed.
                try:
                    import importlib.util
                    spec = importlib.util.find_spec("repeater.policy_engine")
                    if spec and spec.origin and os.path.exists(spec.origin):
                        paths = [spec.origin]
                except (ImportError, ValueError):
                    pass
            for path in paths:
                with open(path, encoding="utf-8", errors="replace") as f:
                    src = f.read()
                result = rulecheck_state(src)
        except Exception:
            result = None
        self._rfix_cache = (now, result)
        return result

    def openhop_speed_fix(self) -> Optional[bool]:
        """True/False if openHop's packet-count speed fix is in place, None if not applicable.
        Re-read every few minutes, because an openHop upgrade quietly undoes it."""
        now = time.time()
        cached = getattr(self, "_fix_cache", None)
        if cached and now - cached[0] < 300:
            return cached[1]
        result = None
        try:
            import glob
            for path in glob.glob(self.cfg.get("openhop_dir", "/opt/openhop_repeater") + "/**/repeater/data_acquisition/sqlite_handler.py",
                                  recursive=True)[:1]:
                with open(path, encoding="utf-8", errors="replace") as f:
                    m = re.search(r"_cumulative_counts_ttl_sec = ([0-9.]+)", f.read())
                if m:
                    result = float(m.group(1)) > 3.0
        except Exception:
            result = None
        self._fix_cache = (now, result)
        return result

    def openhop_lag(self) -> Optional[float]:
        """Median delay over the last 10 minutes between a packet arriving and openHop listing it."""
        now = time.time()
        recent = sorted(v for t, v in self.lag_samples if t > now - 600)
        return recent[len(recent) // 2] if len(recent) >= 3 else None

    @staticmethod
    def fmt_secs(s: float) -> str:
        return f"{round(s)} seconds" if s < 90 else f"{round(s / 60)} minutes"

    # ---- status for the web page ----
    STATUS_START_WAIT = 15.0

    def status_now(self, wait: float = 2.0) -> Optional[dict]:
        """What the page shows. If SpamGuard is busy (waiting on openHop, say), the page gets the last picture it
        had, marked as waiting, instead of hanging until SpamGuard is free."""
        if not self.lock.acquire(timeout=wait):
            last = getattr(self, "_last_status", None)
            if last is not None:
                return dict(last, busy=True)
            if not self.lock.acquire(timeout=self.STATUS_START_WAIT):
                return None   # still starting up and nothing to show yet: the page says so and asks again
        try:
            self._last_status = self.status()
            return self._last_status
        finally:
            self.lock.release()

    def _section(self, name: str, fn, default=None):
        """One part of the page data failing must not blank every page: that part comes back empty, the rest is
        shown, and the log says which part and where (at most once every five minutes)."""
        try:
            return fn()
        except Exception as e:
            now = time.time()
            warned = self.__dict__.setdefault("_section_warned", {})
            if now - warned.get(name, 0) > 300:
                warned[name] = now
                tb = e.__traceback__
                while tb is not None and tb.tb_next is not None:
                    tb = tb.tb_next
                log.warning("Part of the page data (%s) could not be built (%s%s)", name, type(e).__name__,
                            f" in {tb.tb_frame.f_code.co_name}, line {tb.tb_lineno}" if tb is not None else "")
            log.debug("page data part failure: %s", name, exc_info=True)
            return default

    def status(self) -> dict:
        with self.lock:
            now = time.time()
            a = self.analyse()
            c = self.cfg
            hops = []
            for k, v in a["hops"].items():
                hops.append({"hop": k, "messages": v["msgs"], "senders": len(v["senders"]),
                             "random": len(v["random"]), "new": len(v["new"]), "campaign": len(v["campaign"]),
                             "random_long": len(v["random_long"]), "caught": v["caught"],
                             "blocked": f"hop:{k}" in self.blocks, "allowed": self.hop_allowed(k),
                             "signals": self.hop_signals(v),
                             "confidence": self.code_confidence(k) if k != "DIRECT" else None})
            hops.sort(key=lambda x: (-x["caught"] - x["random"] * 3, -x["messages"]))
            direct = next((h for h in hops if h["hop"] == "DIRECT" and h["signals"]), None)
            campaign_links = self.campaign_links(a["campaigns"])
            campaigns = []
            for _cid, cc in sorted(a["campaigns"].items(), key=lambda kv: -len(kv[1]["senders"])):
                campaigns.append({"senders": len(cc["senders"]), "count": len(cc["events"]),
                                  "example": cc["events"][-1].text[:120],
                                  "variants": len({e.text for e in cc["events"]}),
                                  "hops": dict(cc["hops"].most_common(6))})
            recent = []
            shown_from = max(getattr(self, "reset_at", 0), self.view_marks.get("recent", 0))
            for e in [e for e in list(a["long"])[-80:][::-1] if e.ts >= shown_from]:
                recent.append({"ts": e.ts, "time": time.strftime("%H:%M:%S", time.localtime(e.ts)),
                               "path": ">".join(e.path) or "direct", "first_hop": e.first_hop,
                               "sender": e.sender, "text": e.text[:160], "channel": e.channel,
                               "random": e.random, "name_score": e.name_score, "obfuscated": e.obfuscated, "garbage": e.garbage,
                               "trusted": e.sender in self.allow_senders, "known": self.is_known(e.sender),
                               "identity": self.identity_of(e),
                               "campaign": e.campaign is not None,
                               "matched": e.matched, "packet": e.packet,
                               "label": self.labels.get(e.packet or "") or self.labels.get(f"{e.sender}|{e.text}"),
                               "matched_desc": self.describe(self.blocks[e.matched]) if e.matched in self.blocks else None})
            blocks = []
            rank = {"lockdown": -1, "manual": 0, "hop": 1, "rotation": 1, "route-auto": 1, "hop-route": 1, "type-auto": 1, "source-auto": 1, "links": 1, "junk": 1, "spoof": 1, "campaign": 2, "dedupe": 3}
            for k, b in sorted(self.blocks.items(), key=lambda kv: (rank.get(kv[1].get("source"), 2), -kv[1].get("hits", 0))):
                blocks.append({"key": k, "kind": b["kind"], "value": b["value"], "source": b.get("source"),
                               "reason": b.get("reason"), "hits": b.get("hits", 0), "last_hit": b.get("last_hit"),
                               "renewed": int(b.get("renewed") or 0), "last_spam": b.get("last_spam"),
                               "created": b["created"], "expires_in": round(b["expires"] - now),
                               "permanent": b["expires"] - now > PERMANENT_SECONDS / 2,
                               "action": b.get("action"), "effective": "paused" if c.get("paused") else self.rule_action(b),
                               "match": b.get("match"), "mode": self.hop_mode(b) if b["kind"] == "hop" else None,
                               "sender": b.get("sender"), "who": b.get("who"), "after": b.get("after"),
                               "only_channel": b.get("only_channel"),
                               "channel": (b.get("channel") or "Public") if b["kind"] in self.CHANNEL_KINDS else None,
                               "rules": self.rule_numbers(b),
                               "paths": sorted(b.get("paths") or {}) if b["kind"] == "hop" else None,
                               "allowed": sorted(self.allowed_origins(b)) if b["kind"] == "suffix" else None,
                               "user_allowed": b.get("user_allowed") if b["kind"] == "suffix" else None,
                               "unknown_seen": sorted({e.first_hop for e in a["window"] if b["kind"] == "suffix"
                                                       and e.path and tuple(e.path[1:]) == tuple(b["value"])
                                                       and e.first_hop not in self.allowed_origins(b)}) if b["kind"] == "suffix" else None,
                               "describe": self.describe(b)})
            since = max(now - 86400, getattr(self, "reset_at", 0))   # the page starts at a reset
            shown = [t for t in self.catches if t >= since]
            caught_24h = len(shown)
            by_hour = [0] * 24  # index 23 = the most recent hour
            for t in shown:
                age = int((now - t) // 3600)
                if 0 <= age < 24:
                    by_hour[23 - age] += 1
            last_catch = max(shown) if shown else None
            settings = {m["key"]: c.get(m["key"]) for m in SETTINGS_META}
            svc = self.health()
            return {
                "version": VERSION, "floodguard_version": FLOODGUARD_VERSION,
                "mode": c["mode"], "paused": bool(c.get("paused")), "sensitivity": c["sensitivity"],
                "password_set": bool(c.get("listen_api_key")),
                "level": {"value": c.get("level", 50), "name": level_name(c.get("level", 50)),
                          "names": LEVEL_NAMES, "own": self.own_level_values(), "mine": self.my_level_values(),
                          "preview": self.preview_summary(), "auto": self.auto_level_status()},
                "advisor": self.advisor(),
                "service": svc,
                "protection": self.protection(svc),
                "openhop_mode": self.oh_mode_now(),
                "block_mix": self.block_mix(),
                "settings_history": [dict(h, effect=self.change_effect(h.get("ts") or 0)) for h in list(self.settings_history)[:100]],
                "health": {"ok": self.last_error is None and self.last_poll_ok is not None,
                           "error": self.last_error, "last_poll": self.last_poll_ok, "last_sync": self.last_sync},
                "summary": {"caught_24h": caught_24h, "last_catch": last_catch, "by_hour": by_hour,
                            "active_blocks": sum(1 for b in blocks if b["source"] != "dedupe"),
                            "dedupe_rules": sum(1 for b in blocks if b["source"] == "dedupe"),
                            "machine_24h": sum(1 for t, _, _ in self.machine if t >= time.time() - 86400),
                            "machine_reticulum_24h": sum(1 for t, _, k in self.machine if t >= time.time() - 86400 and k == "reticulum"),
                            "machine_airtime_s_24h": round(sum(m for t, m, _ in self.machine if t >= time.time() - 86400) / 1000, 1),
                            "machine_stop": bool(self.machine_channels()),
                            "pubbots_24h": sum(1 for t, _ in self.pubbots if t >= time.time() - 86400),
                            "pubbot_airtime_s_24h": round(sum(m for t, m in self.pubbots if t >= time.time() - 86400) / 1000, 1),
                            "pubbots_mode": ("off" if not c.get("public_bots") else ("count" if c.get("public_bots_log_only", False) else "stop")),
                            "resends_24h": sum(1 for t, _, _ in self.resends if t >= time.time() - 86400),
                            "resends_confirmed_24h": sum(1 for t, _, k in self.resends if t >= time.time() - 86400 and k in self.echoed),
                            "resend_echoes_24h": sum(len(self.echoed.get(k, ())) for t, _, k in self.resends if t >= time.time() - 86400),
                            "retries_24h": sum(1 for t in self.retries if t >= time.time() - 86400),
                            "resend_airtime_s_24h": round(sum(m for t, m, _ in self.resends if t >= time.time() - 86400) / 1000, 1),
                            "resends_total": self.stats.get("resends", 0),
                            "rules_written": 0 if c.get("paused") else len(self.build_rules()),
                            "channel_messages": self.stats.get("channel_messages", 0),
                            "unreadable": self.stats.get("unreadable", 0)},
                "direct_spam": direct,
                "settings": settings, "meta": [m for m in SETTINGS_META if m["key"] not in hidden_settings()],
                "presets": PRESETS,
                "overridden": sorted(k for k in self.settings if k in META_BY_KEY),
                "site": str(self.cfg.get("site_label") or (self.me or {}).get("name") or "")[:40],
                "channels": sorted(c["channels"]), "watch_channels": sorted(self.watch_channels), "botsafe_channels": sorted(self.botsafe_channels),
                "botsafe_review": sorted(self.__dict__.get("botsafe_review") or ()),
                "route_checks": self.route_check_status(),
                "replay_watch": self.replay_watch_status(),
                "experimental_week": self.experimental_week(),
                "cross_channel_blocks": bool(c.get("cross_channel_blocks")),
                "rule_summary": getattr(self, "rule_summary", None),
                "profiles": {"list": [dict(v, name=k) for k, v in sorted(self.profiles.items())],
                             "in_use": self.profile_in_use, "modified": self.profile_modified(),
                             "current": self.current_profile(), "keys": profile_keys()},
                "channel_choices": sorted(n for n, k in self.openhop_channels.items()
                                          if n not in c["channels"] and k not in set(c["channels"].values())),
                "signed": self.signed_summary(),
                "signer_suggestions": [{"kid": k, "name": v["name"], "n": v["n"]} for k, v in self.signer_suggest.items()],
                "signer_trusted": [{"kid": k, "name": v} for k, v in self.signer_bind.items()],
                "type_suggestions": [{"key": k, "ptype": v["ptype"], "hop": v["hop"], "label": v["label"], "packets": v["packets"],
                                      "share": v["share"], "grouped": bool(v.get("grouped")), "minutes": v.get("minutes", TYPE_SURGE_SECONDS // 60), "ttl": int(c.get("route_surge_ttl", 7200))}
                                     for k, v in sorted(self.type_suggest.items(), key=lambda kv: -kv[1]["packets"])],
                "route_suggestions": [{"key": k, "route": ">".join(v["route"]), "names": v["names"],
                                       "messages": v["messages"], "minutes": ROUTE_SURGE_SECONDS // 60,
                                       "ttl": int(c.get("route_surge_ttl", 7200))}
                                      for k, v in sorted(self.route_suggest.items(), key=lambda kv: -kv[1]["names"])],
                "blocks": blocks, "rule_report": self.rule_report(), "quality": self.quality_report(), "hops": hops[:40], "campaigns": campaigns[:15], "campaign_links": campaign_links, "links_hidden": sorted(k for k, v in self.links_dismissed.items() if v > now - 7 * 86400), "recent": recent,
                "evidence": dict(self.evidence.summary(), enabled=True) if self.evidence else
                            {"enabled": False, **EvidenceLog(c["evidence_dir"]).summary()},
                "own": self.own_summary(),
                "known": {"count": len(self.known_list()), "min_msgs": int(c.get("known_min_msgs", 1)),
                          "min_minutes": int(c.get("known_min_minutes", 0)),
                          "learning": sum(1 for k in self.known if not self.is_known(k)),
                          # who gets let through blocks, most recently heard first (names only, no messages)
                          "watching": len(self.on_watch),
                          },
                "metrics": self._section("metrics", self.metrics),
                "held_summary": self._section("held_summary", self.held_summary),
                "trust_review": self._trust_review_rows(),
                "to_review": self.to_review(), "to_review_stale": bool(getattr(self, "_review_count_failed", None)),
                "channels_heard": self._channels_heard_cached(now),
                "channels_diag": self.__dict__.get("chan_diag"),
                "held": [dict(h, time=time.strftime("%H:%M", time.localtime(h["ts"])))
                         for h in reversed(self.held)
                         if h["ts"] > max(since, self.view_marks.get("held", 0)) and h["sender"] not in self.allow_senders and not self.is_known(h["sender"])][:20],
                "lockdown": ({"left": round(self.blocks["lockdown"]["expires"] - now)} if "lockdown" in self.blocks else None),
                "learnt": {"routes": len(self.routes), "relays": len(self.relays),
                           "origins": len({k.split(">", 1)[0] for k, v in self.routes.items() if v[2] > 0})},
                "allow": {"hops": sorted(self.allow_hops), "senders": sorted(self.allow_senders),
                          "texts": sorted(self.allow_texts)},
                "suppressed": {k: round(v - now) for k, v in self.suppressed.items()},
                "activity": [{"ts": x["ts"], "msg": x["msg"]} for x in list(self.activity)[:80]
                             if x["ts"] >= getattr(self, "reset_at", 0)],
                "reset_at": getattr(self, "reset_at", 0) or None,
                "auto_protect": self.auto_protect_status(),
                "set_forget": self.set_forget_status(),
                "window_seconds": c["window_seconds"],
                "update": self.update_summary(),
                "install": {"kind": install_kind(), "instance": self.instance_id,
                            "standby": ({"who": self.describe_owner(self.standby), "since": self.standby.get("ts")}
                                        if getattr(self, "standby", None) else None),
                            "retired": bool(getattr(self, "retired", False)),
                            "move": self.move_summary()},
            }

    # ---- actions from the web page ----
    # ---- settings profiles ----
    def current_profile(self) -> dict:
        """The detection settings in force now, as a profile: the sensitivity plus every value you changed."""
        return {"sensitivity": self.cfg.get("sensitivity", "balanced"), "level": self.cfg.get("level", 50),
                "values": {k: self.settings[k] for k in profile_keys() if k in self.settings}}

    @staticmethod
    def check_profile(p) -> dict:
        """A profile from a file or the page, checked: only known detection settings, within their limits.
        Anything else (channels, keys, exceptions, the mode, unknown fields) is refused, not ignored."""
        if not isinstance(p, dict):
            raise ValueError("That isn't a SpamGuard profile")
        extra = set(p) - {"format", "version", "name", "sensitivity", "level", "values", "saved"}
        if extra:
            raise ValueError("A profile can't hold " + ", ".join(sorted(extra)))
        if p.get("format", PROFILE_FORMAT) != PROFILE_FORMAT or int(p.get("version", 1)) != 1:
            raise ValueError("That isn't a SpamGuard profile (or it is from a newer version)")
        sens = p.get("sensitivity", "balanced")
        if sens not in PRESETS:
            raise ValueError("Unknown sensitivity in the profile")
        vals = p.get("values") or {}
        if not isinstance(vals, dict):
            raise ValueError("The profile's values aren't readable")
        allowed = set(profile_keys())
        bad = [k for k in vals if k not in allowed]
        if bad:
            raise ValueError("A profile can only hold detection settings, not " + ", ".join(sorted(bad)[:5]))
        out = {}
        for k, v in vals.items():
            m = META_BY_KEY[k]
            if m["type"] == "bool":
                v = bool(v)
            elif m["type"] == "int":
                v = int(v)
                if not m.get("min", v) <= v <= m.get("max", v):
                    raise ValueError(f"'{m['label']}' in the profile must be between {m['min']} and {m['max']}")
            elif m["type"] == "choice":
                if v not in [x[0] for x in m["choices"]]:
                    raise ValueError(f"Invalid choice for '{m['label']}' in the profile")
            elif m["type"] == "list":
                v = [str(x) for x in (v if isinstance(v, list) else [])][:50]
                for x in v:
                    if k == "trusted_networks":
                        ipaddress.ip_network(x, strict=False)
                    else:
                        re.compile(x)
            out[k] = v
        level = p.get("level", SENSITIVITY_LEVEL[sens])
        try:
            level = int(level)
        except (TypeError, ValueError):
            raise ValueError("The protection level in the profile isn't a number") from None
        if not 0 <= level <= 100:
            raise ValueError("The protection level in the profile must be from 0 to 100")
        return {"sensitivity": level_sensitivity(level), "level": level, "values": out}

    def profile_modified(self) -> bool:
        p = self.profiles.get(self.profile_in_use or "")
        if not p:
            return False
        cur = self.current_profile()
        level = p.get("level", SENSITIVITY_LEVEL.get(p.get("sensitivity"), 50))
        return cur["level"] != level or cur["values"] != (p.get("values") or {})

    def apply_profile(self, p: dict):
        """Put a profile's detection settings in place. Everything a profile doesn't hold stays as it is."""
        p = self.check_profile(p)
        with self.lock:
            for k in profile_keys():
                self.settings.pop(k, None)
        self.apply_settings({"level": p["level"]})
        if p["values"]:
            self.apply_settings(dict(p["values"]))

    def apply_settings(self, body: dict, by: str = "You, on the page") -> dict:
        prev = _set_hist_who(_hist_who() or by)
        try:
            return self._apply_settings(body)
        finally:
            _set_hist_who(prev)

    def _apply_settings(self, body: dict) -> dict:
        with self.lock:
            if body.get("reset"):
                self.settings = {k: v for k, v in self.settings.items() if k in EXTRA_TUNABLES or k in KEEP_ON_RESET}
                self.note("Advanced settings reset to defaults")
            else:
                new = {}
                for k, v in body.items():
                    if k == "mode":
                        if v not in ("monitor", "protect"):
                            raise ValueError("mode must be monitor or protect")
                    elif k == "paused":
                        v = bool(v)
                    elif k == "sensitivity":
                        if v not in PRESETS:
                            raise ValueError("sensitivity must be relaxed, balanced or strict")
                        # The older choice: the same as that level, and it replaces your own values.
                        for m in SETTINGS_META:
                            if m.get("preset"):
                                self.settings.pop(m["key"], None)
                        k, v = "level", SENSITIVITY_LEVEL[v]
                        self.settings.pop("sensitivity", None)
                    elif k == "level":
                        try:
                            v = int(v)
                        except (TypeError, ValueError):
                            raise ValueError("The protection level must be a number from 0 to 100") from None
                        if not 0 <= v <= 100:
                            raise ValueError("The protection level must be a number from 0 to 100")
                        self.settings.pop("sensitivity", None)
                    elif k == "replace_own":
                        # With a new level: drop your own values for the settings the level sets.
                        if v:
                            for m in SETTINGS_META:
                                if m.get("preset"):
                                    self.settings.pop(m["key"], None)
                        continue
                    elif k in META_BY_KEY:
                        m = META_BY_KEY[k]
                        if m["type"] == "bool":
                            v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "yes", "on")
                        elif m["type"] == "int":
                            v = int(v)
                            if v < m.get("min", v) or v > m.get("max", v):
                                raise ValueError(f"'{m['label']}' must be between {m['min']} and {m['max']}")
                        elif m["type"] == "choice":
                            if v not in [x[0] for x in m["choices"]]:
                                raise ValueError(f"invalid choice for {m['label']}")
                        elif m["type"] == "text":
                            # a short label: one line, no control characters
                            v = re.sub(r"[\x00-\x1f\x7f]+", " ", str(v or "")).strip()[:int(m.get("max", 40))]
                        elif m["type"] == "list" and k == "trusted_networks":
                            if isinstance(v, str):
                                v = [p.strip() for p in v.splitlines() if p.strip()]
                            if not isinstance(v, list) or len(v) > 20:
                                raise ValueError("At most 20 networks")
                            for p in v:
                                try:
                                    net = ipaddress.ip_network(str(p), strict=False)
                                except ValueError:
                                    raise ValueError(f"'{str(p)[:40]}' isn't a network, such as 100.64.0.0/10") from None
                                if net.prefixlen < (8 if net.version == 4 else 16):
                                    raise ValueError(f"'{p}' is too wide to trust")
                            v = [str(ipaddress.ip_network(str(p), strict=False)) for p in v]
                        elif m["type"] == "list":
                            if isinstance(v, str):
                                v = [p.strip() for p in v.splitlines() if p.strip()]
                            if len(v) > 20:
                                raise ValueError("At most 20 patterns")
                            for p in v:
                                problem = name_pattern_problem(p)
                                if problem:
                                    raise ValueError(f"pattern '{p[:40]}' {problem}")
                    else:
                        raise ValueError(f"unknown setting {k}")
                    new[k] = v
                if "level" in new and self.cfg.get("level_auto") and "level_auto" not in new \
                        and new["level"] != (self.level_preview or {}).get("suggested"):
                    new["level_auto"] = False   # you took over: stop moving it
                    self.note("Auto level switched off because you set the level yourself")
                if new.get("mode") == "monitor" and self.cfg.get("mode") == "protect":
                    new["auto_protect"] = False   # you chose Monitor on purpose: don't switch back by yourself
                if new.get("mode") == "monitor" or (new.get("mode") is None and "auto_protect" in new and new["auto_protect"]):
                    self.monitor_since = time.time() if new.get("mode") == "monitor" else (self.monitor_since or time.time())
                self.settings.update(new)
                words = {"mode": {"monitor": "Monitor only", "protect": "Protect"},
                         "paused": {True: "Paused", False: "Resumed"}}
                if "level" in new:
                    words["level"] = {new["level"]: f"Protection level {new['level']} ({level_name(new['level'])})"}
                if new:
                    self.note("Changed: " + ", ".join(
                        (words.get(k, {}).get(v) if not isinstance(v, (list, dict)) else None)
                        or f"{META_BY_KEY[k]['label'] if k in META_BY_KEY else k} = {', '.join(map(str, v)) if isinstance(v, list) else v}"
                        for k, v in new.items()))
            self.rebuild_cfg()
            self.snapshot_settings("changed on the page")
            self.request_sync()
            if body == {"replace_own": True}:
                left = [o["label"] for o in self.own_level_values()]
                self.note("Your own values for settings the level sets were cleared, so the level's are used")
                return {"ok": True, "message": "Done. The level's values are used now." + (
                    f" {len(left)} still come{'s' if len(left) == 1 else ''} from the config file, which only you can edit."
                    if left else "")}
            if body.get("level_auto") is True and body.get("route_auto") is True and self.set_forget_status()["on"]:
                self.note("Set to look after itself (turned on on the Overview)")
                return {"ok": True, "message": "Done. SpamGuard will look after itself. You can change each part under Settings."}
        return {"ok": True}

    ACTION_TEXT_MAX = 2000      # no value the page sends is anywhere near this long
    ACTION_LIST_MAX = 5000      # entries you can add to an allow list or similar by hand

    def action(self, op: str, body: dict) -> dict:
        now = time.time()
        msg = "Done"
        if not isinstance(body, dict):
            raise ValueError("Expected a JSON object")
        if any(isinstance(v, str) and len(v) > self.ACTION_TEXT_MAX for v in body.values()):
            raise ValueError("That value is far longer than anything the page sends")
        if op in ("allow_sender", "allow_text", "hide_source", "add_channel") and max(
                len(self.allow_senders), len(self.allow_texts), len(self.hidden_sources)) >= self.ACTION_LIST_MAX:
            raise ValueError("That list is full; remove some entries first")
        with self.lock:
            if op == "unblock":
                key = body.get("key", "")
                b = self.blocks.pop(key, None)
                if b:
                    self.note(f"Removed by hand: {self.describe(b)}")
                if key.startswith("stem:"):
                    self.stem_memory.pop(key[5:], None)   # taken off by hand: the count starts again from scratch
                if b and b["kind"] == "text":
                    self.forget_sentence(str(b["value"]))
                if b and b.get("source") == "dedupe":
                    self.release_duplicate(b)
                    msg = "Duplicate block removed. The copies so far are forgiven; if the message keeps being copied, the next copy starts a new block."
                else:
                    self.suppressed[key] = now + max(0, min(30 * 86400, int(body.get("suppress_seconds", 86400))))
                    msg = "Block removed. SpamGuard won't re-create it for 24 hours (Blocks > Never blocked > Not re-blocked > Clear undoes that)."
            elif op == "lockdown":
                minutes = int(body.get("minutes") or 0)
                if minutes <= 0:
                    b = self.blocks.pop("lockdown", None)
                    if b:
                        self.note("Lockdown ended by you")
                    msg = "Lockdown ended."
                else:
                    if minutes > 24 * 60:
                        raise ValueError("A lockdown can last at most 24 hours")
                    self.blocks.pop("lockdown", None)
                    self.suppressed.pop("lockdown", None)
                    self._add_block("lockdown", "lockdown", None, f"Lockdown for {minutes} min, started by you",
                                    "lockdown", ttl=minutes * 60)
                    n = len(self.known_list())
                    msg = (f"Lockdown on for {minutes} min. Only the {n} name{'' if n == 1 else 's'} SpamGuard knows {'gets' if n == 1 else 'get'} through on the channels it reads."
                           + (" Monitor mode: nothing is actually blocked." if self.cfg["mode"] != "protect" else "")
                           + (" SpamGuard doesn't know many people yet, so most genuine users will be held too." if n < 20 else ""))
            elif op == "block_hop":
                hop = str(body.get("hop", "")).upper().strip()
                hop = hop[2:] if hop.startswith("0X") else hop
                if not HEX_HOP.fullmatch(hop):
                    raise ValueError("Enter a repeater hash of 2, 4 or 6 hex characters, e.g. 27")
                key = f"hop:{hop}"
                self.suppressed.pop(key, None)
                self.allow_hops = {a for a in self.allow_hops if not hops_related(a, hop)}
                self.blocks.pop(key, None)
                only = body.get("channel") if body.get("channel") in self.cfg["channels"] else None
                self._add_block(key, "hop", hop, "Added by you", "manual",
                                ttl=int(body.get("ttl_seconds") or self.cfg["block_ttl_seconds"]),
                                match=(body.get("match") if body.get("match") in ("exact_paths", "contains", "contains_known", "starts_known") else None),
                                extra={"only_channel": only} if only else None)
                self.learn_paths(list(self.events))
                if self.hop_mode(self.blocks[key]) == "exact_paths" and not self.blocks[key]["paths"]:
                    msg = f"Blocking repeater {hop}. Routes will be learnt as its messages arrive."
            elif op == "block_route":
                hops = parse_route(body.get("route", ""))
                key = "route:" + ">".join(hops)
                self.suppressed.pop(key, None)
                self.blocks.pop(key, None)
                only = body.get("channel") if body.get("channel") in self.cfg["channels"] else None
                self._add_block(key, "route", hops, "Added by you", "manual",
                                ttl=int(body.get("ttl_seconds") or self.cfg["block_ttl_seconds"]),
                                extra={"only_channel": only} if only else None)
                msg = (f"Blocking messages that start on route {'>'.join(hops)}. People SpamGuard knows still get through."
                       + (" Monitor mode: nothing is actually blocked." if self.cfg["mode"] != "protect" else ""))
            elif op == "hold_name_hop":
                # You hold one name, only when it arrives through one repeater (someone copying it from there),
                # for a week. The person still gets through from anywhere else.
                who = str(body.get("sender") or "").strip()
                hop = str(body.get("hop") or "").strip().upper()
                if not who or who in ("?", "Unknown") or not re.fullmatch(r"[0-9A-F]{2,6}", hop):
                    raise ValueError("Which name and repeater?")
                ch = self._pick_channel(body)
                key = "imposter:" + hashlib.sha1(f"{who}|{hop}".encode(), usedforsecurity=False).hexdigest()[:10]
                self.suppressed.pop(key, None)
                self.blocks.pop(key, None)
                self._forget_way_in(who, hop)
                self._add_block(key, "imposter", hop, f"Held by you: copies of {who} through repeater {hop}", "manual",
                                channel=ch, ttl=7 * 86400, extra={"who": who})
                self._drop_narrower(key)
                msg = (f"Holding '{who}' when it arrives through repeater {hop} for 7 days. The real person still gets "
                       "through from anywhere else." + (" Monitor mode: nothing is actually blocked." if self.cfg["mode"] != "protect" else ""))
            elif op == "mute":
                # A name you choose to hold everywhere on one channel for a few days, then it lapses on its own.
                # For a known name that mixes ordinary chat with spam: name blocks were removed in 5.10 because a
                # copied name could get a real person held, so this only happens when you ask for it.
                who = str(body.get("sender") or "").strip()
                if not who or who in ("?", "Unknown"):
                    raise ValueError("Which name?")
                ch = self._pick_channel(body)
                days = max(1, min(30, int(body.get("days") or 7)))
                key = "mute:" + hashlib.sha1(f"{who}|{ch}".encode(), usedforsecurity=False).hexdigest()[:10]
                self.suppressed.pop(key, None)
                self.blocks.pop(key, None)
                self._add_block(key, "burst", who, f"Muted by you for {days} days", "manual", channel=ch, ttl=days * 86400)
                self._drop_narrower(key)
                msg = (f"Holding everything from '{who}'{self._on_where(self.blocks[key])} for {days} days. Remove it under Blocks to stop sooner. "
                       "Anyone using that name is held, so only do this for a name that keeps sending spam."
                       + (" Monitor mode: nothing is actually blocked." if self.cfg["mode"] != "protect" else ""))
            elif op in ("accept_route", "dismiss_route"):
                hops = parse_route(body.get("route", ""))
                key = "route:" + ">".join(hops)
                self.route_suggest.pop(key, None)
                if op == "dismiss_route":
                    self.suppressed[key] = time.time() + 86400
                    msg = f"Won't suggest route {'>'.join(hops)} again for a day."
                else:
                    self.suppressed.pop(key, None)
                    self._add_block(key, "route", hops, "Accepted from SpamGuard's suggestion", "manual",
                                    ttl=int(self.cfg.get("route_surge_ttl", 7200)))
                    msg = (f"Blocking messages that start on route {'>'.join(hops)} for {self.fmt_secs(int(self.cfg.get('route_surge_ttl', 7200)))}. People SpamGuard knows still get through."
                           + (" Monitor mode: nothing is actually blocked." if self.cfg["mode"] != "protect" else ""))
            elif op in ("accept_signer", "dismiss_signer", "unbind_signer"):
                kid = str(body.get("kid", "")).upper().strip()
                if not re.fullmatch(r"[0-9A-F]{16}", kid):
                    raise ValueError("Unknown key id")
                if op == "unbind_signer":
                    name = self.signer_bind.pop(kid, None)
                    msg = f"No longer trusting that key as {name}." if name else "That key was not trusted."
                elif op == "dismiss_signer":
                    self.signer_suggest.pop(kid, None)
                    self._signed_ok.pop(kid, None)
                    self.suppressed["signer:" + kid] = time.time() + 7 * 86400
                    msg = "Won't suggest trusting that key again for a week."
                else:
                    sug = self.signer_suggest.pop(kid, None)
                    if not sug:
                        raise ValueError("That suggestion has gone")
                    self.signer_bind[kid] = sug["name"]
                    self._signed_ok.pop(kid, None)
                    msg = (f"Trusting that key as {sug['name']}. A message correctly signed by it is never treated as spam. "
                           "It still never holds anyone back for being signed or unsigned.")
            elif op in ("accept_type", "dismiss_type"):
                try:
                    ptype = int(body.get("ptype"))
                except (TypeError, ValueError):
                    ptype = -1
                hop = str(body.get("hop", "")).upper().strip()
                if ptype not in TYPE_SURGE or not HEX_HOP.fullmatch(hop):
                    raise ValueError("Unknown kind of packet or repeater")
                key = f"ptype:{ptype}:{hop}"
                self.type_suggest.pop(key, None)
                if op == "dismiss_type":
                    self.suppressed[key] = time.time() + 86400
                    msg = f"Won't suggest holding {TYPE_SURGE[ptype]} from repeater {hop} again for a day."
                else:
                    self.suppressed.pop(key, None)
                    ttl = int(self.cfg.get("route_surge_ttl", 7200))
                    self._add_block(key, "ptype", {"ptype": ptype, "hop": hop}, "Accepted from SpamGuard's suggestion", "manual", ttl=ttl)
                    msg = (f"Holding flooded {TYPE_SURGE[ptype]} that come in through repeater {hop} for {self.fmt_secs(ttl)}. Channel and direct messages are not affected."
                           + (" Monitor mode: nothing is actually blocked." if self.cfg["mode"] != "protect" else ""))
            elif op in ("block_text", "mark_spam"):
                if op == "mark_spam" and not body.get("_quiet_label"):
                    self.ev({"type": "label", "label": "spam", "sender": body.get("sender"), "text": body.get("text"),
                             "path": body.get("path"), "packet": body.get("packet"), **self._label_ref(body)})
                text = whole = str(body.get("text", "")).strip()
                if op == "mark_spam":
                    text = middle_chunk(text, self.cfg["text_rule_chars"])
                if len(text) < 5:
                    raise ValueError("The text must be at least 5 characters")
                if op == "block_text" and len(text) < MANUAL_TEXT_MIN_CHARS:
                    raise ValueError(f"Use at least {MANUAL_TEXT_MIN_CHARS} characters of the spam message. SpamGuard "
                                     "blocks spam messages, not single words or names")
                sender = str(body.get("sender") or "")
                if op == "mark_spam" and sender and (sender in self.allow_senders or self.is_known(sender)):
                    raise ValueError(f"{sender} is someone SpamGuard knows, so it won't block what they say. "
                                     "If they keep repeating it, the repeat guard already slows that down")
                key = text_key(text)
                self.suppressed.pop(key, None)
                self.blocks.pop(key, None)
                channel = self._pick_channel(body)
                self._add_block(key, "text", text, "Marked as spam by you" if op == "mark_spam" else "Added by you",
                                "manual", channel=channel,
                                ttl=int(body.get("ttl_seconds") or self.cfg["block_ttl_seconds"]),
                                full=strip_mentions(whole) if op == "mark_spam" else None)
                msg = f"Blocking messages containing \"{text}\"" + self._on_where(self.blocks.get(key) or {})
            elif op == "preview_now":
                if self.evidence is None:
                    raise ValueError("Turn on the evidence log first: the check replays what it has recorded")
                if not self.cfg.get("level_preview", True):
                    raise ValueError("Working this out is turned off in Settings, under Evidence log")
                if self._preview_busy:
                    raise ValueError("It is already being worked out")
                if time.time() - max(self._preview_tried, (self.level_preview or {}).get("ran") or 0) < 600:
                    raise ValueError("It was worked out a few minutes ago. Try again in 10 minutes")
                self.refresh_level_preview(force=True)
                msg = "Working out what each level would have held. It takes a few minutes"
            elif op == "label":
                lab = body.get("label")
                if lab not in ("spam", "not_spam", "bot", "none"):
                    raise ValueError("Label a message as spam, fine, a bot, or clear the label")
                sender, text = str(body.get("sender") or ""), str(body.get("text") or "")
                key = str(body.get("packet") or "") or f"{sender}|{text}"
                if not key.strip("|"):
                    raise ValueError("Which message?")
                why = self.why_through(body) if lab == "spam" else None
                self.ev({"type": "label", "label": lab, "sender": sender, "text": text,
                         "path": body.get("path"), "packet": body.get("packet"), "by": "label", **self._label_ref(body)})
                self.labels.pop(key, None)
                self.label_at.pop(key, None)
                acted = ""
                if lab == "spam" and sender:
                    acted = self._spam_mark_on_name(sender, body.get("path"), body.get("channel"), now)
                    if acted != "copy":
                        self.spam_marked.setdefault(sender, []).append(now)
                        self.spam_marked[sender] = self.spam_marked[sender][-20:]
                        if self.trust_on.pop(sender, None) is not None:
                            # Trust from an earlier Not spam tap ends: the name itself sent spam. Trust you gave it
                            # everywhere, from People, is yours to take back.
                            acted = acted or "untrusted"
                if lab != "none":
                    self.labels[key] = lab
                    self.label_at[key] = now
                    while len(self.labels) > 1000:
                        old, _ = self.labels.popitem(last=False)
                        self.label_at.pop(old, None)
                self._sense_label(key, text, lab)
                self._important = True
                msg = {"spam": "Labelled as spam", "not_spam": "Labelled as fine", "bot": "Marked as a bot",
                       "none": "Label cleared"}[lab] + {
                    "copy": f". It came through a repeater '{sender}' doesn't use, so that name is held from there for "
                            "7 days; the real person still gets through.",
                    "known": f". '{sender}' no longer counts as a known person, so the usual checks apply to them again.",
                    "untrusted": f". '{sender}' is no longer trusted on a channel, so the usual checks apply to them again.",
                }.get(acted, "") + (f". {why.rstrip('.')}" if why else "") + (
                    ". Labels are kept in the evidence log, for checking SpamGuard's accuracy later."
                    if self.evidence is not None else ". Turn on the evidence log to keep labels.")
            elif op == "spoofed":
                # Your answer: someone is using this name. The real person is not touched: that name is held only
                # when it comes through this repeater, and the route is remembered as one that carried a copy.
                sender, text = str(body.get("sender") or ""), str(body.get("text") or "")
                key = str(body.get("packet") or "") or f"{sender}|{text}"
                if not sender or sender in ("?", "Unknown") or not key.strip("|"):
                    raise ValueError("Which name was copied?")
                path = body.get("path")
                hops = [h for h in (path if isinstance(path, list) else str(path or "").replace(",", ">").split(">")) if h]
                hop = str(hops[0]).strip().upper() if hops else ""
                self.ev({"type": "label", "label": "spam", "spoofed": True, "sender": sender, "text": text,
                         "path": body.get("path"), "packet": body.get("packet"), "by": "label", **self._label_ref(body)})
                self.labels.pop(key, None)
                self.label_at.pop(key, None)
                self.labels[key] = "spam"
                self.label_at[key] = now
                rk = self.route_key(hops)
                if rk:
                    self._route_add(rk, "spoof", sender, now)
                held, usual = "", False
                dr = self.dirs.get(self.name_family(sender))
                if re.fullmatch(r"[0-9A-F]{2,6}", hop) and dr and dr["n"] >= self.DIR_MIN \
                        and any(hop == h or hops_related(hop, h) for h in self.usual_ways(sender)):
                    # The real person shares this first repeater: hold the copy by the first one on its route that
                    # the person's own messages never pass through, if there is one.
                    hop = str(self._copy_hop(sender, [str(h).strip().upper() for h in hops]) or hop)
                if re.fullmatch(r"[0-9A-F]{2,6}", hop) and dr is not None and hop not in dr["bad"] \
                        and not self._hop_in(hop, dr["all"]):
                    dr["bad"] = (dr["bad"] + [hop])[-8:]   # later messages by that way are shown as probable copies
                if re.fullmatch(r"[0-9A-F]{2,6}", hop) and (self.is_known(sender) or sender in self.allow_senders
                                                            or sum((self.homes.get(sender) or {}).values()) >= 1):
                    usual = any(hop == h or hops_related(hop, h) for h in self.usual_ways(sender))
                    if not usual:   # never hold a person from the way in they normally use
                        held = self.hold_copy(sender, hop, body.get("channel"), f"Marked by you: copies of {sender} through repeater {hop}")
                self._sense_label(key, text, "spam")
                self._important = True
                body["_held"] = held
                msg = "Marked as spoofed" + (f". '{sender}' is held when it comes through repeater {hop}, for 7 days; the real person "
                                             "still gets through from anywhere else." if held else
                                             f". Nothing is held: {hop} is one of the ways '{sender}' normally comes in, so holding it "
                                             "would stop the real person. Use Spam if they sent it themselves." if usual else
                                             ". Nothing is held for that name, because SpamGuard doesn't know it as a real person.")
            elif op == "not_spam":
                self.genuine_marks.append(now)
                self.ev({"type": "label", "label": "not_spam", "sender": body.get("sender"), "text": body.get("text"),
                         "path": body.get("path"), "packet": body.get("packet"), "caught_by": body.get("matched"), **self._label_ref(body)})
                sender = str(body.get("sender", ""))
                ch = body.get("channel") if body.get("channel") in self.cfg["channels"] else None
                trust = body.get("trust") or "channel"
                if trust not in ("none", "channel", "everywhere"):
                    raise ValueError("Trust the name nowhere, on this channel, or everywhere")
                if sender and sender not in self.allow_senders and trust != "none":
                    # Trusted where the message was, not everywhere, unless you choose everywhere: one tap shouldn't
                    # give a name that anyone can type a pass on every channel for good.
                    if ch and trust == "channel":
                        self.trust_on.setdefault(sender, {})[ch] = now
                    else:
                        self.allow_senders.add(sender)
                key = body.get("matched")
                b = self.blocks.get(key) if key else None
                msg = ("Marked as fine; the name isn't trusted, so its next messages are checked as usual."
                       if trust == "none" else
                       f"'{sender}' is now trusted" + (f" on {ch}." if ch and sender not in self.allow_senders else "."))
                if b and b["kind"] == "text":
                    self.blocks.pop(key)
                    self.suppressed[key] = now + 86400
                    msg += " The text rule that caught it was removed."
                elif b and b["kind"] == "imposter":
                    # You say it was them: stop holding the name that way, and stop treating that way as a copy's.
                    self.blocks.pop(key)
                    self.suppressed[key] = now + 86400
                    d = self.dirs.get(self.name_family(sender))
                    if d:
                        d["bad"] = [h for h in d["bad"] if h != b["value"]]
                        d["auto"] = [h for h in d["auto"] if h != b["value"]]
                    msg += f" The hold on that name through repeater {b['value']} was removed."
                elif b and b["kind"] == "burst" and b.get("source") in ("machine", "botmark"):
                    self.blocks.pop(key)
                    self.suppressed[key] = now + 86400
                    msg += " Their machine messages now get through here."
                elif b and b["kind"] == "hop" and self.gated(b) and trust != "none":
                    msg += f" Their messages now get through the block on repeater {b['value']}."
                elif b and b["kind"] == "hop" and self.gated(b):
                    msg += f" Their next messages through repeater {b['value']} may be held again unless you trust the name."
                elif b and b["kind"] == "hop":
                    msg += (f" It came via blocked repeater {b['value']}; remove that block if this "
                            "repeater's traffic is genuine.")
                self.note(f"Marked a message from '{sender}' as not spam")
            elif op == "block_channel":
                # One of your own blocks on a name or message, moved to another channel or to every channel.
                key = str(body.get("key") or "")
                b = self.blocks.get(key)
                if not b:
                    raise ValueError("That block no longer exists")
                if b.get("source") != "manual" or b["kind"] not in self.CHANNEL_KINDS:
                    raise ValueError("Only your own blocks on a name or a message can be moved between channels")
                ch = body.get("channel")
                if ch != ALL_CHANNELS and ch not in self.cfg["channels"]:
                    raise ValueError("SpamGuard doesn't read that channel")
                b["channel"] = ch
                gone = self._drop_narrower(key)
                msg = f"Now blocking {self.describe(b)}" + (f" (replacing {gone} on single channels)" if gone else "")
            elif op == "extend":
                b = self.blocks.get(body.get("key", ""))
                if not b:
                    raise ValueError("That block no longer exists")
                if self.covers_everyone(b):
                    if body.get("permanent"):
                        raise ValueError("Blocks that also stop people SpamGuard knows (on message text, or on anything "
                                         "passing through a repeater) can't be kept for ever; they last at most 7 days")
                    b["expires"] = min(max(b["expires"], now) + max(0, min(30 * 86400, int(body.get("seconds", 3600)))), now + TEXT_BLOCK_MAX_SECONDS)
                elif body.get("permanent"):
                    b["expires"] = now + PERMANENT_SECONDS
                    msg = "Block kept permanently (until you remove it)"
                else:
                    b["expires"] = max(b["expires"], now) + max(0, min(30 * 86400, int(body.get("seconds", 3600))))
                if b.get("source") == "dedupe":
                    b["source"] = "manual"
                self.note(f"Extended: {self.describe(b)}")
            elif op == "rule_action":
                b = self.blocks.get(body.get("key", ""))
                if not b:
                    raise ValueError("That block no longer exists")
                act = body.get("action") or None
                if act not in (None, "drop", "log_only"):
                    raise ValueError("Unknown action")
                b["action"] = act
            elif op == "hop_mode":
                b = self.blocks.get(body.get("key", ""))
                if not b or b["kind"] != "hop":
                    raise ValueError("That block no longer exists")
                m = body.get("match") or None
                if m not in (None, "exact_paths", "contains", "contains_known", "starts_known"):
                    raise ValueError("Unknown matching mode")
                b["match"] = m
                self.learn_paths(list(self.events))
            elif op == "forget_path":
                b = self.blocks.get(body.get("key", ""))
                p = body.get("path", "")
                if b and (b.get("paths") or {}).pop(p, None) is not None:
                    b.setdefault("ignored_paths", []).append(p)
                    self.note(f"Repeater {b['value']}: will not block route {p}")
            elif op in ("allow_origin", "unallow_origin"):
                b = self.blocks.get(body.get("key", ""))
                hop = str(body.get("hop", "")).upper().strip()
                if not b or b["kind"] != "suffix":
                    raise ValueError("That block no longer exists")
                ua = b.setdefault("user_allowed", [])
                if op == "allow_origin" and hop not in ua:
                    ua.append(hop)
                    msg = f"Repeater {hop} is let through on this route"
                elif op == "unallow_origin" and hop in ua:
                    ua.remove(hop)
            elif op == "allow_hop":
                hop = str(body.get("hop", "")).upper().strip()
                if not HEX_HOP.fullmatch(hop):
                    raise ValueError("Enter a repeater hash of 2, 4 or 6 hex characters")
                self.allow_hops.add(hop)
                for k in [k for k, b in self.blocks.items() if b["kind"] == "hop" and hops_related(b["value"], hop)]:
                    self.blocks.pop(k)
                self.note(f"Repeater {hop} will never be blocked automatically")
            elif op == "unallow_hop":
                self.allow_hops.discard(str(body.get("hop", "")).upper())
            elif op == "watch":
                name = str(body.get("name") or "").strip()
                if not name or name in ("?", "Unknown"):
                    raise ValueError("Which name?")
                if body.get("on"):
                    self.allow_senders.discard(name)
                    self.put_on_watch(name, "Put on watch by you", now)
                    msg = (f"'{name}' is on watch. They are treated as a stranger, so the ordinary checks apply to them, "
                           "and they come off watch by themselves once their messages have looked normal for a while.")
                    fam = self.lookalike_names(name, now)
                    if fam:
                        msg += (f" {len(fam)} name{'s' if len(fam) != 1 else ''} like it {'were' if len(fam) != 1 else 'was'} heard this week:"
                                " you can watch them too from its row on People.")
                else:
                    if self.on_watch.pop(name, None) is None:
                        raise ValueError("That name isn't on watch")
                    self.note(f"'{name}' taken off watch by you")
                    msg = f"'{name}' is off watch and counts as before."
            elif op == "watch_many":
                names = [str(n).strip() for n in (body.get("names") or [])[:20] if str(n).strip() not in ("", "?", "Unknown")]
                if not names:
                    raise ValueError("Which names?")
                for name in names:
                    self.allow_senders.discard(name)
                    self.put_on_watch(name, "Put on watch by you (looks like a name you watched)", now)
                msg = f"{len(names)} lookalike name{'s are' if len(names) != 1 else ' is'} on watch."
            elif op == "forget_known":
                name = str(body.get("name", ""))
                was = self.known.pop(name, None) is not None or self.on_watch.pop(name, None) is not None
                self.on_watch.pop(name, None)
                trusted = name in self.allow_senders
                self.allow_senders.discard(name)
                if not was and not trusted:
                    raise ValueError("SpamGuard doesn't know that name")
                self.note(f"Forgot '{name}' as a known person (by hand)")
                msg = (f"Forgot '{name}'. They count as new again until they've sent "
                       f"{int(self.cfg.get('known_min_msgs', 1))} genuine messages over at least "
                       f"{int(self.cfg.get('known_min_minutes', 0))} minutes.")
            elif op == "allow_sender":
                who = str(body.get("sender", ""))
                self.allow_senders.add(who)
                self.trust_on.pop(who, None)   # trusted everywhere now
                # Trusting a name also ends SpamGuard's own holds on that name (never ones you made yourself).
                for k in [k for k, b in self.blocks.items() if b.get("source") != "manual" and who
                          and ((b["kind"] in ("repeat", "imposter") and b.get("who") == who)
                               or (b["kind"] == "burst" and b.get("value") == who))]:
                    self.blocks.pop(k)
                self.offences.pop(who, None)
            elif op == "trust_review":
                # Confirm or drop a name that was trusted before 6.44 ("all" with keep false clears the list).
                if body.get("all"):
                    n = len(self.trust_review)
                    self.trust_review.clear()
                    msg = f"Done: {n} name{'s' if n != 1 else ''} no longer trusted"
                else:
                    name = str(body.get("name") or "")
                    if name not in self.trust_review:
                        raise ValueError("That name isn't waiting to be confirmed")
                    self.trust_review.pop(name)
                    if body.get("keep"):
                        self.allow_senders.add(name)
                        msg = f"'{name}' is trusted everywhere again"
                    else:
                        msg = f"'{name}' is no longer trusted"
            elif op == "unallow_sender":
                self.allow_senders.discard(str(body.get("sender", "")))
                self.trust_on.pop(str(body.get("sender", "")), None)
            elif op == "allow_text":
                t = str(body.get("text", "")).strip()
                if len(t) < 3:
                    raise ValueError("Enter at least 3 characters")
                self.allow_texts.add(t)
                for k in [k for k, b in self.blocks.items() if b["kind"] == "text" and t.casefold() in b["value"].casefold()]:
                    self.blocks.pop(k)
            elif op == "unallow_text":
                self.allow_texts.discard(str(body.get("text", "")))
            elif op == "add_channel" and not str(body.get("key", "")).strip() and \
                    len([p for p in re.split(r"[\s,;]+", str(body.get("name", ""))) if p]) > 1:
                # several hashtag channels at once (pasted list)
                names = [p for p in re.split(r"[\s,;]+", str(body.get("name", ""))) if p]
                bad = [p for p in names if not p.startswith("#")]
                if bad:
                    raise ValueError("To add several at once, give hashtag channels only (e.g. #chat #test). "
                                     "Private channels need adding one at a time with their key.")
                for p in names:
                    self.extra_channels[p] = hashtag_secret(p)
                self.rebuild_cfg()
                msg = f"SpamGuard can now read {len(names)} more channels" + self._bot_channel_watch(names)
            elif op == "add_channel":
                name = str(body.get("name", "")).strip()
                key = str(body.get("key", "")).strip().lower()
                if name.startswith("#") and not key:
                    key = hashtag_secret(name)
                if not name or not re.fullmatch(r"[0-9a-f]{32}|[0-9a-f]{64}", key):
                    raise ValueError("Give a #hashtag name, or a name plus its 32-character hex key")
                self.extra_channels[name] = key
                self.rebuild_cfg()
                msg = f"SpamGuard can now read {name}" + self._bot_channel_watch([name])
            elif op == "add_openhop_channel":
                names = body.get("names") or [body.get("name")]
                added = [n for n in names if isinstance(n, str) and n in self.openhop_channels]
                if not added:
                    raise ValueError("openHop doesn't list that channel any more")
                for n in added:
                    self.extra_channels[n] = self.openhop_channels[n]
                bot_note = self._bot_channel_watch(added)
                self.rebuild_cfg()
                msg = (f"SpamGuard can now read {added[0]}" if len(added) == 1
                       else f"SpamGuard can now read {len(added)} more channels") + bot_note
            elif op == "channel_blocking":
                # Block spam on this channel, or only read and count it
                name = str(body.get("name") or "")
                if name not in self.cfg["channels"]:
                    raise ValueError("SpamGuard doesn't read that channel")
                mode = str(body.get("mode") or ("full" if body.get("on") else "watch"))
                if mode not in ("full", "botsafe", "watch"):
                    raise ValueError("Unknown channel setting")
                why = self.bot_name(name) if mode == "full" else None
                guard = self.cfg.get("bot_channel_guard", "ask")
                if why and guard == "never":
                    raise ValueError(f"Full blocking is off on {name}: {why}. Bot-safe protection is available; to allow "
                                     "full blocking, change 'Bot and test channels' in Settings.")
                if why and guard == "ask" and not body.get("confirm"):
                    return {"ok": False, "confirm": f"{name} looks like a bot or test channel: {why}. Full blocking "
                                                    f"there can also stop the bots and services people use it for; "
                                                    f"bot-safe protection still stops links, junk and copied names. "
                                                    f"Use full blocking on {name} anyway?"}
                self._chh_cache = None
                self.watch_channels.discard(name)
                self.botsafe_channels.discard(name)
                self.__dict__.setdefault("botsafe_why", {}).pop(name, None)
                self.__dict__.setdefault("botsafe_review", set()).discard(name)   # you've chosen
                if mode == "botsafe":
                    self.botsafe_why[name] = "you"
                if mode == "watch":
                    self.watch_channels.add(name)
                    msg = f"SpamGuard now only reads and counts {name}: nothing is blocked there"
                elif mode == "botsafe":
                    self.botsafe_channels.add(name)
                    msg = f"Bot-safe protection on {name}: links, junk and copied names are blocked; bots are left alone"
                else:
                    msg = f"Spam is blocked on {name} again"
                self.note(msg)
            elif op == "botsafe_keep":
                name = str(body.get("name") or "")
                if name not in self.botsafe_channels:
                    raise ValueError("That channel isn't bot-safe")
                self.__dict__.setdefault("botsafe_review", set()).discard(name)
                self.__dict__.setdefault("botsafe_why", {})[name] = "you"
                self.dirty = True
                msg = f"{name} stays bot-safe"
                self.note(msg)
            elif op == "remove_channel":
                self.watch_channels.discard(str(body.get("name", "")))
                self.botsafe_channels.discard(str(body.get("name", "")))
                self.extra_channels.pop(str(body.get("name", "")), None)
                self.rebuild_cfg()
            elif op == "fg_start_now":
                if self.fg.get("ready"):
                    raise ValueError("FloodGuard has already finished learning")
                self.fg["start_now"] = True
                self.fg_learn(time.time() if not self.fg.get("learn_start") else max(time.time(), float(self.fg["learn_start"])))
                if not self.fg.get("ready"):   # fg_learn waits for enough data; you asked to start now
                    self.fg.update(ready=time.time(), learnt_at=time.time())
                    self.note("FloodGuard started acting before it finished learning, with the recommended values.")
                self.sync_pending = True
                msg = "FloodGuard now acts on floods"
            elif op == "fg_relearn":
                # Every FloodGuard setting back to FloodGuard's own, and three days of learning from scratch.
                # It keeps protecting meanwhile (with the recommended values) if it was already acting.
                for k in [m["key"] for m in SETTINGS_META if m["group"] == "FloodGuard" and m["key"] != "floodguard"]:
                    self.settings.pop(k, None)
                f = self.fg
                f.update(learnt={}, learnt_at=None, learn_start=time.time(), limit=None)
                if f.get("ready"):
                    f["relearn"] = True
                self.fg_hops.clear()
                self.fg_adv.clear()
                self._hop_pending.clear()
                self.rebuild_cfg()
                self.sync_pending = True
                self.note(f"FloodGuard settings reset to its own values. It is learning this repeater's traffic again for "
                          f"{FG_LEARN_DAYS} days" + (", and keeps protecting with the recommended values meanwhile." if f.get("relearn") else "."))
                msg = f"FloodGuard is learning again for {FG_LEARN_DAYS} days"
            elif op == "fg_auto":
                k = str(body.get("key") or "")
                if k not in FG_AUTO_KEYS:
                    raise ValueError("that setting isn't learnt automatically")
                self.settings.pop(k, None)
                self.rebuild_cfg()
                self.sync_pending = True
                self.note(f"{META_BY_KEY[k]['label']}: back to automatic")
                msg = "Back to automatic"
            elif op == "clear_auto":
                # Hold each cleared block off, or the next decide() rebuilds it from the same evidence
                # and it looks like the clear did nothing.
                for k in [k for k, b in self.blocks.items() if b.get("source") != "manual"]:
                    b = self.blocks.pop(k)
                    if k.startswith("stem:"):
                        self.stem_memory.pop(k[5:], None)
                    if b.get("source") == "dedupe":
                        self.release_duplicate(b)   # forgiven: new copies start a new block
                    else:
                        self.suppressed[k] = now + 86400
                self.note("Cleared all automatic blocks")
                msg = ("Automatic blocks cleared. SpamGuard won't re-create those for 24 hours "
                       "(Blocks > Never blocked > Not re-blocked > Clear undoes that). New spam can still make new ones.")
            elif op == "dismiss_link":
                gid = str(body.get("id") or "")
                if not re.fullmatch(r"[0-9a-f]{10}", gid):
                    raise ValueError("Unknown link group.")
                if body.get("undo"):
                    self.links_dismissed.pop(gid, None)
                    msg = "Shown again."
                else:
                    self.links_dismissed[gid] = time.time()
                    msg = "Hidden for 7 days."
                self._save_state(force=True)
            elif op == "oh_advert_limit":
                on = bool(body.get("on"))
                r = self._api("POST", "/api/update_advert_rate_limit_config", {"rate_limit_enabled": on}, timeout=20)
                if not (isinstance(r, dict) and r.get("success", True) is not False):
                    raise ValueError("openHop didn't accept the change.")
                self.oh_adverts = dict(getattr(self, "oh_adverts", None) or {}, on=on)
                self.repeaters["ts"] = 0   # read it back from openHop on the next check
                self.note(f"openHop's own advert limit switched {'on' if on else 'off'} from FloodGuard's page")
                msg = f"openHop's advert limit is {'on' if on else 'off'}."
            elif op == "engine_on":
                self.engine_on_seen = False   # the next sync switches it on
                msg = "Switching on openHop's rule engine"
            elif op == "clear_suppressed":
                self.suppressed.clear()
            elif op == "clear_history":
                if str(body.get("confirm", "")).strip().upper() != "RESET":
                    raise ValueError("Type RESET to confirm clearing the spam history")
                n = sum(v.get("c", 0) + v.get("x", 0) for v in self.hist.values())
                self.hist.clear()
                self.catches.clear()
                self.held.clear()
                self.held_names.clear()
                self.signed_stats.clear()
                self._signed_ids.clear()
                self.note(f"Spam history cleared ({n} spam message{'' if n == 1 else 's'} over the last 8 days); "
                          "blocks, settings and the evidence log are unchanged")
                self._important = True
                msg = "Spam history cleared. The charts and Spam sources start again from now."
            elif op == "profile_save":
                name = str(body.get("name", "")).strip()[:40]
                if not name:
                    raise ValueError("Give the profile a name")
                if name not in self.profiles and len(self.profiles) >= MAX_PROFILES:
                    raise ValueError(f"At most {MAX_PROFILES} profiles; delete one first")
                self.profiles[name] = dict(self.current_profile(), saved=now)
                self.profile_in_use = name
                msg = f"Saved the current settings as '{name}'"
            elif op == "profile_import":
                p = self.check_profile(body.get("profile"))
                name = str(body.get("name") or (body.get("profile") or {}).get("name") or "Imported profile").strip()[:40]
                base, i = name, 2
                while name in self.profiles:
                    name, i = f"{base} ({i})", i + 1
                if len(self.profiles) >= MAX_PROFILES:
                    raise ValueError(f"At most {MAX_PROFILES} profiles; delete one first")
                self.profiles[name] = dict(p, saved=now)
                msg = f"Imported '{name}'. Nothing has changed yet: press Apply when you want to use it."
            elif op == "profile_apply":
                name = str(body.get("name", ""))
                if name not in self.profiles:
                    raise ValueError("That profile no longer exists")
                prev_who = _set_hist_who(f"Profile '{name[:40]}'")
                try:
                    self.apply_profile(self.profiles[name])
                finally:
                    _set_hist_who(prev_who)
                self.profile_in_use = name
                self.note(f"Applied settings profile '{name}'")
                msg = f"Settings profile '{name}' applied"
            elif op == "profile_delete":
                self.profiles.pop(str(body.get("name", "")), None)
                if self.profile_in_use not in self.profiles:
                    self.profile_in_use = None
            elif op in ("clear_held", "clear_recent"):
                self.view_marks[op.split("_")[1]] = now
                msg = "Cleared. Anything new still shows up here, and the evidence log keeps everything."
            elif op == "hide_source":
                hop = str(body.get("hop", "")).upper().strip()
                if not hop:
                    raise ValueError("Which repeater code?")
                self.hidden_sources[hop] = now
                msg = f"Removed {hop} from Spam sources. It comes back if spam arrives through it again."
            elif op == "reset_all":
                if str(body.get("confirm", "")).strip().upper() != "RESET":
                    raise ValueError("Type RESET to confirm starting again from scratch")
                self.reset_all()
                msg = ("SpamGuard is starting again from scratch: every block, setting and exception has been "
                       "cleared, and it's watching for spam afresh. The page shows what happens from now on; "
                       "the evidence log keeps everything.")
            else:
                raise ValueError("Unknown action")
            if op in self.LIGHT_OPS:
                # Marking messages, dismissing suggestions and the like: saved now, and any rule change goes out
                # with the next batch (a new hold still goes at once), so marking a long list isn't a write per click.
                self._important = True
                self.sync_pending = True
                if getattr(self, "_loop_alive", False):
                    self.wake.set()
                else:
                    self._save_state(force=True)
                    self.sync_policy()
            else:
                self.request_sync()
        return {"ok": True, "message": msg}


# --------------------------------------------------------------------------- web server
def load_page() -> str:
    for p in (os.path.join(HERE, "ui.html"), "/opt/openhop_spamguard/ui.html"):
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                return f.read()
    return "<h1>SpamGuard</h1><p>ui.html is missing - reinstall SpamGuard.</p>"


ACTIONS = {"dismiss_link", "oh_advert_limit", "trust_review", "accept_signer", "dismiss_signer", "unbind_signer", "unblock", "block_hop", "block_route", "mute", "hold_name_hop", "block_channel", "engine_on", "channel_blocking", "watch", "watch_many", "accept_route", "dismiss_route", "accept_type", "dismiss_type", "block_text", "mark_spam", "not_spam", "extend", "rule_action", "hop_mode",
           "forget_path", "allow_hop", "unallow_hop", "allow_sender", "unallow_sender", "forget_known", "allow_text",
           "unallow_text", "spoofed", "botsafe_keep", "add_channel", "add_openhop_channel", "profile_save", "profile_import", "profile_apply", "profile_delete", "remove_channel", "clear_auto", "clear_suppressed", "fg_start_now", "fg_auto", "fg_relearn",
           "allow_origin", "unallow_origin", "lockdown", "reset_all", "clear_history", "clear_held", "clear_recent",
           "hide_source", "label", "preview_now"}


class QuietServer(ThreadingHTTPServer):
    """Phones often hang up mid-response (screen locked, app switched). That's normal, so don't
    fill the log with tracebacks for it. At most MAX_CLIENTS requests are served at once; more are closed."""
    daemon_threads = True
    MAX_CLIENTS = 32

    def process_request(self, request, client_address):
        if not self.__dict__.setdefault("_slots", threading.BoundedSemaphore(self.MAX_CLIENTS)).acquire(blocking=False):
            self.shutdown_request(request)
            return
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()

    def handle_error(self, request, client_address):
        import sys
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def _risky_regex(p: str) -> bool:
    """A repeat inside another repeat, a choice inside a repeat, or a back-reference: the shapes that can take
    exponential time on a crafted name. Judged from the parsed pattern, so nesting depth doesn't hide them."""
    try:
        import re._parser as rp  # Python 3.11 and later
    except ImportError:  # pragma: no cover
        import sre_parse as rp  # type: ignore
    c = rp.__dict__.get("MAX_REPEAT") and rp or __import__("re._constants", fromlist=["x"])
    reps = {c.MAX_REPEAT, c.MIN_REPEAT} | ({c.POSSESSIVE_REPEAT} if hasattr(c, "POSSESSIVE_REPEAT") else set())

    def walk(seq, inside):
        for op, av in seq:
            if op in reps:
                lo, hi, item = av
                many = hi > 1
                if inside and many and lo != hi:   # a fixed count like {2} can't be split two ways
                    return True
                if walk(item, inside or many):
                    return True
            elif op == c.SUBPATTERN:
                if walk(av[-1], inside):
                    return True
            elif op == c.BRANCH:
                if inside or any(walk(b, inside) for b in av[1]):
                    return True
            elif op in (c.ASSERT, c.ASSERT_NOT):
                if walk(av[1], inside):
                    return True
            elif op in (c.GROUPREF, getattr(c, "GROUPREF_EXISTS", None)):
                return True
        return False
    try:
        return walk(rp.parse(p, re.I), False)
    except Exception:
        return True


def name_pattern_problem(p) -> str:
    """Why a sender-name pattern can't be used ("" when it can). Each pattern runs against every name heard, so
    one that can take exponential time on a crafted name (nested repeats, back-references) is refused."""
    p = str(p or "")
    if not p or len(p) > 120:
        return "must be 1 to 120 characters"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", FutureWarning)   # e.g. "[[" whose meaning will change in later Pythons
            rx = re.compile(p, re.I)
    except FutureWarning:
        return "uses a set inside a set or a doubled symbol in [ ], which later Pythons read differently"
    except re.error as err:
        return f"is not valid: {err}"
    if _risky_regex(p):
        return "has a repeat inside a repeat (or a back-reference), which can make checking a name very slow"
    t0 = time.perf_counter()
    for probe in ("a" * 18 + "!", "1a" * 9 + "!", "aA1-" * 5 + "!"):
        rx.search(probe)
    if time.perf_counter() - t0 > 0.02:
        return "is too slow to check against every name"
    return ""


LOCAL_SUFFIXES = (".local", ".lan", ".home", ".home.arpa", ".internal", ".localdomain", ".ts.net")


def host_is_local(host, allowed=()) -> bool:
    """Whether a Host header names this machine the way a home network would: an IP address, localhost, a
    name with no dots, a local suffix, or a name listed in allowed_hosts."""
    h = str(host or "").strip().lower()
    if h.startswith("["):
        h = h[1:].split("]", 1)[0]
    elif h.count(":") == 1:
        h = h.rsplit(":", 1)[0]
    if not h:
        return False
    try:
        ipaddress.ip_address(h)
        return True
    except ValueError:
        pass
    h = h.rstrip(".")
    return h == "localhost" or "." not in h or h.endswith(LOCAL_SUFFIXES) \
        or h in {str(a).strip().lower().rstrip(".") for a in allowed}


# Where a device may use the page without a password: this machine, home networks, and link-local addresses.
# Anything else (a VPN range such as Tailscale's 100.64.0.0/10, which internet providers also share between
# customers) must be added under trusted_networks, or the page password used.
LOCAL_NETS = tuple(ipaddress.ip_network(n) for n in (
    "127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16",
    "::1/128", "fc00::/7", "fe80::/10"))


def parse_networks(items) -> list:
    out = []
    for x in items or []:
        try:
            out.append(ipaddress.ip_network(str(x).strip(), strict=False))
        except ValueError:
            continue
    return out


def peer_is_local(addr, extra=()) -> bool:
    """Whether a connecting device is on this machine, a home network, or a network you listed as trusted."""
    try:
        ip = ipaddress.ip_address(str(addr or "").split("%", 1)[0])
    except ValueError:
        return False
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip.is_unspecified or ip.is_multicast:
        return False
    return any(ip.version == n.version and ip in n for n in (*LOCAL_NETS, *extra))


def hide_channel_keys(rules):
    """The rule list as shown to a reader: each channel's key replaced by a short fingerprint."""
    def walk(x):
        if isinstance(x, dict):
            if x.get("field") == "channel_hash" and isinstance(x.get("value"), str):
                return {**x, "value": "key#" + hashlib.sha256(x["value"].encode()).hexdigest()[:8]}
            return {k: walk(v) for k, v in x.items()}
        if isinstance(x, list):
            return [walk(v) for v in x]
        return x
    return walk(rules)


MAX_POST_BYTES = 1_000_000   # no change sent to the page is anywhere near this; a bigger one is refused unread

# What the browser may do with SpamGuard's page: its own scripts and styles, the map library from one place, map pictures
# from OpenStreetMap, talking only to SpamGuard itself, and never shown inside another site's frame.
PAGE_CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline' https://unpkg.com; "
            "style-src 'self' 'unsafe-inline' https://unpkg.com; "
            "img-src 'self' data: https://unpkg.com https://tile.openstreetmap.org https://*.tile.openstreetmap.org; connect-src 'self'; "
            "frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'")


def make_handler(guard: SpamGuard):
    page = load_page()

    class H(BaseHTTPRequestHandler):
        timeout = 30   # a connection that sends nothing for this long is closed

        def log_message(self, fmt, *args):
            log.debug("http: " + fmt, *args)

        def _key_ok(self) -> bool:
            key = guard.cfg.get("listen_api_key")
            return not key or hmac.compare_digest(str(self.headers.get("X-API-Key") or "").encode(), str(key).encode())

        def _peer_ok(self) -> bool:
            """Without a password, only devices on this machine or a private network get an answer. Someone who can
            reach this port from the internet (a forwarded port, a cloud machine) must use the page password."""
            if guard.cfg.get("listen_api_key"):
                return True
            return peer_is_local((self.client_address or ("",))[0], guard.trusted_nets)

        def _refuse_peer(self):
            return self._send(403, {"error": "This SpamGuard only answers devices on its own network until a page "
                                             "password is set (listen_api_key in the config). A VPN such as Tailscale "
                                             "can be added under trusted_networks."})

        def _host_ok(self) -> bool:
            """Without a password, only answer to names a home network uses (an address, localhost, a name
            with no dots, .local and the like, or allowed_hosts), so a web page elsewhere can't point its own
            domain at this SpamGuard and use it through someone's browser."""
            if guard.cfg.get("listen_api_key"):
                return True
            return host_is_local(self.headers.get("Host"), guard.cfg.get("allowed_hosts") or ())

        def _send(self, code, obj, ctype="application/json"):
            data = obj.encode() if isinstance(obj, str) else json.dumps(obj, default=str).encode()
            gz = len(data) > 2048 and "gzip" in (self.headers.get("Accept-Encoding") or "").lower()
            if gz:
                data = gzip.compress(data, compresslevel=5)   # much less to carry over a weak wifi link
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            if gz:
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self._safety_headers(ctype.startswith("text/html"))
            self.end_headers()
            self.wfile.write(data)

        def _safety_headers(self, html=False):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            if html:
                self.send_header("Content-Security-Policy", PAGE_CSP)
                self.send_header("X-Frame-Options", "DENY")

        def do_GET(self):
            try:
                return self._get()
            except (ConnectionError, TimeoutError):
                raise
            except Exception as e:
                tb = e.__traceback__
                while tb is not None and tb.tb_next is not None:
                    tb = tb.tb_next
                log.warning("A page request failed (%s%s)", type(e).__name__,
                            f" in {tb.tb_frame.f_code.co_name}, line {tb.tb_lineno}" if tb is not None else "")
                log.debug("page request failure", exc_info=True)
                return self._send(500, {"error": "Something went wrong reading that"})

        def _get(self):
            path = self.path.split("?")[0]
            if not self._peer_ok():
                return self._refuse_peer()
            if not self._host_ok():
                return self._send(403, {"error": "Unknown host name. Add it to allowed_hosts in the config to use it."})
            if path in ("/", "/index.html"):
                return self._send(200, page, "text/html; charset=utf-8")
            if path in ("/status", "/rules", "/diagnostics") and not self._key_ok():
                return self._send(401, {"error": "This SpamGuard needs its access key"})
            if path == "/status":
                t0 = time.monotonic()
                out = guard.status_now()
                guard.status_ms = round((time.monotonic() - t0) * 1000)
                if out is None:
                    return self._send(503, {"error": "starting", "starting": True})
                return self._send(200, out)
            if path == "/diagnostics":
                return self._send(200, guard.diagnostics())
            if path == "/rules":
                with guard.lock:
                    rules = guard.build_rules()
                return self._send(200, hide_channel_keys(rules))
            if path == "/handover":
                from urllib.parse import parse_qs, urlparse
                st = guard.handover_state((parse_qs(urlparse(self.path).query).get("key") or [""])[0])
                return self._send(200, st) if st is not None else self._send(403, {"error": "no handover under way"})
            if path == "/health":
                h = guard.health()
                return self._send(503 if h["state"] == "bad" else 200,
                                  {k: h[k] for k in ("state", "problems", "warnings", "uptime", "last_check", "checks",
                                                     "openhop_ok", "rules_expected", "rules_seen", "restarts",
                                                     "watchdog")} | {"version": VERSION})
            if path == "/evidence":
                if not self._key_ok():
                    return self._send(401, {"error": "This SpamGuard needs its access key"})
                from urllib.parse import parse_qs, urlparse
                q = parse_qs(urlparse(self.path).query)
                try:
                    days = max(1, min(60, int((q.get("days") or ["7"])[0])))
                except ValueError:
                    return self._send(400, {"error": "days must be a number"})
                scramble = (q.get("scramble") or ["1"])[0] != "0"
                places = (q.get("places") or [""])[0]
                folder = guard.cfg["evidence_dir"]
                body = (guard.evidence or EvidenceLog(folder)).export(days, scramble, places,
                                                                      private=tuple(guard.private_channels())).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
                self.send_header("Content-Disposition",
                                 f'attachment; filename="spamguard-evidence-{time.strftime("%Y%m%d")}'
                                 f'{"-scrambled" if scramble else ""}.jsonl"')
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self._safety_headers()
                self.end_headers()
                self.wfile.write(body)
                return
            return self._send(404, {"error": "not found"})

        def do_POST(self):
            if not self._peer_ok():
                return self._refuse_peer()
            if not self._host_ok():
                return self._send(403, {"error": "Unknown host name. Add it to allowed_hosts in the config to use it."})
            if not self._key_ok():
                return self._send(401, {"error": "This SpamGuard needs its access key"})
            # Changes only come as JSON. A browser won't send JSON to another site without asking first, so a
            # web page elsewhere can't quietly change SpamGuard's settings through someone's browser.
            if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
                return self._send(415, {"error": "Changes must be sent as JSON"})
            try:
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    return self._send(400, {"error": "The size of the change isn't a number"})
                if n < 0:
                    return self._send(400, {"error": "The size of the change isn't valid"})
                if n > MAX_POST_BYTES:
                    self.close_connection = True   # not read, so nothing of it is kept
                    return self._send(413, {"error": "That change is far bigger than SpamGuard ever sends"})
                body = json.loads(self.rfile.read(n) or b"{}")
                path = self.path.split("?")[0].strip("/")
                if path == "settings":
                    return self._send(200, guard.apply_settings(body))
                if path in ("check_update", "install_update"):
                    return self._send(200, guard.update_action(path, body))
                if path == "move_to_plugin":
                    return self._send(200, guard.start_move_to_plugin())
                if path == "openhop_fix":
                    return self._send(200, guard.request_openhop_fix("asked for on the page"))
                if path == "messages_for":
                    return self._send(200, guard.messages_for(body))
                if path == "quarantine":
                    return self._send(200, guard.quarantine(body))
                if path == "verdict":
                    return self._send(200, guard.give_verdict(body))
                if path == "people":
                    return self._send(200, guard.people(body))
                if path == "decisions_export":
                    return self._send(200, guard.export_decisions())
                if path == "backup_export":
                    return self._send(200, guard.export_backup())
                if path == "backup_import":
                    return self._send(200, guard.import_backup(body.get("backup")))
                if path == "decisions_import":
                    return self._send(200, guard.import_decisions(body.get("decisions")))
                if path in ACTIONS:
                    prev = _set_hist_who("You, on the page")
                    try:
                        return self._send(200, guard.action(path, body))
                    finally:
                        _set_hist_who(prev)
                return self._send(404, {"error": "not found"})
            except urllib.error.HTTPError as e:
                return self._send(502, {"error": f"Saved, but openHop returned HTTP {e.code} when applying rules"})
            except urllib.error.URLError:
                return self._send(502, {"error": "Saved, but openHop could not be reached to apply rules"})
            except Exception as e:
                return self._send(400, {"error": str(e)})

    return H


# --------------------------------------------------------------------------- config file
def load_config(path: Optional[str]) -> dict:
    cfg: dict[str, Any] = {}
    if path and os.path.exists(path):
        with open(path) as f:
            text = f.read()
        user = yaml.safe_load(text) if yaml else json.loads(text)
        if isinstance(user, dict):
            cfg.update(user)
    for old, new in LEGACY_KEYS.items():
        if old in cfg:
            cfg.setdefault(new, cfg.pop(old))
    if "action" in cfg and "mode" not in cfg:  # v4 and earlier
        cfg["mode"] = "protect" if cfg.pop("action") == "drop" else "monitor"
    cfg.pop("action", None)
    env_key = os.environ.get("OPENHOP_API_KEY")
    if env_key:
        cfg["api_key"] = env_key
    # Optional settings from the environment, mainly for Docker. The config file wins when both are set,
    # except for the token above.
    env = {"OPENHOP_URL": "openhop_url", "SPAMGUARD_MODE": "mode", "SPAMGUARD_SENSITIVITY": "sensitivity",
           "SPAMGUARD_LEVEL": "level",
           "SPAMGUARD_PASSWORD": "listen_api_key"}
    for var, key in env.items():
        if os.environ.get(var) and key not in cfg:
            cfg[key] = os.environ[var]
    if os.environ.get("SPAMGUARD_CHANNELS") and "hashtag_channels" not in cfg:
        cfg["hashtag_channels"] = [c.strip() for c in os.environ["SPAMGUARD_CHANNELS"].split(",") if c.strip()]
    data = os.environ.get("SPAMGUARD_DATA")
    if data:
        cfg.setdefault("state_file", os.path.join(data, "state.json"))
        cfg.setdefault("evidence_dir", os.path.join(data, "evidence"))
    return coerce_config(cfg)


def coerce_config(cfg: dict) -> dict:
    """Values from the config file or environment take the type of their default ("3" becomes 3, "yes" becomes
    True). One that can't be read that way is left out (the default is used) and logged, instead of stopping
    SpamGuard later."""
    for k in list(cfg):
        d, v = DEFAULT_CONFIG.get(k), cfg[k]
        if d is None or v is None or type(v) is type(d):
            continue
        try:
            if isinstance(d, bool):
                if isinstance(v, str) and v.strip().lower() in ("true", "yes", "on", "1"):
                    cfg[k] = True
                elif isinstance(v, str) and v.strip().lower() in ("false", "no", "off", "0"):
                    cfg[k] = False
                elif isinstance(v, (int, float)):
                    cfg[k] = bool(v)
                else:
                    raise ValueError(v)
            elif isinstance(d, int) and not isinstance(v, bool):
                f = float(v)
                cfg[k] = int(f) if f == int(f) else f
            elif isinstance(d, float) and not isinstance(v, bool):
                cfg[k] = float(v)
            elif isinstance(d, str):
                if isinstance(v, (list, dict)):
                    raise ValueError(v)
                cfg[k] = str(v)   # YAML reads an all-digit password or key as a number
            elif isinstance(d, list) and isinstance(v, (str, int, float)) and not isinstance(v, bool):
                cfg[k] = [str(v)]   # one item written without brackets
            elif isinstance(d, (list, dict)):
                raise ValueError(v)
        except (TypeError, ValueError, OverflowError):
            log.warning("Ignoring %s: %r in the config (expected something like %r)", k, v, d)
            cfg.pop(k)
    return cfg


def remove_rules(cfg: dict) -> int:
    """Take SpamGuard's rules (names starting "spamguard:") and its known-people list out of openHop,
    leaving everything else in place. Returns 0 when done."""
    url = str(cfg.get("openhop_url") or DEFAULT_CONFIG["openhop_url"]).rstrip("/") + "/api/policy"

    def call(method, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Accept", "application/json")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if cfg.get("api_key"):
            req.add_header("X-API-Key", str(cfg["api_key"]))
        with urllib.request.urlopen(req, timeout=15) as r:
            res = json.loads(r.read().decode() or "{}")
        if isinstance(res, dict) and res.get("success") is False:
            raise RuntimeError(res.get("error") or res.get("message") or "API error")
        return res

    try:
        res = call("GET")
        pe = dict((res.get("data", res) or {}).get("policy_engine") or {})
        rules = [r for r in (pe.get("rules") or []) if isinstance(r, dict)]
        keep = [r for r in rules if not SpamGuard.is_our_rule(r)]
        objects = pe.get("objects") if isinstance(pe.get("objects"), dict) else {}
        had_list = objects.pop("spamguard", None) is not None
        groups = objects.get("channel_hash_groups")
        if isinstance(groups, dict) and groups.pop("spamguard", None) is not None:
            had_list = True
            if not groups:
                objects.pop("channel_hash_groups", None)
        had_list = (objects.pop(OWNER_KEY, None) is not None) or had_list
        if len(keep) != len(rules) or had_list:
            pe["rules"], pe["objects"] = keep, objects
            call("POST", {"policy_engine": pe})
        print(f"Removed {len(rules) - len(keep)} SpamGuard rule(s); {len(keep)} of your own rule(s) left in place.")
        return 0
    except Exception as e:
        print(f"Could not update openHop's rules ({e}).", file=sys.stderr)
        return 1


def verify_build(path: str, repo: str, get=None) -> str:
    """The script updater's check of a downloaded release file: GitHub must hold a build record (attestation) for
    this exact file from this project's release workflow, signed through Sigstore (attestation_ok). Returns ""
    when it checks out, otherwise why not."""
    data = open(path, "rb").read()
    digest = hashlib.sha256(data).hexdigest()
    url = f"https://api.github.com/repos/{repo}/attestations/sha256:{digest}"

    def fetch(u):
        req = urllib.request.Request(u, headers={"User-Agent": "SpamGuard-updater", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read(4_000_000).decode("utf-8", "replace"))
    try:
        got = (get or fetch)(url)
    except urllib.error.HTTPError as e:
        return "GitHub has no build record for this file" if e.code == 404 else f"couldn't ask GitHub (HTTP {e.code})"
    except Exception as e:
        return f"couldn't ask GitHub ({e})"

    def more():
        try:
            return fetch_sigstore_root()[0]
        except Exception:
            return None
    return "" if attestation_ok(got, digest, repo, SpamGuard.RELEASE_WORKFLOW, more=more) else "the build record didn't check out"


def main():
    ap = argparse.ArgumentParser(description="openHop SpamGuard")
    ap.add_argument("--config", default="/etc/openhop_spamguard/config.yaml")
    ap.add_argument("--once", action="store_true", help="check once, print a summary, exit")
    ap.add_argument("--verbose", "-v", action="store_true")
    ap.add_argument("--verify-build", metavar="FILE", help="check a downloaded release file's build record, then exit")
    ap.add_argument("--repo", default="flackrat/openhop-spamguard", help=argparse.SUPPRESS)
    ap.add_argument("--remove-rules", action="store_true",
                    help="take SpamGuard's rules and known-people list out of openHop, then exit (used when removing it)")
    args = ap.parse_args()
    if args.verify_build:
        why = verify_build(args.verify_build, args.repo)
        print("build record OK" if not why else why)
        raise SystemExit(0 if not why else 1)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    if AES is None:
        raise SystemExit("pycryptodome missing - run with openHop's venv python: "
                         "/opt/openhop_repeater/venv/bin/python spamguard.py, or pip install pycryptodome")
    if args.remove_rules:
        raise SystemExit(remove_rules(load_config(args.config)))
    guard = SpamGuard(load_config(args.config))
    if not guard.cfg.get("api_key") or "PASTE" in str(guard.cfg.get("api_key")):
        log.error("No openHop API key set - edit %s", args.config)
    if args.once:
        guard.poll_once()
        s = guard.status()
        print(json.dumps({"mode": s["mode"], "health": s["health"], "summary": s["summary"],
                          "blocks": [b["describe"] for b in s["blocks"] if b["source"] != "dedupe"],
                          "recent": [f"{m['time']} {m['path']} {m['sender']}: {m['text'][:60]}" for m in s["recent"][:15]]},
                         indent=2, default=str))
        return
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    guard.snapshot_settings("started")
    servers: list = []

    def serve() -> bool:
        try:
            srv = QuietServer((guard.cfg["listen_host"], int(guard.cfg["listen_port"])), make_handler(guard))
        except OSError:
            return False
        servers.append(srv)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return True

    if not serve():
        if not IN_PLUGIN:
            raise SystemExit(f"Port {guard.cfg['listen_port']} is already in use - is another SpamGuard running?")
        # As a plugin, the port may still belong to the SpamGuard this one is taking over from: keep
        # protecting the repeater and open the page as soon as the port is free.
        log.warning("Port %s is in use (another SpamGuard?); the web page will open when it is free",
                    guard.cfg["listen_port"])

        def retry():
            while not stop.is_set() and not serve():
                stop.wait(5)
            if servers:
                log.info("Web page now open on port %s", guard.cfg["listen_port"])
        threading.Thread(target=retry, daemon=True, name="port").start()
    log.info("SpamGuard %s running in %s mode - web page on port %s", VERSION, guard.cfg["mode"], guard.cfg["listen_port"])
    sd_notify("READY=1")
    try:
        guard.run(stop)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        if guard.evidence is not None:
            guard.evidence.flush(force=True, keep_days=guard.cfg["evidence_days"])
        guard._save_state(force=True, final=True)
        if IN_PLUGIN:
            guard.release_on_stop()
        for srv in servers:
            srv.shutdown()


if __name__ == "__main__":
    main()
