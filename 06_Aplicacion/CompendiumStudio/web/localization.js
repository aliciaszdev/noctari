"use strict";

const languages = {es:"es-ES",en:"en-GB"};
let language = "es";
let showBothNames = false;
let showPendingLanguage = true;
const textBindings = new WeakMap();
const attributeBindings = new WeakMap();
const english = Object.fromEntries(`
Saltar al contenido|Skip to content
Áreas de trabajo|Workspaces
Espacio local|Local workspace
Reglas de 2014|2014 rules
Mostrar navegación|Show navigation
Panel general|Dashboard
Buscar fichas|Search entries
Edición documental|Document edition
Revisión documental|Document review
Revisión|Revision
Cargando Compendium Studio…|Loading Compendium Studio…
Confirmar cambio|Confirm change
Escribe ELIMINAR|Type ELIMINAR
Cancelar|Cancel
Confirmar|Confirm
Idioma|Language
Cambiar idioma|Switch language
Datos principales|Key details
Biblioteca|Library
Compendio|Compendium
Catálogo|Catalogue
Categoría|Category
Todas|All
Todos|All
Nombre|Name
Nivel|Level
Nombre en español|Spanish name
Nombre en inglés|English name
Inglés|English
Español|Spanish
Mostrar ambos nombres|Show both names
Mostrar avisos de traducción|Show missing translation notices
Traducción pendiente|Translation pending
Consultar original|View original
Idioma del contenido|Content language
Inicio|Home
Fichas|Entries
Ficha|Entry
Personajes|Characters
Opciones del personaje|Character options
Clases|Classes
Subclases|Subclasses
Razas|Races
Subrazas|Subraces
Linajes|Lineages
Trasfondos|Backgrounds
Dotes|Feats
Rasgos de clase|Class features
Rasgos raciales|Racial traits
Conjuros|Spells
Magia|Magic
Conjuro|Spell
Criaturas|Creatures
Bestiario|Bestiary
Criatura|Creature
Armas|Weapons
Armaduras|Armour
Escudos|Shields
Objetos mágicos|Magic items
Equipo|Gear
Equipamiento|Equipment
Herramientas|Tools
Vehículos|Vehicles
Venenos|Poisons
Reglas|Rules
Tablas|Tables
Reglas y tablas|Rules and tables
Condiciones|Conditions
Competencias|Proficiencies
Características|Ability scores
Habilidades|Skills
Contenido personal|Personal content
Nuevo Homebrew|New Homebrew
Nueva ficha|New entry
Avanzado|Advanced
Herramientas editoriales|Editorial tools
Borradores|Drafts
Borrador|Draft
Relaciones|Relationships
Auditorías|Audits
Incidencias|Issues
Expediente documental|Document dossier
Identidad canónica|Canonical identity
Editor de borrador|Draft editor
Cobertura de clases|Class coverage
Preparación editorial|Editorial preparation
Cotejo documental|Document comparison
Normalización|Normalisation
Normalización documental|Document normalisation
Primeros pasos|Getting started
Fuente local|Local source
Traducciones|Translations
Glosario|Glossary
Abrir glosario|Open glossary
Nuevo término|New term
Editar término|Edit term
Término guardado.|Term saved.
Guardar término|Save term
Seleccionar contexto|Select context
Contexto|Context
Estado|Status
Procedencia|Provenance
Licencia|Licence
Fuentes|Sources
Fuente|Source
Fuentes documentadas|Documented sources
Página|Page
Página anterior|Previous page
Página siguiente|Next page
Anterior|Previous
Siguiente|Next
Manual|Sourcebook
Todos los manuales|All sourcebooks
Sin manual|No sourcebook
Filtros|Filters
Buscar|Search
Limpiar filtros|Clear filters
Ordenar|Sort
Orden|Sort order
Nombre (A–Z)|Name (A–Z)
Nombre (Z–A)|Name (Z–A)
Por página|Per page
Resultados|Results
Editar|Edit
Editar ficha|Edit entry
Guardar cambios|Save changes
Guardar borrador|Save draft
Cambios guardados|Saved changes
Cambios guardados.|Changes saved.
Cambios sin guardar|Unsaved changes
Volver a la ficha|Back to entry
Volver a la ficha actual|Back to current entry
Guardar|Save
Cerrar|Close
Cotejar|Compare source
Cotejar ficha|Compare entry with source
Comparar|Compare
Cambios por campo|Changes by field
Duplicar|Duplicate
Crear variante|Create variant
Variantes|Variants
Variante personal|Personal variant
Configuración|Configuration
Resumen|Overview
Descripción|Description
Descripción completa|Full description
Descripción de trabajo|Working description
Descripción breve|Short description
Descripción · inglés|Description · English
Descripción · español|Description · Spanish
Estadísticas|Statistics
Movimiento|Movement
Sentidos|Senses
Rasgos|Traits
Acciones|Actions
Acciones adicionales|Bonus actions
Reacciones|Reactions
Acciones legendarias|Legendary actions
Capacidades especiales|Special abilities
Versiones reglamentarias|Rules versions
Progresión|Progression
Recursos|Resources
Propiedades|Properties
Efectos|Effects
Daño y efectos|Damage and effects
Requisitos|Requirements
Requisitos y relaciones|Requirements and relationships
Acceso y requisitos|Access and requirements
Opciones|Options
Historial|History
Historial de la ficha|Entry history
Original|Original
Versión|Version
Fecha|Date
Consulta|View
Actual|Current
Versión consultada|Selected version
Campo|Field
Consultar|View
Restaurar|Restore
Restaurar esta versión|Restore this version
Studio guardará la restauración en el historial de esta ficha.|Studio will save the restoration in this entry's history.
Propuestas anteriores|Earlier proposals
Versión de la propuesta|Proposal version
Consultar propuesta|View proposal
Comparar para recuperar|Compare to recover
Campos recuperables ·|Recoverable fields ·
Campos en conflicto ·|Conflicting fields ·
Campo documental|Document field
Los valores ya coinciden.|The values already match.
Recuperar en esta ficha|Recover into this entry
Recuperar cambios|Recover changes
Studio guardará una nueva versión de trabajo.|Studio will save a new working version.
Cambios recuperados.|Changes recovered.
Expediente avanzado|Advanced dossier
Avanzado · registros de origen|Advanced · source records
Versión histórica|Historical version
Procedencia por campo|Field provenance
Información general|General information
Campos de la ficha|Entry fields
Secciones de la ficha|Entry sections
Detalle de la ficha relacionada|Related entry details
Ancho del panel de detalle|Detail panel width
Cerrar detalle|Close details
Abrir ficha completa|Open full entry
Cantidad|Amount
Unidad|Unit
Añadir|Add
Quitar|Remove
Eliminar|Delete
Subir|Move up
Bajar|Move down
Sí|Yes
No|No
Sin dato|Unknown
Sin especificar|Unspecified
Sin ejecución|No run
No hay registros con esos filtros.|No entries match those filters.
Cargando…|Loading…
Cargando detalle…|Loading details…
Cargando comparación…|Loading comparison…
Consultando relaciones…|Loading relationships…
No se pudo abrir la vista|Could not open this view
No se pudo iniciar Studio|Could not start Studio
Reintentar|Retry
Ir al panel|Go to dashboard
Cambiar de revisión|Change revision
Salir del borrador|Leave the draft
Se descartarán los cambios sin guardar.|Unsaved changes will be discarded.
Falló la operación local.|The local operation failed.
En revisión|Under review
Incidencia crítica|Critical issue
Identidad|Identity
Identidad por resolver|Unresolved identity
Expediente|Dossier
Propuesta documental|Document proposal
Propuesta sobre fuente|Source proposal
Vinculado|Linked
Por identificar|Unidentified
Ficha parcial|Partial entry
Extraído|Extracted
Pendiente de cotejo|Pending comparison
Contrastado|Cross-checked
Bloqueado|Blocked
Parcial|Partial
Pendiente|Pending
Propuesta|Proposed
Ambigua|Ambiguous
Documental|Documentary
Crítica|Critical
Alta|High
Media|Medium
Baja|Low
Informativa|Informational
Confirmada|Confirmed
Oficial|Official
Personal|Personal
Excluido|Excluded
Oculto|Hidden
Archivado|Archived
Archivar|Archive
Descartado|Discarded
Desactivado|Inactive
Documento|Document
Completa|Complete
Puntuación|Score
Modificador|Modifier
Fuerza|Strength
Destreza|Dexterity
Constitución|Constitution
Inteligencia|Intelligence
Sabiduría|Wisdom
Carisma|Charisma
Furia|Rage
Defensa sin armadura|Unarmored Defense
Mejora de característica|Ability Score Improvement
Puntos de golpe|Hit points
Clase de armadura|Armor class
Bonificador de competencia|Proficiency bonus
Tirada de salvación|Saving throw
Tiradas de salvación|Saving throws
Salvaciones|Saving throws
Sintonización|Attunement
Requiere sintonización|Requires attunement
Espacio de conjuro|Spell slot
Tipo de daño|Damage type
Cortante|Slashing
Perforante|Piercing
Contundente|Bludgeoning
Daño|Damage
Ataque|Attack
Alcance|Range
Alcance normal|Normal range
Alcance máximo|Long range
Cuerpo a cuerpo|Melee
A distancia|Ranged
Sencilla|Simple
Marcial|Martial
Personalizada|Custom
Ligera|Light
Pesada|Heavy
Cortante|Slashing
Versátil|Versatile
Sutil|Finesse
Gran alcance|Reach
Precio|Price
Peso|Weight
Rareza|Rarity
Cargas|Charges
Nivel de acceso|Access level
Dado de golpe|Hit die
Dados de golpe|Hit dice
Nivel de conjuro|Spell level
Grado de conjuro|Spell level
Trucos|Cantrips
Truco|Cantrip
Escuela|School
Lanzamiento|Casting
Tiempo de lanzamiento|Casting time
Componentes|Components
Duración|Duration
Verbal|Verbal
Somático|Somatic
Material|Material
Concentración|Concentration
A niveles superiores|At higher levels
Desafío|Challenge
Tipo de criatura|Creature type
Tamaño|Size
Alineamiento|Alignment
Velocidad|Speed
Caminar|Walk
Volar|Fly
Nadar|Swim
Trepar|Climb
Excavar|Burrow
Lenguas|Languages
Idiomas|Languages
Tabla|Table
Filas|Rows
Columnas (una por línea)|Columns (one per line)
Seleccionar categoría|Select category
Selecciona el tipo de contenido que vas a preparar.|Select the type of content you want to prepare.
Abrir formulario|Open form
Mis borradores|My drafts
Trabajo pendiente|Pending work
Reglamento|Rules reference
Personalización|Personalisation
Administración avanzada|Advanced administration
Catálogo documental|Document catalogue
Identidades canónicas|Canonical identities
Progresiones|Progressions
PNJ|NPCs
Invocaciones|Summons
Guaridas|Lairs
Mecánicas|Mechanics
Tipos de daño|Damage types
Tamaños|Sizes
Tipos de criatura|Creature types
Alineamientos|Alignments
Escuelas de magia|Schools of magic
Propiedades de armas|Weapon properties
Unidades|Units
Trampas|Traps
Peligros|Hazards
Nueva arma|New weapon
Nueva armadura|New armour
Nuevo escudo|New shield
Nueva criatura|New creature
Nuevo conjuro|New spell
Nueva clase|New class
Nueva subclase|New subclass
Nueva raza|New race
Nueva subraza|New subrace
Nueva dote|New feat
Nueva tabla|New table
Nueva regla|New rule
Nuevo objeto mágico|New magic item
Nuevo trasfondo|New background
Nuevo PNJ|New NPC
Ficha de trabajo|Working entry
Volver a Traducciones|Back to Translations
Traducciones del componente|Component translations
Componentes documentados|Documented components
Descripción en español|Spanish description
Descripción en inglés|English description
Descripciones|Descriptions
Nombres|Names
Grupos de componentes|Component groups
Comparar y editar|Compare and edit
Compara los textos de cada ficha y consulta su procedencia.|Compare the texts for each entry and inspect their sources.
Hay traducciones vinculadas a una versión anterior.|Some translations are linked to an earlier version.
Previsualizar traducción automática|Preview machine translation
Traducción automática pendiente de un modelo local.|Machine translation requires a local model.
Seleccionar ficha|Select entry
Idioma de destino|Target language
Ambos idiomas|Both languages
Nombre o alias|Name or alias
Entidad|Entry
Ausentes|Missing
Automática|Machine translation
Automáticas|Machine translations
Revisada|Reviewed
Revisadas|Reviewed
Oficiales|Official
Oficial contrastada|Verified official
Personales|Personal
Pendientes|Pending
Desactualizadas|Outdated
Conflictos|Conflicts
Conflicto|Conflict
Cobertura|Coverage
Contenido|Content
Propuestas del glosario local|Local glossary suggestions
Previsualizar impacto|Preview impact
Coincidencias documentadas|Documented matches
Homebrew sin nombre inglés en la página|Homebrew on this page missing an English name
Términos en conflicto|Conflicting terms
Ninguno|None
Editar sección|Edit section
Esta sección está pendiente de completar o cotejar.|This section is awaiting completion or comparison.
Esta ficha conserva su lectura de origen. Los cambios aparecerán aquí al guardar.|This entry keeps its original source. Saved changes will appear here.
Los valores de esta versión coinciden con la ficha actual.|This version has the same values as the current entry.
Incidencia crítica. Consulta Fuentes antes de usar este perfil.|Critical issue. Check Sources before using this profile.
Cotejo bloqueado|Document review blocked
Fuentes · diferencia por revisar|Sources · discrepancy to review
Otro valor documentado|Alternative documented value
Registros de origen|Source records
Preparar propuesta documental|Prepare document proposal
Mostrar u ocultar PDF|Show or hide PDF
Confirmar lectura|Confirm reading
Confirmar extracción correcta|Confirm correct extraction
Lectura propuesta|Proposed reading
Evidencia|Evidence
Historial de decisiones|Decision history
Deshacer|Undo
Abrir versión de trabajo|Open working version
Guardar la característica de trabajo|Save working ability score
La incidencia de la publicación seguirá visible.|The publication issue will remain visible.
La ficha cambió desde que la abriste. Vuelve a abrirla para editar la última versión.|The entry changed after you opened it. Reopen it to edit the latest version.
La ficha o la propuesta cambió. Vuelve a revisar la recuperación.|The entry or proposal changed. Review the recovery again.
La propuesta no se puede recuperar sin resolver las diferencias.|Resolve the discrepancies before applying this proposal.
No hay un modelo local instalado para este par de idiomas.|There is no local model installed for this language pair.
El modelo local no pudo traducir este texto.|The local model could not translate this text.
Consulta la fuente en el expediente documental.|Open the source in the document dossier.
Edición de trabajo|Working edition
Requiere nivel|Requires level
Acceso|Access
Acceso a conjuros|Spell access
Conjuro o acceso|Spell or access
Origen del acceso|Access source
Tipo de acceso|Access type
Grado|Level
Lista de clase|Class spell list
Lista ampliada|Expanded spell list
Siempre preparado|Always prepared
Rasgo o referencia|Feature or reference
Rasgo o referencia documentada|Documented feature or reference
Requisitos y multiclase|Requirements and multiclassing
Multiclase|Multiclassing
Trasfondo|Background
Personalidad|Personality
Rasgos de personalidad|Personality traits
Ideales|Ideals
Vínculos|Bonds
Defectos|Flaws
Beneficios|Benefits
Equipo inicial|Starting equipment
Elecciones de equipo|Equipment choices
Elecciones de competencias|Proficiency choices
Elecciones de idioma|Language choices
Opciones y herencia|Options and inheritance
Variantes y reglas opcionales|Variants and optional rules
Variantes y trabajo local|Variants and local work
Relaciones de trabajo|Working relationships
Entidad principal|Parent entry
Atributos de la publicación|Publication traits
Desafío de forma salvaje|Wild Shape challenge rating
Acción súbita|Action Surge
Recuperación arcana|Arcane Recovery
Alcance del aura|Aura range
Inspiración bárdica|Bardic Inspiration
Dados de crítico brutal|Brutal Critical dice
Canalizar divinidad|Channel Divinity
Destruir muertos vivientes|Destroy Undead
Ataques adicionales|Extra attacks
Enemigos predilectos|Favoured enemies
Terrenos predilectos|Favoured terrain
Indomable|Indomitable
Objetos imbuidos|Infused items
Infusiones conocidas|Infusions known
Invocaciones conocidas|Invocations known
Puntos de ki|Ki points
Dado de artes marciales|Martial Arts die
Metamagias conocidas|Metamagic options known
Furias|Rages
Daño de furia|Rage damage
Ataque furtivo|Sneak Attack
Canción de descanso|Song of Rest
Puntos de hechicería|Sorcery points
Movimiento sin armadura|Unarmored Movement
Forma salvaje con vuelo|Wild Shape with flight
Forma salvaje con nado|Wild Shape with swimming
Conversión de espacios|Create spell slots
Arma base|Base weapon
Abrir entidad base|Open base entry
Comparación con la entidad base|Comparison with the base entry
Configuración publicada|Published configuration
Configuración derivada|Derived configuration
Tipo de arma|Weapon type
Categoría del arma|Weapon category
Categoría de armadura|Armour category
Categoría de equipo|Equipment category
Armaduras ligeras|Light armour
Armaduras medias|Medium armour
Armaduras pesadas|Heavy armour
Fuerza requerida|Required Strength
Desventaja en Sigilo|Stealth disadvantage
Límite de Destreza|Dexterity cap
CA base|Base AC
CA|AC
PG|HP
PG temporales|Temporary HP
Puntos de golpe iniciales|Starting hit points
Puntos de golpe a niveles superiores|Hit points at higher levels
Bonificador de escudo|Shield bonus
Bonificador al ataque|Attack bonus
Bonificador al daño|Damage bonus
Bonificador mágico de CA|Magic AC bonus
Rasgos y acciones|Traits and actions
Acciones especiales|Special actions
Resistencias e inmunidades|Resistances and immunities
Defensas frente al daño|Damage defences
Resistencias|Resistances
Inmunidades|Immunities
Vulnerabilidades|Vulnerabilities
Resistencia|Resistance
Inmunidad|Immunity
Vulnerabilidad|Vulnerability
Estados|Conditions
Tipo de ataque|Attack type
Ataque, daño y condiciones|Attack, damage and conditions
Distancia|Distance
Objetivos|Targets
Recarga|Recharge
Frecuencia|Frequency
Restricciones|Restrictions
Movimiento y sentidos|Movement and senses
Sentidos e idiomas|Senses and languages
Puntuaciones de característica pendientes.|Ability scores are pending.
Movimiento pendiente.|Movement is pending.
Experiencia|Experience
Diminuto|Tiny
Pequeño|Small
Mediano|Medium
Grande|Large
Enorme|Huge
Gargantuesco|Gargantuan
Aberración|Aberration
Bestia|Beast
Celestial|Celestial
Autómata|Construct
Dragón|Dragon
Elemental|Elemental
Feérico|Fey
Infernal|Fiend
Gigante|Giant
Humanoide|Humanoid
Monstruosidad|Monstrosity
Cieno|Ooze
Planta|Plant
Muerto viviente|Undead
Fórmula|Formula
Dados|Dice
Modificador fijo|Fixed modifier
Caras|Sides
Característica|Ability
Término|Term
Añadir término|Add term
Componentes de daño y efectos|Damage and effect components
Curación|Healing
Desplazamiento|Movement
Invocación|Summoning
Transformación|Transformation
Modificación de estadística|Stat modification
Cambio de recurso|Resource change
Adicional|Extra
Alternativo|Alternative
Condicional|Conditional
Persistente|Persistent
Mediante cargas|Uses charges
Solo crítico|Critical only
Sustitución de tipo|Type replacement
Piezas de cobre|Copper pieces
Piezas de plata|Silver pieces
Piezas de electro|Electrum pieces
Piezas de oro|Gold pieces
Piezas de platino|Platinum pieces
Libras|Pounds
Kilogramos|Kilograms
Pies|Feet
Metros|Metres
Asaltos|Rounds
Minutos|Minutes
Horas|Hours
Días|Days
Abjuración|Abjuration
Conjuración|Conjuration
Adivinación|Divination
Encantamiento|Enchantment
Evocación|Evocation
Ilusión|Illusion
Nigromancia|Necromancy
Transmutación|Transmutation
Auditoría rápida|Quick audit
Auditoría completa|Full audit
Resultados de auditoría|Audit results
Consultar controles|View checks
Control|Check
Controles|Checks
Superado|Passed
Fallido|Failed
Aviso|Warning
Omitido|Skipped
Revisión manual|Manual review
Ejecutado|Executed
Sin evaluar|Not assessed
Sustituido|Superseded
Apto documentalmente|Documentarily eligible
Campos incompletos o sin modelo|Incomplete or unmodelled fields
Incidencias altas o críticas|High or critical issues
Campos requeridos sin cotejar|Required fields awaiting comparison
Identidad pendiente|Pending identity
Dependencias pendientes|Pending dependencies
Vínculo pendiente|Pending relationship
Cotejo del propietario pendiente|Pending owner review
Requisitos estructurales presentes|Structural requirements present
Campos contrastados|Cross-checked fields
Este campo se conserva en su fuente.|This field is retained in its source.
Desconocido|Unknown
Abre la versión actual para editar la ficha.|Open the current version to edit this entry.
Acción de revisión|Review action
Anchura|Width
Aplicación|Application
Aprobado localmente|Approved locally
Archivar relación|Archive relationship
Archivar vínculo|Archive link
Auditoría ·|Audit ·
Añadir acción|Add action
Añadir campo|Add field
Añadir fila|Add row
Borrador homebrew creado.|Homebrew draft created.
Borradores abiertos|Open drafts
Buscar un registro|Find a record
Cambiar de categoría|Change category
Cambiar de ficha|Switch entry
Cambios recientes|Recent changes
Campo nuevo|New field
Cancelar auditoría|Cancel audit
Cancelar cambios|Cancel changes
Cargando relaciones…|Loading relationships…
Categoría relacionada|Related category
Cobertura por categoría|Coverage by category
Cobertura por manual|Coverage by sourcebook
Combinación|Combination
Comparación con la ejecución anterior|Comparison with the previous run
Comparar revisiones|Compare revisions
Compendium Studio|Compendium Studio
Condiciones o restricciones|Conditions or restrictions
Condición|Condition
Condición o excepción|Condition or exception
Condición o restricción|Condition or restriction
Consultar otro expediente|View another dossier
Correspondencia registrada como decisión local.|Match recorded as a local decision.
Crear propuestas seleccionadas|Create selected proposals
Críticos|Critical
Decisión|Decision
Decisión guardada.|Decision saved.
Decisión registrada en el historial local.|Decision recorded in local history.
Defensa|Defence
Deja en blanco los datos desconocidos. Marca «Ilimitados» cuando corresponda.|Leave unknown values blank. Select “Unlimited” where appropriate.
Descartar cambios sin guardar|Discard unsaved changes
Descartar los cambios|Discard changes
Dirección|Direction
Disponibilidad|Availability
Documento original|Original document
Efecto|Effect
Ejecuciones locales|Local runs
Ejecución|Run
Ejecución de referencia|Reference run
Entidad o condición documentada|Documented entry or condition
Escalado|Scaling
Escribe un nombre antes de guardar.|Enter a name before saving.
Escuelas del mago por revisar|Wizard schools awaiting review
Esta página no contiene coincidencias pendientes.|This page has no pending matches.
Esta revisión no tiene una auditoría local.|There is no local audit for this revision.
Estado de revisión|Review status
Estado editorial|Editorial status
Este expediente no tiene incidencias registradas.|No issues have been recorded for this dossier.
Evaluación de la revisión|Revision assessment
Forma de acceso|Access method
Fuente y evidencia|Source and evidence
Gravedad abierta|Open severity
Grupo|Group
Grupo de alternativas o sustituciones|Group of alternatives or replacements
Guardar acceso|Save access
Guardar cambios con variantes|Save changes with dependent variants
Guardar traducciones propuestas|Save suggested translations
Incidencias abiertas|Open issues
Indica el motivo.|Enter a reason.
Indica un nombre nuevo para el campo.|Enter a new field name.
Inventarios de conjuros|Spell inventories
Justificación|Reason
La cobertura de recursos, opciones, prerrequisitos y reglas opcionales queda pendiente de cotejo por clase.|Resources, options, prerequisites and optional rules still need comparison by class.
La descripción original se conserva en su expediente. Puedes añadir una descripción de trabajo.|The dossier retains the original description. You can add a working description.
La ficha aún no tiene datos estructurados de consulta.|This entry has no structured reading data yet.
La revisión documental no registra incidencias para esta ficha.|The document review records no issues for this entry.
Localizador|Locator
Los borradores que guardes aparecerán aquí.|Drafts you save will appear here.
Los controles compartidos mantienen el mismo estado.|Shared checks keep the same status.
Matriz de clases|Class matrix
Modo de acceso|Access mode
Mostrar|Show
Motivo|Reason
Motivo de los cambios|Reason for changes
Mínimo|Minimum
Nivel de clase|Class level
No hay fichas con esos filtros.|No entries match those filters.
No hay incidencias abiertas.|There are no open issues.
No hay relaciones activas ni borradores derivados.|There are no active relationships or derived drafts.
No hay textos pendientes compatibles en la selección.|The selection has no supported texts awaiting translation.
Noctari Auditor|Noctari Auditor
Nombre de la copia|Copy name
Nombres alternativos separados por punto y coma|Alternate names separated by semicolons
Nuevo borrador|New draft
Objetivo|Target
Opción reglamentaria|Rules option
Origen|Origin
Progreso de ejecución|Run progress
Puedes crear una variante personal desde esta ficha.|You can create a personal variant from this entry.
Puntuación de trabajo|Working score
Página física|Physical page
Quitar acción|Remove action
Quitar fila|Remove row
Recurso consumido|Resource consumed
Referencia|Reference
Referencia de la evidencia|Evidence reference
Relación|Relationship
Relación actualizada.|Relationship updated.
Relación guardada en ambos expedientes.|Relationship saved in both dossiers.
Restaura la ficha antes de editarla.|Restore the entry before editing it.
Restaura una versión desde el historial para seguir editando.|Restore a version from history to continue editing.
Restaurar herencia|Restore inheritance
Restaurar la versión|Restore version
Restaurar requisitos|Restore requirements
Restaurar vínculo|Restore link
Salir del formulario|Leave the form
Selecciona el registro que se vincula.|Select the record to link.
Selecciona la ficha que quieres vincular.|Select the entry to link.
Selecciona un registro para consultar sus relaciones.|Select a record to view its relationships.
Selecciona una categoría de la biblioteca.|Select a library category.
Selecciona una página del ejemplar local.|Select a page of the local copy.
Sin localizadores para este campo.|No locators for this field.
Tipo|Type
Tipo de competencia|Proficiency type
Tipo de requisito|Requirement type
Tipo documental|Document type
Todavía no hay auditorías locales.|There are no local audits yet.
Usos|Uses
Valor propuesto|Suggested value
Ver|View
Ver evidencia|View evidence
Ver evidencia del campo|View field evidence
Verifica las relaciones y las fichas dependientes antes de cambiar el estado.|Check relationships and dependent entries before changing the status.
Versiones y decisiones|Versions and decisions
Vincular ficha|Link entry
Volver a heredar|Inherit again
Volver a heredar los campos de la base|Reinherit fields from the base entry
Zoom|Zoom
Última auditoría|Latest audit
Elegir|Select
Precio y peso|Price and weight
Descripción de la configuración|Configuration description
Munición|Ammunition
Arrojadiza|Thrown
Especial|Special
A dos manos|Two-handed
Sin lanzamiento|No spellcasting
Completo|Full
Medio|Half
Magia de pacto|Pact Magic
Común|Common
Infrecuente|Uncommon
Raro|Rare
Muy raro|Very rare
Legendario|Legendary
Ilimitado|Unlimited
Ilimitados|Unlimited
Plano|Plane
Planeo|Hover
Detalle disponible en la fuente|Details available in the source
Sin modificador|No modifier
Con límite|Capped
Recursos y usos|Resources and uses
Bonificador de CA del escudo|Shield AC bonus
Propiedades del arma|Weapon properties
Propiedades mágicas|Magic properties
Munición compatible|Compatible ammunition
Restricciones y propiedades especiales|Restrictions and special properties
Daño y curación|Damage and healing
Describe qué comprobaste y con qué evidencia.|Describe what you checked and the evidence you used.
Escuela de magia|School of magic
Tiro de salvación|Saving throw
Lanzamiento de conjuros|Spellcasting
Resistencia al daño|Damage resistance
Bonificadores de característica|Ability score bonuses
Materiales|Materials
Área|Area
Forma del área|Area shape
Dimensión del área|Area size
Número de objetivos|Number of targets
Detalle de sintonización|Attunement details
Escalado de daño|Damage scaling
Escalado de curación|Healing scaling
Descripción o rasgos|Description or traits
Guarida|Lair
Efectos regionales|Regional effects
Filas de tabla|Table rows
Capacidad de carga|Carrying capacity
Carga|Cargo
Tripulación|Crew
Pasajeros|Passengers
Prerrequisitos|Prerequisites
Competencia|Proficiency
Detalles del rasgo|Feature details
Categorías de equipo|Equipment categories
Opciones raciales|Racial options
Otras referencias|Other references
Clase de Armadura|Armor class
Previsualizar cambios|Preview changes
Restaurar la ficha original|Restore original entry
Datos de Open5e|Open5e data
SRD en inglés|English SRD
DRS en español|Spanish SRD
Reglas básicas de 2014|2014 core rules
Archivo de 5e Bits|5e Bits archive
Consulta documental|Document review
Seleccionar manual|Select sourcebook
Nombre ascendente|Name ascending
Nombre descendente|Name descending
Reintentar traducciones automáticas|Retry machine translations
El lote alcanzó el límite de propuestas. Revisa los resultados antes de continuar.|The batch reached the suggestion limit. Review the results before continuing.
`.trim().split("\n").map(line=>line.split("|")));

