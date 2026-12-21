# Advanced

Click a heading to expand it.

<details>
<summary><b>The web page</b></summary>

- **Menu**: a side menu like openHop's own (a slide-out menu on phones), with SpamGuard's and FloodGuard's versions at the top and FloodGuard's state (Learning, On, Flood, Off) next to its name. **Overview**, **Protection** (blocks with the emergency Lockdown, channels with the wardriving option, FloodGuard), **Monitoring** (messages, spam sources) and **System** (health, updates, help).
- **FloodGuard page**: what it's doing now and what it has learnt, flood packets per hour, how busy the radio was, interference on the channel with recorded episodes, its off switch; its settings are a tab on the same page (Advanced). Advanced adds activity (with campaigns and the evidence log), settings (in collapsible groups with a search box), exceptions and the evidence log.
- **Overview**: mode, the protection level slider (with what each level would have held on your own traffic), and the numbers at a glance: spam stopped, spam missed, spam's share of channel traffic, airtime saved, messages to review, known people. Charts show the last 24 hours, the last 7 days, and which hours of the day spam usually arrives, with a switch to show FloodGuard's flood packets alongside.
- **Messages**: the one place messages are listed. It opens on **To review**, the messages SpamGuard would like your answer on, and can be filtered by what happened (stopped, missed spam, not passed on, delivered) or to what you have answered. **Stopped, may be real** marks a stopped message from a real-looking name; those wait under To review. **Not passed on** means openHop didn't pass it on although SpamGuard had nothing against it, usually FloodGuard's hop limit while the radio was busy, and needs no answer. A message you have answered is listed under Answered only. Copies are grouped, there is a search box and the reason for each. A message takes one of two answers, **Spam** or **Not spam**; SpamGuard chooses what to do, says what it did, and **Take it back** undoes it. **Not spam** on a held message trusts that name on the message's channel only (use **Trust** on **People** to trust it everywhere), and **Spam** on a trusted name's message ends its trust. Once answered, a message and its copies leave To review. The Overview's numbers open Messages already filtered.
- **Spam and flood sources**: where spam enters the mesh, on a map and in a table with Block / Never block buttons. A repeat spammer heard through several repeaters is shown as one sender, and circles can be sized by messages or senders. SpamGuard works out where each spam message most likely entered the mesh, learning from repeater adverts as it goes, so short repeater codes shared around the country don't scatter the map; it can optionally use the public MeshCore map to place far-away repeaters. The map only shows entry points it is sure of; rough guesses are not shown, and the page says so when nothing is confirmed. Places are estimates: routes name repeaters by a short code several can share, so each place says how sure it is, and repeater codes elsewhere on the page link straight to it. The map fills the window, with the list of places beside it; choosing a place shows its evidence in a side panel, including whether each possible repeater's advertised location has stayed put. The map needs internet access on the device viewing the page; the table works without it.
- **Settings advisor** (on the Overview): waits until it has seen at least 3 days and 200 messages and your busy times have settled, showing how far along it is. Then it suggests a protection level, and whether to start stopping bots on Public or repeat sends, each with the reason and a **Use this** button. It changes nothing by itself unless you switch on **Auto** under the protection level slider. Auto follows the level suggestion once the advisor is ready: it tightens by up to 10 points at a time (at most every half hour), loosens by 5 points a day only after a gentler suggestion has held for 3 days, never goes above the ceiling in Settings (80 by default), holds still for a day after you mark a message as fine, and steps back once if a message is marked fine after it tightened. Setting the level yourself switches Auto off. Moving the slider only previews a level, and **Apply** saves it.
- **Machine traffic.** A message that looks like a program talking (a Reticulum fragment sent over a channel as `RNS:` and base64, or one long unbroken run of encoded characters) is counted, flagged `machine` in the evidence log, and explained in Messages. Nothing is held for being machine traffic; the ordinary checks still apply to it. From 6.28.0 the Overview shows how many machine messages came in over the last 24 hours, how many were Reticulum, their airtime and a small per-hour bar.
- **Answering several at once**: tick messages in **Messages** (shift-click ticks a range, **Select all** ticks every one shown), then answer them in one go. An answer that covers several names asks for a second press first.
- **Incidents**: a message that belongs with others offers **See the whole incident**: what happened, why it was flagged, who is involved, the facts for and against, and what each answer will do. Messages join by similar wording or by the same unknown name (a known name never joins two incidents), only to show and answer them together. If an incident belongs to a linked campaign, the screen says why and can select the whole campaign. **Take back my answers** undoes every answer given on the incident, after a second press, and says what it covers. An answer that covers different messages asks for a second press, and an incident says when part of it is past the list's row limit.
- **How the blocks are doing**: on the Blocks page, a seven-day table per block of what it caught, how many of those you called spam or not spam, how long it holds and whether it still catches anything. Counts only; it never changes a block. Each name on **People** also lists its recent moves between stages for thirty days, with a short reason. Names tagged as scheduled bots on People say why, in numbers.
- **Catching up** (a line under the summary at the top of the Overview, shown only when it applies): after a restart or a busy spell SpamGuard reads older packets it missed. It says how much is still to read, how much was read after a gap, how much was left out because it was too old or unreadable, and when it can't confirm the older packets are complete because openHop hasn't answered. Counts of time only; nothing is blocked because of it.
- **Experimental** (in Settings, hidden until you switch on **Show experimental features**): newer ideas still being tested. Each is off by default, says what it does and what could go wrong, and starts by only counting. Features you have switched on always stay visible. Today they are a note on whether a route looks genuine, holds that follow spam to every channel, a hold on app-packed text (text some companion apps pack so that only the same app can read it) from names SpamGuard doesn't know, stopping machine messages, three added in 6.64.0 (ending quiet holds from your Spam answers after a day, catching repeats that change a little each time, and letting a newcomer behind a blocked repeater become known), ranking the possible repeaters for a shared route code on the map by what supports each (6.65.0; it never names a source), and sparing a real person's short routes when a copy of their name is held (6.65.0), and congestion holds (while the radio is congested, one repeater flooding in one kind of packet has that kind held for a few minutes; it has a watch-only mode). Spotting reworded spam from your marks moved out of Experimental in 6.41.0 and is on by default (under Blocking by message text, with a record-only switch).
- **Small Pis.** A change on the page (a label, a setting, the level) is answered straight away. Saving to the disk and rewriting openHop's rules follow a moment later in the background, and openHop is never waited on while SpamGuard's other work is held up.
- **Channels.** Each channel SpamGuard reads has a **Block spam here** switch; switched off, the channel is only read and counted. SpamGuard's own holds stay on the channel where the spam was seen unless you switch on the experimental option below the list, which lets them follow it to every channel.
- **Every channel.** A mute, a copy hold or a text block you add can cover every channel SpamGuard reads, so you don't need one per channel. Pick "every channel" when you add it, or change the channel of any block you added under Blocks.
- **Two SpamGuards in step.** In Settings, **Export my blocks and exceptions** saves the blocks, mutes and exceptions you added yourself to a file; **Import from another SpamGuard** adds them to this one. Importing never removes or shortens anything, a block you already have keeps whichever end is later, and blocks for a channel this SpamGuard doesn't read are left out and named. Channel keys and what SpamGuard learnt by itself are never in the file.
- **Long lists** (messages, blocks, activity) show 10 at a time with **Show more**.
- **Advanced** (switch at the bottom of the menu): every setting with what it does and a "Watch out" note on its side-effects, per-block controls, per-repeater statistics, spam campaigns, exceptions (trusted senders, the known people list with Trust and Forget, repeaters and texts never blocked), settings profiles, the evidence log and an activity log. Channels have their own page in the menu.

