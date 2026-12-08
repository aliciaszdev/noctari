# Estado de Noctari

La versión de desarrollo **0.2.0** contiene la ampliación 01B. El encargo de esta ampliación se conserva en [FASE_01B_COMPENDIO.md](Prompts/FASE_01B_COMPENDIO.md). Los datos anteriores permanecen en la copia de restauración y en la base activa.

## Entrega local

- Base activa en `05_Datos/Compendio/noctari_compendium.sqlite`. Migraciones 001–003 y catálogo mecánico 0.2.0.
- Los tres conjuntos externos pendientes tienen un resultado por fila. Los seis PDF tienen nuevos inventarios y extracciones especializadas. La revisión de perfiles parciales y el cotejo de impresiones siguen abiertos.
- El [informe comparativo](../05_Datos/Informes/COMPARATIVA_01B.md) mide la ampliación contra `05_Datos/Backups/antes-fase-01b.sqlite`. La rama de restauración es `restore/pre-fase-01b`.
- Los métodos, fuentes y criterios aparecen en [Ampliación 01B](Auditorias/FASE_01B_AMPLIACION.md). El [informe original de 0.1.0](Auditorias/FASE_01_RESULTADOS.md) conserva la referencia histórica.

## Reanudación

1. Abrir `phase01b_manual_inventory.json` y `phase01b_creatures.json`. Resolver primero los títulos del índice de perfiles del Manual de Monstruos y de Monstruos del Multiverso sin coincidencia, las secciones de acciones que cruzan columnas y los campos desconocidos de criatura.
2. Completar inventarios independientes de conjuros, objetos y tablas. Cotejar las celdas OCR ausentes en las progresiones locales y asociar las erratas a la impresión correcta.
3. Mientras continúe 01B, repetir `noctari.py enrich`, `run_tests.py`, `noctari.py report` y `noctari.py phase-report` con el entorno virtual. Los comandos completos están en [Operaciones de datos](../05_Datos/README.md).
4. Sincronizar `develop` cuando la cuenta autenticada tenga permiso de escritura. La comprobación de esta sesión volvió a devolver HTTP 403. El remoto estaba sin ramas en la consulta de esta sesión.
5. Esperar la aprobación expresa del propietario para integrar una versión estable o comenzar otra fase.
