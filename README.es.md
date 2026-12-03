# Qué aporta NVIDIA Auto Ontology a la búsqueda

[English](README.md) · [Türkçe](README.tr.md) · **Español**

Un agente puede escribir una consulta válida y elegir la columna de aeropuerto equivocada. También puede buscar en toda una conversación y pasar por alto el mensaje que corrige un informe anterior. NVIDIA Auto Ontology ofrece otra manera de encontrar esas conexiones. Asigna nombres a campos y uniones en un catálogo de base de datos y construye grafos cuyas afirmaciones citan los pasajes originales. Medimos qué aportan esas dos estructuras a agentes que ya disponen de herramientas SQL o búsqueda de pasajes.

[Artículo](paper/preprint.pdf) · [Suplemento](paper/supplement.pdf) · [Diseño experimental](research/questions.md) · [Resultados y evidencias](results/README.md) · [Acceso a los datos](DATA.md) · [Reproducir el estudio](research/reproduce-study.prompt.md)

![Diseño del estudio. Se comparan catálogos SQL sin compilar y compilados, dos maneras de elegir pasajes para un mismo lector y dos formas de búsqueda en las que el agente decide cuándo detenerse.](media/figures/complete-experimental-design.png)

## Resultados de cinco evaluaciones

Cada par usa el mismo modelo de respuesta y los mismos datos de origen. En SQL contamos las coincidencias exactas con el resultado de SQLite. La rúbrica de BEAM se expresa sobre 100. En AMA-Bench, las respuestas sobre historiales con grafos completos reciben una nota binaria. Los intervalos se calculan remuestreando bases de datos o historiales completos.

| Evaluación | Control → Auto Ontology | Cambio con intervalo del 95% |
| --- | ---: | ---: |
| BIRD Mini-Dev · SQL en inglés | 437 → 446 / 500 | +1,80 puntos porcentuales [0,00, +3,07] |
| BEAM 100K · memoria de conversaciones sintéticas | 57,47 → 63,44 / 100 · 400 preguntas | +5,97 puntos de la rúbrica [+3,43, +8,82] |
| AMA-Bench · memoria de historiales de desarrollo | 53 → 60 / 276 | +2,54 puntos porcentuales [−1,45, +6,88] |
| MultiSpider · SQL en español | 739 → 740 / 1.034 | +0,10 puntos porcentuales [−4,52, +3,33] |
| TURSpider · SQL en turco | 719 → 707 / 1.034 | −1,16 puntos porcentuales [−4,07, +1,80] |

El análisis emparejado de MultiSpider ejecuta 156 preguntas en inglés y español con las mismas bases y consultas de referencia. La compilación añadió seis aciertos en inglés y tres en español. TURSpider evalúa un entorno localizado que también cambia nombres físicos, algunos valores y declaraciones de claves. [Comprobación en inglés y español](results/multispider/matched-language.json) · [Edición turca](results/turspider/README.md)

### Extensión independiente de BEAM con búsqueda agéntica

En 200 preguntas emparejadas, el agente con búsqueda en el grafo obtuvo 57,94 puntos y el de búsqueda por vectores de pasajes 53,11: una diferencia de +4,82 puntos de la rúbrica [intervalo del 95%: +1,09, +8,69]. El resultado fue mayor en 54 pares, menor en 36 y empatado en 110. La media de intentos de herramienta bajó de 28,31 a 18,86 (−9,45; intervalo del 95%: [−16,32, −0,39]). También se cumplió el criterio conjunto predefinido: el intervalo de la diferencia de puntuación quedó por encima del margen de −2 puntos y el de los intentos quedó por debajo de cero. Ambos agentes empezaron con los mismos cuatro pasajes sin abrir y decidieron si volver a buscar o responder. En la comparación BEAM con lector fijo, el lector no tomaba esa decisión. [Resultados completos y límites](results/beam/agentic/README.md) · [Resumen seguro](results/beam/agentic/summary.json) · [Registro de esfuerzo](results/beam/agentic/effort.json)

En esas mismas 200 preguntas, el lector fijo obtuvo 65,02 puntos con los pasajes seleccionados con ayuda del grafo y 58,40 con la búsqueda vectorial. Los agentes que decidían cómo continuar la búsqueda obtuvieron 57,94 y 53,11 puntos, respectivamente. El lector fijo usó GPT-6.1 Sol y los agentes usaron GPT-6.1 Terra. Dado que cambiaron tanto el modelo como la forma de buscar, no se puede atribuir la diferencia al recorrido autónomo del grafo. [Resultados del lector fijo en las mismas preguntas](results/beam/terra-full/navigation-matched-context.json)

