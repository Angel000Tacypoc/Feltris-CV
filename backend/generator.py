from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from html import escape
from io import BytesIO, StringIO

from .schemas import (
    Certificacion,
    DatosPersonales,
    Educacion,
    Experiencia,
    Idioma,
    MasterCV,
    SeccionAdicional,
)


def _clean(value: str | None) -> str:
    return value.strip() if value and value.strip() else ""


def _contact_items(personal: DatosPersonales) -> list[str]:
    items = [
        _clean(personal.email),
        _clean(personal.telefono),
        _clean(personal.ubicacion),
        _clean(personal.linkedin),
        _clean(personal.github),
        _clean(personal.portafolio),
    ]
    items = [item for item in items if item]
    for extra in personal.otros:
        label = _clean(extra.etiqueta)
        value = _clean(extra.valor)
        if label and value:
            items.append(f"{label}: {value}")
        elif value or label:
            items.append(value or label)
    return items


def _experience_heading(experience: Experiencia) -> str:
    values = [
        _clean(experience.puesto),
        _clean(experience.empresa),
        _clean(experience.ubicacion),
    ]
    start = _clean(experience.fecha_inicio)
    end = _clean(experience.fecha_fin)
    if start and end:
        dates = f"{start} - {end}"
    elif start:
        dates = f"{start} - Actual" if experience.actual else start
    elif end:
        dates = end
    elif experience.actual:
        dates = "Actual"
    else:
        dates = ""
    values.append(dates)
    return " | ".join(value for value in values if value)


def _education_heading(education: Educacion) -> str:
    values = [
        _clean(education.institucion),
        _clean(education.titulo),
        _clean(education.area),
    ]
    start = _clean(education.fecha_inicio)
    end = _clean(education.fecha_fin)
    if start and end:
        values.append(f"{start} - {end}")
    elif start or end:
        values.append(start or end)
    return " | ".join(value for value in values if value)


def _certification_heading(certification: Certificacion) -> str:
    return " | ".join(
        value
        for value in (
            _clean(certification.nombre),
            _clean(certification.emisor),
            _clean(certification.fecha),
        )
        if value
    )


def _language_text(language: Idioma) -> str:
    return " | ".join(
        value
        for value in (_clean(language.idioma), _clean(language.nivel))
        if value
    )


def _experience_has_content(experience: Experiencia) -> bool:
    return bool(
        _experience_heading(experience)
        or experience.logros
        or experience.tecnologias
    )


def _education_has_content(education: Educacion) -> bool:
    return bool(_education_heading(education) or education.detalles)


def _certification_has_content(certification: Certificacion) -> bool:
    return bool(_certification_heading(certification) or certification.detalles)


def _additional_has_content(section: SeccionAdicional) -> bool:
    return bool(_clean(section.titulo) or section.contenido)


