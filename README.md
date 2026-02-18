# Servicio Automático de Reportes - Metabase

Este servicio descarga automáticamente un reporte de Metabase, lo guarda en tu computadora, y lo envía por correo electrónico a un destinatario.

## ¿Qué hace este servicio?

1. Se conecta a tu Metabase usando tu usuario y contraseña
2. Descarga el reporte que tú elijas en formato CSV
3. Lo guarda en una carpeta en tu computadora (con fecha y hora en el nombre)
4. Envía el reporte más reciente por correo electrónico
5. Se repite automáticamente según la frecuencia que configures (diario, semanal, mensual)

## Requisitos previos

Necesitas tener **Python 3.8 o superior** instalado en tu computadora.

### ¿Cómo saber si ya tienes Python?

Abre una terminal (o "Command Prompt" en Windows) y escribe:

```bash
python --version
```

Si ves algo como `Python 3.10.12`, ya lo tienes. Si no, descárgalo desde: https://www.python.org/downloads/

## Instalación paso a paso

### Paso 1: Descargar el proyecto

Si ya tienes el proyecto descargado, ábrelo en la terminal. Si no, clónalo con:

```bash
git clone <URL_DE_ESTE_REPOSITORIO>
cd TEST1-Report
```

### Paso 2: Crear un entorno virtual (recomendado)

Esto crea un espacio aislado para las dependencias del proyecto:

```bash
# En Mac/Linux:
python3 -m venv venv
source venv/bin/activate

# En Windows:
python -m venv venv
venv\Scripts\activate
```

### Paso 3: Instalar las dependencias

```bash
pip install -r requirements.txt
```

### Paso 4: Configurar tus datos

Este es el paso más importante. Copia el archivo de ejemplo y edítalo con tus datos:

```bash
# En Mac/Linux:
cp .env.example .env

# En Windows:
copy .env.example .env
```

Ahora abre el archivo `.env` con cualquier editor de texto (Notepad, VS Code, etc.) y llena cada campo:

#### Datos de Metabase

- **METABASE_URL**: La dirección de tu Metabase (ejemplo: `https://metabase.miempresa.com`)
- **METABASE_USERNAME**: Tu correo de Metabase
- **METABASE_PASSWORD**: Tu contraseña de Metabase
- **METABASE_QUESTION_ID**: El número del reporte. Lo encuentras en la URL:
  - Si la URL de tu reporte es `https://metabase.miempresa.com/question/456`, el ID es **456**

#### Datos del correo electrónico

- **EMAIL_SENDER**: El correo desde el cual se envía (ejemplo: `reportes@gmail.com`)
- **EMAIL_PASSWORD**: La contraseña de aplicación (ver sección de Gmail abajo)
- **EMAIL_SMTP_SERVER**: El servidor de correo (`smtp.gmail.com` para Gmail)
- **EMAIL_SMTP_PORT**: El puerto (`587` para Gmail)
- **EMAIL_RECIPIENT**: El correo del destinatario

#### Programación

- **SCHEDULE_FREQUENCY**: `diario`, `semanal`, o `mensual`
- **SCHEDULE_TIME**: La hora de ejecución en formato 24h (ejemplo: `08:00`, `14:30`)
- **SCHEDULE_DAY_OF_WEEK**: Solo si es semanal (ejemplo: `lunes`, `viernes`)
- **SCHEDULE_DAY_OF_MONTH**: Solo si es mensual (ejemplo: `1`, `15`)

### Configuración de Gmail (Contraseña de aplicación)

Si usas Gmail, necesitas crear una "Contraseña de aplicación" (Gmail no permite usar tu contraseña normal):

1. Ve a https://myaccount.google.com/apppasswords
2. Inicia sesión con tu cuenta de Google
3. Nota: Necesitas tener la verificación en 2 pasos activada
4. En "Nombre de la aplicación", escribe algo como "Reporte Metabase"
5. Haz clic en "Crear"
6. Google te dará una contraseña de 16 caracteres (algo como `abcd efgh ijkl mnop`)
7. Copia esa contraseña y pégala en `EMAIL_PASSWORD` en tu archivo `.env`

## ¿Cómo usarlo?

### Ejecución inmediata (probar que funciona)

Para probar que todo está bien configurado, ejecuta:

```bash
python main.py --ahora
```

Esto descarga el reporte y lo envía por correo **inmediatamente**. Es ideal para verificar que la configuración es correcta antes de dejarlo corriendo automáticamente.

### Ejecución programada (modo automático)

Para dejarlo corriendo en segundo plano con la programación configurada:

```bash
python main.py
```

El servicio se quedará corriendo y ejecutará la tarea según la frecuencia que configuraste. Para detenerlo, presiona `Ctrl+C`.

## Estructura del proyecto

```
TEST1-Report/
├── .env.example       ← Plantilla de configuración (con instrucciones)
├── .env               ← Tu configuración real (NO se sube a GitHub)
├── .gitignore         ← Lista de archivos que no se suben a GitHub
├── main.py            ← El script principal
├── requirements.txt   ← Las dependencias de Python
├── README.md          ← Este archivo
└── reportes/          ← Carpeta donde se guardan los reportes descargados
    ├── reporte_2026-02-18_08-00-00.csv
    ├── reporte_2026-02-19_08-00-00.csv
    └── ...
```

## Solución de problemas

### "No se pudo conectar a Metabase"
- Verifica que la URL en `METABASE_URL` sea correcta
- Asegúrate de tener conexión a internet

### "Usuario o contraseña incorrectos"
- Verifica `METABASE_USERNAME` y `METABASE_PASSWORD` en el archivo `.env`

### "Error de autenticación de correo"
- Si usas Gmail, asegúrate de usar una Contraseña de aplicación, no tu contraseña normal
- Verifica que `EMAIL_SENDER` y `EMAIL_PASSWORD` sean correctos

### "No se encontró el reporte"
- Verifica que `METABASE_QUESTION_ID` sea el número correcto de la URL del reporte

### El servicio se detiene cuando cierro la terminal
- Esto es normal. Para dejarlo corriendo permanentemente, consulta la sección siguiente.

## (Avanzado) Ejecutar como servicio permanente

Si quieres que el servicio siga corriendo aunque cierres la terminal:

### En Mac/Linux con `nohup`:

```bash
nohup python main.py > salida.log 2>&1 &
```

### En Linux con `systemd`:

Crea un archivo `/etc/systemd/system/reporte-metabase.service`:

```ini
[Unit]
Description=Servicio de Reportes Metabase

[Service]
ExecStart=/ruta/al/venv/bin/python /ruta/al/proyecto/main.py
WorkingDirectory=/ruta/al/proyecto
Restart=always

[Install]
WantedBy=multi-user.target
```

Luego actívalo:

```bash
sudo systemctl enable reporte-metabase
sudo systemctl start reporte-metabase
```
