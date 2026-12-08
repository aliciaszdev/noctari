# Estado de Noctari

El catálogo de desarrollo **0.3.0** conserva la reconciliación de 01C.1. La fase 01C.2 añade un área de preparación PDF con extractores 1.0. El encargo se conserva en [FASE_01C2_EXTRACTORES.md](Prompts/FASE_01C2_EXTRACTORES.md). El repositorio oficial es [aliciaszdev/noctari](https://github.com/aliciaszdev/noctari).

## Entrega local

- Base activa en `05_Datos/Compendio/noctari_compendium.sqlite`. Migraciones 001–005 y catálogo mecánico 0.2.0.
- Copia previa `05_Datos/Backups/antes-fase-01c2.sqlite`. La rama de trabajo `fase/01c2` parte del commit validado de `fase/01c1`.
- El [informe 01C.2](Auditorias/FASE_01C2_EXTRACTORES.md), las [consultas para DBeaver](../05_Datos/Validaciones/AUDITORIA_01C2.sql) y los informes locales `phase01c2_*.json` documentan el inventario, el piloto y las comprobaciones.

## Reanudación

1. Abrir las consultas SQL contra la base activa y revisar los candidatos y evidencias de PDF.
2. Los [comandos locales](../05_Datos/README.md) permiten repetir el piloto o revisar una página con superposición y OCR opcionales.
3. Esperar la validación expresa del propietario antes de comenzar 01C.3 o realizar una integración definitiva.
