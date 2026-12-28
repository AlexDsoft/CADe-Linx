# CADe-Linx: simulación libre y único aviso de cortocircuito

## Criterio funcional aprobado

CADe-Linx **simula el circuito que construye el alumno**. No lo
compara con una solución, no corrige errores de maniobra, no sugiere
cambios de cableado y no evalúa si el diseño está bien o mal.

El **único aviso de circuito** permitido en la interfaz es un
**cortocircuito**. Toda otra condición se representa exclusivamente
mediante el funcionamiento de los componentes simulados:

- Bobina sin alimentación o con tensión incompatible: funciona o
  permanece desenergizada de acuerdo con su modelo, **sin aviso**.
- Motor sin una fase: el modelo refleja su estado, **sin aviso**.
- Contacto mal cableado, autoenclavamiento ausente o incorrecto,
  derivaciones y cables abiertos: se simula el comportamiento
  correspondiente, **sin aviso**.
- Uniones N-PE: no se interpretan automáticamente como cortocircuito
  en este modelo, **sin aviso**.

La falta de avisos NO certifica que un circuito sea correcto o seguro.

## Cortocircuitos reconocidos

El analizador `engine/diagnostics.py` identifica únicamente
continuidades directas entre potenciales de fuente incompatibles:

| Código interno | Mensaje al alumno |
| --- | --- |
| `CORTOCIRCUITO_ENTRE_FASES` | Cortocircuito entre fases |
| `CORTOCIRCUITO_FASE_NEUTRO` | Cortocircuito entre fase y neutro |
| `CONTACTO_FASE_TIERRA` | Cortocircuito fase-tierra (PE) |

Solo cuenta los caminos por cables y **contactos cerrados**.
Un cruce geométrico sin unión eléctrica no se considera conectado.
Abrir un contacto puede eliminar el cortocircuito; cerrarlo puede
provocarlo.

En caso de detección, se pausa la simulación (sin simular un
disparo físico de magnetotérmico), aparece **Cortocircuitos**,
se resalta el camino detectado y el alumno puede pulsar sobre la
entrada para localizarla. El botón **Detener** devuelve al modo
edición. No se envían mensajes explicativos sobre otras maniobras.

## Integridad del editor

Mientras se simula, no se puede arrastrar símbolos ni modificar
sus propiedades. Al detener se recuperan las posiciones originales
de los símbolos, extremos de cables, zoom y encuadre, sin alterar
el archivo del alumno, sus conexiones o el historial Deshacer.
En modo edición, los cables conectados siguen los bornes de un
componente cuando se mueve.

Un archivo que ya contenga extremos abiertos o componentes sin cablear
no se reconecta ni se modifica automáticamente.

## Límites del modelo

- No se calculan impedancias, intensidades de falta, energía disipada,
  calentamiento, par, deslizamiento ni curvas de disparo físicas.
- Las fuentes actuales representan tensiones nominales didácticas
  de 230 V fase-neutro y 400 V entre fases; la tensión nominal de
  bobinas y temporizadores puede influir en su respuesta.
- El análisis de cortocircuitos utiliza potenciales etiquetados L1,
  L2, L3, N y PE y no sustituye un cálculo de instalación eléctrica.
- No se detectan ni se notifican por interfaz todos los tipos de fallo;
  los casos no modelados no deben considerarse seguros por ello.

## Pruebas automáticas internas

Los archivos de pruebas pueden contener esquemas correctos,
incompletos, mal cableados y con errores intencionados para verificar
los estados eléctricos simulados. **Esas comprobaciones no forman
parte de los mensajes visibles para el alumno.**

Especialmente:

- `tests/test_diagnostics.py` exige que solo aparezcan los tres
  códigos de cortocircuito y que el resto de situaciones no avise.
- `tests/test_diagnostics_ui.py` comprueba la pausa, el resaltado,
  la ausencia de avisos distintos al corto y la vuelta a edición.
- `tests/test_coil_voltage_diagnostics.py` verifica que la tensión
  nominal afecta a la simulación sin generar avisos didácticos.
- `tests/test_simulation_layout_integrity.py` protege la geometría
  del esquema al simular y detener.

## Comprobar la rama experimental en Linux Mint

Cerrar primero CADe-Linx y guardar trabajos propios.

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

Con el simulador, una conexión directa L-N debe producir el aviso
de cortocircuito; un motor con una fase desconectada, una bobina
desenergizada o un cable con extremo libre **no** deben mostrar
ningún mensaje. Las pruebas son exclusivamente virtuales: no
reproducir cortocircuitos en instalaciones reales.

Esta rama no sustituye `main` ni se fusionará sin aprobación.
