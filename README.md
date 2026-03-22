# 🎬 YouTube Comment Scraper

Aplicación con interfaz gráfica que extrae los comentarios de un video de YouTube y muestra **cuántos comentarios ha puesto cada persona**, sin necesidad de API Key.

Usa la API interna InnerTube de YouTube directamente vía HTTP.

---

## 📁 Estructura del proyecto

```
youtube-comment-scraper/
├── .gitignore              ← Archivos ignorados por Git
├── LICENSE                 ← Licencia MIT
├── README.md               ← Este archivo
├── requirements.txt        ← Dependencias (solo requests)
├── app_desktop.py          ← 🖥️  Punto de entrada para PC (tkinter)
├── app_android.py          ← 📱 Punto de entrada para Android (Kivy)
├── src/
│   ├── __init__.py
│   └── scraper.py          ← Lógica de scraping (módulo compartido)
└── android/
    └── buildozer.spec      ← Configuración para compilar APK
```

---

## 🖥️ Uso en PC (Windows / Mac / Linux)

### Requisitos

- Python 3.10+
- `pip install requests` (o `pip install -r requirements.txt`)

### Ejecutar

```bash
cd youtube-comment-scraper
pip install -r requirements.txt
python app_desktop.py
```

### Cómo funciona

1. Pega la URL de un video de YouTube en el campo de texto.
2. Haz clic en **"▶ Analizar"** (o presiona Enter).
3. Espera mientras se extraen los comentarios — verás el progreso en tiempo real.
4. La tabla muestra cada usuario y cuántos comentarios tiene, ordenados de mayor a menor.
5. Puedes **ordenar** haciendo clic en las cabeceras de columna.
6. Puedes **exportar a CSV** con el botón inferior.

### Funcionalidades

| Función | Descripción |
|---|---|
| Extracción sin API Key | Usa la API InnerTube de YouTube directamente |
| Progreso en vivo | Muestra cuántos comentarios va encontrando |
| Botón Detener | Permite parar la extracción cuando quieras |
| Tabla ordenable | Clic en "Usuario" o "Comentarios" para ordenar |
| Exportar CSV | Guarda los resultados en un archivo .csv |
| URLs soportadas | `youtube.com/watch?v=`, `youtu.be/`, `/shorts/`, IDs directos |

---

## 📱 Compilar APK para Android

La versión Android usa **Kivy** en lugar de tkinter. Buildozer se encarga de compilar el APK.

> ⚠️ **Buildozer solo funciona en Linux.** Si estás en Windows, usa WSL.

### Paso 1 — Instalar WSL (solo Windows)

```powershell
# PowerShell como administrador
wsl --install -d Ubuntu
```

Reinicia y configura tu usuario. **El resto se ejecuta dentro de WSL.**

### Paso 2 — Instalar dependencias del sistema

```bash
sudo apt update && sudo apt install -y \
  python3 python3-pip python3-venv \
  git zip unzip openjdk-17-jdk \
  build-essential libffi-dev libssl-dev \
  autoconf automake libtool pkg-config \
  zlib1g-dev libncurses5-dev libncursesw5-dev \
  cmake
```

### Paso 3 — Instalar Buildozer y Cython

```bash
pip3 install --user buildozer "cython<3.0.0" virtualenv
```

### Paso 4 — Preparar el proyecto

Te recomendamos clonar el proyecto directamente dentro de tu entorno Linux (WSL) para evitar problemas de permisos de Windows:

```bash
git clone https://github.com/TU_USUARIO/youtube-comment-scraper.git
cd youtube-comment-scraper

# Asegurar que el archivo de configuración y el main estén en su lugar
cp app_android.py main.py
cp android/buildozer.spec .
```

### Paso 5 — Compilar

Dentro de la carpeta `youtube-comment-scraper` ejecuta:

```bash
buildozer -v android debug
```

> La primera compilación tarda **20-40 minutos** porque descarga el Android SDK/NDK.

El APK resultante estará en:

```
~/yt-scraper-apk/bin/ytcommentscraper-1.0-arm64-v8a_armeabi-v7a-debug.apk
```

### Paso 6 — Instalar en el teléfono

1. Copia el `.apk` a tu celular (USB, Drive, Bluetooth, etc.)
2. En Android: **Ajustes → Seguridad → Instalar desde fuentes desconocidas** → Activar
3. Abre el `.apk` e instálalo

### Alternativa: Compilar con GitHub Actions

Si no quieres configurar todo localmente, crea un repositorio con `main.py` y `buildozer.spec` y usa este workflow:

```yaml
# .github/workflows/build.yml
name: Build APK
on: [push]
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-java@v4
        with:
          distribution: temurin
          java-version: 17
      - run: pip install buildozer cython
      - run: yes | buildozer -v android debug
      - uses: actions/upload-artifact@v4
        with:
          name: apk
          path: bin/*.apk
```

---

## ⚙️ Cómo funciona internamente

El scraper usa la **API InnerTube** de YouTube:

1. **Obtiene `ytInitialData`** del HTML de la página del video.
2. **Busca el token de continuación** de la sección de comentarios.
3. **Pagina** haciendo POST a `/youtubei/v1/next` con cada token de continuación.
4. **Extrae autores** desde `frameworkUpdates.entityBatchUpdate.mutations[].payload.commentEntityPayload.author.displayName`.
5. **Cuenta** con `collections.Counter` y termina cuando no hay más páginas (o tras 3 páginas vacías consecutivas).

---

## 📝 Notas

- En videos con **muchos comentarios** (miles), la extracción puede tardar varios minutos.
- YouTube **puede cambiar** su API interna sin previo aviso, lo que podría romper el scraper.
- Solo se extraen **comentarios de nivel raíz** (no respuestas a respuestas).
- No se necesita cuenta de Google ni API Key.
