# Tested, with the numbers

For the full suite, coverage and the limits of the testing, see the [test scorecard](test-scorecard.md).

A made-up three-hour attack run ten times with different random seeds, plus three recent real logs replayed. These are the figures for 6.91.0. Nothing in the test comes from a real person, and attack methods are not published.

![SpamGuard proof sheet: results, attack timeline, ten runs and real-traffic replay](proof-sheet.png)

An interactive version, with a play button and a slider for the timeline, is in [proof-sheet.html](proof-sheet.html). Download it and open it in a browser.

**What the numbers say.** 99.9 percent of about 21,800 test spam messages were stopped, and every run landed between 99.9 and 100.0 percent. During the attack hours about 5.1 percent of ordinary messages were held by mistake (63 of 1,246 over three runs, new people included); lockdowns return while a flood lasts, and those hold new people too. Over whole runs, which include six calm hours first, 1.4 percent of regulars' messages were held on average (0.6 to 2.2 percent per run). Replaying three recent real logs (about 12,000 channel messages over 16 days) caught 148 to 158 of the 217 messages marked spam, depending on the level. Most messages marked fine are ones SpamGuard held and you then released, so that count is not a false-positive rate.

**What this does not show.** The test uses made-up traffic. The first minutes of a brand-new campaign can get through. New people arriving through a repeater an attack also uses can be held. Spammers adapt, so the numbers will move.

**A fresh install over a week (tested at 6.28.0).** A made-up week of the same attacks (three-hour attacks on most days, two on one day, a slow trickle all week) against a stock install, with realistic chat, run on two seeds. A new install starts in Monitor, which stops nothing, and it only switches itself to Protect if no more than three genuine-looking messages would have been held; otherwise it waits for you. With Protect switched on after the first day, 97.5 percent of spam was stopped from then on (about 8,400 messages per run), on both seeds. Ordinary regulars' messages wrongly held were 1.7 and 3.2 percent, the worst being 7 percent on the day with two attacks. New people did worst: more than half were held, because the test has every newcomer say one of four stock greetings and sends about 80 a day, which looks like a copy-paste campaign. Real traffic is much gentler (none of the new people in the replayed logs were held), so read this as the harsh end. The week test is not kept in the repository.

**Run it yourself.** The test is part of the repository and uses openHop's own rule engine to judge every message:

```
SEED=7 python3 tests/redteam.py
```

It passes when at least 90 percent of spam is stopped and at most 3 percent of regulars are held. Found a way round SpamGuard? Please report it privately, as described in [SECURITY.md](../SECURITY.md).
