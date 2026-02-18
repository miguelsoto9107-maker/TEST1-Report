"""
Servicio de Descarga y Envío Automático de Reportes de Metabase
===============================================================
Este script:
1. Se conecta a Metabase con tu usuario y contraseña
2. Descarga un reporte en formato CSV
3. Lo guarda en una carpeta local
4. Envía el reporte por correo electrónico
5. Se puede programar para ejecutarse automáticamente
"""

import os
import sys
import smtplib
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from datetime import datetime
from pathlib import Path

import requests
import schedule
import time
from dotenv import load_dotenv

# Cargar configuración desde el archivo .env
load_dotenv()

# Configurar logging para ver qué está pasando
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("servicio_reportes.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)


def cargar_configuracion():
    """Lee la configuración del archivo .env y verifica que todo esté completo."""
    campos_requeridos = [
        "METABASE_URL",
        "METABASE_USERNAME",
        "METABASE_PASSWORD",
        "METABASE_QUESTION_ID",
        "REPORTS_FOLDER",
        "EMAIL_SENDER",
        "EMAIL_PASSWORD",
        "EMAIL_SMTP_SERVER",
        "EMAIL_SMTP_PORT",
        "EMAIL_RECIPIENT",
    ]

    config = {}
    faltantes = []

    for campo in campos_requeridos:
        valor = os.getenv(campo)
        if not valor:
            faltantes.append(campo)
        config[campo] = valor

    if faltantes:
        logger.error(
            "Faltan los siguientes campos en tu archivo .env: %s",
            ", ".join(faltantes),
        )
        logger.error("Copia .env.example a .env y llena todos los campos.")
        sys.exit(1)

    # Campos opcionales con valores por defecto
    config["EMAIL_SUBJECT"] = os.getenv(
        "EMAIL_SUBJECT", "Reporte Automático - Metabase"
    )
    config["EMAIL_BODY"] = os.getenv(
        "EMAIL_BODY",
        "Hola,\n\nAdjunto encontrarás el reporte más reciente.\n\nSaludos.",
    ).replace("\\n", "\n")
    config["SCHEDULE_FREQUENCY"] = os.getenv("SCHEDULE_FREQUENCY", "diario")
    config["SCHEDULE_TIME"] = os.getenv("SCHEDULE_TIME", "08:00")
    config["SCHEDULE_DAY_OF_WEEK"] = os.getenv("SCHEDULE_DAY_OF_WEEK", "lunes")
    config["SCHEDULE_DAY_OF_MONTH"] = os.getenv("SCHEDULE_DAY_OF_MONTH", "1")

    return config


def autenticar_metabase(config):
    """Inicia sesión en Metabase y obtiene un token de autenticación."""
    url = f"{config['METABASE_URL'].rstrip('/')}/api/session"

    logger.info("Conectando a Metabase en %s...", config["METABASE_URL"])

    try:
        respuesta = requests.post(
            url,
            json={
                "username": config["METABASE_USERNAME"],
                "password": config["METABASE_PASSWORD"],
            },
            timeout=30,
        )
        respuesta.raise_for_status()
        token = respuesta.json().get("id")
        logger.info("Conexión exitosa a Metabase.")
        return token
    except requests.exceptions.ConnectionError:
        logger.error(
            "No se pudo conectar a Metabase. Verifica que la URL '%s' sea correcta "
            "y que tengas conexión a internet.",
            config["METABASE_URL"],
        )
        return None
    except requests.exceptions.HTTPError as e:
        if respuesta.status_code == 401:
            logger.error(
                "Usuario o contraseña incorrectos. Verifica METABASE_USERNAME y "
                "METABASE_PASSWORD en tu archivo .env"
            )
        else:
            logger.error("Error al conectar con Metabase: %s", e)
        return None


def descargar_reporte(config, token):
    """Descarga el reporte de Metabase en formato CSV."""
    question_id = config["METABASE_QUESTION_ID"]
    url = f"{config['METABASE_URL'].rstrip('/')}/api/card/{question_id}/query/csv"

    logger.info("Descargando reporte (pregunta #%s)...", question_id)

    try:
        respuesta = requests.post(
            url,
            headers={"X-Metabase-Session": token},
            timeout=120,
        )
        respuesta.raise_for_status()

        # Crear la carpeta de reportes si no existe
        carpeta = Path(config["REPORTS_FOLDER"])
        carpeta.mkdir(parents=True, exist_ok=True)

        # Crear nombre de archivo con fecha y hora
        fecha = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        nombre_archivo = f"reporte_{fecha}.csv"
        ruta_archivo = carpeta / nombre_archivo

        ruta_archivo.write_bytes(respuesta.content)

        logger.info("Reporte guardado en: %s", ruta_archivo)
        return str(ruta_archivo)

    except requests.exceptions.HTTPError as e:
        if respuesta.status_code == 404:
            logger.error(
                "No se encontró el reporte con ID %s. "
                "Verifica METABASE_QUESTION_ID en tu archivo .env",
                question_id,
            )
        else:
            logger.error("Error al descargar el reporte: %s", e)
        return None


def obtener_reporte_mas_reciente(config):
    """Busca el archivo CSV más reciente en la carpeta de reportes."""
    carpeta = Path(config["REPORTS_FOLDER"])

    if not carpeta.exists():
        logger.error("La carpeta de reportes no existe: %s", carpeta)
        return None

    archivos_csv = sorted(carpeta.glob("reporte_*.csv"), reverse=True)

    if not archivos_csv:
        logger.error("No hay reportes en la carpeta: %s", carpeta)
        return None

    return str(archivos_csv[0])


def enviar_correo(config, ruta_archivo):
    """Envía el reporte por correo electrónico como archivo adjunto."""
    logger.info("Preparando correo electrónico...")

    # Crear el mensaje
    mensaje = MIMEMultipart()
    mensaje["From"] = config["EMAIL_SENDER"]
    mensaje["To"] = config["EMAIL_RECIPIENT"]
    mensaje["Subject"] = config["EMAIL_SUBJECT"]

    # Agregar el cuerpo del correo
    mensaje.attach(MIMEText(config["EMAIL_BODY"], "plain"))

    # Adjuntar el archivo CSV
    nombre_archivo = os.path.basename(ruta_archivo)
    try:
        with open(ruta_archivo, "rb") as adjunto:
            parte = MIMEBase("application", "octet-stream")
            parte.set_payload(adjunto.read())
            encoders.encode_base64(parte)
            parte.add_header(
                "Content-Disposition",
                f"attachment; filename={nombre_archivo}",
            )
            mensaje.attach(parte)
    except FileNotFoundError:
        logger.error("No se encontró el archivo para adjuntar: %s", ruta_archivo)
        return False

    # Enviar el correo
    try:
        logger.info(
            "Enviando correo a %s via %s:%s...",
            config["EMAIL_RECIPIENT"],
            config["EMAIL_SMTP_SERVER"],
            config["EMAIL_SMTP_PORT"],
        )
        with smtplib.SMTP(
            config["EMAIL_SMTP_SERVER"], int(config["EMAIL_SMTP_PORT"])
        ) as servidor:
            servidor.starttls()
            servidor.login(config["EMAIL_SENDER"], config["EMAIL_PASSWORD"])
            servidor.send_message(mensaje)

        logger.info("Correo enviado exitosamente a %s", config["EMAIL_RECIPIENT"])
        return True

    except smtplib.SMTPAuthenticationError:
        logger.error(
            "Error de autenticación de correo. Verifica EMAIL_SENDER y "
            "EMAIL_PASSWORD en tu archivo .env. Si usas Gmail, necesitas una "
            "'Contraseña de aplicación' (no tu contraseña normal)."
        )
        return False
    except smtplib.SMTPException as e:
        logger.error("Error al enviar el correo: %s", e)
        return False


def ejecutar_tarea(config):
    """Ejecuta el flujo completo: descargar reporte y enviarlo por correo."""
    logger.info("=" * 60)
    logger.info("Iniciando tarea de descarga y envío de reporte...")
    logger.info("=" * 60)

    # Paso 1: Autenticarse en Metabase
    token = autenticar_metabase(config)
    if not token:
        logger.error("No se pudo completar la tarea: fallo en autenticación.")
        return

    # Paso 2: Descargar el reporte
    ruta_archivo = descargar_reporte(config, token)
    if not ruta_archivo:
        logger.error("No se pudo completar la tarea: fallo en la descarga.")
        return

    # Paso 3: Enviar el reporte por correo
    exito = enviar_correo(config, ruta_archivo)
    if exito:
        logger.info("Tarea completada exitosamente.")
    else:
        logger.error("La descarga fue exitosa pero falló el envío del correo.")


def configurar_programacion(config):
    """Configura la programación automática según la configuración."""
    frecuencia = config["SCHEDULE_FREQUENCY"].lower()
    hora = config["SCHEDULE_TIME"]

    dias_semana = {
        "lunes": "monday",
        "martes": "tuesday",
        "miercoles": "wednesday",
        "miércoles": "wednesday",
        "jueves": "thursday",
        "viernes": "friday",
        "sabado": "saturday",
        "sábado": "saturday",
        "domingo": "sunday",
    }

    if frecuencia == "diario":
        schedule.every().day.at(hora).do(ejecutar_tarea, config)
        logger.info("Programado para ejecutarse DIARIAMENTE a las %s", hora)

    elif frecuencia == "semanal":
        dia = config["SCHEDULE_DAY_OF_WEEK"].lower()
        dia_en_ingles = dias_semana.get(dia, "monday")
        getattr(schedule.every(), dia_en_ingles).at(hora).do(
            ejecutar_tarea, config
        )
        logger.info(
            "Programado para ejecutarse SEMANALMENTE los %s a las %s", dia, hora
        )

    elif frecuencia == "mensual":
        # schedule no soporta "mensual" directamente, así que verificamos cada día
        dia_mes = int(config["SCHEDULE_DAY_OF_MONTH"])

        def tarea_mensual():
            if datetime.now().day == dia_mes:
                ejecutar_tarea(config)

        schedule.every().day.at(hora).do(tarea_mensual)
        logger.info(
            "Programado para ejecutarse MENSUALMENTE el día %s a las %s",
            dia_mes,
            hora,
        )

    else:
        logger.error(
            "Frecuencia '%s' no reconocida. Usa: diario, semanal, o mensual.",
            frecuencia,
        )
        sys.exit(1)


def main():
    """Función principal del servicio."""
    logger.info("=" * 60)
    logger.info("Servicio de Reportes Automáticos")
    logger.info("=" * 60)

    # Cargar configuración
    config = cargar_configuracion()

    # Si se pasa el argumento "--ahora", ejecutar inmediatamente y salir
    if "--ahora" in sys.argv:
        logger.info("Modo de ejecución inmediata (--ahora)")
        ejecutar_tarea(config)
        return

    # Configurar la programación
    configurar_programacion(config)

    logger.info("Servicio iniciado. Presiona Ctrl+C para detener.")
    logger.info("Esperando la próxima ejecución programada...")

    try:
        while True:
            schedule.run_pending()
            time.sleep(60)  # Verificar cada minuto
    except KeyboardInterrupt:
        logger.info("Servicio detenido por el usuario.")


if __name__ == "__main__":
    main()
