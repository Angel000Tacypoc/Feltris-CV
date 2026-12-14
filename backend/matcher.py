from __future__ import annotations

from copy import deepcopy
import math
import re
import threading
from dataclasses import dataclass
from typing import Iterable, Protocol

from .schemas import (
    BulletMatch,
    JobDescription,
    KeywordMatch,
    MasterProfile,
    MatchResult,
)


MAX_CHUNK_WORDS = 70
CHUNK_OVERLAP_WORDS = 10
MAX_CHUNK_TOKENS = 100
_STOP_WORDS = {
    "about", "after", "also", "and", "are", "con", "como", "del", "desde",
    "for", "from", "has", "have", "into", "las", "los", "más", "our",
    "para", "por", "que", "the", "their", "this", "una", "uno", "with",
    "you", "your",
}


class TokenCounter(Protocol):
    def count_tokens(self, text: str) -> int:
        ...


class Embedder(TokenCounter, Protocol):
    def embed(self, documents: list[str]) -> Iterable[Iterable[float]]:
        ...


class _Vector(Protocol):
    def tolist(self) -> list[float]:
        ...


class _Encoding(Protocol):
    ids: list[int]


class _Tokenizer(Protocol):
    def encode(
        self,
        sequence: str,
        pair: str | None = None,
        is_pretokenized: bool = False,
        add_special_tokens: bool = True,
    ) -> _Encoding:
        ...

    def no_truncation(self) -> None:
        ...


class _FastEmbedInnerModel(Protocol):
    tokenizer: _Tokenizer | None

    def _ensure_tokenizer(self) -> None:
        ...


class _FastEmbedModel(Protocol):
    model: _FastEmbedInnerModel

    def embed(self, documents: list[str]) -> Iterable[_Vector]:
        ...


class FastEmbedEmbedder:
    def __init__(
        self,
        model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        cache_dir: str | None = None,
    ) -> None:
        if not model_name.strip():
            raise ValueError("model_name no puede estar vacío")
        self.model_name = model_name
        self.cache_dir = cache_dir
        self._model: _FastEmbedModel | None = None
        self._model_lock = threading.Lock()
        self._counter_tokenizer: _Tokenizer | None = None
        self._tokenizer_lock = threading.Lock()

    def _get_model(self) -> _FastEmbedModel:
        if self._model is None:
            with self._model_lock:
                if self._model is None:
                    from fastembed import TextEmbedding

                    self._model = TextEmbedding(
                        model_name=self.model_name,
                        cache_dir=self.cache_dir,
                    )
        return self._model

    def embed(self, documents: list[str]) -> Iterable[Iterable[float]]:
        if not documents:
            raise ValueError("Se requiere al menos un texto para calcular embeddings")
        model = self._get_model()
        vectors = model.embed(documents)
        result = (vector.tolist() for vector in vectors)
        return result

    def count_tokens(self, text: str) -> int:
        if not text:
            token_count = 0
        else:
            tokenizer = self._get_counter_tokenizer()
            token_count = len(tokenizer.encode(text).ids)
        return token_count

    def _get_counter_tokenizer(self) -> _Tokenizer:
        if self._counter_tokenizer is None:
            with self._tokenizer_lock:
                if self._counter_tokenizer is None:
                    model = self._get_model()
                    inner_model = model.model
                    if inner_model.tokenizer is None:
                        inner_model._ensure_tokenizer()
                    if inner_model.tokenizer is None:
                        raise RuntimeError("FastEmbed no expuso su tokenizador")
                    tokenizer = deepcopy(inner_model.tokenizer)
                    tokenizer.no_truncation()
                    self._counter_tokenizer = tokenizer
        return self._counter_tokenizer


@dataclass(frozen=True)
class JobChunk:
    index: int
    text: str


def chunk_job_description(
    text: str,
    max_words: int = MAX_CHUNK_WORDS,
    overlap_words: int = CHUNK_OVERLAP_WORDS,
    token_counter: TokenCounter | None = None,
    max_tokens: int = MAX_CHUNK_TOKENS,
) -> list[JobChunk]:
    if not text or not text.strip():
        raise ValueError("La descripción de la vacante no puede estar vacía")
    if max_words < 1:
        raise ValueError("max_words debe ser mayor que cero")
    if overlap_words < 0 or overlap_words >= max_words:
        raise ValueError("overlap_words debe estar entre cero y max_words - 1")
    if max_tokens < 1:
        raise ValueError("max_tokens debe ser mayor que cero")

    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    chunks: list[str] = []
    for paragraph in paragraphs:
        words = paragraph.split()
        start = 0
        while start < len(words):
            end = start
            while end < len(words) and end - start < max_words:
                candidate = " ".join(words[start : end + 1])
                exceeds_tokens = (
                    token_counter is not None
                    and token_counter.count_tokens(candidate) > max_tokens
                )
                if exceeds_tokens:
                    break
                end += 1

            if end == start:
                raise ValueError(
                    "Una palabra individual supera el límite de tokens configurado"
                )

            chunks.append(" ".join(words[start:end]))
            if end == len(words):
                break
            start = max(start + 1, end - overlap_words)

    result = [JobChunk(index=index, text=chunk) for index, chunk in enumerate(chunks)]
    return result


def _normalize(text: str) -> set[str]:
    words = re.findall(r"[a-záéíóúüñ0-9+#.]+", text.lower())
    return set(words)


def _lexical_score(left: str, right: str) -> float:
    left_words = _normalize(left)
    right_words = _normalize(right)
    if not left_words or not right_words:
        score = 0.0
    else:
        overlap = left_words.intersection(right_words)
        score = len(overlap) / math.sqrt(len(left_words) * len(right_words))
    result = max(0.0, min(1.0, score))
    return result


