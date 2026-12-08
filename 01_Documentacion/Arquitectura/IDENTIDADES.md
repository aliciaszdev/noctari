# Identidades del compendio de 2014

| Concepto | Representación en 01C.1 |
|---|---|
| Identidad canónica | ID estable consultable en `canonical_entity`. El ID histórico puede corresponder consigo mismo, redirigir a otro ID o tener registros con contextos diferentes. |
| Nombre localizado y alias | `label` conserva el nombre y los alias de origen. `identity_name` conserva las denominaciones acreditadas añadidas durante el cotejo, con fuente y página cuando corresponde. `canonical_label` reúne ambas procedencias para el catálogo. |
| Registro original | `entity_version` conserva la fuente, clave, carga, huella y estado de cada registro. `run_version` conserva la activación por importación. |
| Evidencia | `field_evidence`, `document_page` y `source_review` conservan la evidencia original. `identity_decision` identifica la evidencia usada en la decisión. |
| Componente de extracción | Bloque, localizador, referencia, aportación parcial o fragmento clasificable en `canonical_record`. |
| Perfil reglamentario | `canonical_record.kind` identifica el alcance observable de un perfil de origen. La selección de un perfil canónico completo se reserva para una fase posterior. |
| Variante oficial | `variant` conserva la afirmación de origen y su enlace. |
| Revisión y errata | Clasificaciones independientes en `canonical_record`. Una revisión puede conservar una identidad documental previa. Una errata conserva la fuente y el localizador de la corrección. |
| Configuración parametrizada | `identity_configuration` relaciona ficha de origen, familia mágica y equipo base. Las opciones explícitas del original siguen en su carga, incluso cuando falta identificar un modificador de daño. |
| Homebrew | Identidad con su propio ámbito, mantenida en el almacén local correspondiente. |
| Instancia de campaña | Estado mutable del esquema de campaña, vinculado a la identidad y a la versión que se utilice. |

Cada redirección se valida con la edición, los localizadores y los atributos aplicables. En conjuros se comprueban nivel, escuela, concentración, ritual y tiempo, alcance y duración de cabecera. En equipo básico se contrastan precio y dado inicial o clase de armadura. La política revisada se encuentra en [identity_2014.json](../../05_Datos/Esquemas/identity_2014.json). Una huella documental distinta obliga a volver a cotejar las decisiones que dependan de ese ejemplar. Un perfil traducido puede conservar diferencias de procedencia y redacción.

El identificador de un contexto se deriva del ID histórico y del propietario o capítulo. La política separa las secciones genéricas de clase del DRS mediante su página cotejada y el tipo de apartado. Los rasgos de visión en la oscuridad conservan la relación particular con cada raza cuando la fuente la indica. Destinos ambiguos de relaciones se señalan en `canonical_relation.target_needs_context`. Las claves enlazadas históricas permanecen disponibles para auditoría y no se reasignan arbitrariamente.

Los niveles de confianza son `documented`, `identifier`, `probable`, `ambiguous`, `rejected` y `pending`. El nombre, la semejanza de una cabecera y una puntuación local pueden proponer una revisión. Una redirección se materializa solamente con evidencia verificable. Un título bibliográfico ayuda a localizar un perfil y se cuenta como registro de nombre o componente. Los recuentos en `entity_version` incluyen toda clase de registros activos y deben interpretarse junto a `canonical_record.kind`.

La búsqueda FTS5 consulta las etiquetas originales y las añadidas, usa la identidad reconciliada para agrupar los resultados y conserva las búsquedas sobre bases con el esquema anterior. Los encabezados y fragmentos reclasificados permanecen consultables por ID histórico en SQL. La capa de decisiones registra los cambios en una transacción y puede retirarse en conjunto; la copia SQLite permite volver al esquema y al estado exacto anteriores.
