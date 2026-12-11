
import os
import re
import random
import asyncio
import sqlite3
import json
import zipfile
import discord

from pathlib import Path
from datetime import datetime
from discord.ext import commands
from google import genai


# ==========================================
# CONFIGURACION
# ==========================================

TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")

if not TOKEN or not GEMINI_KEY:
    raise ValueError("Faltan las claves de configuración")

MODEL = "gemini-3.5-flash-lite"

# ==========================================
# RUTAS Y ALMACENAMIENTO
# ==========================================

DATA_PATH = Path("/data")
DATA_PATH.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_PATH / "mizuki_memory.db"

PROJECTS_PATH = DATA_PATH / "proyectos"
PROJECTS_PATH.mkdir(parents=True, exist_ok=True)


# ==========================================
# MEMORIA PERMANENTE
# ==========================================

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
            """
            SELECT rol, contenido FROM mensajes
            WHERE usuario = ?
            ORDER BY id DESC LIMIT 12
            """,
            (usuario,)
        ).fetchall()

    return list(reversed(filas))


def guardar_mensaje(usuario, rol, contenido):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO mensajes (usuario, rol, contenido)
            VALUES (?, ?, ?)
            """,
            (usuario, rol, contenido)
        )


def borrar_historial(usuario):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "DELETE FROM mensajes WHERE usuario = ?",
            (usuario,)
        )


iniciar_base_datos()


# ==========================================
# DISCORD Y GEMINI
# ==========================================

intents = discord.Intents.all()

bot = commands.Bot(
    command_prefix="!",
    intents=intents
)

ai = genai.Client(api_key=GEMINI_KEY)


# ==========================================
# PERSONALIDAD DE MIZUKI
# ==========================================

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


# ==========================================
# FUNCION PRINCIPAL DE IA
# ==========================================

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
            model=MODEL,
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
        await ctx.send(
            "Tuve un problema al pensar. Inténtalo de nuevo."
        )


# ==========================================
# CONVERSACION SIN COMANDOS
# ==========================================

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


# ==========================================
# COMANDOS ORIGINALES
# ==========================================

@bot.command()
async def hola(ctx):
    await ctx.send(
        f"¡Hola, {ctx.author.mention}! Soy Mizuki."
    )


@bot.command()
async def juego(ctx):
    opciones = ["Piedra", "Papel", "Tijera"]
    await ctx.send(
        f"Elegí: **{random.choice(opciones)}**"
    )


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

    await ctx.send(
        "Tu historial guardado ha sido borrado."
    )


# ==========================================
# MOTOR DE CREACION DE PROYECTOS
# ==========================================

def limpiar_nombre(nombre):
    nombre = re.sub(
        r"[^a-zA-Z0-9_-]",
        "_",
        str(nombre)
    )

    return nombre[:40] or "Proyecto_Mizuki"


def extraer_json(texto):
    texto = texto.strip()

    texto = re.sub(
        r"^```(?:json)?\s*",
        "",
        texto
    )

    texto = re.sub(
        r"\s*```$",
        "",
        texto
    )

    inicio = texto.find("{")
    final = texto.rfind("}")

    if inicio == -1 or final == -1:
        raise ValueError(
            "La IA no devolvió un JSON válido."
        )

    datos = json.loads(texto[inicio:final + 1])

    if not isinstance(datos, dict):
        raise ValueError("Formato de proyecto incorrecto.")

    return datos


def generar_archivos(tipo, descripcion):

    if tipo == "android":
        instrucciones = """
Crea una aplicación Android nativa usando Kotlin
y Jetpack Compose.

Incluye:
- settings.gradle.kts
- build.gradle.kts
- app/build.gradle.kts
- AndroidManifest.xml
- MainActivity.kt
- Todos los archivos necesarios.
- README.md con instrucciones de compilación.

La aplicación debe implementar las funciones solicitadas.
Utiliza dependencias compatibles entre sí.
"""

    elif tipo == "2d":
        instrucciones = """
Crea un videojuego 2D completo usando Godot 4.

Incluye:
- project.godot
- Escena principal .tscn
- Scripts GDScript.
- Escenas adicionales necesarias.
- Menú o interfaz cuando corresponda.
- README.md con instrucciones.

El juego debe tener mecánicas funcionales.
"""

    elif tipo == "3d":
        instrucciones = """
Crea un videojuego 3D usando Godot 4.

Incluye:
- project.godot
- Escena 3D principal .tscn
- Scripts GDScript.
- Cámara e iluminación.
- Escenario y elementos necesarios.
- README.md con instrucciones.

El juego debe tener mecánicas funcionales.
"""

    else:
        raise ValueError("Tipo de proyecto desconocido.")

    prompt = f"""
Eres el motor de programación de Mizuki.

Debes crear un proyecto organizado y funcional.

TIPO DE PROYECTO:
{tipo}

DESCRIPCIÓN DEL USUARIO:
{descripcion}

INSTRUCCIONES:
{instrucciones}

REGLAS OBLIGATORIAS:
1. Devuelve exclusivamente JSON válido.
2. No utilices Markdown.
3. Incluye la ruta y contenido completo de cada archivo.
4. No generes rutas absolutas.
5. No utilices rutas que contengan '..'.
6. No generes archivos binarios.
7. No incluyas contraseñas ni claves API.
8. No incluyas dependencias innecesarias.
9. Mantén los archivos organizados.
10. Incluye todos los archivos esenciales.