function tr(key) {
  key=String(key);
  const label=key.trim();
  return language==="en"&&label&&Object.hasOwn(english,label)?key.replace(label,()=>english[label]):key;
}

function binding(read) {
  const node=document.createTextNode(read());
  textBindings.set(node,read);
  return node;
}

const uiText=key=>binding(()=>tr(String(key)));
const localContent=(es,en)=>binding(()=>language==="en"?en||es||"":es||en||"");
const contentText=value=>document.createTextNode(String(value??""));
const preferContent=(es,en)=>language==="en"?en||es:es||en;
const localizedName=(es,en,fallback="")=>localContent(es||(!en?fallback:""),en||(!es?fallback:""));
const localeMessage=(es,en)=>binding(()=>language==="en"?en:es);
const alternateName=(es,en)=>es&&en&&es!==en?h("small",{class:"meta localized-alternate"},
  binding(()=>showBothNames?(language==="en"?es:en):"")):null;

function localeOptions() {
  const both=input("",null,{type:"checkbox",checked:showBothNames,onchange:event=>{
    showBothNames=event.target.checked;
    remember("both-names",showBothNames);
    refreshLocale();
  }});
  const pending=input("",null,{type:"checkbox",checked:showPendingLanguage,onchange:event=>{
    showPendingLanguage=event.target.checked;
    remember("show-pending-language",showPendingLanguage);
    refreshLocale();
  }});
  return h("div",{class:"actions"},h("label",{},both,"Mostrar ambos nombres"),
    h("label",{},pending,"Mostrar avisos de traducción"));
}

