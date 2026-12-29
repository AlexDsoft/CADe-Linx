# CADe Linx - Simulador de Automatismos Eléctricos para Linux, Windows y macOS

## CADe Linx 2.2.0-beta.1 — próxima actualización (rama experimental)

**Versión estable publicada actualmente: 2.1.0.** Esta beta es una revisión
posterior y se prueba **sin actualizar `main` ni publicar una release**.

- Numeración de conductores centrada cuando es posible y colocada en el lado
  más despejado, con actualización automática al modificar el esquema.
- Pruebas y revisión de maniobras, bobinas y conexiones sin mensajes
  didácticos que corrijan el ejercicio del alumno.
- Guardado seguro, apertura validada de proyectos `.cade`, mejora de
  copiar/pegar y exportación a PDF, PNG y JPG.
- Pruebas automáticas de regresión; el único diagnóstico eléctrico
  previsto para la interfaz sigue siendo el cortocircuito. El
  comportamiento observado al provocarlo se mantiene provisionalmente.
- La beta de Linux se identifica como `cade-linx-beta` y **puede convivir**
  con el paquete estable `cade-linx`. No asume la asociación predeterminada
  de archivos `.cade`.

**Paquetes beta:** GitHub Actions compila Windows, Linux y macOS desde
`develop/simulator-refactor` y los guarda como artefactos de CI;
no crea una publicación de GitHub automáticamente desde esa rama.
Las compilaciones no sustituyen las pruebas de instalación en cada sistema.

Para crear localmente la beta de Linux (sin instalarla):

```bash
./build_deb.sh 2.2.0~beta.1 beta
```

Para generar la versión estable será necesaria la autorización de
integración en `main`, la actualización de `app_version.py` a
`2.2.0`, las pruebas finales y la creación posterior de un tag.


**CADe Linx** es un software educativo de diseño y simulación interactiva de esquemas eléctricos de fuerza y maniobra para **Linux, Windows y macOS**, desarrollado en Python 3 y PyQt6 bajo la normativa europea **UNE-EN 60617 (IEC 60617)**, **EN 50005** y **UNE-EN 81346**.

## Funcionalidades incorporadas en la serie 2.0
- **Interfaz rediseñada:** barra de herramientas compacta con insignia de versión, panel lateral de **Componentes** organizado en **9 categorías desplegables** con buscador, vista cuadrícula/lista y miniaturas vectoriales limpias, y panel derecho de **Propiedades**.
- **Biblioteca ampliada (41 componentes):** incorpora contactos dobles **`NA+NC`** (como el contacto térmico doble `95-96` / `97-98`), **borne `X`**, `3P+N+PE`, tierra `PE` y numeración revisada en temporizadores (**TON**: NC `55-56` / NA `67-68`; **TOF**: NC `65-66` / NA `57-58`).
- **Arrastre en bloque y elástico:** al seleccionar un circuito completo (componentes, textos y cables) y arrastrarlo desde cualquier elemento, todo el bloque se desplaza unido y ajustado a la rejilla (`10 px`), con `Ctrl + Z` en un solo paso y `Esc` para cancelar. Si se mueve un componente suelto cuyos cables no están seleccionados, los cables conectados se estiran de forma elástica.
- **Esquemas en pestañas y herramientas de dibujo:** pestañas múltiples con creación (`+`), renombrado con doble clic, indicador `*` de cambios sin guardar y cierre discreto (`×`); herramienta de **texto libre**, selector de **tipo de cable**, rejilla configurable (`Puntos`, `Líneas` u `Oculta`) y zoom (`-`, `100 %`, `+` o `Ctrl + Rueda`).
- **Simulación más limpia:** interacción directa con `Q`, `F`, `S_EM` y pulsadores (`Shift + Clic` para enclavar), sin recuadro azul de selección visible durante la simulación.
- **Icono unificado:** el logotipo de la cabecera y los iconos de aplicación comparten el diseño de rayo amarillo (`#FFD600`) sobre fondo azul (`#1565C0`) en las tres plataformas.

## Características Principales
- **Simbología Normalizada UNE-EN 60617:** Alimentaciones 1P y 3P (`L-N`, `L1-L3`, `3P+N+PE`, `PE`), fusibles, disyuntores (`Q`), contactores (`KM`), relés térmicos (`F`), motores 3P (3 bornes y 6 bornes `Y/Δ`), pulsadores (`NA`/`NC`), interruptores manuales con enclavamiento (`NA`/`NC`), seta de emergencia, finales de carrera, conmutadores de levas (`I-0-D` y `0-Y-Δ`), contactos auxiliares instantáneos, térmicos y temporizados (`TON`/`TOF`), bobinas, pilotos y bornes de conexión.
- **Autonumeración y Sincronización:** Numeración correlativa automática (`Q1 -> Q2`, `KM1 -> KM2`, `F1 -> F2`, `M1 -> M2`, `S1 -> S2`) y sincronización de contactos asociados al renombrar con doble clic o desde el panel de **Propiedades**.
- **Cableado Ortogonal Inteligente:** Trazado a 90° con empalmes automáticos, arrastre en bloque para selecciones completas y arrastre elástico al mover componentes individuales.
- **Interfaz Clara y Guías H/V:** Iconos vectoriales, botón conmutable de líneas guía (`Guía H/V`) y lienzo auto-expansible (**Adaptar**).
- **Guardado y Exportación:** Formato nativo `.cade` (asociado al doble clic en Linux) y exportación directa a **PDF**, **PNG** y **JPG**.

## Descarga e Instalación

Descarga la última versión estable desde la sección **[Releases](https://github.com/AlexDsoft/CADe-Linx/releases)** (etiqueta **Latest**).

### Debian, Ubuntu y Linux Mint (`.deb`)
```bash
sudo apt update
sudo apt install ./cade-linx_*.deb
```
Se abre desde el menú de aplicaciones como **CADe Linx** o desde la terminal con `cade-linx`, y asocia los archivos `.cade` al doble clic.

### Windows (`.exe` portable)
1. Descarga `CADe_Linx_Win.exe` desde la última release.
2. Haz doble clic sobre el archivo para ejecutarlo sin instalar Python.

### macOS (`.dmg`)
1. Descarga `CADe_Linx_Mac.dmg` desde la última release.
2. Abre el archivo y arrastra **CADe Linx** a la carpeta **Aplicaciones**.
3. La primera vez que la abras, haz **clic derecho → Abrir** sobre la aplicación para autorizar su ejecución.

## Ejecución y Empaquetado desde el Código Fuente (Opcional)

```bash
git clone https://github.com/AlexDsoft/CADe-Linx.git
cd CADe-Linx
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python3 main.py
```

### Generar el paquete `.deb` localmente
```bash
./build_deb.sh 2.2.0~beta.1 beta    # Beta: cade-linx-beta, instalable en paralelo
# ./build_deb.sh 2.2.0 stable      # Solo tras autorizar una versión estable
```

## Autoría y Licencia

- **Autor:** AlexDsoft
- **Licencia:** Distribuido bajo **GNU General Public License v3.0 (GPL-3.0)**. Consulta el archivo [LICENSE](LICENSE) para más detalles.

Copyright © 2026 AlexDsoft
