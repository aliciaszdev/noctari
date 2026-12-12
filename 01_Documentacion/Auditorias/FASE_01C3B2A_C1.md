# Noctari · Evaluación de inventarios y fuentes

## Resultados de C1

Se inspeccionaron tres libros, diez hojas y **808 entradas de referencia**, más 28 filas auxiliares de opciones. Los libros contienen resúmenes de trabajo. Las menciones de dados, efectos, estados y traducciones requieren cotejo antes de convertirse en reglas o textos acreditados.

| Inventario | Entradas | Núcleo completo según C1 | Parciales | Solo referencia | Propuesta documental | Ambiguas | Pendientes | Ausentes en el contraste |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Conjuros | 523 | 270 | 107 | 0 | 7 | 10 | 37 | 92 |
| Clases | 13 | 2 | 11 | 0 | 0 | 0 | 0 | 0 |
| Subclases | 118 | 0 | 40 | 33 | 12 | 0 | 1 | 32 |
| Razas y variantes por publicación | 154 | 17 | 12 | 0 | 0 | 2 | 45 | 78 |

Una ausencia significa que el procedimiento local carece de evidencia para vincular la fila. Un pendiente puede tener señales de nombre, publicación, categoría o mecánica. Treinta y cinco filas de conjuros tienen coincidencias de firma mecánica para revisar. Las firmas comparan al menos siete atributos y conservan sus discrepancias. Sirven para orientar el cotejo. Los 523 conjuros se atribuyen en el Excel al reglamento 2014 y sus suplementos hasta 2023. Eso define su alcance declarado. La publicación inicial está acreditada para 331 correspondencias canónicas seleccionadas.

**Conjuros.** SQLite contiene **490 identidades canónicas**. La comparación resuelve 377 correspondencias, nueve de ellas por alias o espaciado. Quedan 113 identidades canónicas sin fila vinculada. En 62 de esas 113 hay alguna señal pendiente de comparación. Las 51 restantes quedan como posibles adicionales por la evidencia observada. Hay 300 filas del inventario con alguna evidencia documental de nombre. Siete tienen una propuesta documental y carecen de identidad seleccionada. No se repiten claves inglesas normalizadas en las 523 filas. Diecinueve filas encuentran más de un identificador canónico durante la búsqueda y diez quedan ambiguas por evidencia bilingüe.

**Clases y subclases.** Están las 13 clases y se vinculan 73 subclases de inventario entre las 84 del catálogo, con el detalle de estado por fila. Dos de las 118 entradas del inventario indican permiso del máster. Otras 13 opciones de ese libro se conservan aparte. Caballero Rúnico se vincula a su ficha de Guerrero y conserva la procedencia de Tasha. Cuando coincide un título de subclase con un rasgo o sección, el informe registra el posible cambio de clasificación para revisión.

**Razas.** Las 154 filas corresponden a **117 rótulos ingleses y 52 familias**. Hay 33 revisiones de 2022 y tres versiones históricas. Las 15 opciones de ascendencia dracónica se conservan aparte. Las filas que atribuyen «Cambiante» a *Changeling* presentan evidencia bilingüe incompatible y requieren cotejo. Studio conserva *Shifter* → Cambiante y *Changeling* → Replicante. Las publicaciones de una misma familia mantienen su clave de inventario independiente.

El núcleo completo exige una descripción documentada que supere el mero extracto, etiquetas ES y EN, una edición observada y los campos esenciales disponibles de la categoría. En conjuros incluye componentes y acceso, además de materiales cuando constan como requeridos. En clases exige veinte niveles con competencia y rasgos observados. Subclases y familias raciales tienen criterios propios de progresión, descripción de capacidades, acceso, movimiento o rasgos. Los informes separan estas señales de la validación reglamentaria y la automatización. Un valor desconocido o una condición de uso sin cotejo siguen pendientes.

## Auditoría de fuentes

El catálogo registra **38 fuentes**, de las que **16 tienen versiones importadas**. Los **214 archivos** registrados estaban disponibles y coincidían con su SHA-256. El informe local conserva URL, versión, fechas, autoridad, idioma, licencias, inventario por categoría, cobertura canónica, campos proyectados y 501 señales de diferencias entre observaciones estructuradas o documentales de una misma familia de perfil. Una diferencia requiere revisar su significado y procedencia. La exclusividad indica identidades con una sola fuente activa observada.