</details>

<details>
<summary><b>Known people, links and Lockdown</b></summary>

SpamGuard keeps a list of names it has seen sending genuine messages. The list goes into openHop as a policy object, `@spamguard.known_senders`, with one "let known people through" rule, placed after your own rules. The blocks below that rule never stop a known name:

- **Repeater blocks** block messages that *start at* the spam repeater, except known people, and end a while after the spam through it stops (Advanced > Timing). A message that only passes through that repeater on a longer route is not held. People held this way who don't look like spammers are listed in **Messages** under **To review**, with a **Not spam** button. The older "passing through" choices are still in Advanced.
- **Route blocks you add yourself** hold messages whose first repeaters are the ones you give, in that order (for example `27>B1`), for spam that always starts the same way. They are much narrower than blocking the first repeater, and known people still get through. Add one in Blocks, or with **Block route** on a spam message in Messages. Until openHop can check the order of a route, your repeater holds any message that passes through all of them.
- **Suggested route blocks.** When many brand-new names suddenly start on the same first two repeaters, Blocks suggests blocking that route, with **Block it** and **Not now**. It looks at names, routes and timing only, never at what a message says, and nothing happens until you press the button. How quick it is follows the protection level. An optional setting, off by default, lets SpamGuard apply it for you, for a limited time and at most three at once.
- **Narrower automatic blocks.** When the only sign against a repeater is brand-new names and nearly all of them started on one route, SpamGuard blocks just that route rather than everything through the repeater. Made-up names and spam campaigns still block the whole repeater.
- **A rush of new names.** When many brand-new names arrive on a channel through a few repeaters, new names are held there for a short while, only through those repeaters, and the hold ends by itself once the rush stops. People SpamGuard knows get through. Blocks says why a hold is still in place and when it ends.
- **Look-alike letters.** A name written with look-alike letters can't become known by talking. Marking its message **Not spam** trusts that exact spelling on that channel and stops it being listed for review on every channel. That is not trust: a message only carries a name, so SpamGuard can't tell who is behind it, and the checks still apply. Undo, a Spam answer, Stop trusting, or trust ending on any channel (for example the name repeating itself) takes it back, and the name is checked again.
- **Floods that aren't channel text.** When one first repeater (or up to four together) sends most of the flooded requests, anonymous requests or group data your repeater hears, Blocks suggests holding that kind of packet from that repeater for a while, with **Hold them** and **Not now**. A repeater suddenly passing on far more adverts than it usually does is suggested too, but adverts are never held without you, because holding them can cut your repeater off. These packets are encrypted, so only counts, routes and timing are used; channel and direct messages are never held by this. How quick it is follows the protection level. An optional setting, off by default, applies it for you, at most three at once.
- **Signed messages (optional).** When turned on in Settings, SpamGuard counts signed channel messages, checks each signature against the sender's advertised key, and shows the totals and the airtime they use on the Overview. It can suggest trusting a known person's key, so a copy of their name can't borrow their trust: once you accept, a message under their name without their signature is treated as a stranger, and held from repeaters they never use. Otherwise it never holds anything back for being signed or unsigned, and keeps only counts and short key ids.
- **Links from names it doesn't know** are held while a spam campaign is under way. Advanced > Known people can make this always or never.
- **Text blocks you add yourself** only ever stop names SpamGuard doesn't know yet.
- **Lockdown** (at the bottom of the Blocks page): for 30 minutes to 2 hours, only known names get through on the channels SpamGuard reads. New people are held too, so it's for heavy attacks only. The lockdown ends by itself. During a big flood from many repeaters at once SpamGuard starts a 15-minute lockdown itself, and again while the flood lasts (Advanced > Blocking by source repeater can turn that off).

