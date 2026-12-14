from __future__ import annotations

from html import escape
from io import BytesIO
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from docx.text.paragraph import Paragraph

from .schemas import (
    Certification,
    Education,
    Language,
    MasterProfile,
    MatchResult,
    PIIProfile,
    Project,
    TailoredCvResult,
    TailoredExperience,
    TailoredProfile,
)


def generate_tailored_profile(
    profile: MasterProfile,
    match: MatchResult,
) -> TailoredProfile:
    selected_bullets = {
        (item.experience_index, item.bullet_index): rank
        for rank, item in enumerate(match.matched_bullets)
    }
    selected_texts = {
        (item.experience_index, item.bullet_index): (
            item.tailored_text
            or profile.experiences[item.experience_index].bullets[item.bullet_index]
        )
        for item in match.matched_bullets
    }
    experiences: list[TailoredExperience] = []
    for experience_index, experience in enumerate(profile.experiences):
        bullet_indexes = sorted(
            (
                bullet_index
                for bullet_index in range(len(experience.bullets))
                if (experience_index, bullet_index) in selected_bullets
            ),
            key=lambda bullet_index: selected_bullets[(experience_index, bullet_index)],
        )
        bullets = [
            selected_texts[(experience_index, bullet_index)]
            for bullet_index in bullet_indexes
        ]
        if bullets:
            experiences.append(
                TailoredExperience(
                    role=experience.role,
                    company=experience.company,
                    industry=experience.industry,
                    start_date=experience.start_date,
                    end_date=experience.end_date,
                    is_current=experience.is_current,
                    bullets=bullets,
                )
            )

    content = TailoredProfile(
        headline=profile.headline,
        summary=match.tailored_summary or profile.summary,
        skills=match.matched_skills,
        experiences=experiences,
        education=profile.education,
        certifications=profile.certifications,
        projects=profile.projects,
        languages=profile.languages,
    )
    return content


def build_tailored_result(
    profile: MasterProfile,
    match: MatchResult,
) -> TailoredCvResult:
    content = generate_tailored_profile(profile, match)
    result = TailoredCvResult(
        initial_match_score=match.initial_match_score,
        matched_keywords=match.keyword_match.matched,
        missing_keywords=match.keyword_match.missing,
        matched_bullets=match.matched_bullets,
        content=content,
        summary_source=profile.summary,
        summary_evidence=match.summary_evidence,
    )
    return result


def _contact_line(pii: PIIProfile) -> str:
    values = [
        pii.email,
        pii.phone,
        pii.location_text,
        pii.linkedin_url,
        pii.portfolio_url,
        pii.github_url,
    ]
    result = " | ".join(value for value in values if value)
    return result


def _experience_heading(experience: TailoredExperience) -> str:
    values = [experience.role, experience.company]
    if experience.industry:
        values.append(experience.industry)
    dates = " - ".join(value for value in (experience.start_date, experience.end_date) if value)
    if dates:
        values.append(dates)
    elif experience.is_current:
        values.append("Actual")
    result = " | ".join(values)
    return result


def _education_text(education: Education) -> str:
    values = [education.degree, education.field, education.institution]
    years = " - ".join(
        str(value) for value in (education.start_year, education.end_year) if value is not None
    )
    if years:
        values.append(years)
    result = " | ".join(value for value in values if value)
    return result


def _certification_text(certification: Certification) -> str:
    return certification.name


def _project_text(project: Project) -> str:
    lines = [project.name]
    if project.description:
        lines.append(project.description)
    lines.extend(project.highlights)
    if project.tech_stack:
        lines.append(", ".join(project.tech_stack))
    lines.extend(_project_link_text(link.label, str(link.url)) for link in project.links)
    result = "\n".join(lines)
    return result


def _project_link_text(label: str, url: str) -> str:
    return f"{label}: {url}"


def _add_docx_hyperlink(paragraph: Paragraph, url: str, text: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.opc.constants import RELATIONSHIP_TYPE

    relationship_id = paragraph.part.relate_to(
        url,
        RELATIONSHIP_TYPE.HYPERLINK,
        is_external=True,
    )
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), relationship_id)

    run = OxmlElement("w:r")
    run_properties = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "0563C1")
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    run_properties.extend((color, underline))
    run.append(run_properties)

    text_element = OxmlElement("w:t")
    text_element.text = text
    run.append(text_element)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def _language_text(language: Language) -> str:
    values = [language.language, language.proficiency]
    result = " | ".join(value for value in values if value)
    return result


