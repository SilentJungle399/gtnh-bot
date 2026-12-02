Status: resolved

## Problem Statement

Restoring a Minecraft world currently requires manually running a shell script on the host, selecting a ZIP backup, confirming the server is stopped, and handling the restore outside Discord. The bot cannot show available backups or coordinate the server lifecycle during a restore.

## Solution

Add two public prefix commands to the Discord bot. `listbackups` displays ZIP backups from the configured server root, with each file's modified time formatted as a Discord timestamp. `loadbackup <name>` safely restores the chosen world, updates a status embed as it progresses, and uses Dokploy to stop and restart the Minecraft container automatically.

## User Stories

1. As a Discord user, I want to list available Minecraft world backups so that I can see what restore points exist without browsing host files.
2. As a Discord user, I want the backup filename shown so that I can identify which archive to load.
3. As a Discord user, I want each backup's modified time formatted as a Discord timestamp so that I can understand when it was last updated in my local time.
4. As a Discord user, I want a clear empty-state message when there are no ZIP backups so that I know there is nothing available to restore.
5. As a Discord user, I want to load a backup by its filename so that I can select the world state to restore.
6. As a Discord user, I want the restore status embed to update as work progresses so that I can see validation, server lifecycle, and installation progress.
7. As a Discord user, I want the bot to stop Minecraft before modifying the active world so that the server cannot write to world files during replacement.
8. As a Discord user, I want the bot to start Minecraft after every restore attempt so that the server returns to service whether the restore succeeds or fails.
9. As a Discord user, I want ZIP integrity checked before installation so that a damaged backup is rejected.
10. As a Discord user, I want unsafe archive paths rejected so that a backup cannot write outside the staging area.
11. As a Discord user, I want the archive required to contain the `World` directory and `World/level.dat` so that incomplete or unrelated ZIPs are rejected.
12. As a Discord user, I want only the `World` directory extracted so that unrelated files in the backup do not replace server data.
13. As a Discord user, I want the staged world validated and assigned to the Minecraft server user so that the server can load the restored world.
14. As a Discord user, I want the current world archived before replacement so that I can recover it after a successful restore if needed.
15. As a Discord user, I want the original world restored if installation fails so that a failed restore does not leave the server without its previous world.
16. As a Discord user, I want concurrent restore attempts serialized so that two operations cannot modify the world at the same time.
17. As a Discord user, I want errors and rollback outcomes shown in the status embed so that I know whether the restore succeeded and whether manual recovery is needed.
18. As a server operator, I want restore settings supplied through environment variables so that server paths and Dokploy credentials are not hard-coded in the bot.

## Implementation Decisions

- Implement `listbackups` and `loadbackup` in the existing `Backups` cog, following the project's prefix-command convention.
- Both commands are public to anyone who can use the bot.
- `listbackups` reads only `.zip` files from `backups/` beneath the configured server root and displays file modified times as Discord timestamps.
- `loadbackup` accepts a backup filename and progressively edits one Discord embed with current status and final outcome.
- Read the server root, Dokploy base URL, Dokploy API key, and Minecraft container ID from environment variables, and document the required values in `.env.example`.
- The bot host has direct access to the Minecraft world volume. Use Dokploy's authenticated Docker container stop and start APIs, with the configured container ID.
- Stop the server for each restore attempt and always attempt to start it again afterward, including on validation, extraction, or installation failure.
- Preserve the existing restore safeguards: verify ZIP integrity, reject absolute and parent-traversal archive entries, require the `World` directory and `World/level.dat`, extract only `World` to a temporary staging directory under the server root, validate the staged world, and set ownership to UID/GID `1000:1000`.
- Before installing the restored world, move the current `World` directory to a timestamped pre-restore archive. If installation fails after that move, roll the original directory back and report when manual recovery is needed.
- Serialize restores so only one restore operation can modify the world at a time.
- No glossary or ADR currently defines additional domain terms or decisions for this feature.

## Testing Decisions

- The user explicitly requested that tests not be implemented for this feature; no tests will be added or run.
- If tests are requested later, a good test should verify observable command behavior and resulting filesystem/server lifecycle outcomes rather than internal helper structure.
- The natural seam is the `Backups` cog command interface, using a temporary server-root directory and a fake Dokploy client; this seam was discussed, but the user chose not to implement tests now.
- No modules will be tested in this work. The repository has no existing test suite or similar command-test prior art.

## Out of Scope

- Creating backups, scheduling backups, or managing backup retention.
- Supporting non-ZIP backup formats or restoring files outside the `World` directory.
- Generalizing the restore workflow for other applications or servers.
- Adding command permission restrictions or slash-command interfaces.
- Adding tests as part of this feature.

## Further Notes

- The bot process must run with filesystem permissions to rename and write the mounted world directory and set ownership to UID/GID `1000:1000`.
- Dokploy documentation specifies API-key authentication for container lifecycle operations. The API key and target container ID must be configured for the intended Minecraft container.
