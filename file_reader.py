"""Opens CSV and Word files and turns them into rows of cells. Also makes the sample files.

A table row becomes a row with several cells, a paragraph becomes a row with one cell.
"""
import csv
import io
import re
import struct

import docx
import olefile


def read_rows(name, data):
    """Rows of cells from the bytes of a .csv, .docx or .doc file."""
    if name.lower().endswith(".csv"):
        return csv_rows(data)
    if data[:2] == b"PK":  # every .docx is a zip file
        return docx_rows(data)
    return doc_rows(data)


def csv_rows(data):
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = data.decode("utf-16")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")
    lines = [line for line in text.splitlines() if line.strip()]
    # Excel uses ; instead of , in countries that write 0,7 for 0.7
    separator = max("\t;|,", key=lambda s: sum(s in line for line in lines))
    return list(csv.reader(io.StringIO(text), delimiter=separator))


def docx_rows(data):
    """Paragraphs and table rows of a .docx file, in the order of the page."""
    word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

    def text_of(element):
        text = ""
        for e in element.iter(word + "t", word + "tab", word + "br", word + "p"):
            text += e.text or "" if e.tag == word + "t" else "\t" if e.tag == word + "tab" else "\n"
        return text.strip()

    rows = []
    for e in docx.Document(io.BytesIO(data)).element.body.iter(word + "p", word + "tr", word + "tbl"):
        if e.tag == word + "tbl":
            rows.append([])  # an empty row marks the start of a table
        elif e.tag == word + "tr":
            rows.append([text_of(cell).replace("\n", " ") for cell in e.iterchildren(word + "tc")])
        elif next(e.iterancestors(word + "tc"), None) is None:
            rows += [line.split("\t") for line in text_of(e).split("\n")]
    return rows


def doc_rows(data):
    """Text of an old Word file (.doc, Word 97-2003), which stores its text in pieces."""
    with olefile.OleFileIO(io.BytesIO(data)) as file:
        main = file.openstream("WordDocument").read()
        flags, = struct.unpack_from("<H", main, 0x0A)
        if flags & 0x0100:
            raise ValueError("The file is protected with a password")
        length, = struct.unpack_from("<i", main, 0x4C)
        start, size = struct.unpack_from("<iI", main, 0x1A2)
        table = file.openstream("1Table" if flags & 0x0200 else "0Table").read()[start:start + size]

    position = 0
    while table[position] == 1:  # skip the formatting records
        position += 3 + struct.unpack_from("<H", table, position + 1)[0]
    size, = struct.unpack_from("<I", table, position + 1)
    pieces = table[position + 5:position + 5 + size]
    count = (size - 4) // 12
    ends = struct.unpack_from(f"<{count + 1}I", pieces)

    text = ""
    for i in range(count):
        offset, = struct.unpack_from("<I", pieces, 4 * (count + 1) + 8 * i + 2)
        letters = ends[i + 1] - ends[i]
        if offset & 0x40000000:  # one byte per letter
            offset = (offset & 0x3FFFFFFF) // 2
            text += main[offset:offset + letters].decode("cp1252", errors="replace")
        else:
            text += main[offset:offset + 2 * letters].decode("utf-16-le", errors="replace")

    text = re.sub(r"\x13[^\x14\x15]*\x14?|\x15", "", text[:length])  # links and other fields
    rows = []
    for line in re.split(r"[\r\n\x0b\x0c]", text):
        cells = line.split("\x07")  # \x07 ends a cell, and once more the row
        width = cells.index("") if "" in cells[:-1] else 0
        if width and all(c == "" for c in cells[width::width + 1]):
            rows += [[]] + [cells[i:i + width] for i in range(0, len(cells) - 1, width + 1)]
            rows.append([cells[-1]])
        else:
            rows += [c.split("\t") for c in cells]
    return rows


# ---------- Sample files ----------
SAMPLE = {"computers": 60, "computer_power": 150, "active_hours": 7, "idle_hours": 3, "sleep_power": 5,
          "routers": 8, "wifi_power": 15, "wifi_hours": 24, "mobile_data": 20, "emission_factor": 0.71}


def sample_csv(t):
    """A sample CSV file in the language of t(). The BOM makes Excel show every script correctly."""
    file = io.StringIO()
    writer = csv.writer(file, lineterminator="\r\n")
    writer.writerow([t("col_item"), t("col_value")])
    writer.writerows([t(field), value] for field, value in SAMPLE.items())
    writer.writerow([t("wifi_off_hours"), 8])
    writer.writerow([t("target"), 20])
    return file.getvalue().encode("utf-8-sig")


def sample_docx(t):
    """A sample Word file: today's values in a table, the plan in sentences."""
    document = docx.Document()
    document.add_heading(t("sample_title"), 0)
    document.add_heading(t("sample_now"), 1)
    table = document.add_table(rows=1, cols=2, style="Table Grid")
    for row in [(t("col_item"), t("col_value")), *((t(f), str(v)) for f, v in SAMPLE.items())]:
        cells = table.rows[0].cells if not table.rows[0].cells[0].text else table.add_row().cells
        cells[0].text, cells[1].text = row
    document.add_heading(t("sample_plan"), 1)
    for key in ("sample_plan_wifi", "sample_plan_sleep", "sample_plan_target"):
        document.add_paragraph(t(key), style="List Bullet")
    file = io.BytesIO()
    document.save(file)
    return file.getvalue()
