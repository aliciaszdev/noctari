# Propuesta técnica para 01C.3B

La siguiente fase requiere autorización expresa del propietario. Su entrada sería una revisión documental congelada de 01C.3A, su inventario de cobertura, el informe completo y un archivo de cotejos por candidato y ejemplar.

1. Seleccionar lotes pequeños de perfiles completos con dependencias explícitas. Revisar por separado las referencias, componentes y secciones sin modelo. Cada candidato conserva su decisión y motivo.
2. Comparar categoría, edición, subtipo, idioma, variante, nombres, página y mecánicas con `canonical_record` y `canonical_entity`. Resolver cada propuesta como correspondencia, variante, revisión, alta propuesta o pendiente. Conservar los identificadores históricos y las diferencias de reglas.
3. Tramitar las incidencias críticas por ejemplar. Para aplicar una corrección editorial, conservar el dato impreso, documentar la fuente autorizada y registrar la decisión del propietario con alcance de edición.
4. Previsualizar cada lote con recuentos, diferencias esperadas, dependencias, motivos de exclusión y claves estables. Una propuesta de identidad o la aptitud técnica de un perfil tiene su propio estado. La aprobación para activar perfiles queda en una decisión separada.
5. Si el propietario autoriza una futura incorporación, fijar un manifiesto aprobado y guardar el cambio por lote en una transacción. Antes del commit comprobar integridad, claves y referencias. El manifiesto de reversión conserva las versiones anteriores y las dependencias posteriores.

Los contratos de la cola documental permiten desarrollar primero la revisión y las decisiones reproducibles. La incorporación, el motor de reglas y una separación de bases requieren su propio alcance.
