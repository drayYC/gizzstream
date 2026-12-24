"""A long run of each art scene of the paper look: what it holds must not grow with the pictures it has drawn.

A test is named `test_r<n>_...`. No network and no time limit; `HOME` is the test's own empty folder.
"""
import gc
import tracemalloc

import pytest
from PIL import Image

from timemachine.ui import artpack, paper
from timemachine.ui.papermoon import program

from . import ui_samples

PICTURES = 1000  # drawn before the measure starts, and as many again while it runs
MOST = 1_000_000  # bytes
FPS = 30
# This show and the ones after it, for the drive
STOPS = ["Barton Hall, Cornell University, Ithaca, NY", "Boston Garden, Boston, MA",
         "Buffalo Memorial Auditorium, Buffalo, NY", "Veterans Memorial Coliseum, New Haven, CT",
         "Boston Music Hall, Boston, MA", "Hollywood Sportatorium, Pembroke Pines, FL"]


@pytest.fixture(autouse=True)
def empty_home(tmp_path, monkeypatch):
    """Only the built-in art is read, and nothing of it is left for the next test."""
    monkeypatch.setenv("HOME", str(tmp_path))
    artpack.clear()
    yield
    artpack.clear()


def image_bytes():
    """The pixels of every picture that is alive. Pillow takes them from outside what `tracemalloc` sees."""
    return sum(o.width * o.height * (1 if o.mode in ("1", "L", "P") else 4)
               for o in gc.get_objects() if isinstance(o, Image.Image))


def draw(scene, first, count):
    for k in range(first, first + count):
        scene.draw(paper.ART_FROM + k / FPS)


def grown(scene):
    """How many bytes more are held after twice `PICTURES` pictures than after `PICTURES`. It errs upwards: what
    was made before the measure began and is let go during it is not taken off."""
    draw(scene, 1, PICTURES)
    gc.collect()
    pictures = image_bytes()
    tracemalloc.start()
    try:
        draw(scene, 1 + PICTURES, PICTURES)
        gc.collect()
        traced = tracemalloc.get_traced_memory()[0]
    finally:
        tracemalloc.stop()
    return traced + image_bytes() - pictures


@pytest.mark.parametrize("name", sorted(program.SCENES))
def test_r24_a_scene_holds_no_more_after_two_thousand_pictures(name):
    view = paper.view_of(ui_samples.GD)
    stops = [(view.date, venue) for venue in STOPS]
    scene, _ = paper._bloom(name, view, lambda _: stops)
    assert grown(scene) <= MOST
