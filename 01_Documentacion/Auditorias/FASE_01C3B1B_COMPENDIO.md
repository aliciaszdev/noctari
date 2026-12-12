# Compendio unificado · 01C.3B.1B

## Inicio

Desde PowerShell, en la raíz de Noctari, ejecuta:

~~~powershell
& .\.venv\Scripts\python.exe -X utf8 .\06_Aplicacion\studio.py
~~~

Abre [Compendium Studio](http://127.0.0.1:8765/). Detén la sesión con **Ctrl+C**. Si ya hay una instancia en el puerto, ciérrala o usa `--port 8766`. El servidor consulta el compendio en solo lectura y guarda tu trabajo en el espacio privado habitual.

## Consulta y edición

- **Personajes → Clases** abre el perfil unificado. El bloque de progresión muestra los niveles disponibles con columnas según los recursos de la clase. Los rasgos enlazados conservan su propio contexto y nivel. En subclases, la etiqueta «Según el nivel del personaje» indica que el bonificador depende de la progresión general. «Sin registro», «Pendiente de cotejo» y «No aplica» indican estados distintos.
- **Fuentes e historial** muestra los registros de origen y expedientes PDF. Cada valor indica su procedencia y las diferencias documentadas. En **Versiones reglamentarias** puedes abrir y comparar las publicaciones disponibles.
- **Equipamiento → Armas** permite alternar entidades base y configuraciones. Busca «Alabarda +2» o abre el selector desde la ficha base. La comparación indica qué cambia y conserva el precio mágico como desconocido cuando la fuente carece de él.
- **Crear variante** guarda los campos que cambias respecto a la base. Los campos heredados se actualizan con la versión de trabajo compatible. **Previsualizar impacto** muestra qué variantes personales recibirían el cambio. El historial puede abrir versiones con la base privada que estaba fijada al guardarlas.
- **Administración avanzada → Catálogo documental** conserva las extracciones pendientes de identidad o evidencia. Las propuestas documentales que ya están enlazadas también aparecen en su ficha.

## Alcance y límites

La reconciliación utiliza las fuentes locales registradas para 2014. Las licencias y versiones del inventario describen los registros existentes. Se distinguen las referencias bibliográficas de los conjuntos de datos importados. Los informes derivados de los manuales quedan en local.

Cambiante y Replicante son fichas distintas en el ejemplar español de *Monstruos del Multiverso*. Se conservaron los títulos acreditados Cambiante/Shifter y Replicante/Changeling. Los atributos recuperados de sus respectivas páginas llevan la procedencia documental. Los datos de Eberron requieren una fuente compatible y un perfil independiente.

El núcleo medido es un conjunto de campos por categoría. La matriz registra el alcance de los efectos, los expedientes sin identidad, las progresiones que requieren cotejo, el equipamiento parcial, la traducción automática de prosa y la cobertura pendiente de dotes y trasfondos. La aprobación editorial y la incorporación activa tienen su propia autorización. [Matriz de requisitos](MATRIZ_01C3B1B.md)

## Pruebas y reanudación

~~~powershell
& .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s 07_Pruebas
& .\.venv\Scripts\python.exe -X utf8 07_Pruebas\studio_browser_01c3b1b.py
& .\.venv\Scripts\python.exe -X utf8 05_Datos\Auditoria\audit.py --phase 01C3A --mode full --run-tests --offline
~~~

Las capturas de Chrome y la copia desechable se gestionan por separado. El inventario congelado está en `05_Datos/Informes/Privados/01c3b1b/INVENTARIO_ANTES.json`. Desde `06_Aplicacion`, ejecuta `& ..\.venv\Scripts\python.exe -X utf8 -m CompendiumStudio.audit_reconciliation` para volver a resolver el conjunto local y emitir los informes. La auditoría de entrega acepta `--documentary`, `--previous`, `--browser` y `--remote-sha`. `--reuse` comprueba la firma de los datos, los adaptadores y la muestra antes de reutilizar resultados en el mismo directorio.

Las copias de seguridad permanecen en `05_Datos/Backups/01c3b1b/`. [Registro de reanudación](PROGRESO_01C3B1B.md)
