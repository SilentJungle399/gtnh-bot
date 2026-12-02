# 02: Restore a server world from Discord

**What to build:** Let anyone using the bot restore a selected world backup from Discord, follow progress, and return Minecraft to service after the attempt.

**Blocked by:** 01: Browse server backups in Discord.

**Status:** resolved

- [x] Add a public prefix command that accepts a backup filename and progressively updates a Discord embed with the restore status and outcome.
- [x] Read the Dokploy base URL, API key, and Minecraft container ID from environment variables and document them in the example environment configuration.
- [x] Serialize restore operations so only one can modify the world at a time.
- [x] Stop Minecraft through Dokploy for the restore attempt and always attempt to start it again afterward, including when validation or installation fails.
- [x] Accept only a ZIP backup contained in the configured server root's `backups/` directory; reject path inputs and missing files.
- [x] Verify ZIP integrity, reject absolute and parent-traversal entries, and require the `World` directory and `World/level.dat`.
- [x] Require the current `World` directory to exist and not be a symlink; refuse to overwrite an existing timestamped pre-restore archive destination.
- [x] Extract only `World` to a temporary staging directory beneath the server root, verify the staged `level.dat`, and set ownership to UID/GID `1000:1000`.
- [x] Move the current world to a timestamped pre-restore archive before installing the staged world.
- [x] If installation fails after the current world is moved, attempt to roll it back and report if manual recovery is needed.