Things to know:

- How quickly a name becomes known is adjustable (Advanced > Known people), and the **People** page lists everyone it has heard: how far it trusts each name and why, where they are usually heard from, and the last route they were heard by (flagged when it isn't one they normally use). A name SpamGuard keeps having to stop is shown as **Held**, with how many of its messages were held, what is holding it now, and any other name that carried on the same message; **Trust** ends those holds if it got the wrong person. It also shows your spam and not-spam answers on each name (a name you've answered both ways is flagged and stays listed), how close a new name is to being known, and where a name is trusted. A name can be put **on watch**: it is treated as a stranger until its messages have looked normal for a while, then it comes off watch by itself. Your spam answer on a known name does this for you. Names that never become known are dropped a week after they were last heard, so the list doesn't fill with throwaway names. **Trust** (everywhere) and **Forget** are there too. **Not spam** on a held message trusts the name on that channel only, and a **Spam** answer on a trusted name ends its trust. An answer that goes against what SpamGuard saw, such as a message you marked as spam before, is asked about first. On a message from a name SpamGuard knows, **Spoofed** means someone is using their name, as opposed to **Spam**, which means they sent it. A companion's signed advert ties its name to its device, so People can show other names that device has used lately and flag a name used by more than one device (**Changes name** lists them); this only informs, it holds nothing. An experimental setting can add a note on whether a route looks genuine, shown on the People page and on a message. Automatic campaign blocks apply to everyone, because spammers copy known names, but one that keeps catching regulars heard from their usual repeater removes itself.
- Names are forgotten after a long silence. The list is in openHop's `policy.yaml`; channel names are public anyway, but bear it in mind if you share that file.

</details>

<details>
<summary><b>Health and self-repair</b></summary>

The **Health** panel on the page shows whether SpamGuard is working: how long it has been running, when it last checked, whether openHop is answering, whether all its rules are in place in openHop, and how many times it has restarted. Advanced adds the repeater computer's temperature, memory, disk and load.