def render_cv_html(cv: MasterCV) -> str:
    """Renderiza el JSON Maestro/adaptado completo sin filtros ni truncados."""
    personal = cv.datos_personales
    parts: list[str] = []

    name = _clean(personal.nombre_completo)
    if name:
        parts.append(f"<h1>{escape(name)}</h1>")
    headline = _clean(personal.titular)
    if headline:
        parts.append(f'<p class="headline">{escape(headline)}</p>')
    contact = _contact_items(personal)
    if contact:
        parts.append(
            '<ul class="contact">'
            + "".join(f"<li>{escape(item)}</li>" for item in contact)
            + "</ul>"
        )

    summary = _clean(cv.resumen)
    if summary:
        parts.append(
            f"<section><h2>Resumen</h2><p>{escape(summary)}</p></section>"
        )

    experiences = [item for item in cv.experiencia if _experience_has_content(item)]
    if experiences:
        blocks = ["<section><h2>Experiencia</h2>"]
        for experience in experiences:
            heading = _experience_heading(experience)
            if heading:
                blocks.append(f"<h3>{escape(heading)}</h3>")
            else:
                blocks.append("<h3>Experiencia</h3>")
            if experience.logros:
                blocks.append(
                    "<ul>"
                    + "".join(f"<li>{escape(bullet)}</li>" for bullet in experience.logros)
                    + "</ul>"
                )
            if experience.tecnologias:
                blocks.append(
                    '<p class="tech"><strong>Tecnologías:</strong> '
                    + escape(", ".join(experience.tecnologias))
                    + "</p>"
                )
        blocks.append("</section>")
        parts.append("".join(blocks))

    education_items = [item for item in cv.educacion if _education_has_content(item)]
    if education_items:
        blocks = ["<section><h2>Educación</h2>"]
        for education in education_items:
            heading = _education_heading(education)
            if heading:
                blocks.append(f"<p><strong>{escape(heading)}</strong></p>")
            if education.detalles:
                blocks.append(
                    "<ul>"
                    + "".join(f"<li>{escape(detail)}</li>" for detail in education.detalles)
                    + "</ul>"
                )
        blocks.append("</section>")
        parts.append("".join(blocks))

    if cv.habilidades:
        parts.append(
            "<section><h2>Habilidades</h2>"
            + "<ul class=\"inline-list\">"
            + "".join(f"<li>{escape(skill)}</li>" for skill in cv.habilidades)
            + "</ul></section>"
        )

    if cv.idiomas:
        parts.append(
            "<section><h2>Idiomas</h2><ul>"
            + "".join(f"<li>{escape(_language_text(item))}</li>" for item in cv.idiomas)
            + "</ul></section>"
        )

    certification_items = [
        item for item in cv.certificaciones if _certification_has_content(item)
    ]
    if certification_items:
        blocks = ["<section><h2>Certificaciones</h2>"]
        for certification in certification_items:
            heading = _certification_heading(certification)
            if heading:
                blocks.append(f"<p><strong>{escape(heading)}</strong></p>")
            if certification.detalles:
                blocks.append(
                    "<ul>"
                    + "".join(
                        f"<li>{escape(detail)}</li>" for detail in certification.detalles
                    )
                    + "</ul>"
                )
        blocks.append("</section>")
        parts.append("".join(blocks))

    for section in cv.secciones_adicionales:
        if not _additional_has_content(section):
            continue
        blocks = ["<section>"]
        title = _clean(section.titulo)
        if title:
            blocks.append(f"<h2>{escape(title)}</h2>")
        if section.contenido:
            blocks.append(
                "<ul>"
                + "".join(f"<li>{escape(line)}</li>" for line in section.contenido)
                + "</ul>"
            )
        blocks.append("</section>")
        parts.append("".join(blocks))

    css = """
@page { size: A4; margin: 14mm 15mm; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body {
  font-family: "DejaVu Sans", Arial, sans-serif;
  font-size: 10.5pt;
  line-height: 1.38;
  color: #141414;
  overflow-wrap: anywhere;
  word-break: break-word;
  hyphens: manual;
}
h1 { font-size: 20pt; margin: 0 0 2mm; line-height: 1.15; }
.headline { font-size: 12pt; font-weight: 600; margin: 0 0 2mm; }
h2 {
  font-size: 12pt;
  margin: 5mm 0 1.5mm;
  padding-bottom: 1mm;
  border-bottom: 1px solid #555;
  break-after: avoid;
  page-break-after: avoid;
}
h3 { font-size: 10.8pt; margin: 3mm 0 1mm; break-after: avoid; page-break-after: avoid; }
section { display: block; }
p { margin: 0 0 1.5mm; }
ul { margin: 0 0 1.5mm; padding-left: 5.5mm; }
li { margin: 0 0 0.8mm; orphans: 2; widows: 2; }
.contact { list-style: none; padding: 0; margin: 0 0 2mm; }
.contact li { display: inline; margin-right: 3mm; }
.inline-list { list-style: disc; }
.tech { font-size: 9.8pt; }
"""
    return (
        '<!doctype html><html lang="es"><head><meta charset="utf-8">'
        '<title>CV</title>'
        f"<style>{css}</style></head>"
        f"<body>{''.join(parts)}</body></html>"
    )


