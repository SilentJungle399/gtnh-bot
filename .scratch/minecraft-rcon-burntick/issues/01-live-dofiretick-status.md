# 01: Add a live doFireTick status control

**What to build:** A member can run `>>burntick` and see the Minecraft server's current `doFireTick` value in an embed, read live through RCON.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] The bot connects to Minecraft RCON using host, port, and password supplied through environment configuration.
- [ ] RCON work does not block Discord's event loop.
- [ ] `>>burntick` queries `gamerule doFireTick` and displays the parsed live value in an embed labeled as controlling fire and lava ticks.
- [ ] Missing RCON configuration, connection failures, and unexpected server responses produce a clear user-facing error.
- [ ] No tests are added or run.
