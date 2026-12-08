# Noctari · Validación de extractores 01C.2A

## Resultado

La reextracción cubrió los seis manuales, sus 1.682 páginas y 158 páginas de extracción especializada. El piloto pasó de 584 a 627 candidatos. La revisión más reciente tiene 24 candidatos bloqueados por 25 hallazgos críticos. La aprobación de 01C.2A queda pendiente de resolver los controles enumerados en este informe.

## Estado inicial y conservación

La rama `fase/01c2a` parte de `7a46564737f50117a3279be8a5b3c5516d4f429b`, comprobado también en GitHub. La copia previa `antes-fase-01c2a.sqlite` ocupa 146.460.672 bytes y tiene SHA-256 `701e67e4075dc89bbc579002a610ccb72cc8756f6ea29d41bcb1433abd97dd18`. Los controles iniciales y finales de SQLite devolvieron `ok` y cero infracciones de claves foráneas.

La comparación bidireccional de filas de las tablas anteriores devolvió cero diferencias. Se conservan las 5.683 identidades históricas, los 12.600 registros de origen de los cuales 12.547 están activos, las 5.618 identidades canónicas, las 11.877 relaciones y las 122.035 evidencias originales. También se conservaron las redirecciones, contextos, traducciones, 240 registros de configuración, 64 vínculos de incidencias y todo el piloto anterior, incluidos sus 15.738 localizadores.

## Diagnóstico y soluciones

| Problema comprobado | Solución y resultado |
|---|---|
| Una cabecera en versalitas intercaladas quedaba fuera del detector. Centinela absorbía el comienzo de Combatiente con dos armas. | Proporción de mayúsculas, alineación y tamaño como señales conjuntas. Ambos perfiles aparecen separados. El final de Centinela se cotejó con la página siguiente. |
| Cuando faltaba un rótulo de fase, los ataques del Guiverno se clasificaban como rasgos. | Una acción con un patrón inequívoco de ataque inicia el bloque de acciones. El Guiverno tiene cuatro acciones y conserva su contexto. |
| Aboleth arrastraba encabezados de características a velocidad y truncaba Detectar. | La cuadrícula cierra los campos de movimiento. Se usa el siguiente marcador de acciones como evidencia de continuidad del panel. Velocidad y los elementos contrastados de Detectar pasan la regresión. |
| Párrafos de otras armas, rótulos de ilustración y encabezados intercalados podían contaminar la ficha de una espada. | Las cabeceras se asocian con metadatos de rareza alineados. Se separan las ilustraciones tipográficas y se cierra el texto ante la siguiente cabecera. Los controles de Espada de la respuesta, Espada de la venganza y Vorpal pasan en la referencia local. |
| Animador absorbía tablas de Acólito y algunos propietarios eran implícitos. | Las retículas se excluyen del flujo de prosa. Las tablas de rasgos personales reciben un propietario propuesto cuando la secuencia de la región lo permite. La propiedad dudosa permanece pendiente. |
| La ausencia de una marca de sintonización producía un negativo confirmado. | Estado explícito `required`, `not_required` o `pending`. La ficha de Vorpal recupera la línea de sintonización. |
| Silencio aparecía como un conjuro con daño de trueno. | Se reconoce el papel de la mención. El texto se conserva como inmunidad a trueno. El campo de daño infligido queda sin ese valor. |
| OCR ambiguo en dados, CD y frecuencia diaria. | Reglas de operandos con contexto documentado. Curar heridas y Ola atronadora recuperan las fórmulas comprobadas, conservando el glifo de origen. Se conserva la unidad impresa y, cuando corresponde, su equivalencia de cuadrícula de 2014. |
| Algunas celdas vacías incluían valores visibles o columnas sin glifo. | OCR puntual sobre páginas con huecos de progresión. Las celdas separan el valor observado del reconstruido y las ausencias que necesitan revisión. |

Se reevaluaron los 584 candidatos anteriores, tengan o no alertas. La comprobación de las 157.940 diferencias de espacios y Unicode de 01C.2 encontró cero cambios fuera de la normalización declarada. Las 307 páginas señaladas se reanalizaron. De las 64 sin capa de texto, 15 corresponden a cubierta o materia preliminar/final probable y 49 quedan como ilustración o escaneo por confirmar. Esa clasificación provisional utiliza posición y presencia de imágenes. El OCR se limitó a tres páginas de tablas en la reextracción.

## Comparación del piloto

| Manual | Páginas especializadas 01C.2 → 01C.2A | Registros 01C.2 → 01C.2A |
|---|---:|---:|
| PHB | 68 → 71 | 393 → 419 |
| DMG | 15 → 17 | 65 → 72 |
| MM | 21 → 21 | 25 → 31 |
| MPMM | 10 → 10 | 10 → 10 |
| TCE | 17 → 17 | 38 → 40 |
| XGE | 22 → 22 | 53 → 55 |
| Total | 153 → 158 | 584 → 627 |

En preparación hay 181 conjuros, 34 criaturas, cinco invocaciones, cinco registros de guarida, 73 dotes, seis trasfondos, 56 objetos mágicos, 93 registros de equipo, 37 herramientas, 36 armas, 12 armaduras y un escudo. Las otras categorías se detallan en las consultas de auditoría.

Hay 317 correspondencias propuestas con candidatos existentes, 28 ambiguas, 248 sin correspondencia confirmada y 34 documentales. No se asignó una coincidencia por nombre como confirmación. Las configuraciones canónicas de objetos se conservan. Se añadieron 23.233 localizadores para 7.445 combinaciones distintas de campo y candidato. Las consultas de referencias canónicas, rutas JSON y procedencia documental devolvieron cero anomalías.

