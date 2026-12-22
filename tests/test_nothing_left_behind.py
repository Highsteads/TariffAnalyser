#! /usr/bin/env python
# -*- coding: utf-8 -*-
# Filename:    test_nothing_left_behind.py
# Description: The bundle holds no function that nothing calls, and needs no
#              library that Indigo does not already have.
# Author:      CliveS & Claude Opus 5.6
# Date:        22-12-2026
# Version:     1.0
#
# Why: version 1.2 took the one-off backfill off the Plugins menu and left the
# file import behind it, with a requirements.txt that made Indigo download three
# libraries for it. Nothing called the import for seven months.

import ast
import glob
import os
import re
import sys

REPO          = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER_PLUGIN = os.path.join(REPO, "TariffAnalyser.indigoPlugin", "Contents", "Server Plugin")

# Indigo itself, and the optional file of keys. Neither is a library to install.
HOST_MODULES     = {"indigo", "IndigoSecrets"}
# Methods Indigo calls by name.
INDIGO_CALLBACKS = {"startup", "shutdown", "runConcurrentThread", "validatePrefsConfigUi"}
# The same file in every one of these plugins, so it may hold a helper this one does not use.
SHARED_FILES     = {"plugin_utils.py"}


def _read(pattern):
    out = {}
    for path in glob.glob(os.path.join(SERVER_PLUGIN, pattern)):
        with open(path, encoding="utf-8") as fh:
            out[os.path.basename(path)] = fh.read()
    return out


def _outside_libraries(sources):
    """Every library imported anywhere, inside functions too, that has to be installed."""
    own, wanted = {name[:-3] for name in sources}, set()
    for text in sources.values():
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Import):
                wanted |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and not node.level:
                wanted.add(node.module.split(".")[0])
    return wanted - own - HOST_MODULES - set(sys.stdlib_module_names)


def _never_called(sources, xml):
    """Functions nothing names outside their own body: not the code, not a callback in the XML."""
    trees, named = {name: ast.parse(text) for name, text in sources.items()}, {}
    for tree in trees.values():
        for node in ast.walk(tree):
            word = (node.id if isinstance(node, ast.Name) else
                    node.attr if isinstance(node, ast.Attribute) else
                    node.name if isinstance(node, ast.alias) else
                    node.value if isinstance(node, ast.Constant) else None)
            if isinstance(word, str):
                named.setdefault(word, set()).add(id(node))
    markup = re.sub(r"<!--.*?-->", "", " ".join(xml.values()), flags=re.S)
    in_xml, left = set(re.findall(r'(?:<CallbackMethod>\s*|\bmethod=")(\w+)', markup)), set()
    for name, tree in trees.items():
        if name in SHARED_FILES:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if node.name.startswith("__") or node.name in INDIGO_CALLBACKS | in_xml:
                continue
            if not named.get(node.name, set()) - {id(inner) for inner in ast.walk(node)}:
                left.add(f"{name}: {node.name}")
    return left


def test_the_plugin_needs_no_library():
    """If it ever does, name the library in requirements.txt and change this test.

    An import with nothing to install it works on a Mac that happens to have the
    library and fails on everybody else's.
    """
    assert _outside_libraries(_read("*.py")) == set()
    assert not os.path.exists(os.path.join(SERVER_PLUGIN, "requirements.txt"))


def test_every_function_is_called_by_something():
    """If Indigo calls it by name, add it to INDIGO_CALLBACKS. Otherwise take it out."""
    assert _never_called(_read("*.py"), _read("*.xml")) == set()


def test_the_library_check_sees_an_import_inside_a_function():
    sources = {"a.py": "import os\nimport b\ndef f():\n    import openpyxl.cell\n",
               "b.py": "from xlrd.book import open_workbook\nfrom . import a\nimport indigo\n"}
    assert _outside_libraries(sources) == {"openpyxl", "xlrd"}


def test_the_leftover_check_sees_a_function_only_it_calls():
    sources = {"a.py": "def used():\n    pass\n\ndef left(n):\n    return left(n - 1)\n\nused()\n",
               "b.py": "def from_the_menu():\n    pass\n\ndef off_the_menu():\n    pass\n\n"
                       "def only_an_id():\n    pass\n\ndef by_name():\n    pass\n\ngetattr(a, 'by_name')\n"}
    xml = {"MenuItems.xml": '<MenuItem id="only_an_id"><CallbackMethod>from_the_menu</CallbackMethod></MenuItem>\n'
                            "<!-- <CallbackMethod>off_the_menu</CallbackMethod>\n-->"}
    assert _never_called(sources, xml) == {"a.py: left", "b.py: off_the_menu", "b.py: only_an_id"}
