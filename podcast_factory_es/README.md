# Podcast Factory (ESPAÑOL): generación de podcasts en RunPod

Variante en **español** del pipeline. Genera episodios de **~15 min** (primera calibración) con **2 voces** (HOST = María, GUEST = Sergio).
- **Guiones:** `Qwen2.5-32B-Instruct-AWQ` (escribe en español).
- **Voz:** `canopylabs/3b-es_it-ft-research_release` (Orpheus multilingüe es/it, **gated**) con decodificador `SNAC`, sobre vLLM.

> ⚠️ **Research preview**: la calidad de la voz en español aún no está medida. Esto es una PRUEBA de 1 episodio. Mide los minutos reales y ajusta `target` antes de hacer tandas grandes.

**Voces del modelo es/it:** español → `Maria`, `Sergio`, `Javi` · italiano → `Pietro`, `Giulia`, `Carlo`. Se cambian en `V = {...}` en `pod/tts.py`.

Usa **N GPUs en paralelo**: cada pod genera una parte y se borra en cuanto su RAR está en tu PC y verificado.

---

## 1. Estructura

```
podcast_factory/
├── launch_multi.sh        # Orquestador (corre en tu PC): despliega pods, reparte, vigila, descarga, verifica, borra
├── .env.example           # Plantilla de claves -> cópiala a .env
├── .gitignore
├── pod/                   # Lo que se sube y corre en cada pod
│   ├── setup.sh           # Instala ffmpeg/rar, venvs (vLLM 0.7.3) y baja los modelos con reintentos
│   ├── run.sh             # setup -> guiones -> audio -> RAR + SHA256 -> CHAIN_OK
│   ├── gen_scripts.py     # Guion por segmentos (10), filtros anti-relleno/anti-inventos, ~5,430 palabras
│   └── tts.py             # TTS por lotes, validación por fragmento (4 intentos), loudnorm, MP3 64k mono
├── topics/
│   ├── gen_topics.py      # Genera topics_200.json (3 pilares: finanzas, IA para monetizar, predicciones)
│   └── topics_200.json    # Lista de episodios: id, pillar, title, topic, angle
├── tools/
│   ├── status.sh          # Saldo, gasto/hora y pods de la cuenta
│   └── kill_podcast_pods.sh  # Parada de emergencia: borra los pods "podcast-*"
└── runs/<fecha_hora>/     # Logs de cada corrida (launch.log, stats, pods.txt)
```

---

## 2. Requisitos (una sola vez)

| Qué | Para qué | Cómo |
|---|---|---|
| **Git Bash** | Correr los scripts en Windows | Viene con Git for Windows |
| **Python 3** | Repartir temas y armar resúmenes | `python --version` debe responder |
| **WinRAR** | Comprobar los RAR descargados | Debe existir `C:\Program Files\WinRAR\UnRAR.exe` |
| **Cuenta RunPod con saldo** | GPUs | ≥ **$5** para 200 episodios |
| **API key de RunPod** | Desplegar y borrar pods | runpod.io → Settings → API Keys → *Create* (permiso Read/Write) |
| **Cuenta Hugging Face + token** | Bajar los modelos | huggingface.co → Settings → Access Tokens → *Read* |
| **Acceso al modelo es/it** | Es un modelo **gated** | Abre `huggingface.co/canopylabs/3b-es_it-ft-research_release` → *Agree and access* (con la misma cuenta del `HF_TOKEN`) |
| **Clave SSH** | Entrar a los pods | Ver el paso 3.2 |
| **Espacio en disco** | Recibir los RAR | ~15 MB por episodio (~3.2 GB para 200) |

---

## 3. Instalación

### 3.1 Copiar el proyecto
Copia la carpeta `podcast_factory` donde quieras, idealmente en un disco con espacio. En Git Bash:
```bash
cd /c/Users/Steven/Podcasts_2026/podcast_factory
```

