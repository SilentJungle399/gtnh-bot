import asyncio
import logging
import os
import re
import struct

import discord
from discord.ext import commands


# Add shortcuts here: exact chat text -> Minecraft command sent through RCON.
MESSAGE_SHORTCUTS = {
    "day": "time set 400",
}


class RconClient:
    """Async Minecraft RCON client."""

    def __init__(self) -> None:
        self.host = os.getenv("RCON_HOST", "127.0.0.1")
        self.port = int(os.getenv("RCON_PORT", "25575"))
        self.password = os.getenv("RCON_PASSWORD", "")
        self.mc_channel_id = 1038884541768671333
        self._request_id = 0
        self._lock = asyncio.Lock()

    async def command(self, command: str) -> str:
        if not self.password:
            raise RuntimeError("RCON_PASSWORD is not configured.")

        async with self._lock:
            reader = writer = None
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port), timeout=10
                )
                self._request_id += 1
                request_id = self._request_id
                await self._write_packet(writer, request_id, 3, self.password)
                auth_id, _, _ = await self._read_packet(reader)
                if auth_id == -1:
                    raise RuntimeError("RCON authentication failed; check RCON_PASSWORD.")
                if auth_id != request_id:
                    raise RuntimeError("Unexpected RCON authentication response.")

                await self._write_packet(writer, request_id, 2, command)
                response_id, _, response = await self._read_packet(reader)
                if response_id != request_id:
                    raise RuntimeError("Unexpected RCON command response.")
                return response
            except asyncio.TimeoutError as error:
                raise RuntimeError("RCON request timed out.") from error
            finally:
                if writer is not None:
                    writer.close()
                    await writer.wait_closed()

    @staticmethod
    async def _write_packet(
        writer: asyncio.StreamWriter, request_id: int, packet_type: int, body: str
    ) -> None:
        payload = (
            struct.pack("<ii", request_id, packet_type)
            + body.encode("utf-8")
            + b"\x00\x00"
        )
        writer.write(struct.pack("<i", len(payload)) + payload)
        await asyncio.wait_for(writer.drain(), timeout=10)

    @staticmethod
    async def _read_packet(reader: asyncio.StreamReader) -> tuple[int, int, str]:
        length = struct.unpack("<i", await asyncio.wait_for(reader.readexactly(4), timeout=10))[0]
        if length < 10 or length > 4096:
            raise RuntimeError(f"Invalid RCON packet length: {length}.")
        packet = await asyncio.wait_for(reader.readexactly(length), timeout=10)
        request_id, packet_type = struct.unpack("<ii", packet[:8])
        if packet[-2:] != b"\x00\x00":
            raise RuntimeError("Invalid RCON packet terminator.")
        return request_id, packet_type, packet[8:-2].decode("utf-8", errors="replace")


class FireTickView(discord.ui.View):
    def __init__(self, cog: "Minecraft") -> None:
        super().__init__(timeout=180)
        self.cog = cog
        self.toggle_button = discord.ui.Button(
            label="Loading...", style=discord.ButtonStyle.primary, disabled=True
        )
        self.toggle_button.callback = self.toggle
        self.add_item(self.toggle_button)

    async def toggle(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        async with self.cog.toggle_lock:
            try:
                current = await self.cog.read_do_fire_tick()
                await self.cog.rcon.command(f"gamerule doFireTick {str(not current).lower()}")
                updated = await self.cog.read_do_fire_tick()
                if updated == current:
                    raise RuntimeError("The server did not change doFireTick.")
                self.toggle_button.label = f"Turn {'OFF' if updated else 'ON'}"
                self.toggle_button.disabled = False
                await interaction.message.edit(
                    embed=self.cog.make_embed(updated),
                    view=self,
                )
            except Exception as error:
                await interaction.followup.send(f"Could not toggle doFireTick: {error}", ephemeral=True)

    async def on_timeout(self) -> None:
        for item in self.children:
            if isinstance(item, discord.ui.Button):
                item.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


class Minecraft(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.rcon = RconClient()
        self.toggle_lock = asyncio.Lock()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.channel.id != self.rcon.mc_channel_id:
            return
        if self.bot.user is None or message.author.id != self.bot.user.id:
            return

        match = re.fullmatch(r"\*\*<([^>\r\n]+)>\*\* (.*)", message.content)
        if match is None:
            return

        username, shortcut = match.groups()
        command = MESSAGE_SHORTCUTS.get(shortcut)
        if command is None:
            return

        try:
            await self.rcon.command(command)
        except Exception:
            logging.exception("Failed to run Minecraft message shortcut %r.", shortcut)
            return

        try:
            await message.channel.send(f"**{username}** ran `{command}`")
        except discord.HTTPException:
            logging.exception("RCON shortcut ran, but its confirmation could not be sent.")

    async def read_do_fire_tick(self) -> bool:
        response = await self.rcon.command("gamerule doFireTick")
        match = re.search(r"\b(true|false)\b", response, re.IGNORECASE)
        if not match:
            raise RuntimeError(f"Unexpected response to gamerule query: {response or '(empty)'}")
        return match.group(1).lower() == "true"

    @staticmethod
    def make_embed(enabled: bool) -> discord.Embed:
        return discord.Embed(
            title="Minecraft firetick",
            description=f"`doFireTick` (fire/lava ticks) is **{'ON' if enabled else 'OFF'}**.",
            color=discord.Color.green() if enabled else discord.Color.orange(),
        )

    def make_view(self, enabled: bool) -> FireTickView:
        view = FireTickView(self)
        view.toggle_button.label = f"Turn {'OFF' if enabled else 'ON'}"
        view.toggle_button.disabled = False
        return view

    @commands.command(name="rcon")
    async def rcon_command(self, ctx: commands.Context, *, command: str) -> None:
        """Run a Minecraft command through RCON and show its response."""
        command = command.lstrip().lstrip("/").strip()
        if not command:
            await ctx.reply("Provide a Minecraft command to run.")
            return

        embed = discord.Embed(
            description=f"```bash\n> {command}\n```",
            color=discord.Color.blurple(),
        )
        embed.set_author(
            name=ctx.author.display_name,
            icon_url=ctx.author.display_avatar.url,
        )
        message = await ctx.reply(embed=embed)

        try:
            response = await self.rcon.command(command)
            output = response or "(no response)"
        except Exception as error:
            output = f"Error: {error}"

        # Keep the terminal transcript inside Discord's embed description limit.
        transcript = f"> {command}\n{output}"
        if len(transcript) > 4088:
            transcript = transcript[:4085] + "..."
        embed.description = f"```\n{transcript}\n```"
        await message.edit(embed=embed)

    @commands.command(name="firetick")
    async def firetick(self, ctx: commands.Context) -> None:
        """Show current doFireTick state and a button to toggle it."""
        try:
            enabled = await self.read_do_fire_tick()
            view = self.make_view(enabled)
            message = await ctx.reply(embed=self.make_embed(enabled), view=view)
            view.message = message
        except Exception as error:
            await ctx.reply(f"Could not read doFireTick from the Minecraft server: {error}")


async def setup(bot: commands.Bot):
    await bot.add_cog(Minecraft(bot))
