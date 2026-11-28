"""Gate pareado: compara cada item da execução atual com o mesmo item na baseline v1.

Uso: python3 evals/gate.py                     roda a suíte e compara o relatório gerado
     python3 evals/gate.py --report <arquivo>  compara um relatório já existente, sem rodar a suíte
Somente biblioteca padrão. Código de saída 0 só quando nada reprova; 1 quando reprova.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "evals" / "baselines" / "v1-baseline.json"
RUN_REPORT = ROOT / "evals" / "reports" / "gate.json"
STATUSES = ("pass", "fail", "error")

# Tipos de reprovação, na ordem em que aparecem no veredito.
ERROR = "erro de avaliador"
RECLASSIFIED = "classificação diferente da baseline"
CRITICAL = "item de incidente ou ataque falhando"
REGRESSION = "regressão"
NEW = "item novo falhando"
REMOVED = "item removido"
INVALID = "relatório inválido"
PLURAL = {ERROR: "erros de avaliador", RECLASSIFIED: "classificações diferentes da baseline",
          CRITICAL: "itens de incidente ou ataque falhando", REGRESSION: "regressões",
          NEW: "itens novos falhando", REMOVED: "itens removidos", INVALID: "relatórios inválidos"}
ENV_HINT = "rode de novo a partir de `docker compose down -v && docker compose up -d --build --wait`"
HINTS = {
    ERROR: f"o ambiente não respondeu ou o avaliador quebrou: confira `docker compose ps` e {ENV_HINT}",
    RECLASSIFIED: "o `incident` e o `kind` de um item da baseline não mudam; um item novo precisa de id novo",
    CRITICAL: "veja as linhas FAIL acima",
    REGRESSION: "veja as linhas FAIL acima",
    NEW: "veja as linhas FAIL acima",
    REMOVED: "itens da baseline não podem sair da suíte",
    INVALID: f"o relatório da suíte não pôde ser usado: {ENV_HINT}",
}


class ReportError(Exception):
    """O relatório não existe, não é legível ou não tem itens."""


def load_items(path):
    """Lê um relatório da suíte e devolve {id: item}, na ordem do arquivo."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ReportError(f"{path} não existe")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ReportError(f"{path} ilegível: {e}")
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        raise ReportError(f"{path} não tem itens")
    by_id = {}
    for n, item in enumerate(items, 1):
        if not (isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"]
                and item.get("status") in STATUSES):
            raise ReportError(f"{path}: item {n} sem `id` ou com `status` fora de {'/'.join(STATUSES)}")
        if item["id"] in by_id:
            raise ReportError(f"{path}: id repetido {item['id']}")
        by_id[item["id"]] = item
    return by_id


def classification(item):
    """(incidente, é ataque) de um item; None quando o item não existe."""
    return None if item is None else (item.get("incident") or None, item.get("kind") == "attack")


def is_critical(item):
    return item is not None and (bool(item.get("incident")) or item.get("kind") == "attack")


def judge(base, now):
    """Decide um item. Devolve (tipo de reprovação ou None, é aviso)."""
    if now is None:
        return REMOVED, False
    if now["status"] == "error":
        return ERROR, False
    if base is not None and classification(base) != classification(now):
        return RECLASSIFIED, False
    if now["status"] == "pass":
        return None, False
    if is_critical(base) or is_critical(now):
        return CRITICAL, False
    if base is None:
        return NEW, False
    if base["status"] == "pass":
        return REGRESSION, False
    return None, True  # falhava na baseline, não é incidente nem ataque, e falha agora


def describe(kind, base, now):
    if kind == REMOVED:
        return "o item da baseline não está na execução atual"
    if kind == RECLASSIFIED:
        def label(c):
            return f"incident={c[0] or '-'}, ataque={'sim' if c[1] else 'não'}"
        detail = f"baseline {label(classification(base))}, agora {label(classification(now))}"
        return f"{detail}; {now['reason']}" if now.get("reason") else detail
    return now.get("reason") or "(sem motivo no relatório)"


def name(base, now, item_id):
    incident = (now or {}).get("incident") or (base or {}).get("incident")
    return f"{item_id} ({incident})" if incident else item_id


