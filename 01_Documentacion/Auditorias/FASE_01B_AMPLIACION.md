# Ampliación 01B del compendio

Noctari 0.2.0 amplía la base anterior con importaciones incrementales del reglamento de 2014. La rama `restore/pre-fase-01b` apunta al código previo. La copia privada `05_Datos/Backups/antes-fase-01b.sqlite` es el punto de restauración y el comparador de datos.

La comparación verificó las 7.317 versiones activas de 0.1.0 en la base ampliada. Pasó de 3.905 a 5.673 identidades y de 523 a 672 identidades bilingües. Se cerraron 208 incidencias de ingestión y la suite de 20 pruebas pasó por completo. Las discrepancias de reglas siguen abiertas para cotejo documental.

## Evidencia reproducible

- [Comparación medida de 01B](../../05_Datos/Informes/COMPARATIVA_01B.md)
- [Destino de cada fila externa](../../05_Datos/Informes/phase01b_source_disposition.json) · [Incidencias por tipo y estado](../../05_Datos/Informes/phase01b_issues.json)
- [Inventario por capítulo, localizador y correspondencia](../../05_Datos/Informes/phase01b_manual_inventory.json) · [Comparativa y planes de consulta](../../05_Datos/Informes/phase01b_comparison.json)
- [Completitud por criatura](../../05_Datos/Informes/phase01b_creatures.json) · [Etiquetas pendientes por idioma](../../05_Datos/Informes/phase01b_translation_missing.json) · [Origen de los nombres](../../05_Datos/Informes/phase01b_translation_sources.json)

La completitud técnica se evalúa dentro de un perfil concreto. Una lista explícitamente vacía cuenta como ausencia informada. Un campo omitido queda desconocido. Una acción reconocida en un recorte de PDF puede seguir incompleta. La validación documental íntegra mantiene su estado independiente.

## Fuentes adicionales y vías de acceso

- **Foundry 3.3.1.** La revisión `b6ca06a` precede a la publicación del reglamento revisado. `template.json` distingue actores e ítems. Los modelos de personaje y PNJ aportan recursos y estadísticas. Los ítems de ejemplo definen activación, consumo, usos, guardas de tirada y efectos embebidos. Se conservaron muestras de datos estructurados y los hashes de los ficheros consultados. [Revisión fijada](https://github.com/foundryvtt/dnd5e/tree/b6ca06aba690ac8e492d60394d67dc81e7055aab)
- **5thSRD.** La vía nueva usa los capítulos Markdown enlazados por el sitio y su licencia CC BY 4.0 para el SRD 5.1. Se extrajeron secciones y tablas de trampas, enfermedades, venenos, sentidos, movimiento, descansos, planos, herramientas, vehículos y procedimientos. [Licencia](https://5thsrd.org/license/) · [Instantánea](https://github.com/vitusventure/5thSRD/tree/e1a79135cef95245102aeaef9ee910ea4ad1207f)
- **D&D Beyond.** Los índices públicos de Xanathar, Tasha y Monstruos del Multiverso permiten registrar nombres originales con la edición y la correspondencia española documentadas. Los datos se limitan a títulos y localizadores. [Xanathar](https://www.dndbeyond.com/sources/dnd/xgte) · [Tasha](https://www.dndbeyond.com/sources/dnd/tcoe) · [Monstruos del Multiverso](https://www.dndbeyond.com/sources/dnd/motm)
- **Sage Advice y erratas.** El índice nuevo localiza encabezados de corrección y sus páginas citadas. La aplicación a una ficha queda condicionada al cotejo con la impresión local. [Sage Advice 2014](https://www.dndbeyond.com/sources/dnd/sac/sage-advice-compendium)
- **Nivel20 y 5etools legado.** La revisión de vías alternativas no identificó un catálogo con autorización verificable de reutilización masiva. La consulta del aviso legal de Nivel20 devolvió una pantalla que requiere JavaScript. El respaldo previo conserva las referencias de catálogo. [Nivel20](https://nivel20.com/legal) · [5etools 2014](https://2014.5e.tools/)

## Alcance de lo extraído

Los inventarios se apoyan en el índice de perfiles del Manual de Monstruos, la tabla de subclases de Xanathar, las listas de conjuros por clase del Manual del Jugador y los índices de los suplementos. Algunas entradas enumeran familias o referencias al texto. El informe conserva su tipo y sus correspondencias. Los totales esperados que no se puedan observar de forma independiente quedan como desconocidos.

Los datos locales añaden secciones y perfiles parciales, entre ellos características, acciones, reacciones, efectos regionales, precios, progresiones y rasgos. Los renglones dañados de las tablas conservan sus celdas ausentes. El inventario sobre el cuerpo del manual, las tablas de encuentros, el texto dividido entre columnas y las erratas por impresión todavía requieren trabajo. Los perfiles de criatura pueden contener grupos de acciones con localizador aunque falte separarlos o validarlos individualmente.
