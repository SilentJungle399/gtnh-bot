# 02: Toggle doFireTick from the status embed

**What to build:** Any member can use a button on the burntick status embed to switch the server's current `doFireTick` value and see the verified result.

**Blocked by:** 01: Add a live doFireTick status control.

**Status:** ready-for-agent

- [ ] The button label indicates the value it will switch to.
- [ ] A click re-reads the live value before issuing `gamerule doFireTick true|false`.
- [ ] The displayed value refreshes only after the server confirms the new value.
- [ ] Concurrent clicks are serialized, and each click bases its toggle on a fresh server read.
- [ ] The control expires after three minutes of inactivity and is disabled when it expires.
- [ ] RCON failures or an unchanged value are reported to the clicking member without presenting a false success.
- [ ] No tests are added or run.
