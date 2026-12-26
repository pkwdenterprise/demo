"""Every payload is untrusted: no entities, no DTDs, no network, bounded size."""
from lxml import etree

MAX_BYTES = 5_000_000


class UnsafeXML(ValueError):
    pass


def parse(data: bytes | str) -> etree._Element:
    raw = data.encode() if isinstance(data, str) else data
    if len(raw) > MAX_BYTES:
        raise UnsafeXML("payload is too large")
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)
    root = etree.fromstring(raw, parser)
    if root.getroottree().docinfo.doctype:
        raise UnsafeXML("DOCTYPE is not allowed")
    return root


def load_schema(path) -> etree.XMLSchema:
    return etree.XMLSchema(etree.parse(str(path)))
