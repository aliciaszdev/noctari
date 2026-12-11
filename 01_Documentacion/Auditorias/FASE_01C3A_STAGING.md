# Extracción documental 01C.3A

La fase parte de `c6c35f8` y de la revisión `c0eca2f149e5e`. Su autorización cubre la preparación documental. Los perfiles aptos que muestra el auditor son resultado de cotejos vinculados a una revisión. El propietario conserva la decisión de incorporación.

## Preparación y reanudación

El respaldo `05_Datos/Backups/antes-fase-01c3a.sqlite` ocupa 411.754.496 bytes. Su SHA-256 es `cb40543d092a299997ac6c261b0c5fd8d46de1fea0dc8e938818d5c2a619b823`. Se restauró en un archivo aparte y la copia restaurada conservó la misma huella tras validación. Se mantienen las migraciones 001–006.

```powershell
& .venv/Scripts/python.exe -X utf8 05_Datos/Importadores/noctari.py pdf-stage mass
& .venv/Scripts/python.exe -X utf8 05_Datos/Importadores/noctari.py pdf-stage mass --batch xge:148-171
& .venv/Scripts/python.exe -X utf8 05_Datos/Auditoria/audit.py --phase 01C3A --mode full --run-tests --adjudications 05_Datos/Informes/Privados/01c3a/cotejos_demostracion.json
```

El primer comando reanuda los lotes pendientes. El segundo limita el reprocesamiento a una receta modificada y a las anclas de ese lote. Los lotes procesan las categorías conjuntamente para compartir geometría, contexto y fronteras de tabla. Un lote es una franja de hasta 24 páginas dentro de una sección, con dos páginas de contexto a cada lado. Cada ancla pertenece a un único lote. Si se interrumpe una transacción, se conserva la receta confirmada anterior y se puede repetir el lote afectado. El archivo `PROGRESO_01C3A.json` registra lote confirmado, pendientes y próxima operación segura.

## Qué mide el inventario

Se conservan marcadores del PDF, índices impresos, repertorios de conjuros y criaturas, inventarios previos con huella de edición y anclajes visuales. Se cotejan título, categoría y página. El denominador de un índice enumerado describe ese índice. Una ausencia de coincidencia indica discrepancia pendiente de contraste. Las menciones, encabezados, perfiles, componentes y variantes conservan su clase documental.

La extracción especializada cubre familias de conjuros, criaturas, invocaciones, guaridas, objetos mágicos, equipo, opciones de personaje, secciones de reglas y tablas. Su alcance depende de los esquemas y de las señales del ejemplar. Los rasgos raciales, linajes, competencias, personalización, multiclase y reglas opcionales pueden quedar como encabezados o prosa de su perfil. Las listas de acceso a conjuros son inventario documental. Monturas, vehículos y servicios, y las reglas de exploración, entornos, peligros, trampas o planos requieren validación o modelos específicos cuando constan solo como secciones. Una tabla identificada puede seguir pendiente de estructuración o de propietario. La cobertura total de categorías sin inventario fiable queda como desconocida.

## Incidencias y demostración

El Inquisidor drow conserva Fuerza 11 (+1), Desafío 14 y bloqueo en MPMM 104 física, 103 impresa. Se preserva la corrección inglesa como referencia pendiente de decidir para esta edición. El fallo histórico sigue visible. Las demás contradicciones de modificadores en MPMM permanecen abiertas y aisladas. [Cierre 01C.2B](CIERRE_01C2B.md)

Un rótulo editorial había entrado en la prosa de Llamada infernal. Una prueba verifica que el límite de capítulo cierra el cuerpo. El cotejo posterior señaló solapamientos de texto en ese conjuro, Catapulta y Encarcelar alma. Permanecen pendientes de revisión. Se recuperaron los niveles 3 y 6 de Colegio de los Susurros a partir de las celdas reconstruidas de 01C.2B, vinculadas al mismo ejemplar y coordenadas. El segundo reprocesamiento se limitó a `xge:008-031` y `xge:148-171`, con las otras 95 recetas conservadas.

Los cotejos de demostración acreditan los perfiles completos de Paso brumoso, Silencio y Guiverno con referencias a páginas, valores observados y versión canónica de origen. Cota de malla necesita adjudicar su tabla como dependencia documental. Espada larga requiere además cotejar los glifos del dado en daño y versatilidad. Las tablas de progresión requieren confirmar el propietario y las filas. Los cotejos de la demostración son decisiones técnicas de preparación.

La cola local para el futuro editor incluye UID de incidencia y candidato, edición, página, categoría, campo, valor original y extraído, propuesta, coordenadas, motivo, gravedad, estado y dependencias. Se renderizan de inmediato los recortes críticos. Los demás localizadores permiten abrir la página y solicitar su recorte. Una resolución crea una decisión separada ligada a la revisión.

[Almacenamiento](ALMACENAMIENTO_01C3A.md) · [Propuesta 01C.3B](PROPUESTA_01C3B.md)
