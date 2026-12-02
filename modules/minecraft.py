from discord.ext import commands

class Miencraft(commands.Cog):
    def __init__(self, bot):
        self.bot: commands.Bot = bot


async def setup(bot: commands.Bot):
    await bot.add_cog(Miencraft(bot))