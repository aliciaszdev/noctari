# Compendio 0.3.0

Repositorio oficial [aliciaszdev/noctari](https://github.com/aliciaszdev/noctari).

Python 3.11 compila un catálogo local en SQLite con SQL estricto, JSON1 y FTS5. La red se usa en la adquisición. El almacenamiento original conserva el archivo y su SHA-256. La preparación da contexto a cada registro y al inventario de PDF. El compendio contiene identidades, perfiles por fuente, traducciones, relaciones, proyecciones tipadas y evidencia. Campañas y Homebrew tienen un esquema inicial independiente.

| Componente | Versión | Compatibilidad |
|---|---|---|
| Compendio | 0.3.0 | Migraciones 001–006 y catálogo mecánico 0.2.0 |
| Migraciones de compendio | 6 | SQLite 3.39 o superior con FTS5 y JSON1. |
| Extractores PDF | 1.1 | Preparación y validación de revisiones PDF, con historial de 01C.2. |
| Catálogo y esquema de mecánicas | 0.2.0 | Solo casos del reglamento 2014. |
| Formato inicial de campaña | 0.1.0 | Prototipo SQL independiente para plantillas y estado variable. |
| Aplicación y motor | Fase pendiente | Los datos son declarativos. Los casos aún requieren un intérprete y pruebas funcionales. |

El ID usa `categoría:clave`. Las publicaciones estructuradas se corresponden por identificador estable o nombre inglés inequívoco. El diccionario español y los perfiles numéricos con firma única del mismo SRD enlazan material bilingüe. Los emparejamientos aproximados y los registros con evidencia insuficiente quedan en incidencias. Las fichas provisionales conservan el código del manual y la clave de su primera cabecera. Una corrección de nombre debe conservar el ID existente mediante un cruce explícito.

Cada ocurrencia de origen tiene `external_id`, hash, importación, fuente y estado de revisión. `run_version` preserva qué versiones se activaron en cada ejecución. Una actualización desactiva versiones anteriores por fuente y la transacción revierte el lote completo si falla. La coincidencia entre entidades permite visualizar diferencias de fuente sin sobrescribir los perfiles. Las variantes declaradas pueden conservar el perfil base con sus propios cambios.

La ampliación 01B añade una etapa incremental. `source_review` guarda el destino de los componentes, referencias, registros redundantes y datos adicionales de cada instantánea. `manual_inventory` conserva la ubicación editorial y la vincula con candidatos normalizados por separado. Los adjuntos de perfiles en español requieren una firma numérica única en ambas fuentes. El alcance de la coincidencia se conserva en sus metadatos.

La fase 01C.1 añade una lectura de [identidades reconciliadas](IDENTIDADES.md) sobre los registros históricos. El catálogo consulta `canonical_entity`. La extracción, la procedencia y las claves de cada versión siguen en las tablas de origen.

La fase 01C.2 añade la [preparación de extractos PDF](EXTRACCION_PDF.md) a SQLite. La migración 005 crea tablas y vistas propias para las páginas, bloques, candidatos y valores. La resolución consulta `canonical_record` y `canonical_label`, y registra la relación propuesta con su versión de origen.

Las distancias del modelo declarativo se expresan en pies. El dato de origen conserva sus unidades, por ejemplo los metros redondeados de algunos PDF. Las fórmulas son árboles con literales, dados, variables controladas y operaciones cerradas. Los casos se validan con JSON Schema 2020-12. En una fase futura se deberá validar límites de evaluación, variables y repetición antes de interpretar una fórmula.

Los disparadores se indexan por evento, momento y prioridad. El motor podrá recuperar solo los casos del evento y del actor relevante, con confirmación del DM. El cambio de perfil especifica campos conservados, sustituidos y restaurados. Las fichas de criatura de una campaña se instancian con estado mutable e ID de plantilla y versión de referencia.
