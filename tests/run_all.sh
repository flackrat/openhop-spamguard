#!/usr/bin/env bash
# Runs SpamGuard's test suite against a fake openHop. Nothing here talks to a real repeater.
#   bash tests/run_all.sh          the whole suite (up to an hour on a small machine)
#   bash tests/run_all.sh --slow   also the Pi-sized stress test (about 5 more minutes)
#   SG_PART=2/6 bash tests/run_all.sh   the second of six even shares (GitHub runs the shares side by side)
# Needs: python3, git, pycryptodome (installed if missing). The browser test needs Playwright
# with Chromium and Node; it is skipped if they aren't there.
set -u
cd "$(dirname "$0")"
OPENHOP_COMMIT=13eb8b2   # openHop version the tests were written against (has the decrypt-cache bug)
if [ ! -d .openhop/repeater ]; then
  git clone -q https://github.com/openhop-dev/openhop_repeater .openhop && git -C .openhop checkout -q "$OPENHOP_COMMIT" \
    || { echo "could not fetch openHop source"; exit 2; }
fi
if [ ! -d .openhop_core/src ]; then
  git clone -q https://github.com/openhop-dev/openhop_core .openhop_core && git -C .openhop_core checkout -q v1.1.3 \
    || { echo "could not fetch openhop_core source"; exit 2; }
fi
if ! python3 -c "import hypothesis, Crypto, nacl, yaml" 2>/dev/null; then
  # Locked, hash-checked versions (requirements/ci.txt).
  pip install -q --require-hashes -r ../requirements/ci.txt 2>/dev/null || pip install -q --break-system-packages --require-hashes -r ../requirements/ci.txt
fi
TESTS="teststray695 testkeys695 testtimeoutonce testfaults695 testfgday695 testpages695 testfaults6945 testfaults6944 testchannels6943 testaudit6943 testengine6943 testgreetings6942 testgreetings6946 testrulesync testsavefdm6942 testtimeoutundo6941 testundo694 testcrash694 testprocess694 testbots694 testbotsui694 testundecided693 testundecidedui693 testfgspare692 testfgdirect testspamways testclockback695 testlinkguard691 testlinkguardui691 testmenu690 testsmall690 testrestart690 testmixedpage690 testredteam689 testbacklogedge689 testreviewcard689 testchanvol689 testbacklogsafe689 testpacketbacklog688 testfgextra687 testretired687 testretired695 testcycle695 testpicture695 testparts695 testphonetables686 testreliab686 testtrustcap685 testpages685 testledger685 testrows684 testmarkonce684 testtrustlife683 testboundary683 testnarrow683 testrotation683 testlockdownswitch682 testrecentknown682 testtrustpersist682 testholdcap682 testcumulative682 testvia681 testlookalikemark681 testweaksignals681 testlookalike681 testtough681 testpilimits681 testbaseline681 scenarios testmutation680 testresourcebounds679 testnewnamered679 testassurance6791b testassurance6791 testnewnamequiet redteam redteamalone redteamseeds testassurance680 testrulecap testradio testhashsize testsharedid testmesh testfloodguard soakfloodguard testwardrive testreplay testreplayfix testrelease663 testrelease664 testrelease665 testregression testattribution testinnocentrepeater teststaleadvert testinnocentrepeater_rt testcombinedengines testredteamverdict testcopyfloor testcallsignname testautolevelfine testoffertrust testexperimentallog testslowdripvaried testlabelledreplay testairentry testguardfixes670 testrelease670 testrepeatreview671 testnewnameflood672 testchannelname673 testchannelcap6731 testreplaychannels674 testbuild674 testbuild675 testbuild676 testphonetrim676 testbuild677 testslowdistributed677 testbuild678 testqrowsincr testtimeout testfakerush testui678 testlockdownpass670 testreleasegate670 testseedjudge670 testadvertwording670 testintelboundary670 testpage700 testforgedadverts testinterference testnamedflood testfreespeech testforgive testprofiles testknownlist testclearauto testohchannels testlive testfrontend testrepeat testslowrepeat testrulesview testreporting testprivacy testsecrets testown testautoprotect test59 test5103 test511m testmb testverdict testpub testreset testlearn testknownthen testchannels testgarbage testfuzz testnames testdocker testplugin testmigrate testpluginops testupdsh testpreflight testlevel testmapsenders testquarantine testroute testroutesurge testtypesurge testsigned testdamaged testaudit testrandomtail testfgbreakdown testknownage testevasion testsettingsaudit testsignedname teststatebak testvarylimits testbrevity testsbom testforgedhop testidentity testcodeconfidence testresilience testrulesflat testtextsense testopenhopfixed testquickresend testpublicbots testexperimentaloff testadvisor testfixes6271 teststem testautolevel testmachine teststemmem testautoadv testupdverify testinstpw testsymboljunk testfixes6291 testbypass630 testbypass631 testfarcopy testspoofdevice testlookalikecopy testsenderparse testmarks testrobust testupdsafe testmigrated632 testchannelsync testanswers testownership testmatchsame testaudit636 testpeople testspoof testsentences teststarts testpersist testscramble testfixes6421 testrulebudget testmodeui testheldsum testthemes testsyncbatch testtrustscope testcopydirection testmapconfidence testnoukplaces testsetforget testlabelref testpeoplefilters testwebpeer testwebsocket testrulecheck testhandover testrulevalid testupdatelog testreactions testdevnames testsourceholds testpreviewroute testfgflap testohadverts testtemplatebot testcampaignlinks testattestation testunattended testtextsize testlbt teststorage testsigstoretuf testbulkconfirm testchannelsheard testchannelsheardui testglance testglanceui testreview653 testreview654 testreview655 testprivatechannels testmapoverlap testroutechecks testbotanswer testrelease656 testrelease657 testrelease658 testendpointauth testrelease659 testincident testlifecycle testmultilingual testrulereport testrelease660 testrelease661 testrelease662 testwording testrenders testtextcontrast testtextcontrastphone testtextcontraststates testledgerboundary"

