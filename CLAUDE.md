# Guía para Claude Code: instalar y correr Podcast Factory

Esta guía es para un agente **Claude Code** (o una persona) que va a dejar este proyecto listo en una
máquina nueva. El proyecto corre desde **Windows + Git Bash** y usa GPUs en la nube (**RunPod**); la
PC local solo orquesta. Sigue los pasos en orden. **Confirma con el usuario antes de cualquier paso
que despliegue o borre pods, o que gaste dinero, y cita siempre los costos.**

---

## 0. Qué hace y qué NO hace este repo

- **Hace:** genera episodios de podcast (guion + audio MP3) desplegando pods GPU en RunPod, descargándolos
  como RAR a la PC, verificándolos y borrando los pods.
- **NO hace:** no corre modelos en la PC local. La PC solo necesita Git Bash, Python 3, WinRAR y claves.
- Dos variantes: `podcast_factory/` (inglés, probado) y `podcast_factory_es/` (español, sin calibrar).

---

## 1. Comprobar requisitos locales

Corre en Git Bash y reporta cuáles faltan (no instales nada sin avisar al usuario):

```bash
git --version
python --version                      # debe responder (Python 3)
ls "/c/Program Files/WinRAR/UnRAR.exe"   # debe existir para verificar los RAR
ls ~/.ssh/runpod_ed25519 2>/dev/null  # clave SSH para los pods (se crea en el paso 3)
```

Si falta algo:
- **Git Bash:** se instala con Git for Windows (https://git-scm.com/download/win).
- **Python 3:** https://www.python.org/downloads/ (marca "Add to PATH").
- **WinRAR:** https://www.win-rar.com/ (el proyecto usa `UnRAR.exe` para probar los RAR).

---

## 2. Clonar el repo

```bash
cd /c/Users/<usuario>        # o el disco donde haya espacio
git clone <URL_DEL_REPO> podcast-factory
cd podcast-factory
```

Elige la variante:
- Inglés → `cd podcast_factory`
- Español → `cd podcast_factory_es`

---

## 3. Clave SSH para los pods

Solo si no existe `~/.ssh/runpod_ed25519`:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/runpod_ed25519 -N "" -C runpod
```

No hace falta subirla a RunPod: el orquestador la inyecta en cada pod (variable `PUBLIC_KEY`).

---

## 4. Claves (secretos) — el usuario las pone, nunca tú

Las claves **nunca** pasan por el agente ni se escriben en archivos versionados.

```bash
cp .env.example .env
notepad .env        # el USUARIO pega su RUNPOD_API_KEY y su HF_TOKEN
```

- `RUNPOD_API_KEY`: runpod.io → Settings → API Keys → *Create* (permiso Read/Write).
- `HF_TOKEN`: huggingface.co → Settings → Access Tokens → *Read*.
- **Acceso a los modelos *gated*** (con la MISMA cuenta del token):
  - Inglés: abrir `huggingface.co/canopylabs/orpheus-3b-0.1-ft` → *Agree and access*.
  - Español: abrir `huggingface.co/canopylabs/3b-es_it-ft-research_release` → *Agree and access*.
- La cuenta de RunPod necesita saldo (≥ **$5** para una tanda de 200 episodios).

`.env` está en `.gitignore`: no se sube a git ni a los pods. Solo el `HF_TOKEN` se copia a cada pod
mientras corre, para bajar los modelos.

---

## 5. Comprobar la cuenta

```bash
bash tools/status.sh     # debe mostrar tu clientBalance y "pods":[]
```

Si falla con "RunPod API key rejected", la clave en `.env` está mal o revocada.

---

## 6. Prueba barata (SIEMPRE antes de una tanda grande — confirmar costo con el usuario)

```bash
# Inglés: 2 pods × 1 episodio, ~13 min, ~$0.40
LIMIT=1 bash launch_multi.sh 2
```

```bash
# Español: 1 pod × 1 episodio, ~8-15 min, ~$0.15-0.30
TOPICS=topics/topics_es_test.json LIMIT=1 bash launch_multi.sh 1
```

- **No cierres la terminal ni dejes dormir la PC**: la descarga y el borrado de pods se hacen desde aquí.
  (Windows → Configuración → Sistema → Inicio/apagado y suspensión → *Nunca*.)
- Resultado: `Podcasts_part*.rar` en `OUT` (por defecto `C:\Users\Steven\Podcasts_2026`), con `audio/`,
  el guion y `durations.csv`.
- **Español:** revisa los minutos reales en `durations.csv`. Si no dan ~15 min, ajusta `target` (el `2350`)
  en `pod/gen_scripts.py` proporcionalmente antes de escalar.

---

## 7. Tanda completa (solo tras una prueba OK y con OK explícito del usuario)

```bash
bash launch_multi.sh 4      # 200 episodios en 4 GPUs, ~1.5-1.8 h, ~$4.3-4.6 (estimado)
```

Opciones (env vars o en `.env`): `LIMIT` (episodios por parte), `DEADLINE_H` (default 4 h), `OUT`
(carpeta de salida), `TOPICS` (lista de episodios).

---

## 8. Seguridad del gasto (ya está en el código, pero verifícalo)

- Cada pod se borra al descargar y verificar su parte.
- Guardián: borra todos los pods si pasa `DEADLINE_H` o si el saldo baja de **$0.80**.
- Al terminar, `bash tools/status.sh` debe mostrar `"pods":[]`.
- Parada de emergencia manual: `bash tools/kill_podcast_pods.sh`.

---

## 9. Después de correr

- Confirma `"pods":[]` con `tools/status.sh` (no dejes GPUs encendidas gastando).
- Los RAR quedan en `OUT`; los logs en `runs/` (se pueden borrar).
- Si alguna clave se compartió, **rótala** en RunPod y Hugging Face.

---

## Reglas de contenido (importante)

Mismas reglas en ambas variantes: no inventar estadísticas ni credenciales, las predicciones se
presentan como escenarios, y nada de asesoría financiera tajante. Están aplicadas en los filtros de
`pod/gen_scripts.py`.

---

## Mapa rápido de archivos

| Archivo | Rol |
|---|---|
| `launch_multi.sh` | Orquestador local: despliega, reparte, vigila, descarga, verifica, borra. |
| `pod/setup.sh` | Dentro del pod: instala deps y baja los modelos (Orpheus, SNAC, Qwen 32B AWQ). |
| `pod/run.sh` | Dentro del pod: setup → guiones → audio → RAR + SHA256 → `CHAIN_OK`. |
| `pod/gen_scripts.py` | Genera el guion por segmentos (filtros anti-relleno / anti-invento). |
| `pod/tts.py` | TTS por lotes con validación por fragmento; MP3 64k mono. Voces en `V = {...}`. |
| `topics/gen_topics.py` | Regenera `topics_200.json` (3 pilares). |
| `tools/status.sh` | Saldo, gasto/hora y pods de la cuenta. |
| `tools/kill_podcast_pods.sh` | Borra todos los pods `podcast-*` (emergencia). |

Para el detalle completo, lee el `README.md` de cada carpeta.