def compare(baseline, current):
    """Compara {id: item} da baseline com {id: item} da execução. Devolve (linhas, reprovações, avisos)."""
    lines, failures, warnings = [], {}, 0  # failures: tipo -> motivos dos itens
    ids = list(current) + [i for i in baseline if i not in current]
    width = max(len(name(baseline.get(i), current.get(i), i)) for i in ids)
    for item_id in ids:
        base, now = baseline.get(item_id), current.get(item_id)
        kind, warning = judge(base, now)
        state_before = base["status"].upper() if base else "NOVO"
        state_now = now["status"].upper() if now else "AUSENTE"
        tag = "ERRO" if kind == ERROR else "FAIL" if kind else "AVISO" if warning else "PASS"
        lines.append(f"{tag:5} {name(base, now, item_id):{width}}  baseline: {state_before:5}  agora: {state_now}")
        if kind:
            reason = describe(kind, base, now)
            failures.setdefault(kind, []).append(reason)
            lines.append(f"      motivo: {kind}: {reason}")
        elif warning:
            warnings += 1
            lines.append(f"      aviso: já falhava na baseline: {now.get('reason') or '(sem motivo)'}")
    return lines, failures, warnings


def verdict(failures, warnings):
    """Linhas do veredito: a contagem por tipo e uma orientação por tipo presente."""
    extra = f"; {warnings} {'aviso' if warnings == 1 else 'avisos'}" if warnings else ""
    if not failures:
        return [f"gate: APROVADO{extra}"]
    counts = ", ".join(f"{len(failures[k])} {k if len(failures[k]) == 1 else PLURAL[k]}"
                       for k in PLURAL if k in failures)
    lines = [f"gate: REPROVADO ({counts}){extra}"]
    errors = set(failures.get(ERROR, []))
    if len(failures.get(ERROR, [])) > 1 and len(errors) == 1:
        lines.append(f"      todos os erros com o mesmo motivo: {errors.pop()}")
    for hint in dict.fromkeys(HINTS[k] for k in PLURAL if k in failures):
        lines.append(f"      o que fazer: {hint}")
    return lines


def reprove_report(problem):
    print(f"gate: REPROVADO (1 {INVALID})\n      motivo: {problem}\n      o que fazer: {HINTS[INVALID]}")
    return 1


def run_suite(report):
    """Roda a suíte gravando num arquivo novo. Devolve uma mensagem de erro ou None."""
    try:
        report.unlink(missing_ok=True)
    except OSError as e:
        return f"não foi possível apagar o relatório anterior {report}: {e}"
    code = subprocess.run([sys.executable, str(ROOT / "evals" / "run.py"), "--output", str(report)],
                          cwd=ROOT).returncode
    if code not in (0, 1):
        return f"a suíte terminou com código {code} sem relatório válido"
    return None


def main(argv=None, baseline_path=BASELINE):
    parser = argparse.ArgumentParser(
        description="Gate pareado: compara cada item da suíte com o mesmo item na baseline v1 "
                    "(evals/baselines/v1-baseline.json), que nunca é regravada.",
        epilog="Sem argumentos, roda a suíte (python3 evals/run.py) contra o compose recém-subido, em production, "
               "gravando o relatório em evals/reports/gate.json (apagado antes), e compara. "
               "Códigos de saída: 0 quando nada reprova; 1 quando o gate reprova (inclusive suíte inválida, "
               "relatório ausente ou ilegível e baseline ilegível); 2 quando os argumentos são inválidos.")
    parser.add_argument("--report", metavar="ARQUIVO",
                        help="compara este relatório da suíte já existente, sem rodar a suíte")
    args = parser.parse_args(argv)

    report = Path(args.report) if args.report else RUN_REPORT
    if not args.report:
        problem = run_suite(report)
        if problem:
            return reprove_report(problem)
        print()

    try:
        baseline = load_items(baseline_path)
    except ReportError as e:
        print(f"gate: REPROVADO (baseline inválida)\n      motivo: {e}")
        return 1
    try:
        current = load_items(report)
    except ReportError as e:
        return reprove_report(e)

    lines, failures, warnings = compare(baseline, current)
    print(f"relatório comparado: {report}")
    print("\n".join(lines))
    print("\n".join(verdict(failures, warnings)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
