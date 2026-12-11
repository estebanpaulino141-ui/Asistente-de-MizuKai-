import os
import re
import json
import random
import asyncio
import sqlite3
import zipfile
import discord

from pathlib import Path
from datetime import datetime
from discord.ext import commands
from google import genai
from xml.etree import ElementTree as ET


# ==========================================
# 1. CONFIGURACION
# ==========================================

TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")

if not TOKEN or not GEMINI_KEY:
    raise ValueError("Faltan DISCORD_TOKEN o GEMINI_API_KEY.")

MODEL = "gemini-3.5-flash-lite"

DATA_PATH = Path("/data")
DATA_PATH.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_PATH / "mizuki_memory.db"
PROJECTS_PATH = DATA_PATH / "proyectos"
PROJECTS_PATH.mkdir(parents=True, exist_ok=True)

MAX_PROJECT_FILES = 40
MAX_PROJECT_BYTES = 3_000_000


# ==========================================
# 2. MEMORIA SQLITE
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
        filas = conn.execute("""
            SELECT rol, contenido
            FROM mensajes
            WHERE usuario = ?
            ORDER BY id DESC
            LIMIT 12
        """, (usuario,)).fetchall()
    return list(reversed(filas))


def guardar_mensaje(usuario, rol, contenido):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            INSERT INTO mensajes (usuario, rol, contenido)
            VALUES (?, ?, ?)
        """, (usuario, rol, contenido))


def borrar_historial(usuario):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "DELETE FROM mensajes WHERE usuario = ?",
            (usuario,)
        )


iniciar_base_datos()


# ==========================================
# 3. DISCORD Y GEMINI
# ==========================================

intents = discord.Intents.all()

bot = commands.Bot(
    command_prefix="!",
    intents=intents
)

ai = genai.Client(api_key=GEMINI_KEY)


# ==========================================
# 4. PERSONALIDAD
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
    print("Motor de proyectos mejorado y listo.")


# ==========================================
# 5. CONVERSACION CON GEMINI
# ==========================================

async def responder(ctx, mensaje):
    async with ctx.typing():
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
# 6. MENSAJES SIN COMANDOS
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
# 7. COMANDOS ORIGINALES
# ==========================================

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

    await asyncio.to_thread(
        borrar_historial, str(ctx.author.id)
    )
    await ctx.send("Tu historial guardado ha sido borrado.")


# ==========================================
# 8. MOTOR GENERADOR DE PROYECTOS
# ==========================================

def limpiar_nombre(nombre):
    nombre = re.sub(r"[^a-zA-Z0-9_-]", "_", str(nombre))
    return nombre[:40] or "Proyecto_Mizuki"


def extraer_json(texto):
    texto = texto.strip()
    texto = re.sub(r"^```(?:json)?\s*", "", texto)
    texto = re.sub(r"\s*```$", "", texto)

    inicio = texto.find("{")
    final = texto.rfind("}")

    if inicio < 0 or final < 0:
        raise ValueError("Gemini no devolvió JSON válido.")

    datos = json.loads(texto[inicio:final + 1])
    if not isinstance(datos, dict):
        raise ValueError("La respuesta del generador no es un objeto JSON.")
    return datos


def instrucciones_proyecto(tipo, descripcion):
    if tipo == "android":
        return """
Genera una aplicación Android NATIVA completa con Kotlin y Jetpack Compose.
El proyecto debe abrirse en Android Studio y poder compilarse con Gradle.

Archivos mínimos:
- settings.gradle.kts
- build.gradle.kts
- gradle.properties
- app/build.gradle.kts
- app/src/main/AndroidManifest.xml
- app/src/main/java/com/mizuki/app/MainActivity.kt
- app/src/main/res/values/strings.xml
- app/src/main/res/values/themes.xml
- app/proguard-rules.pro
- README.md