FORMATO DE RESPUESTA:

{{
  "project_name": "NombreDelProyecto",
  "files": [
    {{
      "path": "README.md",
      "content": "Contenido completo del archivo"
    }}
  ]
}}
"""

    respuesta = ai.models.generate_content(
        model=MODEL,
        contents=prompt
    )

    if not respuesta.text:
        raise ValueError("Gemini no devolvió contenido.")

    return extraer_json(respuesta.text)


# ==========================================
# GUARDAR Y COMPRIMIR PROYECTOS
# ==========================================

def guardar_proyecto(datos, usuario):

    nombre = limpiar_nombre(
        datos.get("project_name", "Proyecto_Mizuki")
    )

    archivos = datos.get("files", [])

    if not isinstance(archivos, list) or not archivos:
        raise ValueError("El proyecto no contiene archivos.")

    if len(archivos) > 30:
        raise ValueError("Demasiados archivos generados.")

    fecha = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    carpeta = PROJECTS_PATH / (
        f"{usuario}_{nombre}_{fecha}"
    )

    carpeta.mkdir(parents=True, exist_ok=False)

    total = 0
    rutas_guardadas = set()

    for archivo in archivos:

        if not isinstance(archivo, dict):
            raise ValueError("Archivo generado incorrectamente.")

        ruta_original = archivo.get("path", "")
        contenido = archivo.get("content", "")

        if not isinstance(ruta_original, str):
            raise ValueError("Ruta de archivo inválida.")

        if not isinstance(contenido, str):
            raise ValueError("Contenido de archivo inválido.")

        ruta = Path(ruta_original)

        if (
            not ruta_original
            or ruta.is_absolute()
            or ".." in ruta.parts
            or "\\" in ruta_original
            or ":" in ruta_original
            or not ruta.parts
        ):
            raise ValueError("Ruta de archivo no permitida.")

        if ruta_original in rutas_guardadas:
            raise ValueError("Hay archivos duplicados.")

        rutas_guardadas.add(ruta_original)

        total += len(contenido.encode("utf-8"))

        if total > 2_000_000:
            raise ValueError(
                "El proyecto supera el límite de tamaño."
            )

        destino = carpeta.joinpath(*ruta.parts)

        destino.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        destino.write_text(
            contenido,
            encoding="utf-8"
        )

    zip_path = PROJECTS_PATH / (
        f"{usuario}_{nombre}_{fecha}.zip"
    )

    with zipfile.ZipFile(
        zip_path,
        "w",
        zipfile.ZIP_DEFLATED
    ) as zip_file:

        for archivo in carpeta.rglob("*"):

            if archivo.is_file():
                zip_file.write(
                    archivo,
                    archivo.relative_to(carpeta)
                )

    return zip_path, len(rutas_guardadas)


# ==========================================
# COMANDOS DE CREACION DE PROYECTOS
# ==========================================

async def crear_proyecto(ctx, tipo, descripcion):

    mensaje = await ctx.send(
        "🛠️ Mizuki está creando tu proyecto. "
        "Esto puede tardar un poco..."
    )

    try:

        datos = await asyncio.to_thread(
            generar_archivos,
            tipo,
            descripcion
        )

        zip_path, cantidad = await asyncio.to_thread(
            guardar_proyecto,
            datos,
            ctx.author.id
        )

        limite = (
            ctx.guild.filesize_limit
            if ctx.guild
            else 8_000_000
        )

        if zip_path.stat().st_size > limite:
            await mensaje.edit(
                content=(
                    "⚠️ El proyecto se creó, pero el ZIP "
                    "supera el límite de archivos de Discord."
                )
            )
            return

        nombre = datos.get(
            "project_name",
            "Proyecto Mizuki"
        )

        await mensaje.edit(
            content=f"✅ Proyecto creado: **{nombre}**"
        )

        await ctx.send(
            f"📦 Archivos generados: **{cantidad}**",
            file=discord.File(
                str(zip_path),
                filename=zip_path.name
            )
        )

    except Exception as error:

        print(
            f"Error creando proyecto: {error}"
        )

        await mensaje.edit(
            content=(
                "❌ No pude completar el proyecto. "
                "Puede que la IA haya generado un formato "
                "incorrecto o que el servicio haya fallado."
            )
        )


# ==========================================
# COMANDO PARA CREAR APPS ANDROID
# ==========================================

@bot.command()
async def crearapp(ctx, *, descripcion):

    await crear_proyecto(
        ctx,
        "android",
        descripcion
    )


# ==========================================
# COMANDO PARA CREAR VIDEOJUEGOS
# ==========================================

@bot.command()
async def creajuego(
    ctx,
    tipo="2d",
    *,
    descripcion
):

    tipo = tipo.lower()

    if tipo not in ("2d", "3d"):

        await ctx.send(
            "Usa:\n"
            "`!creajuego 2d descripción`\n"
            "`!creajuego 3d descripción`"
        )

        return

    await crear_proyecto(
        ctx,
        tipo,
        descripcion
    )


# ==========================================
# INICIAR BOT
# ==========================================

@bot.command()
async def prueba(ctx):
    await ctx.send("¡El sistema de comandos funciona!")bot.run(TOKEN)
    
