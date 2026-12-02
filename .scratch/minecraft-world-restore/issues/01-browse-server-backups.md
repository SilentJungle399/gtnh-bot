# 01: Browse server backups in Discord

**What to build:** Let anyone using the bot see available Minecraft world backups and their last-modified times, so they can choose a restore point from Discord.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] Add a public prefix command following the project's existing command style.
- [x] Read `.zip` backups from `backups/` beneath a server root configured through an environment variable.
- [x] Document the server-root setting in the example environment configuration.
- [x] Return a readable Discord embed that shows each backup filename and its modified time as a Discord timestamp.
- [x] Show a clear empty state when there are no ZIP backups, and a useful error when the configured root or backup directory is unavailable.
