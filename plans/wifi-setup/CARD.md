1. Changes (wifi-setup, Standard, feature; sensitive: Wi-Fi passwords, polkit, port 80): new `timemachine/wifi/` (nmcli adapter, 0600 profile backup + restore, setup state machine, phone page on 10.42.0.1:80) · boot hook in `ui/app.py` `_load` (health check, setup after 90 s) · setup screens with QR, WI-FI menu row with confirm · `install_service.sh` writes the polkit rule and the dnsmasq file and checks dnsmasq-base; `timemachine.service` gains the port-80 capability · `segno==1.6.6`, docs, tests.

2. release: timemachine/wifi/, timemachine/ui/, timemachine/bin/trixie/, setup.py, requirements.txt, requirements.lock.txt, tools/render_screens.py, docs/, README.md, agents/IMPLEMENTATION.md, test/, DEVELOP.md
ungated: none

3. Validation: 8 checks: V1 agent-run (the whole suite offline; the 4 new test files must pass) and human checks H1 to H7 on unit 1. dry run: run by the session
```
VALIDATION dry-run wifi-setup
verdict: CLEAN
run: 20261216T193344Z-dry-8216b4 ended 2026-12-16T19:38:50.983Z
pin: 310a021666aa930f29003cb452bc25ef35ac8cdb31bcc22f179847382959bc2b
code: head 2d7dfa548f55 clean false
counts: AS-EXPECTED 1, HUMAN 7
not passing: [HUMAN] H1 Deploy the build branch; once the box loads shows, its Wi-Fi backup file exists and only you can read it
not passing: [HUMAN] H2 A deleted Wi-Fi profile comes back from the backup at restart, with no phone
not passing: [HUMAN] H3 An empty Wi-Fi profile file (the Dec 14 failure) is repaired from the backup at restart
not passing: [HUMAN] H4 With no backup and no profile, the box starts setup and an iPhone sets up Wi-Fi from the QR code; a wrong password is reported and setup comes back
not passing: [HUMAN] H5 With a saved profile whose password no longer works, setup starts about 30 s after Still looking and the phone fixes it
not passing: [HUMAN] H6 From the menu while a show plays: WI-FI asks first, the music stops for setup, and Stop brings the box back to Dial on This One
not passing: [HUMAN] H7 Update right after a restart says No network or Up to date, never Update failed
planted passes: 1 (0 synthetic)
```
Close limit: expected to exceed; Close cites the validator's run (R5). Without a covering run, Close parks before it commits and starts no run.

4. Memo decisions (as recommended): 1a wifi packages in setup.py; 2a DEVELOP.md gains segno; 3b no "Scan again" (list from setup start, refreshed at each 300 s retry); 4a "Run install_service.sh once" notice; 5a three profile deletes (empty file on restore, a failed phone join's own profile, same-name profiles after a good join); 6a the 300 s retry for menu setup too.

5. Open: (a) re-review 1+2: the cable check also on a boot-origin return to setup, and Ethernet only; (b) re-review 3: the state held during the S21k/S21h notice so `left` can't cut it short; both fixed in Phase 5 as AMENDMENTS entries, no new release. Fact: confirming WI-FI with a cable in stops the show before the refusal shows. Route-backs: RB1 WEP/enterprise networks not listed (default: not listed); RB2 "Trying saved Wi-Fi" during a 300 s retry (default: yes); RB3 boot setup ends when Ethernet comes up (default: yes); RB4 Stop returns to Dial even if the saved network doesn't join (default: yes); RB5 menu setup refused and ended while Ethernet has an address, so H6 runs with the cable out (default: refuse and end).

6. spec sha256: bea0f33a4cde2b71d03bf6e0822c932abeaca3713d9606169828b8a25cd8f3f6, 393 lines
tokens: 21824482 prompt tokens so far (planning); budget 120000000 (18%)

7. `approve wifi-setup bea0f33a`

Send these, one message each, waiting for each reply:
1. `approve wifi-setup bea0f33a`
2. `/clear`
3. `build wifi-setup`
