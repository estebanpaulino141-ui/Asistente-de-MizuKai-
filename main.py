
import os
import random
import asyncio
import discord
from discord.ext import commands
from google import genai

# Configuración
TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")

if not TOKEN or not GEMINI_KEY:
    raise ValueError("Faltan las claves de configuración")

bot = commands.Bot(command_prefix="!", intents=discord.Intents.all())
ai = genai.Client(api_key=GEMINI_KEY)

# Memoria temporal por usuario
memoria = {}

PERSONALIDAD = """
Tu nombre es MizuKai.
Eres un asistente de Discord inteligente, amigable,
con personalidad propia y sentido del humor.
Hablas español de forma natural.
Tus respuestas son claras y no demasiado largas.
No inventes información cuando no estés seguro.
"""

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

@bot.command()
async def ia(ctx, *, mensaje):
    await ctx.typing()

    usuario = str(ctx.author.id)
    historial = memoria.get(usuario, [])

    prompt = PERSONALIDAD + "\n\n"
    for entrada, respuesta in historial:
        prompt += f"Usuario: {entrada}\nMizuKai: {respuesta}\n"

    prompt += f"Usuario: {mensaje}\nMizuKai:"

    try:
        respuesta = await asyncio.to_thread(
            ai.models.generate_content,
            model="gemini-3.5-flash-lite",
            contents=prompt
        )

        texto = respuesta.text or "No pude generar una respuesta."

        historial.append((mensaje, texto))
        memoria[usuario] = historial[-6:]

        for inicio in range(0, len(texto), 1900):
            await ctx.send(texto[inicio:inicio + 1900])

    except Exception as error:
        print(f"Error de Gemini: {error}")
        await ctx.send("Tuve un problema al pensar. Inténtalo de nuevo.")

bot.run(TOKEN)
