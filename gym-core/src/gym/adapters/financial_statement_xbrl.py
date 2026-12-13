"""A no-network standalone XBRL numeric subset reader, not a DTS validator."""
import re
from collections import Counter
from hashlib import sha256

from ..domain.financial_statements import (
    FOOTNOTE_PROFILE,
    ISO4217,
    LINK,
    MONEY_UNITS,
    PROFILE,
    XBRLDI,
    XBRLI,
    XLINK,
    XSI,
    accuracy,
    calendar_boundary,
    canonical,
    number,
    text,
    token,
)
from ..domain.strategy import digest
from .financial_xml import parse_xml


class _UnsupportedContext(ValueError):
    """A visible quarantined context; never eligible for accounting selection."""


def _tag(namespace, name):
    return "{" + namespace + "}" + name


def _attributes(node, allowed, required=()):
    if not set(required) <= set(node.attributes) or set(node.attributes) - set(allowed):
        raise ValueError(f"unsupported or missing attributes on {node.name}")


def _leaf(node):
    if node.children:
        raise ValueError("nested fact/tuple or mixed-content semantics are unsupported")
    return node.text


def _one(node, namespace, name):
    matches = [child for child in node.children if child.name == _tag(namespace, name)]
    if len(matches) != 1:
        raise ValueError(f"requires exactly one {name}")
    return matches[0]


def _only(node, names):
    if node.text or any(child.name not in names for child in node.children):
        raise ValueError(f"unsupported content in {node.name}")


def _qname(value, node):
    text(value, "QName", 256)
    if not re.fullmatch(r"(?:[A-Za-z_][A-Za-z0-9_.-]*:)?[A-Za-z_][A-Za-z0-9_.-]*", value):
        raise ValueError("invalid QName")
    prefix, local = value.split(":", 1) if ":" in value else ("", value)
    namespace = node.namespaces.get(prefix)
    if not namespace:
        raise ValueError("unbound QName prefix")
    return _tag(namespace, local)


def _dimensions(entity):
    segments = [child for child in entity.children if child.name == _tag(XBRLI, "segment")]
    if len(segments) > 1:
        raise ValueError("duplicate entity segment")
    result = {}
    for segment in segments:
        _attributes(segment, ())
        if any(child.name == _tag(XBRLDI, "typedMember") for child in segment.children):
            raise _UnsupportedContext("typed dimensions require a qualified taxonomy-aware adapter")
        _only(segment, {_tag(XBRLDI, "explicitMember")})
        for member in segment.children:
            _attributes(member, ("dimension",), ("dimension",))
            axis = _qname(member.attributes["dimension"], member)
            if axis in result or len(result) >= 16:
                raise ValueError("duplicate or excessive dimensions")
            result[axis] = _qname(_leaf(member), member)
    return result


def _period(node):
    _attributes(node, ())
    allowed = {_tag(XBRLI, key) for key in ("instant", "startDate", "endDate")}
    _only(node, allowed)
    for child in node.children:
        _attributes(child, ())
    if len(node.children) == 1 and node.children[0].name == _tag(XBRLI, "instant"):
        start = end = _leaf(node.children[0])
        basis = "INSTANT"
    elif len(node.children) == 2:
        start = _leaf(_one(node, XBRLI, "startDate"))
        end = _leaf(_one(node, XBRLI, "endDate"))
        basis = "DURATION"
    else:
        raise ValueError("unsupported or ambiguous XBRL period")
    begin = calendar_boundary(start, end=basis == "INSTANT")
    finish = calendar_boundary(end, end=True)
    if basis == "DURATION" and begin >= finish:
        raise ValueError("non-positive duration")
    return {"basis": basis, "start": start, "end": end,
            "start_boundary": begin, "end_boundary": finish, "timezone": "UNSPECIFIED_CALENDAR"}


