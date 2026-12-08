# Estado de Noctari

La versión de desarrollo **0.1.0** está compilada y verificada para revisión de la fase 01. El encargo original está en [FASE_01_COMPENDIO.md](Prompts/FASE_01_COMPENDIO.md) y conserva el SHA-256 del archivo facilitado.

## Entrega local

- Base de datos en `05_Datos/Compendio/noctari_compendium.sqlite`. Esquema 1 y catálogo mecánico 0.1.0.
- Los seis PDF se procesaron localmente. El inventario contiene 1.682 páginas, 82 seleccionadas para OCR español y 29 con texto adicional recuperado. Las impresiones y los perfiles parciales conservan un estado de revisión.
- Se generaron el [informe de resultados](Auditorias/FASE_01_RESULTADOS.md), el inventario bibliográfico, los informes de procedencia, cobertura, validación y rendimiento.
- La reconstrucción y la repetición sin cambios se ejecutaron. Las once pruebas del repositorio superaron la ejecución. El backup anterior a la reconstrucción preserva el historial de las primeras pruebas de integración.

## Reanudación

1. Abrir la base y consultar `05_Datos/Informes/RESULTADOS_LOCALES.md` y `missing_records.csv`. Revisar primero identidades provisionales y casos de OCR que afecten a reglas o cifras.
2. Continuar el cotejo con las impresiones locales. Las prioridades son los campos incompletos de bestiario, las tablas y progresiones todavía pendientes, y la aplicación de erratas con enlace al perfil correcto.
3. Después de corregir las correspondencias, ejecutar `noctari.py import`, `run_tests.py` y `noctari.py report` con el entorno virtual. Los comandos completos están en [Operaciones de datos](../05_Datos/README.md).
4. Sincronizar `develop` cuando la cuenta autenticada tenga permiso de escritura en el repositorio. La prueba de push en seco devolvió HTTP 403. El repositorio remoto público estaba vacío y sigue pendiente de sincronización.
5. Esperar la aprobación expresa del propietario para integrar una versión estable o comenzar otra fase.
