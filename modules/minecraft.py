import asyncio
import os
import re

import discord
from discord.ext import commands
from mcrcon import MCRcon


class RconClient:
    """Small async adapter for the synchronous mcrcon client."""

    def __init__(self) -> None:
        self.host = os.getenv("RCON_HOST", "127.0.0.1")
        self.port = int(os.getenv("RCON_PORT", "25575"))
        self.password = os.getenv("RCON_PASSWORD", "")

    async def command(self, command: str) -> str:
        if not self.password:
            raise RuntimeError("RCON_PASSWORD is not configured.")

        def execute() -> str:
            with MCRcon(self.host, self.password, port=self.port) as client:
                return client.command(command)

        return await asyncio.to_thread(execute)


class BurnTickView(discord.ui.View):
    def __init__(self, cog: "Minecraft") -> None:
        super().__init__(timeout=180)
        self.cog = cog
        self.toggle_button = discord.ui.Button(label="Loading…", style=discord.ButtonStyle.primary, disabled=True)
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

    async def read_do_fire_tick(self) -> bool:
        response = await self.rcon.command("gamerule doFireTick")
        match = re.search(r"\b(true|false)\b", response, re.IGNORECASE)
        if not match:
            raise RuntimeError(f"Unexpected response to gamerule query: {response or '(empty)'}")
        return match.group(1).lower() == "true"

    @staticmethod
    def make_embed(enabled: bool) -> discord.Embed:
        return discord.Embed(
            title="Minecraft burntick",
            description=f"`doFireTick` (fire/lava ticks) is **{'ON' if enabled else 'OFF'}**.",
            color=discord.Color.green() if enabled else discord.Color.orange(),
        )

    def make_view(self, enabled: bool) -> BurnTickView:
        view = BurnTickView(self)
        view.toggle_button.label = f"Turn {'OFF' if enabled else 'ON'}"
        view.toggle_button.disabled = False
        return view

    @commands.command(name="burntick")
    async def burntick(self, ctx: commands.Context) -> None:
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
