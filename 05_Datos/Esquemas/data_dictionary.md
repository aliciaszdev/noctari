# Diccionario de datos

| Tabla o vista | Granularidad y consulta |
|---|---|
| `source`, `source_file` | Fuente investigada, idioma, licencia, autoridad, versión y hash de cada original local. |
| `import_run`, `run_version` | Resultado, lectura, nuevos, coincidencias, duración y versiones de un lote. |
| `category`, `entity` | Categoría e identidad estable del compendio. |
| `entity_version` | Ocurrencia identificable del origen con JSON, digest, vigencia, revisión y automatización. |
| `field_evidence` | Origen por campo, localizador, método y estado. Un valor nulo remite al JSON de la versión. |
| `label`, `label_fts`, `current_entity` | Etiquetas por idioma y alias, texto indexado y nombres elegidos entre perfiles vigentes. |
| `spell` | Nivel, escuela, lanzamiento, alcance, duración, concentración, ritual y componentes. Los efectos y escalados disponibles se conservan en el perfil y los casos. |
| `creature`, `action` | CA, PG, VD y perfil JSON por versión. Acciones, rasgos, reacciones y otros bloques ordenados por fase. |
| `progression` | Clase, subclase, nivel, rasgos, competencia, magia y recursos. |
| `relation`, `variant` | Relaciones con FK hacia otra entidad y variaciones o revisiones de una entidad base. |
| `document`, `document_page` | Páginas, índice, año, idioma, edición, ISBN si se recuperó, calidad, método OCR e incidencias. |
| `issue` | Pistas de revisión y problemas detectados por fuente y localizador. |
| `mechanic`, `mechanic_case`, `mechanic_trigger` | Bloque reutilizable, ejemplo declarativo y entradas para el despacho de eventos. |
| `migration` | Migraciones instaladas y SHA-256 de su SQL. |
| `source_review` | Archivo, identificador original, modelo, destino, hash, criterio y vínculo opcional por fila revisada. |
| `manual_inventory` | Título esperado del índice, localizador de origen y posibles entidades extraídas. |
| `issue_resolution` | Evidencia verificable de cierre de una incidencia de ingestión. |
| `open5e_feature_levels` | Rasgos con requisitos, clase o subclase, nivel y valores de progresión. |
| `open5e_creature_resources` | Usos, coste legendario y parámetros de recarga presentes en los componentes de criatura. |

El esquema previsto para la base mutable está en `campaign.sql`. Sus plantillas de Homebrew, perfiles alternativos e instancias de actor son independientes de las importaciones del catálogo.
