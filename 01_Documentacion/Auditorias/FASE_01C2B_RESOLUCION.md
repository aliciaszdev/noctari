# Noctari · Resolución documental 01C.2B

## Dictamen

01C.2B queda bloqueada. De las 25 críticas iniciales, 24 tienen resolución comprobada y una sigue abierta. El Inquisidor drow de MPMM, página física 104, imprime Fuerza 11 con modificador +1. El OCR puntual corroboró esa lectura. La fórmula da +0 para 11. El extractor conserva el par impreso, la discrepancia y el bloqueo, a la espera de un cotejo editorial autorizado.

| Indicador | 01C.2A | 01C.2B |
|---|---:|---:|
| Candidatos de preparación | 627 | 649 |
| Localizadores | 23.233 | 23.865 |
| Tablas | 14 | 36 |
| Celdas | 1.285 | 1.601 |
| Críticas abiertas | 25 | 1 |
| Candidatos bloqueados | 24 | 1 |
| Críticas abiertas sin bloqueo | 0 | 0 |

El respaldo `antes-fase-01c2b.sqlite` tiene SHA-256 `10722f8fcd54252dc368b94de962d4f02c80840010e95955693b42b251488ae1` y corresponde a la revisión `be658a5ad6f945cb9a27a81180161691b6ff10101f06819f013088230d5abac8`. La revisión de preparación `e264850a3d35d63086d499fa572db3dc04c9d64734829be64ce25cb23e2ff5da` añadió registros de preparación. La comparación bidireccional del catálogo activo y las revisiones previas devolvió cero cambios. Se mantuvo el esquema 006.

## Diagnóstico y comprobación

- **Características.** En MM se confirmó visualmente el cero impreso en cuatro pares ambiguos. En MPMM se recuperaron los dígitos separados de Carisma 18 y Sabiduría 14. Las correcciones conservan la lectura nativa, el recorte, el par estructurado y la regla. El par 11/+1 del Inquisidor permanece como contradicción documental.
- **Acciones.** Aarakocra, Archimago, Acólito, Asesino y Berserker conservan los rasgos pasivos contrastados. Una mención al ataque, una bonificación o el catálogo de conjuros de un rasgo carecen por sí solos de una tirada activable. El inicio de un ataque y el ataque múltiple tienen patrones propios. Las regresiones de Guiverno, Aboleth y dragón rojo anciano pasan.
- **Trasfondos.** Las tablas de Animador, Artesano gremial, Charlatán y Criminal se detectan a partir del rótulo y la geometría. Los marcadores editoriales enlazan los grupos con su ficha. El primer bloque de la página física 129 sigue perteneciendo a Acólito. Las filas de tabla se archivan como celdas con sus propios localizadores. Las tablas de Bárbaro, Artífice y los Susurros tienen asociación explícita.
- **Dotes.** Las 73 dotes se volvieron a evaluar. La tipografía y el flujo de párrafo separan los nueve prerrequisitos de la introducción y los beneficios. Los rótulos que aún requieren cotejo conservan su forma nativa.
- **Deseo y progresiones.** El glifo espurio de Duración se corrigió dentro de la cabecera. Los 20 niveles de bárbaro y artífice pasaron las 200 comparaciones de retícula. La clave `slot_N` apunta al encabezado del nivel de conjuro. El primer nivel de bárbaro conserva el recorte de reconstrucción y el nivel 20 conserva el recurso ilimitado.
- **Guarida y Duergar.** La página 141 de MPMM sitúa Relámpagos, Tormenta y Vendaval en los efectos regionales de la guarida del quintaesencia. La página 11 contiene la descripción de Duergar y su continuación de atributos al otro lado de la página. Dos criterios históricos citaban términos ajenos al contexto impreso. Se conservan las huellas anteriores y se evalúa una referencia documentada adicional.

Las 67 celdas históricas pendientes tienen destino por intersección geométrica. Hay 19 reconstruidas, 40 con ausencia reglamentaria y ocho vacías de estructura. Entre las 61 páginas señaladas se observaron 49 sin texto nativo y 12 con texto escaso. El cotejo visual identificó 41 ilustraciones, ocho mapas, seis separadores ilustrados, tres fichas de personaje, una lámina de cartas, un diagrama y una página escaneada de créditos editoriales.

## Evaluación independiente

Se congelaron 73 positivos y 20 negativos antes de evaluar la revisión publicada. La muestra incluye los seis manuales y contrasta rótulos, categoría y al menos un campo documental por positivo. El auditor confirmó 72 positivos, un falso negativo, 20 negativos correctos y cero falsos positivos. Los 72 campos observados coinciden con la referencia, sobre 73 esperados. El caso ausente de *Látigo mental de Tasha* también faltaba en 01C.2A. El control de errores críticos silenciosos pasó en esta muestra. El negativo de *Herramientas de tejedor* aplica a la categoría de arma. La prueba positiva reconoce el registro legítimo como herramienta.

Las 62 pruebas automatizadas se distribuyen en 42 sintéticas, 18 de integración y dos documentales. Los 93 casos de la muestra congelada se ejecutan dentro de la auditoría y se contabilizan aparte. La [matriz de 62 incidencias](MATRIZ_C2_011_072.md) registra el alcance de cada comprobación y los cotejos restantes.

## Reproducibilidad

Se limitaron las correcciones a tres iteraciones de trabajo y una repetición de publicación sobre caché. Los registros de rendimiento conservan las huellas anteriores y posteriores de cada manual. Los manuales fuera de cada selección conservaron su receta. Las primeras tres iteraciones registraron aproximadamente 6,44 s, 6,69 s y 4,27 s de extracción y preparación. La repetición de publicación registró aproximadamente 1,38 s con geometría y recetas reutilizadas.

Las referencias privadas, los recortes, la cola y los informes se conservan en almacenamiento local. La [guía del auditor](../../05_Datos/Auditoria/README.md) contiene el comando y los formatos. La siguiente fase requiere el dictamen del propietario.