SpamGuard looks after itself:
- **Restarts if it hangs or crashes.** As a plugin (or in Docker) it watches its own checking loop and quits if it ever gets stuck, and openHop (or Docker) starts it again. The older install checks in with systemd after every pass instead, and systemd restarts it if it stops checking in for 90 seconds.
- **Puts its rules back.** Once a minute it confirms openHop still has exactly its rules (after an openHop restart, restore or manual edit), and restores them if not. Your own rules are never touched.
- **Keeps protecting while down.** The rules live in openHop, so blocking carries on even if SpamGuard is stopped. Blocks just don't expire or update until it's back.
- **Measures openHop's delay.** The page shows how far behind real time openHop's packet list is and warns when it is 30 seconds or more behind, because spam copies arriving in that gap get through before a block starts. Each evidence-log line also records how late SpamGuard saw the message.
- **Notices a deaf radio.** If openHop reports no new packets of any kind for 20 minutes, the Health panel warns that its radio may have stopped receiving.
- **Asks openHop for as little as possible.** SpamGuard reads only packets newer than the last ones it saw, using a query openHop's database answers from its time index (older openHop versions fall back to the recent packet list).
- **Warns early.** Health warns when the disk has under 200 MB free, memory is under 10% free, the repeater computer reaches 70 °C (a problem at 80 °C), a check takes longer than the gap between checks, talking to openHop fails 20 or more times in an hour, or openHop's repeater service isn't running.

As a plugin, openHop's **System > Plugins** page shows whether SpamGuard is running, with a **Logs** button. On the older install, quick checks from the command line:
```
systemctl is-active openhop-spamguard          # "active" = running
curl -s http://127.0.0.1:8091/health           # "state": "ok" / "warn" / "bad"
systemctl show openhop-spamguard -p NRestarts  # how many times systemd has restarted it
```
`/health` returns HTTP 200 when healthy and 503 when something is wrong, so it can be watched by a monitoring tool such as Uptime Kuma.

<a id="field-self-check"></a>**Field self-check.** `tools/fieldcheck.js` is a read-only self-check you can paste into the browser console with the SpamGuard page open: it summarises the last 12 hours from SpamGuard's own status and evidence log (whether it stayed up, whether any blocked spam was forwarded or any genuine message dropped, and what the spam map shows). The script only ever reads the log with names scrambled, and never the lists of people in the status.

</details>

<details>
<summary><b>openHop running behind</b></summary>

Most repeaters never see this. If the Health panel shows **openHop delay** in minutes rather than seconds, openHop is struggling to save the packets it hears (usually an older Pi with a large packet history), so SpamGuard sees spam late. Health then suggests a fix to run. Keeping 7 days of packet history instead of 31 also helps: see [docs/openhop-fresh-install.md](openhop-fresh-install.md).

</details>

<details>
<summary><b>Blocked spam still getting through (openHop rule-check fix)</b></summary>

openHop's rule checker has a bug that can mix up one channel message with an earlier one, so spam a rule should stop is sometimes passed on, or a genuine message dropped.

SpamGuard has a one-line fix for it, which keeps a copy of openHop's original file. On the older install it applies the fix automatically and puts it back if an openHop update removes it (turn that off under Advanced > Settings > Updates). A plugin can't change openHop's own files, so as a plugin the Health page tells you when the fix is missing and gives the one command to run on the repeater computer. If openHop itself runs in Docker the fix can't be applied, and openHop's own fix is the cure. `sudo bash tune-openhop.sh --undo` removes it. The bug has been reported to openHop ([#520](https://github.com/openhop-dev/openhop_repeater/issues/520)); once their own fix is released, SpamGuard sees it isn't needed and the Health page recommends updating openHop instead.

SpamGuard also reads openHop's own record of what happened to each message, so any spam openHop passes on despite a block is counted as let through, and the Overview says so.

</details>

<details>
<summary><b>Updating</b></summary>

SpamGuard looks for a new release once a day (you can turn that off in Advanced > Updates) and shows it in the **Updates** section of its page, with what's new. Nothing is installed until you press **Update**, unless you turn on **Automatic updates**. The Overview offers it once, with the reason and a **Not now** button; after that it lives under Settings > Updates. With it on, a new version installs by itself a couple of hours after it comes out, so a faulty one can be withdrawn first, and SpamGuard looks every 6 hours instead of once a day. Either way your settings, blocks and learnt routes are kept. Automatic updates aren't available in Docker, where updating is up to you.