### 3.2 Clave SSH (si no existe `~/.ssh/runpod_ed25519`)
```bash
ssh-keygen -t ed25519 -f ~/.ssh/runpod_ed25519 -N "" -C runpod
```
No hace falta subirla a RunPod: el script la inyecta en cada pod (variable `PUBLIC_KEY`).

### 3.3 Claves
```bash
cp .env.example .env
notepad .env        # pega tu RUNPOD_API_KEY y tu HF_TOKEN
```
`.env` nunca se sube a los pods ni a ningún otro sitio. Solo el token de HF se copia a cada pod mientras corre, para bajar los modelos.

### 3.4 Comprobar
```bash
bash tools/status.sh     # debe mostrar tu clientBalance
```

---

## 4. Uso

### ESTA PRUEBA: 1 podcast en español de ~15 min (1 pod × 1 episodio), ~8–15 min de reloj, ~$0.15–0.30
```bash
cd /c/Users/Steven/Podcasts_2026/podcast_factory_es
TOPICS=topics/topics_es_test.json LIMIT=1 bash launch_multi.sh 1
```
El RAR sale como `Podcasts_part1.rar` en `OUT` (por defecto `C:\Users\Steven\Podcasts_2026`), con `audio/es001_*.mp3`, el guion `.txt` y `durations.csv`. **Revisa los minutos reales** en `durations.csv` / el resumen; si no dan ~15 min, ajusta `target` (línea del `2350`) en `pod/gen_scripts.py`.

### Corrida completa: 200 episodios en 4 GPUs
```bash
bash launch_multi.sh 4
```
- **No cierres la terminal ni apagues la PC**: la descarga y el borrado de los pods se hacen desde aquí.
- Desactiva la suspensión de Windows: Configuración → Sistema → Inicio/apagado y suspensión → *Nunca*.
- Resultado: `Podcasts_part1..4.rar` en `OUT` (por defecto `C:\Users\Steven\Podcasts_2026`). Cada uno contiene `audio/`, `scripts/` y `durations.csv`.
- Al final imprime un resumen (minutos, faltantes/dudosos) y el estado de la cuenta, que debe mostrar `"pods":[]`.

### Opciones (variables de entorno o en `.env`)
| Variable | Por defecto | Efecto |
|---|---|---|
| `LIMIT` | 0 (todo) | Episodios por parte (para pruebas) |
| `DEADLINE_H` | 4 | Pasadas esas horas, borra todos los pods |
| `OUT` | `/c/Users/Steven/Podcasts_2026` | Carpeta donde se guardan los RAR |
| `TOPICS` | `topics/topics_200.json` | Lista de episodios a generar |

### Otros temas o cantidades
1. Edita las listas de `topics/gen_topics.py` (subjects/angles y la cantidad por pilar).
2. `cd topics && python gen_topics.py`, que regenera `topics_200.json`.
3. O crea tu propio JSON con el mismo formato (`id`, `pillar`, `title`, `topic`, `angle`) y pásalo con `TOPICS=topics/mio.json`.

Para cambiar las voces: `V = {"HOST": "Maria", "GUEST": "Sergio"}` en `pod/tts.py`. Voces es/it: Maria, Sergio, Javi (español); Pietro, Giulia, Carlo (italiano).
Para cambiar la duración: el valor por defecto `2350` (palabras) en `pod/gen_scripts.py`, y `SEG=6` (nº de segmentos). El ritmo real del modelo en español **aún no está medido**: tras la primera prueba, mira los minutos de `durations.csv` y escala `target` proporcionalmente (ej. si 2350 palabras dieron 12 min y quieres 15, usa ~2940).

---