Reglas Android:
- Usa namespace y applicationId: com.mizuki.app
- Usa una configuración coherente de Android Gradle Plugin, Kotlin y Compose.
- Usa compileSdk 35, minSdk 23 y targetSdk 35.
- No declares iconos mipmap si no proporcionas esos recursos.
- No hagas referencia a archivos que no incluyas.
- Incluye imports completos y código Kotlin compilable.
- No uses APIs inexistentes ni pseudocódigo.
- No dejes botones decorativos sin acción.
- Implementa todas las funciones que el usuario solicite.
- Para una calculadora, implementa operaciones reales, decimales,
  precedencia matemática, paréntesis, porcentaje, borrar y resultado.
- Si una función no puede implementarse, explícalo en README; no simules que funciona.
- Incluye instrucciones para abrir y compilar el proyecto.
"""

    elif tipo == "2d":
        return """
Genera un videojuego 2D completo para Godot 4.
Incluye project.godot, escenas .tscn, scripts GDScript y README.md.
Los nodos, rutas de escenas y nombres de scripts deben coincidir.
Incluye controles y mecánicas funcionales. No uses pseudocódigo.
"""

    elif tipo == "3d":
        return """
Genera un videojuego 3D completo para Godot 4.
Incluye project.godot, escena principal, scripts GDScript y README.md.
Los nodos, rutas de escenas y nombres de scripts deben coincidir.
Incluye cámara, iluminación, controles y mecánicas funcionales.
No uses pseudocódigo.
"""

    raise ValueError("Tipo de proyecto desconocido.")


def generar_archivos(tipo, descripcion):
    instrucciones = instrucciones_proyecto(tipo, descripcion)

    prompt = f"""
Eres el motor de desarrollo de software de Mizuki.
Crea un proyecto real, coherente, completo y organizado.

TIPO:
{tipo}

SOLICITUD:
{descripcion}

REQUISITOS:
{instrucciones}

REGLAS DE SALIDA:
1. Devuelve exclusivamente JSON válido, sin Markdown.
2. Formato exacto:
{{
  "project_name": "NombreProyecto",
  "files": [
    {{"path": "README.md", "content": "texto completo"}}
  ]
}}
3. Cada archivo debe contener su contenido completo.
4. No uses rutas absolutas, '..', rutas de Windows ni archivos binarios.
5. No incluyas tokens, contraseñas ni claves API.
6. No omitas archivos necesarios para resumir la respuesta.
7. No escribas comentarios que sustituyan implementaciones.
8. No crees botones que no hagan nada.
9. Revisa mentalmente que imports, paquetes, recursos y rutas coincidan.
10. El proyecto debe corresponder exactamente a la solicitud del usuario.
"""

    respuesta = ai.models.generate_content(
        model=MODEL,
        contents=prompt
    )

    if not respuesta.text:
        raise ValueError("Gemini devolvió una respuesta vacía.")

    return extraer_json(respuesta.text)


# ==========================================
# 9. VALIDACION Y REPARACION ANDROID
# ==========================================

def validar_y_completar_android(carpeta):
    """
    Comprueba los archivos Android mínimos y corrige referencias
    comunes a recursos que no existen. No sustituye una compilación real.
    """
    requeridos = [
        "settings.gradle.kts",
        "build.gradle.kts",
        "gradle.properties",
        "app/build.gradle.kts",
        "app/src/main/AndroidManifest.xml",
        "app/src/main/java/com/mizuki/app/MainActivity.kt"
    ]

    faltantes = [
        archivo for archivo in requeridos
        if not (carpeta / archivo).is_file()
    ]

    if faltantes:
        raise ValueError(
            "El proyecto Android está incompleto. Faltan: "
            + ", ".join(faltantes)
        )

    # Gradle properties comunes para proyectos AndroidX y memoria Gradle.
    gradle_props = carpeta / "gradle.properties"
    contenido_props = gradle_props.read_text(encoding="utf-8")
    if "android.useAndroidX=true" not in contenido_props:
        contenido_props += "\nandroid.useAndroidX=true\n"
    if "org.gradle.jvmargs=" not in contenido_props:
        contenido_props += (
            "\norg.gradle.jvmargs=-Xmx2g -Dfile.encoding=UTF-8\n"
        )
    gradle_props.write_text(contenido_props, encoding="utf-8")

    # Archivo ProGuard vacío si el proyecto lo requiere.
    proguard = carpeta / "app/proguard-rules.pro"
    if not proguard.exists():
        proguard.write_text("# Reglas ProGuard del proyecto.\n", encoding="utf-8")

    # Corrige iconos declarados en el Manifest que no existen.
    manifest = carpeta / "app/src/main/AndroidManifest.xml"
    try:
        tree = ET.parse(manifest)
        root = tree.getroot()
        android_ns = "{http://schemas.android.com/apk/res/android}"

        app = root.find("application")
        if app is not None:
            for attr in ("icon", "roundIcon"):
                valor = app.attrib.get(android_ns + attr, "")
                if valor.startswith("@mipmap/") or valor.startswith("@drawable/"):
                    recurso = valor.split("/", 1)[1]
                    encontrados = list(
                        (carpeta / "app/src/main/res").glob(f"*/{recurso}.*")
                    )
                    if not encontrados:
                        del app.attrib[android_ns + attr]

        tree.write(
            manifest,
            encoding="utf-8",
            xml_declaration=True
        )
    except ET.ParseError as error:
        raise ValueError(f"AndroidManifest.xml no es XML válido: {error}")

    # Crea recursos básicos solo si faltan.
    values = carpeta / "app/src/main/res/values"
    values.mkdir(parents=True, exist_ok=True)

    strings = values / "strings.xml"
    if not strings.exists():
        strings.write_text(
            """<resources>
    <string name="app_name">Aplicación Mizuki</string>
