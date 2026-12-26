# Comparación experimental de motores (.cade)

Esta utilidad está limitada a la rama `develop/simulator-refactor`.
**No reemplaza el motor de la interfaz, no reescribe archivos .cade y no
modifica la rama estable.**

## Objetivo

Convertir la geometría guardada de una hoja `.cade` a una netlist
independiente de Qt, ejecutar el mismo circuito con el motor antiguo y
el motor nuevo y comparar sus estados por cada maniobra.

- `engine/cade_adapter.py`: JSON `.cade` → `Circuit` (sin importaciones Qt).
- `engine/digital_core.py`: solver independiente con convergencia,
  diagnósticos eléctricos y memoria de bobinas.
- `engine/legacy_compare.py`: comparación instrumental sobre una
  `QGraphicsScene` temporal, sin abrir ni modificar la ventana principal.

## Soporte actual

El adaptador admite **solo mando monofásico básico**:

- alimentación `PowerSupply1P` (L/N a 230 V);
- `PushButtonNO`, `PushButtonNC`, `SwitchNO`, `SwitchNC`;
- `AuxContactNO`, `AuxContactNC`, asociados a una bobina por etiqueta;
- `ContactorCoil` (230 V), `PilotLamp` (230 V), `Fuse1P` cerrado.

**No soporta aún** motores, red trifásica, contactores tripolares,
temporizadores, relés térmicos, elementos dobles ni dispositivos de
potencia. El adaptador debe rechazarlos explícitamente: NO los elimina
ni los simula como cables.

Las etiquetas de pulsadores deben ser únicas. La geometría se cuantiza
a 5 píxeles para concordar con el motor actual. Los puntos en un
segmento pueden formar derivación T; los cruces interiores sin punto
común siguen aislados. Ver `tests/test_cade_adapter.py`.

## Ejecutar en Linux

Desde la carpeta del repositorio experimental:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt pytest
QT_QPA_PLATFORM=offscreen pytest -q
```

Para comparar un esquema **compatible** con varias maniobras:

```bash
QT_QPA_PLATFORM=offscreen python -m engine.legacy_compare \
  /ruta/al/esquema.cade \
  --sequence 'S1=1;S1=0;S0=1;S0=0'
```

El programa muestra por paso las bobinas y pilotos energizados de ambos
motores, sus diferencias y los diagnósticos del nuevo. Devuelve código
de salida 0 cuando coinciden, 1 si existen diferencias y 2 ante un
esquema incompatible o incorrecto.

El motor heredado recibe **tres ciclos de 100 ms por maniobra** para
dejarle actualizar contactos; el nuevo resuelve hasta estado estable
dentro de una sola evaluación. Esto es una comparación de **estados
finales**, no de tiempos de respuesta.

## Antes de sustituir el motor antiguo

1. Ampliar gradualmente la compatibilidad eléctrica (potencia trifásica,
   motores, temporizadores y protecciones).
2. Aumentar fixtures reales `.cade` y contrastar maniobras correctas y
   fallidas (incluidos cortocircuitos e interbloqueos).
3. Mantener el motor original como referencia; documentar diferencias
   esperadas cuando este no detecte errores.
4. Ejecutar regresiones CI y prueba manual en Linux.
5. Solicitar aprobación expresa antes de integrar a `main`.

**Limitación:** este motor representa continuidad y potenciales
discretos; no predice corrientes de defecto reales ni sustituye
procedimientos de seguridad eléctrica.
