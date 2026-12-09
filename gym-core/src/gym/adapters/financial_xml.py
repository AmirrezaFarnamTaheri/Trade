"""Bounded XML tree, without DTDs, declared entities, network or file resolution."""
from dataclasses import dataclass, field
from xml.parsers import expat

MAX_BYTES = 2_000_000
MAX_ELEMENTS = 20_000
MAX_DEPTH = 32
MAX_TEXT = 600_000
MAX_NAMESPACES = 128


@dataclass
class Node:
    name: str
    attributes: dict
    namespaces: dict
    ordinal: int
    children: list = field(default_factory=list)
    chunks: list = field(default_factory=list)
    text_length: int = 0

    @property
    def text(self):
        return "".join(self.chunks).strip()


def expanded(value):
    return "{" + value if "}" in value else value


class _Tree:
    def __init__(self):
        self.stack, self.pending = [], {}
        self.root, self.count, self.namespace_count = None, 0, 0

    def namespace(self, prefix, uri):
        self.namespace_count += 1
        if self.namespace_count > MAX_NAMESPACES or len(uri or "") > 512:
            raise ValueError("XML namespace resource limit")
        self.pending[prefix or ""] = uri or ""

    def start(self, name, attributes):
        self.count += 1
        if self.count > MAX_ELEMENTS or len(self.stack) >= MAX_DEPTH:
            raise ValueError("XML element/depth resource limit")
        if len(name) > 512 or len(attributes) > 24 or any(len(k) > 512 or len(v) > 1024 for k, v in attributes.items()):
            raise ValueError("XML name/attribute resource limit")
        namespaces = dict(self.stack[-1].namespaces) if self.stack else {}
        namespaces.update(self.pending)
        self.pending.clear()
        node = Node(expanded(name), {expanded(k): v for k, v in attributes.items()}, namespaces, self.count)
        if self.stack:
            self.stack[-1].children.append(node)
        else:
            self.root = node
        self.stack.append(node)

    def end(self, _name):
        self.stack.pop()

    def characters(self, value):
        if not self.stack:
            return
        node = self.stack[-1]
        node.text_length += len(value)
        if node.text_length > MAX_TEXT:
            raise ValueError("XML text resource limit")
        node.chunks.append(value)


def _forbidden(*_args):
    raise ValueError("DTD, declared/external entities and processing instructions are forbidden")


def _declaration(version, encoding, _standalone):
    if version != "1.0" or (encoding is not None and encoding.lower() not in ("utf-8", "utf8")):
        raise ValueError("the bounded profile requires XML 1.0 and UTF-8 encoding")


def parse_xml(xml):
    if type(xml) is not str or not xml or len(xml) > MAX_BYTES:
        raise ValueError("XML requires a nonempty bounded UTF-8 string")
    try:
        encoded = xml.encode("utf-8")
    except UnicodeError:
        raise ValueError("invalid Unicode XML") from None
    if len(encoded) > MAX_BYTES or "\x00" in xml:
        raise ValueError("XML byte/encoding resource limit")
    parser = expat.ParserCreate(encoding="UTF-8", namespace_separator="}")
    parser.buffer_text = True
    tree = _Tree()
    parser.StartNamespaceDeclHandler = tree.namespace
    parser.StartElementHandler = tree.start
    parser.EndElementHandler = tree.end
    parser.CharacterDataHandler = tree.characters
    parser.StartDoctypeDeclHandler = _forbidden
    parser.EntityDeclHandler = _forbidden
    parser.ExternalEntityRefHandler = _forbidden
    parser.ProcessingInstructionHandler = _forbidden
    parser.XmlDeclHandler = _declaration
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    try:
        parser.Parse(encoded, True)
    except expat.ExpatError as error:
        raise ValueError(f"malformed XML at line {error.lineno}, column {error.offset}") from None
    return tree.root
