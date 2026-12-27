# Arranque estrella-triángulo temporizado — ejemplo docente

**Rama experimental** `develop/simulator-refactor` de CADe-Linx.
No modifica ni fusiona la rama `main`.

## Esquema

Archivo: `examples/arranque_estrella_triangulo_temporizado.cade`.

- **Fuerza a la izquierda:** X3 (L1/L2/L3) → QF1 tripolar →
  KM1 principal → F1 relé térmico → U1/V1/W1 del motor de 6 bornes.
  KMY conecta W2/U2/V2 a un punto común (estrella).
  KMD conecta W2/U2/V2 respectivamente con L1/L2/L3 (triángulo)
  aguas abajo de KM1 y de F1.
- **Mando a la derecha:** X1 (L/N) → QF2 monopolar →
  F1 (contacto térmico NC 95-96) → S0 (paro NC 11-12) →
  S1 (marcha NO 13-14) en paralelo con KM1 NO de autoenclavamiento.
  Las bobinas KM1 y KT1 TON quedan alimentadas desde ese punto.
  La rama de KMY incluye KT1 NC temporizado 55-56 y KMD NC 21-22.
  La rama de KMD incluye KT1 NO temporizado 67-68 y KMY NC 21-22.
- **Temporizador KT1:** 3,0 segundos. El valor se puede cambiar
  en las propiedades del componente.
- **Elementos:** 21 componentes y 85 segmentos ortogonales.

Los cables se dibujan horizontales y verticales. Los cruces sin punto
no se conectan; las derivaciones llevan punto. El motor de seis bornes
muestra **Y** (estrella), **Δ** (triángulo) o **PARADO** durante
la simulación, según su estado eléctrico simulado.

## Prueba manual en Linux Mint

Desde una copia independiente de la rama:

```bash
cd ~/Descargas/CADe-Linx-experimental
git status --short
git pull --ff-only origin develop/simulator-refactor
source .venv/bin/activate
QT_QPA_PLATFORM=offscreen python -m pytest -q
python main.py examples/arranque_estrella_triangulo_temporizado.cade
```

Si `git status --short` muestra cambios propios, conservarlos:
no forzar `git pull` ni sobreescribirlos.

## Maniobras de comprobación

1. Pulsar **Simular**. QF1/QF2 comienzan abiertos; M1 queda parado.
2. Cerrar **QF1** y **QF2** haciendo clic sobre sus símbolos.
3. Pulsar **S1** y soltarlo. KM1 y KMY se activan; M1 indica **Y**.
4. Mantener la simulación activa. Al vencer KT1 (3 s),
   KMY se desactiva; hay un breve intervalo con KMY y KMD abiertos,
   después KMD se energiza. M1 indica **Δ**.
5. Durante toda la maniobra, **KMY y KMD no deben estar activos juntos**.
6. Pulsar **S0**: las tres bobinas de contactores se desactivan;
   M1 muestra PARADO; el temporizador vuelve a su valor inicial.
7. Repetir y disparar **F1**: debe abrirse el contacto 95-96,
   parar el motor y no rearrancar solo después de rearmar.
8. Con M1 funcionando, abrir **QF1**: el motor pierde alimentación,
   aunque puede mantenerse activo el mando.
9. Abrir **QF2**: se desenergizan contactores y temporizador.
   Al cerrar QF2 de nuevo no se produce marcha espontánea.

## Pruebas automáticas

`tests/test_star_delta_legacy.py` comprueba la secuencia completa
en la escena Qt original, protecciones, enlace térmico, seguridad
de enclavamientos y dibujo vectorial del estado del motor.

`tests/test_star_delta_digital.py` comprueba lo mismo con el
motor desacoplado de Qt, incluida la detección de cortocircuito
al forzar KM1+KMY+KMD, un estado inválido del motor y el rechazo
de contactos TON sin su temporizador.

`tests/test_star_delta_compare.py` reproduce la misma hoja `.cade`
en ambos motores y compara los **estados estables**. No requiere
que la transición tenga el mismo número exacto de iteraciones internas.

La netlist incluye `metadata.break_before_make: [["KMY", "KMD"]]`:
esto declara explícitamente la transición de seguridad en el motor
digital. No se debe interpretar como un enclavamiento mecánico
real ni como tiempo mínimo de apertura físico garantizado.

## Alcance y límites

Este es un simulador didáctico de maniobras cableadas. Ni el motor
heredado ni el nuevo calculan intensidades, protecciones por curva,
par, velocidad, deslizamiento, energías transitorias, corriente de
arranque ni la idoneidad eléctrica real de un motor de 400/690 V.
Un esquema de potencia físico debe verificarse y protegerse
conforme al equipo y las normas aplicables.
