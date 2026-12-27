# Diagnóstico de conexiones para prácticas de alumnos

## Objetivo

CADe-Linx es un editor y simulador: **el alumno construye su propio
circuito**. El programa no compara el trabajo con una plantilla resuelta,
no exige una única topología y no genera automáticamente las conexiones.

El analizador `engine/diagnostics.py` examina en cada paso el grafo
conductor de la hoja real y las posiciones actuales de contactos y
protecciones. La interfaz muestra el resultado en el panel inferior
**Diagnósticos**. Un botón de la barra superior permite ocultarlo y
volver a mostrarlo, sin reiniciar la simulación.

El panel selecciona automáticamente el primer aviso para **resaltarlo**,
pero **no desplaza el lienzo sin intervención del alumno**. Cuando el alumno
pulsa expresamente un aviso, la vista centra la zona del defecto para
facilitar su localización. Al pulsar **Detener**, CADe-Linx recupera
el encuadre que tenía antes de iniciar la simulación.

Entrar en simulación, mostrar una avería y salir del modo simulación
**no debe modificar coordenadas de componentes, extremos de cables,
zoom, historial Deshacer o archivo .cade**. Las pruebas de regresión
`tests/test_simulation_layout_integrity.py` comprueban esas propiedades
con una escena que incluye componentes conectados y sueltos.

**Protección contra desplazamientos:** los símbolos no se pueden
arrastrar con el ratón mientras la simulación está activa, aunque el
motor esté pausado por avería; al pulsar **Detener** recuperan su
movilidad original. Si una rutina interna modifica coordenadas durante
la simulación, se recuperan las posiciones iniciales de componentes,
anotaciones, extremos de cables y tamaño del plano. No se regeneran
componentes ni se realizan conexiones automáticas. Los cambios de
propiedades también permanecen bloqueados mientras exista una
simulación activa o pausada.

**Cables elásticos:** al mover individualmente un componente en modo
edición, se examinan las coincidencias reales de sus terminales con
los extremos de cables y estos últimos se desplazan con los bornes.
No depende de un registro temporal antiguo, que podía quedarse vacío
al cargar esquemas. Los circuitos previamente guardados con cables
separados no se reconectan solos: el alumno debe completar las
conexiones o corregirlas explícitamente.

## Diagnósticos implementados

| Código | Nivel | Significado |
| --- | --- | --- |
| `CORTOCIRCUITO_ENTRE_FASES` | Error | Dos o más fases conectadas directamente por conductores/contactos cerrados |
| `CORTOCIRCUITO_FASE_NEUTRO` | Error | Fase y neutro unidos directamente |
| `CONTACTO_FASE_TIERRA` | Error | Fase unida directamente al conductor PE |
| `UNION_NEUTRO_TIERRA` | Aviso | Unión N-PE: debe analizarse según sistema de puesta a tierra y ubicación |
| `PERDIDA_FASE` | Aviso | Motor con alguna fase presente, pero no las tres |
| `TENSION_INCORRECTA_BOBINA` | Aviso | Bobina o temporizador conectado a 230/400 V incompatible con su tensión nominal |
| `FASES_REPETIDAS` | Aviso | Motor con alimentación incorrecta o fases repetidas |
| `DERIVACION_SIN_NODO` | Aviso | Extremo de cable sobre otro segmento no dividido: comprobar continuidad |
| `EXTREMO_LIBRE` | Información | Extremo de cable sin otro cable ni borne; puede ser un montaje sin terminar |

Ante un cortocircuito crítico, el temporizador de simulación **se pausa**
y el circuito queda resaltado. Pulsa **Detener** para volver al modo
edición, corregirlo y repetir la prueba.

**No se calcula corriente ni disparo real** de magnetotérmicos, fusibles
o relés térmicos. Un panel de fallo no significa que el dispositivo haya
actuado físicamente; solo que el circuito simulado presenta esa conexión.

## Cómo diseñar prácticas con el programa

Se pueden plantear problemas sin soluciones suministradas, por ejemplo
configurando condiciones de funcionamiento esperadas y dejando que el
alumno inserte y cablee los componentes necesarios. El simulador
reflejará el comportamiento real de los componentes implementados y
avisará de problemas detectables.

- Una **bobina desenergizada no es necesariamente una avería**: puede
  ser el estado normal de paro.
- Un motor sin tensión en ningún borne no se califica como pérdida
  de fase; esta se indica cuando recibe solo algunas fases.
- Un cruce geométrico de cables **sin unión** no se trata como
  conexión. Una derivación debe generarse con un punto de conexión
  reconocido por el editor.
- Un circuito que no ejecuta la maniobra deseada puede tener un
  problema lógico aun sin cortocircuito. El simulador no afirma que el
  esquema sea correcto solo porque no aparecen avisos.

## Límites actuales

- No se calculan impedancias, intensidades, calentamiento, tiempos de
  respuesta físicos, ni curvas de las protecciones.
- **Bobinas y temporizadores:** la tensión nominal se edita en
  **Propiedades → Tensión bobina (V)**, por defecto 230 V.
  Se guarda en el archivo `.cade` y la comprueban ambos motores.
  Para fuentes monofásicas y trifásicas existentes, el modelo eléctrico
  reconoce 230 V entre fase y neutro y 400 V entre fases.
  Una bobina de 24 V conectada a 230 V no se energiza en el simulador
  y genera aviso; no se simula su posible daño físico. No se diagnostica
  como fallo una bobina simplemente desenergizada.
  **Todavía no hay una alimentación configurable de 24 V** y no se
  calculan caídas de tensión reales; el aviso solo se aplica cuando
  ambos bornes tienen alimentación identificable de la misma fuente.
- La identificación del trayecto del fallo es orientativa; en circuitos
  ramificados puede haber varios caminos posibles.
- Las conexiones creadas sobre un cable no dividido requieren
  verificación de continuidad. La herramienta de cableado debe crear
  una derivación reconocida.
- En la detección de cortocircuitos se distinguen potenciales L1/L2/L3,
  N y PE etiquetados por las fuentes, no se hace análisis de sistemas
  de alimentación aislados ni de puesta a tierra real.
- Los avisos no sustituyen la comprobación reglamentaria o de seguridad
  de una instalación eléctrica.

## Pruebas automáticas

`tests/test_diagnostics.py` verifica casos correctos e incorrectos
de conexiones, pérdidas de fase, extremos libres y derivaciones.
`tests/test_diagnostics_ui.py` comprueba la pausa por cortocircuito,
el panel y el resaltado en Qt, así como el comportamiento ante avisos
no críticos. La suite se ejecuta en GitHub Actions sobre la rama
experimental, sin alterar `main`.

## Prueba manual en Linux Mint

```bash
cd ~/Descargas/CADe-Linx-experimental
git status --short
git pull --ff-only origin develop/simulator-refactor
source .venv/bin/activate
QT_QPA_PLATFORM=offscreen python -m pytest -q
python main.py
```

**No hagas `git pull` si `git status --short` muestra cambios locales
que quieras conservar.**

Para probar un error, crea una hoja nueva, inserta una fuente 1P y une
directamente sus bornes L y N mediante un cable. Pulsa **Simular**.
Debería mostrarse `CORTOCIRCUITO_FASE_NEUTRO`, con el cable resaltado.
Pulsando **Detener** se puede corregir el esquema.

Este ejercicio es de prueba del programa, no un procedimiento de montaje
físico: no se debe reproducir el cortocircuito en una instalación real.
