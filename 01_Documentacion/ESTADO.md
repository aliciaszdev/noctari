# Estado de Noctari

El catálogo de desarrollo **0.3.0** conserva la reconciliación de 01C.1. La fase 01C.2A reextrae el piloto y guarda sus resultados en revisiones de preparación PDF. El encargo se conserva en [FASE_01C2A_VALIDACION.md](Prompts/FASE_01C2A_VALIDACION.md). El repositorio oficial es [aliciaszdev/noctari](https://github.com/aliciaszdev/noctari).

## Entrega local

- Base local en `05_Datos/Compendio/noctari_compendium.sqlite`. Migraciones 001–006 y catálogo mecánico 0.2.0.
- Copia previa `05_Datos/Backups/antes-fase-01c2a.sqlite`. La rama de trabajo `fase/01c2a` parte del commit validado de `fase/01c2`.
- El [informe 01C.2A](Auditorias/FASE_01C2A_VALIDACION.md), las [consultas para DBeaver](../05_Datos/Validaciones/AUDITORIA_01C2A.sql) y los informes locales `phase01c2a_*.json` documentan los resultados y controles pendientes.
- Noctari Auditor vive en la rama `auditoria/noctari`, derivada de `fase/01c2a`. El respaldo previo es `05_Datos/Backups/antes-noctari-auditor.sqlite`. Los resultados privados se guardan por ejecución. [Uso y formatos del auditor](../05_Datos/Auditoria/README.md)

## Reanudación

**01C.3B.2A · C1** compara los inventarios del propietario con la revisión de Studio y audita la recuperación posible mediante fuentes compatibles. Los esquemas del compendio y de Studio se conservan. C2 a C5 esperan aprobación. [Evaluación y comandos](Auditorias/FASE_01C3B2A_C1.md) · [Reanudación](Auditorias/PROGRESO_01C3B2A_C.md)

**01C.3B.2A · Corrección de A y bloques B y D** extiende la edición privada y añade localización bilingüe. El esquema privado sigue en 003 y el compendio en 006. El propietario revisa el resultado antes de autorizar C, E, F o 01C.3C. [Guía y evidencia](Auditorias/FASE_01C3B2A_BD.md) · [Punto de reanudación](Auditorias/PROGRESO_01C3B2A_BD.md)

**01C.3B.2A · Bloque A** se entrega para revisión del propietario en `fase/01c3b2a`. El SQLite privado usa el esquema 003 y el compendio conserva el esquema 006. El punto de parada y el plan de continuación están en la [guía del bloque A](Auditorias/FASE_01C3B2A_BLOQUE_A.md).

**01C.3B.2** se encuentra en la rama `fase/01c3b2`. Studio utiliza la revisión documental `5ba97ce8758d` y el mismo esquema privado 002. Los informes locales y las capturas quedan en `05_Datos/Informes/Privados/01c3b2/`. La revisión técnica y la funcional esperan al propietario. [Guía, pruebas y límites](Auditorias/FASE_01C3B2_STUDIO.md) · [Punto de reanudación](Auditorias/PROGRESO_01C3B2.md)

**01C.3B.1B** está en revisión del propietario. La rama `fase/01c3b1b` recompone perfiles en lectura desde la revisión `5ba97ce8758d`. El editor privado mantiene sus versiones y los expedientes conservan la evidencia. La incorporación activa sigue deshabilitada. [Guía, pruebas y límites](Auditorias/FASE_01C3B1B_COMPENDIO.md) · [Registro de reanudación](Auditorias/PROGRESO_01C3B1B.md)

**01C.3B.1A** se entrega para revisión parcial del propietario en `fase/01c3b1a`. Inicia el editor con `& .\.venv\Scripts\python.exe -X utf8 .\06_Aplicacion\studio.py`. La revisión original es `5ba97ce8758d`. El esquema 002 pertenece al SQLite privado. El compendio conserva sus migraciones 001–006 y el catálogo mecánico 0.2.0. Los escenarios pendientes, la auditoría y los límites de la entrega figuran en la [guía del editor](Auditorias/FASE_01C3B1A_STUDIO.md) y el [registro de reanudación](Auditorias/PROGRESO_01C3B1A.md).

**01C.3B.1** desarrolla el editor local. Inicia Studio con `& .venv/Scripts/python.exe -X utf8 06_Aplicacion/studio.py`. El compendio se consulta en solo lectura y las escrituras se guardan en la base privada de Studio. La entrega y su [punto de reanudación](Auditorias/FASE_01C3B1_STUDIO.md) incluyen la auditoría de conservación, las pruebas y la matriz de clases. [Propuesta para 01C.3B.2](Auditorias/PROPUESTA_01C3B2.md)

La revisión de staging de **01C.3A** es `5ba97ce8758d`. La [extracción masiva](Auditorias/FASE_01C3A_STAGING.md) registra el respaldo restaurado, el comando de reanudación y las limitaciones de cobertura. `AUD-01C3A` evalúa staging y aptitud por separado. La [propuesta 01C.3B](Auditorias/PROPUESTA_01C3B.md) queda para aprobación expresa.

1. Ejecutar `& .venv/Scripts/python.exe -X utf8 05_Datos/Auditoria/audit.py --phase 01C2B --mode full --run-tests` y abrir `audit.html`. El [cierre de 01C.2B](Auditorias/CIERRE_01C2B.md) conserva una crítica editorial abierta.
2. Auditar la revisión de cierre `c0eca2f149e5e` y su respaldo `antes-cierre-01c2b.sqlite`. El informe distribuye los 653 candidatos y registra 0 aptos con los cotejos disponibles. La prueba de integración verifica la transición a apto en una base de prueba de solo lectura. [Formato de cotejo y comandos](../05_Datos/Auditoria/README.md)
3. La cola de cierre localiza Fuerza 11 (+1) en el ejemplar español. El informe cita la corrección a Fuerza 12 de la adaptación inglesa y registra su alcance. Dos controles fallan por la misma incidencia bloqueada. El propietario decide sobre la resolución del perfil y la [propuesta de 01C.3](Auditorias/PROPUESTA_01C3.md).
