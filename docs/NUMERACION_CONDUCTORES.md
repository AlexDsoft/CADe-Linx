# Numeración visual automática de conductores

## Objetivo

Los números asignados a los cables son **datos del alumno**. CADe-Linx
no los genera ni los modifica automáticamente. Solo mejora su posición
en pantalla y en la representación del plano.

## Distribución

- En **tramos verticales**, muestra el número a la izquierda o derecha.
- En **tramos horizontales**, lo muestra encima o debajo del conductor.
- En **diagonales**, separa el número perpendicularmente al trazo.
- Busca **primero el punto medio** de cada segmento.
- Si una posición está ocupada por un símbolo, otra línea, una nota
  o un número, prueba el lado contrario.
- Si no cabe a la altura del centro, intenta posiciones cercanas a
  40/60, 30/70 y 20/80 % de la longitud.
- En esquemas muy densos donde ninguna posición esté libre, elige
  la opción con menor interferencia; no modifica ni mueve el cable.

La distancia entre etiqueta y conductor es uniforme (9 unidades de
escena) y la tipografía mantiene el aspecto anterior.

## Actualización automática

La distribución se recalcula al cambiar la geometría de cables,
mover símbolos o anotaciones y editar una identificación. No se
almacenan coordenadas de las etiquetas en el archivo `.cade`; cuando
se vuelva a abrir un esquema, su numeración se presentará de nuevo
en la posición más legible según el espacio disponible.

## Límites

- El resultado es una colocación **automática aproximada** basada
  en rectángulos de ocupación: no garantiza que nunca haya cruces
  visuales en hojas extremadamente congestionadas.
- Cada segmento de cable mantiene su propia etiqueta previa; no
  se cambia la semántica de la numeración ni se enumeran conductores
  de forma automática.
- Esta mejora no altera el motor de simulación, los avisos o las
  conexiones eléctricas.

## Pruebas

`tests/test_wire_label_layout.py` verifica orientación, centrado,
evasión de obstáculos y números vecinos, actualización con movimientos,
representación con Qt y la conservación exacta de los datos del plano.

Desarrollo solo en `develop/simulator-refactor`, sin tocar `main`.
