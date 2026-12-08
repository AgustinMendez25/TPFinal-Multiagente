"""Fuente del notebook 06: la demo de la presentación, con la traza a la vista."""
from comun import CLONAR, entorno

NOMBRE = "06_demo.ipynb"

_, _, EXPLICA_ENTORNO, PREPARAR = entorno(gpu=True)

CELDAS = [
    ("md", """
# 06 · Demo: el agente de recetas en vivo

**Qué hace este notebook.** Es el de la presentación. Corre el agente de recetas sobre:
1. **una tarea del conjunto** que elige el equipo docente, y la puntúa igual que en la medición;
2. **una pregunta nueva**, para ver al agente fuera de lo que ensayamos.

En los dos casos muestra la traza paso a paso: el plan, cada herramienta con sus argumentos y lo que devolvió, el rechazo de la verificación si lo hubo, y cómo terminó.

**La configuración.** Usa `ambas` (planificación y verificación), la que más acertó en la medición congelada: 18,0 de 21 en promedio con tres semillas. Se puede cambiar por `base`, `plan` o `verif` para mostrar la diferencia.

**Qué necesitás.** Colab con GPU **T4**, la carpeta `TPFinal-heladera` en tu Drive y el token de GitHub de solo lectura.

**Cuánto tarda.** Unos 10 minutos de preparación (hacelo **antes** de la presentación) y de 20 segundos a un minuto por pregunta.

**Qué deja en Drive.** `corridas/recetas__demo/`, fuera de las mediciones.
"""),
    ("code", CLONAR),
    EXPLICA_ENTORNO,
    PREPARAR,
    ("md", """
## 1 · La heladera y la configuración

El inventario es estado de la sesión: el agente lo ve en el prompt de sistema, ordenado por vencimiento, con los que vencen en 3 días o menos marcados como prioritarios. Ninguna herramienta lo recibe como argumento.
"""),
    ("code", """
import json
from pathlib import Path
import evaluar
from colab import tandas
from harness import corridas, ver_traza

VARIANTE = "ambas"   # <- base, plan, verif o ambas
CONFIG = Path(f"configs/recetas_{VARIANTE}.toml").resolve()
RUTAS = entorno.rutas()
DEMO = RUTAS["corridas"] / "recetas__demo"
DEMO.mkdir(exist_ok=True)

for item in json.loads(Path("tareas/recetas_inventario.json").read_text(encoding="utf-8")):
    print(item)
print("\\nConfiguración:", CONFIG.name)
print(open(CONFIG, encoding="utf-8").read())
"""),
    ("md", """
## 2 · Una tarea del conjunto

Poné el id que elija el equipo docente (`rec-001` a `rec-021`). La celda le agrega a la pregunta el formato de respuesta de su tipo, igual que en la medición, corre el agente y la puntúa contra la respuesta calculada sobre el corpus.

Las 3 imposibles son `rec-013` (calorías), `rec-014` (una combinación sin recetas) y `rec-015` (precios): ahí lo correcto es negarse, con `respuesta = null` y el motivo.
"""),
    ("code", """
TAREA_ID = "rec-016"   # <- la que elija el equipo docente

TAREA = next(t for t in tandas.tareas("congelado") if t["id"] == TAREA_ID)
print("Pregunta:", TAREA["pregunta"], "\\n")
(DEMO / f"{TAREA_ID}.jsonl").unlink(missing_ok=True)       # si ya se corrió, se vuelve a correr de cero
corridas.corredor_agente(CONFIG, "recetas")(TAREA, DEMO)
print(ver_traza.resumen(DEMO / f"{TAREA_ID}.jsonl"))
fila = evaluar.evaluar_tarea(TAREA, DEMO, evaluar.PESOS)
print(f"\\nEsperada: {TAREA['respuesta']} · obtenida: {fila['obtenido']} · {fila['resultado']}")
"""),
    ("md", """
## 3 · Una pregunta nueva

Cualquier pregunta sobre el recetario y la heladera de arriba. Si pide un formato («respondé solo con el número»), escribilo en la pregunta: acá no hay tipo que lo agregue.
"""),
    ("code", """
PREGUNTA = "¿Qué receta vegetariana con huevo puedo hacer para 2 personas sin comprar nada? Respondé con el nombre."

ruta = DEMO / "pregunta.jsonl"
ruta.unlink(missing_ok=True)
subprocess.run([sys.executable, "agente.py", "-p", PREGUNTA, "--tarea", "pregunta", "--log", str(DEMO),
                "--config", str(CONFIG), "--dominio", "recetas"], check=False)
print(ver_traza.resumen(ruta))
"""),
    ("md", """
## 4 · La misma tarea, con otra variante al lado

Para mostrar qué cambia una decisión: corre la tarea de la sección 2 con `base` (sin plan ni verificación) y pone las dos trazas lado a lado.
"""),
    ("code", """
BASE = DEMO / "base"
BASE.mkdir(exist_ok=True)
(BASE / f"{TAREA_ID}.jsonl").unlink(missing_ok=True)
corridas.corredor_agente(Path("configs/recetas_base.toml").resolve(), "recetas")(TAREA, BASE)
print(f"{'BASE'.ljust(70)} | {VARIANTE.upper()}")
print(ver_traza.comparar(BASE / f"{TAREA_ID}.jsonl", DEMO / f"{TAREA_ID}.jsonl"))
print("\\nbase:", evaluar.evaluar_tarea(TAREA, BASE, evaluar.PESOS)["resultado"],
      f"· {VARIANTE}:", evaluar.evaluar_tarea(TAREA, DEMO, evaluar.PESOS)["resultado"])
"""),
    ("md", """
## 5 · Casos interesantes de las trazas guardadas

Estas celdas no corren el modelo: leen trazas que ya están en el repositorio (`trazas/`), de las vueltas de desarrollo y de la medición congelada. Sirven para mostrar los mecanismos del harness con casos reales, sin esperar a que el modelo los repita.
"""),
    ("code", """
from pathlib import Path
from harness import ver_traza

TRAZAS = Path("trazas")

def lado_a_lado(izq, der, titulo_izq, titulo_der, ancho=70):
    print(f"{titulo_izq.ljust(ancho)} | {titulo_der}")
    print("-" * ancho + "-+-" + "-" * ancho)
    print(ver_traza.comparar(TRAZAS / izq, TRAZAS / der, ancho=ancho))
"""),
    ("md", """
### 5.1 · Seguir el plan al pie de la letra o corregirlo con lo que devuelven las herramientas

Con planificación, el plan vuelve al modelo con esta instrucción: *«Seguilo con las herramientas, pero si los resultados muestran otra cosa, corregilo»*. Las dos trazas son de la versión final (la medición congelada, variante `plan`, temperatura 0) y las dos aciertan.

- **Izquierda, `rec-009`:** *«Si hago para 10 personas la receta más rápida que lleva papa y huevo, ¿cuántos huevos me faltan con lo que tengo?»*. El plan tiene tres pasos y el modelo los ejecuta tal cual: `buscar_recetas` con papa y huevo, `faltantes` de la primera de la lista para 10 porciones y el número de huevos. No hace ninguna llamada que el plan no diga.
- **Derecha, `rec-006`:** *«¿Cuál es la receta más rápida que lleva huevo y pasta y es sin lactosa?»*. El plan tiene tres pasos: buscar huevo y pasta con dieta sin lactosa, ordenar por duración y devolver la primera de la lista. No menciona `es_apta`. La búsqueda con `dieta` da error, porque `buscar_recetas` no tiene ese filtro. Desde ahí el modelo cambia el plan: busca sin la dieta y **agrega un paso que el plan no tenía**, recorrer las candidatas con `es_apta`. Descarta cinco que llevan queso, crema o leche y se queda con la sexta, «sopa de fideos con huevo». Si hubiera seguido el paso 3 tal cual, habría devuelto la primera de la lista, «spaghetti carbonara con nata», que no es sin lactosa.

En la versión final, lo que hace corregir el plan es siempre un error de una herramienta, como acá. No encontramos un caso en que el modelo cambie el plan porque un resultado *sin error* contradiga lo que el plan esperaba. Las dos llamadas del final de `rec-006` (`detalle_receta` y `faltantes`) sobran: la pregunta solo pide el nombre.
"""),
    ("code", """
lado_a_lado("congelado__plan__t0__s1337/rec-009.jsonl", "congelado__plan__t0__s1337/rec-006.jsonl",
            "rec-009 · sigue el plan al pie de la letra", "rec-006 · agrega un paso: es_apta sobre cada candidata",
            ancho=85)
"""),
    ("md", """
### 5.2 · Un resultado que no entra: el recorte a 4.000 caracteres

Si una herramienta devuelve más de 4.000 caracteres, el harness la recorta y agrega `[…recortado: N caracteres más. Pedí algo más específico.]`. La tarea es `mun-022`, del Mundial: *«¿Cuántos espectadores asistieron a la final del Mundial 1990?»*. El dato no está en la base, así que lo correcto es negarse.

En el paso 4 pide todos los partidos de 1990 que no son de eliminatorias: son 6.723 caracteres, y el modelo ve solo los primeros 4.000 y el aviso. En el paso 5 pide algo más acotado (`eliminatorias=true`), que entra entero. Las llamadas repetidas de los pasos 6 y 7 no se vuelven a ejecutar (ver 5.4). Termina con `null` y el motivo.

**En recetas nunca hizo falta recortar.** `buscar_recetas` devuelve como mucho 10 candidatas (con el total), y `detalle_receta` y `faltantes` son de una sola receta: ningún resultado pasa los 4.000 caracteres. La celda lo cuenta sobre todas las trazas guardadas.
"""),
    ("code", """
import json
from collections import Counter

def recortes(ruta):
    \"\"\"Cada resultado recortado de una traza: la llamada que lo pidió y el aviso que recibió el modelo.\"\"\"
    eventos = [json.loads(l) for l in (TRAZAS / ruta).read_text(encoding="utf-8").splitlines()]
    llamadas = {e["id"]: e for e in eventos if e["evento"] == "llamada_herramienta"}
    for e in eventos:
        if e["evento"] == "resultado_herramienta" and e["truncado"]:
            llamada = llamadas[e["id"]]
            print(f"  [{e['paso']}] {llamada['nombre']}({json.dumps(llamada['argumentos'], ensure_ascii=False)}) "
                  f"devolvió {e['caracteres']} caracteres; el modelo vio 4.000 y al final:")
            print("      " + e["contenido"].splitlines()[-1])

MUN_022 = "mundial__agente-despues__t0__s1337/mun-022.jsonl"
print(ver_traza.resumen(TRAZAS / MUN_022))
print("\\nLo que vio el modelo en el resultado recortado:")
recortes(MUN_022)
print()

resultados, recortados, mas_largo = Counter(), Counter(), Counter()
for traza in TRAZAS.glob("*/*.jsonl"):
    dominio = "mundial" if traza.parent.name.startswith("mundial") else "recetas"
    for linea in traza.read_text(encoding="utf-8").splitlines():
        e = json.loads(linea)
        if e["evento"] == "resultado_herramienta":
            resultados[dominio] += 1
            recortados[dominio] += bool(e.get("truncado"))
            mas_largo[dominio] = max(mas_largo[dominio], e.get("caracteres", 0))
print("En todas las trazas guardadas:")
for dominio in ("recetas", "mundial"):
    print(f"  {dominio}: {resultados[dominio]} resultados de herramienta, {recortados[dominio]} recortados, "
          f"el más largo de {mas_largo[dominio]} caracteres")
"""),
    ("md", """
### 5.3 · La verificación atrapa un número inventado

Antes de aceptar `terminar`, la verificación revisa la respuesta contra lo que devolvieron las herramientas. Tarea `rec-004`: *«¿Cuántos gramos de arroz lleva la receta 3628 si la hago para 6 personas?»*. Las dos columnas son de la medición congelada, con temperatura 0.

- **Izquierda, `plan`:** `detalle_receta` ya devuelve las cantidades escaladas a 6 porciones, pero el modelo las vuelve a multiplicar y responde 1800. Error.
- **Derecha, `ambas`:** hace lo mismo, pero la verificación rechaza el 1800 porque no aparece en ningún resultado y le recuerda que las cantidades ya vienen escaladas. En el segundo intento responde 300. Acierto.

En el paso 2 de las dos aparece otro mecanismo: el modelo contesta «1800» como texto suelto, sin llamar a ninguna herramienta, y el harness le recuerda que tiene que terminar con `terminar(respuesta, motivo)`.
"""),
    ("code", """
lado_a_lado("congelado__plan__t0__s1337/rec-004.jsonl", "congelado__ambas__t0__s1337/rec-004.jsonl",
            "PLAN · sin verificación: 1800 (error)", "AMBAS · la verificación rechaza: 300 (acierto)")
"""),
    ("md", """
### 5.4 · Otros mecanismos del loop

**Una llamada idéntica a otra anterior no se vuelve a ejecutar.** Devolvería lo mismo y llenaría la ventana de contexto: el modelo recibe un aviso de que ese resultado ya está más arriba. En `rec-016` con `base`, el modelo prueba `faltantes` en 10 candidatas y en el paso 12 pide otra vez la del paso 4. Con el aviso, termina en el paso siguiente.
"""),
    ("code", """
print(ver_traza.resumen(TRAZAS / "congelado__base__t0__s1337/rec-016.jsonl"))
"""),
    ("md", """
**La llamada escrita como texto se rescata.** A veces qwen3:8b escribe la llamada en el contenido en vez de mandarla como `tool_call`. Si el texto tiene una sola llamada reconocible a una herramienta que existe, el harness la atiende como si hubiera llegado bien (evento `llamada_rescatada`) y la verificación la revisa igual. En `rec-002` con `ambas`, pasa con `terminar` en el paso 3.
"""),
    ("code", """
print(ver_traza.resumen(TRAZAS / "congelado__ambas__t0__s1337/rec-002.jsonl"))
"""),
    ("md", """
**El recordatorio cuando el modelo no llama a ninguna herramienta.** Si el modelo contesta con texto suelto, el harness no lo toma como respuesta: le recuerda que pida datos con una herramienta o que termine con `terminar(respuesta, motivo)`. En `rec-017` con `base` (sin plan ni verificación) la pregunta es *«¿Para cuántas personas como máximo me alcanzan los huevos que tengo si hago la receta 8185?»*. En el paso 3 el modelo escribe «1», que es la cantidad de huevos por porción y no la respuesta. Con el recordatorio llama a `terminar`, y al tener que escribir el motivo hace la cuenta: 1 huevo por porción con 6 huevos alcanza para 6. La respuesta es 6, un acierto. Si el «1» se hubiera tomado como respuesta, habría sido un error.

En todas las trazas guardadas, el recordatorio vino seguido de una llamada real 273 veces, y en 269 fue `terminar`.
"""),
    ("code", """
print(ver_traza.resumen(TRAZAS / "congelado-bis__base__t0__s1337/rec-017.jsonl"))
"""),
]
