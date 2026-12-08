# Estado de Noctari

El catálogo de desarrollo **0.3.0** conserva la reconciliación de 01C.1. La fase 01C.2A reextrae el piloto y guarda sus resultados en revisiones de preparación PDF. El encargo se conserva en [FASE_01C2A_VALIDACION.md](Prompts/FASE_01C2A_VALIDACION.md). El repositorio oficial es [aliciaszdev/noctari](https://github.com/aliciaszdev/noctari).

## Entrega local

- Base local en `05_Datos/Compendio/noctari_compendium.sqlite`. Migraciones 001–006 y catálogo mecánico 0.2.0.
- Copia previa `05_Datos/Backups/antes-fase-01c2a.sqlite`. La rama de trabajo `fase/01c2a` parte del commit validado de `fase/01c2`.
- El [informe 01C.2A](Auditorias/FASE_01C2A_VALIDACION.md), las [consultas para DBeaver](../05_Datos/Validaciones/AUDITORIA_01C2A.sql) y los informes locales `phase01c2a_*.json` documentan los resultados y controles pendientes.

## Reanudación

1. Abrir las consultas SQL contra la base local y revisar la última revisión, las incidencias críticas y las celdas pendientes.
2. Los [comandos locales](../05_Datos/README.md) permiten repetir la extracción y comprobar sus revisiones y evidencias.
3. 01C.2A conserva controles pendientes. Resolverlos y esperar la validación expresa del propietario antes de comenzar 01C.3.
