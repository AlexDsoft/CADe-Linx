"""Regression: el editor debe conservar enclavamientos al guardar .cade."""
import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtWidgets import QApplication

from canvas.sheet import SchematicScene
from engine.cade_adapter import adapt_cade
from engine.storage import (
    restore_scene_from_dict, serialize_scene_to_dict,
    save_schematic, load_schematic,
)

EXAMPLE = (
    Path(__file__).resolve().parents[1]
    / "examples" / "arranque_estrella_triangulo_temporizado.cade"
)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_star_delta_keeps_safety_interlock_when_saved_from_editor(app, tmp_path):
    original = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    expected = [["KMY", "KMD"]]
    assert original["metadata"]["break_before_make"] == expected

    scene = SchematicScene()
    restore_scene_from_dict(scene, original)
    assert scene.meta_break_before_make == expected
    assert serialize_scene_to_dict(scene)["metadata"]["break_before_make"] == expected

    filepath = tmp_path / "star_delta_saved.cade"
    save_schematic(scene, str(filepath))
    saved = json.loads(filepath.read_text(encoding="utf-8"))
    assert saved["metadata"]["break_before_make"] == expected
    assert adapt_cade(saved).circuit.break_before_make == (("KMY", "KMD"),)

    reopened = SchematicScene()
    load_schematic(reopened, str(filepath))
    assert reopened.meta_break_before_make == expected


def test_new_scene_has_no_hidden_interlock(app):
    scene = SchematicScene()
    serialized = serialize_scene_to_dict(scene)
    assert "break_before_make" not in serialized["metadata"]


def test_opening_file_without_interlock_clears_old_one(app):
    scene = SchematicScene()
    original = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    restore_scene_from_dict(scene, original)
    assert scene.meta_break_before_make
    original["metadata"].pop("break_before_make")
    restore_scene_from_dict(scene, original)
    assert scene.meta_break_before_make == []
    assert "break_before_make" not in serialize_scene_to_dict(scene)["metadata"]


@pytest.mark.parametrize("bad", [
    "KMY/KMD", None, [["KMY"]], [["KMY", ""]], [["KMY", "KMD", "KM1"]],
])
def test_bad_interlock_config_is_not_silently_discarded(app, bad):
    scene = SchematicScene()
    original = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    original["metadata"]["break_before_make"] = bad
    with pytest.raises(ValueError, match="break_before_make"):
        restore_scene_from_dict(scene, original)
