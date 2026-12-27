"""Pruebas de conversión de .cade sin importar Qt."""
import pytest

from engine.cade_adapter import (
    CadeAdapterError, UnsupportedComponentError, adapt_cade,
)
from engine.digital_core import DigitalSimulator


def source():
    return {"type": "PowerSupply1P", "label": "X1", "x": 100, "y": 100}


def seg(x1, y1, x2, y2):
    return {"x1": x1, "y1": y1, "x2": x2, "y2": y2, "wire_type": "PHASE"}


def test_archivo_cade_sin_componentes_graficos_puede_adaptarse():
    data = {"metadata": {"project": "Prueba"}, "components": [source()], "wires": []}
    adapted = adapt_cade(data)
    assert adapted.component_count == 1
    assert adapted.original_wire_count == 0
    assert DigitalSimulator(adapted.circuit).step().stable


def test_cruce_sin_union_no_es_cortocircuito():
    # L vertical y N horizontal cruzan en (90, 220), ambos en su interior.
    data = {
        "components": [source()],
        "wires": [
            seg(90, 120, 90, 320),       # L
            seg(110, 120, 110, 220),     # N
            seg(110, 220, 70, 220),      # N cruza L sin empalme
        ],
    }
    adapted = adapt_cade(data)
    snap = DigitalSimulator(adapted.circuit).step()
    assert snap.stable
    assert "SHORT_CIRCUIT" not in {d.code for d in snap.diagnostics}


def test_derivacion_en_t_se_considera_union_electrica():
    data = {
        "components": [source()],
        "wires": [
            seg(90, 120, 90, 320),
            seg(110, 120, 110, 220),
            seg(110, 220, 90, 220),  # extremo en mitad de la vertical L
        ],
    }
    snap = DigitalSimulator(adapt_cade(data).circuit).step()
    assert "SHORT_CIRCUIT" in {d.code for d in snap.diagnostics}


def test_tipo_no_soportado_no_se_ignora_silenciosamente():
    data = {
        "components": [source(), {
            "type": "CamSwitch0YD", "label": "M1", "x": 300, "y": 200,
        }],
        "wires": [],
    }
    with pytest.raises(UnsupportedComponentError, match="CamSwitch0YD"):
        adapt_cade(data)


def test_entrada_con_referencia_duplicada_se_rechaza():
    data = {
        "components": [
            source(),
            {"type": "PushButtonNO", "label": "S1", "x": 300, "y": 200},
            {"type": "PushButtonNO", "label": "S1", "x": 500, "y": 200},
        ],
        "wires": [],
    }
    with pytest.raises(CadeAdapterError, match="Entrada duplicada"):
        adapt_cade(data)


def test_json_malformado_se_rechaza():
    with pytest.raises(CadeAdapterError, match="components"):
        adapt_cade({"components": [source()]})
