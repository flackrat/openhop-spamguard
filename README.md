# openHop SpamGuard, with FloodGuard

https://github.com/user-attachments/assets/d4cef5a2-08c4-4d54-a48e-8aa3d7f5f175

_SpamGuard in 57 seconds, with sound. Contains flashing patterns and fast colour changes. Names, messages and screens are made up; the attack figures are from simulated tests ([test scorecard](docs/test-scorecard.md))._

![version](https://img.shields.io/github/v/release/flackrat/openhop-spamguard)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/15768/badge)](https://www.bestpractices.dev/projects/15768)
[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/flackrat/openhop-spamguard/badge)](https://scorecard.dev/viewer/?uri=github.com/flackrat/openhop-spamguard)
[![Tests](https://github.com/flackrat/openhop-spamguard/actions/workflows/tests.yml/badge.svg)](https://github.com/flackrat/openhop-spamguard/actions/workflows/tests.yml)
![CodeQL](https://github.com/flackrat/openhop-spamguard/actions/workflows/codeql.yml/badge.svg)
![Audit](https://github.com/flackrat/openhop-spamguard/actions/workflows/audit.yml/badge.svg)

> **Spam on your mesh, stopped at the door.** SpamGuard spots spam as it happens and your repeater stops passing it on. No block lists to keep up; regulars carry on chatting.
>
> **FloodGuard** (inside SpamGuard, with its own version number) holds back far-travelled telemetry, adverts and other flood packets when your radio gets too busy. People's messages get through.

SpamGuard runs inside [openHop](https://docs.openhop.dev/) as a plugin. It watches the channel messages and airtime your repeater hears and tells openHop not to pass spam and floods on. What it blocks is spam *behaviour*, never people or opinions.

> ### Quick start: five minutes, the plugin way
> You need a repeater running **openHop 1.1.2 or later** (check under System in openHop's dashboard). This is the recommended way for everyone; you can skip the other install options further down.
>
> 1. **Download** the file ending `-py3-none-any.whl` from the [latest release](https://github.com/flackrat/openhop-spamguard/releases/latest).
> 2. **Install it:** in openHop's dashboard go to **System > Plugins > Install wheel** and choose that file.
> 3. **Make a token:** openHop dashboard > **System > API Tokens** > create one, and copy it.
> 4. **Give SpamGuard the token:** on the Plugins page press **Config** in SpamGuard's row, paste the token into `api_key`, press **Save**, then **Enable**.
> 5. **Open it:** press **Open** in SpamGuard's row. It starts in **Monitor**, which only shows what it *would* stop. After a day, press **Protect** (or let it switch itself once it's sure).
>
> That's it. Updates are one press of **Update** on SpamGuard's page. Stuck? See [the full plugin guide](docs/openhop-plugin.md).

**Useful links:** [found a security problem?](SECURITY.md) · [want to help?](CONTRIBUTING.md) · [the two libraries it uses](requirements.txt) · [what changed, and when](CHANGELOG.md) · [words explained](docs/glossary.md)

## New to MeshCore?

How spam works on MeshCore, and the words used here: see [the glossary](docs/glossary.md).

## Why it's different

Most MeshCore spam tools either hide spam on your own phone, while the mesh still carries it to everyone else, or give repeater owners rules to write and keep up to date by hand. SpamGuard decides for itself, at the repeater, so spam is stopped before it spreads to everyone downstream. SpamGuard learns who your regulars are, so they still get through even when spam arrives the same way. A watch-only mode comes first, showing what it *would* stop before anything is stopped, and any decision can be undone with one press.

## What it does

**SpamGuard: channel spam**
- **Campaigns:** the same text under made-up or rotating names, even disguised.
- **Where spam enters:** blocked at that repeater, with regulars still let through.
- **Copies and repeats:** copy-paste floods, one name repeating itself, replays of old messages, and accidental double sends.
- **Ways round a filter:** made-up codes on the end, rotating mentions, the same link reworded, bursts, link campaigns across names, and copied names.
- **Lockdown:** in a heavy attack, only known people get through for a while.
- **Copied names:** answer **Spoofed** on a message that uses a real person's name; the copy is dealt with and the real person is left alone.

**People and channels**
- **People page:** who SpamGuard knows, how each name usually reaches you, and a plain-words standing for each, including **Held**. Throwaway names drop off by themselves, and a name you doubt can be put **on watch** and comes off again on its own.
- **Every channel or one:** your own blocks and mutes can cover every channel, and each channel has its own **Block spam here** switch.
- **Two repeaters, one set of decisions:** export your blocks and exceptions from one SpamGuard and import them into another.

**FloodGuard: airtime**
- **Floods of any packet type**, judged by how busy the radio is, not who sent them. Direct messages and known people always get through.
- **Learns your mesh** for three days, then sets and keeps its own limits.
- **Hop limits** like MeshCore's `flood.max.unscoped` and `flood.max.advert`.
- **Damaged copies** counted, and optionally not passed on.
- **Interference watch**, with a record of each episode.
- **Airtime at a glance:** charts of what used the airtime and where it came in; tap a slice for detail. Also shows how often your radio waited for a clear channel.

**Help with settings**
- **Settings advisor:** after a few settled days it suggests a protection level and which experiments to try, with reasons. It changes nothing unless you switch on **Auto**, which moves the level in small steps under a ceiling you set. Moving the slider only previews; **Apply** saves it.
- **Bots kept off Public and repeat sends stopped**, on by default, both with a switch in Settings.
- **Learns from your spam marks:** reworded copies from one name are held.
- **Experimental features**, hidden until you ask for them, each off by default.
- **Automatic updates** (optional).

**Principles**
- **Spam, not opinions:** it stops how spam is sent, never what people say. [Our principles](docs/principles.md).
- **Wardriving privacy** (optional), **settings profiles**, self-repair and one-press updates.
- **Light on small computers and disk:** the page answers at once, and saved data is compressed and written sparingly.
- **Checked updates:** an update is only installed if Sigstore confirms it was built by this project's own release workflow.
- **Your look:** over two dozen colour styles and text sizes, on the **Display** page.

![SpamGuard's Overview: whether you are under attack, whether it is being handled, and what needs you (example data)](docs/screenshot-overview.png)

![Messages: every channel message in one list like a mail quarantine, filtered here to what SpamGuard stopped (example data)](docs/screenshot-messages.png)

![People: everyone SpamGuard has heard, with a standing for each on a bar from cool (looks genuine) to hot (probably spam) (example data)](docs/screenshot-people.png)

![The protection level slider, with what each level would have held on this repeater's own traffic (example data)](docs/screenshot-level.png)

![FloodGuard: its state, its limits and what it has stopped (example data)](docs/screenshot-floodguard.png)

![The eight colour styles, each with its own cool-to-warm protection slider](docs/screenshot-styles.png)

_Example data: names and numbers are made up._

## Install

The [quick start](#quick-start-five-minutes-the-plugin-way) at the top is all most people need. This section has the same steps with a little more detail, then the other ways to install for older setups.

**SpamGuard runs as an openHop plugin**, installed from openHop's own dashboard. The plugin works however openHop is installed (directly on a Pi, in Docker, on Unraid or as a Home Assistant add-on) and needs openHop 1.1.2 or later. A Raspberry Pi 3 is plenty; see **Requirements** under Advanced for space, memory and what's been tested.

1. Download `openhop_spamguard-<version>-py3-none-any.whl` from the [latest release](https://github.com/flackrat/openhop-spamguard/releases/latest).
2. In openHop's dashboard go to **System > Plugins > Install wheel** and pick that file.
3. Create an openHop API token (openHop dashboard > System > API Tokens). In SpamGuard's row on the Plugins page press **Config**, paste the token into `api_key`, press **Save**, then press **Enable**.
4. Press **Open** in SpamGuard's row to go to its page (or open `http://<your-repeater>:8091/`). Leave it in **Monitor** for a day (it shows what it *would* stop), then switch to **Protect**. If you don't come back, it switches itself to Protect once it has watched for a day and seen enough spam (the Overview shows when, with a **Stay in Monitor** button).

Full guide, including openHop in Docker: [docs/openhop-plugin.md](docs/openhop-plugin.md). New to openHop? See [docs/openhop-fresh-install.md](docs/openhop-fresh-install.md).

**Already running SpamGuard the older way?** The old version's page offers **Move to the plugin**: one press installs the plugin, carries over your settings, blocks and known people, and switches the old copy off once the plugin has taken over. Only one SpamGuard can look after a repeater at a time, and each copy checks for another before changing anything.

<details>
<summary><b>Other ways to install (older openHop, or a separate container)</b></summary>

**openHop older than 1.1.2, installed directly on a Pi:** update openHop if you can. If not, install SpamGuard as its own service:

```
git clone https://github.com/flackrat/openhop-spamguard.git
cd openhop-spamguard
sudo bash install.sh
sudo sed -i 's/PASTE_OPENHOP_API_TOKEN_HERE/YOUR_TOKEN/' /etc/openhop_spamguard/config.yaml
sudo systemctl start openhop-spamguard
```

Step-by-step guide and troubleshooting: [docs/install-and-troubleshooting.md](docs/install-and-troubleshooting.md). Once openHop is updated, use **Move to the plugin** on SpamGuard's page.

**A separate Docker container** next to openHop: [docs/docker.md](docs/docker.md). The plugin is simpler for most people, as it needs no container of its own.

</details>

## What to expect

SpamGuard learns from your mesh, so it gets better the longer it runs.

- **A few copies of each brand-new spam wave get through** while it confirms it's a campaign. After that the wave is blocked, and if it comes back later it's stopped from the first copy.
- **Your regulars become known** and are always let through. For the first day or two a genuine newcomer is more likely to be held, so open **Messages** (it opens on **To review**) and press **Not spam** on their message; they're let through straight away.
- **Restarts and updates keep everything it has learnt.**

How well does it work, and what does it get wrong? See the [test results](docs/proof.md) and the [test scorecard](docs/test-scorecard.md).

## Everyday use

| You want to... | Do this |
|---|---|
| Let a genuine person through | Open **Messages** (or tap **To review** on the Overview), open their message and press **Not spam** |
| See what SpamGuard stopped, and why | Click **Spam stopped** on the Overview, or open **Messages** |
| Answer several messages at once | In **Messages**, tick them (shift-click ticks a range, or use **Select all**), then **Spam** or **Not spam** |
| Get settings suggestions | **Settings advisor** on the Overview |
| Make it gentler or tougher | Slide the **Protection level** on the Overview; open "What this level would have done" to see the effect on your own traffic |
| Stop something it missed | In **Messages**, open it and press **Spam** |
| Someone is using a real person's name | In **Messages**, open the message and press **Spoofed** |
| See who SpamGuard knows, trust or doubt someone | Open **People**: search, filter, then **Trust**, **Put on watch** or **Forget** |
| Read a channel without blocking on it | **Channels**: choose **Count only** (or **Bot-safe**) |
| Check you're protected | **Protection right now** on the Overview |
| See setting changes, or send diagnostics | **Health** |
| Copy your decisions to another SpamGuard | Advanced > Settings: **Export** on one, **Import** on the other |
| Ride out a heavy attack | Press **Lockdown** at the bottom of Blocks (30 min to 2 hours, ends by itself) |
| See where spam comes from | Open **Spam and flood sources** in the menu |
| Pause all blocking | Press **Pause** on the Overview |
| Start over, or clear the charts | Advanced > Settings: **Start again from scratch** or **Clear spam history** |
| Update | Press **Update** when the page says a new version is out |
| Remove it | Plugin: press **Pause**, wait a minute, then uninstall it in openHop (System > Plugins). Older install: `sudo bash /opt/openhop_spamguard/uninstall.sh` |

## What SpamGuard blocks, and what it doesn't

A repeater is shared: anything it refuses to pass on disappears for everyone downstream, and they can't see why. So SpamGuard judges **behaviour, never opinions or people**.

- **SpamGuard blocks:** the same text sent under several names, made-up or disguised names, floods of repeats (including one name posting the same message again and again), and repeaters injecting spam campaigns.
- **FloodGuard looks only at how packets travel:** flood or direct, how far they've come, their kind and way in, and how busy the radio is. Never at who sent them or what they say, and only while a flood is actually swamping the airtime.
- **SpamGuard doesn't block** what someone says, or a named person for their views. Even the repeat guard only holds back *further copies of the repeated message*, for an hour; anything new that person says still goes out.
- **Blocking a particular person is your app's job, not the repeater's.** There's deliberately no "block this person" button. MeshCore apps and sites let each user block or hide a sender, repeater or channel for themselves. Blocking there only changes what *you* see, and the mesh still carries the message, so it's the right place for "I don't want to read this person". SpamGuard deals with behaviour that harms everyone's channel, at the repeater, so it never travels further.
- **There is no under-18 mode**, because a repeater can't tell anyone's age and a language filter wouldn't catch the real risks. [Protecting young people on MeshCore](docs/protecting-young-people.md) explains what works better, including a private channel for a youth group.
- **"This is spam" and text blocks are for spam content**, not for silencing a point of view. Every automatic block expires once the spam stops.

## Advanced

Every setting, the map, other ways to install, replaying an evidence log, health checks and more: see [the advanced guide](docs/advanced.md).

## Accessibility

The web page is built to WCAG 2.1 AA and works fully with a keyboard and screen readers. The **Display** page in the menu lets each person choose smaller or larger text, a colour style, high contrast and reduced motion; those choices are saved in their own browser. Every chart has a table of its numbers, and the spam map's circles can be reached with Tab and opened with Enter. If something doesn't work for you, please open an issue.

## For developers

SpamGuard needs only two libraries, [pinned in `requirements.txt`](requirements.txt) with checksums: pycryptodome (to read channel messages) and PyYAML (to read its config file). The tools for tests and checks have their own locked lists in `requirements/`. To report a security problem privately, see [SECURITY.md](SECURITY.md); to suggest or send a change, see [CONTRIBUTING.md](CONTRIBUTING.md).

`bash tests/run_all.sh` runs the test suite against a fake openHop and openHop's real rule engine. The suite includes `tests/redteam.py`, a simulated four hours of chat and fourteen kinds of spam attack that fails if too much spam gets through or too many genuine messages are held; nothing in it talks to a real repeater, and all its data is made up. The whole suite, plus a lint, a privacy check and a dependency review, [runs automatically on GitHub](https://github.com/flackrat/openhop-spamguard/actions/workflows/tests.yml) for every pull request and every change to `main`, and `main` only accepts changes through a pull request whose tests have passed, so nothing reaches a release untested. A read-only field self-check is described in [the advanced guide](docs/advanced.md#field-self-check).

## Other openHop plugins

SpamGuard is one of a growing number of plugins for openHop Repeater. Others worth a look:

| Plugin | What it does |
|---|---|
| [txmesh](https://github.com/zfouts/openhop-txmesh-plugin) | Connects your repeater to the txme.sh network, reporting mesh activity and relaying bot replies |
| [Telemetry](https://codeberg.org/vanous/openhop-telemetry-plugin) | Collects voltage and temperature from MeshCore repeaters |
| [Prometheus](https://github.com/openhop-dev/openhop-prometheus-plugin) | Exports your repeater's telemetry as Prometheus metrics, with a small built-in dashboard |
| [Nomad](https://github.com/openhop-dev/openhop-nomad-plugin) | Bridges a dedicated repeater companion identity to Project N.O.M.A.D. |

Know another one? Suggestions are welcome as an issue.

## Licence

GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later), see [LICENSE](LICENSE). Copyright (c) 2026 Flackrat.

You're free to use, study, change and share SpamGuard. If you share a copy or a changed version, or let people use a changed version over a network (for example as a web page), you must make its full source code available under the same licence and keep the copyright notice. Versions up to 5.32 were released under the MIT licence; from 5.33 on SpamGuard is AGPL. Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Disclaimer

- **No warranty.** SpamGuard is provided "as is", without warranty of any kind, express or implied. To the extent permitted by law, the author and contributors accept no liability for any loss or damage arising from its use, including missed spam, genuine messages being blocked, repeater downtime or data loss. See the licence (AGPL-3.0, sections 15 and 16) for the full terms. Nothing in this disclaimer limits any liability that cannot be limited by law.
- **You run it, you decide.** SpamGuard changes what your own repeater forwards. You choose its mode and settings and you are responsible for how you operate your repeater. Start in Monitor mode and check what it would block.
- **Radio rules.** SpamGuard doesn't transmit or change radio settings, but the repeater it runs alongside must be operated within the rules for your country and band (in the UK, Ofcom's licence-exempt short-range device rules). Compliance is the operator's responsibility.
- **Personal data.** SpamGuard reads Public and hashtag channel messages your repeater receives, which anyone with a MeshCore device can read. Recent messages, sender names and routes are kept in memory and, only if you switch the evidence log on, in files on your own Pi (7 days by default). Nothing is sent anywhere except the optional once-a-day version check to GitHub, an optional once-a-day download that only counts installs (no identifier; switch in Settings), the download from GitHub when you press Update (or automatic updates, if on), and, only if you turn it on, a once-a-day download of the public MeshCore map's repeater list. If you keep or share logs, you are responsible for complying with data-protection law where you are (for example the UK GDPR); use the "names scrambled" export when sharing.
- **Changes to openHop.** The optional `tune-openhop.sh` edits one setting inside your openHop installation, with your consent and a backup. Use it at your own risk; it can be undone with `--undo`.
- **Independent project.** SpamGuard is not affiliated with, endorsed by or supported by openHop, MeshCore or their developers. Product names are used only to describe compatibility and belong to their respective owners.
- **Not professional advice.** The documentation describes how the author set things up; it isn't legal, regulatory or professional advice.
