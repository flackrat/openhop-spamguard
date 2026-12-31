# Changelog

SpamGuard and FloodGuard ship together as one openHop plugin with one release number (SpamGuard's), but each has its own history below. FloodGuard's version only goes up when FloodGuard itself changes. Versions 5.2 to 5.7 came before the first public release (v5.8), so they were never published as releases and have no download.

## The big picture

The detail is below, newest first. In short:

| Versions | What changed |
|---|---|
| **5.8 to 5.19** | The first public releases, running as their own service on the Pi. Catches spam campaigns sent under many made-up names, finds the repeater spam comes in through and blocks it there while letting known people through, stops copy-paste floods, adds an emergency lockdown, a map of where spam comes from and an optional evidence log. 5.19 adds Docker. |
| **5.20 to 5.37** | Becomes an **openHop plugin**, installed and updated from openHop's own dashboard, with one press to move an older install across. Stops one name repeating itself, switches itself from Monitor to Protect once it's sure, and adds settings profiles and a list of known people you can edit. |
| **6.0 to 6.5** | Adds **FloodGuard**, which contains floods of any kind by how busy the radio is, learns your mesh's normal traffic first, and from 6.2 has its own version number (from 1.0). Also wardriving privacy, catching old messages being sent again, and a watch for radio interference. |
| **6.6 to 6.7** | Catches slow repeating spread through the day, even when the name changes, and adds clearer reports: who has the most held, airtime saved, where floods come in, and one-tap labels. |
| **6.8 to 6.19** | A **protection level slider** that shows what each level would have held on your own traffic, a plainer page, a **Messages** list that works like a mail quarantine, repeat spammers shown as one sender on the map, updates that won't leave a small Pi without SpamGuard, blocking just the route spam starts on, spotting a route that suddenly carries lots of new names, a flood of requests or group data from one repeater, floods spread over a few repeaters, optional counting and checking of signed messages, counting damaged copies of messages, and defences against the usual ways round a spam filter. |
| **6.20 to 6.27** | Limits that vary by repeater, harder-to-borrow trust, a signed parts list with each release, and counting accidental double sends. An **Experimental** section, hidden until asked for, holds newer ideas that count before they act (keeping bots off Public, stopping repeat sends, spotting reworded spam from your marks). A **settings advisor** suggests changes once it has seen enough traffic, several messages can be labelled at once, and made-up names are spotted better. |

## v6.95.0

Easier to find your way round, fairer to ordinary people, and a tidier Experimental list. New Experimental settings stay off until you switch them on. Nothing needs changing or resetting after the update.

- **Find a block:** Blocks has a search, held messages link to what held them, and blocks link to the messages they caught.
- **Clearer pages:** plainer wording, figures that add up, and People opens much faster on a small Pi.
- **Fairer to people:** everyday hellos and thanks in more languages are recognised. Someone whose name is being copied keeps their standing, and an automatic time-out on a name SpamGuard knew covers only the way the trouble came in. Each reason gives one time-out, and a message a radio resends by itself counts once. An ordinary message is no longer held for unseen leftovers some apps add after it.
- **Messages with no name in front** are caught sooner when they repeat.
- **Every channel covered:** holds that aren't tied to one channel now work on all the channels SpamGuard protects, and openHop's rules are only written again when something has changed.
- **FloodGuard 1.10.0:** learns only from ordinary traffic, and treats every kind of flood without a region alike.
- **Experimental list tidied:** seven settings that didn't earn their place are gone. If you used one, what it was holding ends and nothing is left behind. Two others now work for everyone, and one moved to FloodGuard's settings with your choice kept.
- **New in Experimental, all off:** hold the way in that spam keeps using, unknown names that send automatically, copies of what people said, and the rest of a picture sent as text; allow unusual letters in names it knows; end a hold on new names when the made-up names stop; and limit unreadable channel messages only when they are a lot of traffic.
- **After the clock is set back,** new packets are read straight away.
- **Settings profiles** say that settings a profile doesn't hold go back to their defaults, and ones saved by an older version still load.

## v6.94.6

Fixes only: nothing new is blocked, there are no new settings, and nothing needs changing or resetting after the update.

- **FloodGuard 1.9.3:** direct messages and their receipts keep getting through on a busy mesh, unless they are a flood themselves.
- **FloodGuard after a clock change:** if the repeater's clock is set back, an old flood is no longer counted twice.
- **New Year greetings:** more languages are recognised.

## v6.94.5

Fixes only: nothing new is blocked, there are no new settings, and nothing needs changing or resetting after the update.

- **Newcomers get through more often:** a block during a flood of new names stays with the flood and no longer spreads to people who have nothing to do with it.
- **Routes people use are left alone:** this now covers every route block SpamGuard makes by itself.
- **People it knows are held less often** when they turn up somewhere new or are in a lively chat.
- **New Year greetings:** a few more ways of saying it are recognised.

## v6.94.4

Fixes only: nothing new is blocked and there are no new settings.

- **Fewer ordinary people held:** a block on a route now leaves alone routes that people use, and ends if people turn up on one.
- **Off means off:** switching a setting off now ends the blocks it made. Your own blocks, and ones another setting still wants, stay.
- **Health tells slow from stopped:** a check that is only taking a while is no longer shown as stopped.
- **Messages shows what really happened:** SpamGuard now goes by the list of known people openHop actually has.

## v6.94.3

Fixes only: nothing new is blocked and there are no new settings.

- **Each channel keeps to its own setting:** what you choose for one channel now affects that channel alone. The Channels page says so when openHop has to treat two channels alike.
- **Channel counts survive a restart:** many channels lost their counts whenever SpamGuard restarted and could show "Not heard yet". They now come back whole. Counts already lost start again.
- **Your own mutes and blocks work on bot-safe channels too.**
- **Watch only means watch only:** a block set to watch only no longer gets in the way of one that stops messages.
- **Messages shows what really happened:** a message openHop passed on is no longer listed as stopped, and the Overview tells you if a hold isn't being applied.
- **FloodGuard 1.9.2:** while it is still learning, its basic hop limits now work during a flood too.

## v6.94.2

- **Greetings get through:** seasonal and everyday greetings that many people send on the same day, such as Merry Christmas and Happy New Year, are no longer held as if they were a spam campaign. Any such hold ends by itself after the update.
- **Quicker saves:** a save now holds up the page for less time.
- **FloodGuard says it more plainly:** which messages a flood's limit leaves alone right now, and when it could not learn a busy level.
- **Direct messages held:** the FloodGuard page shows how many direct message packets it held back in the last day. A count only; SpamGuard can't see who sent them or what they say.
- Nothing else about what is blocked has changed.

## v6.94.1

- **A hold ends with the answer that caused it:** with the experimental time-outs on, marking a real person as spam by mistake could keep their messages held for hours after you took it back or answered Not spam. The hold now ends straight away, for anyone else held along with them too.
- **Not spam on a held message** also ends SpamGuard's own hold on that name.
- **Left over from before:** a time-out still on someone SpamGuard knows ends by itself after the update.
- **Changes made in quick succession:** openHop could briefly keep an older version of SpamGuard's rules, for up to a minute. It is now put right at the next check.

## v6.94.0

Bots in one place.

- **Bots filter on People:** lists every name marked as a bot, by you or by SpamGuard, and says which. **Not a bot** takes your own mark back and ends its hold.
- **A bot isn't called a spammer:** a name held only for being a bot now says so on People, instead of "Held for sending spam" and "Probably spam".
- **Bot answers are remembered:** they were forgotten when SpamGuard restarted, so those messages could come back to To review. They are now kept, and put back from a backup too.

From a check of the whole build:

- **Taking an answer back undoes all of it:** a Spam answer given by mistake could leave a real person on watch, without their long-standing place or the trust you gave them. They now stand exactly as before, after a restart too. Only what that answer did is taken back: your other answers, and anything you decided since, stand.
- **Trust you end stays ended:** after Forget or Put on watch, a restart could trust the name again.
- **Saving:** a save could fail when something changed at the same moment, including the last one before a restart.
- **Under load:** an answer is now one step, pages no longer fail now and then, and LinkGuard can't start two downloads at once.

## v6.93.0

You no longer have to guess.

- **Leave undecided:** a third choice under To review, for when you can't tell. It takes the message and its copies off the list and changes nothing else: nobody is trusted or blocked, and nothing is learnt from it.
- **Clear review queue:** does the same for everything waiting, after asking you to confirm.
- **Nothing is deleted:** those messages stay in Messages, marked Undecided. You can answer them later, or press Ask me again. The Overview counts them apart from your answers.
- **Taking answers back:** on a brand new install, several answers given at the same moment could leave some that couldn't be taken back. Fixed.

## v6.92.1

- **LinkGuard list:** abuse.ch's list has grown past what LinkGuard would hold, so it was downloaded and then turned away. It now takes the full list and keeps it in a few megabytes, which suits a small computer.
- **LinkGuard button:** "Download the list now" shows the download while it runs, then how many links it got or what went wrong. Before, it answered before the download had finished.
- **LinkGuard safety:** the key is only ever sent over HTTPS, with no exceptions. An empty answer no longer replaces a good list, a full disk no longer stops later downloads, and links to IPv6 addresses are matched correctly.
- **FloodGuard 1.9.1:** one of its safeguards now covers the no-region limit as well. The "waiting for a clear channel" note compares the same hour on both sides.
- **Preview:** the daily preview no longer leaves small folders behind in the temporary folder.

## v6.92.0

FloodGuard leaves people's messages alone, less for you to do, and LinkGuard fixes. FloodGuard 1.9.0.

- **FloodGuard:** people's messages, on channels and direct, are no longer held back for coming from far away while the radio is busy, or by the no-region hop limit. Telemetry, requests and adverts still are. One setting turns the old behaviour back on.
- **Less to do:** a telemetry flood that keeps coming back is held for longer each time, and questions you haven't answered leave To review by themselves. Nothing is marked for you.
- **FloodGuard page:** the note about waiting for a clear channel now counts repeated copies, so it no longer blames interference for a channel that is simply busy.
- **LinkGuard download:** abuse.ch retired the old list address, so downloads failed with "410". LinkGuard now uses abuse.ch's current address, and an old address in your config is moved across by itself. Your key is sent over HTTPS only, and a redirect is refused so it can't go anywhere else.
- **LinkGuard key:** new plugin installs have a place for it in openHop's plugin config.
- **LinkGuard reliability:** a download that breaks off partway is refused, the list you have is kept, and it tries again.
- **LinkGuard links:** a link that names a port is matched more carefully.
- **Wording:** the security notes now cover LinkGuard's download. To be precise about the key: LinkGuard never copies it into its findings, its own files, the pages or the diagnostics.

## v6.91.0

- **LinkGuard (experimental, off by default):** a new page under Activity that shows whether a link in a message is on abuse.ch's daily list of malware links, or on hosts you flag or trust yourself. It only reports: nothing is held, blocked or changed, and no link is opened. It needs your own free abuse.ch key in the config file or environment; the Help page shows how.
- **FloodGuard 1.8.1:** the FloodGuard breakdown also shows how much was heard straight from the sender with no route. Display only; nothing is decided from it. Help now says plainly what FloodGuard does not slow.
- The attack simulation now uses varied greetings for new people, and its report splits holds on ordinary senders by cause.
- A script runs the simulation on all ten seeds and prints the ranges the scorecard quotes.
- Updated build tools: pycryptodome, coverage and zizmor.
- New test for LinkGuard, including that SpamGuard's rules and counters are identical with it on and off, and that the key never appears in any page, log or file.

## v6.90.0

- **Menu:** Channels has its own entry under Insight, FloodGuard's settings are a tab on the FloodGuard page, Campaigns sits with Activity, and Settings holds General and Display. Nothing else on the pages changes, and old links still work.
- **Clearer labels:** figures on the FloodGuard and Blocks pages now say plainly whether they are measured, estimated or not available, the same way as elsewhere.
- The top of the page now shows three separate things about older packets: how much is still being read, how much was read after a gap since SpamGuard started, and how much was left out.
- The page also says when it cannot confirm older packets are complete, because openHop has not answered requests for them for a while.
- A retired setting still named in the config file is now mentioned once, not at every start.
- Tests no longer start in the two minutes either side of midnight UTC, which could make a day-counting test fail by a day.
- A short note about the catch-up lines in the advanced guide.
- New tests: a real restart in the middle of catching up, and a malformed row inside a full page of good ones, and one for each of the two changes above.

## v6.89.0

- A stretch of packets that could not be read is now kept until it is too old to matter, instead of being given up after a number of tries, and overlapping stretches are joined so none is dropped.
- The page now says when some older packets were left out and for how long.
- Channels: the details panel now shows the same volume details (last day, busiest hour and minute, receptions for each message, 48 hour chart, bursts, how far it travelled and first repeaters) for protected and counted-only channels, not just channels that cannot be read. They build up from this version onward.
- The top of the page says when SpamGuard is still catching up on older packets, and how much is left.
- People: names trusted by an earlier version show a "Carried over" tag.
- Smaller code: unused route helpers removed; the new channel panel is labelled for screen readers.
- Answering: each message now says its name is as sent and not verified, and how many messages SpamGuard has heard under that name, on how many channels and when. "Everything from this name" is offered for any name heard more than once.
- A malformed packet row from openHop no longer stops a poll.

## v6.88.0

More complete reading after a restart or an outage. Nothing else changes.

- When openHop has more than one page of packets waiting, SpamGuard now reads the older pages too, a few at a time, instead of only the newest 500. A page that fails is tried again and nothing is skipped.

## v6.87.0

FloodGuard 1.8.0: gentler on real people when the radio is always busy. Nothing changes until you switch it on.

- FloodGuard shows how many channel messages the busy limit stopped in the last 7 days and how many extra hops would have saved.
- A new setting gives channel messages extra hops before the busy limit applies to them. It is off by default. Adverts and other flood packets keep the plain limit.
- The FloodGuard page says plainly when the radio stayed busy all week, so the limit had no calm spell to lift and raising the busy level would not have changed that.
- Two Experimental settings that did not help in real use are retired: Stop machine messages and Show how real a route looks. A saved "on" is dropped, they stay off, and the page says once if yours had them on. Machine messages are still counted.

## v6.86.0

A reliability release. No change to what is caught or held.

- Record notes keep unique numbers across restarts.
- A name's history of caught days and clean days is now kept and dropped together.
- Names you have trusted stay trusted and explained however many there are.
- Overview: the work card is live, with 24 hour, 7 and 30 day views and this-hour figures, and says when its record is too short for the period.
- Figures and cards share one look across the pages.
- Seasonal and festive greetings (Christmas, New Year, Easter, Eid, Diwali, Hanukkah, birthdays and more) count as greetings.
- A plain greeting or thanks, or a greeting with a short tag, sent twice by the same person is no longer held as a double send.
- The live work card ignores an older answer that arrives late, and says "at least" when its record is too short.
- Phone screens: rows in Sources, Campaigns and other long tables are more compact, long lists show the first five rows with a Show all button, and long example messages are shortened.
- A look-alike name you answered Not spam for is not listed for review again on any channel. Trust stays on the channel it was given on.
- A name you have trusted on a channel is no longer listed for review again because of look-alike letters in its name.
- Diagnostics shows how long the notes and work-card views take (last 20, kept in memory only).
- More tests for the new record and its endpoints.

## v6.85.0

- FloodGuard and Channels pages rebuilt from the approved design: a status strip with a busy gauge, Limits, Learned and Today cards, and channel tiles that filter the list. Motion is gentle and off with reduced motion.
- A new Overview card shows how much work your answers are taking, from this instance's own figures.
- A shared record of what you and SpamGuard noted about each name, read-only for now, behind the trust and history features.
- A day with a catch of its own can no longer count as a clean day later. Trust saved by older versions is carried over and marked as such.
- Fixed list rows on the overview whose text could shrink to nothing on a long note (also in 6.84.0).

## v6.84.0

- A "Not spam" answer now also trusts the name on that channel, so you only have to say it once. Spam marks, repeating and Undo end it, and it is recorded so People can say where it came from.
- Plain greetings from several names no longer make a message look like a spam campaign in your review lists. Blocks and holds are unchanged.
- A name that looks made up but has been heard on several separate days with nothing against it is no longer listed for review for its spelling alone (default 3 days, adjustable).
- Evidence log notes per-channel trust and the days of history behind each message.

## v6.83.0

- Nothing runs off the side on the smallest phones even with text enlarged to 200 percent: search boxes, chips, banners, tags and headers now wrap.
- Fields and selects match the new softer look.
- New tests: the narrow-screen check (fifteen widths from 320 to 1280 px including each wrap point, tall buttons, keyboard reach), a patient drip whose entry repeaters rotate, trust decisions surviving tens of thousands of disposable names in any order, trust kept exactly through damaged saved copies, and small batches of newcomers never being held.

## v6.82.0

- A softer look across the pages: rounder cards, a little more room, clearer headings and a gentle fade-in (off for people who prefer less motion). Every theme still applies.
- When a name can't be learnt by talking, the offer to trust it is now a button on the page instead of a pop-up.
- The switch for the short automatic lockdown now covers every automatic lockdown, and the "flood of new names" note is written once while a hold settles instead of on every cycle.
- New tests: the narrow-screen check (fifteen widths from 320 to 1280 px including each wrap point, tall buttons, keyboard reach), a patient drip whose entry repeaters rotate, trust decisions surviving tens of thousands of disposable names in any order, trust kept exactly through damaged saved copies, and small batches of newcomers never being held.

## v6.81.0

Steadier holds, new tests and a clearer Help page. FloodGuard stays at 1.7.7.

- **New names:** a hold on a flood of new names now lists a repeater only if it carries a real share of them, so a few first-timers elsewhere are no longer swept in.
- **Names known for a short while:** counting recently known names as new during a flood is now an optional setting, off by default, and needs six messages and half an hour.
- **Look-alike letters:** marking a message fine from a name written with look-alike letters now trusts that exact spelling, so it doesn't have to be marked again. Undo takes it back.
- **Help:** the rush of new names, where to find things, and Experimental settings are explained.
- **Campaign ledger:** the first part is included, report-only, switched off and hidden.
- **Tests:** weak signals together, ordinary accented and non-English names, rule limits under pressure, a long and wide attack on small hardware, and a pinned check on regulars wrongly held.

## v6.80.0

The hold on a flood of new names now covers only the repeaters it came in through, on air as well as in the records. It is also quicker to start for obviously made-up names, notices a slow flood over two hours, and treats names learned only in the last day as new while it is on. The symbol-junk holds cover more characters. Flood entry tables show the next repeater seen, and a hold says why it is still there. More tests, including varied attacks. FloodGuard stays at 1.7.7.

## v6.79.2

Fewer repeated Activity notes for a flood of new names; more tests. FloodGuard stays at 1.7.7.

## v6.79.1

Fewer genuine newcomers held. FloodGuard stays at 1.7.7.

- A flood of brand-new names on a channel is now held only where it came in, when it arrives through a few repeaters, and the hold ends sooner once the flood stops.
- The flood entry tables are now called "First repeater seen".
- The "trusted name from a new place" note appears at most once a day per name.
- Clearer wording on when channel counting began.
- More tests: the page's short reuse of totals, the rows control, saves at the same moment, and Health when openHop stops answering.

## v6.79.0

Faster Messages and more help from SpamGuard by itself. FloodGuard stays at 1.7.7. Nothing new is on by default.

- **Messages:** the list and answers are much quicker on busy days.
- **Spam and Flood Source:** the renamed map can show spam, flood or both.
- **Wording:** works the same on a Pi, a PC or Docker, and the text now says so.
- **Made-up repeaters:** a warning on Overview when a rush of never-heard-before repeaters arrives by radio in a way real ones don't. Nothing is blocked.
- **Experimental:** four new settings under Experimental, all off until you turn them on: holding advert floods, holding bursts on new private channels, time-outs for repeat spammers, and answering clear-cut held messages for you.

## v6.78.0

Easier to read and quicker to load. FloodGuard stays at 1.7.7. What SpamGuard holds is unchanged.

- **Rows at a time:** one control (25, 50 or 100) for Messages, People, Activity, Blocks and the other long lists, remembered on this device.
- **Spam and flood sources:** the page now also shows where flood packets came in. FloodGuard keeps a one-line summary with a link.
- **FloodGuard:** three numbers at the top, with the longer notes folded away.
- **Replay Watch:** says what kind of packet it was, and its channel tag, when no sender can be read.
- **Overview:** the held summary counts messages and flood packets separately, the attack line compares with the usual hour, and the channel picker lists the busiest first.
- **Fixes:** the update note no longer cuts a word in half. Page data is reused for a few seconds so pages load faster.

## v6.77.0

Reliability and clearer notes. FloodGuard 1.7.7 adds reading-only lines. What SpamGuard holds is unchanged.

- **Protection line:** it no longer says Protected before openHop's rules have been checked.
- **Health:** the Experimental count now reads "x of y on, z off". The save history and tests cover a failure at each step of a save.
- **People:** a note when a known name is back after a long quiet or much busier than usual. It changes no hold or trust, and can be hidden.
- **People:** five separate notes per name (familiarity, behaviour, your trust, route, history), with no total and no effect on holds.
- **Campaigns:** a short timeline for each group, including how soon the first message was stopped.
- **FloodGuard:** a note saying whether the radio is busier than usual for this hour of the week, once enough ordinary hours are on record. It changes nothing FloodGuard does. A table shows what other busy levels would have meant over the last 7 days, as a guide only.

## v6.76.0

Steadier saving, more detail on busy channels and tidier pages. FloodGuard is unchanged (1.7.5). What SpamGuard holds is unchanged unless you switch on the new experimental setting.

- **Saving:** urgent changes made during a slow save are kept, repeated failed saves keep the last good copy, and Health shows a short save history and how many failed in the last 24 hours.
- **Channels:** a Details button shows traffic over time for channels that are busy, whether or not they can be read. Advice on new names says how much evidence it rests on.
- **People:** a held name shows where else it was heard. Overview shows how many holds are running now.
- **Phone pages:** short paragraphs are no longer folded behind More; only long text is.
- **Experimental:** an optional setting watches new hashtag channels for 72 hours of running time, then switches protection on by itself if enough was heard. Off by default; Undo is on the channel's row, and anything you set by hand is never changed.

## v6.75.0

Steadier saving, a calmer Overview and tidier pages. FloodGuard is unchanged (1.7.5). What SpamGuard holds is unchanged.

- **Saving:** only one copy is written at a time, an older copy can never replace a newer one, and a slow SD card no longer holds up the checks or the page. Several changes close together go into one write. Which copy is used after a damaged or interrupted save is now tested for every case.
- **Memory and history:** names not heard on a channel for 90 days are forgotten (also after a restart), recent messages in memory are capped, and Health says plainly when history may be incomplete and why.
- **Health:** rule-write figures count from the second write after a restart and say so. The diagnostics file adds save, record and timing counts, still with nothing that identifies anyone.
- **Channels:** the advice on how many new names to expect shows how many names and hours it rests on.
- **Overview:** the four plain answers sit straight under the headline, with the controls below them.
- **Pages:** short notes no longer hide behind a fold (setting side-effects, the map note, the extra 24-hour line); long text, lists and tables still fold. The menu says Activity to match the page, and Settings opens with Channels first.

## v6.74.0

Clearer channels, lighter saving, a Health storage panel and more control over holds. FloodGuard is unchanged (1.7.5).

- **Channels:** channels with nothing heard take one line, a hashtag channel called #public is explained (it is not the main Public channel), the advice on how many new names to expect is worked out for each channel on its own, and the page loads less data. The experimental name search no longer repeats itself and shows how far it has got.
- **Saving:** a routine save writes nothing if nothing changed, uses lighter compression and no longer holds up the checks or the page. Health shows the size of the saved copy, where a save's time goes, how many saves were written or skipped, and the slowest parts of the page data.
- **Rules:** Health reports how often rules are written to openHop and how many of them had changed.
- **Holds:** a held message from an automatic route block has a "This is fine, release" button. The warning about route blocks on a shared one-byte code lists them, each with a Remove button, and blocks that never caught anything are listed so they can be tidied.
- **Overview:** says whether the new-names hold is ready or off and how long any hold has run, and after an update shows a one-time note of what changed. A page left open across an update offers to reload.
- **People and map:** the "written alike" filter shows how many names, how recent. A place on the map where nearly every message came from a different name is marked; the "size by" toggle is removed (circles are sized by messages). A person's page shows the channels they have spoken on.
- **Replay tool:** keeps every channel apart. The evidence log also records companion adverts.

## v6.73.1

Fix for the Channels page. FloodGuard is unchanged (1.7.5).

- **Channels page:** channels you add are now always counted. On a long-running install the list of channels heard could fill up with unnamed tags, so a channel added later showed "Nothing heard" even though its messages were being read and checked. The quietest unnamed tag now makes room, and a channel you read is never left out.

## v6.73.0

Channel naming, clearer channel warnings and a closer check on the hold for new names. FloodGuard is unchanged (1.7.5).

- **Unnamed channels:** a channel SpamGuard has no name or key for is now called unnamed, not private, because it may be a public #hashtag channel. Type a name on its row to check it: two of its messages must decrypt with that name before it is named. A channel you remove is remembered as a name to try.
- **Busy-channel notice:** it can be hidden for seven days, and comes back sooner if the channel gets twice as busy.
- **Channels page:** a 30-day graph for unnamed and busy channels, a "Surging now" filter, and for each channel you filter a note on how many new names ordinarily arrive against the limit for the new-names hold.
- **Experimental, off by default: try to find the names of busy unnamed channels.** It tries short names in the background, a few seconds at a time, and names a channel only when its messages decrypt cleanly. It never holds or blocks anything.
- **New-names hold:** also needs a few people SpamGuard knows to have spoken on that channel, the Overview says what the hold covers and how long it has run, and newcomers held this way are counted apart from spam.
- **People:** a filter for names written alike, the look of a flood of disposable names.
- **Campaigns:** the repeater codes an entry came through open the Spam sources map.

## v6.72.0

Trust prompt fixes, review-page clarity and a hold for floods of brand-new names. FloodGuard is unchanged (1.7.5).

- **Trust prompt:** a name seen on more than one channel gets a separate offer for each, and the page says "trusted" only when every request went through, otherwise it says how many did not.
- **People:** a name trusted on one channel says where and since when, and how the trust ends.
- **Blocks:** a note shows how many blocks have not caught anything in over a day, with a button to show only those. They end by themselves; this is for looking only.
- **Campaigns:** acting on a campaign, blocking its text and listing it now share one rule in the code.
- **Busy channels you don't filter:** the Overview now warns when a channel that is not on your list suddenly gets very busy with many new names. By default it only warns, and you can mark the channel as fine. A new setting can also hold a named #hashtag channel for a few hours when it keeps up; holds end by themselves, and private channels are never held.
- **Flood of new names:** when many names nobody has heard before post on one of your channels within minutes, new names on that channel are held for an hour at a time while it carries on. People SpamGuard knows and names you trusted get through, other channels are untouched, and it ends by itself. Remove it on the Blocks page to stop it coming back for a day, or set it to warn only or off under Settings.
- **People list:** a crowd of names written alike, heard once and arriving the same way, is forgotten after two days, and at most 300 names still being learnt are kept (the crowd goes first), so a flood of disposable names cannot fill the list. Names written differently keep the full week.
- **Overview:** the source panel says that a place is named only when SpamGuard can back it up.

## v6.71.0

Review and reporting fixes. FloodGuard is unchanged (1.7.5).

- **Fewer repeat reviews.** When you answer "Not spam" for a name that can never become known by talking (made-up looking, or written with look-alike letters), SpamGuard now offers to trust it, including from the bulk buttons, and each review row has a one-tap "Not spam, trust this name".
- **Overview "Where the spam enters the mesh"** names a repeater only when SpamGuard can back it up. When several repeaters share the same code it says so instead of picking one.
- **Campaigns** no longer lists everyday groups such as greetings and check-ins; only groups SpamGuard would act on are shown.

## v6.70.0

Map, reporting and page changes, plus one new Experimental setting that is off unless you turn it on. FloodGuard is unchanged (1.7.5).

- **Spam sources map** shows only the places SpamGuard can back up. The rough-guess switch is gone, the note says plainly when nothing is confirmed, and switches with nothing behind them are hidden.
- **Experimental: let ordinary newcomers through a short automatic lockdown.** Off by default. It never lifts any other hold and never a lockdown you started yourself.
- **Time to first catch and first stop** are measured from the first spam message in each spam episode, and show the middle, 9 in 10 and longest with the number of episodes. Figures from this version may not compare with earlier ones. The cleared figure now counts messages as well as names.
- **Health** shows the reason beside the "Needs a look" badge. **Activity** folds a repeated line into one with a count. **Evidence** wording agrees with itself. Wide screens use more width, and touch screens get larger Settings controls.
- **Release process and tests:** the wait-for-tests step is now a small tested script, the red-team seeds check is itself tested with broken output, the advert-signature wording is tested for every state, and a permanent test keeps future intelligence code from changing any hold, trusted name, setting or FloodGuard decision.

## v6.69.0

Reporting, page and release-process changes. No change to what SpamGuard holds or blocks. FloodGuard is unchanged (1.7.5).

- **Release process:** a release is published only after the tests have passed for that exact commit.
- **Time to first stop:** How well it is working now also shows the time to the first copy openHop actually dropped, and how many names had a hold you cleared as Not spam. Those cleared holds are left out of the time-to-first-catch figures.
- **Health** says whether repeater advert signatures are checked, switched off, or unavailable.
- **Setting names in text link to Settings,** searched for that setting, as page names already do.
- **Tests:** more checks added to the suite, and the summary lists expected-outcome checks apart from ordinary passes.

## v6.68.0

An assurance and page release. FloodGuard is unchanged (1.7.5).

- **Time to first catch** no longer counts a held message you marked Not spam as the first catch of a name that was later spam.
- **Health** says whether repeater advert signatures can be checked, and how many forged adverts were ignored. The Experimental settings on list is clickable, and page names in plain text link to their pages.
- **Held messages pie chart** draws again (6.67.0 left it without colours).
- **Chart filters everywhere:** every chart with more than one series has chips to hide a series, struck through, as on the 24 hour FloodGuard chart. A spoken note says what is hidden, an empty chart says so, and each airtime hour can be opened from the keyboard or by tapping anywhere on the chart.
- **On a phone:** headline first, detail one tap away. Long notes are trimmed with More, Help folds into headings, "Protection right now" and "How well it is working" fold behind a short headline, and Blocks shows five at a time.
- **Replay** names the rule that held each message.
- **Tests:** more checks added to the suite.

## v6.67.0

A bigger round of page work and some small fixes. FloodGuard is now 1.7.5.

- **Airtime charts:** every kind of packet has its own colour, so nothing is grey any more. You can filter the 24 hour chart by kind (quick choices or one at a time), tap a bar to see what that hour went on, and tap a doughnut segment to open it.
- **"Others" opened up:** the ways in beyond the busiest eight are counted ("12 other ways in") and open as a full list, instead of one grey slice.
- **Review the numbers:** rows in Most held, the repeaters table and the repeated-message groups now have a Messages button that opens the messages behind them.
- **A changing number on the end of every post** no longer slips past the repeat holds when the Experimental repeat discount is on, for short and long messages.
- **Known status:** a message that got through only by a shorter route than the held copies of a name no longer counts towards that name becoming known.
- **Auto level:** only an answer on a message SpamGuard held or stopped can stop it tightening, whichever way the answer arrives.
- **Made-up repeater adverts:** a repeater's advert only counts towards the map if its signature is genuine, so invented adverts can no longer make an innocent repeater look like the way spam came in.
- **Blocks page figures:** the evidence-quality numbers have Show buttons for the messages behind them, plus the time to first catch and names held on more than one day.
- **Front page:** four plain answers at the top, and a short "this release at a glance" on Health.
- **Tests:** new checks for the above, a copy-floor learning guard, and airtime entry counts.

## v6.66.0

Fixes from a red-team run and a week of real traffic, and a few small additions:

- **Route checks are retired.** SpamGuard no longer sends trace packets, whatever an older install had switched on, and the settings are gone.
- **Old advert routes no longer count** towards where spam came from, and "confirmed" needs that repeater's own support.
- **Auto level** no longer holds still because of fine marks on ordinary messages that were never held.
- **Copied-name holds:** a copy that gets through by a short route no longer changes what SpamGuard learns about the real person.
- **Marking a message fine from a name that can't become known by itself** says so and offers to trust it. New setting, off by default: treat a callsign with a tag as a person's name.
- **The airtime charts** show every kind of packet on its own.
- **Experimental settings** write short counts to the evidence log when they act.
- **Tests:** a stricter red-team pass, a varied slow-drip test, a replay of last week's labelled examples, and a combined-engines test.

## v6.65.1

Fixes from an outside review of 6.65.0:

- **A route code is no longer marked confirmed without a repeater seen next to the one after it.** A code that nothing supports stays unresolved.
- **A steady location now counts from its own start**, so a repeater that moved is not reported as steady since before the move.
- **The Experimental ranking no longer counts an advertised location, or missing history, as support.**
- **Two repeaters with the same name now show the end of their keys** on the map, so they can be told apart.

## v6.65.0

Fixes from an outside review of 6.64.0, a calmer full-window Spam sources map, and some new reports:

- **Spam sources map fills the window.** The list of places sits beside the map (under it on a phone), and choosing a dot or a row shows the evidence in a side panel instead of a popup. Only the biggest few places carry a name, small places are small dots, the area a sender can be in appears for the chosen place only, and the key is folded away.
- **Possible repeaters show what supports each.** For a shared route code the panel lists every candidate with whether it was seen next to the repeaters the spam was handed to, and a note on whether its advertised location has stayed put or moved. It says when only some of the candidates are shown. Nothing is blamed or blocked.
- **New, Experimental (off): rank the possible repeaters by how much supports them.** Still never names a source.
- **New, Experimental (off): spare short routes when holding a copied name.** The hold on a repeater also asks for at least as many hops as the copies have had, so the real person's shorter routes through it are not caught.
- **How well it is working** on the Blocks page: what was caught, missed or wrongly held, counted only on messages you answered, and said to be a floor.
- **Back up your answers and their secret** from Settings. Loading a backup only adds, and the secret is restored only if this one was lost.
- **Fixes:** "Let newcomers behind a blocked repeater become known" now needs two messages by another way in, as its text says. Candidate evidence is matched by the repeater's full key, not its name. When each repeater was first heard is kept across restarts. Health reports the undo secret as a field. Replay can leave out answers that differ between files (`--strict-labels`). The incident screen keeps answers on these messages apart from answers on the same names elsewhere.

## v6.64.0

Fixes from an outside review of 6.63.0, plus three new Experimental settings, all off by default:

- **An ambiguous place on the spam map now draws no pin and names no repeater.** The table says the code is shared and names none. Each repeater that could have been the one is shown as a small grey ring marked "possible, not blamed", with its location, and one first heard after the spam is marked as such but never ruled out. The list now uses the same repeaters the sharing count does.
- **A new repeater cannot make a route code look shared for blocking**, whichever list it came from (the settling rule now applies to both).
- **Health warns when the undo secret cannot be saved.**
- **The incident screen adds up your earlier answers on the names in it.**
- **Replay** counts answers that differ between log files and calls the detection delay an estimate. The review pack no longer says the tests passed unless a test log says so.
- **A chosen filter chip (such as To review) no longer goes unreadable when the pointer is over it.** The new check of every colour scheme in hover, focus and pressed states at phone width found it.
- **New, Experimental (off):** end quiet holds from your Spam answers after a day; catch repeats that change a little each time; let a newcomer behind a blocked repeater become known once they have arrived another way.

## v6.63.0

A more trustworthy replay tool, safer recovery of the undo key, and clearer pages for reviewing and for FloodGuard:

- **Replay is more faithful.** It now uses the repeater adverts in the log to rebuild the map, applies the text-sense setting the way the live plugin does, follows recorded settings changes in time order (`--recorded follow`, or `--recorded last`), counts answers that point at messages not in the log, and reports how long each campaign ran before the first hold. Old figures are indicative only.
- **A lost or changed undo key is noticed.** If the private secret file for taking answers back goes missing, Health says so for 14 days, and a damaged file is kept aside instead of being overwritten. The backup instructions now include it.
- **Messages to review show how long they have waited**, and a message panel shows your earlier answers on the same name.
- **The settings history compares the day after a change with the day before** (counts only, with a caution).
- **The spam map no longer pins spam on one repeater when a short route code is shared.** Each place is now confirmed, probable, ambiguous or unresolved. An ambiguous place names none of the repeaters that could be responsible, lists them once, and says nobody is blamed or blocked because of the map.
- **A chart of what stopped the spam** in the last 7 days, grouped by kind of rule, with a table, and "not measured" when there is no log.
- **Auto level writes down what it would do against what it did**, and the page shows the gap.
- **FloodGuard 1.7.4.** The page shows who lost ordinary-looking messages to the hop limit in the last 7 days, and a one-line view of where the airtime is going with a warning when the data is too thin. Display and log only: no limit changes.
- **A review pack builder** (`tools/review_pack.py`) turns a release into a few pasteable files for an outside reviewer, with instructions that ask for findings with file and line.
- New tests: the narrow-screen check (fifteen widths from 320 to 1280 px including each wrap point, tall buttons, keyboard reach), a patient drip whose entry repeaters rotate, trust decisions surviving tens of thousands of disposable names in any order, trust kept exactly through damaged saved copies, and small batches of newcomers never being held.

## v6.62.0

Fixes to the colour schemes and to taking answers back, and two ways copies were slipping past are closed:

- **Colour schemes fixed.** In several schemes the sidebar's small print, a few buttons and the Chrome pearl and Bubble glass gradients were hard or impossible to read, or did not show. All fixed, and a new test now checks every scheme on every main page.
- **More look-alike characters are recognised**, so a message with a few of them swapped in is treated as the same message.
- **Short repeated messages from one name** are caught sooner, such as a greeting that only changes one word each time.
- **Taking an answer back is safer.** If one part cannot be taken back, the rest is done and the part left over stays on record, so trying again finishes it. The record of answers is now keyed with a private secret kept in its own file, and SECURITY.md says plainly that it is pseudonymous. Answers given before the update can still be taken back.
- **FloodGuard 1.7.3.** The long-limit watch counts the part of an hour it could not split by reason as unknown.

## v6.61.0

Sixteen more colour schemes, and fixes to 6.60:

- **Sixteen new colour schemes** on Display, grouped into terminal and computer looks and bright, playful ones. Text and controls meet the same contrast checks as the others, and charts keep their own clear colours in every scheme. Animated backgrounds switch off with reduced motion.
- **Taking an answer back survives a restart.** The record of what an answer did is kept for two weeks (it holds no message text), and a take back that partly fails now says so and can be tried again.
- **Incident counts say "at least"** when the count stopped at its limit.
- **Clearer reasons.** A message FloodGuard did not pass on no longer says "Not passed on" twice, and copies show as "N copies".
- **Blocks and People.** A note that the spam share comes from your answers only, and People "History" is now "Recent moves", with a note that it is checked about every ten minutes.
- **FloodGuard 1.7.2.** The long-limit watch splits stopped messages by which limit stopped them, and says when an older hour cannot be split. Still only a record.

## v6.60.0

Safer incident answers, and a better FloodGuard measurement:

- **Incident answers ask more often.** An answer covering different messages now asks for a second press, even from one name, and says how many different messages and names it covers.
- **Incidents say what is not shown.** When part of an incident is past the list's row limit, the screen says how many more messages belong to it and that an answer covers only the ones listed. The old warning could never appear.
- **Take back lists what it does.** Before you press, it names the blocks and trust that taking back would lift, and the blocks that stay because they came from somewhere else.
- **Blocks table, more detail.** Each block also shows how many catches were repeats of a name already caught, how long it has been in place, and what share of the messages you answered were spam.
- **People history.** A name's recent moves between stages (for example known, then on watch, then known again) are kept for thirty days and shown on People with a short reason. Reading only.
- **FloodGuard 1.7.1.** The long-limit watch now measures the past day hour by hour: hours over the level now, hours still over at the small rise, and messages stopped in hours the rise would have left alone. The record also keeps how far the stopped messages had come, so a later version can replay the limit. Still only a record; nothing is changed.

## v6.59.0

Incidents on one screen, and a watch on a limit that stays on:

- **Incident screen.** In Messages, a message that belongs with others offers **See the whole incident**. It shows what happened, why it was flagged, who is involved, the facts for and against, and what each answer will do, and lets you answer all of it at once. Messages join by similar wording or by the same name SpamGuard doesn't know; a known name never joins two incidents, and joining never holds anything. When an incident belongs to a linked campaign (the groups on Spam sources), the screen says why they are linked and can select the whole campaign for one answer; a link by repeater alone is only shown.
- **Safer answers.** An answer that covers several names now asks for a second press, even when the messages are grouped into one row.
- **FloodGuard 1.7.0.** When the flood limit has been on for more than two days, FloodGuard now checks every six hours what a small, capped rise of the busy level would do, and writes it to the evidence log and the FloodGuard page. It only watches: nothing is changed. It is there to tune a safe fix for busy radios from real traffic.
- **People stages.** Each name on the People page shows where it is (new, learning, known, quiet, watch, held or trusted), what that means and when it would end. Reading only: nothing is treated differently.
- **Take back an incident.** An incident screen can undo all the answers you gave on it, after a second press.
- **Scheduled bots.** A name tagged as a scheduled bot now says why: how many broadcasts, over how many days, at what usual time, and whether its Public posts are held.
- **How the blocks are doing.** A seven-day table on the Blocks page: what each block caught, how many you called spam or not spam, how long it holds, and whether it still catches anything. Counts only.
- **Plain-HTTP notice.** Opening the page over http from another computer shows a dismissable note about reaching it safely; a new section in the install guide explains how.
- **Other languages.** Text clean-up no longer strips the vowel and sound marks of Indic, Thai and kana scripts, so words in those languages stay whole.

## v6.58.0

Clearer about what happened to each message, better for meshes outside the UK, and fewer things to answer:

- **Messages** now says what openHop actually did. A message that openHop didn't pass on shows as **Not passed on**, with the reason (usually FloodGuard's hop limit), instead of Delivered. "Held" is now **Stopped, may be real**, and only real-looking names go there; everything waiting for you is under **To review**.
- **Messages in any script** (Cyrillic, Greek, Arabic, Hebrew, Chinese, Japanese, Korean, Thai and others) are now compared properly. Before, their letters were dropped, so different messages could look the same. Bot channel names are also recognised in a few more languages.
- **On by default** after a week of real-world use: counting names made only of capitals, digits and symbols as made up, keeping ordinary messages from new arrivals off Missed spam, and keeping a hold going while it is still catching.
- **Scheduled bots on Public** (experimental, off by default): names that post the same notice to Public and other channels at set times are tagged as bots, shown on People and on the map, and can have just their Public posts held.
- **Spam sources** explains in one line why places are estimates, the table says when a repeater's code is shared, and repeater codes in Messages and Blocks link straight to that repeater on the map.
- **FloodGuard** shows how many hours and packets its limits were learnt from, and diagnostics include how much it stopped. A congestion hold now says how many packets it held, where it used to say "0 catches". It points out the lower limit for floods with no region when the repeater uses regions.
- **Updates** run from the update script now check the download's build record as well as its checksum, with no extra tools needed.
- **Settings** has one place for everything: SpamGuard, FloodGuard, Channels and Display tabs. FloodGuard's settings moved there from its page.
- **Health** shows how long saving and writing rules take, and diagnostics include what any warning says.
- **FloodGuard 1.6.0.**
- **Also:** each experimental setting says what it did in the last 7 days. Blocks shows a renewed hold's history. Replay flags say how far a packet came. Lookalike names show how alike they are. Old adverts are counted but no longer fill the replay chart. Fixed a rule that openHop refused when a message had no sender name.