Una segunda persona volvió a evaluar a ciegas 40 preguntas preseleccionadas, sin consultar las notas anteriores. La diferencia entre búsqueda en el grafo y por vectores fue de +4,54 puntos con la primera calificación y +5,58 con la segunda; ambos intervalos del 95% incluyen cero. En los 16 pares donde las dos personas puntuaron de forma distinta las dos condiciones, coincidieron en cuál quedó por encima. En otros cuatro, una persona dio un empate y la otra encontró una diferencia. Esta comprobación acotada no sustituye el resultado principal de 200 pares. [Sensibilidad de la calificación en 40 preguntas](results/beam/agentic/judge-sensitivity.json)

También agrupamos descriptivamente las diferencias de puntuación de los 200 pares según las decisiones reales de búsqueda del agente. En 159 pares, ninguna búsqueda de enlaces devolvió una relación; su contribución fue de +5,15 puntos. En 17, el modelo recibió texto original que se había listado primero en una consulta de enlaces; la contribución fue de +0,60. En otros 24, se devolvió una relación, pero el modelo no recibió texto listado por el enlace; la contribución fue de −0,93. Las tres contribuciones suman los +4,82 puntos del resultado principal. Como los grupos dependen de las decisiones que tomó el agente en cada pregunta, no aíslan el efecto causal de los enlaces ni demuestran que el grafo no se usara. [Recuentos y contribuciones por grupo](results/beam/agentic/operations-score-strata.json)

![Contribución de la puntuación del grafo menos la de vectores, agrupada por si se devolvió una relación y si el texto original listado por primera vez en un enlace llegó al modelo.](media/figures/agentic-beam-link-gains.png)

En 40 preguntas, los dos revisores consideraron suficiente la evidencia original visible en 24 búsquedas con grafo y 21 con vectores al detenerse. Discreparon sobre dos casos del grafo. Entre las 31 preguntas que podían responderse a partir del historial completo, las cifras fueron 18 y 17. En un caso, dos búsquedas de nodos localizaron mensajes que relataban la reunión del 10 de marzo y los comentarios de los responsables del 28 de abril. El agente con grafo calculó el intervalo en seis decisiones y obtuvo 100 puntos. El agente vectorial abrió 39 pasajes distintos y se abstuvo en la decisión 143, con cero puntos. En otro caso, la referencia usaba el 5 de abril como fecha de cierre de la revisión de una carta de presentación y el 21 de abril como fecha de la cita inicial. Ambos agentes usaron el 10 de abril para la carta. El agente vectorial encontró la cita del 21 de abril y obtuvo 25 puntos. El agente con grafo usó una conversación posterior sobre una llamada el 22 de abril y obtuvo cero. [Auditoría de la evidencia al detenerse](results/beam/agentic/source-stop-audit.json) · [Casos emparejados](results/beam/agentic/source-stop-cases.json)

![Dos casos de búsqueda agéntica en BEAM: uno encuentra pronto fechas de primera mano; el otro usa etapas posteriores fuera del alcance que pide la referencia.](media/figures/agentic-beam-search-cases.png)

## Qué cambió en las consultas y las respuestas

