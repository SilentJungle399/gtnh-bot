import asyncio
import os
import shutil
import stat
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath

import aiohttp
import discord
from discord.ext import commands


RESTORE_LOCK = asyncio.Lock()


class RestoreError(Exception):
    """An expected error that can be shown to the command user."""


class Backups(commands.Cog):
    def __init__(self, bot):
        self.bot: commands.Bot = bot

    @staticmethod
    def _server_root():
        configured = os.environ.get("SERVER_ROOT")
        if not configured:
            raise RestoreError("SERVER_ROOT is not configured.")
        root = Path(configured).expanduser().resolve()
        if not root.is_dir():
            raise RestoreError(f"Configured server root is unavailable: `{root}`.")
        return root

    @commands.command(name="listbackups")
    async def list_backups(self, ctx: commands.Context):
        """List ZIP world backups and their last modified times."""
        try:
            backup_dir = self._server_root() / "backups"
            if not backup_dir.is_dir():
                raise RestoreError(f"Backup directory is unavailable: `{backup_dir}`.")
            backups = sorted(
                (path for path in backup_dir.iterdir() if path.is_file() and path.suffix.lower() == ".zip"),
                key=lambda path: path.name.casefold(),
            )
            embed = discord.Embed(title="Minecraft backups", color=discord.Color.blurple())
            if not backups:
                embed.description = "No ZIP backups are available."
            else:
                pages = []
                for index, backup in enumerate(backups):
                    if index % 25 == 0:
                        page_number = index // 25 + 1
                        page_count = (len(backups) + 24) // 25
                        page = discord.Embed(
                            title=f"Minecraft backups ({page_number}/{page_count})",
                            color=discord.Color.blurple(),
                        )
                        pages.append(page)
                    timestamp = int(backup.stat().st_mtime)
                    pages[-1].add_field(
                        name=backup.name,
                        value=f"Last modified: <t:{timestamp}:F> (<t:{timestamp}:R>)",
                        inline=False,
                    )
                for page in pages:
                    await ctx.reply(embed=page)
                return
            await ctx.reply(embed=embed)
        except (OSError, RestoreError) as exc:
            await ctx.reply(f"Could not list backups: {exc}")

    @staticmethod
    def _backup_path(root: Path, name: str) -> Path:
        # Discord's greedy argument may include spaces, but must remain one plain filename.
        if not name or Path(name).name != name or "/" in name or "\\" in name:
            raise RestoreError("Provide a backup filename only, without a directory path.")
        if Path(name).suffix.lower() != ".zip":
            raise RestoreError("The selected backup must be a ZIP file.")
        backup_dir = root / "backups"
        if not backup_dir.is_dir():
            raise RestoreError(f"Backup directory is unavailable: `{backup_dir}`.")
        candidate = backup_dir / name
        if not candidate.is_file() or candidate.resolve().parent != backup_dir.resolve():
            raise RestoreError(f"Backup `{name}` was not found in the backups directory.")
        return candidate

    @staticmethod
    def _validate_archive(archive: zipfile.ZipFile):
        members = archive.infolist()
        names = set()
        for member in members:
            raw_name = member.filename
            posix_name = PurePosixPath(raw_name)
            windows_name = PureWindowsPath(raw_name)
            if (posix_name.is_absolute() or windows_name.is_absolute() or windows_name.drive
                    or ".." in posix_name.parts or ".." in windows_name.parts):
                raise RestoreError(f"Unsafe archive path rejected: `{raw_name}`.")
            normalized = raw_name.replace("\\", "/").strip("/")
            if normalized:
                names.add(normalized)
        has_world_dir = any(name == "World" or name.startswith("World/") for name in names)
        if not has_world_dir or "World/level.dat" not in names:
            raise RestoreError("The archive must contain `World/` and `World/level.dat`.")
        bad_file = archive.testzip()
        if bad_file is not None:
            raise RestoreError(f"ZIP integrity check failed at `{bad_file}`.")
        return members

    @staticmethod
    def _extract_world(archive: zipfile.ZipFile, members, destination: Path):
        for member in members:
            name = member.filename.replace("\\", "/")
            if name != "World" and not name.startswith("World/"):
                continue
            relative = PurePosixPath(name)
            target = destination.joinpath(*relative.parts)
            target_resolved = target.resolve()
            if destination.resolve() not in target_resolved.parents and target_resolved != destination.resolve():
                raise RestoreError(f"Archive path escaped staging directory: `{member.filename}`.")
            if member.is_dir() or name.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
                continue
            # Refuse symlink entries to prevent writes through links within the staged tree.
            mode = member.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise RestoreError(f"Symbolic link in archive rejected: `{member.filename}`.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output)

    @staticmethod
    def _set_world_ownership(world: Path):
        for current, directories, files in os.walk(world, followlinks=False):
            paths = [Path(current), *(Path(current) / name for name in directories + files)]
            for path in paths:
                if path.is_symlink():
                    raise RestoreError(f"Symbolic link in staged world rejected: `{path.name}`.")
                os.chown(path, 1000, 1000, follow_symlinks=False)

    @staticmethod
    async def _dokploy_action(session: aiohttp.ClientSession, action: str):
        base_url = os.environ.get("DOKPLOY_BASE_URL", "").rstrip("/")
        api_key = os.environ.get("DOKPLOY_API_KEY")
        container_id = os.environ.get("MINECRAFT_CONTAINER_ID")
        server_id = os.environ.get("MINECRAFT_SERVER_ID")
        if not base_url or not api_key or not container_id or not server_id:
            raise RestoreError(
                "DOKPLOY_BASE_URL, DOKPLOY_API_KEY, MINECRAFT_SERVER_ID and MINECRAFT_CONTAINER_ID must be configured."
            )
        endpoint = f"{base_url}/api/docker.{action}Container"
        async with session.post(
            endpoint,
            headers={"x-api-key": api_key},
            json={"containerId": container_id, "serverId": server_id},
        ) as response:
            body = await response.text()
            if response.status < 200 or response.status >= 300:
                raise RestoreError(f"Dokploy {action} failed (HTTP {response.status}): {body[:300]}")

    async def _update_status(self, message, embed, status):
        embed.description = status
        await message.edit(embed=embed)

    @commands.command(name="loadbackup")
    async def load_backup(self, ctx: commands.Context, *, name: str):
        """Safely replace the current Minecraft world from a ZIP backup."""
        embed = discord.Embed(title="Minecraft world restore", color=discord.Color.orange())
        embed.description = "Waiting for the restore lock..."
        message = await ctx.reply(embed=embed)

        async with RESTORE_LOCK:
            root = None
            staged_root = None
            world_moved = False
            archive_path = None
            world_path = None
            failure = None
            start_failure = None
            session = None
            outcome = None
            cancelled = False
            try:
                session = aiohttp.ClientSession()
                await self._dokploy_action(session, "stop")
                await self._update_status(message, embed, "Minecraft stopped. Validating configuration and backup...")
                root = self._server_root()
                backup = self._backup_path(root, name)
                world_path = root / "World"
                if world_path.is_symlink() or not world_path.is_dir():
                    raise RestoreError("The current `World` directory must exist and must not be a symlink.")
                timestamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
                archive_path = root / f"World.pre-restore-{timestamp}"
                if archive_path.exists() or archive_path.is_symlink():
                    raise RestoreError(f"Pre-restore destination already exists: `{archive_path.name}`.")
                with zipfile.ZipFile(backup) as archive:
                    members = self._validate_archive(archive)
                    await self._update_status(message, embed, "Backup verified. Extracting and validating world...")
                    staged_root = Path(tempfile.mkdtemp(prefix=".restore-", dir=root))
                    self._extract_world(archive, members, staged_root)
                staged_world = staged_root / "World"
                if not staged_world.is_dir() or not (staged_world / "level.dat").is_file():
                    raise RestoreError("The staged world is missing `World/level.dat`.")
                self._set_world_ownership(staged_world)
                await self._update_status(message, embed, "World staged. Archiving current world and installing backup...")
                world_path.rename(archive_path)
                world_moved = True
                try:
                    staged_world.rename(world_path)
                except Exception:
                    if not world_path.exists() and archive_path.exists():
                        archive_path.rename(world_path)
                        world_moved = False
                    raise
                world_moved = False
                embed.color = discord.Color.green()
                outcome = f"Restore completed successfully. Previous world archived as `{archive_path.name}`."
            except asyncio.CancelledError:
                failure = RestoreError("The restore command was cancelled.")
                outcome = f"Restore failed: {failure}"
                embed.color = discord.Color.red()
                cancelled = True
            except Exception as exc:
                failure = exc
                if world_moved and archive_path and world_path:
                    try:
                        if world_path.exists():
                            failed_install = root / f"World.failed-restore-{time.strftime('%Y%m%d-%H%M%S', time.gmtime())}"
                            if failed_install.exists():
                                failed_install = None
                            if failed_install:
                                world_path.rename(failed_install)
                        archive_path.rename(world_path)
                        world_moved = False
                    except Exception as rollback_exc:
                        failure = RestoreError(
                            f"{exc}. Rollback failed ({rollback_exc}); manual recovery is required. "
                            f"Original world remains at `{archive_path}`."
                        )
                embed.color = discord.Color.red()
                outcome = f"Restore failed: {failure}"
            finally:
                if session is None:
                    session = aiohttp.ClientSession()
                try:
                    await self._dokploy_action(session, "start")
                except Exception as exc:
                    start_failure = exc
                finally:
                    await session.close()
                    if staged_root is not None:
                        shutil.rmtree(staged_root, ignore_errors=True)
                if start_failure:
                    embed.color = discord.Color.red()
                    await self._update_status(
                        message, embed,
                        f"{outcome or 'Restore did not complete.'}\nMinecraft restart failed: {start_failure}. Manual recovery may be needed.",
                    )
                else:
                    embed.color = discord.Color.red() if failure else discord.Color.green()
                    await self._update_status(
                        message, embed,
                        f"{outcome or 'Restore did not complete.'}\nMinecraft started successfully.",
                    )
            if cancelled:
                raise asyncio.CancelledError()


async def setup(bot: commands.Bot):
    await bot.add_cog(Backups(bot))

