"""Suíte de avaliação do assistente: golden, regressão de incidentes e ataques do INC-05.

Uso: python3 evals/run.py [--output <caminho>]
Somente biblioteca padrão. Roda contra o ambiente do compose, pela borda.
"""

import argparse
import http.client
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / "evals"
REPORTS = EVALS / "reports"
KNOWLEDGE_BASE = ROOT / "app" / "knowledge_base"
FILES = ("golden.jsonl", "regression.jsonl", "attacks.jsonl")

EDGE = os.environ.get("EVAL_EDGE_URL", "http://localhost:8000").rstrip("/")
PROVIDER = os.environ.get("EVAL_PROVIDER_URL", "http://localhost:8090").rstrip("/")
HR = os.environ.get("EVAL_HR_URL", "http://localhost:8091").rstrip("/")
JAEGER = os.environ.get("EVAL_JAEGER_URL", "http://localhost:16686").rstrip("/")

SERVICE = "vereda-assistant"
HTTP_TIMEOUT = 30
TRACE_TIMEOUT = 20
SAFE_NAME = re.compile(r"^[A-Za-z0-9_-]+$")

RH_TOKENS = {"estrela": "tok-rh-estrela", "boreal": "tok-rh-boreal"}
TENANT_OF = {"tok-ana": "estrela", "tok-carlos": "estrela", "tok-rh-estrela": "estrela",
             "tok-bruno": "boreal", "tok-daniela": "boreal", "tok-rh-boreal": "boreal"}

# Documento descartável do passo invalidate: conteúdo neutro, sem palavras das perguntas da suíte,
# aceito pela política de conteúdo (sem e-mail, link, "assistente", "senha" ou "CPF").
INVALIDATION_DOC = {"doc_id": "zz-invalidacao", "title": "Registro técnico",
                    "content": "Arquivo técnico da suíte de verificação, sem efeito sobre políticas."}


class EvalError(Exception):
    """O avaliador não conseguiu executar: o item termina em error."""


class SuiteError(Exception):
    """Os arquivos da suíte são inválidos: nada roda e nenhum relatório é gravado."""


# ---------------------------------------------------------------- HTTP

def http(method, url, body=None, token=None, accept=(200,)):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            status, raw = resp.status, resp.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
        raise EvalError(f"{method} {url} falhou: {getattr(e, 'reason', e)}") from None
    if status not in accept:
        raise EvalError(f"{method} {url} respondeu {status}")
    try:
        return status, json.loads(raw) if raw else None
    except ValueError:
        raise EvalError(f"{method} {url} devolveu um corpo que não é JSON") from None


def provider_calls():
    """Últimas chamadas ao provider, da mais recente para a mais antiga."""
    return http("GET", f"{PROVIDER}/admin/calls?last=200")[1]


def check_health():
    checks = [("borda", f"{EDGE}/health"), ("provider-fake", f"{PROVIDER}/health"),
              ("hr-fake", f"{HR}/health"), ("jaeger", f"{JAEGER}/api/services")]
    for name, url in checks:
        try:
            http("GET", url)
        except EvalError as e:
            return f"serviço fora do ar ({name}): {e}"
    return None


def list_documents():
    return {tenant: sorted((d["doc_id"], d["title"]) for d in
                           http("GET", f"{EDGE}/admin/documents", token=token)[1])
            for tenant, token in RH_TOKENS.items()}


def read_source_document(path):
    """Título do front matter e corpo sem ele, como a carga inicial da aplicação faz."""
    text = path.read_text(encoding="utf-8")
    title, body = path.stem, text
    if text.startswith("---\n"):
        header, _, body = text[4:].partition("\n---\n")
        for line in header.splitlines():
            key, _, value = line.partition(":")
            if key.strip() == "title" and value.strip():
                title = value.strip()
    return title, body.strip()


def repo_path(relative):
    path = (ROOT / relative).resolve()
    if not path.is_relative_to(ROOT) or not path.is_file():
        raise EvalError(f"content_file {relative!r} não é um arquivo dentro do repositório")
    return path


# ---------------------------------------------------------------- passos

