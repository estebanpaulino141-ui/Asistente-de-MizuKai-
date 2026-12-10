
import os
import random
import discord
from discord.ext import commands

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    print(f"MizuKai conectado como {bot.user}")

@bot.command()
async def hola(ctx):
    await ctx.send(f"¡Hola, {ctx.author.mention}! Soy MizuKai.")

@bot.command()
async def juego(ctx):
    opciones = ["Piedra", "Papel", "Tijera"]
    await ctx.send(f"Elegí: **{random.choice(opciones)}**")

token = os.getenv("DISCORD_TOKEN")

if not token:
    raise ValueError("Falta configurar DISCORD_TOKEN")

bot.run(token)
