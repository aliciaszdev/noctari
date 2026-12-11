# Noctari

Compendio local y bilingüe para dirigir partidas con D&D quinta edición de 2014. El repositorio oficial es [aliciaszdev/noctari](https://github.com/aliciaszdev/noctari). El catálogo reconciliado permanece en **0.3.0**. La fase 01C.2A añade revisiones PDF conservadas por separado con esquema **006** y extractores **1.1**.

La base se abre en DBeaver como SQLite en `05_Datos/Compendio/noctari_compendium.sqlite`. Las fichas conservan versiones, idioma, procedencia y estado de revisión. La aplicación futura podrá seleccionar fuentes por campaña.

## Windows

Desde la raíz, con Python 3.11 y PowerShell:

```powershell
py -3.11 -m venv .venv
$python = ".venv/Scripts/python.exe"
& $python -m pip install -r requirements.txt
$noctari = "05_Datos/Importadores/noctari.py"
& $python -X utf8 $noctari download --open5e
& $python -X utf8 $noctari extract
& $python -X utf8 $noctari rebuild
& $python -X utf8 $noctari search "Paso brumoso" --lang es
& $python -X utf8 $noctari validate
& $python -X utf8 -m unittest discover -s 07_Pruebas -v
```

La adquisición requiere red. Con los originales en el almacén, la extracción, compilación, validación y consulta funcionan offline. Coloca los manuales autorizados en `04_Recursos/01_Manuales` para incorporar la capa documental local. La base, los originales y los informes derivados se generan localmente.

- [Operaciones de datos](05_Datos/README.md)
- [Noctari Auditor y comando de auditoría](05_Datos/Auditoria/README.md)
- [Arquitectura](01_Documentacion/Arquitectura/COMPENDIUM.md)
- [Identidades y traducciones](01_Documentacion/Arquitectura/IDENTIDADES.md)
- [Extracción y revisión PDF](01_Documentacion/Arquitectura/EXTRACCION_PDF.md)
- [Auditoría 01C.2](01_Documentacion/Auditorias/FASE_01C2_EXTRACTORES.md)
- [Validación 01C.2A](01_Documentacion/Auditorias/FASE_01C2A_VALIDACION.md)
- [Resolución documental 01C.2B](01_Documentacion/Auditorias/FASE_01C2B_RESOLUCION.md)
- [Cierre de 01C.2B](01_Documentacion/Auditorias/CIERRE_01C2B.md)
- [Extracción masiva y reanudación de 01C.3A](01_Documentacion/Auditorias/FASE_01C3A_STAGING.md)
- [Compendium Studio · instalación, manejo y auditoría](01_Documentacion/Auditorias/FASE_01C3B1_STUDIO.md)
- [Auditoría de solo lectura y cotejo de candidatos](05_Datos/Auditoria/README.md#cotejos-humanos-de-la-puerta-de-calidad)
- [Auditoría 01C.1](01_Documentacion/Auditorias/FASE_01C1_IDENTIDADES.md)
- [Ampliación 01B](01_Documentacion/Auditorias/FASE_01B_AMPLIACION.md)
- [Resultados de 0.1.0](01_Documentacion/Auditorias/FASE_01_RESULTADOS.md)
- [Estado y reanudación](01_Documentacion/ESTADO.md)
- [Atribuciones y licencias](09_Licencias/ATRIBUCIONES.md)