**Counting installs.** Once a day SpamGuard downloads the small checksum file of the newest release and discards it. GitHub counts downloads of release files, and that total is the only way the developer can see roughly how many repeaters run SpamGuard. The request carries no name, key, location, version or identifier; GitHub sees the repeater computer's internet address, as it does for any update check. Turn it off with **Count this repeater in SpamGuard's user numbers** under Settings > Updates. Setting **Look for new versions on GitHub** to **Only when I press Check** stops every automatic contact with GitHub: the version check, the count and automatic updates.

As a plugin, **Update** fetches the new plugin file, hands it to openHop and openHop restarts SpamGuard on it. In Docker, run `docker compose pull && docker compose up -d`. On the older install, if the new version doesn't start, the previous one is put back automatically; from the command line:

```
sudo bash /opt/openhop_spamguard/update.sh --check          # installed and latest versions
sudo bash /opt/openhop_spamguard/update.sh                  # install the latest release
sudo bash /opt/openhop_spamguard/update.sh --version v5.9   # install a particular release (also to go back)
```

Or, from your clone: `git pull && sudo bash install.sh`.

**If a plugin update stops, or SpamGuard disappears from openHop's Plugins page.** Before it changes anything, the Update button checks that the new version's libraries (PyYAML and pycryptodome) can be installed from ready-made builds on your machine. If they can't, it stops and says so, with nothing removed, and offers **Update anyway**. The check matters on a Raspberry Pi 3 (or any small Pi), because openHop would otherwise compile the library from source, which can take longer than openHop waits. If that is cut short, the old version is already gone and SpamGuard stays uninstalled until you add it again. To get it back, download `openhop_spamguard-<version>-py3-none-any.whl` from the [latest release](https://github.com/flackrat/openhop-spamguard/releases/latest) and upload it on openHop's **Plugins** page. Your settings and everything learnt are kept in the plugin's data folder and come back with it. From 6.5.5 the plugin asks for PyYAML the way its published files spell it, which avoids the compile on Raspberry Pi OS Bookworm (pip 23.0 otherwise rejects the ready-made build over the capital letters).

How the button works: SpamGuard runs as an ordinary user, so it can't install software. Pressing Update leaves a request file that a small root-owned systemd service (`openhop-spamguard-update`) carries out. It only ever downloads tagged releases of this repository over HTTPS. Changes are listed in [CHANGELOG.md](../CHANGELOG.md).

</details>

<details>
<summary><b>Uninstalling</b></summary>

**Plugin:** on SpamGuard's page press **Pause** and wait a minute (that takes its rules back out of openHop), then uninstall it in openHop under System > Plugins. The plugin's data folder goes with it unless you keep it.

**Older install:**

```
sudo bash /opt/openhop_spamguard/uninstall.sh
```

The script stops SpamGuard, takes its blocking rules (names starting `spamguard:`) back out of openHop, and removes its program, config, data and services. openHop, its settings and any rules you made yourself are left alone.

- `--keep-evidence` keeps the evidence log in `/var/lib/openhop_spamguard/evidence`.
- `--undo-speed-fix` also puts openHop's original packet-count setting back. Otherwise the speed fix stays, as it only makes openHop faster.
- If you chose 7 days of packet history at install, openHop keeps that. To go back to its default, set `sqlite_cleanup_days: 31` in `/etc/openhop_repeater/config.yaml` and restart openHop.

On versions before 5.8.3, which don't have `uninstall.sh`, run it from a fresh download:

```
git clone https://github.com/flackrat/openhop-spamguard.git /tmp/sg && sudo bash /tmp/sg/uninstall.sh
```

</details>

<details>
<summary><b>Evidence log and replay</b></summary>

Switch on **Keep an evidence log** in Advanced > Settings > SpamGuard. SpamGuard then writes one line per channel message to `/var/lib/openhop_spamguard/evidence/` (one file per day, kept 7 days by default). Each line records the route, sender, text, every spam signal, which rule caught it, and your **This is spam** / **Not spam** answers. Block changes and settings are recorded too. A restart never writes the same message into the log twice.

Download it from Advanced > Evidence log. **Names scrambled** replaces every name and @mention with a code (keeping its spam score and shape), so it can be shared safely. Delete or replace any scrambled log shared before 6.42.0.

Genuine repeated safety or event messages are what the release button and the known people list are for. If you like, put a contact line in your repeater description so a person can ask you about a hold. A human decides; nothing is released automatically on appeal.

