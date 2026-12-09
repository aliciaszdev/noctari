# Cierre documental de 01C.2B

## Dictamen

Se recuperó *Látigo mental de Tasha* sin ajustar su referencia congelada. El control `01C2B-REG-I29` pasa. `SEM-002` y `B-CMP-003` conservan un fallo crítico por el mismo caso editorial del Inquisidor drow. El perfil sigue bloqueado y la fase queda bloqueada.

La copia `antes-cierre-01c2b.sqlite` tiene SHA-256 `12ec8b60a25911e2646588ec138c748588f91bb5e96247a03fd9cf52cc3df0d8`. La revisión de cierre se añade a la revisión anterior `e264850a3d35d63086d499fa572db3dc04c9d64734829be64ce25cb23e2ff5da`. Se verifican el esquema 006, el historial inmutable y las filas activas contra la copia previa.

## Cotejos

- **Inquisidor drow, MPMM 104 física / 103 impresa.** El recorte y el OCR local confirman Fuerza 11 (+1). La contradicción está impresa y sugiere una errata; la fuente consultada no identifica cuál de los dos valores debe corregirse. El Desafío 14 y los 11.500 PX sí se leen con claridad. La capa de texto representó el rótulo como `DesafTo`. El parser conserva el rótulo observado y el localizador. El catálogo oficial confirma el Desafío 14. [Catálogo de D&D Beyond](https://www.dndbeyond.com/monsters?ampfilter-resistance=14&filter-type=0&page=47)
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

El informe completo separa los fallos de extracción, las continuaciones, las fórmulas ambiguas y las dependencias de componentes. Los perfiles con evidencia parcial pueden conservarse en staging. La nueva puerta de calidad exige confirmación expresa de identidad, aptitud documental, campos obligatorios contrastados y dependencias acreditadas. Cada campo con una incidencia alta o crítica conserva el motivo de exclusión.

DOC-002 verifica las 61 anotaciones visuales de los mismos ejemplares y páginas trazadas en la revisión anterior. `illustration_or_scan_pending` es la señal de la capa automática. La clasificación visual es una anotación adicional y ambas capas se conservan visibles.

## Repetición

```powershell
& .venv/Scripts/python.exe -X utf8 05_Datos/Importadores/noctari.py pdf-correct --closure
& .venv/Scripts/python.exe -X utf8 05_Datos/Auditoria/audit.py --phase 01C2B --mode full --run-tests
```

El primer comando prepara y publica de forma idempotente solo la revisión documental. El segundo genera `AUDIT_REVIEW_01C2B_FINAL.md`, sus informes asociados y el recorte de la contradicción pendiente. La [propuesta para 01C.3](PROPUESTA_01C3.md) queda para aprobación del propietario.
