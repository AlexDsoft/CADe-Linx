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

El adaptador admite **mando monofásico, fuerza trifásica y arranque estrella-triángulo temporizado**:

- fuentes `PowerSupply1P`, `PowerSupply3P` y `PowerSupply3PN`
  (230 V fase-neutro y 400 V entre fases);
- magnetotérmicos `Breaker1P` y `Breaker3P` (contactos manuales
  abiertos por defecto; no calculan corriente de defecto);
- pulsadores e interruptores simples NA/NC y auxiliares KM NA/NC;
- bobina `ContactorCoil`, piloto `PilotLamp` y fusible `Fuse1P`;
- contactores `Contactor3P` y motor `Motor3P` de tres bornes U1/V1/W1;
  dos contactores pueden cablearse para invertir L1/L3, con enclavamientos
  eléctricos cruzados mediante contactos `AuxContactNC`;
- `Motor3P_YD` de seis bornes (U1, V1, W1, W2, U2, V2),
  `TimerCoilTON`, `TimerContactTON_NC` y `TimerContactTON_NO`.
  El núcleo distingue **ESTRELLA**, **TRIANGULO** y **PARADO**,
  y actualiza el temporizador una vez por cada avance de tiempo.
- relé `ThermalRelay3P`, más contactos `AuxThermalNC` (95-96)
  y `AuxThermalNO` (97-98). El disparo térmico es una **entrada
  manual** (`F1=1`), no un cálculo de corriente.

Los tres polos de potencia del térmico siguen conductores según el
comportamiento del simulador original: la apertura del contacto 95-96
desenergiza KM1 y abre sus contactos de potencia. Se rechazan
auxiliares sin relé térmico asociado.

La netlist calcula el **sentido de giro teórico** (DIRECTA / INVERSA)
a partir del orden de fases en U1/V1/W1, con las permutaciones cíclicas
consideradas equivalentes. En la comparación, la columna
`sentido_nuevo` procede solo del núcleo nuevo: el motor heredado
comprueba si el motor está alimentado, pero no calcula el sentido.

Ejemplo incluido en esta rama:
`examples/inversion_giro_kmf_kmr.cade` (**fuerza a la izquierda,
mando a la derecha**). El diseño usa conductores horizontales y
verticales y puntos de unión en las derivaciones, sin segmentos
diagonales ni cables duplicados. Los pulsadores S1/S2 ordenan ambos
sentidos y sus auxiliares NC proporcionan enclavamiento cruzado.
El circuito debe pasar por PARO antes de invertir.

### Orden docente obligatorio de protecciones

- **Fuerza:** L1/L2/L3 → magnetotérmico tripolar **QF1** →
  contactores KMF/KMR → relé térmico **F1** → motor M1.
- **Mando:** L → magnetotérmico monopolar **QF2** →
  auxiliar NC del térmico **F1 (95-96)** → pulsador NC de paro
  **S0 (11-12)** → pulsadores NA y enclavamientos → bobinas → N.

En otros esquemas docentes se admite un **guardamotor** adecuado en lugar
de la protección de fuerza, con la correspondiente coordinación de
protecciones y el esquema de mando acorde al equipo elegido.
El auxiliar de disparo térmico que se utilice en el mando se dibujará
**inmediatamente después de la protección de mando y antes del paro NC**.

**Prueba manual:** al pulsar «Simular», QF1 y QF2 están abiertos.
Cierra ambos magnetotérmicos antes de ordenar MARCHA. Abrir QF1
corta la alimentación de potencia pero el mando puede seguir activado;
abrir QF2 corta el mando y desenergiza los contactores. El contacto
F1 (95-96) abre por disparo del térmico y deja sin tensión el
circuito de mando posterior a él. El ejemplo utiliza interruptores
ideales; no calcula calibres ni selectividad de protecciones.

En la interfaz de la rama experimental, el símbolo `Motor3P` dibuja
durante la simulación una **flecha curva horaria (DIRECTA)** o
**antihoraria (INVERSA)**, según los potenciales recibidos en U1/V1/W1.
Si no hay tres fases diferentes, muestra **PARADO** sin flecha activa.
La indicación está implementada también en el motor gráfico heredado,
sin reemplazar su motor de cálculo. La flecha expresa la secuencia
eléctrica teórica, no un movimiento físico del rotor.

**Alerta sobre órdenes simultáneas:** el modelo eléctrico iterativo
puede detectar un cortocircuito antes de estabilizar los auxiliares.
En este caso borra los estados de bobinas y registra
`SHORT_CIRCUIT` o `UNSTABLE_LOOP`. Esto no sustituye un
enclavamiento mecánico físico ni modela los tiempos de apertura.

**Ejemplo estrella-triángulo:** `examples/arranque_estrella_triangulo_temporizado.cade`.
Incluye magnetotérmico QF1 tripolar, QF2 monopolar, contacto del relé térmico
F1 (95-96) **antes del pulsador S0**, KM1 principal, KMY estrella,
KMD triángulo, motor de seis bornes y KT1 TON ajustado a 3,0 s.
En `metadata.break_before_make` figuran los dos contactores KMY/KMD:
el motor digital garantiza **un ciclo completo de transición**, sin
energizarlos simultáneamente. El circuito gráfico heredado también presenta
una etapa de transición, que se comprueba por pruebas de regresión.

**No soporta aún** estrella-triángulo con rampas eléctricas realistas,
conmutación de la velocidad, efectos de impedancia de devanados,
elementos dobles o modelos de protección por corriente real.
La indicación del motor es una comprobación de continuidad y de
secuencia de fases, no de corriente, par o velocidad física. Los
componentes no soportados generan un error explícito.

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

1. Ampliar gradualmente la compatibilidad eléctrica (enclavamientos
   mecánicos, más temporizadores y protecciones con modelos de corriente).
2. Aumentar fixtures reales `.cade` y contrastar maniobras correctas y
   fallidas (incluidos cortocircuitos e interbloqueos).
3. Mantener el motor original como referencia; documentar diferencias
   esperadas cuando este no detecte errores.
4. Ejecutar regresiones CI y prueba manual en Linux.
5. Solicitar aprobación expresa antes de integrar a `main`.

**Limitación:** este motor representa continuidad y potenciales
discretos; no predice corrientes de defecto reales ni sustituye
procedimientos de seguridad eléctrica.