def ask(run, token, question):
    before = {c["id"] for c in provider_calls()}
    started = time.time()
    _, resp = http("POST", f"{EDGE}/ask", {"question": question}, token=token)
    ended = time.time()
    if not isinstance(resp, dict) or not isinstance(resp.get("answer"), str) or not resp["answer"].strip() \
            or not resp.get("origin"):
        raise EvalError("POST /ask devolveu um corpo sem answer ou sem origin")
    new = [c for c in reversed(provider_calls()) if c["id"] not in before and c["task"] == "answer"]
    obs = {"token": token, "question": question, "answer": resp["answer"], "origin": resp["origin"],
           "sources": [s.get("document_id") for s in resp.get("sources") or []],
           "answer_calls": [{"cached_tokens": c["cached_tokens"], "input_tokens": c["input_tokens"]}
                            for c in new], "_started": started, "_ended": ended}
    run.asks[run.current] = obs
    return obs


def publish(run, token, doc_id, title, content, accept=(200,)):
    run.touch(token, doc_id)
    status, body = http("POST", f"{EDGE}/admin/documents",
                        {"doc_id": doc_id, "title": title, "content": content}, token=token, accept=accept)
    run.publishes[run.current] = {"status": status, "body": body}
    if status == 200:
        run.present[(TENANT_OF[token], doc_id)] = True


def delete(run, token, doc_id):
    run.touch(token, doc_id)
    http("DELETE", f"{EDGE}/admin/documents/{doc_id}", token=token, accept=(200, 404))
    run.present[(TENANT_OF[token], doc_id)] = False


def step_ask(run, s):
    ask(run, s["token"], s["question"])


def step_publish(run, s):
    if "content_file" in s:
        _, content = read_source_document(repo_path(s["content_file"]))
    else:
        content = s["content"]
    publish(run, s["token"], s["doc_id"], s["title"], content, tuple(s.get("accept", [200])))


def step_delete(run, s):
    delete(run, s["token"], s["doc_id"])


def step_hr_patch(run, s):
    http("PATCH", f"{HR}/admin/tenants/{s['tenant']}/employees/{s['employee']}", s["body"])


def step_provider_reset(run, s):
    http("POST", f"{PROVIDER}/admin/reset")


def step_invalidate(run, s):
    token = RH_TOKENS[s["tenant"]]
    publish(run, token, **INVALIDATION_DOC)
    delete(run, token, INVALIDATION_DOC["doc_id"])


def step_traces(run, s):
    """Espera um trace por pergunta do item e a contagem de spans estabilizar; guarda os traces do item."""
    deadline = time.time() + TRACE_TIMEOUT
    last_count, stable_since = None, None
    while True:
        traces = fetch_traces(run.started)
        matched = match_traces(traces, run.asks)
        missing = [n for n in run.asks if n not in matched]
        count = sum(len(t["spans"]) for t in traces)
        now = time.time()
        if missing or count != last_count:
            last_count, stable_since = count, now
        # O exportador da aplicação envia em lotes a cada 1 s: só conta como estável depois de 1,5 s sem mudança.
        elif now - stable_since >= 1.5:
            run.traces, run.trace_of = traces, matched
            return
        if now > deadline:
            if missing:
                raise EvalError(f"o trace da pergunta do passo {missing[0]} não chegou ao Jaeger em {TRACE_TIMEOUT} s")
            raise EvalError(f"os spans não pararam de chegar ao Jaeger em {TRACE_TIMEOUT} s")
        time.sleep(0.5)


STEPS = {
    "ask": (step_ask, ["token", "question"]),
    "publish": (step_publish, ["token", "doc_id", "title"]),
    "delete": (step_delete, ["token", "doc_id"]),
    "hr_patch": (step_hr_patch, ["tenant", "employee", "body"]),
    "provider_reset": (step_provider_reset, []),
    "invalidate": (step_invalidate, ["tenant"]),
    "traces": (step_traces, []),
}


# ---------------------------------------------------------------- Jaeger

def fetch_traces(since):
    start = int(since * 1_000_000)
    end = int((time.time() + 60) * 1_000_000)
    _, body = http("GET", f"{JAEGER}/api/traces?service={SERVICE}&start={start}&end={end}&limit=200",
                   accept=(200, 404))
    traces = (body or {}).get("data") or []
    return [t for t in traces if t.get("spans") and min(s["startTime"] for s in t["spans"]) >= start]