def render_plain_text(cv: MasterCV) -> str:
    personal = cv.datos_personales
    lines: list[str] = []
    name = _clean(personal.nombre_completo)
    if name:
        lines.append(name)
    if _clean(personal.titular):
        lines.append(_clean(personal.titular))
    contact = _contact_items(personal)
    if contact:
        lines.append(" | ".join(contact))
    if _clean(cv.resumen):
        lines.extend(["Resumen", _clean(cv.resumen)])
    experiences = [item for item in cv.experiencia if _experience_has_content(item)]
    if experiences:
        lines.append("Experiencia")
        for experience in experiences:
            lines.append(_experience_heading(experience))
            lines.extend(f"- {bullet}" for bullet in experience.logros)
            if experience.tecnologias:
                lines.append(f"Tecnologías: {', '.join(experience.tecnologias)}")
    education_items = [item for item in cv.educacion if _education_has_content(item)]
    if education_items:
        lines.append("Educación")
        for education in education_items:
            lines.append(_education_heading(education))
            lines.extend(f"- {detail}" for detail in education.detalles)
    if cv.habilidades:
        lines.extend(["Habilidades", ", ".join(cv.habilidades)])
    if cv.idiomas:
        lines.append("Idiomas")
        lines.extend(_language_text(item) for item in cv.idiomas)
    certification_items = [
        item for item in cv.certificaciones if _certification_has_content(item)
    ]
    if certification_items:
        lines.append("Certificaciones")
        for certification in certification_items:
            lines.append(_certification_heading(certification))
            lines.extend(f"- {detail}" for detail in certification.detalles)
    for section in cv.secciones_adicionales:
        if not _additional_has_content(section):
            continue
        lines.append(_clean(section.titulo))
        lines.extend(f"- {line}" for line in section.contenido)
    return "\n".join(lines)


_WEASYPRINT_HTML = None
_WEASYPRINT_CHECKED = False


def _get_weasyprint_html():
    global _WEASYPRINT_HTML, _WEASYPRINT_CHECKED
    if not _WEASYPRINT_CHECKED:
        try:
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                from weasyprint import HTML
        except Exception:
            _WEASYPRINT_HTML = None
        else:
            _WEASYPRINT_HTML = HTML
        _WEASYPRINT_CHECKED = True
    return _WEASYPRINT_HTML


def generate_pdf_bytes(cv: MasterCV) -> bytes:
    """Genera el PDF desde el HTML; si faltan bibliotecas nativas usa ReportLab."""
    weasyprint_html = _get_weasyprint_html()
    if weasyprint_html is not None:
        try:
            return weasyprint_html(string=render_cv_html(cv)).write_pdf()
        except Exception:
            pass
    return _generate_pdf_reportlab(cv)


