# Estado de Noctari

La versión de desarrollo **0.3.0** contiene la reconciliación de identidades de la fase 01C.1. El encargo se conserva en [FASE_01C1_IDENTIDADES.md](Prompts/FASE_01C1_IDENTIDADES.md). El repositorio oficial es [aliciaszdev/noctari](https://github.com/aliciaszdev/noctari).

## Entrega local

- Base activa en `05_Datos/Compendio/noctari_compendium.sqlite`. Migraciones 001–004 y catálogo mecánico 0.2.0.
- Copia previa `05_Datos/Backups/antes-fase-01c1.sqlite`, referencia local `restore/pre-fase-01c1` y base de ramas en `develop`. El trabajo de esta fase está en `fase/01c1`.
- El [informe 01C.1](Auditorias/FASE_01C1_IDENTIDADES.md) y las [consultas para DBeaver](../05_Datos/Validaciones/AUDITORIA_01C1.sql) documentan la comparación con 01B. El [informe original de 0.1.0](Auditorias/FASE_01_RESULTADOS.md) conserva la referencia histórica.

## Reanudación

1. Abrir las consultas SQL contra la base activa. Comparar las equivalencias, los casos pendientes y el inventario de registros originales.
2. Los informes locales `phase01c1_*.json` conservan la evidencia y justifican cada decisión. Los comandos completos están en [Operaciones de datos](../05_Datos/README.md).
3. Esperar la validación expresa del propietario antes de comenzar 01C.2 o realizar una integración definitiva.