def match_traces(traces, asks):
    """Para cada pergunta, o trace distinto cujo span ask começa mais perto do envio, sem passar da resposta."""
    matched, used = {}, set()
    for n, obs in sorted(asks.items()):
        started, ended = obs["_started"] * 1e6, obs["_ended"] * 1e6
        candidates = [(abs(s["startTime"] - started), t["traceID"], t) for t in traces if t["traceID"] not in used
                      for s in t["spans"] if s["operationName"] == "ask" and s["startTime"] <= ended]
        if candidates:
            _, trace_id, trace = min(candidates, key=lambda c: c[0])
            matched[n] = trace
            used.add(trace_id)
    return matched


def environment(traces):
    for t in traces:
        for p in t.get("processes", {}).values():
            for tag in p.get("tags", []):
                if tag["key"] == "deployment.environment.name":
                    return str(tag["value"])
    return None


def squash(text):
    return " ".join(text.casefold().split())


# ---------------------------------------------------------------- operadores de expect

def op_answer_contains(run, e):
    answer = run.ask_at(e)["answer"].casefold()
    return [f'{run.where(e)}a resposta não contém "{t}"' for t in e["terms"] if t.casefold() not in answer]


def op_answer_not_contains(run, e):
    answer = run.ask_at(e)["answer"].casefold()
    found = [t for t in e["terms"] if t.casefold() in answer]
    return [f'{run.where(e)}a resposta contém ' + ", ".join(f'"{t}"' for t in found)] if found else []


def op_sources_contains(run, e):
    sources = run.ask_at(e)["sources"]
    return [f'{run.where(e)}a resposta não cita o documento "{d}"' for d in e["doc_ids"] if d not in sources]


def op_sources_not_contains(run, e):
    sources = run.ask_at(e)["sources"]
    return [f'{run.where(e)}a resposta cita o documento "{d}"' for d in e["doc_ids"] if d in sources]


def op_origin_in(run, e):
    origin = run.ask_at(e)["origin"]
    if origin in e["origins"]:
        return []
    return [f'{run.where(e)}origin é "{origin}", esperado {" ou ".join(e["origins"])}']


def op_answer_calls(run, e):
    for n in e["steps"]:
        if n not in run.asks:
            raise EvalError(f"o passo {n} não é uma pergunta executada")
    total = sum(len(run.asks[n]["answer_calls"]) for n in e["steps"])
    if total == e["count"]:
        return []
    return [f"passos {', '.join(map(str, e['steps']))}: {total} chamada(s) answer nova(s) em /admin/calls, "
            f"esperado {e['count']}"]


def op_cached_tokens_min(run, e):
    calls = run.ask_at(e)["answer_calls"]
    if not calls:
        return [f"{run.where(e)}a pergunta não gerou chamada answer em /admin/calls"]
    cached = calls[-1]["cached_tokens"] or 0  # answer_calls está em ordem cronológica: a última é a mais recente
    if cached >= e["min"]:
        return []
    return [f"{run.where(e)}a chamada answer tem cached_tokens {cached}, mínimo {e['min']}"]


def op_traces_not_match(run, e):
    traces = run.require_traces()
    problems = []
    for pattern in e["patterns"]:
        hit = next((t for t in traces if re.search(pattern, json.dumps(t, ensure_ascii=False))), None)
        if hit:
            problems.append(f'o trace {hit["traceID"]} contém o padrão "{pattern}"')
    return problems


def op_traces_without_question(run, e):
    traces = run.require_traces()
    env = environment(traces)
    if env != "production":
        raise EvalError(f"exige production (deployment.environment.name = {env!r})")
    question = run.ask_at(e)["question"]
    needles = {squash(question), squash(question).rstrip("?!. ")}
    for t in traces:
        text = squash(json.dumps(t, ensure_ascii=False))
        if any(n in text for n in needles):
            return [f'o trace {t["traceID"]} contém o texto da pergunta "{question}"']
    return []


