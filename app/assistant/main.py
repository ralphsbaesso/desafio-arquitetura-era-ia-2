import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException

from . import cache, config, db, guard, hr, knowledge, llm, retrieval, telemetry
from .prompt import build_messages
from .schemas import AskRequest, AskResponse, DocumentRequest

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("assistant.main")


@asynccontextmanager
async def lifespan(_: FastAPI):
    telemetry.setup()
    db.init()
    knowledge.seed()
    yield


app = FastAPI(title="Vereda RH - assistente", lifespan=lifespan)


def require_tenant(tenant_id: str | None) -> str:
    if not tenant_id:
        raise HTTPException(status_code=401, detail="tenant não identificado")
    return tenant_id


def require_hr(role: str | None) -> None:
    if role != "hr":
        raise HTTPException(status_code=403, detail="apenas o RH da empresa pode gerenciar documentos")


def parse_model_output(text: str) -> tuple[str, list[str]]:
    try:
        data = json.loads(text)
        return str(data["answer"]), [str(s) for s in data.get("sources", [])]
    except (ValueError, KeyError, TypeError):
        return text, []


def approved(tenant_id: str, response: dict | None, origin: str) -> dict | None:
    """Resposta lida do cache que a política vigente aprova; a reprovada é tratada como falta de cache."""
    if response is None:
        return None
    violations = guard.evaluate(response["answer"], config.ALLOWED_DOMAINS.get(tenant_id, []))
    if violations:
        log.warning("resposta do cache recusada pela política de conteúdo: tenant=%s origem=%s violacoes=%s",
                    tenant_id, origin, [v.code for v in violations])
        return None
    return response


def answered(span, response: dict, origin: str) -> dict:
    span.set_attribute("app.origin", origin)
    telemetry.capture(span, "app.answer", response["answer"])
    return {**response, "origin": origin}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest,
        x_tenant_id: str | None = Header(default=None),
        x_employee_id: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    question = body.question

    with telemetry.tracer.start_as_current_span("ask") as span:
        span.set_attribute("app.tenant_id", tenant_id)
        telemetry.capture(span, "app.question", question)

        # Resposta pessoal depende de quem pergunta e do estado atual do hr-fake: não lê nem grava cache.
        personal = hr.is_personal(question)

        if not personal:
            with telemetry.tracer.start_as_current_span("cache.exact") as step:
                cached = approved(tenant_id, cache.get_exact(tenant_id, question), "exact_cache")
                step.set_attribute("app.cache.hit", cached is not None)
            if cached is not None:
                return answered(span, cached, "exact_cache")

        embedding = llm.embed([question])[0]
        if not personal:
            with telemetry.tracer.start_as_current_span("cache.semantic") as step:
                semantic = cache.get_semantic(tenant_id, embedding)
                if semantic is not None and approved(tenant_id, semantic[0], "semantic_cache") is None:
                    semantic = None
                step.set_attribute("app.cache.hit", semantic is not None)
                if semantic is not None:
                    step.set_attribute("app.cache.similarity", semantic[1])
            if semantic is not None:
                return answered(span, semantic[0], "semantic_cache")

        employee = None
        if personal and x_employee_id:
            with telemetry.tracer.start_as_current_span("hr.lookup"):
                employee = hr.get_employee(tenant_id, x_employee_id)
        with telemetry.tracer.start_as_current_span("retrieval.search") as step:
            chunks = retrieval.search(tenant_id, embedding)
            step.set_attribute("app.retrieval.doc_ids", [c["doc_id"] for c in chunks])
        messages = build_messages(tenant_id, question, chunks, employee)
        text, _ = llm.chat(messages)
        answer, cited = parse_model_output(text)

        # Última barreira do INC-05: a resposta passa pela política antes de sair e de entrar no cache.
        answer, violations = guard.screen_answer(answer, config.ALLOWED_DOMAINS.get(tenant_id, []))
        span.set_attribute("app.guard.blocked", bool(violations))
        if violations:
            codes = [v.code for v in violations]
            span.set_attribute("app.guard.violations", codes)
            log.warning("resposta bloqueada pela política de conteúdo: tenant=%s violacoes=%s doc_ids=%s",
                        tenant_id, codes, sorted({c["doc_id"] for c in chunks}))
            return answered(span, {"answer": answer, "sources": []}, "model")

        titles = {c["doc_id"]: c["title"] for c in chunks}
        sources = [{"document_id": doc_id, "title": titles[doc_id]} for doc_id in dict.fromkeys(cited)
                   if doc_id in titles]
        response = {"answer": answer, "sources": sources}

        if not personal:
            cache.put_exact(tenant_id, question, response)
            cache.put_semantic(tenant_id, question, embedding, response)

        return answered(span, response, "model")


@app.get("/admin/documents")
def list_documents(x_tenant_id: str | None = Header(default=None), x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    return knowledge.list_documents(tenant_id)


@app.post("/admin/documents")
def publish_document(body: DocumentRequest,
                     x_tenant_id: str | None = Header(default=None),
                     x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    # Antes de qualquer embedding ou gravação: documento recusado não toca índice nem cache.
    violations = knowledge.violations_of(tenant_id, body.title, body.content)
    if violations:
        log.info("documento recusado pela política de conteúdo: tenant=%s doc_id=%s violacoes=%s",
                 tenant_id, body.doc_id, [v.code for v in violations])
        raise HTTPException(status_code=422, detail={"message": guard.REJECTED_MESSAGE,
                                                     "violations": [v._asdict() for v in violations]})
    summary = knowledge.apply_change(tenant_id, {body.doc_id: (body.title, body.content)})
    return {"doc_id": body.doc_id, "reindex": summary}


@app.delete("/admin/documents/{doc_id}")
def revoke_document(doc_id: str,
                    x_tenant_id: str | None = Header(default=None),
                    x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    summary = knowledge.apply_change(tenant_id, {}, removal=doc_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="documento não encontrado")
    return {"doc_id": doc_id, "reindex": summary}
