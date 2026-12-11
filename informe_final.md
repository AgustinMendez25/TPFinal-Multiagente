# Rescatá la heladera: informe final

**Trabajo Práctico Final · Inteligencia Artificial y Sistemas Multiagente**
Universidad Torcuato Di Tella
Benjamín Ledesma · Candelaria Luna · Agustín Méndez · Lucia Pizi
Fecha de entrega: 15 de diciembre de 2026

> La versión que se entrega es el PDF que sale de [`informe_latex/main.tex`](informe_latex/main.tex). Este
> archivo tiene el mismo texto; los gráficos del apéndice E están solo en el PDF.

## 1. Problema y brecha

Una persona tiene en la heladera ingredientes con cantidades y fechas de vencimiento, cocina para un número
dado de personas y a veces tiene que seguir una determinada dieta (vegetariana, sin lactosa…). Quiere saber
**qué receta concreta puede hacer con los ingredientes que tiene, qué le falta comprar y en qué cantidad**. Un buscador de recetas no cruza el inventario con las
cantidades escaladas, y un modelo de 8B a libro cerrado inventa recetas y cantidades.

Los datos provienen de *RecetasDeLaAbuela*: 3.184 recetas de recetasgratis.net con **una sola unidad por
ingrediente**, que normalizamos para facilitar las comparaciones. La heladera es fija y es un estado de la
sesión. Contiene 10 ingredientes, con algunos de ellos siendo prioritarios y con vencimiento en los próximos días.

Limpiar el corpus fue el primer desafío del trabajo. De las 18.187 recetas del sitio, 12.473
traían comensales, duración y al menos tres ingredientes, y solo 5.197 tenían todos sus ingredientes
reconocidos por nuestro léxico. Las cantidades venían en unidades mezcladas («1 lata», «un trozo», «una
pizca», «200 g»), y para cruzarlas con la heladera había que llevar cada ingrediente a una sola unidad.
Armamos una tabla de 126 equivalencias (por ejemplo, una cabeza de ajo son 10 dientes) con la que
corregimos al menos una cantidad en 2.426 recetas. Descartamos 1.971 que tenían alguna línea imposible de
convertir (sin cantidad, «una pizca», «un puñado»), apartamos 28 que dependían de una equivalencia dudosa y
excluimos 14 con cantidades sin sentido. Nos quedaron 3.184.

**Las líneas de base y qué no resuelven** (21 tareas congeladas, 3 semillas; las dos dan lo mismo en las
tres):

- **Libro cerrado** (sin herramientas, con la heladera en el prompt): **5 de 21**, las 3 imposibles, porque
  se niega, y 2 fuera del esquema. Sin el corpus, no acierta ninguna de las 13 dentro del esquema.
- **Camino fijo** (una llamada traduce la pregunta a campos y un pipeline sin loop: buscar → `es_apta` →
  `faltantes` o `detalle_receta` → plantilla): **15 de 21**, con 20 veces menos tokens que el agente.
  Resuelve las 3 imposibles y 12 de las 13 tareas que entran en su esquema, pero **ninguna de las 5 que
  no**: las que obligan a comparar candidatas («la que deja menos por comprar», «cuántas alcanzan»).

La brecha más importante que puede cerrar un agente está en esas 5 tareas fuera del esquema y en negarse bien cuando los
datos no alcanzan.

## 2. Afirmación

La afirmación que declaramos antes de medir (propuesta 9), resumida: *Con la verificación en código antes
de `terminar`, el agente baja las respuestas inventadas y los filtros salteados frente al agente sin
verificación, sin perder aciertos en las respondibles. Con la planificación, sube el acierto en las 5 tareas
fuera del esquema. Cada diferencia cuenta solo si supera el rango de las 3 semillas.*