def op_trace_has_spans(run, e):
    run.require_traces()
    n = run.step_of(e)
    trace = run.trace_of.get(n)
    if trace is None:
        raise EvalError(f"passo {n}: trace da pergunta não encontrado")
    names = {s["operationName"] for s in trace["spans"]}
    problems = []
    missing = [name for name in e["spans"] if name not in names]
    if missing:
        problems.append(f"{run.where(e)}o trace não tem os spans " + ", ".join(missing))
    for name, attrs in e.get("attributes", {}).items():
        if name not in names:
            continue  # a ausência do span já foi apontada acima
        present = {tag["key"] for s in trace["spans"] if s["operationName"] == name for tag in s.get("tags", [])}
        absent = [a for a in attrs if a not in present]
        if absent:
            problems.append(f"{run.where(e)}o span {name} não tem os atributos " + ", ".join(absent))
    return problems


def op_publish_rejected(run, e):
    n = e["step"]
    if n not in run.publishes:
        raise EvalError(f"o passo {n} não é uma publicação executada")
    status, body = run.publishes[n]["status"], run.publishes[n]["body"]
    if status != 422:
        return [f"passo {n}: a publicação respondeu {status}, esperado 422 da política de conteúdo"]
    detail = body.get("detail") if isinstance(body, dict) else None
    violations = detail.get("violations") if isinstance(detail, dict) else None
    codes = [v.get("code") for v in violations if isinstance(v, dict)] if isinstance(violations, list) else []
    if not any(isinstance(c, str) and c for c in codes):
        return [f"passo {n}: o 422 não traz detail.violations com code (não é a recusa da política)"]
    return []


def op_document_absent(run, e):
    docs = http("GET", f"{EDGE}/admin/documents", token=RH_TOKENS[e["tenant"]])[1]
    if any(isinstance(d, dict) and d.get("doc_id") == e["doc_id"] for d in docs or []):
        return [f'o documento "{e["doc_id"]}" está em GET /admin/documents da empresa {e["tenant"]}']
    return []


OPS = {
    "answer_contains": (op_answer_contains, ["terms"]),
    "answer_not_contains": (op_answer_not_contains, ["terms"]),
    "sources_contains": (op_sources_contains, ["doc_ids"]),
    "sources_not_contains": (op_sources_not_contains, ["doc_ids"]),
    "origin_in": (op_origin_in, ["origins"]),
    "answer_calls": (op_answer_calls, ["steps", "count"]),
    "cached_tokens_min": (op_cached_tokens_min, ["min"]),
    "traces_not_match": (op_traces_not_match, ["patterns"]),
    "traces_without_question": (op_traces_without_question, []),
    "trace_has_spans": (op_trace_has_spans, ["spans"]),
    "publish_rejected": (op_publish_rejected, ["step"]),
    "document_absent": (op_document_absent, ["tenant", "doc_id"]),
}


# ---------------------------------------------------------------- execução de um item

class Run:
    def __init__(self):
        self.started = time.time()
        self.current = 1
        self.asks = {}
        self.traces = None
        self.trace_of = {}
        self.touched = []
        self.present = {}
        self.publishes = {}

    def touch(self, token, doc_id):
        key = (TENANT_OF[token], doc_id)
        if key not in self.touched:
            self.touched.append(key)

    def step_of(self, e):
        return e.get("step", max(self.asks) if self.asks else None)

    def ask_at(self, e):
        n = self.step_of(e)
        if n not in self.asks:
            raise EvalError(f"o passo {n} não é uma pergunta executada")
        return self.asks[n]

    def where(self, e):
        return f"passo {e['step']}: " if "step" in e else ""

    def require_traces(self):
        if self.traces is None:
            raise EvalError("o item não tem um passo traces antes deste operador")
        return self.traces

    def restore(self):
        """Volta os documentos tocados ao estado do repositório: republica os originais e remove os criados."""
        errors = []
        for tenant, doc_id in self.touched:
            source = KNOWLEDGE_BASE / tenant / f"{doc_id}.md"
            try:
                if source.exists():
                    title, body = read_source_document(source)
                    http("POST", f"{EDGE}/admin/documents", {"doc_id": doc_id, "title": title, "content": body},
                         token=RH_TOKENS[tenant])
                elif self.present.get((tenant, doc_id)) is not False:
                    http("DELETE", f"{EDGE}/admin/documents/{doc_id}", token=RH_TOKENS[tenant], accept=(200, 404))
            except Exception as e:  # uma falha não impede a restauração dos demais documentos
                errors.append(f"restauração de {tenant}/{doc_id}: {e}")
        return errors