## 5. Qué pasa en cada pod (`pod/run.sh`)
1. `setup.sh`: apt (ffmpeg, rar), venv `v` (vLLM 0.7.3, transformers 4.49, snac) y venv `dlv` (hf_xet) para descargar **Orpheus (15 GB)**, **SNAC** y **Qwen 32B AWQ (19 GB)**, con `timeout` y hasta 15 reintentos. Si falla, lo intenta una vez más.
2. `gen_scripts.py N`: plan de 10 segmentos por episodio, genera cada segmento en lote, limpia y recorta. Se reintenta 1 vez.
3. Borra Qwen para liberar disco.
4. `tts.py`: grupos de 25 episodios, cada fragmento de ≤240 caracteres se valida (duración esperada, códigos SNAC válidos), con hasta 4 intentos. Se reintenta hasta 3 veces y retoma por episodio.
5. Arma `Podcasts_partK/`, `rar -m0`, `rar t` y `sha256sum`, y escribe `CHAIN_OK`.

El orquestador espera `CHAIN_OK`, baja el RAR con `sftp reget` (reanudable), compara el SHA256, lo prueba con UnRAR y **borra el pod**.

---

## 6. Seguridad del gasto
- Cada pod se borra en cuanto su parte está descargada y verificada.
- Si una parte falla, despliega **1 pod de reemplazo**. Si vuelve a fallar, la marca `failed_K` y borra el pod.
- **Guardián**: borra todos los pods si pasa `DEADLINE_H` o si el saldo baja de **$0.80**.
- Al terminar, vuelve a borrar todo lo que esté en `runs/<fecha>/pods.txt`.
- Emergencia manual: `bash tools/kill_podcast_pods.sh`.

---

## 7. Costos y tiempos medidos

| Corrida | GPUs | Tiempo | Costo | Resultado |
|---|---|---|---|---|
| 200 episodios (25-26 nov 2026) | 1× A40 | 6 h 40 min | $3.85 | 200 eps, 26-32 min (objetivo 5,150 palabras), 0 faltantes |
| Prueba 2 episodios (26 nov 2026) | A40 + RTX 6000 Ada | 13 min | $0.39 | 29.4 y 31.5 min (objetivo 5,430), 0 faltantes |
| **Estimado** 200 episodios | 4× A40 | ~1.5–1.8 h | ~$4.3–4.6 | (sin medir) |

GPUs que acepta, en orden: A40 ($0.59/h), RTX A6000, L40S, RTX 6000 Ada (~$1.09/h). Si solo hay GPUs caras, el costo sube.
No sirven GPUs de 24 GB (4090, 3090, A5000): Qwen 32B no cabe.

---

## 8. Problemas conocidos y solución

| Síntoma | Causa | Qué hacer |
|---|---|---|
| `NO_GPU_AVAILABLE` | RunPod sin stock de esas GPUs | Reintenta más tarde o con menos GPUs: `bash launch_multi.sh 2` |
| `NOT ENOUGH DISK` | Poco espacio en `OUT` | Libera espacio o usa `OUT=/d/carpeta` |
| `RunPod API key rejected` | Clave mala o revocada | Revisa `.env` |
| `CHAIN_FAIL setup` | Falló la descarga de HF (token o acceso a Orpheus) | Revisa el token y el acceso al modelo restringido; ver `runs/<fecha>/fail_partK.log` |
| `CHAIN_FAIL scripts` / `tts` | Error de vLLM o falta de memoria | Ver `fail_partK.log`; el pod de reemplazo lo reintenta solo |
| La terminal se cerró a mitad | Se cortó el orquestador | `bash tools/status.sh`; si quedan pods, `bash tools/kill_podcast_pods.sh` |

Lecciones de las corridas anteriores (ya resueltas en el código):
- Sin `PUBLIC_KEY` el pod no arranca SSH.
- `pkill -f X` dentro de un comando SSH se mata a sí mismo.
- Las descargas HTTP de HF se colgaban; por eso se usa hf_xet con `timeout` y reintentos.
- Triton necesita `setuptools<80`.
- Al detener un pod con `volumeInGb:0` se borra su disco, así que no se puede "pausar y seguir".

---

## 9. Después de cada corrida
- `bash tools/status.sh` debe mostrar `"pods":[]`.
- Si compartiste las claves con alguien o en un chat, **rótalas**: RunPod → API Keys y HF → Access Tokens.
- Los logs quedan en `runs/`; puedes borrarlos.