| Fuente | Evidencia medida y licencia | Decisión propuesta y coste |
|---|---|---|
| SRD oficial 5.1 ES y EN | Ambos PDF oficiales CC BY 4.0 coinciden con las huellas registradas. Están incorporados de forma parcial. EN tiene 729 versiones activas y enlaza 295 conjuros. ES tiene 466 y enlaza 270, sin clases ES incorporadas desde este origen. | Conservar atribución, licencia y registro de modificaciones. Priorizar el cotejo bilingüe del material ya observado. Coste bajo para las correspondencias existentes y medio para resolver páginas y campos faltantes. [SRD 5.1 ES](https://media.wizards.com/2023/downloads/dnd/SRD_CC_v5.1_ES.pdf#page=1) · [SRD 5.1 EN](https://media.dndbeyond.com/compendium-images/srd/5.1/SRD_CC_v5.1.pdf#page=1) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| 5e Bits y archivo histórico | Monorepo a2a71c4 y archivo a6212be. 319 conjuros en cada instantánea, con 307 coincidencias de título por conjunto. El distribuidor separa software MIT y datos subyacentes OGL 1.0a. | El monorepo 2014 ya aporta la estructura base. Usar ambos para contraste por clave estable y evitar una importación redundante del archivo. Coste bajo. [Repositorio archivado y licencia de datos](https://github.com/5e-bits/5e-database/blob/main/README.md) · [API versionada](https://github.com/5e-bits/5e-srd-api/blob/main/apps/api/README.md) |
| Open5e | Instantánea de API v2 srd-2014 y copia del repositorio 50dbe59. Cada fuente enlaza 319 conjuros canónicos. Los datos del SRD 5.1 se auditan bajo CC BY 4.0. El repositorio de la API tiene su propia licencia CC BY-NC 4.0. | Primera prioridad para observaciones concretas de objetivos, área, materiales, acceso y variantes de lanzamiento. Filtrar por documento y reglamento antes de normalizar. Coste medio. [Filtros de la API](https://open5e.com/api-docs) · [Licencia de la API](https://github.com/open5e/open5e-api/blob/staging/LICENSE.md) |
| Foundry VTT D&D 5e | Muestra histórica release-3.3.1 / b6ca06a. Hay cuatro versiones activas y 15 archivos comprobados. El código usa MIT. El SRD 5.1 usa CC BY 4.0. Los recursos gráficos tienen condiciones propias. | Referencia para esquemas declarativos de avances, recursos, requisitos y elecciones. Verificar licencia y colección antes de cualquier mapeo. La muestra actual no mide el paquete completo. Coste medio o alto según el tipo de avance. [Versión 3.3.1](https://github.com/foundryvtt/dnd5e/releases/tag/release-3.3.1) · [Licencias de Foundry D&D](https://github.com/foundryvtt/dnd5e) |
| Magical20 | Instantánea 7443c97. 316 filas de conjuros y 312 etiquetas normalizadas. Cuatro grupos colisionan. Tres alcanzan entradas del Excel y quedaron fuera de los cruces inequívocos de la fuente. Software MIT y material OGL 1.0a según el repositorio. | Usar coincidencias de clave como propuestas lingüísticas comunitarias y contrastarlas con el SRD ES y el manual aplicable. Coste bajo para medir y medio para revisar traducciones. [Magical20](https://github.com/Magical20-ai/5e-database-spanish) |
| D&D 5e Classes | El repositorio declara 13 clases y 120 subclases de 2014, frente a las 118 filas estándar del libro. Muestra JSON de clases, subclases, progresión, espacios y elecciones. Falta acreditar derechos de reutilización y contrastar el alcance de sus filas. | Evaluar el esquema por consulta. Mantener el código y los datos fuera de la propuesta de incorporación mientras falte licencia acreditada. Ganancia cuantitativa desconocida. [Repositorio](https://github.com/ahhh/dnd_5e_classes) · [Licencias en GitHub](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository) |
| 5etools 2014 y D&D Beyond | Referencias de consulta registradas. 5etools declara un uso como consulta de productos poseídos. D&D Beyond reúne publicaciones comerciales y recursos abiertos cuyos términos se consultan por separado. | Consulta de bibliografía y terminología cuando proceda. Una incorporación exige permisos específicos de cada conjunto. [5etools 2014](https://2014.5e.tools/index.html) · [Condiciones de D&D Beyond](https://www.dndbeyond.com/en/terms-conditions) |
| 5thSRD y otros reglamentos abiertos | 5thSRD aporta 289 versiones activas en las categorías que ya cubre. A5E y SRD 5.2 constituyen reglamentos distintos para este encargo. | Reutilizar 5thSRD para contraste de reglas, estados, equipamiento y tablas de 5.1. Conservar otras variantes de sistema fuera de los resultados de 2014. [Licencia de 5thSRD](https://5thsrd.org/license/) · [Separación de versiones oficiales](https://www.dndbeyond.com/srd) |

Los seis ejemplares comerciales locales, Sage Advice y las erratas permanecen disponibles para contraste y trazabilidad. Los importadores actuales separan adquisición de archivos, normalización, propuestas y escritura. La comparación C1 abre el compendio en solo lectura y guarda sus resultados fuera de Git.

## Qué puede aportar C2

- **320** filas de conjuros tienen un título inequívoco en al menos una instantánea estructurada local de las evaluadas. **308** tienen datos candidatos adicionales según los campos consumidos por el perfil actual. En **298** de ellas existe una identidad seleccionada. Las otras **10** requieren resolver primero la correspondencia. La estimación incluye datos crudos de alcance, área, objetivos, acceso o efectos que aún requieren normalización y validación.
- **Cero** de las **92** ausencias de conjuros tiene un título inequívoco en las instantáneas estructuradas evaluadas. La recuperación de suplementos necesita nuevas fuentes acreditadas o evidencia documental. **73** de esas ausencias indican un manual principal que falta en la colección local. Conviene verificar reediciones autorizadas por publicación antes de pedir más material.
- El paquete local Open5e contiene **1.004** filas de opciones de lanzamiento vinculadas por identificador a sus 319 conjuros. **975** filas de opciones corresponden a los títulos del inventario encontrados en ese paquete. Son observaciones candidatas y pueden incluir distintos motivos, escalados y alternativas. Las filas conservan su propio origen y el recuento de conjuros permanece separado.
- Las fuentes abiertas estructuradas aportan evidencia base de **12 clases** y **12 subclases** reflejadas por 5e Bits u Open5e. La comparación de perfiles no acreditó campos esenciales nuevos de esos paquetes para clases, subclases y razas una vez aplicado el mapeo existente. Antes de estimar más recuperación hay que auditar los modelos de progresión, elección y variantes. Las 32 ausencias de subclase y las 78 raciales carecen de una alternativa estructurada lista para incorporar en esta evaluación.

## Uso y reanudación

Ejecuta estos comandos desde la raíz del proyecto.

```powershell
$env:PYTHONPATH = '06_Aplicacion'
& .\.venv\Scripts\python.exe -X utf8 -m CompendiumStudio.coverage_c1
& .\.venv\Scripts\python.exe -X utf8 -m CompendiumStudio.source_audit_c1
& .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s 07_Pruebas
& .\.venv\Scripts\python.exe -X utf8 07_Pruebas/studio_browser_01c3b2a_c1.py
```

Los resultados privados están en `05_Datos/Informes/Privados/01c3b2a/c1/`. Empieza por `COBERTURA_C1.html` y descarga `COBERTURA_POR_FILA.csv` si necesitas analizar la comparación en una hoja. El JSON conserva candidatos, manuales, filiación, coordenadas y señales de completitud. Los respaldos se encuentran en `05_Datos/Backups/01c3b2a-c1/`. Otro libro puede declarar su hoja y mapeo de columnas en el esquema de inventarios o usar un archivo de mapeo mediante `--mapping`. El almacén conserva cada combinación de bytes y mapeo con su fecha inicial.

| Requisito | Estado y evidencia |
|---|---|
| C1. Inspección, recuento y trazabilidad | Comparación de las 836 filas mapeadas. Hojas auxiliares, encabezados, fórmulas, huellas y campos originales en instantáneas privadas. |
| C1. Ausencias, parciales, ambigüedades y duplicidades | Informes por fila y estado. Posibles duplicados de catálogo y cruces de clasificación conservados para cotejo. |
| C1. Auditoría y propuesta de recuperación | Fuentes activas frente a meramente registradas, evidencia de licencia y solapamientos, oportunidades de importación selectiva. |
| C1. Conservación | Integridad, claves externas, respaldos, pruebas de regresión y navegador offline con evidencia archivada. |
| C2. Importación estructurada | Pendiente de aprobación. Fijar paquetes y atribuciones, seleccionar registros de campo y validarlos en preparación aislada. |
| C3. Reconciliación | Después de C2. Resolver alias y filiaciones por edición, contrastar y aplicar modelos declarativos sin alterar correcciones personales. |
| C4. Extracción selectiva | Después de C3. Cotejar solo filas y campos pendientes en páginas y ejemplares autorizados, reaprovechando las revisiones y caché. |
| C5. Validación final | Después de C4. Recalcular coberturas editorial, bilingüe y mecánica, y revisar excepciones antes de la aceptación. |

C1 queda para aprobación. [Registro persistente de reanudación](PROGRESO_01C3B2A_C.md)