[ "${1:-}" = "--slow" ] && TESTS="$TESTS teststress"
if python3 -c "import playwright" 2>/dev/null && command -v npm >/dev/null; then
  # Locked, integrity-checked versions (tests/npm/*/package-lock.json), linked to where the browser tests look.
  [ -d .leaflet/node_modules/leaflet ] || ( (cd npm/leaflet && npm ci --ignore-scripts -s >/dev/null 2>&1) && ln -sfn npm/leaflet .leaflet )
  [ -d .axe/node_modules/axe-core ] || ( (cd npm/axe && npm ci --ignore-scripts -s >/dev/null 2>&1) && ln -sfn npm/axe .axe )
  TESTS="$TESTS testguess testmappins testupdprog testfgcalm testhist testa11y testchpick testlevelui testmapsendersui testquarantineui testrouteui testfgbreakdownui testlabelui testsensehintui testwebsafety testhttpwarn testexpui testmultilabelui testmaptiles testchsyncui testpeopleui testtitle testautoupdui testmarkconfirmui testtrustmigrate testcopyui testmapcopiesui testsetforgetui testownclearui testpeoplefiltersui testslowlink testnewui648 testphone671 testincidentui testambiguousmapui testmaplayoutui"
else
  echo "(skipping the browser test: Playwright or npm not available)"
  # In CI the browser tests are required: a run without them must not report that everything passed.
  [ -n "${CI:-}" ] && BROWSER_MISSING=1
fi
# SG_TEST_PY runs each test another way, e.g. under coverage: SG_TEST_PY="python3 -m coverage run --parallel-mode"
PY=${SG_TEST_PY:-python3}
# One share of the tests: the slowest first, then all the rest, dealt out in turn, so each share takes about as long.
SLOWEST="redteamalone redteamseeds redteam"
if [ -n "${SG_PART:-}" ]; then
  n=${SG_PART%/*}; of=${SG_PART#*/}; i=0; share=""
  case "$n/$of" in *[!0-9/]*|/*|*/|0/*|*/0) echo "SG_PART must look like 2/6"; exit 2;; esac
  [ "$n" -le "$of" ] || { echo "SG_PART must look like 2/6"; exit 2; }
  for t in $SLOWEST $TESTS; do
    if [ $i -ge 3 ]; then case " $SLOWEST " in *" $t "*) continue;; esac; fi
    [ $((i % of)) -eq $((n - 1)) ] && share="$share $t"; i=$((i + 1))
  done
  TESTS=$share; echo "Share $n of $of: $(echo $TESTS | wc -w) of $i tests"
fi
[ "${1:-}" = "--list" ] && { echo $TESTS | tr ' ' '\n'; exit 0; }
fail=0
# The three-hour attack simulation and the tests of size and speed run as plain Python even when the others run under
# coverage: line tracing on Python 3.12 slows them past the time limit while measuring nothing the other tests don't
# already reach.
NO_TRACE=" redteam redteamalone testpilimits681 testholdcap682 testbacklogsafe689 testrotation683 "
for t in $TESTS; do
  run="$PY"; case "$NO_TRACE" in *" $t "*) run=python3;; esac
  t0=$SECONDS; out=$(timeout 900 $run "$t.py" 2>&1); rc=$?
  last=$(echo "$out" | grep -E "passed|pinned outcomes|^ok$|errors \[|FAIL|Traceback|Error" | tail -3 | tr '\n' ' ')
  if [ $rc -ne 0 ] || echo "$out" | grep -qE "^FAIL|Traceback"; then fail=1; echo "FAIL  $t: $last"; echo "$out" | grep -E "^FAIL|Error" | head -5 | sed 's/^/      /'
    [ $rc -eq 124 ] && { echo "      timed out after 15 minutes; its last lines:"; echo "$out" | tail -4 | sed 's/^/      /'; }
  else echo "ok    $t: $last ($((SECONDS - t0)) s)"; [ "$t" = "redteamseeds" ] && PINNED_LINE="$last"; fi
done
# Pinned expected outcomes are shown apart from ordinary passes, so they are never mistaken for plain passes.
[ -n "${PINNED_LINE:-}" ] && echo "Pinned expected outcomes (not ordinary passes): $PINNED_LINE"
if [ -n "${BROWSER_MISSING:-}" ]; then fail=1; echo "FAIL  browser tests: Playwright or npm is missing, so they did not run"; fi
[ $fail -eq 0 ] && echo "ALL TESTS PASSED" || { echo "SOME TESTS FAILED"; exit 1; }
