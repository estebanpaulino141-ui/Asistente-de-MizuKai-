
import os
import random
import asyncio
import sqlite3
import discord
from discord.ext import commands
from google import genai

TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")

if not TOKEN or not GEMINI_KEY:
    raise ValueError("Faltan las claves de configuración")

# La base de datos estará en el almacenamiento persistente de FadeHost.
DB_PATH = "/data/mizuki_memory.db"
os.makedirs("/data", exist_ok=True)

def iniciar_base_datos():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS mensajes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario TEXT NOT NULL,
                rol TEXT NOT NULL,
                contenido TEXT NOT NULL
            )
        """)

def obtener_historial(usuario):
    with sqlite3.connect(DB_PATH) as conn:
        filas = conn.execute(
            """SELECT rol, contenido FROM mensajes
               WHERE usuario = ?
               ORDER BY id DESC LIMIT 12""",
            (usuario,)
        ).fetchall()

    return list(reversed(filas))

def guardar_mensaje(usuario, rol, contenido):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO mensajes (usuario, rol, contenido) VALUES (?, ?, ?)",
            (usuario, rol, contenido)
        )

def borrar_historial(usuario):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "DELETE FROM mensajes WHERE usuario = ?",
            (usuario,)
        )

iniciar_base_datos()

bot = commands.Bot(
    command_prefix="!",
    intents=discord.Intents.all()
)

ai = genai.Client(api_key=GEMINI_KEY)

PERSONALIDAD = """
Tu nombre es Mizuki.
Eres un asistente de Discord inteligente y amigable.
Hablas español de forma natural.
Tus respuestas son claras y no demasiado largas.
No inventes información cuando no estés seguro.
Recuerdas el contexto de las conversaciones que tienes guardadas.
"""

@bot.event
async def on_ready():
    print(f"Mizuki conectado como {bot.user}")

@bot.command()
async def hola(ctx):
    await ctx.send(f"¡Hola, {ctx.author.mention}! Soy Mizuki.")

@bot.command()
async def juego(ctx):
    opciones = ["Piedra", "Papel", "Tijera"]
    await ctx.send(f"Elegí: **{random.choice(opciones)}**")

@bot.command()
async def ia(ctx, *, mensaje):
    await ctx.typing()

    usuario = str(ctx.author.id)

    try:
        historial = await asyncio.to_thread(
            obtener_historial, usuario
        )

        prompt = PERSONALIDAD + "\n\n"

        for rol, contenido in historial:
            nombre = "Usuario" if rol == "user" else "Mizuki"
            prompt += f"{nombre}: {contenido}\n"

        prompt += f"Usuario: {mensaje}\nMizuki:"

        respuesta = await asyncio.to_thread(
            ai.models.generate_content,
            model="gemini-3.5-flash-lite",
            contents=prompt
        )

        texto = respuesta.text or "No pude generar una respuesta."

        # Guardar la conversación en la base de datos.
        await asyncio.to_thread(
            guardar_mensaje, usuario, "user", mensaje
        )
        await asyncio.to_thread(
            guardar_mensaje, usuario, "assistant", texto
        )

        for inicio in range(0, len(texto), 1900):
            await ctx.send(texto[inicio:inicio + 1900])

    except Exception as error:
        print(f"Error de Mizuki: {error}")
        await ctx.send("Tuve un problema al pensar. Inténtalo de nuevo.")

@bot.command()
async def borrarmemoria(ctx, confirmacion=""):
    if confirmacion.lower() != "confirmar":
        await ctx.send(
            "¿Quieres borrar tu historial guardado? "
            "Escribe `!borrarmemoria confirmar` para hacerlo."
        )
        return

    usuario = str(ctx.author.id)

    await asyncio.to_thread(borrar_historial, usuario)

    await ctx.send("Tu historial guardado ha sido borrado.")

bot.run(TOKEN)
