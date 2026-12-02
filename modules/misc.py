from discord.ext import commands
import time
import inspect
import textwrap
import discord
import os
import traceback
from contextlib import redirect_stdout
from io import StringIO

class Bot(commands.Cog):
	def __init__(self, bot):
		self.bot: commands.Bot = bot

	@commands.hybrid_command(name = "help", description = "Shows this message.")
	@commands.check_any()
	async def help(self, ctx: commands.Context) -> None:
		"""Shows this message."""
		embed = discord.Embed(
			title="Help",
			description="Here are all my commands:",
			color=discord.Color.blurple(),
		)
		for cog in self.bot.cogs:
			commands = self.bot.get_cog(cog).get_commands()
			commands = [command for command in commands if not command.hidden or not command]
			if commands:
				embed.add_field(
					name=cog,
					value="`" + "`, `".join([command.name for command in commands]) + "`",
					inline=False,
				)
		await ctx.reply(embed = embed)

	@commands.command()
	async def ping(self, ctx):
		t = time.monotonic()
		await ctx.typing()
		await ctx.send(embed = self.bot.embedify(discord.Colour.blurple(), f"Pong! {round((time.monotonic() - t) * 1000)}ms"))


	@commands.command(hidden = True)
	@commands.is_owner()
	async def reload(self, ctx, cmd):
		found = False
		for path, subdirs, files in os.walk("modules"):
			for name in files:
				if name.endswith(".py") and name[:-3] == cmd:
					name = os.path.join(name)[:-3]
					path = (os.path.join(path).replace("/", ".")).replace("\\", ".")
					filepath = path + "." + name
					try:
						await self.bot.reload_extension(filepath)
						await ctx.send("Reloaded: `" + filepath + "`")
						found = True
					except commands.ExtensionNotLoaded:
						await self.bot.load_extension(filepath)
						await ctx.send("Loaded: `" + filepath + "`")
						found = True
				else:
					continue

		if not found:
			await ctx.send("Extension `" + cmd + "` was not found!")

	@commands.command(hidden=True)
	@commands.is_owner()
	async def eval(self, ctx, *, body):
		env = {
			"ctx": ctx,
			"bot": self.bot,
			"channel": ctx.channel,
			"author": ctx.author,
			"guild": ctx.guild,
			"message": ctx.message,
			"source": inspect.getsource,
		}

		def cleanup_code(content):
			"""Automatically removes code blocks from the code."""
			# remove ```py\n```
			if content.startswith("```") and content.endswith("```"):
				return "\n".join(content.split("\n")[1:-1])

			# remove `foo`
			return content.strip("` \n")

		env.update(globals())

		body = cleanup_code(body)
		stdout = StringIO()
		err = out = None

		to_compile = f'async def func():\n{textwrap.indent(body, "  ")}'

		def paginate(text: str):
			"""Simple generator that paginates text."""
			last = 0
			pages = []
			for curr in range(0, len(text)):
				if curr % 1980 == 0:
					pages.append(text[last:curr])
					last = curr
					appd_index = curr
			if appd_index != len(text) - 1:
				pages.append(text[last:curr])
			return list(filter(lambda a: a != "", pages))

		try:
			exec(to_compile, env)
		except Exception as e:
			err = await ctx.send(f"```py\n{e.__class__.__name__}: {e}\n```")
			return await ctx.message.add_reaction("\u2049")

		func = env["func"]
		try:
			with redirect_stdout(stdout):
				ret = await func()

		except Exception as e:
			value = stdout.getvalue()
			err = await ctx.send(
				f'```py\n{value}{traceback.format_exc()[:1985] + "..."}\n```'
			)
		else:
			value = stdout.getvalue()
			if ret is None:
				if value:
					try:
						out = await ctx.send(f"```py\n{value}\n```")
					except:
						paginated_text = paginate(value)
						for page in paginated_text:
							if page == paginated_text[-1]:
								out = await ctx.send(f"```py\n{page}\n```")
								break
							await ctx.send(f"```py\n{page}\n```")
			else:
				try:
					out = await ctx.send(f"```py\n{value}{ret}\n```")

				except:
					paginated_text = paginate(f"{value}{ret}")
					for page in paginated_text:
						if page == paginated_text[-1]:
							out = await ctx.send(f"```py\n{page}\n```")
							break
						await ctx.send(f"```py\n{page}\n```")

		if out:
			await ctx.message.add_reaction("\u2705")  # tick
		elif err:
			await ctx.message.add_reaction("\u2049")  # x
		else:
			await ctx.message.add_reaction("\u2705")


async def setup(bot):
	await bot.add_cog(Bot(bot))