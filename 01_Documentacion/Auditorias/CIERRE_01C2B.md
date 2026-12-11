# Cierre documental de 01C.2B

## Dictamen

Se recuperó *Látigo mental de Tasha* sin ajustar su referencia congelada. El control `01C2B-REG-I29` pasa. `SEM-002` y `B-CMP-003` conservan un fallo crítico por el mismo caso editorial del Inquisidor drow. El perfil sigue bloqueado y la fase queda bloqueada.

La copia `antes-cierre-01c2b.sqlite` tiene SHA-256 `12ec8b60a25911e2646588ec138c748588f91bb5e96247a03fd9cf52cc3df0d8`. La revisión de cierre se añade a la revisión anterior `e264850a3d35d63086d499fa572db3dc04c9d64734829be64ce25cb23e2ff5da`. Se verifican el esquema 006, el historial inmutable y las filas activas contra la copia previa.

## Cotejos

- **Inquisidor drow, MPMM 104 física / 103 impresa.** El recorte, la lectura nativa y el OCR local confirman Fuerza 11 (+1). La discrepancia proviene del ejemplar español. Por separado, el Desafío 14 y los 11.500 PX se leen en la página, aunque la capa de texto representó el rótulo como `DesafTo`. El extractor recuperó el desafío con su evidencia y el índice oficial confirma el 14. [Índice de D&D Beyond](https://www.dndbeyond.com/monsters?ampfilter-resistance=14&filter-type=0&page=47)
- **Corrección editorial.** El 18 de mayo de 2022 Doug Davison anunció Fuerza 12 para la página 102 de la adaptación inglesa de MPMM y atribuyó la errata a Wizards of the Coast. Es evidencia de una corrección editorial del perfil correspondiente en inglés. Al 11 de diciembre de 2026 sigue sin verificarse un aviso del editor para la edición española cotejada. La ficha de D&D Beyond requiere acceso al libro. [Comunicado de Fantasy Grounds](https://www.fantasygrounds.com/forums/printthread.php?page=5&pp=40&t=72042) · [Crédito de la adaptación](https://www.fantasygrounds.com/store/product.php?id=WOTC5EMPMOTM) · [Ficha de D&D Beyond](https://www.dndbeyond.com/monsters/2560786-drow-inquisitor)
- **Resolución reglamentaria.** Las reglas de 2014 asignan +0 a Fuerza 11 y +1 a Fuerza 12. Ese cálculo demuestra la incoherencia interna del dato impreso. El cierre conserva 11 (+1) y el estado `blocked`. El propietario puede decidir si acepta la corrección inglesa como base de una resolución separada, con referencia y alcance de edición, o exige confirmación editorial para el ejemplar español. [Reglas básicas de 2014](https://www.dndbeyond.com/sources/dnd/basic-rules-2014/using-ability-scores)
- **Látigo mental de Tasha, TCE 116 física.** Se admitió el espacio tipográfico adicional entre escuela y lanzamiento únicamente cuando la línea de alcance está alineada después del rótulo. El perfil conserva cabecera, cuerpo y sección de niveles superiores dentro de la misma página. El inventario físico 114–118 contiene seis conjuros. La nueva cobertura incorpora también Mortaja espiritual, Sueño del velo azul y el Espíritu muerto viviente como componente asociado.
- **Tablas de PHB.** Tipo de actuación ocupa dos segmentos de Animador en la página 130, con tiradas 1–5 y 6–10. Especialidad ocupa dos segmentos de Criminal en la página 133, con tiradas 1–4 y 5–8. Cada segmento tiene sus propios anclajes y celdas. La consulta de etapas identifica la fase según la revisión de origen.

## Hallazgos altos y aptitud

| Perfil | Resultado y tratamiento |
|---|---|
| Dragón rojo joven y Ghast | Los recortes de MM 102 y 190 muestran las seis características. La segmentación sigue dejando incompleta la cuadrícula en staging, por lo que ambos perfiles quedan excluidos. |
| Ariete | El rótulo impreso es de objeto. La separación de glifos del subtipo dejaba el bloque en criatura y generaba falsos faltantes de estadísticas de criatura. Se conserva como equipo con estadísticas y acciones pendientes de contraste. |
| Inquisidor drow | Recuperado el Desafío 14. El par impreso incompatible mantiene el bloqueo. |
| Gigante de piedra caminante de sueños | Recuperado el Desafío 10. Se conserva el operando nativo `1 O` y la evidencia que delimita el campo. |
| Aboleth | El recorte de MM 14 delimita Detectar antes de Coletazo. La acción permanece pendiente mientras la extracción completa y su localizador no superen el control. |
| Charlatán | Las competencias se leen al inicio de la columna derecha de PHB 132. La ficha estructurada sigue incompleta por ese salto de columna. |

El informe completo separa los fallos de extracción, las continuaciones, las fórmulas ambiguas y las dependencias de componentes. Los perfiles con evidencia parcial pueden conservarse en staging. La puerta de calidad exige confirmación expresa de identidad, preparación documental, campos obligatorios contrastados y dependencias acreditadas. Cada campo con una incidencia alta o crítica conserva el motivo de exclusión.

### Distribución de los 653 candidatos

| Diagnóstico principal | Candidatos |
|---|---:|
| Cotejo documental, identidad o dependencias todavía pendientes en perfiles con requisitos presentes | 499 |
| Perfiles incompletos o categorías sin criterios de completitud, sin hallazgo grave ni defecto ya comprobado | 62 |
| Hallazgos graves con causa pendiente de cotejo | 57 |
| Incertidumbre señalada en campos, sin incidencia grave | 30 |
| Defectos de extracción confirmados en el ejemplar | 4 |
| Contradicción editorial confirmada | 1 |

Cada perfil cuenta una vez en ese diagnóstico. Los motivos de exclusión son acumulables. Los 653 carecen de confirmación de preparación e identidad, 579 tienen campos obligatorios sin verificar, 510 tienen dependencias pendientes, 87 carecen de campos o de criterios completos y 62 tienen al menos un hallazgo alto o crítico. Una alerta automática por sí sola no acredita un defecto. `DISTRIBUCION_01C2B_FINAL.json` contiene marginales por manual, marginales por categoría y el cruce de ambos con cada motivo.

### Ruta a la aptitud

1. Identificar la revisión, el candidato, su edición, los campos requeridos y los componentes. Contrastar el valor de cada campo contra su ejemplar, página y localizadores.
2. Corregir errores y resolver las ambigüedades con evidencia en una revisión posterior de staging. Los perfiles parciales, bloqueados o con incidencias altas o críticas abiertas siguen excluidos.
3. Confirmar la identidad con un registro canónico activo y de categoría compatible. Acreditar la versión de origen cuando corresponda y revisar junto al perfil cualquier propietario documental que deba quedar apto. Una sección, categoría o entidad nueva sin cobertura en el modelo de cotejo sigue pendiente de reconciliación.
4. Registrar el cotejo, la persona revisora y sus referencias en un archivo local. Ejecutar el auditor completo con `--adjudications` y comprobar el dictamen individual. Esta operación solo evalúa. El archivo, los valores y el catálogo permanecen locales. [Formato del cotejo y comando](../../05_Datos/Auditoria/README.md)

La prueba de integración verifica en SQLite de solo lectura que un perfil y su componente pasan tras acreditar la identidad, los campos y las dependencias. También comprueba los bloqueos ante un origen pendiente, un valor obsoleto o una revisión diferente. La auditoría real mantiene 0 aptos con la evidencia de cierre disponible. La incorporación requiere aprobación independiente.

DOC-002 verifica las 61 anotaciones visuales de los mismos ejemplares y páginas trazadas en la revisión anterior. `illustration_or_scan_pending` es la señal de la capa automática. La clasificación visual es una anotación adicional y ambas capas se conservan visibles.

## Repetición

```powershell
& .venv/Scripts/python.exe -X utf8 05_Datos/Importadores/noctari.py pdf-correct --closure
& .venv/Scripts/python.exe -X utf8 05_Datos/Auditoria/audit.py --phase 01C2B --mode full --run-tests
```

El primer comando prepara y publica de forma idempotente la revisión documental. Para verificar la revisión ya publicada basta con el segundo. Este genera `AUDIT_REVIEW_01C2B_FINAL.md`, el JSON, el panel HTML, la comparativa con la revisión de 649 candidatos, la matriz de incidencias y el recorte exacto de Fuerza. La [propuesta para 01C.3](PROPUESTA_01C3.md) queda para aprobación del propietario.