def _cosine(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        score = 0.0
    else:
        dot = sum(a * b for a, b in zip(left, right))
        left_norm = math.sqrt(sum(a * a for a in left))
        right_norm = math.sqrt(sum(b * b for b in right))
        if left_norm == 0 or right_norm == 0:
            score = 0.0
        else:
            score = dot / (left_norm * right_norm)
    result = max(0.0, min(1.0, score))
    return result


class SemanticMatcher:
    provider_name = "FastEmbed"

    def __init__(self, embedder: Embedder | None = None, top_n: int = 8) -> None:
        if top_n < 1:
            raise ValueError("top_n debe ser mayor que cero")
        self.embedder = embedder
        self.top_n = top_n

    def match(self, profile: MasterProfile, job: JobDescription) -> MatchResult:
        if not profile.skills and not profile.experiences:
            raise ValueError("El perfil maestro no contiene habilidades ni experiencias")

        chunks = chunk_job_description(
            job.raw_description,
            token_counter=self.embedder,
        )
        job_terms = self._extract_keywords(job, chunks)
        matched, missing = self._keyword_status(profile, job_terms)
        candidates = [
            (bullet, experience_index, bullet_index)
            for experience_index, experience in enumerate(profile.experiences)
            for bullet_index, bullet in enumerate(experience.bullets)
            if bullet.strip()
        ]
        scores = self._score_bullets(candidates, chunks)
        ranked = sorted(
            (
                (bullet, experience_index, bullet_index, score)
                for (bullet, experience_index, bullet_index), score in zip(candidates, scores)
            ),
            key=lambda item: (-item[3], item[1], item[2]),
        )[: self.top_n]

        matched_bullets = [
            BulletMatch(
                experience_index=experience_index,
                bullet_index=bullet_index,
                text=bullet,
                score=round(score, 4),
            )
            for bullet, experience_index, bullet_index, score in ranked
        ]
        matched_skills = self._matched_skills(profile, job_terms)
        score = self._match_percentage(job_terms, matched)
        result = MatchResult(
            initial_match_score=score,
            keyword_match=KeywordMatch(matched=matched, missing=missing),
            matched_bullets=matched_bullets,
            matched_skills=matched_skills,
        )
        return result

    def _extract_keywords(self, job: JobDescription, chunks: list[JobChunk]) -> list[str]:
        keywords = list(job.extracted_keywords) + list(job.required_skills)
        if keywords:
            result = self._deduplicate(keywords)
        else:
            result = []
            seen: set[str] = set()
            for chunk in chunks:
                words = re.findall(
                    r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ][A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9+#.-]{2,}",
                    chunk.text,
                )
                for word in words:
                    normalized = word.casefold()
                    if normalized not in _STOP_WORDS and normalized not in seen:
                        result.append(word)
                        seen.add(normalized)
            result = result[:100]
        return result

    def _deduplicate(self, values: Iterable[str]) -> list[str]:
        result: list[str] = []
        seen: set[str] = set()
        for value in values:
            normalized = value.casefold()
            if value and normalized not in seen:
                result.append(value)
                seen.add(normalized)
        return result

    def _keyword_status(self, profile: MasterProfile, terms: list[str]) -> tuple[list[str], list[str]]:
        profile_text = " ".join(
            [
                profile.headline or "",
                profile.summary or "",
                *profile.skills,
                *[
                    text
                    for experience in profile.experiences
                    for text in [experience.role, experience.company, *experience.bullets]
                ],
                *[
                    text
                    for project in profile.projects
                    for text in [project.name, project.description or "", *project.highlights, *project.tech_stack]
                ],
                *[
                    text
                    for education in profile.education
                    for text in [education.institution, education.degree or "", education.field or ""]
                ],
                *[certification.name for certification in profile.certifications],
            ]
        )
        profile_words = _normalize(profile_text)
        matched: list[str] = []
        missing: list[str] = []
        for term in terms:
            term_words = _normalize(term)
            if term_words and term_words.issubset(profile_words):
                matched.append(term)
            else:
                missing.append(term)
        result = (matched, missing)
        return result

    def _matched_skills(self, profile: MasterProfile, terms: list[str]) -> list[str]:
        term_words: set[str] = set()
        for term in terms:
            term_words.update(_normalize(term))

        matched = [
            skill
            for skill in profile.skills
            if _normalize(skill).issubset(term_words)
        ]
        return matched

    def _score_bullets(
        self,
        candidates: list[tuple[str, int, int]],
        chunks: list[JobChunk],
    ) -> list[float]:
        if not candidates:
            scores: list[float] = []
        elif self.embedder is None:
            scores = [
                max(_lexical_score(bullet, chunk.text) for chunk in chunks)
                for bullet, _, _ in candidates
            ]
        else:
            documents = [chunk.text for chunk in chunks] + [
                bullet for bullet, _, _ in candidates
            ]
            embeddings = [list(vector) for vector in self.embedder.embed(documents)]
            if len(embeddings) != len(documents):
                raise RuntimeError("FastEmbed devolvió una cantidad inesperada de embeddings")
            chunk_vectors = embeddings[: len(chunks)]
            bullet_vectors = embeddings[len(chunks) :]
            scores = [
                max((_cosine(vector, chunk) for chunk in chunk_vectors), default=0.0)
                for vector in bullet_vectors
            ]
        return scores

    def _match_percentage(self, terms: list[str], matched: list[str]) -> float:
        if terms:
            percentage = len(matched) / len(terms) * 100
        else:
            percentage = 0.0
        result = round(max(0.0, min(100.0, percentage)), 2)
        return result
