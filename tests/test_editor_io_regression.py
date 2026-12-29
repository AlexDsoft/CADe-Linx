"""Regresiones de archivos y exportación del editor CADe-Linx.

No modifica la simulación ni valida las soluciones de los alumnos.
Solo comprueba que abrir, guardar y exportar preserva sus datos.
"""
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QPointF
from PyQt6.QtWidgets import QApplication, QMessageBox

from canvas.sheet import SchematicScene
from components.base import FreeTextItem, Wire
from components.library import ContactorCoil, PowerSupply1P, TimerCoilTON
from engine.storage import (
    load_schematic, save_schematic, serialize_scene_to_dict,
)
from ui.main_window import MainWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def sample_scene():
    scene = SchematicScene()
    scene.meta_project = "CUADRO DE MANIOBRA"
    scene.meta_author = "ALUMNO"
    scene.meta_system = "SSP"
    scene.meta_break_before_make = [["KM1", "KM2"]]
    scene.setSceneRect(0, 0, 1900, 1250)

    source = PowerSupply1P("X1")
    source.setPos(QPointF(250, 150))
    coil = ContactorCoil("KM1")
    coil.nominal_voltage = 400.0
    coil.setPos(QPointF(250, 390))
    timer = TimerCoilTON("KT1")
    timer.nominal_voltage = 24.0
    timer.delay_sec = 2.5
    timer.remaining_sec = 2.5
    timer.setPos(QPointF(550, 390))
    for component in (source, coil, timer):
        scene.addItem(component)
    line = Wire(source.t_l.scene_pos(), coil.terminals[0].scene_pos(), "PHASE")
    line.label = "18"
    line.junction_p2 = True
    scene.addItem(line)
    note = FreeTextItem("FUERZA", 14, True, "#AA0000")
    note.setPos(QPointF(600, 700))
    scene.addItem(note)
    return scene


def normalized(data):
    """El orden de apilamiento Qt no forma parte del formato .cade."""
    return {
        "metadata": data["metadata"],
        "components": sorted(data["components"], key=lambda x: (x["type"], x["label"])),
        "wires": sorted(data["wires"], key=lambda x: (x["x1"], x["y1"], x["x2"], x["y2"])),
        "texts": sorted(data["texts"], key=lambda x: x["text"]),
    }


def test_save_and_open_preserve_all_project_fields(app, tmp_path):
    original = sample_scene()
    path = tmp_path / "alumno.cade"
    save_schematic(original, str(path))

    restored = SchematicScene()
    load_schematic(restored, str(path))
    assert normalized(serialize_scene_to_dict(restored)) == normalized(
        serialize_scene_to_dict(original)
    )
    assert json.loads(path.read_text(encoding="utf-8"))["metadata"]["author"] == "ALUMNO"


@pytest.mark.parametrize("damage", ["json", "unknown", "bad_wire", "invalid_metadata"])
def test_failed_open_never_empties_existing_scene(app, tmp_path, damage):
    scene = sample_scene()
    before = normalized(serialize_scene_to_dict(scene))
    data = serialize_scene_to_dict(scene)
    if damage == "json":
        text = '{"components": '
    else:
        if damage == "unknown":
            data["components"][0]["type"] = "UnrecognisedDeviceFuture"
        elif damage == "bad_wire":
            data["wires"][0]["x2"] = "mal"
        else:
            data["metadata"]["break_before_make"] = ["KMY/KMD"]
        text = json.dumps(data)
    path = tmp_path / f"defectuoso-{damage}.cade"
    path.write_text(text, encoding="utf-8")

    with pytest.raises((ValueError, json.JSONDecodeError)):
        load_schematic(scene, str(path))
    assert normalized(serialize_scene_to_dict(scene)) == before


def test_atomic_save_preserves_previous_file_on_failure(app, tmp_path, monkeypatch):
    scene = sample_scene()
    path = tmp_path / "trabajo.cade"
    path.write_text('{"anterior": "conservar"}', encoding="utf-8")
    previous = path.read_bytes()

    def fail_replace(_src, _dst):
        raise OSError("Falló la sustitución del archivo")

    monkeypatch.setattr("engine.storage.os.replace", fail_replace)
    with pytest.raises(OSError, match="Falló"):
        save_schematic(scene, str(path))
    assert path.read_bytes() == previous
    assert not list(tmp_path.glob(".cade-linx-*.tmp"))


def test_failed_open_in_window_does_not_leave_extra_tab(app, tmp_path, monkeypatch):
    window = MainWindow()
    window.scene.addItem(PowerSupply1P("X1"))
    existing_tab = window.current_tab()
    original = serialize_scene_to_dict(existing_tab.scene)
    path = tmp_path / "bad.cade"
    path.write_text('{"components": [{"type": "ClaseNoDisponible"}], "wires": []}', encoding="utf-8")
    errors = []
    monkeypatch.setattr(
        QMessageBox, "critical", lambda *args: errors.append(args)
    )
    window.open_file(str(path))
    assert errors
    assert window.tabs.count() == 1
    assert window.current_tab() is existing_tab
    assert serialize_scene_to_dict(existing_tab.scene) == original
    window.close()


def test_failed_open_in_blank_window_keeps_original_tab(app, tmp_path, monkeypatch):
    window = MainWindow()
    tab = window.current_tab()
    path = tmp_path / "bad.cade"
    path.write_text('not json', encoding="utf-8")
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: None)
    window.open_file(str(path))
    assert window.tabs.count() == 1
    assert window.current_tab() is tab
    assert tab.file_path is None
    assert tab.view.undo_stack == []
    window.close()


