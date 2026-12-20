"""
The architecture rules, checked on every test run:

    * only views (view.py), core/ui and shell may import flet
    * nothing imports tkinter / ttkbootstrap any more (the Tk UI is gone)
    * WavePacks never import each other or the shell
    * every installed WavePack registers itself with a WAVEPACK
"""

import ast
import os
import subprocess
import sys
from pathlib import Path

from m_wave.app import INSTALLED_WAVEPACKS, build_registry

SOURCE = Path(__file__).parents[1] / "src" / "m_wave"
# app.py is the composition root: it starts Flet, so it may import it too.
UI_ALLOWED = ("core/ui/", "shell/", "app.py")


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def _python_files():
    for path in SOURCE.rglob("*.py"):
        yield path, path.relative_to(SOURCE).as_posix()


def test_only_views_core_ui_and_shell_import_flet():
    offenders = []
    for path, relative in _python_files():
        is_ui = relative.startswith(UI_ALLOWED) or relative.endswith("/view.py")
        uses_flet = any(n.split(".")[0] == "flet" for n in _imports(path))
        if uses_flet and not is_ui:
            offenders.append(relative)
    assert offenders == []


def test_nothing_imports_tkinter_any_more():
    offenders = [
        relative
        for path, relative in _python_files()
        if any(n.split(".")[0] in {"tkinter", "ttkbootstrap"} for n in _imports(path))
    ]
    assert offenders == []


def test_wavepacks_do_not_import_each_other_or_the_shell():
    offenders = []
    for path, relative in _python_files():
        if not relative.startswith("wavepacks/") or relative == "wavepacks/__init__.py":
            continue
        own_pack = relative.split("/")[1]
        for name in _imports(path):
            if name.startswith("m_wave.shell") or name == "m_wave.app":
                offenders.append(f"{relative} -> {name}")
            other_pack = (
                name.startswith("m_wave.wavepacks.") and name.split(".")[2] != own_pack
            )
            if other_pack:
                offenders.append(f"{relative} -> {name}")
    assert offenders == []


def test_core_does_not_import_wavepacks_or_shell():
    offenders = [
        f"{relative} -> {name}"
        for path, relative in _python_files()
        if relative.startswith("core/")
        for name in _imports(path)
        if name.startswith(("m_wave.wavepacks", "m_wave.shell", "m_wave.app"))
    ]
    assert offenders == []


def test_logic_modules_load_without_a_gui_toolkit():
    code = (
        "import sys\n"
        "import m_wave.app\n"
        "import m_wave.wavepacks.mtl.logic, m_wave.wavepacks.tag_doc_gen.logic\n"
        "import m_wave.wavepacks.csv_profile.logic\n"
        "assert 'flet' not in sys.modules, 'flet was imported'\n"
        "assert 'tkinter' not in sys.modules, 'tkinter was imported'\n"
    )
    environment = {**os.environ, "PYTHONPATH": str(SOURCE.parent)}
    subprocess.run([sys.executable, "-c", code], check=True, env=environment)


def test_every_installed_pack_is_registered():
    registry = build_registry()
    assert len(registry.available(include_developer_packs=True)) == len(
        INSTALLED_WAVEPACKS
    )
    normal_users_see = registry.available(include_developer_packs=False)
    assert [pack.name for pack in normal_users_see] == ["MTL/CMD Comparison"]
