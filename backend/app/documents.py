import io
import json
import re
import textwrap
from pathlib import PurePosixPath
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED

from defusedxml.ElementTree import fromstring
from PyPDF2 import PdfReader

MAX_UPLOAD = 8 * 1024 * 1024
WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def file_text(filename, data):
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix not in {".txt", ".pdf", ".docx"}:
        raise ValueError("Formats acceptés : TXT, PDF et DOCX.")
    try:
        if suffix == ".txt":
            encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
            content = data.decode(encoding)
        elif suffix == ".pdf":
            if not data.startswith(b"%PDF-"):
                raise ValueError
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted or len(reader.pages) > 200:
                raise ValueError
            content = "\n".join(page.extract_text() or "" for page in reader.pages)
        else:
            with ZipFile(io.BytesIO(data)) as archive:
                info = archive.getinfo("word/document.xml")
                if info.file_size > MAX_UPLOAD or len(archive.infolist()) > 1500:
                    raise ValueError
                root = fromstring(archive.read(info))
            ns = {"w": WORD_NS}
            content = "\n".join("".join(t.text or "" for t in p.findall(".//w:t", ns))
                                for p in root.findall(".//w:p", ns))
    except Exception as exc:
        raise ValueError("Fichier illisible, chiffré ou format incorrect.") from exc
    content = content.strip()
    if len(content) > 150_000:
        raise ValueError("La transcription dépasse 150 000 caractères.")
    if not any(c.isalnum() for c in content) or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", content):
        raise ValueError("Aucun texte exploitable. Les PDF numérisés nécessitent une couche texte.")
    return content


def sections(m):
    yield "Résumé", [m["summary"]]
    for key, title in [("topics", "Sujets"), ("key_points", "Points importants"), ("blockers", "Blocages"), ("questions", "Questions à vérifier")]:
        yield title, m["sections"][key]
    yield "Participants", m["participants"]
    yield "Décisions", [" — ".join(filter(None, [d["text"], d["context"], ", ".join(d["participants"]), d["source"]])) for d in m["decisions"]]
    yield "Actions", [
        f'{t["description"]} — {t["owner"] or "Non spécifié"} · {t["deadline"] or "Non spécifié"} · {t["priority"]} · {t["status"]}'
        + (f' — Source : {t["source"]}' if t["source"] else "") for t in m["tasks"]
    ]


def content_rows(m):
    status = "Compte rendu validé" if m["status"] == "validated" else "Compte rendu provisoire"
    yield "AI MEETING ASSISTANT", 11
    yield m["title"], 22
    yield f'{m["meeting_date"]}  |  {status}', 11
    for heading, values in sections(m):
        yield heading, 14
        for value in values or ["—"]:
            yield value, 10


def word(m):
    paragraphs = []
    for value, size in content_rows(m):
        for line in value.splitlines() or [""]:
            paragraphs.append(f'<w:p><w:r><w:rPr><w:sz w:val="{size*2}"/><w:color w:val="00665D"/></w:rPr><w:t xml:space="preserve">{escape(line)}</w:t></w:r></w:p>')
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        archive.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        archive.writestr("word/document.xml", f'<w:document xmlns:w="{WORD_NS}"><w:body>{"".join(paragraphs)}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr></w:body></w:document>')
    return buffer.getvalue()


def pdf(m):
    pages, lines, y = [], [], 750
    for value, size in content_rows(m):
        if size >= 14:
            y -= 9
        for paragraph in value.splitlines() or [""]:
            for line in textwrap.wrap(paragraph, width=int(800/size)) or [" "]:
                if y < 60 or (size >= 14 and y < 96):
                    pages.append(lines)
                    lines, y = [], 750
                clean = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                color = "0 .38 .33" if size >= 14 else ".09 .15 .22"
                lines.append(f"BT /F1 {size} Tf {color} rg 51 {y} Td ({clean}) Tj ET\n")
                y -= size + 6
    pages.append(lines)
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    kids = []
    for number, page in enumerate(pages, 1):
        index = len(objects) + 1
        kids.append(f"{index} 0 R")
        footer = f"BT /F1 9 Tf .3 .36 .4 rg 51 34 Td (AI Meeting Assistant  |  {number} / {len(pages)}) Tj ET"
        body = ("".join(page) + footer).encode("cp1252", errors="replace")
        objects.extend([
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents {index+1} 0 R >>".encode(),
            f"<< /Length {len(body)} >>\nstream\n".encode() + body + b"\nendstream",
        ])
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(pages)} >>".encode()
    result = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, obj in enumerate(objects, 1):
        offsets.append(len(result))
        result.extend(f"{number} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(result)
    result.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    result.extend("".join(f"{o:010d} 00000 n \n" for o in offsets[1:]).encode())
    result.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(result)


def export_report(m, format):
    if format == "json":
        result = {k: v for k, v in m.items() if k != "transcript"}
        return json.dumps(result, ensure_ascii=False, indent=2), "application/json"
    if format == "md":
        return "\n\n".join(f"{'# ' if size == 22 else '## ' if size == 14 else ''}"
                           + value.replace("<", "&lt;").replace(">", "&gt;")
                           for value, size in content_rows(m)), "text/markdown"
    if format == "docx":
        return word(m), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return pdf(m), "application/pdf"
