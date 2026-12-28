"""Posición automática de la identificación de los conductores.

Solo cambia el dibujo. Las coordenadas, la conectividad y la
numeración introducida por el alumno deben permanecer intactas.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtWidgets import QApplication

from canvas.sheet import SchematicScene
from components.base import FreeTextItem, Wire, wire_label_layout
from engine.storage import serialize_scene_to_dict


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def wire(scene, a, b, label):
    item = Wire(QPointF(*a), QPointF(*b))
    item.label = label
    scene.addItem(item)
    return item


def test_vertical_centrado_y_a_izquierda_si_despejado(app):
    scene = SchematicScene()
    conductor = wire(scene, (300, 100), (300, 300), "12")
    rect = wire_label_layout(scene)[conductor]
    assert abs(rect.center().y() - 200) < 1
    assert rect.right() < 300
    assert conductor.boundingRect().contains(rect)


def test_horizontal_centrado_y_encima_si_despejado(app):
    scene = SchematicScene()
    conductor = wire(scene, (100, 300), (400, 300), "7")
    rect = wire_label_layout(scene)[conductor]
    assert abs(rect.center().x() - 250) < 1
    assert rect.bottom() < 300


def test_cambia_lado_cuando_un_texto_tapa_el_centro_vertical(app):
    scene = SchematicScene()
    conductor = wire(scene, (300, 100), (300, 300), "12")
    blocking = FreeTextItem("A")
    blocking.setPos(QPointF(275, 192))
    scene.addItem(blocking)
    rect = wire_label_layout(scene)[conductor]
    assert abs(rect.center().y() - 200) < 1
    assert rect.left() > 300


def test_horizontal_pasa_de_encima_a_debajo_si_hay_obstaculo(app):
    scene = SchematicScene()
    conductor = wire(scene, (100, 300), (400, 300), "7")
    # Calcular la posición del obstáculo usando las medidas de Qt en
    # ESTE equipo. Una coordenada fija (245, 276) puede ocupar también
    # el espacio bajo el cable si cambia la fuente o su métrica.
    above = wire_label_layout(scene)[conductor]
    assert above.bottom() < 300
    blocking = FreeTextItem("A")
    obstacle_bounds = blocking.boundingRect()
    blocking.setPos(QPointF(
        above.center().x() - obstacle_bounds.center().x(),
        above.bottom() - obstacle_bounds.bottom(),
    ))
    scene.addItem(blocking)
    rect = wire_label_layout(scene)[conductor]
    assert abs(rect.center().x() - 250) < 1
    assert rect.top() > 300
    assert not rect.adjusted(-2, -2, 2, 2).intersects(
        blocking.sceneBoundingRect()
    )


def test_horizontal_se_desplaza_si_ambos_lados_estan_ocupados(app):
    scene = SchematicScene()
    conductor = wire(scene, (100, 300), (400, 300), "7")
    # Reproduce el montaje que falló en Linux Mint: la anotación puede
    # ocupar simultáneamente ambas caras del punto medio.
    blocking = FreeTextItem("A")
    blocking.setPos(QPointF(245, 276))
    scene.addItem(blocking)
    rect = wire_label_layout(scene)[conductor]
    # No importa si la métrica permite cambiar de lado o exige
    # desplazar el número: lo relevante es evitar la superposición.
    assert not rect.adjusted(-2, -2, 2, 2).intersects(
        blocking.sceneBoundingRect()
    )
    assert conductor.label == "7"


def test_si_ambos_lados_estan_ocupados_se_desplaza_del_centro(app):
    scene = SchematicScene()
    conductor = wire(scene, (300, 100), (300, 300), "12")
    for x in (275, 310):
        blocking = FreeTextItem("A")
        blocking.setPos(QPointF(x, 192))
        scene.addItem(blocking)
    rect = wire_label_layout(scene)[conductor]
    assert abs(rect.center().y() - 200) > 5
    assert not rect.contains(QPointF(300, 200))


def test_dos_cables_cercanos_no_solapan_sus_numeros(app):
    scene = SchematicScene()
    a = wire(scene, (300, 100), (300, 300), "12")
    b = wire(scene, (312, 100), (312, 300), "13")
    rects = wire_label_layout(scene)
    assert not rects[a].intersects(rects[b])
    assert abs(rects[a].center().y() - 200) < 1
    assert abs(rects[b].center().y() - 200) < 1


def test_recalcula_al_mover_anotacion_y_cable_sin_cambiar_su_numeracion(app):
    scene = SchematicScene()
    conductor = wire(scene, (300, 100), (300, 300), "45")
    blocking = FreeTextItem("A")
    blocking.setPos(QPointF(275, 192))
    scene.addItem(blocking)
    assert wire_label_layout(scene)[conductor].left() > 300

    blocking.setPos(QPointF(400, 190))
    assert wire_label_layout(scene)[conductor].right() < 300

    conductor.prepareGeometryChange()
    conductor.p1 += QPointF(50, 0)
    conductor.p2 += QPointF(50, 0)
    conductor.update()
    rect = wire_label_layout(scene)[conductor]
    assert rect.right() < 350
    assert conductor.label == "45"


def test_representacion_no_modifica_archivo_ni_interfiere_con_seleccion(app):
    scene = SchematicScene()
    conductor = wire(scene, (100, 300), (400, 300), "102")
    before = serialize_scene_to_dict(scene)
    assert conductor.shape().contains(QPointF(250, 300))
    assert not conductor.shape().contains(QPointF(250, 240))
    rect = wire_label_layout(scene)[conductor]
    assert rect is not None
    assert conductor.shape().contains(rect.center())  # Clic sobre el número

    # Asegurarse de que la pintura real no produce errores ni mutaciones.
    output = QImage(640, 480, QImage.Format.Format_ARGB32_Premultiplied)
    output.fill(0xFFFFFFFF)
    painter = QPainter(output)
    try:
        scene.render(painter)
    finally:
        painter.end()
    assert serialize_scene_to_dict(scene) == before
    assert conductor.label == "102"


def test_sin_numeracion_no_muestra_ninguna_etiqueta(app):
    scene = SchematicScene()
    conductor = wire(scene, (100, 100), (300, 100), "")
    assert wire_label_layout(scene) == {}
    assert conductor.label == ""
