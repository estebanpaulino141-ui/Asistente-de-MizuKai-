
import os
import re
import random
import asyncio
import sqlite3
import discord
from discord.ext import commands
from google import genai

# CONFIGURACION
TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")

if not TOKEN or not GEMINI_KEY:
    raise ValueError("Faltan las claves de configuración")

# MEMORIA PERMANENTE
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
            """INSERT INTO mensajes
               (usuario, rol, contenido)
               VALUES (?, ?, ?)""",
            (usuario, rol, contenido)
        )


def borrar_historial(usuario):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "DELETE FROM mensajes WHERE usuario = ?",
            (usuario,)
        )


iniciar_base_datos()

# DISCORD
intents = discord.Intents.all()

bot = commands.Bot(
    command_prefix="!",
    intents=intents
)

ai = genai.Client(api_key=GEMINI_KEY)

# PERSONALIDAD
PERSONALIDAD = """
Tu nombre es Mizuki.
Eres un asistente inteligente y amigable.
Hablas español de forma natural.
Tienes personalidad propia y sentido del humor.
Tus respuestas son claras y naturales.
No inventes información cuando no estés seguro.
Utiliza el historial disponible para recordar conversaciones.
"""


@bot.event
async def on_ready():
    print(f"Mizuki conectado como {bot.user}")


# FUNCION PRINCIPAL DE IA
async def responder(ctx, mensaje):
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


# CONVERSACION SIN COMANDOS
@bot.event
async def on_message(message):
    if message.author.bot:
        return

    contenido = message.content.strip()

    coincidencia = re.match(
        r"^mizuki\b[\s,:.!?;-]*",
        contenido,
        re.IGNORECASE
    )

    if coincidencia:
        mensaje = contenido[coincidencia.end():].strip()

        if mensaje:
            ctx = await bot.get_context(message)
            await responder(ctx, mensaje)

    await bot.process_commands(message)


# COMANDOS
@bot.command()
async def hola(ctx):
    await ctx.send(f"¡Hola, {ctx.author.mention}! Soy Mizuki.")


@bot.command()
async def juego(ctx):
    opciones = ["Piedra", "Papel", "Tijera"]
    await ctx.send(f"Elegí: **{random.choice(opciones)}**")


@bot.command()
async def ia(ctx, *, mensaje):
    await responder(ctx, mensaje)


@bot.command()
async def borrarmemoria(ctx, confirmacion=""):
    if confirmacion.lower() != "confirmar":
        await ctx.send(
            "¿Quieres borrar tu historial? "
            "Escribe !borrarmemoria confirmar"
        )
        return

    usuario = str(ctx.author.id)

    await asyncio.to_thread(
        borrar_historial, usuario
    )

    await ctx.send("Tu historial guardado ha sido borrado.")


bot.run(TOKEN)
        
