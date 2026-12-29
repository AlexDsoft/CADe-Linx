# Revisión final del editor: guardar, abrir y exportar

## Objetivo

Proteger los esquemas creados por los alumnos al guardar y abrir
archivos `.cade`, y comprobar que las exportaciones a PDF e imágenes
no modifican la hoja. Esta revisión no añade diagnósticos eléctricos ni
modifica las maniobras ya validadas.

## Archivos .cade

- El guardado crea primero un fichero temporal en la carpeta de
  destino. Solo al terminar la escritura lo sustituye por el
  `.cade` definitivo, evitando truncar la versión anterior si
  falla la escritura o la sustitución.
- La apertura verifica la estructura del archivo y valida su
  restauración en una escena temporal **antes de sustituir la hoja**.
- Si un archivo contiene datos JSON inválidos, un componente no
  reconocido, un cable con coordenadas inválidas o metadatos de
  enclavamiento incorrectos, se rechaza sin borrar el esquema.
- Si ya hay un esquema abierto, una apertura fallida no deja una
  pestaña adicional sin contenido. Si la hoja estaba vacía, sigue
  vacía, sin marcarla como archivo abierto.
- Los componentes desconocidos no se descartan silenciosamente.
  CADe-Linx informa de que no puede abrir el archivo para evitar
  pérdida de datos al volver a guardarlo.

## Edición

- Copiar y pegar bobinas y temporizadores conserva su tensión
  nominal configurada.
- Cerrar la última pestaña y recuperar la hoja en blanco limpia
  también los metadatos de enclavamiento y el nombre del sistema.
- Operaciones de archivo sobre una simulación activa o pausada
  detienen primero la simulación.
- El historial Deshacer/Rehacer y la numeración de cables se
  comprueban con pruebas de regresión.

## Exportación

- Si el usuario elige un formato y no escribe extensión, se añade
  la correcta: `.pdf`, `.png` o `.jpg`.
- Si escribió explícitamente una extensión compatible, se respeta.
- Se comprueba que Qt pueda iniciar y finalizar la creación del PDF.
- Los errores de escritura se indican como tales; no se informa de
  un éxito solo porque exista un archivo vacío.
- La selección del alumno se recupera después de exportar.
- La exportación no debe alterar componentes, cables, posiciones,
  numeraciones ni cajetín.

## Pruebas automáticas

`tests/test_editor_io_regression.py` verifica:

1. Guardar y abrir conservando metadatos, tensiones, textos, cables,
   numeración y formato de la hoja.
2. Errores de JSON, componentes no reconocidos, cables dañados y
   metadatos inválidos sin pérdida de la hoja original.
3. Guardado atómico cuando falla la sustitución del fichero.
4. Apertura en pestaña nueva y ausencia de pestañas extra en errores.
5. Copiar y pegar bobinas de tensión configurable.
6. Cierre de la última pestaña y limpieza de metadatos internos.
7. Exportación real a PDF, PNG y JPG, comprobando sus firmas binarias.
8. Fallo de exportación sin pérdida de selección ni modificaciones.
9. Funcionamiento básico de Deshacer y Rehacer.

## Comprobación manual en Linux Mint

Cerrar CADe-Linx y guardar los esquemas que estén abiertos. En la
copia experimental:

```bash
cd ~/Descargas/CADe-Linx-experimental
git status --short
```

Si no hay cambios locales que conservar:

```bash
git pull --ff-only origin develop/simulator-refactor
source .venv/bin/activate
QT_QPA_PLATFORM=offscreen python -m pytest -q
python main.py
```

Protocolo breve: abrir un esquema propio, realizar **Guardar como**
con otro nombre, cerrarlo y reabrirlo; comparar símbolos, cables,
números y cajetín. Exportar después el mismo plano como PDF, PNG y
JPG, comprobar visualmente que se abre correctamente y que las
etiquetas siguen legibles. El archivo `.cade` original debe
mantenerse intacto durante esta prueba.

Los paquetes para Linux, Windows y macOS se revisarán en una fase
posterior. No se toca ni fusiona la rama `main` sin autorización.
