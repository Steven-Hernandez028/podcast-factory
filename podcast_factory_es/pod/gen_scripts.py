import json, re, os, sys, unicodedata
from vllm import LLM, SamplingParams


def fold(s):  # quita acentos solo para FILTRAR (el texto de salida conserva los acentos)
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))

SEG = 6
OUT = "/workspace/scripts"
SYS = """Escribes dialogo hablado, natural y concreto, para un podcast en ESPANOL (espanol neutro latinoamericano). Dos personas ficticias:
HOST (Lucia): curiosa, cercana, un poco esceptica; pide detalles concretos.
GUEST (Mateo): practico, habla claro, con humor seco. Es solo un invitado normal: nunca le des a ninguno un cargo, titulo, credencial, cliente, empleador ni carrera pasada.
Reglas:
- Cada linea empieza con "HOST:" o "GUEST:". Nada mas: sin titulos, markdown, acotaciones ni indicaciones de musica.
- Nunca inventes estadisticas, estudios, citas, personas reales con nombre, ni historias de exito personales. Ilustra con ejemplos claramente hipoteticos ("digamos que alguien gana tres mil al mes").
- Las predicciones son escenarios con incertidumbre, nunca certezas. Nada de ingresos o rendimientos garantizados, ni valores o acciones concretas.
- Escribe los numeros y simbolos como palabras habladas. Sin URLs, sin emojis, sin abreviaturas que suenen raras en voz alta.
- Los montos de los ejemplos deben ser realistas y las cuentas tienen que cuadrar.
- Nunca menciones un sitio web, patrocinador, boletin, redes sociales ni notas del programa.
- Nunca te refieras al segmento, al guion o al plan, y nunca anuncies lo que viene despues.
- Los turnos del invitado suelen ser de tres a seis frases con razonamiento real; el HOST reacciona al punto concreto, lo rebate, o aporta un contraejemplo en vez de repetirlo.
- No empieces los turnos con Exacto, Exactamente, Claro, Por supuesto, Totalmente, Sin duda, Tienes razon, Entiendo, Tiene sentido, Buena pregunta ni Buen punto.
- Varia la longitud de los turnos. A veces discrepa. Desarrolla los ejemplos paso a paso. Evita el relleno de elogios y no repitas puntos ya dichos.
- Usa espanol correcto con sus acentos y signos de apertura (¿ ¡).
- De vez en cuando (como mucho dos veces) usa <laugh>, <chuckle> o <sigh>."""
ALLOWED = re.compile(r"<(?!(?:laugh|chuckle|sigh)>)[^>]*>")
TRANS = {0x2018: "'", 0x2019: "'", 0x201c: '"', 0x201d: '"', 0x2013: ", ", 0x2014: ", "}
KEEP = "A-Za-z0-9\\x20-\\x7eÀ-ſ¿¡"  # ASCII imprimible + latino acentuado + ¿ ¡

# FILL se evalua sobre la version SIN acentos (fold) del inicio de la linea.
FILL = re.compile(r"^(?:(?:exacto|exactamente|claro|claro que si|por supuesto|totalmente|sin duda|definitivamente|cierto|desde luego|obvio|tienes razon|entiendo|entendido|tiene sentido|me parece|buena pregunta|buen punto|que buen (?:punto|ejemplo|pregunta)|muy buen (?:punto|ejemplo|pregunta))[.,!]+\s*)+(?:(?:y|asi que|entonces|pues)\s+)?", re.I)
# BAD se evalua sobre la version SIN acentos: escribir los patrones en ASCII.
BAD = re.compile(r"estudios?\s+(?:muestran|encontraron|sugieren|indican|dicen)|segun\s+(?:un|el|los|las)\s+(?:estudio|estudios|datos|investigaci)|investigacion(?:es)?\s+(?:muestra|muestran|sugiere|encontr)|estadisticas?\s+(?:muestran|dicen|indican)|encuestas?\s+(?:muestran|encontraron)|nuestro sitio|notas del programa|suscrib|redes sociales|(?:ingreso|retorno|rendimiento|rentabilidad|ganancia)s?\s+garantizad|anos de experiencia|mis clientes?|uno de mis|proximo segmento|este segmento|nuestro plan|\d+\s*%", re.I)


def clean(x):
    x = re.sub(r"50\s*[/-]\s*30\s*[/-]\s*20", "cincuenta treinta veinte", x)
    # recorta el relleno inicial: mide sobre el fold y quita esa misma cantidad del original
    m = FILL.match(fold(x))
    if m:
        x = x[m.end():]
    keep = [q for q in re.split(r"(?<=[.!?])\s+", x) if not BAD.search(fold(q))]
    y = " ".join(keep).strip()
    return y[:1].upper() + y[1:] if y else y


def fix(s):
    return re.sub(r"\b(?:ia|ai)\b", "IA", s, flags=re.I)


def parse(t):
    r = []
    for line in t.splitlines():
        m = re.match(r"^\W*(HOST|GUEST)(?:\s*\([^)]*\))?\W*?:[\s*]*(.+)$", line.strip())
        if not m:
            continue
        x = ALLOWED.sub("", m[2])
        x = re.sub(r"\[[^\]]*\]|\([^)]*\)|[*_#`]", "", x).translate(TRANS)
        x = re.sub(r"\s+", " ", re.sub(fr"[^{KEEP}]", "", x)).strip()
        x = clean(x)
        if len(re.findall(r"[A-Za-zÀ-ſ]+", x)) >= 2:
            r.append([m[1], x])
    return r


