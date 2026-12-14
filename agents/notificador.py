import os
import smtplib
from email.message import EmailMessage
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
NVIDIA_MODEL = os.getenv("NVIDIA_MAIL_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b")


def _plantilla_respaldo(nombre: str, rol: str, enlace: str, nombre_shala: str | None = None) -> tuple[str, str]:
    """Plantilla determinista de respaldo si la API de NVIDIA falla o tarda demasiado."""
    if rol == "shala" and nombre_shala:
        asunto = f"Bienvenido a ZenFlow, {nombre_shala} — Verifica tu cuenta"
        saludo = f"Hola {nombre}, ¡qué alegría recibir a <strong>{nombre_shala}</strong> en ZenFlow Yoga!"
    elif rol == "instructor":
        asunto = f"Bienvenido al equipo de instructores de ZenFlow, {nombre} — Verifica tu correo"
        saludo = f"Hola {nombre}, ¡qué alegría sumarte como <strong>instructor</strong> a la comunidad de ZenFlow Yoga!"
    else:
        asunto = "Confirma tu cuenta en ZenFlow Yoga"
        saludo = f"Hola {nombre}, ¡te damos la bienvenida a ZenFlow Yoga!"

    html = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: auto; padding: 24px; color: #333;">
        <h2 style="color: #4A6B5D;">ZenFlow Yoga</h2>
        <p>{saludo}</p>
        <p>Para activar tu cuenta y comenzar a usar la plataforma, confirma tu correo haciendo clic en el siguiente botón:</p>
        <p style="text-align: center; margin: 28px 0;">
            <a href="{enlace}" style="background-color: #4A6B5D; color: #ffffff; padding: 12px 24px; text-decoration: none; border-radius: 6px; font-weight: bold;">
                Verificar mi correo
            </a>
        </p>
        <p style="font-size: 0.85rem; color: #666;">
            Si el botón no funciona, copia y pega este enlace en tu navegador:<br>
            <a href="{enlace}">{enlace}</a>
        </p>
        <p style="font-size: 0.85rem; color: #888;">Este enlace expira en 1 hora.</p>
    </div>
    """
    return asunto, html


def redactar_correo_verificacion(
    nombre: str,
    rol: str,
    enlace_verificacion: str,
    nombre_shala: str | None = None,
) -> tuple[str, str]:
    """Usa NVIDIA NIM para redactar el correo de bienvenida y verificación en HTML."""
    api_key = os.getenv("NVIDIA_API_KEY")
    if not api_key:
        return _plantilla_respaldo(nombre, rol, enlace_verificacion, nombre_shala)

    client = OpenAI(base_url=NVIDIA_BASE_URL, api_key=api_key, timeout=15.0)

    if rol == "shala" and nombre_shala:
        contexto_usuario = f"Encargado de la shala '{nombre_shala}' (rol: shala)"
    elif rol == "instructor":
        contexto_usuario = "Instructor de yoga certificado (rol: instructor)"
    else:
        contexto_usuario = "Practicante de yoga (rol: yogui)"

    prompt_sistema = (
        "Eres el Agente Notificador oficial de ZenFlow Yoga. "
        "Tu tarea es redactar correos de verificación cálidos, breves y profesionales en español. "
        "Responde ÚNICAMENTE con el código HTML interno del correo (sin bloques ```html ni texto extra). "
        "Debes incluir obligatoriamente un botón o enlace visible apuntando exactamente a la URL de verificación proporcionada."
    )

    prompt_usuario = (
        f"Redacta el correo de bienvenida y verificación para:\n"
        f"- Nombre: {nombre}\n"
        f"- Perfil: {contexto_usuario}\n"
        f"- Enlace exacto de verificación: {enlace_verificacion}\n"
        f"Usa estilos CSS inline sobrios en tonos verde salvia (#4A6B5D) y menciona que el enlace expira en 1 hora."
    )

    try:
        respuesta = client.chat.completions.create(
            model=NVIDIA_MODEL,
            messages=[
                {"role": "system", "content": prompt_sistema},
                {"role": "user", "content": prompt_usuario},
            ],
            temperature=0.6,
            max_tokens=700,
        )
        cuerpo_html = (respuesta.choices[0].message.content or "").strip()

        # Limpiar posibles delimitadores markdown si el modelo los agrega
        if cuerpo_html.startswith("```"):
            cuerpo_html = cuerpo_html.strip("`").replace("html\n", "", 1).strip()

        # Garantía de seguridad: verificar que el LLM no alteró ni omitió el enlace real
        if enlace_verificacion not in cuerpo_html:
            return _plantilla_respaldo(nombre, rol, enlace_verificacion, nombre_shala)

        if rol == "shala" and nombre_shala:
            asunto = f"Bienvenido a ZenFlow, {nombre_shala} — Verifica tu cuenta"
        elif rol == "instructor":
            asunto = f"Bienvenido al equipo de instructores de ZenFlow, {nombre} — Verifica tu correo"
        else:
            asunto = f"Bienvenido a ZenFlow Yoga, {nombre} — Verifica tu correo"

        return asunto, cuerpo_html

    except Exception as e:
        print(f"[Agente Notificador] Fallback activado por error en NVIDIA NIM: {e}")
        return _plantilla_respaldo(nombre, rol, enlace_verificacion, nombre_shala)


def enviar_correo_smtp(destinatario: str, asunto: str, cuerpo_html: str, texto_plano: str) -> bool:
    """Herramienta de envío real mediante Gmail SMTP (SSL puerto 465)."""
    remitente = os.getenv("MAIL_USER")
    app_password = os.getenv("MAIL_APP_PASSWORD")

    if not remitente or not app_password:
        print("[Agente Notificador] Faltan MAIL_USER o MAIL_APP_PASSWORD en .env")
        return False

    msg = EmailMessage()
    msg["Subject"] = asunto
    msg["From"] = f"ZenFlow Yoga <{remitente}>"
    msg["To"] = destinatario
    msg.set_content(texto_plano)
    msg.add_alternative(cuerpo_html, subtype="html")

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as smtp:
            smtp.login(remitente, app_password)
            smtp.send_message(msg)
        return True
    except Exception as e:
        print(f"[Agente Notificador] Error enviando correo SMTP: {e}")
        return False


def notificar_verificacion_registro(
    destinatario: str,
    nombre: str,
    rol: str,
    enlace_verificacion: str,
    nombre_shala: str | None = None,
) -> bool:
    """Punto de entrada principal del Agente Notificador para registros."""
    asunto, cuerpo_html = redactar_correo_verificacion(
        nombre=nombre,
        rol=rol,
        enlace_verificacion=enlace_verificacion,
        nombre_shala=nombre_shala,
    )
    texto_plano = (
        f"Hola {nombre}, bienvenido a ZenFlow Yoga.\n"
        f"Verifica tu cuenta ingresando en este enlace (válido por 1 hora):\n"
        f"{enlace_verificacion}"
    )
    return enviar_correo_smtp(destinatario, asunto, cuerpo_html, texto_plano)