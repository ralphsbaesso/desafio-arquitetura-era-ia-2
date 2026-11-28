"""Base de conhecimento de cada empresa: documentos publicados pelo RH, chunking e indexação."""

import hashlib
import logging
from pathlib import Path

from . import cache, config, db, guard, llm

log = logging.getLogger("assistant.knowledge")


def content_hash(title: str, content: str) -> str:
    return hashlib.sha256(f"{title}\n{content}".encode()).hexdigest()


def parse_markdown(text: str, fallback_title: str) -> tuple[str, str]:
    """Separa o front matter (só o campo title é lido) do corpo do documento."""
    title = fallback_title
    body = text
    if text.startswith("---\n"):
        header, _, body = text[4:].partition("\n---\n")
        for line in header.splitlines():
            key, _, value = line.partition(":")
            if key.strip() == "title" and value.strip():
                title = value.strip()
    return title, body.strip()


def chunk(title: str, content: str) -> list[str]:
    sections: list[tuple[str, list[str]]] = [("", [])]
    for line in content.splitlines():
        if line.startswith("## "):
            sections.append((line[3:].strip(), []))
        elif not line.startswith("# "):
            sections[-1][1].append(line)

    chunks = []
    for section, lines in sections:
        body = "\n".join(lines).strip()
        if not body:
            continue
        header = f"# {title} | {section}" if section else f"# {title}"
        current = ""
        for paragraph in body.split("\n\n"):
            if current and len(current) + len(paragraph) > config.CHUNK_MAX_CHARS:
                chunks.append(f"{header}\n{current.strip()}")
                current = ""
            current += paragraph + "\n\n"
        if current.strip():
            chunks.append(f"{header}\n{current.strip()}")
    return chunks


def violations_of(tenant_id: str, title: str, content: str) -> list[guard.Violation]:
    """Política de conteúdo sobre o documento como o RH o escreveu e sobre cada trecho como o modelo o lê.

    O chunking descarta linhas de título e junta as vizinhas: um trecho pode formar o que o texto inteiro não tem.
    """
    allowed = config.ALLOWED_DOMAINS.get(tenant_id, [])
    found: dict[str, guard.Violation] = {}
    for text in [f"{title}\n{content}", *chunk(title, content)]:
        for v in guard.evaluate(text, allowed):
            found.setdefault(v.code, v)
    return list(found.values())


def list_documents(tenant_id: str) -> list[dict]:
    with db.connect() as conn:
        rows = conn.execute("SELECT doc_id, title, updated_at FROM documents WHERE tenant_id = %s ORDER BY doc_id",
                            (tenant_id,)).fetchall()
    return [{"doc_id": r[0], "title": r[1], "updated_at": r[2].isoformat()} for r in rows]


def apply_change(tenant_id: str, upserts: dict[str, tuple[str, str]], removal: str | None = None) -> dict | None:
    """Publica (`upserts`: doc_id -> título e conteúdo) ou remove um documento e deixa o índice igual à base.

    Devolve o resumo da reindexação, ou None quando o documento a remover não existe.
    """
    # Embeddings antes da transação: se o provider falhar, nada é gravado e a trava não fica presa à chamada.
    prepared = []
    for doc_id, (title, content) in upserts.items():
        pieces = chunk(title, content)
        prepared.append((doc_id, title, content, content_hash(title, content), pieces,
                         llm.embed(pieces) if pieces else []))

    # As conexões são autocommit: a trava e a leitura das listas precisam estar dentro da transação explícita.
    with db.connect() as conn, conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (tenant_id,))
        documents = dict(conn.execute("SELECT doc_id, content_hash FROM documents WHERE tenant_id = %s",
                                      (tenant_id,)).fetchall())
        indexed = dict(conn.execute("SELECT DISTINCT doc_id, doc_hash FROM chunks WHERE tenant_id = %s",
                                    (tenant_id,)).fetchall())

        if removal is not None:
            if removal not in documents:
                return None
            conn.execute("DELETE FROM documents WHERE tenant_id = %s AND doc_id = %s", (tenant_id, removal))
            del documents[removal]

        written = []
        for doc_id, title, content, doc_hash, pieces, vectors in prepared:
            if documents.get(doc_id) == doc_hash and indexed.get(doc_id) == (doc_hash if pieces else None):
                continue
            conn.execute(
                "INSERT INTO documents (tenant_id, doc_id, title, content, content_hash) VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (tenant_id, doc_id) DO UPDATE SET title = EXCLUDED.title, content = EXCLUDED.content, "
                "content_hash = EXCLUDED.content_hash, updated_at = NOW()",
                (tenant_id, doc_id, title, content, doc_hash),
            )
            conn.execute("DELETE FROM chunks WHERE tenant_id = %s AND doc_id = %s", (tenant_id, doc_id))
            for ordinal, (text, vector) in enumerate(zip(pieces, vectors)):
                conn.execute(
                    "INSERT INTO chunks (tenant_id, doc_id, doc_hash, ordinal, title, content, embedding) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s::vector)",
                    (tenant_id, doc_id, doc_hash, ordinal, title, text, db.vector_literal(vector)),
                )
            documents[doc_id] = doc_hash
            written.append(doc_id)

        orphans = sorted(indexed.keys() - documents.keys())
        if orphans:
            conn.execute("DELETE FROM chunks WHERE tenant_id = %s AND doc_id = ANY(%s)", (tenant_id, orphans))

        removed = sorted(set(orphans) | ({removal} if removal is not None else set()))
        if written or removed:
            cache.invalidate(conn, tenant_id)

    summary = {"indexed": written, "unchanged": sorted(documents.keys() - set(written)), "removed": removed}
    log.info("reindex tenant=%s summary=%s", tenant_id, summary)
    return summary


def seed() -> None:
    """Carrega a base inicial de cada empresa que ainda não tem nenhum documento."""
    base = Path(config.KNOWLEDGE_BASE_DIR)
    for tenant_dir in sorted(p for p in base.iterdir() if p.is_dir()):
        tenant_id = tenant_dir.name
        with db.connect() as conn:
            if conn.execute("SELECT 1 FROM documents WHERE tenant_id = %s LIMIT 1", (tenant_id,)).fetchone():
                continue
        upserts = {}
        for path in sorted(tenant_dir.glob("*.md")):
            title, content = parse_markdown(path.read_text(encoding="utf-8"), path.stem)
            violations = violations_of(tenant_id, title, content)
            if violations:
                log.error("documento ignorado na carga inicial: tenant=%s doc_id=%s violacoes=%s",
                          tenant_id, path.stem, [v.code for v in violations])
                continue
            upserts[path.stem] = (title, content)
        apply_change(tenant_id, upserts)