</resources>
""",
            encoding="utf-8"
        )

    themes = values / "themes.xml"
    if not themes.exists():
        themes.write_text(
            """<resources>
    <style name="Theme.Mizuki" parent="android:style/Theme.Material.Light.NoActionBar" />
</resources>
""",
            encoding="utf-8"
        )

    # Revisa que exista al menos un archivo Kotlin.
    kotlin_files = list(
        (carpeta / "app/src/main/java").rglob("*.kt")
    )
    if not kotlin_files:
        raise ValueError("No se encontró ningún archivo Kotlin.")

    return True


# ==========================================
# 10. GUARDAR Y COMPRIMIR PROYECTOS
# ==========================================

def guardar_proyecto(datos, usuario, tipo):
    nombre = limpiar_nombre(
        datos.get("project_name", "Proyecto_Mizuki")
    )

    archivos = datos.get("files", [])

    if not isinstance(archivos, list) or not archivos:
        raise ValueError("El proyecto no contiene archivos.")

    if len(archivos) > MAX_PROJECT_FILES:
        raise ValueError("El proyecto contiene demasiados archivos.")

    fecha = datetime.now().strftime("%Y%m%d_%H%M%S")
    carpeta = PROJECTS_PATH / f"{usuario}_{nombre}_{fecha}"
    zip_path = PROJECTS_PATH / f"{usuario}_{nombre}_{fecha}.zip"

    carpeta.mkdir(parents=True, exist_ok=False)

    total = 0
    rutas = set()

    try:
        for archivo in archivos:
            if not isinstance(archivo, dict):
                raise ValueError("Un archivo generado tiene formato incorrecto.")

            ruta_original = archivo.get("path", "")
            contenido = archivo.get("content", "")

            if not isinstance(ruta_original, str) or not isinstance(contenido, str):
                raise ValueError("Ruta o contenido de archivo inválido.")

            ruta = Path(ruta_original)

            if (
                not ruta_original
                or ruta.is_absolute()
                or ".." in ruta.parts
                or "\\" in ruta_original
                or ":" in ruta_original
                or not ruta.parts
            ):
                raise ValueError("Se detectó una ruta de archivo no permitida.")

            if ruta_original in rutas:
                raise ValueError(f"Archivo duplicado: {ruta_original}")

            rutas.add(ruta_original)
            total += len(contenido.encode("utf-8"))

            if total > MAX_PROJECT_BYTES:
                raise ValueError("El proyecto supera el límite de tamaño.")

            destino = carpeta.joinpath(*ruta.parts)
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(contenido, encoding="utf-8")

        if tipo == "android":
            validar_y_completar_android(carpeta)

        with zipfile.ZipFile(
            zip_path, "w", zipfile.ZIP_DEFLATED
        ) as zip_file:
            for archivo in carpeta.rglob("*"):
                if archivo.is_file():
                    zip_file.write(
                        archivo,
                        archivo.relative_to(carpeta)
                    )

        return zip_path, len(rutas)

    except Exception:
        if zip_path.exists():
            zip_path.unlink()
        raise


# ==========================================
# 11. CREAR Y ENVIAR PROYECTOS
# ==========================================

async def crear_proyecto(ctx, tipo, descripcion):
    mensaje = await ctx.send(
        "🛠️ Mizuki está diseñando tu proyecto. "
        "Voy a comprobar sus archivos antes de enviarlo..."
    )

    try:
        datos = await asyncio.to_thread(
            generar_archivos, tipo, descripcion
        )

        zip_path, cantidad = await asyncio.to_thread(
            guardar_proyecto, datos, ctx.author.id, tipo
        )

        limite = (
            ctx.guild.filesize_limit
            if ctx.guild
            else 8_000_000
        )

        if zip_path.stat().st_size > limite:
            await mensaje.edit(
                content=(
                    "⚠️ El proyecto se generó, pero el ZIP supera "
                    "el límite de adjuntos de este servidor."
                )
            )
            return

        nombre = datos.get("project_name", "Proyecto Mizuki")

        await mensaje.edit(
            content=(
                f"✅ Proyecto **{nombre}** generado.\n"
                f"📁 Archivos incluidos: **{cantidad}**\n"
                "⚠️ La estructura fue revisada, pero todavía "
                "no se ha compilado ni probado en un dispositivo."
            )
        )

        await ctx.send(
            file=discord.File(
                str(zip_path),
                filename=zip_path.name
            )
        )

    except Exception as error:
        print(f"Error creando proyecto ({tipo}): {error}")
        await mensaje.edit(
            content=(
                "❌ No pude terminar el proyecto.\n"
                f"**Motivo:** {str(error)[:700]}\n"
                "Revisa también los registros de FadeHost."
            )
        )


# ==========================================
# 12. COMANDOS DE PROYECTOS
# ==========================================

@bot.command()
async def crearapp(ctx, *, descripcion):
    await crear_proyecto(ctx, "android", descripcion)


@bot.command()
async def creajuego(ctx, tipo="2d", *, descripcion):
    tipo = tipo.lower()

    if tipo not in ("2d", "3d"):
        await ctx.send(
            "Usa:\n"
            "`!creajuego 2d descripción`\n"
            "`!creajuego 3d descripción`"
        )
        return

    await crear_proyecto(ctx, tipo, descripcion)


# ==========================================
# 13. COMANDO DE PRUEBA
# ==========================================

@bot.command()
async def prueba(ctx):
    await ctx.send("✅ El sistema de comandos de Mizuki funciona.")


# ==========================================
# 14. ERRORES DE COMANDOS
# ==========================================

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return

    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.send("⚠️ Faltan datos. Escribe el comando y su descripción.")
        return

    print(f"Error de comando: {error}")
    await ctx.send("⚠️ Ocurrió un error al ejecutar ese comando.")

@bot.command()
async def verproyecto(ctx):
    proyectos = list(
        PROJECTS_PATH.glob(f"{ctx.author.id}_*.zip")
    )

    if not proyectos:
        await ctx.send("No encontré proyectos tuyos.")
        return

    ultimo = max(
        proyectos,
        key=lambda archivo: archivo.stat().st_mtime
    )

    try:
        with zipfile.ZipFile(ultimo, "r") as archivo:
            nombres = archivo.namelist()

        texto = (
            f"📦 Proyecto: {ultimo.stem}\n"
            f"📁 Total de archivos: {len(nombres)}\n\n"
        )

        texto += "\n".join(
            f"• {nombre}" for nombre in nombres
        )

        for inicio in range(0, len(texto), 1900):
            await ctx.send(texto[inicio:inicio + 1900])

    except Exception as error:
        await ctx.send(f"Error leyendo el ZIP: {error}")
# ==========================================
# 15. INICIAR BOT
# ==========================================

bot.run(TOKEN)
    