### FloodGuard 1.6.0

- **Says what its limits were learnt from**, and diagnostics include how much it stopped.
- **Congestion holds count what they held.**
- **A hint for meshes using regions** about the limit for floods with no region.

## v6.56.0

- **Bot-safe channels** no longer list copied greetings and test messages under Missed spam.
- **Not passed on by FloodGuard.** A message your repeater didn't pass on because of FloodGuard's distance limit says so in Messages, so it isn't mistaken for a spam catch.
- **Lookalike names.** After putting a name on watch, its row on People offers to watch names like it heard this week, in one tap. Nothing changes until you choose it.
- **Experimental, all off by default:**
  - New arrivals on a familiar way in stay off Missed spam. Nothing is held or let through differently.
  - Replay watch: flags old packets and adverts heard again, on Overview and in Messages. Flags only.
  - Short names of capitals, digits and symbols count as made up.
  - A hold still catching spam is renewed instead of lapsing, up to a week.

## v6.55.0

- **Bot-safe channels to check.** Channels an earlier version made bot-safe without a bot-like name are listed on the Channels page to keep or switch to Block spam. Nothing changes by itself.
- **Saved data from a newer version** is read as far as this version understands, kept as it was, and noted on Health.
- **Service words in channel names** count only at the end of a word (#ukweather, not #weathered).
- **Why it got through** uses the channel's protection when the message arrived.
- **Private channels** say they may be more than one channel sharing a tag. Health shows when openHop's mode was last read.
- **Private channels are personal data.** Their names are hidden like people's in the scrambled evidence download and never in the diagnostic export; their keys never leave the Pi. The project's own checks refuse any channel key in its code.
- **Spam sources narrowed.** A sender heard by several repeaters is placed where all of them can hear it. A first repeater code that no repeater using it has been next to is called made up rather than pinned on one. Tap a place to draw its main routes. Spam names that also advertised are shown as a clue.
- **Route checks (experimental, off, transmits).** At night and only when the radio is quiet, a few small traces an hour check which repeater really sits where spam entered. Needs route traces in openHop; until then nothing is sent.
- **Bot answer.** Next to Spam and Not spam: holds just that name on that channel for a week, without blocking its words for anyone else or teaching the spam checks. Bot-safe and Count only channels leave bots alone.
- **Not spam no longer trusts the name by itself.** It lifts what held the message; a tick box makes it trust the name on that channel too. A stopped message can't be sent again, and it says so.
- **New arrivals** on People: names first heard this week, newest first, with how they came in.
- **Machine messages** no longer hold a known name for a day.

## v6.54.0

- **Private channels.** Channels SpamGuard can't read are called private channels, shown by their tag with when they were last heard.
- **Overview layout.** Mode and Protection level use the full width when nothing sits beside them.
- **Bot channels by name only.** A channel is made bot-safe, or asks before full blocking, only when its name says so. Busy traffic from few names is shown as a hint ("looks automated?"), with the reason in the list.
- **Daily codes dropped on time.** Channel counting drops yesterday's codes when the day changes, even if nothing is heard after midnight.
- **Why it got through** uses whether the name was trusted when the message arrived.
- **openHop's mode** is only used while it is recent; an old reading shows "Not known lately".
- **Diagnostic export** says it holds system and configuration details, saves exactly the preview, and carries a layout number. Saved state does too.
- **Answering several names** says what the answer covers: copies from any name for Spam, only these names for Not spam.

## v6.53.0

- **openHop not repeating.** When openHop is set to Monitor or No TX, the Mode card and the protection panel say so, since there is nothing for Protect to stop.
- **Unnamed channels hidden.** The busiest channels list hides channels whose name isn't known, with a tick box to show them.
- **Channels you read are always listed** in the busiest channels, even before their first message.
- **Bot channels by whole words.** #latest, #contest and #botany are no longer taken for bot channels. Adding one that is says why, and how to change it.
- **Fewer details kept when counting channels.** Names are counted with a code that changes daily, can't be matched across channels, and is deleted when the day ends.
- **"Protected" needs recently confirmed rules.** The Overview no longer says Protected if openHop's rules haven't been confirmed for a while.
- **Why it got through** uses the mode at the time and says "probably" where the reason is worked out.
- **Settings changes** also show changes found at start-up and those made by a profile.
- **Answering several names** shows the names and texts before you confirm.
- **Campaign links** show when each group was first and last seen, names in more than one campaign, and when a link rests only on a shared repeater.
- **Diagnostic export** on the Health page: versions, settings and health for someone helping you, with no names, messages, keys, channels or routes. Preview it before saving.
- **Safer recovery:** each save is numbered, so the newest is found even if file dates change.

## v6.52.0

- **Safer recovery after a power cut.** If power is lost in the middle of a save, SpamGuard now starts from the newest copy of its data, whichever kind it is.
- **Not spam covers one name only.** Marking one person's message Not spam no longer clears the same text from other names out of To review. A Spam answer still covers every copy.
- **Answering several names at once asks first,** saying how many messages and names it covers.
- Sigstore's key list is also checked for the TUF format version.
- **Busiest channels on the mesh.** The Channels page ranks every channel this repeater hears by the last 7 days, with a 14-day trend. #hashtag channels are named when people mention them or when they're well known. Found channels are only counted; one tap protects them. Channels quiet for 30 days drop off. You choose how many to show, the sort order and which kind.
- **Bot-safe protection for bot and test channels.** Each channel can block spam, be bot-safe, or count only. Bot-safe still stops links, junk, copied names and floods, but not the repeats and busy names that bots produce just by working. Channels like #weather, #test or #ping, or ones where a few names send most of the messages, get bot-safe by default. Full blocking there asks first, or can be refused outright in Settings.
- **Protection at a glance.** The Overview says whether you're protected right now, with the mode, openHop's connection, checking, rules and FloodGuard. Health shows when each part last worked.
- **Settings changes.** Health lists recent setting changes, with before and after and whether you or SpamGuard made them. Kept on the Pi only.
- **Why it got through.** Marking spam that wasn't stopped gives a short reason, such as a first sighting or a Count only channel.

## v6.51.0

- **Much less writing to the SD card.** Saved data is compressed (about a sixth of the size), routine saves happen every 15 minutes rather than 5, and urgent saves during a spam storm at most every 30 seconds. Changes you make are still saved at once. The file older versions used is left in place, so rolling back still works.
- **No duplicate adverts in the evidence log** after a restart.
- **Less to review.** To review now holds messages that were held, plus any that went out with a link or garbled text. Other messages that looked like spam but went out are still listed under Missed spam. On this repeater's logs that is about two thirds less to answer. A setting brings back the old behaviour.
- **Similar messages are grouped**, with a button to select a group and answer it at once.
- Messages SpamGuard matched to one you marked as spam have their own tab, kept apart from your own answers.
- The To review count keeps its last number if it can't refresh, rather than showing 0.
- Clearer wording on what Not spam does.
- **Sigstore's key list checked in full.** When Sigstore changes its keys, its published list is now checked the way TUF requires, including signatures, expiry and protection against old files being replayed.
- Listen-before-talk readings now follow each packet's own outcome.
- The People warmth bar runs cool to warm in every colour style, like the protection slider.

## v6.50.0

- **Update checks, done properly.** The build record for each update is now checked the way Sigstore's own tools do: certificate from Sigstore's authority, issued to exactly this project's release workflow, and recorded in Sigstore's public log while it was valid. If Sigstore changes its keys, its published list is used instead.
- **Campaign links** group only on strong evidence. A weaker sign, such as a shared repeater, now shows separately as "possibly related". Groups can be hidden for 7 days, with an undo.
- **Runs better unattended.** A failed save is kept and tried again, and Health says so. Health also shows a start from the backup copy, and background jobs that keep failing. The page says when SpamGuard is still starting rather than waiting.
- **FloodGuard** shows how often the repeater had to wait for a clear channel before sending (openHop's listen-before-talk), with a hint at the likely cause. Shown only; nothing acts on it.
- **Display:** the protection slider follows each colour style from cool to warm, clearer chart colours in Amber and Matrix, two smaller text sizes, and more room around the graph channel picker.

## v6.49.0

- **A simpler page.** Fewer menu entries, with related pages as tabs; shorter Overview and FloodGuard pages; charts you can tap into for detail; one Change button per block; tables that keep their labels on a phone.
- **How campaigns link up:** a read-only view of campaigns that look like the same sender, and why.
- **Six new colour styles** under Display: Mesh blue, Retro 80s, Red team, Matrix, Amber terminal and Map. Every one passes the same contrast checks.
- Plugin updates also check GitHub's build record for the exact file before installing.

## v6.48.0

- **New experiment: stop machine messages** on Public or on every channel. Off by default; they are still counted on the Overview.
- **New experiment: congestion holds.** While the radio is congested, one repeater flooding in one kind of packet can have that kind held for a few minutes. Off by default, with a watch-only mode.
- **FloodGuard shows what the airtime went on:** each kind of packet, the repeaters it came in through, steady polling, anonymous requests and, where openHop reports it, each radio. Also openHop's own advert limit, which can be switched on there.
- **People shows device names:** other names a device has used, and names used by more than one device.
- Emoji reactions from some companion apps are no longer mistaken for repeats.
- Spots more kinds of bot on Public.
- Automatic updates retry and say why one didn't finish. The page copes better with a weak signal.
- Safer by default: an explicit list of home networks (with a setting for extra ones such as Tailscale), tighter checks on plugin handover, and a rule that could match everything is never sent to openHop.
- The Health page warns when openHop's rule-check fix can't be checked, and shows a few more readings.
- The Overview's line about machine messages is shorter.

## v6.47.1

- **The web page is safer by default:** without a page password it only answers devices on your own network.
- More tests and fuzzing for what the page accepts.

## v6.47.0

- **Look after itself:** a new install can be set to run unattended in one tap from the Overview. It turns on automatic updates, Auto level, route blocks without asking and the evidence log Auto level needs. Each part can still be changed under Settings.
- Auto level can follow its early suggestion before you have marked messages, up to a cap, when you choose.
- **People** can be ordered with the most likely spam first, and filtered to names worth a look, names to check, and names you marked. Rarer filters fold under More, and your choice is remembered.
- Old values of your own that override the protection level can be cleared in one tap.
- Marking a message as spam ends the channel trust its sender got from an earlier Not spam.
- Labels in the evidence log record when and where the message was heard, and replays treat a Not spam answer as the Pi does.

## v6.46.0

- **Copied names:** a name's usual pattern takes a little longer to learn, and is harder to teach from the wrong side.
- **The map** shows copies of a name with the area they came from, and says how many couldn't be placed.
- **Evidence downloads** round repeaters' locations by default, or leave them out if you choose.
- More tests for copied names and the map.

## v6.45.0

- **Better at telling a person from someone using their name.** More copies are recognised, only the copy is held, and the hold ends if it turns out to be the real person.
- **People shows a copied name clearly.** A Name copied filter, a warning on the name, and a list of where its messages come from, each marked Usual, New direction or Probable copy.
- **A bar under each name** runs from cool (looks genuine) to hot (probably spam), with the reason in words.
- **Messages** tags a probable copy, and Spoofed holds only the copy.
- **Not spam on a held copy** asks first, then lifts the hold if you say it was them.
- **The spam map says how sure it is.** Each place shows the area the sender can be in, marked Certain, Likely or Rough guess, with a table underneath. Places it can't back up are no longer shown as certain.
- **Copied names on the map**: where copies of a name came from, next to where the real person is usually heard.
- **The evidence log keeps repeaters' public locations**, so a log can rebuild the map later.

## v6.44.0

- **Steadier under a long attack.** Protection keeps something in reserve for a large flood, however much smaller spam came first.
- **Lighter on a small Pi.** Rule changes that only tidy up are written together every couple of minutes; new holds still go at once.
- **Unreadable bytes** from names SpamGuard doesn't know are held.
- **Trust is more careful.** Marking a held message as not spam trusts the name on that channel only, and marking a trusted name's message as spam ends its trust. Trust everywhere is one tap on People. An answer that goes against what SpamGuard saw (for example, a message you marked as spam before) is asked about first.
- **After updating, check your trusted names.** Names you trusted before this version wait on the Overview for you to confirm, with the reason. Names in your config file are kept, and people SpamGuard knows still get through meanwhile.
- **People** shows your marks on each name and flags names you've marked both ways, how close a new name is to being known, and where a name is trusted. Warnings about a trusted name arriving from a new place come at most twice a day.
- **Adverts** flooding in through one neighbour are suggested for a hold (never held by themselves).
- **Colour choices fit a phone screen**, in a grid with every label whole.

## v6.43.0

- **Fewer rules for the same protection.** Rules that another rule already covers are skipped, and idle repeated-sentence holds end sooner.
- **Safer mode changes.** Leaving Protect asks first, and a banner says while protection is reduced. A hint appears when no page password is set.
- **A summary of what was held** by day, week or month, on the Overview.
- **Accessible colour schemes** in Display.
- **The Auto level box folds away** once reviewed.
- **Plainer help** for app-packed text, and a short note on repeated messages that are genuine.
- **Tougher testing** against fast, rotating floods.

## v6.42.1

- **Pages no longer go blank on a quiet repeater.** After an hour when the radio heard only packets sent straight to it, the Overview and most other pages could show no content for up to a day. Thanks to jaxxks on the MeshCore Discord server for reporting it.
- **A problem in the Overview history no longer blanks the other pages.** That part shows empty and the log says what failed.
- **Clearer log line** when a page request fails: it now says where.

## v6.42.0

- **Steadier against one sender repeating itself.** A message that keeps coming back from the same name is recognised more reliably, long or short.
- **Scrambled evidence download hides more.** Node names and keys heard in adverts, and a few other places names could appear, are now replaced with codes too. If you have shared a scrambled log before, it may have included the names of nodes you heard.
- **Repeating a message no longer helps a name become known.** Only different, ordinary messages count towards the known pass.
- **New experimental setting:** hold app-packed text on Public from names SpamGuard doesn't know. Off by default.
- **Fresh test scorecard** for this version, with the latest replays of real traffic.

## v6.41.0

- **Automatic updates.** Offered once on the Overview, with a Not now button, and kept under Settings > Updates. New versions install by themselves a couple of hours after they come out, so your repeater keeps up with the spammers without you checking. Off until you turn it on.
- **Steadier protection against persistent spam.** Spam that keeps coming back in slightly different forms stays held more reliably.
- **Your Spam answer lasts.** Saying Spam about a message that is already held now keeps holding copies of it after the block that caught it has ended.
- **Quicker on small Pis.** Labels, settings and the level slider answer straight away; saving and updating openHop's rules happen in the background. Using the suggested level no longer switches Auto off.
- **Spot reworded spam from your marks is on by default** and out of Experimental, after weeks of live use without a genuine message held. People SpamGuard knows are never held by it.
- **People: a Held standing.** A name SpamGuard keeps having to hold for spam is now shown as Held, not Learning, with what it did and what is holding it. Trusting a name ends SpamGuard's own holds on it.
- **The browser tab now shows your repeater's name.** 6.40.0 looked for it in the wrong place, so it never appeared. You can also type a name of your own under Settings (search "browser tab").
- **An anonymous count of installs.** Once a day SpamGuard downloads a small file from its GitHub releases, so the developer can see roughly how many repeaters run it. Nothing about your repeater is sent, the Updates page says so, and Settings > Updates has a switch to turn it off.

## v6.40.0

- **Fewer genuine messages held.** A block on a repeater or a route now holds messages that start there. Messages that only pass through on a longer route get through.
- **Spot copied names is now on by default.** A known person's name arriving from somewhere they never are is held from there, and the real person is left alone.
- **Remember spam sentences is now on by default**, with a fix so it no longer makes links from new names more likely to be held.
- **The browser tab shows your repeater's name**, so several SpamGuards open at once are easy to tell apart. Thanks to AW for the suggestion.

## v6.39.0

- **Remember spam sentences (experimental, off by default).** Spammers who change their name for every message often reuse the same sentences. With this on, those sentences are held for longer. Greetings and short messages never count, and people SpamGuard knows get through.

## v6.38.0

- **Spoofed answer.** Next to Spam and Not spam, for a message that uses a real person's name. It deals with the copy and leaves the real person alone.
- **Route notes (experimental, off by default).** An optional note on a message and on the People page about whether the route looks genuine, with the reasons in words. It is a guide for you and holds nothing.
- **The evidence log** records a little more about how each message arrived.

## v6.37.0

- **People page.** Everyone SpamGuard has heard, with how far it trusts each name and why, where they are usually heard from and the last route heard, flagged when it isn't one they normally use. Search, filters, A to Z with a letter index, and one screenful at a time. It replaces Exceptions; the other lists moved to Blocks and Spam sources.
- **On watch.** A name that sent spam is treated as a stranger until its messages look normal again, then comes off watch by itself. Your spam answer on a known name now does this instead of forgetting them.
- **The list looks after itself.** Names that never become known are dropped a week after they were last heard.
- **Fewer genuine messages held** by blocks on a spammer who keeps changing their first repeater.

## v6.36.0

- **Answered messages are listed once.** A message you have answered leaves every list in Messages except **Answered**, and so do reworded copies of a message you said was spam. "Held for review" is now just **Held**.
- **Channels: choose where spam is blocked.** Each channel has a **Block spam here** switch; off means SpamGuard only reads and counts it. An experimental option, off by default, lets SpamGuard's own holds follow spam to every channel.
- **Narrower holds for people you know.** A flood under a known person's name is held only through the repeaters it used, and a busy repeater your regulars use is not blocked on the strength of made-up names alone.
- **One more disguise caught**, and after you remove a block on a repeater SpamGuard holds only the spam's route instead of leaving it open.
- **What the page says was held is what openHop held.** SpamGuard's own records now use the same tests as its rules in openHop.
- **More careful with your openHop.** It only touches its own rules, no longer switches openHop's rule engine back on if you switched it off (Health says so, with a button), and a later change in the config file wins over an earlier one on the page.
- **Sturdier.** The page keeps answering while SpamGuard waits on openHop, unreadable saved data is kept aside instead of overwritten, and the standalone service runs with fewer rights.

## v6.35.0

- **A simpler page.** Messages is now the one place messages are listed, and it opens on **To review**: the ones SpamGuard would like your answer on. The Overview's numbers open it already filtered. The separate Possibly genuine list, the live feed and the Overview's own list are gone.
- **Two answers: Spam or Not spam.** You answer, SpamGuard chooses what to do and says what it did, and **Take it back** undoes it. Once answered, a message and its copies leave To review.
- **Clearer words.** Stopped, Held for review, Missed spam and Delivered; a name someone else is using is always a "copied name".
- **Your own blocks and mutes cover every channel by default** when SpamGuard reads more than one.

## v6.34.0

- **Your own blocks and mutes can cover every channel.** Choose "every channel" when you add one, or change it later under Blocks, instead of adding the same block once per channel.
- **Keep two SpamGuards in step.** Export the blocks, mutes and exceptions you added yourself and import them on another SpamGuard (Settings). Importing only adds; channel keys are never included.
- **Your blocks stay on the channel you chose.** SpamGuard's own counts now match openHop for these, and a block for a channel you remove stops instead of moving to Public.

## v6.33.0

- **Fixes from a full security and reliability review.** Detection is more consistent with what openHop enforces, and a few ways round it are closed.
- **Spot copied names (experimental):** fewer false holds of genuine people.
- **Your spam marks do more.** Marking a message from a known name as spam now acts on it, and the page says what it did.
- **The page password now also protects viewing.** Without a password, the page only answers on your own network's addresses and names (see `allowed_hosts`).
- **Updates are checked more strictly.** Plugin updates are checked against the release's checksums, and the page only installs newer versions.
- **More robust.** A damaged state file, an unexpected config value, a clock jump or a failing check no longer stops SpamGuard; the Health panel says what went wrong.
- **SpamGuard's saved data is now readable by SpamGuard only.** Use the page or the evidence download to see it.

## v6.32.1

- **Spot copied names (experimental) is harder to dodge.** Near-identical spellings of a name are treated as one person, copies can no longer rewrite who that person is, and a hold stays on while it keeps catching copies.

## v6.32.0

- **Keeping bots off Public and stopping repeat sends are now standard features, on by default.** Both proved themselves as experiments: nothing anyone marked as fine was stopped. Turn either off in Settings. If you had set them yourself, your choice is kept.
- **Spot copied names (experimental) catches more copies.**
- **New: Hold this name from a repeater.** On a message you've labelled as spam, hold that name only when it arrives through the same repeater, for 7 days. The real person still gets through from anywhere else.

## v6.31.1

- **New experiment: Spot copied names** (off by default, under Experimental). Helps spot messages sent under a copy of a regular's name. Each hold says whose name it was, so you can check it and remove it if it was really them.
- **Keyboard-junk detection improved.**

## v6.31.0

A second private review looked for more ways round SpamGuard. This release closes or narrows the ones SpamGuard can deal with on its own; the rest need changes in openHop (an exact-text rule can't ignore capital letters) or can't be seen by a repeater at all (private messages), and are described only in general terms here.

- **Disguised copies bring a short newcomer hold.** When the same message keeps arriving from several names with its letters changed each time, so no text rule can match the next copy, only people SpamGuard knows get through for 15 minutes. This counts towards the limit of two automatic lockdowns an hour.
- **Invisible spaces count as keyboard junk.** Messages from names SpamGuard doesn't know with invisible spacing characters in them are held on Public. The joiners used inside emoji and kaomoji are left alone.
- **Links without "http" or "www" are links.** Website addresses with a path ("example.com/page"), and "dot com" style spellings, are now held and counted like other links.
- **Long or wordy @[...] brackets are read** whatever surrounds them, since no MeshCore name is that long.
- **While automatic lockdowns are paused, a flood still gets holds** on the repeaters it comes in by, for 15 minutes.
- **A repeater many known people use gets a narrow route block on one sign**: just the route the made-up names take through it, while the whole repeater still needs two.
- **Adverts from repeaters first heard in the last few hours don't make a code look shared** when deciding whether to block it.
- **Marking a message as spam ends that name's long-standing pass** for keyboard junk for 30 days, as does tripping limits repeatedly.
- **Copies of a known name at quiet times are checked for names with less history** (10 messages from their usual way in instead of 20).
- **New: Mute this name for 7 days.** In Messages, on a message you've labelled as spam, you can hold everything from that name on that channel for 7 days. It's for a name that mixes ordinary chat with spam; anyone using the name is held, so it only happens when you ask, and it lapses on its own.

## v6.30.0

A private review looked for ways a spammer could get round SpamGuard. This release closes the ones SpamGuard can close on its own; the rest need changes in openHop or signed names, and are described only in general terms here.

- **Fixed: keyboard-symbol junk was counted as "possibly genuine".** Messages the new junk block caught were listed under Possibly genuine and counted as genuine-looking held, so on a new install a handful of them stopped SpamGuard switching itself from Monitor to Protect. They are now counted as stopped spam.
- **Someone copying a known person's name can no longer get that person held.** When a known name suddenly sends far too much, or repeats itself, only through repeaters that person is never heard through, SpamGuard holds the name from those repeaters only and doesn't count it against them. The person still gets through from their usual way in and keeps their known status.
- **Throwaway names typed by mashing the keyboard never become known**, however quietly they start. Names in other writing systems are not affected.
- **Text hidden where a reply's name goes is read.** A message made almost entirely of long @[...] brackets is now checked like any other text, so copies of it are caught. Ordinary replies to someone are unaffected.
- **A copied name can't teach SpamGuard a new way in.** Messages later judged to be someone copying a known name no longer count as that person's usual way in.
- **Copies of a well-known name are watched at quiet times too.** When there's no attack, a name with a long history sending keyboard junk or a link through a repeater it has never used is held from there.
- **Keyboard junk needs a long-standing name to get through.** A name known for under a week, or with only a few messages, no longer gets past the keyboard-junk block, so a name that earned the known pass quickly can't use it for junk. Names known for longer are unaffected.
- **A name of "?" counts towards "far too many messages"**, like any other name.
- **Automatic lockdowns can't be set off all day.** After two in an hour, automatic lockdowns pause for two hours and the page says so; you can still start one by hand.
- **A repeater many known people use needs two signs before it's blocked**, so made-up names sent with a faked first repeater can't get it blocked for every newcomer behind it.
- **An allowed phrase only covers messages that are mostly that phrase**, so wrapping spam round it no longer makes the spam exempt.
- **One symbol taken off the keyboard-junk list.** People use it in ordinary chat ("^ this"), and a reply to a spammer with it in their name carried it too. Replayed: one fewer junk message caught across every log, and one genuine reply no longer held.

## v6.29.0

- **Random keyboard-symbol spam on Public is held from the first message.** Some spam is a single message of random symbols from a new name and a new route every time, so there was never a second message to learn from. SpamGuard now keeps a standing block on Public for a few symbols people almost never type in chat, and a few that turn up in keyboard-mashed names but never in real ones. A message with one of them, in the text or in the name, is held unless the sender is a known name. Checked against every evidence log we have: known people pass first, and other channels are never touched. It is on by default and can be switched off under Known people ("Hold keyboard-symbol junk on Public from names it doesn't know"). Removing the block by hand keeps it off for a day, like other automatic blocks.

## v6.28.0

- **Reticulum and other machine traffic is shown on the page.** The Overview now says how many messages from a program (a Reticulum bridge, say) came in over the last 24 hours, how many were Reticulum, how much airtime they used, and a small bar for each hour. They are still only counted, never held for that reason.
- **A label shows as set straight away.** Marking a message as spam or fine now shows at once, the refresh no longer waits behind a slower one, and marking several messages sends them together instead of one after another.
- **Auto level steps back once, as intended.** A run of messages marked fine after one tightening could step the level down once per mark. It is now one step back per tightening. A new test feeds Auto level fake marks, a flapping suggestion, a flood of marks, a clock that jumps back and random input over simulated months, and checks it stays inside its limits.
- **Updates are checked.** Each release now publishes a SHA-256 checksum file (signed with Sigstore). The Update button on the older direct install checks the download against it and refuses to install on a mismatch or a missing file, and also checks the signature when `cosign` is installed. Older releases without checksums can still be installed to go back a version.
- **The installer offers a web page password.** A fresh install asks whether to protect the page with a random password and shows it once. Updates and existing passwords are left alone. The password is now compared in constant time.
- **A route you take off by hand is forgotten properly.** A remembered route is only recorded when its block is really made, and removing a block by hand or clearing all automatic blocks wipes its memory. Remembered routes are also checked when loaded from the state file.
- **Docs.** A test scorecard (what is tested, how much, what isn't), new rows in the security assurance case, and updated security and OpenSSF notes. No change to what is held on the replayed logs.

## v6.27.4

- **A blocked route comes back faster.** Once SpamGuard has blocked a route for made-up names behind a changing first repeater, it remembers that for a week and blocks it again after 2 new made-up names instead of 5. This closes the gap after a block runs out and the same spam trickles in one new name at a time. Known people still get through and a route three regulars use is never blocked. Replayed on 2 to 6 November it held 9 more made-up-name messages on balanced settings and none that were marked fine.

## v6.27.3

- **Spam that borrows a trusted first repeater is caught by the route after it.** A spammer can write any first repeater into the start of a path, and has started using one that real people use (so SpamGuard rightly refused to block it). When enough made-up names come in on the same two repeaters after the first one, whatever it claims to be, that route is held for people SpamGuard doesn't know. Known people still get through, nothing is held for ordinary-looking names, and a route three regulars use is never blocked. Replayed on 2 to 4 November it held 18 more made-up-name messages on balanced settings and none that were marked fine.
- **Auto level (optional).** A switch under the protection slider lets SpamGuard follow its own suggestion by itself: up to 10 points at a time when it needs to tighten, 5 points a day to loosen and only once a gentler suggestion has lasted 3 days, never above a ceiling you can set (80 to start), holding still after you mark a message as fine and stepping back once if one is marked after it tightened. Dragging the slider yourself switches Auto off, and every move is written to the notes. Off by default.
- **Machine traffic is recognised and counted.** Messages that look like a program talking (Reticulum fragments sent over a channel, or one long unbroken run of encoded characters) are flagged in the evidence log, explained in Messages and counted in the summary, with one note a day. Nothing is held for being machine traffic.
- **The protection level can't be changed by a stray touch on a phone.** Moving the slider now only previews the level, with Apply and Cancel buttons underneath, and the slider no longer grabs a vertical swipe made while scrolling the page. Before, any touch on the bar saved a new level half a second later.
- **Retries are counted correctly in the settings advisor.** A repeat of a message that one of your own rules had stopped on purpose is no longer counted as someone retrying, which made the "stop double sends" suggestion look less justified than it was.

## v6.27.2

- **The map shows again on desktop browsers.** Since 6.24.0 the page asked browsers to send no referrer with any request, and OpenStreetMap now refuses map tiles without one, so the map showed "Access blocked" squares. Map tiles now carry just the dashboard's address (never the page or anything else); everything else still sends nothing.
- **Up-to-date guides.** The README, roadmap and advanced guide now cover the settings advisor, labelling several messages at once and the experimental section.

## v6.27.1

- **Your own drop rules win while SpamGuard is only watching.** In Monitor, SpamGuard's record-only rules now sit after yours, so a repeater or message you drop with your own openHop rule is still dropped. In Protect nothing changes.
- **Regulars stay known past the 24-hour mark.** A name's history was cleared a day after it was first heard, even while they were still chatting, so a regular could briefly be treated as new. It is now kept until a day after they were last heard, and saved that way.
- **Better at spotting made-up names.** More kinds of generated sender names are now recognised, so campaigns from them get the longer block. It only affects campaign blocks, never repeater blocks.
- **The experimental double-send hold never holds people SpamGuard knows.** Their repeats are still counted. In a replay of three days of real traffic this kept the extra catches and removed the one ordinary message it had stopped.
- **The settings advisor counts reworded-spam holds** when that experiment is set to hold, and the evidence log carries the total.

## v6.27.0

- **Settings advisor (suggestions only).** The Overview has a new "Settings advisor" box. It waits until it has seen at least 3 days and 200 messages and your busy-time figure has stopped moving, and shows how far along it is. It then suggests changes with a reason and a button: a protection level from the messages you marked, stopping bots on Public, stopping double sends. It changes nothing by itself and nothing is locked.
- **Several messages can be labelled at once.** The "Worth a look" list on the Overview now has tick boxes, a "tick all" box and one-press "Mark as spam" or "Mark as fine". The Messages screen gets a "select all" box, and shift-click ticks a whole range.
- **Plainer wording for the experimental settings.** Each one now says what it does in everyday words and what the risk is.
- **The evidence log records what the experiments saw.** Each settings record now carries three-day totals for bot messages on Public, would-have-held records for reworded spam, double sends and retries, so a replay shows whether an experiment earned its place.

## v6.26.0

- **Experimental section, hidden until you ask.** Settings has a "Show experimental features" switch, off by default. Features you have already switched on stay visible. With every experimental switch off, SpamGuard behaves as before.
- **New, experimental and opt-in: keep bots off Public.** It starts in count-only mode: bot commands (a message starting with !) and bot replies (SNR with RSSI, or Hops: with Path:) on Public are counted with the airtime they used, and the Overview says so. Turn off "Only count them" and they are no longer passed on. Other channels are never touched. It works entirely on this repeater, with no internet.
- **Holding double sends is now experimental and off.** Counting accidental double sends stays on and is shown on the Overview, but further copies are only held if you switch on the experimental hold.
- **A repeat is only a resend if this repeater passed the first copy on**, so a retry after a failed first send is left alone.

## v6.25.0

- **A repeat is only a resend if this repeater passed the first copy on.** If it never did (blocked, dropped or not sent), the repeat is someone trying to be heard: it is counted separately as a retry and left alone, never held.
- **Confirmed resends.** When the first copy is heard coming back through other repeaters, the Overview says so and how many repeaters took it from this one.

## v6.24.0

- **Accidental double sends are counted.** When one name sends exactly the same message again within 45 seconds (the usual "did that go out?" second press), SpamGuard counts it as a resend, adds up the airtime it used, and shows both on the Overview. Any further copies are held for the same short time. The first copy always goes out, there is no minimum length for counting (a hold needs six characters or more), and the hold follows "Stop one name repeating the same message". New settings: count and hold accidental double sends, and how soon counts as a resend (up to 59 seconds).
- **The page refuses oversized changes.** A change sent to SpamGuard's page bigger than 1 MB is turned away without being read.
- **Browser safety headers.** The page can't be shown inside another site, and the browser is told what it may load.

## v6.23.0

- **New, experimental: learn from your spam marks.** Off by default, in Settings under Experimental. When one name keeps sending reworded versions of spam you marked, SpamGuard can hold what they share. It starts in record-only mode, keeps counts rather than messages, and sends nothing anywhere. A short notice on the Overview points to it and can be dismissed.
- **Replay applies your marks** at the time you made them, so changes that learn from marks can be checked on your own evidence.

## v6.22.0

- **Harder to borrow trust.** A trusted repeater's code that made-up names keep wearing loses its free pass on that route for a while.
- **Identity tags.** Messages show whether a sender is signed, a copied name, a known name only, or unknown.
- **Shared codes.** A short code several repeaters share needs more than one sign before everything with it is blocked, and is marked on the page.
- **Fixed:** a config file could set the rule limit above its 500 ceiling.

## v6.21.1

- **Docker image carries a current pip**, clearing a pip alert in the weekly image scan. The pip version is locked and hash-checked.

## v6.21.0

- **Parts list with every release.** Each release now carries a signed software bill of materials (`.sbom.cdx.json`) listing what it is made of.
- **Dependency check on every change.** A pull request that adds a dependency with a serious known vulnerability now fails.
- **`main` is protected.** Changes land through a pull request with the checks passing.
- **[OpenSSF notes](docs/openssf.md)** on where the project stands against the Best Practices criteria.

## v6.20.0

- **Limits vary by repeater.** Some limits shift a little around your protection level, differently on each repeater and each week, so tricks tuned to the published numbers aren't reliable. The page shows the values in use, and your own settings are never changed. Turn it off under Timing.
- **Shorter wording.** The page, settings and Activity say the same in far fewer words; the map's explanation is now a line or two. The README is a short front page, with the full reference in [docs/advanced.md](docs/advanced.md) and a [glossary](docs/glossary.md).
- **Fixed:** a fresh install could read its private id from the wrong place on first start.

## v6.19.0

- **More repeat tricks caught:** copies sent to a different person each time, and no free copy after a hold for names that keep repeating.
- **New defences:** a per-name burst limit, link campaigns across new names, trust lost by repeat offenders, and a copied known name arriving the way the spam does.
- **Signed names:** once you trust someone's key, their name without their signature is treated as a stranger.
- **Known names take time:** a name must also have been heard for a while before it counts as known. It follows the protection level.
- **Labels stay visible** in Messages, with when you set them.
- **Reliability:** a standing warning while openHop needs its rule-check fix, and a backup of saved state.
- **Fixed:** an unreadable link in dark mode.
- **FloodGuard 1.5.0.**

### FloodGuard 1.5.0

- **What it stopped, broken down** by reason on the FloodGuard page, including damaged copies.
- **Protection from day one:** while learning, it stops floods beyond the loosest limits it could ever learn.

## v6.18.0

- **Repeats with a made-up code on the end are now counted.** Someone sending the same reply over and over, with a different random code on each copy (for example `@[Sam]🤡` then `rynx95jx`), got past every repeat limit because no two copies were identical. SpamGuard now counts copies by what is left once the code is taken out, and holds the later ones. The block only covers that name's messages starting with the same words; anything else they say, and other people's messages, are left alone.
- **The same link again and again is counted, whatever is written round it.** One name posting the same picture link inside slightly reworded messages was never counted as repeating. The link itself is now counted, per name, against your repeat limit.
- **Names already held for repeating are treated more strictly.** A name that has had a repeat hold started against it twice in a day is held one copy sooner, and once it is held for a link, its other links to the same site are held too, so a fresh picture address no longer gets a free first copy. It wears off after a day.
- **New tests** cover all three, using made-up names and links.

## v6.17.1

- **Blocks you add yourself now count as spam stopped.** A manual block on a repeater or a route was counted as "possibly genuine held" instead of spam stopped, so it didn't show in the spam stopped figures. It now counts as stopped everywhere: the tiles, the graphs and the Messages list. (Blocks SpamGuard makes itself that could catch real people still count as held.)
- **The spam map includes spam that got through.** Spam openHop passed on despite a block was in the totals but missing from the map. It now shows where it came in.
- **The tiles now match the graphs.** "24 h" is exactly the 24 columns of the hourly graph and "7 days" is exactly the seven days of the daily graph (before, they covered a slightly wider window, so the numbers could differ by a few). The map and the table of where spam enters use the same windows.
- **The headline agrees with the tiles.** The sentence at the top ("N spam messages stopped in the last 24 hours") used a separate count that could differ from the Spam stopped tile. It now uses the same figure.
- **A new audit test** checks that the tiles, graphs, per-channel split and map data all agree, including manual blocks and the edges of the windows.

## v6.17.0

- **Damaged copies are counted.** Radio errors sometimes change a few bytes of a message in flight, and the changed copy is passed on like any other. SpamGuard now counts the channel packets it hears whose check fails, and the FloodGuard page shows how much of the last day's packets and airtime they made up.
- **FloodGuard no longer reads damaged copies as a flood.** They still count towards how busy the radio is, but up to a quarter of the airtime they are left out of the flood share, so a noisy hour is less likely to make FloodGuard hold back innocent people. Anything beyond a quarter counts as flood traffic as before.
- **Optional: don't pass on damaged Public copies.** A new setting, off by default, stops this repeater passing on Public channel packets whose check fails, in Protect mode. Direct packets, other channels and packets this repeater sends itself are never touched. One risk is listed with the setting: a packet carries only a one-byte channel code, so a private channel that this repeater doesn't know and that shares Public's code would look damaged. It needs the openHop rule-check fix and is skipped without it.
- **A note about the radio's coding rate.** When the radio uses coding rate 4/5, the FloodGuard page says it can spot but not repair a damaged byte, and that 4/8 can repair one. It says to match the other repeaters near you before changing it.
- **The note under a message's buttons** now mentions Let it through only for messages that have that button.
- **FloodGuard 1.4.0.**

## v6.16.0

- **Optional: count and check signed messages.** Some apps now sign channel messages with the sender's own key. A new setting, **Count and check signed messages**, is off by default. When it is on, SpamGuard counts the signed messages it hears, checks each signature against the key the sender advertised, and shows the totals on the **Overview**: how many were signed, from how many signers, and how many were correct, did not match, or could not be checked yet because the signer's advert had not been heard. It also shows how much airtime signatures use. Only counts and short key ids are kept, never names or what anyone said.
- **Trust a key, never punish a signature.** Nothing is ever held back because a message is signed, unsigned, or fails the check. When a person SpamGuard already knows has sent several correctly signed messages with one key, the Overview suggests trusting that key as theirs, with **Trust it** and **Not now**. Once you accept, a message correctly signed by that key, under that name, is never treated as spam, which protects them from someone copying their name. If two keys sign as one name, SpamGuard suggests neither. You can take the trust back at any time.
- **FloodGuard 1.3.1.** FloodGuard already counts signatures in its airtime, because it works from each packet's full length. It now also shows how much of the airtime they use.
- Thanks to the people who shared how the signed format is laid out so it could be tested.

## v6.15.0

- **A flood spread over a few repeaters is spotted too.** The 6.14 suggestion needed one repeater to carry most of a flood. When flooded requests, anonymous requests or group data come in through up to four repeaters that together carry nearly all of them, **Blocks** now suggests holding that kind of packet from each, marked as spread over a few repeaters. Ordinary traffic spread thinly over many repeaters is left alone. Nothing changes for channel messages or direct messages.
- **One repeater counts once.** The short and long forms of a repeater's name are counted together, so using both no longer splits a flood in two.
- **FloodGuard is harder to dilute.** Direct (routed) packets still count towards how busy the radio is, but no longer lower the share of flood traffic that decides whether to step in. And when short bursts keep coming back, FloodGuard steps in sooner the next time.
- **FloodGuard is now version 1.3.0.**
- **Tested against other meshes' traffic shapes.** Anonymised shapes of traffic from many regions were replayed through the test harness. Ordinary traffic raised no suggestions.

## v6.14.0

- **A flood of requests or group data from one repeater is spotted.** Not all spam is channel text. Communities describe floods of remote telemetry requests, anonymous requests and group data that SpamGuard could not see because those packets are encrypted. When one first repeater sends most of the flooded requests, anonymous requests or group data your repeater hears within a short time (or, at a lower count, over a couple of hours for a slow steady flood), and a lot of them, **Blocks** now shows a **Suggested block** with **Hold them** and **Not now** buttons. Accepting holds only that kind of flooded packet through that repeater, for a limited time. Channel messages, direct (routed) messages and everything else through the repeater are untouched. SpamGuard looks only at how many arrive, through which repeater and how they travel, never inside a packet.
- **The protection level sets how quick it is.** Gentle waits for the most packets, Tough for the fewest (starred in the settings).
- **Optional: hold it for you.** A new setting, off by default and not changed by the level, applies the hold itself, with the same time limit as route blocks and at most three at once. They are marked as automatic in **Blocks** and can be removed in one tap. In Monitor mode a hold only watches.

## v6.13.0

- **A quick burst of new names now blocks the route, not the whole repeater.** When the only sign against a repeater is brand-new names, and nearly all of them started on the same first two repeaters, SpamGuard now blocks just that route, with the usual time limit and people it knows still let through. Before, it blocked everything through the first repeater, which also held genuine newcomers using that repeater another way. Made-up names and spam campaigns still block the whole repeater, and so do new names spread over several routes. It is listed in **Blocks** as an automatic route block. A new setting, on by default, turns this back to the old behaviour.

## v6.12.0

- **A route that suddenly carries lots of new names is spotted.** A spammer who keeps changing names but always starts on the same first two repeaters is easy to miss, and a route block only helps once someone notices. When many brand-new names, each posting once or twice, start on the same first two repeaters within a short time, **Blocks** now shows a **Suggested block** with a **Block it** button and a **Not now** button. SpamGuard looks only at names, routes and timing, never at what a message says. People SpamGuard knows are never counted and still get through, and nothing is blocked until you press the button.
- **The protection level sets how quick it is.** Gentle waits for the most new names and blocks for the shortest time, Tough waits for the fewest and blocks for the longest. Both are listed under the level's starred settings.
- **Optional: block it for you.** A new setting, off by default and not changed by the level, lets SpamGuard apply the route block itself, for the time above and with at most three at once. They are marked as automatic in **Blocks** and can be removed in one tap. A route whose first repeater you have already blocked or allowed is left alone.
- Thanks again to Caboosey on the openHop Discord server, whose question started this.

## v6.11.0

- **Block a route.** For spam that always starts on the same first repeaters, you can now block just that route, for example `27>B1`, instead of everything through the first repeater. People SpamGuard knows still get through, and other routes through the same repeater are untouched. Type it in **Blocks**, or press **Block route** on a spam message in **Messages**. A route block can be limited to one channel and has the usual time limit. Until openHop can check the order of a route, your repeater holds any message that passes through all of the repeaters you give; SpamGuard's own records check the order exactly. Thanks to Caboosey on the openHop Discord server for the suggestion.

## v6.10.0
### SpamGuard 6.10.0
- **Messages is now one quarantine list.** Every channel message SpamGuard read is in one place, like a mail quarantine, with what SpamGuard did and why in plain words: Stopped, Held (possibly genuine), Spam let through, or Passed on. Filter buttons show how many of each, copies of one message are grouped (with how many names sent them), and there is a search box and a choice of the last 24 hours or 7 days. Choose a message to see why, how many copies there were, which way it came in and what SpamGuard knows about the sender, and to let it through, stop copies like it, or label it. Tick several to act on them together. It reads the evidence log when that is on; otherwise it shows the last few hours. The old live feed is still there underneath.
- **The Overview's numbers are links.** Spam stopped, Likely spam let through, Spam share and Possibly genuine held each open the message list already filtered to those messages.
- **A repeat spammer is shown as one sender on the map.** Someone whose repeated messages are being held, under one name or several, is drawn as a single purple area placed from the repeaters that hear them first, with lines to each of those repeaters, rather than as several unrelated dots. Every message they send counts towards where they are, not only the copies held, so a spammer whose messages mostly get through still shows up. Nothing is blocked because of it.
- **Size the map by senders as well as messages,** so one busy spammer doesn't outweigh many one-off ones. Senders are counted by a short code, never by name.
- **A map key that is always shown,** for sure placements, best guesses, blocked repeaters, repeat spammers and your own repeater, plus how many couldn't be placed.
- **Show these messages** from any point on the map, or from the table of spam sources, opens the message list filtered to the spam that entered there, or to everything from that sender.
- **Copies of a message one name kept repeating that went out before the limit** now count as spam let through in the message list, instead of passing as normal.

## v6.9.1
### SpamGuard 6.9.1
- **Updates no longer leave a small Pi without SpamGuard when a library has just had a new release.** When one of SpamGuard's libraries puts out a new version, it often comes as source code first, with ready-made builds for Raspberry Pis following a day or so later. openHop would then compile it while installing, which on a Pi 3 can take longer than openHop waits, so the install stopped partway and nothing was running. SpamGuard's check before updating now asks for exactly what openHop's install would fetch, and if anything would have to be compiled it stops the update before anything is changed, says which library, and suggests trying again tomorrow (or Update anyway).

## v6.9.0
### SpamGuard 6.9.0
Improvements to the protection level from user testing, from first-time users to experts.
- **No more dead end on a new install.** "What this level would have done" now has a Turn on the evidence log button right there, instead of pointing to a Settings page that only shows in Advanced. "See it in Settings" next to your own values switches Advanced on and takes you to that setting.
- **An honest suggestion.** Until you have marked at least five held messages as spam or fine, the pin on the slider says "Early guess", is worked out from repeats alone and never goes past Firm.
- **Your marks show straight away.** Spam and Fine stay pressed on the messages worth a look, and the count of messages you have marked goes up at once, not after the next daily run.
- **What this level does now says what really applies,** including values you set yourself, marked as yours. "Use the suggested level" asks about your own values, as moving the slider does.
- **The slider comes first on a phone,** straight after the spam numbers and before Mode.
- **For experts:** the Settings page shows the protection level as a number you can type, there is a switch to turn the daily replay off (Settings, Evidence log), and durations read naturally, such as "about a day and a half".
- **Private channels are left out of the replay, and the page says how many,** since their keys never leave SpamGuard. Only the Public channel and hashtag channels are replayed.
- **Show the numbers** under the chart of what each level would have held, like every other chart.
- **One word for it.** The protection level panel now says "held" throughout.

## v6.8.0
### SpamGuard 6.8.0
- **A protection level slider instead of Relaxed, Balanced and Strict.** The Overview has a slider from Gentle to Tough that warms from teal to red as it gets tougher, and every point in between works. 0, 50 and 100 are exactly the old Relaxed, Balanced and Strict, so nothing changes until you move it. Under the slider it says in plain words what that level does: how many copies are let through, for how long further copies are held, and how long automatic blocks last.
- **See what each level would have held on your own traffic.** Once a day, at the lowest priority so the radio always comes first, SpamGuard replays the last two days of the evidence log at eleven points along the scale. Open "What this level would have done" to see how many messages that level would have held, how many were one name repeating itself, and how many are worth a look, with a small chart across the whole scale. Messages worth a look have Spam and Fine buttons; the more you mark, the better the Suggested point on the slider. Nothing is changed by the replay itself. It needs the evidence log turned on.
- **Tougher also means for longer.** The level now also sets how long a quick-repeat block lasts (30 minutes, 1 hour or 2 hours across the scale), how far back the all-day repeat count looks (12, 24 or 36 hours) and how long automatic blocks last (3, 6 or 12 hours). Balanced is the same as before.
- **Values you set yourself are kept.** If you have changed one of the values the level sets, the slider says so, and moving it asks whether to use the level's values or keep yours.
- **Plainer words throughout.** Settings and help no longer talk about hashes, de-duplication, unscoped packets or detection windows; for example "Duplicate suppression" is now "Copies and repeats".
- **Older choices still work.** A config file, Docker setting or saved profile with relaxed, balanced or strict is read as 0, 50 or 100. The new config setting is `level` (`SPAMGUARD_LEVEL` for Docker).
- **The replay tool is about nine times quicker,** and can replay protection levels: `replay.py LOG --levels 0,50,80,100`.

## v6.7.0 (FloodGuard 1.2.5)
### FloodGuard 1.2.5
- **Where floods come into the mesh.** The FloodGuard page now lists the first repeaters on the routes of the flood packets it stopped, so you know which repeater owner to talk to.
### SpamGuard 6.7.0
- **Most held, last 7 days.** A new table on the Blocks page lists the names with the most copies held back, how many messages a day they send, and how many were held today. When a name took over another name's repeat count, the two are shown together, so one sender behind several names reads as one. Only counts are shown, never what anyone said.
- **Name changes are shown.** When a name carries on another name's repeat count, Activity and the block both say which name it carried on from.
- **Airtime, last 7 days.** A new chart on the Overview shows the minutes a day the radio spent on traffic, next to the airtime saved by stopping spam and by FloodGuard.
- **One-tap labels.** Each recent message has Spam and Fine buttons that only record your opinion: nothing is blocked or trusted. Labels go in the evidence log, so a replay can show how often SpamGuard got it right.
- **Easier on a phone.** The Overview now opens with the spam numbers. Mode and Sensitivity follow, without their explanations, then the graphs, with less text throughout.
- **"Most channel messages are on channels SpamGuard can't read" can be dismissed.** It stays hidden on that device for 30 days.
- **How busy the radio was, as a line.** The Overview shows the busiest five minutes of each hour as a line next to the other graphs, with FloodGuard's step-in level dashed. The FloodGuard page uses the same line, and hours with no measurement show as a gap.
- **All examples are made up.** The examples in the code comments, tests and documentation are now all invented, with no real names, messages or places.

## v6.6.2
### SpamGuard 6.6.2
- **Changing name no longer restarts the all-day repeat count.** When a new name takes over sending the same long message after another name has stopped, it carries on that name's count, so its copies are held straight away. Two people posting the same thing at the same sort of time are still counted separately, and a tiny change to the text no longer counts as a new message.
- **"Spam let through" no longer counts regulars.** A name SpamGuard knows from genuine messages was counted as spam let through if its name happened to look made-up, so a regular's test messages could make the stop rate look much worse than it was. Known names are no longer counted, and the tile is now called "Likely spam let through".

## v6.6.1
### SpamGuard 6.6.1
- **See what each rule says.** The "N rules in openHop" line at the foot of the page is now a button. It opens a list of SpamGuard's rules in the order openHop checks them, each in plain English (for example "Blocks a packet that is a channel message, contains the text ..."), with a Copy as text button. Channel keys are never shown.
- **Sensitivity now sets the repeat limits too.** Relaxed, Balanced and Strict now also set how many copies of a message are allowed before the repeat guard acts (4, 3 or 2), the same limit for the all-day repeat guard, and how long its hold lasts (2, 3 or 6 hours). Balanced behaves exactly as before.

## v6.6.0
### SpamGuard 6.6.0
- **Slow repeating is now caught.** The repeat guard only notices copies sent within minutes of each other, so a name posting the same long message once an hour, all evening, slipped past it. SpamGuard now also counts how many times one name sends the same long message in a day. After three, further copies are held for three hours, and while they keep going one copy gets through each time the hold ends. The first copies and anything new from that name still go out, and it only ever counts repeats, never what a message says. Copies of one send that arrive by several routes count once. It is on by default, and the limit, the time window and the hold are in Advanced under Duplicate suppression. Ordinary repeats, such as re-posting a notice a few times a day, are left alone.

## v6.5.6 (FloodGuard 1.2.4)
### FloodGuard 1.2.4
- **A flood no longer teaches FloodGuard that flooding is normal.** On a busy site FloodGuard raises its busy limit to fit the traffic, but it counted the hours it had itself flagged as floods, so a long flood could push the limit up and make the next one harder to spot. Flagged hours are now left out, and if most of the hours it heard were floods it learns nothing from them. The busy limit also stops at 30%, however busy the site is.
### SpamGuard 6.5.6
- **No more false "bad" health when openHop does not run as a service on this computer.** systemd reports "inactive" for a service it has never heard of, so a plugin install with openHop in Docker or elsewhere could show the openHop service as stopped. SpamGuard now believes systemd only when the openHop service is really installed here. Found by the new automatic checks on GitHub.

## v6.5.5 (FloodGuard 1.2.3)
### FloodGuard 1.2.3
- **FloodGuard no longer holds back genuine long-route traffic on a busy mesh.** On a busy mesh many genuine messages arrive over long routes, so FloodGuard's made-up start of 16 hops, tightened to a floor of 8, held back messages from senders SpamGuard didn't know yet. The cause was the same trap as the busy limit: it learnt how far flood packets normally come only from quiet hours, and a busy radio never has any. Now:
  1. Hop counts are also kept for every hour (two days, small), and when there are too few quiet hours the normal route length, and the always-on unscoped and advert hop limits, are learnt from those instead.
  2. FloodGuard holds nothing back until it knows how far flood packets normally come (about 200 in a day), unless you set the lowest hop limit yourself. Until then it counts and says so. The made-up default no longer decides anything.
  3. The Activity note when learning ends called every limit "(yours)", even recommended ones. It now says yours, recommended, or nothing for learnt values.
### SpamGuard 6.5.5
- **The plugin no longer compiles PyYAML on a Raspberry Pi.** The real cause of the update that left SpamGuard uninstalled: the plugin asked for `pyyaml`, but the ready-made Raspberry Pi build is published as `PyYAML`, and pip 23.0 (Raspberry Pi OS Bookworm) throws it away over the capital letters and compiles it from source instead. On a Pi 3 that can outlast openHop's wait. The plugin now asks for `PyYAML`, so the ready-made build is used and the install takes seconds. Checked with the same pip version against a copy of the mirror's naming.
- **An update that can't install stops before it removes anything.** Before openHop replaces the running version, SpamGuard checks that the new version's libraries are available as ready-made builds on this machine. Only a clear "none exist" stops it (no network, no pip or any other doubt lets the update go ahead), and the Updates box then explains, with an **Update anyway** button. The README says how to get SpamGuard back from the Plugins page if an install is ever cut short. It can be turned off with `plugin_preflight: false` in the config.
- **Fewer writes to the SD card.** SpamGuard refreshes its "I'm in charge of this repeater" marker in openHop every 10 minutes instead of every 5. That marker is rewritten into openHop's policy file each time, which was the most regular write SpamGuard made. The marker still has five minutes of slack before another copy would treat it as stale.
- `tests/testpreflight.py` (new) covers the check and the update flow; `testplugin.py`, `testmigrate.py` and `testupdprog.py` cover the PyYAML spelling, the ten-minute refresh and the new button.

## v6.5.4 (FloodGuard 1.2.2, unchanged)
### SpamGuard 6.5.4
- **Shorter FloodGuard notices.** The two FloodGuard boxes took most of a phone screen; each is now two or three lines. The longer advice for a flood that has run for a day sits under the box instead of inside it.
- **Interference now shows on the Overview.** When the radio channel's noise stays well above this site's normal, a short notice says by how much and how far the repeater now hears, with a link to the FloodGuard page. Before, it was only on the FloodGuard and Health pages and as a small badge in the menu.

## v6.5.3 (FloodGuard 1.2.2)
### FloodGuard 1.2.2
- **A repeater in a busy place can now learn its own busy limit.** FloodGuard used to set its busy limit only from hours when the radio was *below* the starting limit (15%), and needed two days of them. On a repeater that normally sits above 15% there were none, so it stayed on the starting limit and was "containing a flood" for days at a time. It now falls back to every hour and takes twice the middle one (a flood of a few hours can't move a middle value), still inside its 10 to 40% range, and says so in Activity. Repeaters with quiet hours learn exactly as before. Then, as always, it moves a little each day.
### SpamGuard 6.5.3
- **FloodGuard is shown calmly once it has been on for an hour.** A flood that has just started is still amber. After an hour it becomes a quiet notice ("holding back long-distance flood packets") on the Overview and the FloodGuard page, with the radio's busy level against its limit. After a day the page adds that this usually means the site is simply busy, and points to the busy limit under Settings. The Details link in these notices is also darker, so it meets the contrast guidelines in the light theme.
- `tests/testfgcalm.py` checks the wording, colours and accessibility; `tests/testfloodguard.py` covers the busy-repeater learning.

## v6.5.2 (FloodGuard 1.2.1, unchanged)
### SpamGuard 6.5.2
- **The Update box shows how far the update has got.** While an update installs, the banner and the Updates box show a percentage bar and the last two lines the installer printed, so a slow Pi can be told apart from a stuck one. As an openHop plugin, the lines come from openHop's own install feed; on a normal install, from the updater's install log. The percentage is a guide, not a measurement: the download counts truly, but the installer doesn't say how many steps it has, so that part moves along with its output and never goes backwards. A failed update shows the reason, with no bar.
- The page is checked for accessibility (the bar is announced as a progress bar), and text from the installer is only ever shown as text. `tests/testupdprog.py`, `tests/testupdsh.py` (runs `update.sh` for real against a made-up release) and an extended `tests/testpluginops.py` cover it.

## v6.5.1 (FloodGuard 1.2.1, unchanged)
### SpamGuard 6.5.1
- **Fewer false alarms from capital-letter names.** A sender name written in capital letters only, with no digits, such as a node or club abbreviation, was being scored as made-up, so ordinary conversation from that name showed up as spam let through on the charts. Such names now count a little, not as made-up. Names with digits or mixed case, and any pattern you add yourself, are scored as before. `tests/testnames.py` covers it.
- **Clearer chart legend.** The orange bars now read "Looked like spam but not blocked (no block in place yet, or Monitor mode)", which is what they count.
- The release notes of v6.0, v6.1, v6.3, v6.4, v6.4.1, v6.4.2, v6.4.3 and v6.5.0 on GitHub were one-line stubs because the notes were looked up by an exact heading. They now show these full notes, and a stale duplicate v6.2 section was removed.

## v6.5.0 (FloodGuard 1.2.1, unchanged)
### SpamGuard 6.5.0
- **Route blocks on a mesh that mixes hop sizes.** Each sender picks its own hop size, so a mesh can carry 1-byte and 2-byte hops at once (roughly half of UK repeaters now send 2-byte hops). Route blocks used to be written only at the size of the newest packet, so they missed traffic at the other size and were rewritten whenever the size flipped. They are now written at every size seen in the last day.
- **Shared-ID check.** A 1-byte hop can belong to more than one repeater. SpamGuard now remembers the repeaters it hears in adverts, and a block learnt from a 2-byte hop is only shortened to 1 byte when no other repeater heard here shares that byte. Otherwise the short form is left out, so the block can't stop that other repeater's traffic, and it still applies to the 2-byte hops it was learnt from. A 1-byte block on a byte that more than one known repeater uses is kept, as it is the only form there is, and Health says so. This only ever makes blocks match fewer repeaters, never more. Works offline: it only uses adverts this repeater hears.
- Health explains blocks left out for either reason. Rules are rebuilt when the hop sizes in use or the known repeaters change, and openHop's policy is only written when the rules differ.
- `tests/testsharedid.py` checks all of this with openHop's own policy engine.
- **Confidence on the spam map.** Each pin now says whether any other repeater heard here uses the same route code, and how many of those have no location. A pin with a shared code gets a dotted outer ring, and its popup says the spam may have come through one of the others instead. A pin with a unique code says so. Screen readers hear the same. Like the rest of the map, this only uses repeaters this one has heard. `tests/testmappins.py` checks it in a browser.

## v6.4.3 (FloodGuard 1.2.1, unchanged)
### SpamGuard 6.4.3
- **Power warning.** Health now reads the Pi's power status with `vcgencmd get_throttled`. If the supply is dropping below its safe voltage right now, Health says so. If it has dipped since boot, Health says that instead. Low power is a common cause of a radio that drops out, which looks like missed sends. On a machine without `vcgencmd` nothing is shown.
- **Intermittent transmit failures.** The radio warning only fired when every recent send failed. Health now also warns when a real share of transmits failed in the last 15 minutes, even if some got out, for example 3 failed out of 10. A few failures among many sends are not reported.
- `tests/testradio.py` covers both warnings and the power readings.
- **Wardriving on a shared channel code.** On a wardriving channel that shares its one-byte code with another channel, SpamGuard now holds back pings in both forms: `@[MapperBot]...` and `MM:...`. Before, the `MM:` form got through on those channels. `tests/testwardrive.py` covers both.
- **Wardriving is one switch.** The wardriving channel is fixed to #wardriving, the one MeshMapper uses, so the channel list setting is gone. A channel listed in an older version is no longer covered.

## v6.4.2 (FloodGuard 1.2.1, unchanged)
### SpamGuard 6.4.2
- **Route blocks follow openHop's hop size.** openHop can send each hop as 1, 2 or 3 bytes (its `path.hash.mode`). Route blocks used to be matched against the size they were learnt at, so changing the mode quietly stopped them. They are now written at the size openHop sends now: a 2-byte hop learnt earlier counts as its 1-byte form when 1-byte hops are in use. A 1-byte block can't match 2-byte hops, so it stays off until that route is seen again, and Health says so. Allow exceptions for known origins follow the same rule.
- **Settings wording.** The "Your own openHop rules first" setting now says exactly which blocks sit after your own rules (route blocks, links, lockdown and blocks set to let known people through). Those are written after your rules so that a known person's exemption can't skip your own drop rules; that is unchanged.
- **Hop limits.** FloodGuard's hop-limit help now says openHop's own Max flood hops setting also applies, and that the lower limit is the one that counts.
- Limit: if one mesh mixes hop sizes at once, only the most recent size is written. `tests/testhashsize.py` checks the rules with openHop's own policy engine.

## v6.4.1 (FloodGuard 1.2.1)
### SpamGuard 6.4.1
- **Standing rules always stay in openHop, inside the rule limit.** The wardriving rule was already never dropped, but it was added on top of the limit ("Most rules at once"), so a heavy spam wave could take SpamGuard one or two rules over it. It now counts towards the limit, and the blocks share what's left.
- **Health says when the radio stops transmitting.** If openHop's sends keep failing (three or more in 15 minutes with none getting out), Health shows a problem: messages from your own companion aren't leaving the repeater and nothing is being repeated. The usual cause is a USB radio board dropping off the Pi, often from a weak power supply. It clears as soon as a send gets out again. `tests/testradio.py` covers it.
### FloodGuard 1.2.1
- FloodGuard's rules (the flood limit and the hop limits) and the known-people rule they rely on can no longer be pushed out by a heavy wave of other blocks, such as a spammer changing repeater identity many times. The newest other blocks are left out instead, as before.
- `tests/testrulecap.py` checks the limit with a wave of 50 blocks.

## v6.4 (FloodGuard 1.2)
### FloodGuard 1.2: interference on the channel
- **Interference watch.** openHop measures the noise on the radio channel every 30 seconds; FloodGuard now reads those measurements (and the last week of them at start), learns what's normal for this site over about six hours, and reports when the noise stays 10 dB or more above normal for five minutes. That's what a nearby transmitter that never stops looks like (faulty or non-compliant equipment with an always-on carrier), or jamming.
- **Says what it means.** The FloodGuard page, Health and Activity say how far above normal the noise is and roughly how much of its normal hearing range the repeater still has (each 6 dB roughly halves it). The menu shows "Noise" next to FloodGuard while it lasts.
- **Records the evidence.** Each episode is kept with its start, length, peak level and how many packets were still heard, and **Copy the record** gives a plain summary with times in UTC and the frequency, to send to whoever looks after the equipment or to a radio regulator.
- Short bursts (someone transmitting nearby for a minute or two), small drifts of a few dB, and floods (which raise the measured noise with traffic the radio can still decode) aren't reported. Hours with interference don't change what counts as normal.
- On by default; the level is in FloodGuard's settings (Advanced). `tests/testinterference.py` covers it with a simulated always-on carrier.

- **While FloodGuard is learning, a flood is shown as counted, not contained.** The FloodGuard page, the Overview, the Blocks page, the menu and Activity used to say "containing a flood" during the learning days even though nothing was held back; they now say it is only counting, and why.
- **Start again from scratch now resets FloodGuard too:** it forgets what it learnt and learns this repeater's traffic again for three days. Recorded interference is kept.
- Kinder to SD cards: FloodGuard's record of normal routes is folded into one entry per day after the first day (about a fifth of the size, same learnt values), hourly airtime totals are kept in whole milliseconds, and a flood limit tightening a step no longer forces an immediate save (starting and lifting still do).

### SpamGuard 6.4
- The Help page showed the wardriving section twice; now once.
- **Settings reset** explains that FloodGuard's settings are reset too, and that what FloodGuard has learnt is kept (Reset and learn again on the FloodGuard page relearns).
- Kinder to SD cards: the state file is written compactly, about a sixth smaller, so each save writes less.

## v6.3 (FloodGuard 1.1, unchanged)
### SpamGuard 6.3
- **Replay guard: old messages sent again.** Some devices pick up channel messages and send them out again later, with their own clock (sometimes wrong by months or years) and sometimes with the sender's name cut short, so one message arrives many times over. When a message turns up again that was first heard at least half a minute earlier, under the same name with a badly wrong clock or under a cut-short copy of the name, further copies of it from that name are held back for six hours. The original always went out first, the same text from anyone else is untouched, and anything new from that name still goes out.
- A person re-sending their own message isn't caught (their device gives it a new, correct time and their full name), nor are the mesh's own echoes seconds apart, nor short replies like "ok thanks".
- Replayed copies don't count towards SpamGuard getting to know a name, so a replaying device can't make names "known".
- On by default; Advanced, Settings, Duplicate suppression turns it off. Its blocks show on the Blocks page marked *replay*, and in openHop as *(replayed)*.
- `tests/testreplay.py` covers it.

## v6.2 (FloodGuard 1.1, unchanged)
### SpamGuard 6.2
- **Don't repeat wardriving pings** (Channels page, off by default). Wardriving apps such as MeshMapper send a ping with the phone's GPS position on `#wardriving` and log every repeater that echoes it, which maps precisely where each repeater can be heard. When on, this repeater still hears the pings but doesn't pass them on, so it isn't logged. Other channels, direct messages, adverts and path searches are untouched, and pings from this repeater's own companions still go out. The Channels page shows how many pings were heard and not repeated. More wardriving channels can be added by name or key (Advanced, Settings, Privacy).
- If another channel openHop reads happens to share the wardriving channel's one-byte code, only messages that look like MeshMapper pings are held back on it, so chat there is never caught.
- It's a privacy choice, so it's kept through Start again from scratch and is never part of a settings profile.
- The trade-off is that the repeater drops off community coverage maps. It doesn't hide the repeater from direction-finding (fox hunting), its own adverts or route logs; the Help page explains.
- **FloodGuard has its own version number,** shown next to its name in the menu, at the bottom of every page and on the FloodGuard page. Bug reports ask for both.
- Fixed: saving a list setting (such as extra name patterns) could fail while writing its Activity note.
- `tests/testwardrive.py` checks it against openHop's rule engine.

## v6.1 (FloodGuard 1.1)
### FloodGuard 1.1: learns your mesh
- **On by default, learning first.** FloodGuard is now on for every repeater, but it spends its first three days learning: how busy this repeater's radio normally gets, and how far flood packets and adverts normally travel. Meanwhile it only counts what it would stop, even in Protect, and the FloodGuard page shows "Learning, day 1 of 3". Activity says when it starts and when it begins acting. **Start protecting now** skips the wait.
- **Sets its own limits, and keeps them in step.** After learning it sets the level it steps in at (about twice a normal busy hour, and above the busiest genuine five minutes), the hop limit for unscoped flood packets (about twice the longest normal routes, 16 to 32 hops) and the hop limit for adverts (just past the furthest normal adverts, 6 to 16 hops). It checks them once a day against the last week of calm traffic and moves them a little at a time. Hours with a flood in them are never learnt from.
- **Your values win.** A setting you change yourself is never touched again; **Back to automatic** hands it back. **Reset and learn again** puts every FloodGuard setting back to its own values and learns from scratch for three days, protecting with the recommended values meanwhile.
- **Off switch on the FloodGuard page only.** The menu keeps the purple FloodGuard shield, now with a Learning, On, Flood or Off label. Its settings show in Advanced; normal mode shows what it learnt.
- Until it has learnt, the hop limits start at 32 for unscoped flood packets and 8 for adverts (MeshCore's own default). They apply while FloodGuard is on.
- **Soak test** (`tests/soakfloodguard.py`, part of the test suite): days of simulated traffic, minute by minute, through FloodGuard and openHop's rule engine: a quiet rural mesh, a busy town mesh with an evening net, padded floods, short-route floods, on-off floods, a flood during the learning days, a long-distance mesh, a small flood on a busy mesh and an advert storm. No direct messages are ever held, genuine traffic held stays well under 1%, and padded floods are cut by 96 to 100%. Floods that start only a hop or two away are the one kind hop limits can't tell apart, and the test shows that too.
- **Upgrading from 6.0:** FloodGuard values set by hand in 6.0 are cleared once, so every repeater starts learning from FloodGuard's own values (Activity says so). Whether FloodGuard is on or off is kept: anyone who turned it on learns for three days, anyone who turned it off keeps it off. Values set after upgrading are kept as usual.

## v6.0: SpamGuard with FloodGuard (FloodGuard 1.0)
### FloodGuard 1.0: floods of any kind, contained by airtime
Some floods aren't channel messages: encrypted packets with a new identity on almost every one, resent with long, padded routes, until a message arrives dozens of times and people give up on the channel. Nothing in them can be blocked by name or text, and their routes can be faked. What a sender can't fake is how busy your repeater's radio is, so FloodGuard measures that from every packet openHop hears and sends.
- **Steps in only during a real flood.** When the radio is busier than the level you set (15% over five minutes by default) for a minute, and most of that is flood traffic, flood packets that have already come further than this mesh's normal routes are not passed on. It learns how far flood packets normally travel from quiet hours.
- **Tightens while it lasts, lifts by itself.** Two hops tighter every two minutes while the radio stays busy, never below a floor you set (8 hops by default), and removed once the radio has been quiet for ten minutes. Each step is noted in Activity.
- **The mesh keeps working.** Direct (routed) messages, replies and acknowledgements are never touched, and channel messages from people SpamGuard knows always get through. FloodGuard never looks at who sent a packet or what it says. Each repeater protects its own airtime, so a flood is held to the area it is swamping.
- **Its own switch and page.** FloodGuard sits under the SpamGuard name in the menu, with its own purple shield and an on/off switch, and has its own page (in normal mode too): what it's doing now, flood packets per hour, how busy the radio was each hour against the level it steps in at, and its settings. While it's containing a flood the Overview says so, the menu shows "Flood", and its limit is listed on the Blocks page with the other blocks.
- **Same graphs, same data.** The Overview graphs can show the flood packets FloodGuard stopped next to the spam, in their own colour: a switch picks Spam (the default), Spam and floods, or Floods.
- **Hop limits like MeshCore's.** Settings has fixed hop limits for unscoped flood packets and for adverts, the same as MeshCore's `flood.max.unscoped` and `flood.max.advert` (openhop_repeater#426). They work with or without flood containment.
- Off until you turn it on, and never switched on by applying a settings profile. In Monitor it only counts what it would have stopped. `tests/testfloodguard.py` checks it against openHop's own rule engine.

### SpamGuard 6.0
- Quieter buttons (such as Keep until I remove it, and the lockdown times) now have a visible edge, so they read as buttons on touch screens too.
- Based on the flood-control proposal from the Dutch MeshCore community (MeshCore #3278). Thank you.

## v5.37
- The Overview's number tiles line up in even rows (three across in normal mode, four in Advanced, two on a phone), and "24 h" no longer splits across lines in the small print either.
- README: requirements (hardware, software, space, memory and CPU, limits) moved into Advanced next to the tested systems, the storage details merged into it, Health lists the warnings it gives, and outdated lines about known people and lockdown corrected. New screenshots, and GitHub issue forms for bug reports and ideas.

## v5.36
Found with a new red-team simulation (`tests/redteam.py`): six hours of ordinary chat, then three hours of fourteen overlapping kinds of spam attack, every message judged by openHop's real rule engine. Before these fixes it stopped 60% of the spam and wrongly held a third of regulars' messages; now it stops about 96% and wrongly holds under 1.5%, across several runs.
- **No more lock-outs on a busy mesh.** Several regulars saying the same everyday thing ("good evening mesh") could look like a campaign to a freshly installed SpamGuard, and that could snowball into a block on a whole route next to your repeater, after which nobody could become known. Now everyday phrases from people who have been chatting for a while don't count as spam, a route that regulars depend on is never blocked for "changing identity", and SpamGuard keeps getting to know regulars even if one of its blocks wrongly catches them.
- **Campaign blocks correct themselves.** A text block that keeps catching several people SpamGuard knows, heard from where they usually are, is stopped and noted in Activity, because that is ordinary chat. Someone copying a regular's name from somewhere else doesn't count.
- **Short automatic lockdown during a big flood.** When lots of made-up names pour in through many different repeaters at once, faster than single-repeater blocks can follow, only people SpamGuard knows get through for 15 minutes, then it stops by itself and says so in Activity. Newcomers are held for those 15 minutes too, so it can be turned off under Advanced, Blocking by source repeater.
- The simulation now runs with the other tests and fails if less than 90% of the spam is stopped or more than 3% of regulars' messages are held.

## v5.35
- **See and edit who SpamGuard knows.** Exceptions (Advanced) now lists the known people: everyone SpamGuard has learnt from genuine messages, most recently heard first, with how many genuine messages they've sent and when they were last heard, plus names still being learnt. A search box finds a name among hundreds. **Trust** keeps a name for good, and **Forget** makes someone count as new again and takes them off the list openHop lets through. The list shows names only, never messages. Suggested by a tester in the Dutch MeshCore community.
- **Catches a newer kind of flood.** Floods now use real-looking first names with a random tag added and very short unreadable messages, and SpamGuard now recognises both, so these floods are spotted from the first few messages. Ordinary names and short genuine messages ("ok", "73", emoji) are unaffected. Thanks to the operator who shared a screenshot of one.
- `tests/testknownlist.py` and `tests/testnamedflood.py` cover these.

## v5.34
- **Settings profiles.** Settings (Advanced) has a new Profiles card. A profile is a saved set of detection settings: the sensitivity and every value you changed. **Save current settings as a profile** stores what's in force now, and **Apply** puts a profile back, first listing every value it will change. The card shows which profile is in use and when settings have changed since.
- **Share with other operators.** **Export** downloads a profile as a small file, and **Import a profile file** adds one to your list without applying it. A profile never holds channels, keys, exceptions, the mode, the evidence log or update settings, and a file that tries to is refused.
- `tests/testprofiles.py` covers profiles.
- The idea came from a sister project that reworked SpamGuard's ideas for another app.

## v5.33
- **Removing a duplicate block no longer switches duplicate checking off for that message.** Before, removing one by hand (or pressing Clear automatic blocks) held that text off for 24 hours, so later copies weren't caught at all. Now the copies seen so far are simply forgiven: the next copy counts as a first copy again, and copies after it are held back as usual. Campaign and repeater blocks you remove are still held off for 24 hours.
- **Low duplicate lengths now work.** With "Only for messages at least this long" and "Characters matched by a duplicate rule" set below the old minimum, short messages still got no duplicate rule. A duplicate rule now goes by those two settings only, and when the words in the middle of a message come out too short it takes the characters as they come.
- **Messages with no name in front.** openHop calls their sender "Unknown"; SpamGuard's rules about such a sender now say the same, so they match, and "Unknown" is never treated as a known person.
- **New licence: GNU AGPL-3.0.** SpamGuard stays free and open source, but anyone who shares a copy or a changed version, or runs a changed version for others over a network, must publish their source under the same licence and keep the copyright notice. Versions up to 5.32 remain under MIT.
- Ideas for the first two fixes came from testers in the Dutch MeshCore community, and from a sister project that reworked SpamGuard's ideas for another app. Thank you.
- `tests/testforgive.py` covers these.

## v5.32
**Spam, not opinions.** SpamGuard stops how spam is sent (floods of made-up names, the same message under many names, one name repeating itself), never what people say, and it can no longer be set up to do otherwise.
- A text you block by hand never stops people SpamGuard knows: in openHop it sits after the rule that lets them through. It only stops names SpamGuard doesn't know yet, such as bots and throwaway names.
- A text block needs at least 12 characters of a message, so a single word or someone's name can't be blocked.
- Blocks that also stop people SpamGuard knows (on message text, or on anything passing through a repeater) last at most a week and can't be kept for ever. Other repeater blocks can still be kept until you remove them.
- A known person's message can't be marked as spam. If a real person copies or repeats something, only the extra copies are held back for a while; their first message always goes out.
- The help page explains this under "Spam, not opinions", and `tests/testfreespeech.py` checks it against openHop's rule engine.

**Easier to find your way around.**
- **Channels** has its own page in the menu, in normal mode too, with the channels SpamGuard reads and the ones openHop knows that it doesn't yet. The Overview points there when only Public is being read.
- **Lockdown** moves to the bottom of the Blocks page as an emergency option; the Blocks badge says when it is on.
- **Settings** are grouped in sections you open one at a time, with a search box, and each section says how many of its settings you changed.
- Advanced Blocks folds the short-lived duplicate blocks into one line you can open, so the real blocks stay in view. openHop rule numbers show in Advanced only.
- "Keep" is now **Keep until I remove it**.
- The Overview shows six number tiles in normal mode (Known people moves to Advanced), and labels no longer split "24 h" across lines.
- **Not spam** and **This is spam** on messages are proper buttons, and "Clear this list" only shows when there's something to clear.

## v5.31
Two more suggestions from the testers in the Dutch MeshCore community.
- **Your own rules first, if you prefer.** A new setting, "Put SpamGuard's rules after your own openHop rules" (Advanced, Timing), keeps your own rules at the top of openHop's policy list and SpamGuard's below them. It is off by default, because a broad 'allow' rule of yours would then also let spam through before SpamGuard's blocks are reached. Your own rules are never changed either way.
- **Copy rule summary.** Blocked right now (Advanced) has a **Copy rule summary** button: SpamGuard's rules in openHop, in order, with their openHop rule numbers, what each does and its name, ready to paste into a message or notes.

## v5.30
More from the testers in the Dutch MeshCore community, thank you again.
- **Pick channels from openHop's own list.** Channels already named in openHop's policy settings now appear under Channels SpamGuard can read as "not read yet", each with an **Add** button, and **Add all shown** adds several at once. Their keys come from openHop, so there's nothing to look up or type, and the keys never reach the page. The channels SpamGuard reads are listed separately above. With lots of channels, the search covers both lists and **Show all** lists everything.
- **Which block dropped that packet?** openHop's packet list marks a policy drop with the rule's number ("Policy blocked packet (rule N)"), not its name. Each block on SpamGuard's page now shows its openHop rule number, so you can match them up. A correction to the v5.29 notes: the readable rule names show in openHop's policy settings and its log, but not yet in the packet list. We've asked openHop to add the rule name to the drop reason, so it would show in the packet feed and the packet history too (openhop-dev/openhop_repeater#528).
- The help page explains both.
- `tests/testohchannels.py` covers the channel offer and the rule numbers.

## v5.29
Most of this release comes from detailed testing and feedback in the Dutch MeshCore community. A big thank you to everyone there who tested, reported and suggested.
- **A spam wave can no longer flood openHop with rules.** The "Most rules at once" limit now covers every rule SpamGuard writes, including repeater blocks and the rules that let known people through, and it can't be set above 500. Too many rules can overload openHop, and a big wave of identical spam across several channels can bring openHop's database to a standstill. Repeater blocks get first claim on the space, and short-lived duplicate rules make way first.
- **"Clear automatic blocks" now sticks.** Cleared blocks used to come straight back a minute later, rebuilt from the same spam SpamGuard had already seen, so it looked as if the button did nothing. They now stay away for 24 hours (a duplicate block for as long as it had left). New spam can still make new blocks, and Exceptions, Not re-blocked, Clear lets them back sooner.
- **Readable rule names in openHop.** openHop's packet list shows the name of the rule that dropped a packet, so SpamGuard's rule names now say what they stop and who made them, for example `(yours) text "..."`, `(duplicate)`, `(campaign)`, `(repeating)` or `(auto) via 4C`. You can see at a glance whether a drop was a block you added or one SpamGuard made itself.
- **Fewer rules in openHop.** A block on a source repeater can now be limited to one channel, as text blocks already could, instead of always covering every channel. The rule that lets known people through is now one rule whatever the number of channels, and a message already stopped by one of your text blocks no longer gets an extra duplicate rule as well.
- **Tidy up the lists.** "Possibly genuine, held" and "Recent messages" each have a **Clear this list** button, and a repeater in Spam sources has a **Remove** button. These only tidy the page. Everything stays in the evidence log, and anything new still shows up.
- **Find a channel quickly.** With more than 15 channels, Channels SpamGuard can read gets a search box. You can also add several hashtag channels at once, for example `#chat #test #amsterdam`.
- Duplicate suppression's two length settings ("Only for messages at least this long" and "Characters matched by a duplicate rule") can now go as low as 5 characters.
- `tests/testclearauto.py` covers the clear, the rule names and the rule ceiling.
## v5.28
- **Switches itself from Monitor to Protect.** A new SpamGuard still starts in Monitor, but if nobody comes back to it, it switches itself to Protect once it has watched for at least a day and seen enough spam (or after three quiet days), and says so in Activity. It holds off if you marked anything it would have blocked as genuine, or if several genuine-looking messages were held. The Overview shows when it will switch, with a **Stay in Monitor** button, and choosing Monitor yourself turns it off.
- **Start again from scratch now starts the page again.** The charts, messages, activity and held list show only what happens after the reset, so old and new don't get mixed up. Nothing recorded is thrown away: the evidence log and history are all kept.
- **Your own companions are never blocked.** SpamGuard reads this repeater's own companions (and room servers) from openHop, with their names and IDs, and leaves their messages out of everything it detects. Every rule it writes into openHop also skips messages the repeater sends itself, which can't be faked over the air. Someone elsewhere using the same name is still treated like anyone else. The companions it found are listed on Health (Advanced).
- **Clearer advice about openHop's rule-check bug.** As a plugin, Health now explains it as a recommendation: a known openHop bug (reported to openHop) that occasionally lets blocked spam through, fixed by one command that changes one line, keeps a backup and can be undone. The command sits in its own box with a **Copy command** button, so there's nothing to retype.
## v5.27
- **Stops one name repeating the same message over and over.** If the same name sends the same message more than three times in ten minutes, further copies of that message from that name aren't passed on for an hour. Their first copies, and anything new they say, still go out, and other people quoting it are unaffected. You can adjust or turn this off under Advanced, Duplicate suppression.
- **Quieter copy-paste guard.** SpamGuard still sets up a short guard against copies of longer messages under other names, but it no longer fills Activity and the evidence log with "Started blocking" lines for everyday chat. It only shows up when it actually stops a copy.
- A new name now needs three genuine messages, not one, before it counts as a known regular (Advanced, Known people).
## v5.26
- **Open button on openHop's Plugins page.** SpamGuard's row now has openHop's Open button, which takes you straight to SpamGuard's page on whatever port it uses. Nothing to remember or bookmark.
- **openHop's dashboard can't be replaced by mistake.** Because of that button, openHop lists SpamGuard among its web frontends. If it's picked there, SpamGuard puts openHop's own dashboard back within a minute (and at once if you're logged in), and notes it in Activity.
- **Page password in the plugin settings.** `listen_api_key` now appears in SpamGuard's Config on the Plugins page, so you can protect changes on SpamGuard's page without editing files.
- Health no longer warns about openHop's speed fix unless openHop is actually falling behind. Most repeaters keep up without it.
## v5.25
- **Reacts as soon as openHop hears a packet.** SpamGuard now listens to openHop's live packet feed and checks straight away when something arrives, instead of waiting up to three seconds for its next timed check. The timed check carries on as a backup, and if the feed isn't available SpamGuard simply works as before. It checks at most about once a second, so a busy repeater doesn't make the Pi work harder. You can turn it off under Advanced, Timing ("React as soon as openHop hears a packet"), and Health shows whether the feed is on.
- `tests/testlive.py` covers the feed, including openHop's pings and a refused token.
## v5.24
- **Moving a Docker container to the plugin now works when openHop also runs in Docker**, and when the plugin was already installed and waiting. Before, the move could wait five minutes and give up (the container carried on safely as before).
- After a reboot, the Move to the plugin button no longer stays unavailable for ten minutes if SpamGuard started before openHop. The page now says openHop isn't answering yet and checks again shortly, and pressing the button checks straight away.
- The openHop fix hint for the plugin says to run the command on whatever computer runs openHop, not only a Pi.
- Guides: the API token is under System > API Tokens in openHop's dashboard everywhere (some pages still had an older menu path).
- Tested end to end on a fresh openHop 1.1.4 on a PC: plugin install from the dashboard, upgrading a 5.21 plugin by hand, rules surviving openHop and plugin restarts, your own openHop rules left alone, the older install moved to the plugin, and Docker (SpamGuard's container, the plugin inside openHop's container, and moving between them). SpamGuard no longer appears in openHop's web frontend list.
## v5.23
- Health page, as a plugin or in Docker: "Restart if it hangs" now shows on (SpamGuard restarts itself if it gets stuck), and the systemd-only figures are hidden. The "Keep openHop's rule-check fix in place" setting is hidden where SpamGuard can't apply it.
- Guides revised after testing every install route on a fresh openHop 1.1.5: the plugin installed from openHop's dashboard, an older install moved to the plugin, and a Docker container. The README now covers the plugin way for health checks, the openHop fixes, updating, uninstalling and the replay tool, and the install steps match openHop's own buttons (System > API Tokens, then Config, Save and Enable on the Plugins page).
## v5.22
- **Plugin updates with one press.** As an openHop plugin, SpamGuard's Update button now fetches the new version, hands it to openHop and restarts on it, keeping everything it has learnt.
- **Health page fits the install.** The plugin and Docker versions no longer ask you to re-run an installer they don't have, and they restart themselves if they ever get stuck. The openHop fix messages now give the right instructions for each kind of install, and the Apply openHop fix button only appears where it works.
- **Safer plugin.** The plugin no longer has a page of its own inside openHop, so it can't be picked by mistake as openHop's main web page (which would hide openHop's dashboard). SpamGuard's page stays on its own port, 8091.
- **New installs go to the plugin.** On an openHop that can run plugins, `install.sh` now points to the plugin instead (use `--legacy` to install the older way). Updates to existing installs are unaffected.
- **Uninstalling the older install no longer touches the plugin's rules** when the plugin is the one looking after the repeater.
- If openHop's plugin manager isn't running, SpamGuard now says so plainly and how to start it; the plugin guide has the steps, plus where SpamGuard's data lives for backups.
- `tests/testpluginops.py` checks plugin updates through openHop's own plugin manager, the Health advice and the restart-if-stuck watchdog.
## v5.21
- **SpamGuard is now an openHop plugin first.** The README leads with installing it from openHop's dashboard (System > Plugins), which works however openHop is installed, on openHop 1.1.2 or later.
- **Move to the plugin.** An existing install (its own service on the Pi, or a Docker container) shows a **Move to the plugin** button on its Overview. One press installs the plugin in openHop, copies the settings and token across, hands over everything SpamGuard has learnt, and switches the old copy off once the plugin has taken over. The repeater stays protected throughout, and the page stays at the same address. If openHop is too old for plugins, the page says how to update it.
- **Only one SpamGuard per repeater.** Each copy now checks whether another is already looking after the repeater before changing anything, and waits if so, taking over by itself if the other one stops. Installing the plugin next to an older install can't make them fight, and the installer won't install over the plugin.
- Going back is easy: disable the plugin and switch the old copy on again; it takes over straight away.
- `tests/testmigrate.py` tests all of this with openHop's own plugin manager.
## v5.20
- **SpamGuard as an openHop plugin.** Each release now includes an openHop plugin file, so SpamGuard can be installed from openHop's own dashboard (System > Plugins > Install wheel), whether openHop is installed directly, in Docker, on Unraid or as a Home Assistant add-on. Paste your openHop token into the plugin's settings and enable it. Guide: `docs/openhop-plugin.md`.
- Docker: the example compose file now uses openHop's own service name (`openhop-repeater`), and the guide explains how to reach openHop from a separate compose file.
- `tests/testplugin.py` installs, starts and stops the plugin with openHop's own plugin manager.
## v5.19
- **SpamGuard now runs in Docker**, for openHop installs that run in Docker or as an Unraid app. Copy `docker-compose.example.yml`, add your openHop token and run `docker compose up -d`. Images are published for 64-bit and 32-bit Pi and for PCs on GitHub's container registry. Full guide: `docs/docker.md`.
- In Docker, settings can be given as environment variables, everything SpamGuard learns is kept in a data folder, and the Updates page shows the command to update instead of an Update button. The openHop speed and rule-check fixes aren't applied in Docker, as one container can't sensibly edit another's files.
- New `--remove-rules` option takes SpamGuard's rules back out of openHop when removing it, leaving your own rules alone.
- SpamGuard now also works with the copy of its encryption library that Debian and Ubuntu package under a different name.
- `tests/testdocker.py` checks the Docker settings.
## v5.18
- **Fewer genuine people mistaken for spammers, especially outside the UK.** Some name styles that are common on meshes in other countries were being counted as made-up, which on a busy repeater could add up to a block. Checked against a large set of real names from meshes in several regions, this cuts those false alarms substantially, with no change to the spam caught.
- `tests/testnames.py` keeps this checked.
## v5.17
- **Better protection against floods of junk messages.** SpamGuard now recognises a newer style of flood that sends meaningless text under a stream of made-up names, and treats it like any other spam, so the repeater it enters through gets blocked.
- Tested against a large sample of real channel traffic from a mesh that was hit by one of these floods. It picked out the flood without flagging any genuine messages, in many languages and with all sorts of emoji.
- New setting "Treat unreadable random text as spam" (Settings, Sender names), on by default. The Messages page shows the reason, and the evidence log has a `garbage` field.
- `tests/testgarbage.py` keeps this checked.
## v5.16
- **Graphs per channel.** If SpamGuard reads more than one channel (Public plus any you add on the Exceptions page), the Overview now has a "Show the graphs for" picker above the charts: All channels, or one channel at a time. The 24 hour, 7 day and time of day charts, their spoken descriptions and their "Show the numbers" tables all follow it, and each browser remembers the choice. The tiles under "Spam at a glance" still show every channel together.
- Counts per channel start from this update, since older history wasn't split by channel. Until a full week has built up, picking a channel says when its counts began and shows earlier hours as none.
- `tests/testchannels.py` and `tests/testchpick.py` check that the per-channel counts add up to the totals and that the picker works on desktop and phone.
## v5.15
- **Accessibility.** The web page now meets WCAG 2.1 AA in an automated axe-core scan of every page, in light and dark, on desktop and phone, and has been checked by hand for keyboard use.
- New **Display** page (in the menu, no Advanced needed): text size (Normal, Large, Larger), colours (same as device, light or dark), contrast (standard or high) and motion (same as device or reduce). Saved in each browser separately; nothing there changes what SpamGuard blocks.
- Keyboard: a "Skip to content" link, focus moves to the new page's heading when you change page, the phone menu takes focus when opened and gives it back when closed with Escape, and while closed its links are hidden from the keyboard and screen readers.
- Charts: each has a spoken description and a "Show the numbers" table. Spam map: circles can be reached with Tab and opened with Enter, and blocked circles have a white centre so they don't rely on red versus orange.
- Clearer colours for the amber and teal labels, stronger outlines on text boxes and switches, underlined links in text, larger tap targets on phones, labels on every form field, and error messages are announced straight away to screen readers.
- `tests/testa11y.py` keeps all of this checked.
## v5.14.4
- The evidence log now records more about each message's sender and how it was handled (`known_then` and `in_passing`), so it's easier to tell afterwards why a genuine message was held.
- `tools/fieldcheck.js` reports more about held messages, flags any message from a known person that a block stopped, flags messages you marked as not spam, and no longer counts one restart at about 02:00 (a scheduled nightly reboot) as a problem.
## v5.14.3
- The spam map is better at telling apart repeaters that share the same short route code, so spam is less likely to be pinned on an innocent repeater somewhere else.
## v5.14.2
- Fixed SpamGuard hanging after v5.14, worst on phones. Learning route codes from a week of adverts takes minutes on a Pi, and v5.14 did it while answering the web page, which also held up spam checking until the service watchdog restarted SpamGuard. Learning and the spam map are now worked out on a background thread that rests between batches, and the page shows the latest result straight away.
- Just after SpamGuard starts, the Spam sources page says it is working out the map. On a Pi the first full map takes about 10 to 15 minutes after a start.
## v5.14.1
- Fixed the Spam sources map disappearing after updating. If openHop was busy when SpamGuard started, your repeater's location didn't load and SpamGuard waited 30 minutes to try again; it now retries every minute until it has it.
- Reading the last week of adverts at start-up now works on a Pi. Asking openHop for the whole week at once took over 30 seconds and timed out, so it is now read in 12-hour slices in the background, newest first, without holding up spam checks.
## v5.14
- **Spam sources map rebuilt.** SpamGuard now learns from the adverts repeaters send, which makes the map much more accurate about where spam really enters the mesh, and much less likely to blame the wrong repeater.
- An area is only shown as sure when the evidence agrees. If the same code turns up in two separate areas, both are shown.
- The map popups say which kind each circle is, and the note under the map shows how much SpamGuard has learnt so far.
## v5.13.3
- The Spam sources map now shows only the repeaters SpamGuard is sure spam came in through. The best guesses (dashed circles) are hidden unless you turn on **Show best guesses too** above the map, and the note under the map says how many spam messages that leaves out.
- Fixed the public MeshCore map download never finishing. A handful of nodes on the public map report dates from 1970 (no clock set), and one of those stopped the whole list loading. Odd entries are now skipped one at a time.
- The public map list now only keeps repeaters on the same radio settings as yours (frequency, bandwidth and spreading factor) that have been heard from in the last 90 days, so old and out-of-band repeaters no longer get picked as a match for a route code.
## v5.13.2
- New **Clear spam history** button (Advanced > Settings, near the bottom). It empties the Overview charts, the Spam sources map and table, and the Possibly genuine list so they count again from now. Blocks, settings, known people and the evidence log are kept. Like Start again, it asks twice and needs RESET typed.

## v5.13.1
- The openHop rule-check fix is now applied automatically when SpamGuard updates or installs, with a backup of openHop's file. No command to run.
- If an openHop update removes the fix, SpamGuard notices within minutes and puts it back (openHop restarts for a few seconds). Turn this off under Advanced > Settings > Updates, "Keep openHop's rule-check fix in place".
- Health page: an **Apply openHop fix** button whenever the fix is missing.
- Once openHop releases its own fix, SpamGuard sees the fix isn't needed and leaves openHop alone; the Health page will then recommend updating openHop.

## v5.13
- **Found and fixed (optionally) an openHop bug that could let blocked spam through, or drop a genuine message.** `tune-openhop.sh` now offers a one-line fix (with backup and `--undo`); the Health panel warns when it's missing. Reported to openHop.
- **Counts now come from what openHop actually did.** SpamGuard reads openHop's record for every copy of each message (forwarded, or dropped by a rule). Spam it had a block for but openHop passed on anyway is counted as let through, and the Overview shows a notice. Before, those were counted as stopped. The evidence log records `openhop_forwarded` and `openhop_policy_dropped` for each message.
## v5.12
- **Spam sources map now shows where spam really enters the mesh.** Route codes are short and shared by many repeaters, so the old map scattered spam across the country. SpamGuard now works out the most likely real entry point, and in testing placed spam far closer to its true source than before.
- Circles with a dashed outline mean the very first repeater couldn't be identified, so the circle marks the nearest one that could. The table's "Likely repeater" column says the same.
- A notice explains when one source seems to be changing identity.
- New optional setting, **Use the public MeshCore map for repeater locations** (Advanced > Settings, off by default): once a day the Pi downloads the public MeshCore map's repeater list, so repeaters too far away for your openHop to hear can be placed too. Nothing is sent.
- Needs your repeater's location set in openHop. Spam recorded before this version has no route stored, so the map fills in as new spam arrives.
## v5.11.6
- Fix: **Reset settings to defaults** and **Start again from scratch** no longer switch the evidence log off (or change how long it's kept, or the update check). Before, a reset quietly stopped the evidence log.

## v5.11.5
- **Start again from scratch** now asks twice: after the first "are you sure", you type RESET to confirm. Nothing happens without it, even if the page is sent the request some other way.

## v5.11.4
- New **Start again from scratch** button (Advanced > Settings, at the bottom). It removes every block, including ones removed by hand, so there's no 24-hour wait, resets all settings and the sensitivity, clears trusted senders, repeaters and texts, learnt routes and known people, then starts detecting spam afresh. It keeps Monitor or Protect, channels you added, the charts and the evidence log, and relearns your regulars.
- The old "Reset all to defaults" button is now **Reset settings to defaults**, as it only ever reset settings.
- Removing a block now says how to undo the 24-hour wait (Exceptions > Not re-blocked > Clear).
## v5.11.3
- Each release now includes its own download file, and the Update button fetches that (falling back to GitHub's automatic archive as before). GitHub counts downloads of release files, which gives a rough idea of how many repeaters install each update. SpamGuard sends nothing extra: the Pi already fetches the update from GitHub when you press Update, and no identifying information is added.

## v5.11.2
- The Overview now shows when an update is ready to install, with **What's new** and **Update now**, instead of only in the Updates page. It also says when an update is under way, or if the last one didn't finish.
- Releases are now published automatically when a new version is pushed.

## v5.11.1
- Phones: the map no longer shows on top of the menu and the top bar.
- Phones: the **Advanced** switch is now at the top of the menu, so it can't end up hidden behind the browser's toolbar. The top bar shows "Advanced" while it's on, and switching it leaves the menu open so you can see the extra pages appear.
- Phones: the page behind the open menu no longer scrolls; tapping the page you're already on, or pressing Escape, closes the menu.
- Spam sources map: it no longer jumps back to its starting view or closes an open label every time the page refreshes.

## v5.11
- New menu, laid out like openHop's own: Overview, Protection, Monitoring and System, with a slide-out menu on phones. Each area has its own page instead of one long page.
- Long lists (messages, blocks, activity, possibly genuine) show 10 at a time with **Show more / Show all**.
- Overview numbers and charts: spam stopped, let through, spam's share of channel traffic, airtime saved (from your radio settings), genuine messages held and known people; last 24 hours, last 7 days and spam by hour of day.
- **Spam sources** page: which repeaters spam arrives through, on a map using the locations repeaters advertise in openHop, plus a table with Block / Never block. The map needs internet on the viewing device; the table doesn't.
- Fix: fewer genuine names mistaken for disguised spam names.
## v5.10.3
- Repeater blocks now end sooner after the spam through that repeater stops (new setting: Advanced > Timing > Repeater blocks last for). The same spam stays blocked, with fewer genuine people held. Text blocks keep their times.
- New Possibly genuine, held panel on the main page: messages held in the last 24 hours by a repeater, link or lockdown block from names that don't look made-up, each with a Let through button that trusts the name. It only appears when there's something in it.
## v5.10.2
- Removed blocking a sender by name (added in 5.10). A repeater is shared, so a block on a person silences them for everyone downstream, invisibly, and is easy to forget. Names can also be copied, so it can hit the wrong person. SpamGuard now sticks to spam behaviour; muting a person belongs in each user's own MeshCore app. Any sender blocks already set are removed on update, with a note on the page.
- README: new section "What SpamGuard blocks, and what it doesn't".
- Includes v5.10.1: far fewer SD card writes (about 33 MB a day instead of 170 MB), and a limit on how large the known-names list can grow.
## v5.10.1
- Kinder to SD cards: SpamGuard's working file is now saved straight away only for important changes (a real block, a newly known person, anything you do on the page), otherwise at most every 5 minutes. On a typical day that is far fewer writes, around 33 MB a day instead of about 170 MB. A clean restart or update still saves everything; a power cut loses at most 5 minutes of learning.
- Routine "copies under other names" notes no longer go to the system log. They still show on the page and in the evidence log.
- The known-names list now has a size limit.
## v5.10
- New: block a sender by name. Use Advanced > Block something yourself > Sender, or press Block sender on any message in the Advanced view. Every channel message sent under that exact name is stopped, on every channel SpamGuard reads. A blocked name is never trusted or known. Names can be changed, so this suits a regular troublemaker rather than random-name spam.
- Known people: genuine newcomers whose messages happen to pass a blocked repeater are now held for much less time.
## v5.9.1
- Known people: genuine newcomers whose messages happen to pass a blocked repeater are now held for much less time.

## v5.9
SpamGuard now learns who the regulars are, and uses openHop's policy objects to let them through while it holds strangers.

- Known people: names that send genuine messages are written into openHop as a policy object (`@spamguard.known_senders`), with a "let known people through" rule placed after your own rules.
- Repeater blocks have a new default that catches far more spam while regulars still get through. The older choices are still in Advanced.
- Links from names SpamGuard doesn't know can be held (Advanced > Known people: during campaigns / always / never).
- Lockdown button: for 30 min to 2 hours, only known names get through. It ends by itself.
- uninstall.sh also removes the known-people list from openHop.

## v5.8.3
- `uninstall.sh`: removes SpamGuard cleanly, including taking its rules back out of openHop. Your own openHop rules and settings are left alone. Options `--keep-evidence` and `--undo-speed-fix`.
- README and guide: an Uninstall section.

## v5.8.2
- Update check no longer fails when GitHub's hourly limit for your internet address is used up (60 checks an hour, shared by everyone behind the same router or mobile network): it falls back to the release page, which has no limit.
- Installer: clear messages when it isn't run with sudo, when there's no systemd (for example inside Docker), when openHop isn't a native install, and when curl (needed by the Update button) is missing.

## v5.8.1
- Web page footer: link to this repository and a short disclaimer.
- Disclaimer and privacy notes in the README and guides.
- Fix: when a duplicate-message block turned into a spam-campaign block, the first sender stayed allowed to re-send it. Campaign blocks now apply to every sender.
- Wording: blocks that last until removed now say "Stays until removed".

## v5.8
First public release of SpamGuard: spam protection for openHop MeshCore repeaters.

- Spots spam campaigns, including the usual tricks spammers use to disguise copies of a message, and writes openHop policy rules to stop your repeater passing them on.
- Duplicate-flood suppression, source-repeater blocking and protection against repeaters that keep changing their ID.
- Web page with simple and Advanced views, Monitor mode, evidence log with a replay tool, Health panel with self-repair.
- openHop speed fix (tune-openhop.sh) for small Pis where openHop falls behind.
- Updates from this repository's releases, only when you press Update on SpamGuard's page (or run update.sh). Nothing installs by itself.

Install: see the README. Changes: CHANGELOG.md.
## v5.7
- `tune-openhop.sh`: the openHop speed fix (keep openHop's packet count for 60 s instead of 3 s) and an option to keep 7 days of packet history instead of 31. The installer offers both.
- The Health panel warns when an openHop upgrade has undone the speed fix.

## v5.6.1
- Fixed v5.6's packet query, which made openHop's database walk every channel message it had ever stored. SpamGuard now asks only for packets newer than the last one it saw, which openHop answers from its time index.

## v5.6
- Spam texts that come back after a break are stopped from their first copy (Advanced > Timing).
- Lighter on openHop: SpamGuard no longer reads openHop's 500 most recent packets every few seconds.
- Replay tool: fixed undercounting of catches in long logs.

## v5.5
- Measures how far behind real time openHop's packet list is ("openHop delay" on the Health panel) and warns when it's 30 s or more.
- Every evidence-log line records how late SpamGuard saw the message.

## v5.4
- Replies to the same person are no longer mistaken for a spam campaign.
- Restarts no longer log or count the same messages twice.
- The page keeps refreshing while you're typing in a box; only the sections with form controls wait.
- Warning when openHop reports no new packets for 20 minutes (radio may have stopped).
- Fewer genuine names mistaken for made-up ones.

## v5.3
- Health panel, systemd watchdog (restart on hang), self-repair of openHop rules, `/health` endpoint.

## v5.2 and earlier
- Evidence log with scrambled-name export and a replay tool; emoji and look-alike handling; rotating repeater-ID protection; multi-byte path hashes; simple and Advanced views; beginner-friendly config.