function localAttribute(node,key,value) {
  const entries=attributeBindings.get(node)||new Map();
  entries.set(key,value);
  attributeBindings.set(node,entries);
  node.setAttribute(key,tr(value));
}

function setUiText(node,key) {
  node.replaceChildren(uiText(key));
}

function refreshLocale() {
  document.documentElement.lang=language;
  document.documentElement.classList.toggle("show-alternate-names",showBothNames);
  document.documentElement.classList.toggle("show-pending-language",showPendingLanguage);
  const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT|NodeFilter.SHOW_ELEMENT);
  while(walker.nextNode()){
    const node=walker.currentNode;
    if(textBindings.has(node))node.nodeValue=textBindings.get(node)();
    if(attributeBindings.has(node)){
      for(const [key,value] of attributeBindings.get(node))node.setAttribute(key,tr(value));
    }
  }
  for(const button of document.querySelectorAll("[data-language]"))
    button.setAttribute("aria-pressed",String(button.dataset.language===language));
  const page=location.hash.slice(1).split("?")[0]||"inicio";
  document.title=tr(sectionName(page))+" · Compendium Studio";
}

function setupLocale() {
  const previous=pref("language","es");
  language=Object.hasOwn(languages,previous)?previous:"es";
  showBothNames=pref("both-names",false);
  showPendingLanguage=pref("show-pending-language",true);
  const staticNodes=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
  while(staticNodes.nextNode()){
    const node=staticNodes.currentNode;
    const key=node.nodeValue.trim();
    if(key)textBindings.set(node,()=>tr(key));
  }
  for(const node of document.querySelectorAll("[aria-label]"))localAttribute(node,"aria-label",node.getAttribute("aria-label"));
  for(const button of document.querySelectorAll("[data-language]")){
    button.addEventListener("click",()=>{
      const position={left:window.scrollX,top:window.scrollY,behavior:"instant"};
      language=button.dataset.language;
      remember("language",language);
      refreshLocale();
      window.scrollTo(position);
    });
  }
  refreshLocale();
}