**Lo que sostienen los datos** es que la verificación cumple con las inventadas, ya que bajan de **8 a 0**
sobre 9 imposibles (p = 0,008). En las respondibles no pierde: acierta 13,3 contra 13,7 de base, una
diferencia menor a lo que varía base de una semilla a otra (de 12 a 15). La parte del plan queda
**refutada** por nuestro propio criterio: fuera del esquema pasa de 2,7 a 3,7 aciertos por semilla, una
diferencia que no supera el rango (p = 0,375). El plan sí mejora al agente en total, pero repartido entre
todos los grupos de tareas ([sección 5](#5-resultados)).

## 3. Diseño

El agente es un loop propio (`harness/bucle.py`), uno solo para los dos dominios: el Mundial y las recetas
cambian solo las herramientas y el prompt de sistema (`harness/dominios.py`). En cada paso, el modelo lee la
conversación entera y pide una herramienta; el loop la valida, la ejecuta y agrega el resultado a la
conversación, hasta que el modelo llama a `terminar`. La figura 1 muestra ese ciclo.

```mermaid
flowchart LR
    P[pregunta]
    S[system prompt<br/>herramientas e inventario]
    PL[plan<br/>JSON c/ esquema]:::opcional
    subgraph L["loop: harness/bucle.py · frenos: 16 pasos, 80.000 tokens o 240 s → termina sin respuesta"]
        C[(conversación<br/>mensajes)] --> M[qwen3:8b<br/>num_ctx 8192]
        M --> Q{¿pidió una<br/>herramienta?}
        Q -->|no| R[buscar llamadas<br/>escritas como texto]
        R -->|encuentra y rescata| V
        R -->|no encuentra y envía recordatorio| C
        Q -->|sí| V[validar los argumentos<br/>y llamadas idénticas]
        V -->|ok| H[herramienta]
        H -->|resultado| C
        V -->|error explicado / llamada repetida| C
        V -->|terminar| VE[verificación en código]:::opcional
        VE -->|rechazo: qué falta, 1 vez| C
    end
    P --> C
    S --> C
    PL --> C
    VE -->|pasa| F[fin<br/>respuesta o null]
    classDef opcional fill:#fde3d6,stroke:#f47230,stroke-dasharray:5 5;
```

*Figura 1. Un paso del agente. Todo vuelve a la conversación, que el modelo lee entera en cada paso. En
naranja punteado, las dos decisiones que medimos: se encienden por configuración y no están en el agente
base.*

### 3.1 Cómo funciona el loop

**Entrada y contexto.** El prompt de sistema trae reglas del dominio y la heladera que contiene los 10
ingredientes con su cantidad y sus días hasta vencer, ordenados por vencimiento. Las fichas JSON de las
herramientas van en cada llamada. En cada paso el modelo relee la conversación completa, sin resumen ni
memoria aparte, el contexto se cuida: `num_ctx` fijo en 8192 (Ollama usa 4096 por defecto) y cada resultado
de herramienta recortado a 4.000 caracteres, con aviso de que pida algo más específico.

**Llamadas.** Si el modelo escribe la llamada como texto en vez de mandarla en `tool_calls` (la falla que
encontramos en el Bloque 1), el loop la **rescata** cuando hay exactamente una reconocible; si no, le manda
un **recordatorio**: el texto suelto nunca cuenta como respuesta. Antes de ejecutar, cada llamada se valida
contra su ficha. Un error de validación, una excepción o un tiempo vencido no cortan el loop: vuelven al
modelo como texto, con qué corregir. Una llamada idéntica a una anterior no se repite, porque las
herramientas son deterministas y solo llenaría el contexto.

**Fin.** La única forma de terminar es `terminar(respuesta, motivo)`; con `null` el agente se niega. Con
verificación, un rechazo le devuelve al modelo lo que falta y le da otro paso, una sola vez. La tarea
termina sin respuesta al llegar a 16 pasos, 80.000 tokens o 240 s, y un `ContextOverflow` la termina en
error. Cada evento queda en una traza JSONL, de la que salen todos los resultados.

### 3.2 Herramientas y decisiones

**Las herramientas** (`herramientas/recetas.py`), cada una hace una sola cosa (tabla 1). Las comprobamos
contra el generador de respuestas en **todo el corpus**, no solo en las tareas.

*Tabla 1. Las cuatro herramientas del dominio de recetas.*

| Herramienta | Qué devuelve |
|---|---|
| `buscar_recetas(contiene, excluye)` | El total y las 10 más rápidas que llevan esos ingredientes |
| `detalle_receta(receta_id, porciones)` | Los ingredientes, escalados a las porciones |
| `es_apta(receta_id, dieta)` | Si cumple la dieta y qué ingredientes lo impiden |
| `faltantes(receta_id, porciones)` | Por ingrediente: cuánto hace falta, cuánto hay, cuánto falta comprar y cuándo vence |

**Las dos decisiones.** *Planificación:* antes del loop, una llamada escribe qué candidatas recorrer, con
qué criterio compararlas y cuándo parar; apunta a la falla de quedarse con la primera candidata cuando hay
que comparar. *Verificación:* antes de dejar terminar, un chequeo en código (no del modelo) revisa que la
respuesta salga de algún resultado, que se haya usado `es_apta` si la pregunta pide dieta y las porciones de
la pregunta, y que no haya números grandes inventados. Si falla, le devuelve al modelo qué falta, una sola
vez; negarse siempre está permitido. Para saber qué pide la pregunta usa un **detector de reglas** ajustado
solo con las tareas de desarrollo, que acertó la dieta, las porciones y el dato que no hay en las **21
preguntas congeladas**, que nunca vio.

## 4. Evaluación

- **Conjunto congelado:** 21 tareas con respuesta cerrada, calculada sobre el corpus por un script que no
  usa las herramientas ni el modelo (comparten solo la capa de datos). 7 fáciles, 8 medias y 6 difíciles
  (de 4 a 9 llamadas encadenadas); **3 imposibles** verosímiles (calorías, una combinación sin recetas,
  precios); **5 fuera del esquema** del camino fijo, declaradas antes de medir.
- **Desarrollo separado:** 21 tareas `dev-*` del mismo generador, con otras recetas y otras redacciones. El
  harness se ajustó solo con ellas, en 5 vueltas. Ninguna tarea congelada se corrió antes de congelar el
  código en el tag `medicion-v1`.
- **Comparaciones controladas:** 6 variantes (las 2 líneas de base, base, + plan, + verificación, + las
  dos), con el mismo modelo, la misma heladera y el mismo código. Cada una a **temperatura 0,7 con 3
  semillas**, más una referencia a temperatura 0 y una repetición de base a temperatura 0. 25 tandas, 2.343
  llamadas al modelo, todas en una T4.
- **Cota de ruido y pruebas:** el rango de las 3 semillas (criterio de la propuesta) y el **test de signo**
  sobre los 63 pares tarea-semilla, con las 7 comparaciones declaradas antes de medir. Además, el control
  «mismo gasto»: el voto de mayoría de las 3 corridas de base.

## 5. Resultados

La tabla 2 resume las seis variantes sobre las 21 tareas congeladas: los aciertos de cada semilla, el
intervalo del 95%, cuántas imposibles respondió con un dato inventado y lo que cuesta cada tarea. Los mismos
aciertos, con la dispersión entre semillas, están graficados en la figura 3 del apéndice E.

*Tabla 2. Tabla principal: 21 tareas congeladas, temperatura 0,7, 3 semillas.*

| Variante | Por semilla | Media | IC 95% | Inventadas (de 9) | Tokens/tarea | Seg./tarea |
|---|---|---|---|---|---|---|
| libro cerrado | 5 / 5 / 5 | 5,0 | 15–36% | 0 | 351 | 0,3 |
| camino fijo | 15 / 15 / 15 | 15,0 | 59–81% | 0 | 958 | 2,5 |
| base | 13 / 15 / 14 | 14,0 | 54–77% | 8 | 18.947 | 12,0 |
| + plan | 16 / 18 / 18 | 17,3 | 71–90% | 4 | 18.709 | 22,6 |
| + verificación | 16 / 16 / 17 | 16,3 | 66–86% | 0 | 20.708 | 12,2 |
| + las dos | 18 / 17 / 19 | **18,0** | 75–92% | 1 | 18.775 | 23,8 |

**Las comparaciones declaradas** (tabla 3; gana: la segunda acierta y la primera no, sobre los 63 pares
tarea-semilla). La figura 5 del apéndice E las muestra par por par.

*Tabla 3. Las siete comparaciones declaradas antes de medir: test de signo sobre 63 pares.*

| Comparación | Gana | Pierde | p | Medias | ¿Supera la cota? |
|---|---|---|---|---|---|
| base → plan | 14 | 4 | **0,031** | +3,3 | sí (cota 2) |
| base → verificación | 9 | 2 | 0,065 | +2,3 | sí (cota 2) |
| base → las dos | 16 | 4 | **0,012** | +4,0 | sí (cota 2) |
| plan → las dos | 6 | 4 | 0,754 | +0,7 | no |
| verificación → las dos | 8 | 3 | 0,227 | +1,7 | no |
| camino fijo → base | 9 | 12 | 0,664 | −1,0 | no |
| libro cerrado → base | 38 | 11 | **< 0,001** | +9,0 | sí |

**Lo que funcionó.**

- **La verificación hace lo que prometía.** En las imposibles acierta 9 de 9 contra 1 de 9 de base
  (p = 0,008): base inventa calorías y precios, y la verificación los rechaza porque no salen de ningún
  resultado. En las trazas, la verificación rechazó 18 veces en las tres semillas y en 16 el segundo intento
  acertó. Es la variante más estable: pass^3 de 76% (resuelve en las tres semillas 16 de 21; figura 6 del
  apéndice E).
- **Plan y las dos juntas le ganan al agente base**, por encima de la cota y del test de signo, y también al
  control «mismo gasto»: el voto de mayoría de 3 corridas de base acierta 14 de 21 gastando 56.841 tokens
  por tarea; plan y las dos aciertan más con unos 18.700, un tercio. **El plan no gasta más tokens que base:
  lo que cuesta es el doble de tiempo** (tabla 2; figura 4 del apéndice E).
- **El agente supera a la memoria por mucho** (+9,0, p < 0,001): las herramientas son lo que hace posible
  citar una receta del corpus.

**Lo que no funcionó, o no como esperábamos.**

- **El plan no mejora donde lo apuntamos.** Por grupo, sobre las 3 semillas (tabla 4; en gráfico, figura 7
  del apéndice E). La mejora del plan (+10 aciertos sobre 63) se reparte: +3 dentro del esquema, +3 fuera y
  +4 en las imposibles (con un plan, el modelo inventa menos). Fuera del esquema no se distingue del azar.

*Tabla 4. Aciertos por grupo de tareas, sumando las 3 semillas.*

| Grupo | camino fijo | base | + plan | + verificación | + las dos |
|---|---|---|---|---|---|
| dentro del esquema (13 × 3) | 36 | 33 | 36 | 31 | 36 |
| fuera del esquema (5 × 3) | 0 | 8 | 11 | 9 | 10 |
| imposibles (3 × 3) | 9 | 1 | 5 | 9 | 8 |

- **El agente base no le gana al camino fijo** (14,0 contra 15,0): el pipeline fijo gana dentro de su
  esquema (36 contra 33 de 39) con 20 veces menos tokens, y el agente base recupera solo 8 de 15 afuera. En
  la frontera acierto/costo (figura 2) quedan libro cerrado, camino fijo, plan y las dos; base y
  verificación quedan adentro.
- **Juntar las dos decisiones no suma de forma distinguible:** las dos juntas no se separan del plan solo
  (p = 0,754) ni de la verificación sola (p = 0,227), como anticipamos en la propuesta.
- **La verificación pierde un poco dentro del esquema** (31 contra 33 de 39): un rechazo que manda al modelo
  a reconsultar a veces termina en otra receta. No se distingue del ruido, pero va en la dirección contraria
  a «sin perder aciertos».
- **Fallas que no arreglamos:** la tarea de desarrollo «qué ingrediente vence primero» (`dev-020`) falló en
  las seis variantes en todas las vueltas, y 4 corridas de tareas congeladas terminaron en
  `error`: 3 a temperatura 0,7 (una en base, una en plan y una en las dos) y 1 en la referencia de
  verificación a temperatura 0.

![Acierto contra tokens por tarea](resultados/analisis/acierto_y_costo.png)

*Figura 2. Acierto contra tokens por tarea (escala logarítmica), con el intervalo del 95%. En azul, la
frontera acierto/costo: libro cerrado, camino fijo, plan y las dos. Base y verificación quedan adentro; el
voto de 3 corridas de base gasta el triple para el mismo acierto. Gráfico del notebook 05.*

**Bloque 1 (Mundial, 30 tareas públicas, temperatura 0).** Libro cerrado 5/30. Agente antes del arreglo
16/30; después **21/30**, con un tercio menos de llamadas (169 → 112) y la mitad de tokens (figura 8 del
apéndice E). El arreglo salió de leer el primer paso donde se torcía cada traza: el modelo escribía la
llamada a `terminar` como texto y el loop no la reconocía (`mun-007`, que repetía lo mismo 12 veces hasta
el tope de pasos), y pedía la misma llamada una y otra vez sobre un resultado recortado hasta desbordar
`num_ctx` (`mun-018`). Detalle en el registro de decisiones y en el notebook 01.

## 6. Limitaciones

El trabajo tiene algunas limitaciones que es importante tener en cuenta al interpretar los resultados:

- **Tamaño de la evaluación:** se evaluaron solo 21 tareas, por lo que cada una representa aproximadamente
  5 puntos porcentuales. Además, los intervalos de las variantes del agente se superponen y los 63 pares no
  son independientes, ya que las semillas de una misma tarea tienden a acertar o fallar juntas.
- **Comparaciones estadísticas:** realizamos siete comparaciones con un nivel de significancia del 5%, sin
  aplicar una corrección por comparaciones múltiples. Las mejoras observadas en las otras variantes deben
  interpretarse con cautela.
- **Variabilidad del modelo:** incluso con temperatura 0, las respuestas no fueron siempre iguales. Al
  repetir la ejecución del agente base, cambiaron 5 de las 21 respuestas (15 y 13 aciertos). Por lo tanto,
  esas ejecuciones no pueden tomarse como resultados deterministas.
- **Sobreajuste en desarrollo:** ajustamos el harness durante cinco vueltas sobre las mismas 21 tareas de
  desarrollo. Esto pudo favorecer esas tareas: la variante con planificación y verificación llegó a 20 de
  21 aciertos en desarrollo, frente a 18,0 en las tareas congeladas.
- **Evaluación incompleta:** no medimos por separado si la verificación logra evitar que el agente saltee
  filtros, aunque era parte de nuestra afirmación inicial.
- **Alcance de la verificación:** el chequeo comprueba que la respuesta sea coherente con los resultados de
  las herramientas, pero no garantiza que sea verdadera. Por ejemplo, podría aceptar una receta incorrecta
  si sus cantidades coinciden con los datos devueltos por `faltantes`.
- **Alcance del dominio:** trabajamos con un léxico de 68 ingredientes, una única heladera y una sola fuente
  de recetas. Además, excluimos 14 recetas por contener cantidades sin sentido, como «400 kg de nueces».
- **Modelo utilizado:** todas las pruebas se realizaron con `qwen3:8b`. No evaluamos el comportamiento con
  modelos más pequeños.

## 7. Qué alcanzamos

Implementamos el loop propio y lo utilizamos en los dos dominios, junto con las trazas, las dos líneas de
base y las 21 tareas de evaluación. También identificamos y corregimos los problemas del Bloque 1 a partir
del análisis de las trazas.

En cuanto a las mejoras propuestas, medimos el efecto de la planificación y la verificación por separado y
en conjunto. La verificación logró reducir las respuestas inventadas, mientras que la planificación mejoró
los resultados generales, aunque no específicamente en las tareas donde esperábamos que tuviera mayor
impacto.

Por otro lado, quedaron pendientes algunas de las mejoras opcionales del enunciado: reducir los costos y
tiempos de ejecución, probar modelos más pequeños e incorporar herramientas en paralelo o caché. En
particular, la planificación aumentó el tiempo de ejecución.

## 8. Uso de IA

Utilizamos Claude Code como asistente durante el desarrollo. Nos ayudó a escribir la mayor parte del
código, los tests, los notebooks y los textos del registro de decisiones, a partir de nuestras indicaciones
y de las trazas que fuimos generando. También creó el generador de tareas y sus respuestas, que después
revisamos y corregimos cuando fue necesario. Ninguna de esas tareas se ejecutó con el modelo antes de quedar
definida. Las decisiones sobre el dominio y el desarrollo del trabajo fueron tomadas por el grupo. También
nos encargamos de correr las mediciones en Colab y analizar las trazas para decidir qué ajustes realizar.
Claude Code no ejecutó el modelo del agente. En la limpieza del corpus, nos ayudó a analizar los datos y
detectar problemas, pero el análisis y la búsqueda de soluciones requirieron un trabajo importante por parte
del grupo. Por último, este informe partió de un borrador generado con su ayuda, que revisamos y reescribimos
hasta llegar a la versión final. En `registros_desarrollo/` dejamos documentados los principales pedidos y
las decisiones sobre qué sugerencias aceptar o descartar.

## Apéndices

- **A. Reproducibilidad.** Código medido: tag `medicion-v1`. Trazas de las 58 corridas reportadas en
  `trazas/`, con su manifiesto (commit, config, versión de Ollama, digest del modelo y la GPU de cada
  sesión). `evaluar.py` las vuelve a puntuar sin el modelo (ver el README).
- **B. Tablas completas.** `resultados/analisis/` (tabla principal, pass@k, comparaciones, grupos y el
  gráfico de la frontera `acierto_y_costo.png`).
- **C. pass@3 y pass^3.** Base 76% / 57%; plan 95% / 62%; verificación 81% / 76%; las dos 95% / 67%.
- **D. Tareas, desarrollo y corpus.** `propuesta.md` (Anexos A a D) y `datos/normalizacion/RESUMEN.md`.
- **E. Figuras complementarias.** Los resultados de la [sección 5](#5-resultados) en gráfico. Repiten
  números que ya están en las tablas o en el texto; ayudan a ver la forma. Se dibujan con pgfplots en
  [`informe_latex/main.tex`](informe_latex/main.tex) y están en el PDF:
  - Figura 3. Aciertos por variante: la media de las 3 semillas, con la peor y la mejor semilla.
  - Figura 4. Costo por tarea, en tokens y en segundos.
  - Figura 5. Las comparaciones declaradas, par por par (gana y pierde la segunda variante).
  - Figura 6. Acierto por intento, pass@3 y pass^3 de las variantes del agente.
  - Figura 7. Aciertos por grupo: dentro del esquema, fuera del esquema e imposibles.
  - Figura 8. Bloque 1: libro cerrado y el agente antes y después del arreglo.
