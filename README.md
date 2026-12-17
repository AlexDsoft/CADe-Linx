# CADe Linx - Simulador de Automatismos Eléctricos para Linux, Windows y macOS

**CADe Linx** es un software educativo de diseño y simulación interactiva de esquemas eléctricos de fuerza y maniobra para **Linux, Windows y macOS**, desarrollado en Python 3 y PyQt6 bajo la normativa europea **UNE-EN 60617 (IEC 60617)**, **EN 50005** y **UNE-EN 81346**.

> **Nota sobre la rama `v2` (Beta):** esta rama corresponde a **CADe Linx v2 Beta** (`v2.0.0-beta.1`), publicada como *Pre-release* en GitHub. En Linux se instala como un paquete independiente (`cade-linx-v2`) para convivir con la versión estable `v1` (`cade-linx`) sin reemplazarla ni modificar la asociación de archivos `.cade`.

## Novedades de CADe Linx v2 (Beta)
- **Interfaz rediseñada:** barra de herramientas compacta con insignia `v2 BETA`, panel lateral de **Componentes** organizado en **9 categorías desplegables** con buscador, vista cuadrícula/lista y miniaturas vectoriales limpias, y panel derecho de **Propiedades**.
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
- **Guardado y Exportación:** Formato nativo `.cade` (asociado al doble clic en Linux en la versión estable) y exportación directa a **PDF**, **PNG** y **JPG**.

## Descarga e Instalación

Descarga la versión que prefieras desde la sección **[Releases](https://github.com/AlexDsoft/CADe-Linx/releases)**:

- **Estable (`v1.x`):** busca la versión marcada como **Latest**.
- **Beta (`v2.0.0-beta.1`):** busca la versión marcada como **Pre-release**. En Linux se instala en paralelo con la `v1`.

### Debian, Ubuntu y Linux Mint (`.deb`)

**Opción A — CADe Linx v2 Beta (en paralelo con v1):**
```bash
sudo apt update
sudo apt install ./cade-linx-v2_*.deb
```
Se abre desde el menú de aplicaciones como **CADe Linx v2 (Beta)** o desde la terminal con `cade-linx-v2`. No altera la asociación de los archivos `.cade`, que siguen abriéndose con la versión estable `v1`.

**Opción B — Versión estable (`v1` o futuras estables `v2.x`):**
```bash
sudo apt update
sudo apt install ./cade-linx_*.deb
```

### Windows (`.exe` portable)
1. Descarga `CADe_Linx_v2_Beta_Win.exe` (beta) o `CADe_Linx_Win.exe` (estable) desde la release correspondiente.
2. Haz doble clic sobre el archivo para ejecutarlo sin instalar Python.

### macOS (`.dmg`)
1. Descarga `CADe_Linx_v2_Beta_Mac.dmg` (beta) o `CADe_Linx_Mac.dmg` (estable) desde la release correspondiente.
2. Abre el archivo y arrastra la aplicación (**CADe Linx v2** o **CADe Linx**) a la carpeta **Aplicaciones**.
3. La primera vez que la abras, haz **clic derecho → Abrir** sobre la aplicación para autorizar su ejecución.

## Ejecución y Empaquetado desde el Código Fuente (Opcional)

Para probar la rama `v2`:

```bash
git clone -b v2 https://github.com/AlexDsoft/CADe-Linx.git CADe-Linx-v2
cd CADe-Linx-v2
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python3 main.py
```

Para la rama estable (`main`):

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
./build_deb.sh 2.0.0~beta.1 beta     # Genera cade-linx-v2 en paralelo (por defecto)
./build_deb.sh 2.0.0 stable          # Genera cade-linx con registro MIME *.cade
```

## Autoría y Licencia

- **Autor:** AlexDsoft
- **Licencia:** Distribuido bajo **GNU General Public License v3.0 (GPL-3.0)**. Consulta el archivo [LICENSE](LICENSE) para más detalles.

Copyright © 2026 AlexDsoft