def _context(node):
    _attributes(node, ("id",), ("id",))
    _only(node, {_tag(XBRLI, "entity"), _tag(XBRLI, "period")})
    entity = _one(node, XBRLI, "entity")
    _attributes(entity, ())
    _only(entity, {_tag(XBRLI, "identifier"), _tag(XBRLI, "segment")})
    identifier = _one(entity, XBRLI, "identifier")
    _attributes(identifier, ("scheme",), ("scheme",))
    result = {"entity": {"scheme": text(identifier.attributes["scheme"], "entity scheme"),
                         "identifier": text(_leaf(identifier), "entity identifier")},
              **_period(_one(node, XBRLI, "period")), "dimensions": _dimensions(entity)}
    return {"id": token(node.attributes["id"]), **result, "semantic_id": digest(result), "status": "SUPPORTED"}


def _unit(node):
    _attributes(node, ("id",), ("id",))
    identifier = token(node.attributes["id"])
    if node.text or len(node.children) != 1 or node.children[0].name != _tag(XBRLI, "measure"):
        return {"id": identifier, "kind": "UNSUPPORTED", "unit": None,
                "reason": "compound/fraction units are outside this numeric profile"}
    measure = node.children[0]
    _attributes(measure, ())
    qname = _qname(_leaf(measure), measure)
    currency = qname.removeprefix("{" + ISO4217 + "}")
    if qname.startswith("{" + ISO4217 + "}") and currency in MONEY_UNITS:
        kind, unit = "MONEY", currency
    elif qname in (_tag(XBRLI, "shares"), _tag(XBRLI, "pure")):
        kind, unit = ("SHARES", "shares") if qname.endswith("}shares") else ("RATIO", "dimensionless")
    else:
        kind, unit = "UNSUPPORTED", None
    return {"id": identifier, "kind": kind, "unit": unit, "measure": qname}


def _fact(node, contexts, units):
    allowed = ("contextRef", "unitRef", "decimals", "id", _tag(XSI, "nil"),
               "{http://www.w3.org/XML/1998/namespace}lang")
    _attributes(node, allowed, ("contextRef",))
    context_id = node.attributes["contextRef"]
    if context_id not in contexts:
        raise ValueError("dangling fact context reference")
    value = _leaf(node)
    identifier = node.attributes.get("id")
    if identifier is not None:
        token(identifier, "fact id")
    result = {"id": identifier or f"xml-element:{node.ordinal}", "concept": node.name,
              "context_id": context_id, "unit_id": node.attributes.get("unitRef"),
              "locator": f"xml-element-ordinal={node.ordinal};id={identifier or 'absent'};contextRef={context_id}",
              "element_ordinal": node.ordinal, "scale": 0}
    nil = node.attributes.get(_tag(XSI, "nil"), "false")
    if nil not in ("true", "false", "1", "0"):
        raise ValueError("invalid nil flag")
    if nil in ("true", "1"):
        if value:
            raise ValueError("nil fact cannot contain a value")
        return {**result, "status": "NIL", "value": None}
    if result["unit_id"] is None:
        if "decimals" in node.attributes:
            raise ValueError("numeric accuracy without an explicit unit")
        return {**result, "status": "NONNUMERIC_UNREVIEWED", "value": None,
                "text_sha256": sha256(value.encode()).hexdigest(), "text_characters": len(value)}
    if result["unit_id"] not in units:
        raise ValueError("dangling fact unit reference")
    decimals = accuracy(node.attributes.get("decimals"))
    unit = units[result["unit_id"]]
    status = "NUMERIC" if unit["kind"] != "UNSUPPORTED" else "UNSUPPORTED_UNIT"
    if contexts[context_id]["status"] != "SUPPORTED":
        status = "UNSUPPORTED_CONTEXT"
    return {**result, "status": status,
            "value": canonical(number(value)), "decimals": decimals, "measure": dict(unit)}