def render_one_column_html(
    content: TailoredProfile,
    pii: PIIProfile,
) -> str:
    sections: list[str] = []
    name = escape(pii.full_name)
    sections.append(f"<h1>{name}</h1>")
    if content.headline:
        sections.append(f"<h2>{escape(content.headline)}</h2>")
    contact = _contact_line(pii)
    if contact:
        sections.append(f"<p>{escape(contact)}</p>")
    if content.summary:
        sections.append(
            f"<section><h2>Resumen</h2><p>{escape(content.summary)}</p></section>"
        )
    if content.skills:
        sections.append(
            "<section><h2>Habilidades</h2><p>"
            + escape(", ".join(content.skills))
            + "</p></section>"
        )

    if content.experiences:
        lines = ["<section><h2>Experiencia</h2>"]
        for experience in content.experiences:
            lines.append(f"<h3>{escape(_experience_heading(experience))}</h3><ul>")
            lines.extend(f"<li>{escape(bullet)}</li>" for bullet in experience.bullets)
            lines.append("</ul>")
        lines.append("</section>")
        sections.append("".join(lines))

    if content.education:
        lines = ["<section><h2>Educación</h2><ul>"]
        lines.extend(f"<li>{escape(_education_text(item))}</li>" for item in content.education)
        lines.append("</ul></section>")
        sections.append("".join(lines))

    if content.certifications:
        lines = ["<section><h2>Certificaciones</h2><ul>"]
        lines.extend(
            f"<li>{escape(_certification_text(item))}</li>"
            for item in content.certifications
        )
        lines.append("</ul></section>")
        sections.append("".join(lines))

    if content.projects:
        lines = ["<section><h2>Proyectos</h2>"]
        for project in content.projects:
            lines.append(f"<h3>{escape(project.name)}</h3>")
            if project.description:
                lines.append(f"<p>{escape(project.description)}</p>")
            if project.highlights:
                lines.append("<ul>")
                lines.extend(
                    f"<li>{escape(highlight)}</li>" for highlight in project.highlights
                )
                lines.append("</ul>")
            if project.tech_stack:
                lines.append(
                    f"<p>{escape(', '.join(project.tech_stack))}</p>"
                )
            if project.links:
                lines.append("<ul>")
                lines.extend(
                    (
                        f'<li><a href="{escape(str(link.url), quote=True)}">'
                        f"{escape(_project_link_text(link.label, str(link.url)))}</a></li>"
                    )
                    for link in project.links
                )
                lines.append("</ul>")
        lines.append("</section>")
        sections.append("".join(lines))

    if content.languages:
        lines = ["<section><h2>Idiomas</h2><ul>"]
        lines.extend(
            f"<li>{escape(_language_text(language))}</li>"
            for language in content.languages
        )
        lines.append("</ul></section>")
        sections.append("".join(lines))

    body = "".join(sections)
    html = (
        "<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\">"
        "<style>body{max-width:800px;margin:0 auto;font-family:Arial,sans-serif}"
        "section{display:block}h1,h2,h3{break-after:avoid}"
        "</style></head>"
        f"<body>{body}</body></html>"
    )
    return html


def render_plain_text(content: TailoredProfile, pii: PIIProfile) -> str:
    lines = [pii.full_name]
    if content.headline:
        lines.append(content.headline)
    contact = _contact_line(pii)
    if contact:
        lines.append(contact)
    if content.summary:
        lines.extend(["Resumen", content.summary])
    if content.skills:
        lines.extend(["Habilidades", ", ".join(content.skills)])
    if content.experiences:
        lines.append("Experiencia")
        for experience in content.experiences:
            lines.append(_experience_heading(experience))
            lines.extend(f"- {bullet}" for bullet in experience.bullets)
    if content.education:
        lines.extend(["Educación", *[_education_text(item) for item in content.education]])
    if content.certifications:
        lines.extend(
            [
                "Certificaciones",
                *[_certification_text(item) for item in content.certifications],
            ]
        )
    if content.projects:
        lines.extend(["Proyectos", *[_project_text(item) for item in content.projects]])
    if content.languages:
        lines.extend(["Idiomas", *[_language_text(item) for item in content.languages]])
    text = "\n".join(lines)
    return text


def generate_pdf_bytes(result: TailoredCvResult, pii: PIIProfile) -> bytes:
    from weasyprint import HTML

    html = render_one_column_html(result.content, pii)
    pdf_data = HTML(string=html).write_pdf()
    return pdf_data


def generate_docx_bytes(result: TailoredCvResult, pii: PIIProfile) -> bytes:
    from docx import Document

    document = Document()
    document.add_heading(pii.full_name, level=0)
    if result.content.headline:
        document.add_heading(result.content.headline, level=1)
    contact = _contact_line(pii)
    if contact:
        document.add_paragraph(contact)

    content = result.content
    if content.summary:
        document.add_heading("Resumen", level=1)
        document.add_paragraph(content.summary)
    if content.skills:
        document.add_heading("Habilidades", level=1)
        document.add_paragraph(", ".join(content.skills))
    if content.experiences:
        document.add_heading("Experiencia", level=1)
        for experience in content.experiences:
            document.add_heading(_experience_heading(experience), level=2)
            for bullet in experience.bullets:
                document.add_paragraph(bullet, style="List Bullet")
    if content.education:
        document.add_heading("Educación", level=1)
        for education in content.education:
            document.add_paragraph(_education_text(education))
    if content.certifications:
        document.add_heading("Certificaciones", level=1)
        for certification in content.certifications:
            document.add_paragraph(_certification_text(certification))
    if content.projects:
        document.add_heading("Proyectos", level=1)
        for project in content.projects:
            document.add_heading(project.name, level=2)
            if project.description:
                document.add_paragraph(project.description)
            for highlight in project.highlights:
                document.add_paragraph(highlight, style="List Bullet")
            if project.tech_stack:
                document.add_paragraph(", ".join(project.tech_stack))
            if project.links:
                paragraph = document.add_paragraph()
                for index, link in enumerate(project.links):
                    if index:
                        paragraph.add_run(" | ")
                    _add_docx_hyperlink(
                        paragraph,
                        str(link.url),
                        _project_link_text(link.label, str(link.url)),
                    )
    if content.languages:
        document.add_heading("Idiomas", level=1)
        for language in content.languages:
            document.add_paragraph(_language_text(language))

    output = BytesIO()
    document.save(output)
    data = output.getvalue()
    return data
