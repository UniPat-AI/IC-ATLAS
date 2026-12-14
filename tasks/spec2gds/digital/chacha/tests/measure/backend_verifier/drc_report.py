"""Validate the native KLayout DRC report structure before counting items.

This reader supports the untagged report format emitted by the pinned DRC deck.
It checks report integrity; successful execution and rule coverage of the deck
remain the caller's responsibility.
"""

import hashlib
from collections import defaultdict, deque
from pathlib import Path
import re
import xml.etree.ElementTree as ET


ROOT_FIELDS = frozenset(("description", "original-file", "generator", "top-cell",
                         "tags", "categories", "cells", "items"))
ITEM_FIELDS = frozenset(("tags", "category", "cell", "visited", "multiplicity",
                         "comment", "image", "values"))


class _NoDoctype(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise ValueError("DRC report DTDs are unsupported")


def _node(node):
    if not isinstance(node.tag, str) or node.attrib or (node.tail or "").strip():
        raise ValueError("unexpected DRC XML attributes, markup, or mixed content")


def _children(node, required):
    _node(node)
    if (node.text or "").strip():
        raise ValueError("unexpected DRC container text")
    result = {}
    for child in node:
        _node(child)
        if child.tag not in required or child.tag in result:
            raise ValueError("unknown or duplicate DRC element: " + str(child.tag))
        result[child.tag] = child
    if set(result) != set(required):
        raise ValueError("missing DRC elements in " + node.tag)
    return result


def _collection(node, tag):
    _node(node)
    if (node.text or "").strip():
        raise ValueError("unexpected DRC collection text")
    for child in node:
        _node(child)
        if child.tag != tag:
            raise ValueError("unknown nested DRC element: " + str(child.tag))
    return list(node)


def _scalar(node, nonempty=False):
    _node(node)
    if len(node):
        raise ValueError("nested structure in DRC scalar: " + node.tag)
    value = node.text or ""
    if nonempty and not value.strip():
        raise ValueError("empty DRC scalar: " + node.tag)
    return value


def _category_path(value):
    """Decode KLayout's dot-separated names with single-quoted segments."""
    result = []
    index = 0
    while index < len(value):
        part = []
        if value[index] == "'":
            index += 1
            while index < len(value) and value[index] != "'":
                if value[index] == "\\":
                    index += 1
                    if index == len(value):
                        raise ValueError("incomplete DRC category escape")
                part.append(value[index])
                index += 1
            if index == len(value):
                raise ValueError("unterminated DRC category quote")
            index += 1
        else:
            while index < len(value) and value[index] != ".":
                if value[index].isspace() or value[index] in "'\\":
                    raise ValueError("invalid unquoted DRC category name")
                part.append(value[index])
                index += 1
        if not part:
            raise ValueError("empty DRC category path segment")
        result.append("".join(part))
        if index < len(value):
            if value[index] != "." or index + 1 == len(value):
                raise ValueError("invalid DRC category separator")
            index += 1
    if not result:
        raise ValueError("empty DRC category reference")
    return tuple(result)


def validate_drc_report(path, expected_top):
    """Return a complete verdict, or raise ValueError for ambiguous reports."""
    try:
        raw = Path(path).read_bytes()
    except OSError as error:
        raise ValueError("unreadable or incomplete DRC report") from error
    return validate_drc_report_bytes(raw, expected_top)


def validate_drc_report_bytes(raw, expected_top):
    """Validate an authenticated archive member without recreating old paths."""
    if not isinstance(expected_top, str) or not expected_top:
        raise ValueError("expected DRC top is required")
    try:
        parser = ET.XMLParser(target=_NoDoctype(insert_comments=True, insert_pis=True))
        root = ET.fromstring(raw, parser=parser)
    except (OSError, ET.ParseError) as error:
        raise ValueError("unreadable or incomplete DRC report") from error
    if root.tag != "report-database":
        raise ValueError("unexpected DRC report root")
    fields = _children(root, ROOT_FIELDS)
    for name in ("description", "original-file", "generator"):
        _scalar(fields[name])
    if _scalar(fields["top-cell"], True) != expected_top:
        raise ValueError("DRC report top mismatch")
    if _scalar(fields["tags"]).strip():
        raise ValueError("tagged DRC reports are unsupported")

    categories = set()

    def visit_categories(container, parent=()):
        if len(parent) > 64:
            raise ValueError("DRC category nesting exceeds supported depth")
        for category in _collection(container, "category"):
            row = _children(category, {"name", "description", "categories"})
            name = _scalar(row["name"], True)
            _scalar(row["description"])
            full = parent + (name,)
            if full in categories:
                raise ValueError("duplicate DRC category path")
            categories.add(full)
            visit_categories(row["categories"], full)

    visit_categories(fields["categories"])
    if not categories:
        raise ValueError("DRC report contains no rule categories")

    cells = {}
    for cell in _collection(fields["cells"], "cell"):
        row = _children(cell, {"name", "variant", "layout-name", "references"})
        name, variant = _scalar(row["name"], True), _scalar(row["variant"])
        _scalar(row["layout-name"])
        qualified = name + (":" + variant if variant else "")
        if qualified in cells:
            raise ValueError("duplicate or ambiguous DRC cell")
        parents = []
        for reference in _collection(row["references"], "ref"):
            ref = _children(reference, {"parent", "trans"})
            parents.append(_scalar(ref["parent"], True))
            _scalar(ref["trans"], True)
        cells[qualified] = parents
    for name, parents in cells.items():
        if any(parent not in cells or parent == name for parent in parents):
            raise ValueError("invalid DRC cell parent reference")
    remaining = {name: len(set(parents)) for name, parents in cells.items()}
    children = defaultdict(set)
    for name, parents in cells.items():
        for parent in parents:
            children[parent].add(name)
    ready = deque(name for name, count in remaining.items() if count == 0)
    visited = 0
    while ready:
        parent = ready.popleft()
        visited += 1
        for child in children[parent]:
            remaining[child] -= 1
            if remaining[child] == 0:
                ready.append(child)
    if visited != len(cells):
        raise ValueError("cyclic DRC cell references")

    items = _collection(fields["items"], "item")
    value_count = multiplicity_sum = 0
    for item in items:
        row = _children(item, ITEM_FIELDS)
        if _scalar(row["tags"]).strip():
            raise ValueError("tagged DRC items are unsupported")
        if _category_path(_scalar(row["category"], True)) not in categories:
            raise ValueError("unknown DRC item category")
        if _scalar(row["cell"], True) not in cells:
            raise ValueError("unknown DRC item cell")
        if _scalar(row["visited"]) not in ("true", "false"):
            raise ValueError("invalid DRC visited value")
        multiplicity = _scalar(row["multiplicity"])
        if not re.fullmatch(r"[1-9][0-9]*", multiplicity):
            raise ValueError("invalid DRC item multiplicity")
        multiplicity_sum += int(multiplicity)
        _scalar(row["comment"])
        _scalar(row["image"])
        values = _collection(row["values"], "value")
        if not values:
            raise ValueError("DRC violation has no values")
        for value in values:
            _scalar(value, True)
        value_count += len(values)
    if expected_top not in cells or cells[expected_top]:
        raise ValueError("declared DRC top is absent or not a root cell")
    return {"passed": not items, "complete": True, "item_count": len(items),
            "value_count": value_count, "multiplicity_sum": multiplicity_sum,
            "category_count": len(categories), "cell_count": len(cells),
            "top": expected_top, "report_sha256": hashlib.sha256(raw).hexdigest()}