def test_copy_paste_keeps_nominal_coil_voltage(app):
    window = MainWindow()
    coil = ContactorCoil("KM1")
    coil.nominal_voltage = 24.0
    coil.setPos(QPointF(400, 280))
    window.scene.addItem(coil)
    coil.setSelected(True)
    window.view.copy_selected()
    window.view.paste_clipboard()
    copies = [
        c for c in window.scene.items() if isinstance(c, ContactorCoil)
    ]
    assert len(copies) == 2
    assert {c.label for c in copies} == {"KM1", "KM2"}
    assert all(c.nominal_voltage == 24.0 for c in copies)
    window.current_tab().dirty = False
    window.close()


def test_closing_last_tab_resets_hidden_metadata(app):
    window = MainWindow()
    scene = window.scene
    scene.meta_break_before_make = [["KMY", "KMD"]]
    scene.meta_system = "SISTEMA PREVIO"
    window._close_tab_at(0)
    assert window.tabs.count() == 1
    assert window.scene.meta_break_before_make == []
    assert window.scene.meta_system == "CADe Linx"
    assert "break_before_make" not in serialize_scene_to_dict(window.scene)["metadata"]
    window.close()


@pytest.mark.parametrize("filename,filter_name,extension,header", [
    ("plano", "Documento PDF (*.pdf)", ".pdf", b"%PDF-"),
    ("plano", "Imagen PNG (*.png)", ".png", b"\x89PNG"),
    ("plano", "Imagen JPG (*.jpg)", ".jpg", b"\xff\xd8"),
])
def test_export_respects_format_and_preserves_scene(
    app, tmp_path, monkeypatch, filename, filter_name, extension, header
):
    window = MainWindow()
    source = PowerSupply1P("X1")
    source.setPos(QPointF(240, 180))
    window.scene.addItem(source)
    source.setSelected(True)
    before = serialize_scene_to_dict(window.scene)
    path = tmp_path / filename
    info = []
    errors = []
    monkeypatch.setattr(
        "ui.main_window.QFileDialog.getSaveFileName",
        lambda *args, **kwargs: (str(path), filter_name)
    )
    monkeypatch.setattr(QMessageBox, "information", lambda *args: info.append(args))
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: errors.append(args))
    window.export_sheet()

    output = tmp_path / (filename + extension)
    assert not errors, errors
    assert info
    assert output.exists()
    assert output.stat().st_size > 100
    assert output.read_bytes().startswith(header)
    assert serialize_scene_to_dict(window.scene) == before
    assert source.isSelected()
    window.close()


def test_failed_export_restores_selection_and_does_not_change_data(
    app, tmp_path, monkeypatch
):
    window = MainWindow()
    source = PowerSupply1P("X1")
    window.scene.addItem(source)
    source.setSelected(True)
    original = serialize_scene_to_dict(window.scene)
    errors = []
    target = tmp_path / "missing-folder" / "sheet.png"
    monkeypatch.setattr(
        "ui.main_window.QFileDialog.getSaveFileName",
        lambda *args, **kwargs: (str(target), "Imagen PNG (*.png)")
    )
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: errors.append(args))
    monkeypatch.setattr(QMessageBox, "information", lambda *args: None)
    window.export_sheet()
    assert errors
    assert source.isSelected()
    assert serialize_scene_to_dict(window.scene) == original
    window.close()


def test_valid_open_from_existing_sheet_creates_new_tab_without_touching_original(
    app, tmp_path
):
    window = MainWindow()
    old_tab = window.current_tab()
    old_tab.scene.addItem(PowerSupply1P("X1"))
    before = serialize_scene_to_dict(old_tab.scene)

    saved = sample_scene()
    path = tmp_path / "ejercicio_alumno.cade"
    save_schematic(saved, str(path))

    window.open_file(str(path))
    assert window.tabs.count() == 2
    assert serialize_scene_to_dict(old_tab.scene) == before
    loaded = window.current_tab()
    assert loaded is not old_tab
    assert loaded.file_path == str(path)
    assert loaded.base_title == "ejercicio_alumno"
    assert normalized(serialize_scene_to_dict(loaded.scene)) == normalized(
        serialize_scene_to_dict(saved)
    )
    assert not loaded.dirty
    assert not loaded.view.undo_stack
    window.close()


def test_undo_redo_restores_numbered_wire_and_component_state(app):
    window = MainWindow()
    scene = window.scene
    view = window.view

    original = serialize_scene_to_dict(scene)
    view.push_undo()
    cable = Wire(QPointF(100, 100), QPointF(100, 250))
    cable.label = "41"
    scene.addItem(cable)
    altered = serialize_scene_to_dict(scene)
    assert altered != original

    view.undo()
    assert serialize_scene_to_dict(scene) == original
    view.redo()
    assert serialize_scene_to_dict(scene) == altered
    window.current_tab().dirty = False
    window.close()


def test_json_object_without_required_lists_cannot_clear_scene(app, tmp_path):
    scene = sample_scene()
    before = serialize_scene_to_dict(scene)
    path = tmp_path / "incompleto.cade"
    path.write_text('{"metadata": {"project": "VACIO"}}', encoding="utf-8")
    with pytest.raises(ValueError, match="incompleto"):
        load_schematic(scene, str(path))
    assert serialize_scene_to_dict(scene) == before
