"""Packaging checks for the Wi-Fi setup packages and the segno pin."""
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEGNO = "segno==1.6.6"


def _setup_kwargs():
    """Read the literal keyword arguments of the setup() call in setup.py without running it."""
    tree = ast.parse((ROOT / "setup.py").read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "setup":
            literal = {}
            for kw in node.keywords:
                try:
                    literal[kw.arg] = ast.literal_eval(kw.value)
                except ValueError:
                    continue
            return literal
    raise AssertionError("no setup() call in setup.py")


def test_wifi_packages_listed_with_folders():
    kwargs = _setup_kwargs()
    for name, folder in (("timemachine.wifi", "timemachine/wifi"), ("timemachine.wifi.web", "timemachine/wifi/web")):
        assert name in kwargs["packages"]
        assert kwargs["package_dir"][name] == folder


def test_every_package_folder_is_listed():
    kwargs = _setup_kwargs()
    found = {
        ".".join(init.parent.relative_to(ROOT).parts) for init in (ROOT / "timemachine").rglob("__init__.py")
    }
    assert found
    assert found <= set(kwargs["packages"])
    for name in found:
        assert kwargs["package_dir"][name] == name.replace(".", "/")


def test_segno_pinned_in_install_requires():
    assert SEGNO in _setup_kwargs()["install_requires"]


def test_segno_pinned_in_requirements_txt():
    assert SEGNO in (ROOT / "requirements.txt").read_text().split()


def test_segno_in_develop_venv_line():
    lines = [line for line in (ROOT / "DEVELOP.md").read_text().splitlines() if "-m venv" in line and "pip install" in line]
    assert len(lines) == 1
    assert re.search(r"(^|\s)segno==1\.6\.6(\s|$)", lines[0])


def _doc(name):
    return (ROOT / "docs" / name).read_text()


def test_architecture_restart_waits_for_the_screen():
    text = _doc("ARCHITECTURE.md")
    flat = " ".join(text.split())
    assert "Restart screen" in flat and "at most 5 s" in flat
    assert '`["sudo", "-n", "reboot"]` at once' not in text


def test_architecture_names_the_wifi_files_and_threads():
    text = _doc("ARCHITECTURE.md")
    for name in ("wifi-backup.json", "`wifi-setup`", "`wifi-web`"):
        assert name in text


def test_ui_doc_has_the_phone_page_section():
    text = _doc("UI.md")
    assert "## The phone page: adding a page" in text
    assert "register(router, machine)" in text
    for method in ("networks()", "status()", "seen()", "join(ssid, password, hidden)"):
        assert method in text


def test_trixie_doc_has_wifi_setup_and_names_the_classic_exclusion():
    text = _doc("Trixie Setup.md")
    assert "## Wi-Fi setup" in text
    section = text.split("## Wi-Fi setup", 1)[1].split("\n## ", 1)[0]
    assert "classic" in section
    assert "Ethernet" in section