def wc(e):
    return sum(len(t.split()) for _, t in e["turns"])


def seg_prompt(e, i, words, extra=False):
    tail = "\n".join(f"{s}: {t}" for s, t in e["turns"][-8:])
    plan = "\n".join(f"{k+1}. {b}" for k, b in enumerate(e["beats"]))
    if extra:
        where = "Continua la conversacion con un ejemplo hipotetico nuevo y detallado y una objecion del oyente que aun no se haya tratado. No te despidas."
    elif i == 0:
        where = "Esta es la apertura. Empieza con un gancho, luego Lucia presenta brevemente el programa y a Mateo, y entran al tema."
    elif i == SEG - 1:
        where = "Este es el cierre: resumen, una accion para esta semana, un recordatorio de que esto es informacion general y no asesoria financiera, y despedida."
    else:
        where = "Este es el centro del episodio. Continua directo: sin saludo, sin presentacion, sin resumen, sin despedida."
    beat = "ejemplo extra" if extra else e["beats"][i]
    return f"""Episodio: "{e['title']}"
Plan completo (para contexto, no te adelantes):
{plan}

El dialogo hasta ahora termina con:
{tail or '(nada todavia)'}

Escribe SOLO este segmento ahora: {beat}
{where}
Longitud: unas {words} palabras, mas o menos {max(5, words // 45)} turnos. Desarrollalo a fondo."""


def main():
    n = int(sys.argv[1])
    target = int(sys.argv[2]) if len(sys.argv) > 2 else 2350  # ~15 min; calibrar con los minutos reales
    os.makedirs(OUT, exist_ok=True)
    eps = [e for e in json.load(open("/workspace/topics.json"))[:n]
           if not os.path.exists(f"{OUT}/{e['id']}.json")]
    if not eps:
        print("SCRIPTS_OK nothing to do")
        return
    for e in eps:
        e["title"], e["topic"] = fix(e["title"]), fix(e["topic"])
    llm = LLM("/workspace/qwen32", gpu_memory_utilization=0.93, max_model_len=8192,
              enable_prefix_caching=True, seed=7)

    def chat(prompts, mt, temp=0.8):
        p = SamplingParams(temperature=temp, top_p=0.95, repetition_penalty=1.05, max_tokens=mt)
        ms = [[{"role": "system", "content": SYS}, {"role": "user", "content": x}] for x in prompts]
        return [o.outputs[0].text for o in llm.chat(ms, p, use_tqdm=False)]

    plans = chat([f"""Planea un episodio de podcast titulado "{e['title']}" para oyentes que manejan su dinero en 2026. Tema: {e['topic']}. Enfoque: {e['angle']}.
Lista exactamente {SEG} segmentos de conversacion distintos, numerados del 1 al {SEG}, uno por linea. Cada uno: una afirmacion o pregunta concreta mas el ejemplo hipotetico concreto que se usa. Sin solaparse. El segmento {SEG} es resumen y una accion. Devuelve solo la lista; aqui no aplica el formato de lineas de dialogo. Escribe en espanol.""" for e in eps], 900, 0.7)
    for e, p in zip(eps, plans):
        b = [m.strip() for m in re.findall(r"^\W*\d+[.)]\s*(.+)$", p, re.M)][:SEG]
        while len(b) < SEG:
            b.append(f"otro aspecto practico distinto de {e['topic']}")
        e["beats"], e["turns"] = b, []
    for i in range(SEG - 1):
        words = [max(220, int((target * 0.94 - wc(e)) / (SEG - 1 - i))) for e in eps]
        outs = chat([seg_prompt(e, i, w) for e, w in zip(eps, words)], 1500)
        for e, o in zip(eps, outs):
            t = parse(o)
            if len(t) > 3 and not t[-1][1].endswith((".", "?", "!", '"')):
                t = t[:-1]
            while len(t) > 2 and wc(e) + sum(len(x.split()) for _, x in t) > target * 0.97:
                t = t[:-1]
            e["turns"] += t
        print("seg", i + 1, flush=True)
    for _ in range(5):
        short = [e for e in eps if wc(e) < target * 0.92]
        if not short:
            break
        for e, o in zip(short, chat([seg_prompt(e, 0, 500, True) for e in short], 1500)):
            e["turns"] += parse(o)
    for e, o in zip(eps, chat([seg_prompt(e, SEG - 1, 300) for e in eps], 900)):
        e["turns"] += parse(o)
    for e in eps:
        seen, t2 = set(), []
        for s, t in e["turns"]:
            k = t.lower()
            if len(k) > 40 and k in seen:
                continue
            seen.add(k)
            t2.append([s, t])
        e["turns"] = t2
        e["words"] = wc(e)
        json.dump(e, open(f"{OUT}/{e['id']}.json", "w"), indent=1)
        with open(f"{OUT}/{e['id']}.txt", "w") as f:
            f.write(e["title"] + "\n\n" + "\n\n".join(f"{s}: {t}" for s, t in t2))
    w = sorted(e["words"] for e in eps)
    print("SCRIPTS_OK", len(eps), "words min/med/max", w[0], w[len(w) // 2], w[-1], flush=True)


if __name__ == "__main__":
    main()
