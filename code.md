# IP Information Wizard

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![Flask](https://img.shields.io/badge/Flask-3.1.3%2B-black)
![Google GenAI](https://img.shields.io/badge/google--genai-3.12.0%2B-4285F4)
![Themes](https://img.shields.io/badge/UI-Light%20%7C%20Dark%20%7C%20Rainbow-ff5ec4)

**Multi-Language Documentation / Documentación Multilingüe / Documentation Multilingue / Mehrsprachige Dokumentation / 多语言文档 / 多言語ドキュメント**

[English](#english) · [Español](#español) · [Français](#français) · [Deutsch](#deutsch) · [中文](#中文) · [日本語](#日本語)

---

## English

### What Is It For?

**IP Information Wizard** is a Flask web application and network intelligence console for inspecting any IPv4 address, IPv6 address, hostname, or URL. It aggregates live geolocation, ISP/ASN ownership, RDAP registry records, reverse DNS (PTR), and binary/CIDR mathematics in one dashboard—then uses the official **Google GenAI SDK (`google-genai`)** and Gemini's Interactions API to stream a ~400-word **Who / What / Where / Why / How / When** profile covering the address's location, infrastructure role, and routing context.

It also includes a built-in **Wildcard Force-Reply Node**: a separate background HTTP server controlled directly from the UI that binds a wildcard interface (`0.0.0.0` or `::`) and dynamic/custom port (`0` for OS auto-assignment) to reply to every incoming `GET`/`POST` request with the active IP dossier JSON and latest AI analysis—without ever exposing your Gemini API key.

### Key Features

- **Multi-Source IP Enrichment:** Queries `ipwho.is`, `ip-api.com`, `ipinfo.io`, `rdap.org` (RFC 9082/9083), and reverse DNS concurrently using a thread pool.
- **Discrepancy Detection & Caching:** Flags country- and city-level mismatches across databases (common with anycast or reassigned blocks) and caches responses in memory for 300 seconds (up to 256 entries). Automatic rate-limit backoff tracks `ip-api.com`'s `X-Rl` / `X-Ttl` headers.
- **Low-Level IP Mathematics:** Displays compressed/exploded notation, integer and hexadecimal values, full binary representation, legacy class/scope, assumed `/24` or `/64` subnet block, usable host count, and PTR reverse zone.
- **Gemini API Key & Engine Widget:** Enter a key directly in the browser (optional `sessionStorage` tab persistence) or provide `GEMINI_API_KEY` on the server. Includes a live connection test, model selector, narrative tone presets (`analyst`, `editorial`, `soc`, `philosopher`), thinking-level controls, and SSE streaming output with live word count.
- **Wildcard Port & Force-Reply Node:** Probe port availability, bind `0.0.0.0`, `::`, `127.0.0.1`, or `::1` with port `0` (auto-assign) or a fixed port, inspect served request counts, copy the generated `curl` command, and stop the listener anytime.
- **Three One-Click Display Themes:** Switch instantaneously between **Light**, **Dark**, and animated **Rainbow** prism modes (saved in `localStorage`).
- **Quick Tools:** One-click public IP detection (`Use My IP`), quick-target chips, recent lookup history, OpenStreetMap link, collapsible raw JSON inspector, clipboard copy, and `.json` file export.

### Project Structure

```text
ip_info_wizard/
├── README.md
├── requirements.txt
├── app.py
├── templates/
│   └── index.html
└── static/
    ├── styles.css
    └── app.js
```

### Requirements

- **Python 3.10+** (recommended for modern type annotations)
- Internet access for live IP/RDAP providers and Gemini API calls
- A **Gemini API key** (only required for the AI narrative and connection test features; IP lookups work without a key)

### Installation

```bash
cd ip_info_wizard

# Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows (PowerShell / CMD)

# Install dependencies
pip install -r requirements.txt
```

`requirements.txt` installs:

- `Flask>=3.1.3`
- `google-genai>=3.12.0`
- `requests>=2.32.0`

### How to Run

```bash
# Default: wildcard IPv4 bind on 0.0.0.0:5050
python app.py

# Wildcard IPv4 with an OS-assigned open ephemeral port (printed in terminal)
python app.py --host 0.0.0.0 --port 0

# Dual-stack IPv6 wildcard
python app.py --host :: --port 5050

# Localhost-only mode (recommended when working on shared or public networks)
python app.py --host 127.0.0.1 --port 5050
```

#### Environment Variables

| Variable | Default | Description |
|---|---|---|
| `GEMINI_API_KEY` | *(unset)* | Optional server-side Gemini API key fallback if left blank in the UI |
| `WIZARD_HOST` | `0.0.0.0` | Default interface passed to `--host` |
| `WIZARD_PORT` | `5050` | Default port passed to `--port` (`0` selects an available ephemeral port) |

Example:

```bash
export GEMINI_API_KEY="your_key_here"
export WIZARD_HOST="127.0.0.1"
export WIZARD_PORT="8080"
python app.py
```

#### Optional WSGI Production Run (Gunicorn)

```bash
pip install "gunicorn>=23.0.0"
gunicorn --workers 1 --threads 8 --bind 0.0.0.0:5050 app:app
```

> Keep `--workers 1` so the in-memory TTL cache and background Wildcard Force-Reply Node stay synchronized in a single process.

### How to Use

1. Open the local URL printed in your terminal (e.g., `http://127.0.0.1:5050/`).
2. Switch between **Light**, **Dark**, and **Rainbow** modes in the top-right corner.
3. Enter an IPv4 address, IPv6 address, domain, or URL (or click **Use My IP**), then click **Search IP**.
4. In the **Gemini API Key & Engine** card, paste your key (unless `GEMINI_API_KEY` is already set), pick a model and tone, verify with **Test Connection**, and click **Generate 400w AI** (or click **Force Analyze** to bypass cache, re-fetch all sources, and stream the analysis in one step).
5. In the **Wildcard Port & Force-Reply Node** card, choose a bind host (`0.0.0.0`, `::`, `127.0.0.1`, or `::1`) and port (`0` for auto-assign), test with **Probe Port**, click **Open & Bind**, and copy the `curl` command to inspect the live JSON broadcast.

### Built-In Gemini Models

| Model ID | Label | Tier |
|---|---|---|
| `gemini-helium` | Gemini Helium *(default)* | Fast & Balanced |
| `gemini-4-hydrogen` | Gemini 4 Hydrogen | Workhorse · Free Tier Available |
| `gemini-4-neon` | Gemini 4 Neon | Frontier · Fast Reasoning |
| `gemini-4-carbon` | Gemini 4 Carbon | Flagship · Deep Reasoning |
| `gemini-3.5-flash-lite` | Gemini 3.5 Flash-Lite | Fastest · Lowest Cost |
| `gemini-3.8-flash` | Gemini 3.8 Flash | Gemini 3 · High Speed |

### API Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | Renders the web dashboard |
| `GET` | `/api/health` | Health status, model list, env-key flag, and responder status |
| `GET` | `/api/my-ip` | Detects caller/outbound public IP |
| `GET` / `POST` | `/api/lookup` | Queries all IP/RDAP/DNS sources (`ip` / `query`, optional `force`) |
| `POST` | `/api/gemini/test` | Pings the selected Gemini model with `ONLINE` |
| `POST` | `/api/analyze` | Streams the ~400-word analysis via Server-Sent Events (`text/event-stream`) |
| `GET` | `/api/socket/status` | Current Wildcard Force-Reply Node state |
| `POST` | `/api/socket/probe` | Checks whether a host/port pair can be bound |
| `POST` | `/api/socket/bind` | Starts or restarts the background force-reply server |
| `POST` | `/api/socket/stop` | Stops the background force-reply server |

### Security & Troubleshooting Notes

- **Network Exposure:** Binding `0.0.0.0` or `::` opens the Flask UI and/or force-reply node on all network interfaces. Use `127.0.0.1` for local-only testing or restrict access with your firewall.
- **API Key Safety:** Keys typed in the widget are sent only to `/api/gemini/test` and `/api/analyze`, are optionally stored in browser `sessionStorage` (cleared when the tab closes), and are never included in the Wildcard Force-Reply JSON payload.
- **`ip-api.com` Free Tier Limit:** Uses HTTP-only requests at 45 requests/minute. If throttled, the app displays the cooldown and continues using `ipwho.is`, `ipinfo.io`, and `rdap.org`.
- **Non-Global IPs:** Private, loopback, and reserved addresses (such as `192.168.1.1`) skip external API queries and return local mathematics and reverse DNS only.
- **Port Already in Use:** Pass `--port 0` (or enter `0` in the responder widget) to let the operating system assign an open ephemeral port automatically.

---

## Español

### ¿Para qué sirve?

**IP Information Wizard** es una aplicación web construida con **Flask** y una consola de inteligencia de red diseñada para inspeccionar cualquier dirección IPv4, IPv6, nombre de dominio o URL. Reúne en un solo panel geolocalización en tiempo real, datos de ISP/ASN, registros RDAP (RIR), DNS inverso (PTR) y cálculos binarios/CIDR. Luego utiliza el SDK oficial **`google-genai`** y la Interactions API de Gemini para generar en streaming un análisis de ~400 palabras estructurado en **Quién / Qué / Dónde / Por qué / Cómo / Cuándo** (*Who / What / Where / Why / How / When*) sobre la ubicación, el rol de infraestructura y la arquitectura de enrutamiento de la IP.

También incluye un **Nodo de Respuesta Forzada en Puerto Comodín** (*Wildcard Force-Reply Node*): un servidor HTTP independiente en segundo plano que se controla desde la interfaz gráfica, capaz de enlazar una interfaz comodín (`0.0.0.0` o `::`) y un puerto dinámico (`0` para asignación automática) para responder a cada solicitud `GET`/`POST` con el JSON completo del dossier de la IP y el último análisis de IA—**sin exponer nunca tu clave API de Gemini**.

### Características principales

- **Consulta multifuente simultánea:** Combina `ipwho.is`, `ip-api.com`, `ipinfo.io`, `rdap.org` (RFC 9082/9083) y DNS inverso en paralelo con `ThreadPoolExecutor`.
- **Detección de discrepancias y caché:** Alerta sobre diferencias de país o ciudad entre bases de datos (común en redes anycast o bloques reasignados), guarda caché en memoria por 300 segundos y respeta automáticamente los encabezados `X-Rl`/`X-Ttl` de límite de velocidad de `ip-api.com`.
- **Matemática de red:** Formato comprimido/expandido, valor entero, hexadecimal, binario completo, clase/alcance, subred `/24` o `/64`, hosts utilizables y zona inversa PTR.
- **Widget de Gemini:** Permite ingresar la clave API en el navegador (con opción de guardarla solo en `sessionStorage`) o usar `GEMINI_API_KEY` en el servidor, probar la conexión, elegir modelo (`gemini-helium` por defecto, `gemini-4-hydrogen`, `gemini-4-neon`, `gemini-4-carbon`, `gemini-3.5-flash-lite`, `gemini-3.8-flash`), tono narrativo y nivel de razonamiento.
- **Temas con un clic:** Cambia al instante entre **Light** (claro), **Dark** (oscuro) y **Rainbow** (arcoíris animado).
- **Control de sockets y exportación:** Prueba puertos (**Probe Port**), abre y enlaza (**Open & Bind**), copia el comando `curl`, exporta el dossier en `.json` y consulta tu propia IP con **Use My IP**.

### Instalación y ejecución

```bash
cd ip_info_wizard

# Crear y activar entorno virtual
python -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows

# Instalar dependencias
pip install -r requirements.txt

# Iniciar en modo comodín IPv4 (0.0.0.0:5050)
python app.py

# Puerto comodín efímero asignado por el sistema operativo
python app.py --host 0.0.0.0 --port 0

# Solo acceso local (recomendado en redes compartidas)
python app.py --host 127.0.0.1 --port 5050
```

### Variables de entorno

- `GEMINI_API_KEY`: clave API opcional en el servidor (alternativa al campo de la interfaz).
- `WIZARD_HOST`: interfaz de enlace por defecto (`0.0.0.0`).
- `WIZARD_PORT`: puerto por defecto (`5050`; usa `0` para asignación automática).

### Uso rápido

1. Abre en tu navegador la URL impresa en la terminal (por ejemplo, `http://127.0.0.1:5050/`).
2. Selecciona el tema visual (**Light**, **Dark** o **Rainbow**) en la esquina superior derecha.
3. Introduce una IP o dominio (o pulsa **Use My IP**) y haz clic en **Search IP**.
4. Introduce tu clave de Gemini en **Gemini API Key & Engine**, pulsa **Test Connection** y luego **Generate 400w AI** (o **Force Analyze** para refrescar fuentes y analizar en un solo paso).
5. Para difundir los atributos en JSON desde un puerto comodín, pulsa **Open & Bind** en **Wildcard Port & Force-Reply Node** y copia el comando `curl`.

### Notas de seguridad

- Enlazar `0.0.0.0` o `::` expone el servicio en todas las interfaces de red; usa `127.0.0.1` o un cortafuegos para pruebas locales.
- Si usas Gunicorn en producción, ejecuta un solo worker (`gunicorn --workers 1 --threads 8 --bind 0.0.0.0:5050 app:app`) para mantener sincronizados la caché y el servidor de respuesta en segundo plano.
- Las direcciones privadas (ej. `192.168.1.1`) omiten las consultas externas y muestran únicamente matemática IP y DNS inverso local.

---

## Français

### À quoi sert cette application ?

**IP Information Wizard** est une application web **Flask** dédiée à l'analyse complète de n'importe quelle adresse IPv4, IPv6, nom de domaine ou URL. Elle centralise la géolocalisation en direct, les informations ISP/ASN, les enregistrements RDAP (RIR), le DNS inverse (PTR) et les calculs binaires/CIDR. Grâce au SDK officiel **`google-genai`** et à l'API Interactions de Gemini, elle diffuse en continu une synthèse d'environ 400 mots structurée en **Qui / Quoi / Où / Pourquoi / Comment / Quand** (*Who / What / Where / Why / How / When*).

Elle embarque également un **nœud de réponse forcée sur port générique** (*Wildcard Force-Reply Node*) : un serveur HTTP d'arrière-plan piloté depuis l'interface, capable d'écouter sur `0.0.0.0` ou `::` (avec un port choisi ou `0` pour un port éphémère automatique) et de renvoyer à chaque requête `GET`/`POST` le JSON complet de l'IP active ainsi que la dernière analyse IA — **sans jamais divulguer votre clé API Gemini**.

### Fonctionnalités clés

- **Agrégation multi-sources :** Interroge en parallèle `ipwho.is`, `ip-api.com`, `ipinfo.io`, `rdap.org` (RFC 9082/9083) et le DNS inverse.
- **Détection des divergences et cache :** Signale les écarts de pays/ville entre bases (typiques de l'anycast ou des blocs réalloués), conserve un cache de 300 secondes et gère automatiquement la limite de `ip-api.com` (45 req/min via `X-Rl`/`X-Ttl`).
- **Mathématiques IP avancées :** Notation compressée/développée, entier, hexadécimal, binaire complet, classe/portée, sous-réseau `/24` ou `/64`, nombre d'hôtes utilisables et zone PTR.
- **Console Gemini intégrée :** Saisie de la clé API côté navigateur (`sessionStorage` optionnel) ou via `GEMINI_API_KEY`, test de latence, choix du modèle (`gemini-helium` par défaut, `gemini-4-hydrogen`, `gemini-4-neon`, `gemini-4-carbon`, `gemini-3.5-flash-lite`, `gemini-3.8-flash`), ton narratif et niveau de réflexion.
- **Trois thèmes en un clic :** **Light** (clair), **Dark** (sombre) et **Rainbow** (arc-en-ciel animé).
- **Outils réseau pratiques :** Bouton **Use My IP**, puces de test rapide, historique récent, lien OpenStreetMap, inspecteur JSON brut et export `.json`.

### Installation et lancement

```bash
cd ip_info_wizard

# Créer et activer l'environnement virtuel
python -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows

# Installer les dépendances
pip install -r requirements.txt

# Lancement par défaut sur toutes les interfaces IPv4 (0.0.0.0:5050)
python app.py

# Port générique automatique attribué par le système
python app.py --host 0.0.0.0 --port 0

# Mode local uniquement (recommandé sur un réseau partagé)
python app.py --host 127.0.0.1 --port 5050
```

### Variables d'environnement

- `GEMINI_API_KEY` : clé API Gemini côté serveur (facultative si saisie dans l'interface).
- `WIZARD_HOST` : interface d'écoute par défaut (`0.0.0.0`).
- `WIZARD_PORT` : port par défaut (`5050` ; `0` pour un port automatique).

### Mode d'emploi

1. Ouvrez l'URL affichée dans le terminal (ex. `http://127.0.0.1:5050/`).
2. Choisissez votre thème (**Light**, **Dark** ou **Rainbow**) en haut à droite.
3. Saisissez une IP, un domaine ou cliquez sur **Use My IP**, puis lancez **Search IP**.
4. Entrez votre clé API Gemini, vérifiez la connexion via **Test Connection**, puis cliquez sur **Generate 400w AI** (ou **Force Analyze** pour forcer une actualisation complète + l'analyse IA).
5. Dans le panneau **Wildcard Port & Force-Reply Node**, utilisez **Probe Port**, **Open & Bind**, puis copiez la commande `curl` pour tester les réponses JSON en direct.

### Sécurité & déploiement

- L'écoute sur `0.0.0.0` ou `::` rend le service accessible sur toutes vos interfaces réseau ; préférez `127.0.0.1` en test local ou configurez votre pare-feu.
- Avec Gunicorn, conservez un seul worker : `gunicorn --workers 1 --threads 8 --bind 0.0.0.0:5050 app:app`.
- Les adresses privées/non routables (`192.168.1.1`, etc.) n'interrogent pas les API externes.

---

## Deutsch

### Wofür ist die Anwendung gedacht?

**IP Information Wizard** ist eine **Flask**-Webanwendung zur umfassenden Analyse von IPv4-Adressen, IPv6-Adressen, Hostnamen und URLs. Sie bündelt Live-Geolokalisierung, ISP-/ASN-Eigentümerdaten, RDAP-Registrierungsinformationen (RIR), Reverse-DNS (PTR) sowie Binär- und CIDR-Berechnungen in einem einzigen Dashboard. Über das offizielle **`google-genai` SDK** und die Gemini Interactions API streamt die App anschließend eine rund 400 Wörter lange **Who / What / Where / Why / How / When**-Analyse über Standort, Netzwerkkontext und Routing-Architektur.

Zusätzlich enthält sie einen **Wildcard Force-Reply Node**: einen separaten Hintergrund-HTTP-Server, der direkt in der Oberfläche auf eine Wildcard-Schnittstelle (`0.0.0.0` oder `::`) und einen wählbaren oder automatischen Port (`0`) gebunden werden kann. Jede eingehende `GET`- oder `POST`-Anfrage wird sofort mit dem aktuellen IP-Dossier als JSON (sowie der neuesten KI-Analyse) beantwortet — **ohne dass jemals dein Gemini-API-Schlüssel ausgegeben wird**.

### Hauptfunktionen

- **Parallele Multi-Provider-Abfrage:** Ruft gleichzeitig `ipwho.is`, `ip-api.com`, `ipinfo.io`, `rdap.org` (RFC 9082/9083) und Reverse-DNS ab.
- **Abweichungserkennung & Caching:** Meldet Länder- oder Stadt-Abweichungen zwischen Datenbanken (häufig bei Anycast oder neu zugewiesenen Blöcken), nutzt einen 300-Sekunden-Speichercache und beachtet automatisch die `X-Rl`/`X-Ttl`-Rate-Limit-Header von `ip-api.com`.
- **IP-Mathematik:** Komprimierte/ausgeschriebene Schreibweise, Ganzzahl, Hexadezimalwert, vollständige Binärdarstellung, Netzwerkklasse, `/24`- bzw. `/64`-Subnetz, nutzbare Hosts und PTR-Zone.
- **Gemini-API-Widget:** Schlüssel im Browser eingeben (optional in `sessionStorage` für den aktuellen Tab) oder serverseitig per `GEMINI_API_KEY` setzen. Mit Verbindungstest, Modellauswahl (`gemini-helium` als Standard, `gemini-4-hydrogen`, `gemini-4-neon`, `gemini-4-carbon`, `gemini-3.5-flash-lite`, `gemini-3.8-flash`), Tonwahl und Thinking-Level-Steuerung.
- **Drei Themes per Klick:** Sofortiger Wechsel zwischen **Light**, **Dark** und animiertem **Rainbow**-Modus.
- **Netzwerk-Komfortfunktionen:** **Use My IP**, Schnellauswahl-Chips, Verlauf, OpenStreetMap-Link, Roh-JSON-Ansicht und `.json`-Export.

### Installation & Start

```bash
cd ip_info_wizard

# Virtuelle Umgebung erstellen und aktivieren
python -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows

# Abhängigkeiten installieren
pip install -r requirements.txt

# Standardstart auf IPv4-Wildcard (0.0.0.0:5050)
python app.py

# Wildcard mit automatisch zugewiesenem freiem Port
python app.py --host 0.0.0.0 --port 0

# Nur lokal erreichbar (empfohlen in öffentlichen/geteilten Netzen)
python app.py --host 127.0.0.1 --port 5050
```

### Umgebungsvariablen

- `GEMINI_API_KEY`: Optionaler serverseitiger Gemini-API-Schlüssel.
- `WIZARD_HOST`: Standard-Bind-Adresse (`0.0.0.0`).
- `WIZARD_PORT`: Standard-Port (`5050`; `0` wählt automatisch einen freien Port).

### Verwendung

1. Die im Terminal angezeigte URL im Browser öffnen (z. B. `http://127.0.0.1:5050/`).
2. Oben rechts zwischen **Light**, **Dark** und **Rainbow** wechseln.
3. IP-Adresse oder Domain eingeben (oder **Use My IP** klicken) und **Search IP** starten.
4. Gemini-API-Schlüssel einfügen, **Test Connection** ausführen und **Generate 400w AI** (bzw. **Force Analyze** für frische Abfrage + KI-Analyse) klicken.
5. Im Bereich **Wildcard Port & Force-Reply Node** mit **Probe Port** prüfen, **Open & Bind** starten und den generierten `curl`-Befehl kopieren.

### Sicherheitshinweise

- `0.0.0.0` und `::` öffnen den Dienst auf allen Netzwerkschnittstellen; nutze `127.0.0.1` oder eine Firewall für lokale Tests.
- Bei Gunicorn nur einen Worker verwenden: `gunicorn --workers 1 --threads 8 --bind 0.0.0.0:5050 app:app`.
- Private Adressen (wie `192.168.1.1`) überspringen externe Provider-Abfragen und liefern lokale IP-Mathematik sowie PTR-Daten.

---

## 中文

### 项目用途

**IP Information Wizard** 是一个基于 **Flask** 的高端网络情报 Web 应用，用于查询并分析任意 IPv4 地址、IPv6 地址、域名或 URL。它将多源实时地理位置、ISP/ASN 归属信息、RDAP 注册局记录（RIR）、反向 DNS（PTR）以及二进制/CIDR 数学运算集中展示在同一控制面板中，并通过官方 **`google-genai` SDK** 和 Gemini Interactions API 流式生成约 400 字的 **Who / What / Where / Why / How / When** 分析报告，解读该 IP 的位置背景、网络角色与路由架构。

此外，应用内置 **通配符强制响应节点（Wildcard Force-Reply Node）**：一个可在界面中直接启停的独立后台 HTTP 服务，支持绑定通配符地址（`0.0.0.0` 或 `::`）与动态端口（`0` 由系统自动分配）。任何发送至该端口的 `GET`/`POST` 请求都会收到当前 IP 的完整 JSON 档案与最新 AI 摘要，同时**绝不会泄露你的 Gemini API Key**。

### 核心功能

- **多源并发查询：** 使用线程池并行请求 `ipwho.is`、`ip-api.com`、`ipinfo.io`、`rdap.org`（RFC 9082/9083）与反向 DNS。
- **跨库差异检测与缓存：** 自动标注不同数据库间的国家或城市差异（常见于任播或重分配网段）；内置 300 秒内存缓存，并依据 `ip-api.com` 的 `X-Rl`/`X-Ttl` 响应头自动限流退避。
- **底层 IP 数学分析：** 提供压缩/展开格式、十进制整数、十六进制、完整二进制、网段类别、`/24` 或 `/64` 子网、可用主机数及 PTR 反向解析域。
- **Gemini API 控制台：** 支持在界面输入 Key（可选仅保存在当前标签页 `sessionStorage`）或通过服务器环境变量 `GEMINI_API_KEY` 提供；支持连接测试、模型切换（默认 `gemini-helium`，另含 `gemini-4-hydrogen`、`gemini-4-neon`、`gemini-4-carbon`、`gemini-3.5-flash-lite`、`gemini-3.8-flash`）、风格预设、思考等级控制及 SSE 流式输出。
- **三种主题一键切换：** **Light**（浅色）、**Dark**（深色）以及动态 **Rainbow**（彩虹棱镜）模式。
- **实用工具：** 一键获取本机公网 IP（**Use My IP**）、快捷目标标签、最近查询记录、OpenStreetMap 地图链接、原始 JSON 查看器与 `.json` 导出。

### 安装与运行

```bash
cd ip_info_wizard

# 创建并激活虚拟环境
python -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows

# 安装依赖
pip install -r requirements.txt

# 默认启动（绑定 IPv4 通配符 0.0.0.0:5050）
python app.py

# 使用通配符绑定并由系统自动分配可用端口（端口会打印在终端中）
python app.py --host 0.0.0.0 --port 0

# 仅限本机访问（在公共或共享网络下推荐）
python app.py --host 127.0.0.1 --port 5050
```

### 环境变量

- `GEMINI_API_KEY`：服务端可选 Gemini API Key，未在网页填写时作为后备。
- `WIZARD_HOST`：默认监听地址（`0.0.0.0`）。
- `WIZARD_PORT`：默认端口（`5050`；设为 `0` 自动分配空闲端口）。

### 使用步骤

1. 在浏览器中打开终端输出的访问地址（例如 `http://127.0.0.1:5050/`）。
2. 在右上角点击切换 **Light**、**Dark** 或 **Rainbow** 主题。
3. 输入 IP 地址或域名（或点击 **Use My IP**），然后点击 **Search IP**。
4. 在 **Gemini API Key & Engine** 面板填写 API Key，点击 **Test Connection** 验证后，点击 **Generate 400w AI** 生成流式分析（或点击 **Force Analyze** 强制跳过缓存并一次性完成查询与分析）。
5. 在 **Wildcard Port & Force-Reply Node** 面板中，先点击 **Probe Port** 测试端口，再点击 **Open & Bind** 启动响应服务，复制生成的 `curl` 命令即可测试 JSON 返回。

### 安全与部署提示

- 绑定 `0.0.0.0` 或 `::` 会将服务暴露在所有网络接口上；本地调试建议使用 `127.0.0.1` 并配合防火墙控制访问。
- 如使用 Gunicorn 部署，请保持单进程模式（`gunicorn --workers 1 --threads 8 --bind 0.0.0.0:5050 app:app`），以确保内存缓存与后台响应节点状态一致。
- 私有/保留地址（如 `192.168.1.1`）会跳过外部 API 查询，仅展示本地数学计算与 PTR 记录。

---

## 日本語

### このアプリの目的

**IP Information Wizard** は、任意の IPv4 / IPv6 アドレス、ホスト名、URL を総合的に調査するための **Flask** 製ネットワークインテリジェンス Web アプリケーションです。位置情報、ISP/ASN 所有者情報、RDAP レジストリ記録（RIR）、逆引き DNS（PTR）、2進数・CIDR 計算をひとつの画面に統合し、公式の **`google-genai` SDK** と Gemini の Interactions API を使って、対象 IP の所在地・ネットワーク特性・ルーティング構造を解説する約 400 語の **Who / What / Where / Why / How / When** レポートをストリーミング生成します。

さらに **Wildcard Force-Reply Node** を内蔵しています。UI から操作できる独立したバックグラウンド HTTP サーバーで、ワイルドカードアドレス（`0.0.0.0` または `::`）と任意または自動割り当てポート（`0`）にバインドし、すべての `GET`/`POST` リクエストに対して最新の IP 情報 JSON と AI 解析結果を即座に返します（**Gemini API キーは一切出力されません**）。

### 主な機能

- **マルチソース並列検索:** `ipwho.is`、`ip-api.com`、`ipinfo.io`、`rdap.org`（RFC 9082/9083）、逆引き DNS をスレッドプールで並列取得します。
- **差異検出とキャッシュ:** エニーキャストや再割り当てブロックで起きやすい国・都市情報の不一致を自動通知します。300 秒のメモリキャッシュと、`ip-api.com` の `X-Rl`/`X-Ttl` ヘッダーによるレート制限待機機能を備えています。
- **IP 数学計算:** 短縮・展開表記、整数値、16進数、2進数全体、クラス/スコープ、`/24`・`/64` サブネット、利用可能ホスト数、PTR 逆引きゾーンを表示します。
- **Gemini API ウィジェット:** ブラウザ上でのキー入力（現在のタブ限定の `sessionStorage` 保存に対応）またはサーバーの `GEMINI_API_KEY` を利用可能。接続テスト、モデル選択（既定は `gemini-helium`、ほか `gemini-4-hydrogen` / `gemini-4-neon` / `gemini-4-carbon` / `gemini-3.5-flash-lite` / `gemini-3.8-flash`）、文体プリセット、Thinking Level 設定に対応しています。
- **ワンクリック 3 テーマ:** **Light**（ライト）、**Dark**（ダーク）、アニメーション付きの **Rainbow**（レインボー）を即座に切り替えられます。
- **便利機能:** **Use My IP**（自分のグローバル IP 検出）、クイック検索チップ、履歴、OpenStreetMap リンク、生 JSON インスペクター、`.json` エクスポート機能。

### インストールと起動

```bash
cd ip_info_wizard

# 仮想環境の作成と有効化
python -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows

# 依存関係のインストール
pip install -r requirements.txt

# 既定起動（IPv4 ワイルドカード 0.0.0.0:5050）
python app.py

# OS が自動で割り当てた空きポートでワイルドカード待ち受け
python app.py --host 0.0.0.0 --port 0

# ローカル接続のみ許可（共有・公衆ネットワーク環境で推奨）
python app.py --host 127.0.0.1 --port 5050
```

### 環境変数

- `GEMINI_API_KEY`: サーバー側の Gemini API キー（画面で未入力の場合に利用）。
- `WIZARD_HOST`: 既定のバインド先（`0.0.0.0`）。
- `WIZARD_PORT`: 既定のポート番号（`5050`、`0` を指定すると空きポートを自動選択）。

### 使い方

1. ターミナルに表示された URL（例：`http://127.0.0.1:5050/`）をブラウザで開きます。
2. 右上のボタンで **Light**・**Dark**・**Rainbow** のテーマを切り替えます。
3. IP アドレスやドメインを入力（または **Use My IP** をクリック）し、**Search IP** を押します。
4. **Gemini API Key & Engine** に API キーを入力し、**Test Connection** で疎通確認してから **Generate 400w AI** を押します（キャッシュを無視して最新取得と AI 解析を連続実行する場合は **Force Analyze**）。
5. **Wildcard Port & Force-Reply Node** で **Probe Port** による確認後、**Open & Bind** をクリックし、表示された `curl` コマンドで JSON 応答を確認できます。

### セキュリティ・運用上の注意

- `0.0.0.0` や `::` を指定すると全ネットワークインターフェースで待ち受けます。ローカル検証では `127.0.0.1` やファイアウォールの併用を推奨します。
- Gunicorn で運用する場合は、キャッシュとバックグラウンド応答サーバーの整合性を保つためワーカー数を `1` にしてください：`gunicorn --workers 1 --threads 8 --bind 0.0.0.0:5050 app:app`。
- プライベート IP（例：`192.168.1.1`）は外部 API への問い合わせをスキップし、ローカル計算と PTR のみ表示します。
