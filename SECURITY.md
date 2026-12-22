# Security policy

## Reporting a vulnerability

Please report security problems privately, not in a public issue. Use GitHub's private reporting:
<https://github.com/flackrat/openhop-spamguard/security/advisories/new>

Include the SpamGuard version and what you saw. I aim to reply within 7 days, to have a fix or a clear plan
within 30 days, and to credit you in the release notes if you wish.

## Ways round SpamGuard

If you find a way to get spam past SpamGuard, please report it the same private way rather than in a public
issue, so it can be fixed before it is widely known. Please don't post real spam, names or routes anywhere public.

## What SpamGuard can change on your system

It helps to know what SpamGuard is allowed to touch, both for checking it and for reporting a problem.

1. **As an openHop plugin (the recommended install),** it runs under openHop's plugin manager as openHop's own
   user, not as root. It reads packets from openHop and writes its own rules through openHop's web API, using
   the API token you give it. Its rules are all named `spamguard:...`, and it never changes your own rules.
   It writes only to its own data folder inside openHop's plugin folder. Besides channel messages, some rules
   match the kind of packet and the repeaters in its route (for a flood of requests or group data); SpamGuard
   never opens those packets.
2. **Its web page** (port 8091) shows status to anyone on your network, like openHop's own dashboard. Setting
   a page password (`listen_api_key`) protects every change and everything the page reads, including the
   message list and the evidence download. Without a password it only answers to addresses and local names
   (add others to `allowed_hosts`). Changes are only accepted as JSON, so another website can't make them
   through your browser.
3. **The openHop rule-check fix** ("Keep openHop's rule-check fix in place", on by default) changes one line
   in openHop's installed files, to stop an openHop bug letting blocked spam through, and puts it back after
   an openHop update. It is applied by `tune-openhop.sh`, which you can read first, and can be turned off in
   Settings. It will be retired once openHop releases its own fix.
4. **The older direct install** (its own service, for openHop older than 1.1.2) installs two root-owned
   systemd units, `openhop-spamguard-update.path` and `openhop-spamguard-update.service`. They run
   `update.sh` as root only when you press Update. It downloads
   only from this repository's releases over HTTPS, keeps the previous version, and puts it back if the new
   one doesn't start. From 6.28.0 it checks the download against the SHA-256 checksum published with the release
   and refuses to install if it doesn't match or is missing (and checks the checksum file's Sigstore signature too
   if `cosign` is installed). From 6.58.0 it also checks GitHub's build record for the download itself, using
   SpamGuard's own check, so no extra tools are needed. An install still running an older `update.sh` can't make that check on its first move to 6.58.0 or later, so that one update relies on the checksum check above; every update after it checks both. The page only installs newer versions; going back a version is done on the Pi
   itself. You can also check releases by hand (below), or use the plugin, whose updates are checked against
   the same checksums and, from 6.49.0, against GitHub's build record for the exact file. From 6.50.0 that
   record is checked the way Sigstore's own tools do: the signing certificate must come from Sigstore's
   certificate authority, be issued through GitHub's sign-in to exactly this repository's release workflow, and
   have been valid when Sigstore's public log recorded the signing. Sigstore's keys are built in. If Sigstore
   changes them, the updater reads Sigstore's published list from its own update repository, checked the way
   The Update Framework (TUF) requires from 6.51.0: each root change signed by enough of the old and new key
   holders, every file signed by the keys the root names, nothing expired or older than seen before, and the list
   matching its signed checksums. Certificate transparency receipts aren't checked, and neither is Sigstore's
   newest kind of log (an update recorded only there would be refused, not installed).
5. **Outside contact** is limited to GitHub (only when checking for or installing an update, plus Sigstore's
   key list on the rare occasion Sigstore changes its keys) and, if you turn
   it on, the public MeshCore map, and, if you turn on LinkGuard, abuse.ch for its daily list of malware links.
   LinkGuard only downloads that list: it never sends message text or the links heard on the mesh. Your
   abuse.ch key goes in the download address, over HTTPS only, and a redirect is refused so the key can't be
   passed on anywhere else. LinkGuard has its own off switch. Nothing about your repeater is ever sent. The one usage figure is a count:
   once a day SpamGuard downloads a small release file, which GitHub counts, so the developer can see roughly
   how many repeaters run it. The request carries no identifier, the Updates page says it happens, and it has
   its own off switch. Automatic updates are off unless
   you turn them on, and install only a release that has been out for a couple of hours, checked against its
   published checksums like any other update.
6. **What it keeps about your answers.** So an answer can be taken back, even after a restart, SpamGuard keeps a short
   keyed hash of each message you answered and what the answer did (at most 200 answers, for 14 days). No message text
   is kept in it. From 6.62.0 the hash uses a random secret held in a separate private file next to the saved data, so a
   copy of the saved data alone can't be used to test a guessed message. This is pseudonymous, not anonymous: whoever
   can read the whole data folder can still test a guess, and the evidence log, if you turn it on, holds message text
   on the same disk. Answers given before 6.62.0 are found under their old key until they expire. The key is 15 hex
   characters (60 bits), which is plenty to tell 200 answers apart; it is kept that long on purpose and should not be
   shortened. The secret belongs with a backup of the saved data. If it is lost or changed, SpamGuard makes a new one,
   keeps a damaged file aside as `.undo-salt.bad`, and the Health page says that earlier answers can't be taken back.

Reports about any of these are very welcome, including ones that only affect the older install.

## Supported versions

Only the latest release receives fixes. Update from the Update box in SpamGuard, or install the newest wheel
from the [releases page](https://github.com/flackrat/openhop-spamguard/releases).

## Checking a release

Each release file is signed two ways, so you can confirm it was built from this repository by its release
workflow and wasn't changed afterwards.

Build attestation (GitHub CLI):

    gh attestation verify <wheel> --repo flackrat/openhop-spamguard

Sigstore signature (cosign), using the `.sigstore.json` file next to each download:

    cosign verify-blob --bundle <file>.sigstore.json \
      --certificate-identity-regexp 'https://github.com/flackrat/openhop-spamguard/' \
      --certificate-oidc-issuer https://token.actions.githubusercontent.com <file>

Each release also carries a software bill of materials, `spamguard-v<version>.sbom.cdx.json` (CycloneDX), signed the
same way, from v6.21.0.

The files of releases up to v6.6.2 were rebuilt from their tags and signed again on 23 October 2026, when
the repository history was tidied up. Their signatures and build attestations carry that date and name the
one-off `reissue-releases` workflow rather than the release workflow. Both commands above still check them.

Builds are reproducible: running `python3 tools/build_plugin.py` on the release's tag gives a plugin file
identical, bit for bit, to the one on the release page, and the source download is `git archive` of the tag.

## How the project is checked

Every pull request runs the tests, a privacy check, a leak check (Gitleaks) and GitHub's dependency review,
which blocks new packages with known vulnerabilities. CodeQL (extended security rules), Bandit, pip-audit on
every set of dependencies and zizmor (for the workflows themselves) run on each change and weekly. Release
files are virus-scanned with ClamAV before they are published, each Docker image is scanned with Trivy before
it is pushed, and the published image is scanned again every week.