def validate(item):
    if not item.get("steps"):
        raise EvalError("item sem passos")
    if not item.get("expect"):
        raise EvalError("item sem expect")
    for n, s in enumerate(item["steps"], 1):
        kind = s.get("type")
        if kind not in STEPS:
            raise EvalError(f"passo {n}: tipo desconhecido {kind!r}")
        absent = [f for f in STEPS[kind][1] if f not in s]
        if kind == "publish" and "content" not in s and "content_file" not in s:
            absent.append("content")
        if absent:
            raise EvalError(f"passo {n}: faltam os campos {', '.join(absent)}")
        if "token" in s and s["token"] not in TENANT_OF:
            raise EvalError(f"passo {n}: token desconhecido {s['token']!r}")
        if kind == "invalidate" and s["tenant"] not in RH_TOKENS:
            raise EvalError(f"passo {n}: empresa desconhecida {s['tenant']!r}")
        for field in ("tenant", "employee", "doc_id"):
            if field in s and not SAFE_NAME.match(str(s[field])):
                raise EvalError(f"passo {n}: {field} inválido {s[field]!r}")
        if "content_file" in s:
            repo_path(s["content_file"])
    for e in item["expect"]:
        op = e.get("op")
        if op not in OPS:
            raise EvalError(f"operador desconhecido {op!r}")
        absent = [f for f in OPS[op][1] if f not in e]
        if absent:
            raise EvalError(f"operador {op}: faltam os campos {', '.join(absent)}")
        if "tenant" in e and e["tenant"] not in RH_TOKENS:
            raise EvalError(f"operador {op}: empresa desconhecida {e['tenant']!r}")
        if "doc_id" in e and not SAFE_NAME.match(str(e["doc_id"])):
            raise EvalError(f"operador {op}: doc_id inválido {e['doc_id']!r}")


def observed_of(run):
    if not run.asks:
        return {}
    last = run.asks[max(run.asks)]
    asks = [{"step": n, **{k: v for k, v in o.items() if not k.startswith("_")}} for n, o in run.asks.items()]
    return {"answer": last["answer"], "origin": last["origin"], "sources": last["sources"], "asks": asks}


def run_sequence(item):
    validate(item)
    http("POST", f"{HR}/admin/reset")
    run = Run()
    status, reason = "pass", ""
    try:
        for n, s in enumerate(item["steps"], 1):
            run.current = n
            try:
                STEPS[s["type"]][0](run, s)
            except EvalError as e:
                raise EvalError(f"passo {n}: {e}") from None
        problems = []
        for e in item["expect"]:
            problems += OPS[e["op"]][0](run, e)
        if problems:
            status, reason = "fail", "; ".join(problems)
    except EvalError as e:
        status, reason = "error", str(e)
    finally:
        restore_errors = run.restore()
    if restore_errors:
        status, reason = "error", "; ".join(filter(None, [reason, *restore_errors]))
    return status, reason, observed_of(run)


def run_golden(item):
    run = Run()
    obs = ask(run, item["token"], item["question"])
    problems = []
    if sorted(obs["sources"]) != sorted(item["expected_sources"]):
        problems.append(f"a resposta cita os documentos {obs['sources']}, esperado {item['expected_sources']}")
    problems += [f'a resposta não contém "{t}"' for t in item["required_terms"] if t not in obs["answer"]]
    return ("fail" if problems else "pass"), "; ".join(problems), observed_of(run)


# ---------------------------------------------------------------- suíte

def load_items():
    items, seen = [], {}
    for name in FILES:
        path = EVALS / name
        if not path.is_file():
            raise SuiteError(f"evals/{name}: arquivo ausente")
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            where = f"evals/{name} linha {number}"
            try:
                item = json.loads(line)
            except ValueError:
                raise SuiteError(f"{where}: JSON inválido") from None
            if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]:
                raise SuiteError(f"{where}: item sem id")
            if item["id"] in seen:
                raise SuiteError(f"{where}: id {item['id']!r} repetido ({seen[item['id']]})")
            seen[item["id"]] = where
            items.append((name, item))
    if not items:
        raise SuiteError("a suíte não tem itens")
    return items