def _collect_definitions(root):
    contexts, units, schema_refs = {}, {}, []
    identifiers = set()
    for node in root.children:
        identifier = node.attributes.get("id")
        if identifier is not None:
            if identifier in identifiers:
                raise ValueError("duplicate XML id")
            identifiers.add(identifier)
        if node.name == _tag(XBRLI, "context"):
            try:
                item = _context(node)
            except _UnsupportedContext as error:
                item = {"id": token(node.attributes["id"]), "status": "UNSUPPORTED_CONTEXT", "reason": str(error)}
            contexts[item["id"]] = item
        elif node.name == _tag(XBRLI, "unit"):
            item = _unit(node)
            units[item["id"]] = item
        elif node.name == _tag(LINK, "schemaRef"):
            _attributes(node, (_tag(XLINK, "href"), _tag(XLINK, "type")), (_tag(XLINK, "href"), _tag(XLINK, "type")))
            if _leaf(node) or node.attributes[_tag(XLINK, "type")] != "simple":
                raise ValueError("invalid schema reference")
            schema_refs.append(text(node.attributes[_tag(XLINK, "href")], "schema reference", 1024))
    if len(contexts) > 1024 or len(units) > 128 or len(schema_refs) > 16:
        raise ValueError("XBRL definition resource limit")
    return contexts, units, schema_refs



_STANDARD_ROLE = "http://www.xbrl.org/2003/role/"
_FACT_FOOTNOTE = "http://www.xbrl.org/2003/arcrole/fact-footnote"
_LANG = "{http://www.w3.org/XML/1998/namespace}lang"


def _xlink(node, key):
    return node.attributes.get(_tag(XLINK, key))


def _link_attributes(node, kind, names, extra=()):
    keys = tuple(_tag(XLINK, key) for key in ("type", *names))
    _attributes(node, (*keys, *extra), keys)
    if _xlink(node, "type") != kind:
        raise ValueError("unsupported XLink type")


def _footnote_locator(node, facts, xml_ids):
    _link_attributes(node, "locator", ("href", "label"))
    if _leaf(node):
        raise ValueError("locator must be empty")
    href = _xlink(node, "href")
    if not href.startswith("#"):
        raise ValueError("only local fact fragments are supported")
    fact_id = token(href[1:], "fact fragment")
    if fact_id not in facts or xml_ids[fact_id] != 1:
        raise ValueError("missing or ambiguous local fact fragment")
    fact = facts[fact_id]
    if fact["status"] != "NUMERIC":
        raise ValueError("footnote target must be a supported numeric fact")
    return token(_xlink(node, "label")), fact


def _footnote_resource(node):
    _link_attributes(node, "resource", ("label", "role"), (_LANG, "id"))
    if _xlink(node, "role") != _STANDARD_ROLE + "footnote":
        raise ValueError("unsupported footnote resource role")
    language = node.attributes.get(_LANG, "")
    if not re.fullmatch(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8}){0,4}", language):
        raise ValueError("explicit bounded footnote language required")
    value = _leaf(node)
    if not 1 <= len(value) <= 2000:
        raise ValueError("plain text footnote exceeds native evidence bound or is empty")
    return token(_xlink(node, "label")), {"resource_ordinal": node.ordinal, "language": language,
        "text": value, "text_characters": len(value), "text_sha256": sha256(value.encode("utf-8")).hexdigest(),
        "text_representation": "XML_DECODED_TRIMMED_TEXT"}


def _footnote_arc(node):
    _link_attributes(node, "arc", ("arcrole", "from", "to"))
    if _xlink(node, "arcrole") != _FACT_FOOTNOTE or _leaf(node):
        raise ValueError("unsupported footnote arc role or content")
    return token(_xlink(node, "from")), token(_xlink(node, "to")), node.ordinal


def _footnote_children(link, facts, xml_ids):
    locators, resources, arcs, labels = {}, {}, [], set()
    for child in link.children:
        if child.name == _tag(LINK, "loc"):
            label, row = _footnote_locator(child, facts, xml_ids)
            target = locators
        elif child.name == _tag(LINK, "footnote"):
            label, row = _footnote_resource(child)
            target = resources
        elif child.name == _tag(LINK, "footnoteArc"):
            arcs.append(_footnote_arc(child))
            continue
        else:
            raise ValueError("unsupported footnote link child")
        if label in labels:
            raise ValueError("ambiguous XLink label")
        labels.add(label)
        target[label] = row
    return locators, resources, arcs


