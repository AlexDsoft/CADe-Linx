# CADe Linx - Simulador de Automatismos Eléctricos para Linux, Windows y macOS

**CADe Linx** es un software educativo de diseño y simulación interactiva de esquemas eléctricos de fuerza y maniobra para sistemas **Linux, Windows y macOS**, desarrollado en Python 3 y PyQt6 bajo la normativa europea **UNE-EN 60617 (IEC 60617)**, **EN 50005** y **UNE-EN 81346**.

## Características Principales
- **Simbología Normalizada UNE-EN 60617:** Alimentaciones 1P y 3P, fusibles, disyuntores (`Q`), contactores (`KM`), relés térmicos (`F`), motores 3P (3 bornes y 6 bornes `Y/Δ`), pulsadores (`NA`/`NC`), **interruptores manuales con enclavamiento (`NA`/`NC`)**, seta de emergencia, finales de carrera, **conmutadores de levas (`I-0-D` y `0-Y-Δ`)**, contactos auxiliares instantáneos, térmicos y temporizados (`TON`/`TOF`), bobinas y pilotos.
- **Autonumeración y Sincronización:** Numeración correlativa automática (`Q1 -> Q2`, `KM1 -> KM2`, `F1 -> F2`, `M1 -> M2`, `S1 -> S2`) y sincronización de contactos asociados al renombrar con doble clic.
- **Cableado Inteligente y Trifásico sin Nudos:** Trazado ortogonal a 90° con empalmes automáticos y arrastre elástico al mover componentes.
- **Interfaz Clara y Guías H/V:** Iconos vectoriales a color, botón conmutable de líneas guía (`Guía H/V`) y lienzo auto-expansible (**Adaptar**).
- **Exportación y Guardado:** Formato nativo `.cade` (asociado al doble clic en Linux) y exportación directa a **PDF**, **PNG** y **JPG**.

## Descarga e Instalación (Recomendada)

Descarga la última versión compilada desde la sección **[Releases](https://github.com/AlexDsoft/CADe-Linx/releases)**:

### Debian, Ubuntu y Linux Mint (`.deb`)
1. Descarga `cade-linx_X.X.XX_all.deb` desde la última release.
2. Instálalo desde la carpeta de descargas con:
```bash
sudo apt update
sudo apt install ./cade-linx_*.deb
```

### Windows (`.exe` portable)
1. Descarga `CADe_Linx_Win.exe` desde la última release.
2. Haz doble clic sobre el archivo para ejecutarlo sin instalar Python.

### macOS (`CADe_Linx_Mac.dmg`)
1. Descarga `CADe_Linx_Mac.dmg` desde la última release.
2. Abre el archivo y arrastra **CADe Linx** a la carpeta **Aplicaciones**.
3. La primera vez que lo abras, haz **clic derecho → Abrir** sobre la aplicación para autorizar su ejecución.

## Ejecución desde el Código Fuente (Opcional)

```bash
git clone [https://github.com/AlexDsoft/CADe-Linx.git](https://github.com/AlexDsoft/CADe-Linx.git)
cd CADe-Linx
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python3 main.py
```

## Autoría y Licencia

- **Autor:** AlexDsoft
- **Licencia:** Distribuido bajo **GNU General Public License v3.0 (GPL-3.0)**. Consulta el archivo [LICENSE](LICENSE) para más detalles.

Copyright © 2026 AlexDsoft
