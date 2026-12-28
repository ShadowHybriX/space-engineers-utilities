import bpy
import os
import re

import xml.etree.ElementTree as ET
import xml.dom.minidom

from ..seut_errors  import seut_report


def get_relevant_sbc(path_in: str, sbc_type: str, container_name: str, subtype_id: str) -> list:
    """Returns the relevant element of an existing entry, if found."""

    last_sbc = []
    for path, subdirs, files in os.walk(path_in):
        for name in files:
            if path == path_in:
                continue
            if not name.endswith(".sbc"):
                continue
            with open(os.path.join(path, name)) as f:
                lines = f.read()
                if f'<{sbc_type}>' in lines:
                    entries_start = lines.find(f'<{sbc_type}>') + len(f'<{sbc_type}>')
                    entries_end = lines.find(f'</{sbc_type}>')
                    entries = lines[entries_start:entries_end]
                    last_sbc =  [os.path.join(path, name), lines]

                    if f'<SubtypeId>{subtype_id}</SubtypeId>' in entries:
                        start = entries.find(f'<SubtypeId>{subtype_id}</SubtypeId>')
                        start = entries[:start].rfind(f'<{container_name}')
                        end = (
                            start
                            + entries[start:].find(f'</{container_name}>')
                            + len(f'</{container_name}>')
                        )
                        return [os.path.join(path, name), lines, entries_start + start, entries_start + end]

    if last_sbc != []:
        return [last_sbc[0], last_sbc[1], None, None]
    else:
        return [None, None, None, None]


def update_add_subelement(parent, name: str, value=None, update=False, lines=None):
    """Depending on the input either updates or creates a subelement."""

    if update:
        return update_subelement(lines, name, value)
    else:
        return add_subelement(parent, name, value)


def add_subelement(parent, name: str, value=None):
    """Adds a subelement to XML definition."""

    ignore_dupes = ['MountPoint', 'Model']

    if not name in ignore_dupes:
        for elem in parent:
            if elem.tag == name:
                if value is not None:
                    elem.text = str(value)
                    return elem
                else:
                    return elem

    if value is None:
        return ET.SubElement(parent, name)
    else:
        subelement = ET.SubElement(parent, name)
        subelement.text = str(value)
        return subelement


def update_subelement(lines: str, name: str, value, attrib: str = None) -> str:
    """Updates an existing subelements to a new value."""

    entry = get_subelement(lines, name, attrib)

    if attrib is not None:
        entry_updated = f"<{name} name=\"{attrib}\">{str(value)}</{name}>"
    else:
        entry_updated = f"<{name}>{str(value)}</{name}>"

    return lines.replace(str(entry), str(entry_updated))


def update_add_optional_subelement(parent, name: str, value, update_sbc: bool, lines: str) -> str:
    """Updates or adds an optional subelement depending on the parameters given."""

    if update_sbc:
        if get_subelement(lines, name) == -1:
            return lines.replace('</Definition>', '<' + name + '>' + str(value) + '</' + name + '>\n</Definition>')
        else:
            return update_subelement(lines, name, str(value))
    else:
        return add_subelement(parent, name, str(value))


def get_subelement(lines: str, name: str, attrib: str = None):
    """Returns the specified subelement. -1 if not found."""

    if attrib is not None and f"<{name} name=\"{attrib}\">" in lines:
        start = lines.find(f"<{name} name=\"{attrib}\">")
        end = start + lines[start:].find(f"</{name}>") + len(f"</{name}>")
        return lines[start:end]

    elif f"<{name}>" in lines:
        start = lines.find(f"<{name}>")
        end = start + lines[start:].find(f"</{name}>") + len(f"</{name}>")
        return lines[start:end]

    elif f"<{name} " in lines:
        start = lines.find(f"<{name} ")
        end = start + lines[start:].find('/>') + 2
        return lines[start:end]

    else:
        return -1


def update_add_attrib(element, name: str, value=None, update=False, lines=None):
    """Depending on the input either updates or creates an attribute."""

    if update:
        return update_attrib(lines, element, name, value)
    else:
        return add_attrib(element, name, value)


def add_attrib(element, name: str, value):
    """Adds an attribute to an element."""

    for elem in element:
        if elem.attrib == name:
            if value is not None:
                return elem.set(name, str(value))
            else:
                return elem

    return element.set(name, str(value))


def update_attrib(lines, element, name: str, value):
    """Adds an attribute to an element."""

    entry = get_subelement(lines, element)
    if entry == -1:
        seut_report(None, bpy.context, 'WARNING', False, 'W016', element)
        return lines

    attrib = get_attrib(entry, name)
    if attrib == -1:
        seut_report(None, bpy.context, 'WARNING', False, 'W017', name, element)
        return lines

    entry_updated = entry.replace(name + "=\"" + attrib + "\"", name + "=\"" + str(value) + "\"")

    return lines.replace(str(entry), entry_updated)


def get_attrib(entry: str, name: str):
    """Returns the specified attribute. -1 if not found."""

    if entry.find(name + "=\"") != -1:
        start = entry.find(name + "=\"") + len(name) + 2
        end = start + entry[start:].find("\"")
        return entry[start:end]
    else:
        return -1


def convert_back_xml(element, name: str, lines_entry: str, definition_type: str = 'Definition') -> str:
    """Converts a temp xml entry back and replaces it inside the larger xml entry."""

    entry = ET.tostring(element, 'utf-8')
    entry = xml.dom.minidom.parseString(entry).toprettyxml()
    entry = entry[entry.find("\n") + 1:]

    start = lines_entry.find('<' + name + '>')

    if start == -1:
        start = lines_entry.find(f"</{definition_type}>")
        return lines_entry[:start] + entry + lines_entry[start:]
    else:
        end = lines_entry.find('</' + name + '>') + len('</' + name + '>')
        return lines_entry.replace(lines_entry[start:end], entry)


def format_entry(lines: str, depth: int = 0) -> str:
    """Re-indents an xml entry. Several elements on one line stay on one line."""

    result = []
    in_comment = False

    for line in lines.splitlines():
        line = line.strip()
        if line == "":
            continue

        # Tags inside comments must not affect the indentation
        code = line
        if in_comment:
            code = code.split('-->', 1)[1] if '-->' in code else ''
            in_comment = '-->' not in line
        code = re.sub(r'<!--.*?-->', '', code)
        if '<!--' in code:
            code = code.split('<!--', 1)[0]
            in_comment = True

        closing = len(re.findall(r'</', code))
        opening = len(re.findall(r'<(?![/?!])', code)) - len(re.findall(r'/>', code))

        # A line that starts by closing elements is indented at the level it closes to
        leading = len(re.match(r'(?:</[^>]*>\s*)*', line).group(0).split('</')) - 1
        result.append("\t" * max(depth - leading, 0) + line)
        depth += opening - closing

    return "\n".join(result)