Replay a log with different settings to see what would have been caught, missed or wrongly blocked. On the older install it's already on the repeater computer; otherwise use a copy of this repository (`python3 replay.py ...`, with `pycryptodome` and `pyyaml` installed):
```
/opt/openhop_repeater/venv/bin/python /opt/openhop_spamguard/replay.py spamguard-evidence.jsonl --details
/opt/openhop_repeater/venv/bin/python /opt/openhop_spamguard/replay.py spamguard-evidence.jsonl --set dedupe_seconds=600
/opt/openhop_repeater/venv/bin/python /opt/openhop_spamguard/replay.py spamguard-evidence.jsonl --recorded follow
```
`--levels 50,90` replays at the protection levels you name instead of the three presets, so you can test the level you actually use. `--recorded follow` replays with the settings you really had, each change applied at the time you made it; `--recorded last` uses the last ones throughout. Without either, it tests the defaults, which shows what a change would do but not what happened.

The more messages you label, the more useful the replay report is.

</details>

<details>
<summary><b>Rotating-identity protection</b></summary>

- The protection needs history: SpamGuard learns normal routes as it runs (kept for 7 days by default). Right after installing, few repeaters are "known", so a rotation block may also hold back a genuine new repeater on that route until you allow it.
- The protection only triggers on strong spam signs, never on ordinary traffic from new repeaters, and never blocks a route that people who've been chatting for a while depend on.
- The rules are placed after your own openHop rules, so the "let through" exceptions never override anything you set up.
- Because of what openHop's rules can express, a rotation block can occasionally hold back a genuine message on a similar route. Anything that looks genuine shows in **Messages** under **To review**, where **Not spam** lets it through.

</details>

<details>
<summary><b>Requirements and tested systems</b></summary>

- **Plugin (recommended):** openHop 1.1.2 or later with its plugin manager running, however openHop is installed. **Older install:** openHop installed natively on Debian-style Linux with systemd, plus `curl` for updates (both standard on Raspberry Pi OS). **Docker:** any host running openHop in Docker; images for 64-bit and 32-bit Pi and for PCs (see [docs/docker.md](docker.md)).
- **Hardware:** a Raspberry Pi 3 or better. A Pi Zero 2 W should cope but hasn't been tested.
- **Software:** Python 3.9 or newer, which openHop already provides. The only libraries are pycryptodome and PyYAML, which openHop already uses. No internet needed apart from the optional update check and map directory.
- **Space:** about 125 KB to download and under 1 MB installed. The working file (about 150 KB) is saved at most every 5 minutes unless something important changes, about 33 MB of writes a day; openHop's own packet database writes far more, which is why the installer offers to keep 7 days of packet history. The evidence log is off unless you turn it on, then about 1 to 3 MB a day kept 7 days (allow 10 to 20 MB). Everything else it remembers is capped and forgotten after a while. On a Raspberry Pi, a "High Endurance" or A2 SD card is a good idea; on a PC or in Docker any disk is fine.
- **Memory and CPU:** about 50 MB of memory at its busiest in a three-hour attack simulation, a few milliseconds per check, at most about one check a second however busy the mesh gets. The older install runs at lower priority than openHop, with memory limits of 250 MB (soft) and 400 MB (hard).
- **Limits on what it writes into openHop:** "Most rules at once" defaults to 300 and can't go above 500, covering every rule SpamGuard writes. Text blocks last at most a week; your own rules are never changed.
- **Tested** on Raspberry Pi OS (32-bit, Pi 3) in daily use, as the older install and as the plugin on openHop 1.1.5, and with openHop 1.1.5 on Ubuntu 24.04 (x86_64) as the plugin, the older install moved to the plugin, and a Docker container. Python 3.10 to 3.13. Works with 1-, 2- and 3-byte path hashes and with hashtag channels (add them on the Channels page).

</details>

<details>
<summary><b>Limits</b></summary>

SpamGuard only controls what **your** repeater forwards. People within range of the spammer will still hear them, so the more repeaters near the source that filter, the better. SpamGuard can't read private channels or direct messages unless you add the channel key.

**Repeater blocks match the repeater anywhere on a message's route.** openHop's rules can't yet say "this message *started* at repeater X", only "repeater X appears somewhere in its route". So a genuine message that merely passes through a blocked repeater, or comes from another repeater sharing its short code, can be held too. SpamGuard softens this by letting known people through, ending repeater blocks soon after the spam stops, and listing anything that looks genuine in **Messages** under **To review**, where **Not spam** lets it through. A first-hop field that would fix this properly has been requested from openHop in [issue #519](https://github.com/openhop-dev/openhop_repeater/issues/519); a 👍 there helps. SpamGuard will use the field once openHop has it.

</details>
