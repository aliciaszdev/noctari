# Relaciones

```mermaid
erDiagram
    SOURCE ||--o{ SOURCE_FILE : registra
    SOURCE ||--o{ IMPORT_RUN : importa
    IMPORT_RUN ||--o{ RUN_VERSION : activa
    ENTITY_VERSION ||--o{ RUN_VERSION : participa
    CATEGORY ||--o{ ENTITY : clasifica
    ENTITY ||--o{ ENTITY_VERSION : tiene
    SOURCE ||--o{ ENTITY_VERSION : aporta
    ENTITY_VERSION ||--o{ LABEL : denomina
    ENTITY_VERSION ||--o{ FIELD_EVIDENCE : documenta
    ENTITY_VERSION ||--o{ RELATION : origina
    ENTITY ||--o{ RELATION : destino
    ENTITY_VERSION ||--o{ VARIANT : instancia
    ENTITY ||--o{ VARIANT : base
    ENTITY_VERSION ||--o| SPELL : proyecta
    ENTITY_VERSION ||--o| CREATURE : proyecta
    ENTITY_VERSION ||--o| PROGRESSION : proyecta
    ENTITY_VERSION ||--o{ ACTION : contiene
    SOURCE ||--o| DOCUMENT : entrega
    DOCUMENT ||--o{ DOCUMENT_PAGE : contiene
    SOURCE ||--o{ ISSUE : registra
    ENTITY o|--o{ MECHANIC_CASE : ejemplifica
    MECHANIC_CASE ||--o{ MECHANIC_TRIGGER : activa
```

`relation.kind` y `field_path` distinguen clase, subclase, progreso, rasgo, competencia, requisito, fuente de conjuro o dependencia entre reglas. Las relaciones particulares de origen se mantienen unidas a su versión. Las entidades de campaña usan identificadores de plantilla como referencias externas al SQLite del compendio.