## Evaluación documentada

| Control congelado | Casos positivos | Casos negativos | Campo correcto antes | Campo correcto después |
|---|---:|---:|---:|---:|
| Regresión de defectos conocidos | 22 | 0 | 17/56 | 50/56 |
| Evaluación independiente final | 6 | 2 | 16/18 | 17/18 |

La revisión detectó 22 de 22 positivos de regresión, frente a 18 de 22 antes. En la evaluación independiente detectó los seis positivos y descartó los dos negativos. La primera evaluación independiente había detectado fallos en Asesino, Invocar infernal y la guarida de un quintaesencia. Se incorporaron a regresión y se reemplazaron por Caballero, Invocar muerto viviente y Duergar, respectivamente. Se fijó la nueva referencia sobre páginas renderizadas antes de consultar los resultados. El control de Duergar sigue pendiente y su registro quedó marcado para revisión. Las proporciones corresponden a los campos definidos en estas muestras.

El validador independiente encontró 26 incidencias críticas en el piloto de 01C.2, incluidas contradicciones de sintonización, acciones en rasgos pasivos, velocidades con encabezados y papeles de daño confundidos. En la revisión reciente persisten 25 hallazgos críticos en 24 candidatos. La búsqueda de candidatos con crítica abierta y sin bloqueo devolvió cero filas. Ningún control fallido de las muestras quedó con el estado simple de extraído. Se ejecutaron 47 pruebas, incluidas 37 previas, y 24 sentencias SQL de solo lectura.

## Tablas y criterios pendientes

Las 14 tablas nuevas tienen 1.285 celdas, con 1.095 observadas, 120 vacías, 67 pendientes y tres reconstruidas. La progresión del Colegio de los Susurros conserva tres niveles distintos. La progresión de bárbaro conserva el recurso ilimitado sin cifra artificial. El OCR local recuperó el espacio de conjuro de nivel 13 de artífice, pero la lectura de otras celdas sigue abierta. Los estados de celda son explícitos y permiten añadir evidencia para distinguir huecos de valores ilegibles.

| Pendiente | Resultado y motivo |
|---|---|
| Espadachín de las sombras drow | El texto nativo recuperó Sabiduría 4 con modificador +2. Se preservó el par y se bloqueó el perfil mientras no se coteje la celda. La identidad propuesta corresponde al perfil específico. |
| Progresiones | El primer nivel de bárbaro y los espacios de artífice de nivel 14, 17 y 18 requieren transcripción cotejada de sus celdas. La comprobación exhaustiva de todas las celdas sigue abierta. |
| Guarida de un quintaesencia y Duergar | Una sección regional y un tramo de descripción respectivamente necesitan reconstrucción o cotejo adicional. |
| Incidencias críticas restantes | Incluyen características incompatibles, acciones en rasgos y prerrequisitos o tablas absorbidos por prosa. Quedan bloqueadas. El inventario local conserva los valores y localizadores. |
| Páginas sin texto y tablas | Falta distinguir las 49 páginas probables de ilustración o escaneo de forma concluyente. Tres tablas carecen aún de propietario suficiente. Se conserva su estado pendiente. |
| Cartera C2-011 a C2-072 | El encargo no vincula los números con el enunciado de cada incidencia. Se mantiene la [matriz completa](MATRIZ_C2_011_072.md) y la trazabilidad por nombre de los casos comprobados arriba. |

La preparación de todos los manuales para incorporación queda bloqueada. Los resultados nuevos permanecen en revisiones documentales y los criterios pendientes requieren evidencia adicional.

## Esquema y rendimiento

La migración 006 añade revisiones, candidatos, evidencias, celdas e incidencias separadas. Tiene SHA-256 `70f82625464e1cef723c2d1e48e7c9fc676f24ee439b480569755d328c858dc`. Las migraciones anteriores mantienen sus huellas. La caché privada separa el cálculo de las revisiones publicadas y se puede regenerar desde la copia de referencia. Se conservan dos revisiones de trabajo de esta fase.

| Ejecución | Tiempo de extracción | Pico residente |
|---|---:|---:|
| Primera ejecución 01C.2 | 45,81 s | 352,65 MiB |
| Primera reextracción 01C.2A | 49,89 s | 357,41 MiB |
| Cambio de receta con geometría reutilizada | 8,67 s | 131,45 MiB |
| Repetición final, toda la caché reutilizada | 1,41 s | 56,67 MiB |
| Reprocesamiento PHB con cambio de receta | 2,98 s | 96,62 MiB |

La validación de la revisión final llevó 0,63 s y la comparación bidireccional 2,77 s. Las 24 consultas y el cotejo Unicode se ejecutaron en aproximadamente 6,70 s. El tamaño final de SQLite es 278.167.552 bytes, incluyendo las dos revisiones de 01C.2A y todo el piloto anterior.

## Entrega y comprobación independiente

La rama de trabajo y publicación es `fase/01c2a`. El resumen local `phase01c2a_git.json` conserva los hashes local y remoto y los archivos publicados. Se versionan código, pruebas sintéticas, migración, documentación, matriz y consultas. La base, la copia del encargo, los informes detallados, los PDFs y las referencias de evaluación quedaron en local.

Abrir la base completa en DBeaver y ejecutar [AUDITORIA_01C2A.sql](../../05_Datos/Validaciones/AUDITORIA_01C2A.sql). La consulta de revisiones identifica la más reciente. Los informes locales `phase01c2a_evaluation.json`, `phase01c2a_issues.json`, `phase01c2a_previous_issues.json` y `phase01c2a_cached.json` contienen los controles y resultados detallados. 01C.3 queda pendiente de la aprobación expresa del propietario.
