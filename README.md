# Podcast Factory

Generador masivo de podcasts formato **host : invitado** sobre GPUs en la nube (RunPod).
Los guiones los escribe **Qwen2.5-32B-Instruct-AWQ** y la voz la pone **Orpheus 3B + SNAC** sobre vLLM.
Un orquestador local (`launch_multi.sh`, Git Bash) despliega N pods en paralelo, reparte el trabajo,
descarga y verifica cada RAR, y **borra cada pod** en cuanto termina para no gastar de más.

## Contenido

| Carpeta | Qué es |
|---|---|
| [`podcast_factory/`](podcast_factory/) | Versión **inglés**, probada. 200 episodios de ~30 min generados en nov 2026 (1× A40, 6 h 40, $3.85). Voces Orpheus: tara/leo. |
| [`podcast_factory_es/`](podcast_factory_es/) | Variante **español** (voz `canopylabs/3b-es_it-ft-research_release`, *gated*). Aún **sin calibrar en GPU** — correr la prueba de 1 episodio primero. Voces: Maria/Sergio. |

Cada carpeta tiene su propio `README.md` con requisitos, instalación, uso, costos y problemas conocidos.

## Empezar rápido

```bash
# Inglés — prueba barata (2 pods × 1 episodio, ~13 min, ~$0.40)
cd podcast_factory
cp .env.example .env   # pon tu RUNPOD_API_KEY y tu HF_TOKEN
LIMIT=1 bash launch_multi.sh 2
```

```bash
# Español — prueba de 1 episodio (~8-15 min, ~$0.15-0.30)
cd podcast_factory_es
cp .env.example .env
TOPICS=topics/topics_es_test.json LIMIT=1 bash launch_multi.sh 1
```

## Requisitos (resumen)

Git Bash · Python 3 · WinRAR (`UnRAR.exe`) · cuenta RunPod con saldo · API key de RunPod ·
cuenta Hugging Face + token · acceso aceptado a los modelos Orpheus (*gated*) · clave SSH · ~15 MB de disco por episodio.

Detalle completo en el `README.md` de cada carpeta.

## Seguridad

- Las claves van en `.env` (ignorado por git). **Nunca** las pongas en ningún archivo versionado.
- `.env.example` trae solo placeholders.
- Si una clave se expuso alguna vez, **rótala**: RunPod → API Keys y Hugging Face → Access Tokens.

## Instalar con Claude Code

Ver [`CLAUDE.md`](CLAUDE.md) — guía paso a paso para que Claude Code clone, configure y haga la prueba barata en otra máquina.