En BIRD Mini-Dev, el paso de una única llamada al modelo con el esquema a un agente capaz de inspeccionar la base de datos y probar sus consultas elevó los aciertos de 393 a 437 sobre 500. Con Auto Ontology, el mismo agente llegó a 446. NVIDIA comunicó un aumento del 70,4 % al 76,5 % en otra partición, BIRD Dev, con un flujo que también incluía consultas de ejemplo y pistas sobre los valores. Nuestra comparación con el mismo agente mide el aporte adicional del catálogo cuando las herramientas SQL ya están disponibles. [Informe de NVIDIA en BIRD Dev](https://github.com/NVIDIA/auto-ontology-eval/pull/42) · [Los tres flujos en Mini-Dev](results/bird/three-workflow-transitions.json)

![Dos comparaciones en BIRD. En las mismas 500 preguntas de Mini-Dev se obtuvieron 393, 437 y 446 aciertos al incorporar las herramientas y luego la ontología. En una partición Dev distinta, NVIDIA también dio ejemplos y pistas sobre los valores.](media/figures/bird-workflow-comparison.png)

En una consulta sobre cartas con recuadro de texto, usó un campo descriptivo y contó 11.410 nombres distintos. Auto Ontology hace que el indicador físico pueda buscarse con el nombre **Is Textless**. Cambiar solo el filtro elevó la cifra a 11.558, el resultado de referencia. En el conjunto de 500 preguntas hubo 22 mejoras y 13 pérdidas. La repetición de la consulta aísla el efecto del cambio en SQL. El historial de la ejecución no permite saber qué búsqueda llevó al agente a elegir ese campo. [Resultados de BIRD](results/bird/README.md) · [Repeticiones de las consultas](results/structure/paired-mechanism-witnesses.json)

![En BIRD, 465 de 500 preguntas conservaron la misma calificación de acierto o error. Los dos casos muestran el efecto de cambiar un campo y la dirección de un ordenamiento.](media/figures/bird-paired-execution.png)

En una pregunta de BEAM, los dos lectores recibieron la fecha del seminario web. El que usó el grafo recibió además la fecha del almuerzo, el 1 de marzo, y calculó los 19 días transcurridos entre ambos. En otro caso, el contexto asistido por el grafo omitió el cálculo del usuario e incluyó un ejemplo sobre un suceso diferente. La respuesta tomó el 7/13 del ejemplo en lugar del 4/52 del usuario. En un análisis exploratorio, las preguntas sobre fechas y actualizaciones explicaron alrededor de dos tercios de la mejora. Las entradas guardadas permiten comprobar qué evidencias llegaron en cada caso. [Puntuaciones de BEAM](results/beam/terra-full/README.md) · [Casos con fuentes](results/beam/terra-full/case-audit.json)

![Dos casos de BEAM con los pasajes originales que recibió cada lector, las respuestas guardadas y sus notas.](media/figures/beam-evidence-displacement.png)

La forma de evaluar una consulta también influye en el resultado. En MultiSpider en español, 25 de los 41 aciertos estructurales adicionales correspondieron a un prefijo de tabla que dejó intactas las filas de SQLite. En TURSpider en turco, la pérdida neta se concentró en una sola base de vuelos. Una consulta respetó el espacio al final de `Aberdeen ` y devolvió 21 llegadas. La referencia sin el espacio esperaba cero en los mismos datos. El artículo sigue ambas clases de diferencias hasta la consulta y su evaluación. [Puntuación estructural en español](results/multispider/author-parser-diagnostics.json) · [Discrepancias de los vuelos en turco](results/turspider/flight-discordance.json)

También examinamos lo que produjo la biblioteca. Una unión sugerida en BIRD devolvió 19.568 pares de filas. Según la relación UUID de la base, ningún par correspondía a la misma carta. En los grafos de memoria, todos los enlaces auditados apuntaron a nodos y fuentes válidos. Dos evaluadores independientes basados en modelos concluyeron que las citas directas respaldaban plenamente 17 de las 36 relaciones de BEAM de la muestra. La cifra subió a 27 al incluir las fuentes de los nodos de ambos extremos. Para saber si una relación ayuda conviene comprobar qué une y a qué evidencias permite llegar. [Auditoría de calidad de las ontologías](research/ontology-quality/README.md)

![La figura compara la identidad de las filas en una unión SQL con las comprobaciones estructurales y de respaldo documental de los grafos de memoria.](media/figures/ontology-quality-checks.png)

Las pruebas usan la versión de la biblioteca del 25 de noviembre. NVIDIA añadió después comprobaciones más estrictas para algunas uniones inferidas y verificación configurable de las conversaciones. Los resultados corresponden a la versión fijada y los flujos emparejados. [Versiones y ajustes de NVIDIA](research/upstream-version-review.md)

## Reproducir y examinar

El [piloto de Codex con un solo mensaje](research/codex-native-witness.md) cubre cinco preguntas emparejadas de SQL y doce de AMA-Bench. Las [instrucciones del estudio completo](research/full-local-replication.prompt.md) enlazan las versiones de las fuentes, los modelos y los registros de cada evaluación. El repositorio incluye la skill, el plugin y el hook del piloto, además de herramientas locales para ejecutar consultas, puntuar y generar figuras. La [guía de acceso a los datos](DATA.md) indica cuáles son públicos y cómo conseguir las entradas protegidas.

Puedes revisar las puntuaciones emparejadas, las consultas corregidas y los datos de las figuras sin ejecutar modelos. [Instrucción de auditoría pública](research/public-results-audit.prompt.md) · [Fuentes de las figuras](media/figures/README.md) · [Versiones de los modelos y embeddings](research/local-model-checkpoints.md)