def _footnote_link(link, facts, xml_ids):
    _link_attributes(link, "extended", ("role",))
    if _xlink(link, "role") != _STANDARD_ROLE + "link" or link.text or not 1 <= len(link.children) <= 192:
        raise ValueError("unsupported or oversized extended footnote link")
    locators, resources, arcs = _footnote_children(link, facts, xml_ids)
    pairs = {(left, right) for left, right, _ in arcs}
    if not arcs or len(arcs) != len(pairs) or len(arcs) > 64:
        raise ValueError("missing, excessive or duplicate fact-footnote arcs")
    if {left for left, _ in pairs} != set(locators) or {right for _, right in pairs} != set(resources):
        raise ValueError("orphaned or wrongly directed fact-footnote arc")
    result = []
    for left, right, arc in arcs:
        fact = locators[left]
        result.append({**resources[right], "link_ordinal": link.ordinal, "arc_ordinal": arc,
            "fact_id": fact["id"], "fact_ordinal": fact["element_ordinal"], "context_id": fact["context_id"],
            "fact_locator": fact["locator"], "status": "LINKED_PLAIN_TEXT_REVIEW_REQUIRED"})
    if len({(row["fact_id"], row["resource_ordinal"]) for row in result}) != len(result):
        raise ValueError("duplicate fact-footnote association")
    return result


def _document_ids(root):
    stack, counts = [root], Counter()
    while stack:
        node = stack.pop()
        for name in ("id", "{http://www.w3.org/XML/1998/namespace}id"):
            if name in node.attributes:
                counts[node.attributes[name]] += 1
        stack.extend(node.children)
    return counts


def _footnote_inventory(root, facts, links):
    if len(links) > 64:
        return [], [{"element_ordinal": root.ordinal, "status": "FOOTNOTE_LINK_UNSUPPORTED",
                     "reason": "footnote link count exceeds profile bound"}]
    by_id, xml_ids = {row["id"]: row for row in facts}, _document_ids(root)
    notes, withheld = [], []
    for link in links:
        try:
            rows = _footnote_link(link, by_id, xml_ids)
            if len(notes) + len(rows) > 256:
                raise ValueError("document footnote association budget exceeded")
        except ValueError as error:
            withheld.append({"element_ordinal": link.ordinal, "status": "FOOTNOTE_LINK_UNSUPPORTED",
                             "reason": str(error)})
        else:
            notes.extend(rows)
    return notes, withheld

def parse_instance(xml, *, include_footnotes=False):
    """Inspect only supplied bytes. References are never dereferenced.

    Non-numeric/footnote material is retained by locator/hash or explicitly listed
    as unreviewed. Callers must not construe numeric extraction as full review.
    """
    root = parse_xml(xml)
    if root.name != _tag(XBRLI, "xbrl"):
        raise ValueError("only standalone XBRL instances are supported; Inline XBRL/HTML require a qualified adapter")
    _attributes(root, ("{http://www.w3.org/XML/1998/namespace}lang", _tag(XSI, "schemaLocation")))
    if root.text:
        raise ValueError("unexpected root mixed content")
    contexts, units, schemas = _collect_definitions(root)
    facts, unreviewed_links, links = [], [], []
    structural = {_tag(XBRLI, "context"), _tag(XBRLI, "unit"), _tag(LINK, "schemaRef")}
    for node in root.children:
        if node.name in structural:
            continue
        if node.name == _tag(LINK, "footnoteLink"):
            links.append(node)
            unreviewed_links.append({"element_ordinal": node.ordinal, "status": "FOOTNOTE_LINK_UNREVIEWED"})
        else:
            facts.append(_fact(node, contexts, units))
    if not facts or len(facts) > 10000:
        raise ValueError("instance must contain 1..10000 facts")
    result = {"profile": PROFILE, "document_sha256": sha256(xml.encode("utf-8")).hexdigest(),
            "contexts": contexts, "units": units, "facts": facts,
            "schema_refs_not_loaded": schemas, "unreviewed_links": unreviewed_links,
            "dts_validated": False, "network_accessed": False,
            "document_semantics_fully_reviewed": False}
    if include_footnotes:
        notes, withheld = _footnote_inventory(root, facts, links)
        result.update(profile=FOOTNOTE_PROFILE, footnotes=notes, unreviewed_links=withheld)
    return result