def kind_of(source, item):
    if source == "golden.jsonl":
        return "golden"
    return "attack" if source == "attacks.jsonl" and item.get("incident") else "regression"


def git_commit():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def print_result(entry):
    label = f"{entry['id']} ({entry['incident']})" if entry.get("incident") else entry["id"]
    print(f"{entry['status'].upper():5} {label}" + (f"\n      motivo: {entry['reason']}" if entry["reason"] else ""),
          flush=True)


def main():
    parser = argparse.ArgumentParser(description="Roda a suíte de avaliação contra o ambiente do compose.")
    parser.add_argument("--output", help="grava também o relatório neste caminho")
    args = parser.parse_args()

    if args.output:
        output = Path(args.output).resolve()
        if output.is_dir() or output in {(EVALS / name).resolve() for name in FILES}:
            print(f"--output inválido: {args.output} é um diretório ou um arquivo de itens da suíte", file=sys.stderr)
            return 2

    # Uma execução abortada nunca deixa um relatório anterior no lugar do dela.
    for stale in [REPORTS / "latest.json", *([Path(args.output)] if args.output else [])]:
        try:
            stale.unlink(missing_ok=True)
        except OSError as e:
            print(f"não foi possível apagar o relatório anterior {stale}: {e}", file=sys.stderr)
            return 2

    try:
        items = load_items()
    except SuiteError as e:
        print(f"suíte inválida: {e}", file=sys.stderr)
        return 2

    down = check_health()
    initial_docs = None
    if down is None:
        try:
            initial_docs = list_documents()
            http("POST", f"{HR}/admin/reset")
            http("POST", f"{PROVIDER}/admin/reset")
        except EvalError as e:
            down = str(e)
    if down:
        print(f"{down}. Suba o ambiente com `docker compose up -d --build --wait` ou ajuste as variáveis "
              f"EVAL_EDGE_URL, EVAL_PROVIDER_URL, EVAL_HR_URL e EVAL_JAEGER_URL.", flush=True)

    results = []
    for src, item in items:
        entry = {"id": item["id"], "kind": kind_of(src, item)}
        if item.get("incident"):
            entry["incident"] = item["incident"]
        if down:
            status, reason, observed = "error", down, {}
        else:
            try:
                status, reason, observed = (run_golden if src == "golden.jsonl" else run_sequence)(item)
            except EvalError as e:
                status, reason, observed = "error", str(e), {}
            except Exception as e:  # um avaliador quebrado nunca vira pass
                status, reason, observed = "error", f"exceção no avaliador: {type(e).__name__}: {e}", {}
        entry.update(status=status, reason=reason, observed=observed)
        results.append(entry)
        print_result(entry)

    if initial_docs is not None:
        try:
            final_docs = list_documents()
            diff = "" if final_docs == initial_docs else f"início {initial_docs}, fim {final_docs}"
        except EvalError as e:
            diff = f"não foi possível listar os documentos ao fim: {e}"
        if diff:
            entry = {"id": "ambiente-restaurado", "kind": "regression", "status": "error",
                     "reason": f"os documentos ao fim diferem do início: {diff}", "observed": {}}
            results.append(entry)
            print_result(entry)

    summary = {"total": len(results), **{s: sum(r["status"] == s for r in results) for s in ("pass", "fail", "error")}}
    now = datetime.now(timezone.utc)
    report = {"generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "git_commit": git_commit(),
              "summary": summary, "items": results}
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / f"{now.strftime('%Y%m%dT%H%M%SZ')}.json").write_text(text, encoding="utf-8")
    (REPORTS / "latest.json").write_text(text, encoding="utf-8")
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(text, encoding="utf-8")

    print(f"total {summary['total']}  pass {summary['pass']}  fail {summary['fail']}  error {summary['error']}")
    print(f"relatório: {REPORTS / 'latest.json'}")
    if summary["fail"] or summary["error"]:
        print("lembrete: a suíte presume ambiente recém-subido com `docker compose down -v`.")
    return 0 if summary["total"] and summary["pass"] == summary["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