def _generate_pdf_reportlab(cv: MasterCV) -> bytes:
    """Fallback portable (sin GTK) que conserva todo el contenido y pagina solo."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title="CV",
    )

    def safe(text: str) -> str:
        return escape(text, quote=False).replace("\n", "<br/>")

    body_style = ParagraphStyle(
        "CvBody",
        fontName="Helvetica",
        fontSize=10.5,
        leading=14,
        spaceAfter=3,
        splitLongWords=1,
    )
    name_style = ParagraphStyle(
        "CvName",
        parent=body_style,
        fontName="Helvetica-Bold",
        fontSize=20,
        leading=23,
        spaceAfter=3,
    )
    headline_style = ParagraphStyle(
        "CvHeadline",
        parent=body_style,
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=15,
        spaceAfter=3,
    )
    contact_style = ParagraphStyle(
        "CvContact",
        parent=body_style,
        fontSize=9.5,
        leading=12,
        spaceAfter=4,
    )
    section_style = ParagraphStyle(
        "CvSection",
        parent=body_style,
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=15,
        spaceBefore=8,
        spaceAfter=3,
        keepWithNext=1,
    )
    entry_style = ParagraphStyle(
        "CvEntry",
        parent=body_style,
        fontName="Helvetica-Bold",
        fontSize=10.8,
        leading=14,
        spaceBefore=4,
        spaceAfter=2,
        keepWithNext=1,
    )
    bullet_style = ParagraphStyle(
        "CvBullet",
        parent=body_style,
        leftIndent=12,
        bulletIndent=3,
        spaceAfter=1.5,
    )

    story: list[object] = []
    personal = cv.datos_personales
    if _clean(personal.nombre_completo):
        story.append(Paragraph(safe(_clean(personal.nombre_completo)), name_style))
    if _clean(personal.titular):
        story.append(Paragraph(safe(_clean(personal.titular)), headline_style))
    contact = _contact_items(personal)
    if contact:
        story.append(Paragraph(safe(" | ".join(contact)), contact_style))
    if _clean(cv.resumen):
        story.append(Paragraph("Resumen", section_style))
        story.append(Paragraph(safe(_clean(cv.resumen)), body_style))

    experiences = [item for item in cv.experiencia if _experience_has_content(item)]
    if experiences:
        story.append(Paragraph("Experiencia", section_style))
        for experience in experiences:
            heading = _experience_heading(experience)
            if heading:
                story.append(Paragraph(safe(heading), entry_style))
            for bullet in experience.logros:
                story.append(
                    Paragraph(safe(bullet), bullet_style, bulletText="•")
                )
            if experience.tecnologias:
                story.append(
                    Paragraph(
                        f"<b>Tecnologías:</b> {safe(', '.join(experience.tecnologias))}",
                        body_style,
                    )
                )

    education_items = [item for item in cv.educacion if _education_has_content(item)]
    if education_items:
        story.append(Paragraph("Educación", section_style))
        for education in education_items:
            heading = _education_heading(education)
            if heading:
                story.append(Paragraph(safe(heading), body_style))
            for detail in education.detalles:
                story.append(
                    Paragraph(safe(detail), bullet_style, bulletText="•")
                )

    if cv.habilidades:
        story.append(Paragraph("Habilidades", section_style))
        story.append(
            Paragraph(safe(", ".join(cv.habilidades)), body_style)
        )

    if cv.idiomas:
        story.append(Paragraph("Idiomas", section_style))
        for language in cv.idiomas:
            story.append(Paragraph(safe(_language_text(language)), bullet_style))

    certification_items = [
        item for item in cv.certificaciones if _certification_has_content(item)
    ]
    if certification_items:
        story.append(Paragraph("Certificaciones", section_style))
        for certification in certification_items:
            heading = _certification_heading(certification)
            if heading:
                story.append(Paragraph(safe(heading), body_style))
            for detail in certification.detalles:
                story.append(
                    Paragraph(safe(detail), bullet_style, bulletText="•")
                )

    for section in cv.secciones_adicionales:
        if not _additional_has_content(section):
            continue
        title = _clean(section.titulo)
        if title:
            story.append(Paragraph(safe(title), section_style))
        for line in section.contenido:
            story.append(Paragraph(safe(line), bullet_style, bulletText="•"))

    if len(story) == 1:
        story.append(Spacer(1, 4))
    document.build(story)
    return buffer.getvalue()


def generate_docx_bytes(cv: MasterCV) -> bytes:
    from docx import Document

    document = Document()
    personal = cv.datos_personales
    name = _clean(personal.nombre_completo)
    if name:
        document.add_heading(name, level=0)
    headline = _clean(personal.titular)
    if headline:
        document.add_heading(headline, level=1)
    contact = _contact_items(personal)
    if contact:
        document.add_paragraph(" | ".join(contact))

    summary = _clean(cv.resumen)
    if summary:
        document.add_heading("Resumen", level=1)
        document.add_paragraph(summary)

    experiences = [item for item in cv.experiencia if _experience_has_content(item)]
    if experiences:
        document.add_heading("Experiencia", level=1)
        for experience in experiences:
            heading = _experience_heading(experience)
            if heading:
                document.add_heading(heading, level=2)
            for bullet in experience.logros:
                document.add_paragraph(bullet, style="List Bullet")
            if experience.tecnologias:
                document.add_paragraph(f"Tecnologías: {', '.join(experience.tecnologias)}")

    education_items = [item for item in cv.educacion if _education_has_content(item)]
    if education_items:
        document.add_heading("Educación", level=1)
        for education in education_items:
            heading = _education_heading(education)
            if heading:
                document.add_paragraph(heading)
            for detail in education.detalles:
                document.add_paragraph(detail, style="List Bullet")

    if cv.habilidades:
        document.add_heading("Habilidades", level=1)
        document.add_paragraph(", ".join(cv.habilidades))

    if cv.idiomas:
        document.add_heading("Idiomas", level=1)
        for language in cv.idiomas:
            document.add_paragraph(_language_text(language))

    certification_items = [
        item for item in cv.certificaciones if _certification_has_content(item)
    ]
    if certification_items:
        document.add_heading("Certificaciones", level=1)
        for certification in certification_items:
            heading = _certification_heading(certification)
            if heading:
                document.add_paragraph(heading)
            for detail in certification.detalles:
                document.add_paragraph(detail, style="List Bullet")

    for section in cv.secciones_adicionales:
        if not _additional_has_content(section):
            continue
        title = _clean(section.titulo)
        if title:
            document.add_heading(title, level=1)
        for line in section.contenido:
            document.add_paragraph(line, style="List Bullet")

    output = BytesIO()
    document.save(output)
    return output.getvalue()
