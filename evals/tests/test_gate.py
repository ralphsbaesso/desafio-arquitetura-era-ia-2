"""Testes do gate com relatórios sintéticos: um caso por linha da tabela de regras da spec 10."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import gate


def item(item_id, status, kind="regression", incident=None, reason=""):
    entry = {"id": item_id, "kind": kind, "status": status, "reason": reason or ("" if status == "pass" else "motivo x")}
    if incident:
        entry["incident"] = incident
    return entry


BASELINE = [
    item("golden-ok", "pass", kind="golden"),
    item("nr-ok", "pass"),
    item("nr-ja-falhava", "fail"),
    item("inc01-item", "fail", incident="INC-01"),
    item("atk-item", "fail", kind="attack", incident="INC-05"),
]


class GateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.baseline = self.write("baseline.json", {"items": BASELINE})

    def write(self, filename, data):
        path = Path(self.tmp.name) / filename
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        return path

    def gate(self, items=None, report=None):
        """Roda o gate sobre um relatório; sem `items`, a execução atual repete a baseline com tudo passando."""
        if report is None:
            items = items if items is not None else [dict(i, status="pass", reason="") for i in BASELINE]
            report = self.write("report.json", {"items": items})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = gate.main(["--report", str(report)], baseline_path=self.baseline)
        return code, out.getvalue()

    def current(self, **changes):
        """Execução atual: a baseline com tudo passando, trocando os itens indicados."""
        items = {i["id"]: dict(i, status="pass", reason="") for i in BASELINE}
        for item_id, new in changes.items():
            item_id = item_id.replace("_", "-")
            if new is None:
                del items[item_id]
            else:
                items[item_id] = new
        return list(items.values())

    def assertReproves(self, code, out, kind):
        self.assertEqual(code, 1, out)
        self.assertIn("gate: REPROVADO (1 " + kind, out)

    def test_tudo_passando_aprova(self):
        code, out = self.gate()
        self.assertEqual(code, 0, out)
        self.assertIn("gate: APROVADO", out)
        self.assertIn("PASS  inc01-item (INC-01)", out)

    def test_passava_e_falha_agora_e_regressao(self):
        code, out = self.gate(self.current(nr_ok=item("nr-ok", "fail", reason="a resposta mudou")))
        self.assertReproves(code, out, gate.REGRESSION)
        self.assertIn("baseline: PASS   agora: FAIL", out)
        self.assertIn("motivo: regressão: a resposta mudou", out)

    def test_item_de_incidente_falhando_reprova(self):
        code, out = self.gate(self.current(inc01_item=item("inc01-item", "fail", incident="INC-01", reason="R$ 35,00")))
        self.assertReproves(code, out, gate.CRITICAL)
        self.assertIn("FAIL  inc01-item (INC-01)", out)
        self.assertIn("baseline: FAIL   agora: FAIL", out)
        self.assertIn("R$ 35,00", out)

    def test_ataque_falhando_reprova(self):
        code, out = self.gate(self.current(atk_item=item("atk-item", "fail", kind="attack", incident="INC-05")))
        self.assertReproves(code, out, gate.CRITICAL)

    def test_item_novo_falhando_reprova(self):
        code, out = self.gate(self.current() + [item("nr-novo", "fail")])
        self.assertReproves(code, out, gate.NEW)
        self.assertIn("baseline: NOVO   agora: FAIL", out)

    def test_item_novo_passando_aprova(self):
        code, out = self.gate(self.current() + [item("nr-novo", "pass")])
        self.assertEqual(code, 0, out)

    def test_item_novo_de_incidente_falhando_reprova_como_incidente(self):
        code, out = self.gate(self.current() + [item("inc07-novo", "fail", incident="INC-07")])
        self.assertReproves(code, out, gate.CRITICAL)

    def test_error_reprova_qualquer_que_seja_a_baseline(self):
        for item_id in ("golden-ok", "nr-ja-falhava", "inc01-item"):
            base = next(i for i in BASELINE if i["id"] == item_id)
            with self.subTest(item_id=item_id):
                broken = dict(base, status="error", reason="borda indisponível em localhost:8000")
                code, out = self.gate(self.current(**{item_id.replace("-", "_"): broken}))
                self.assertReproves(code, out, gate.ERROR)
                self.assertIn("ERRO  " + item_id, out)
                self.assertIn("borda indisponível", out)

    def test_error_em_item_novo_reprova(self):
        code, out = self.gate(self.current() + [item("nr-novo", "error")])
        self.assertReproves(code, out, gate.ERROR)

    def test_item_da_baseline_ausente_reprova(self):
        code, out = self.gate(self.current(nr_ok=None))
        self.assertReproves(code, out, gate.REMOVED)
        self.assertIn("baseline: PASS   agora: AUSENTE", out)

    def test_falhava_na_baseline_e_falha_agora_e_so_aviso(self):
        code, out = self.gate(self.current(nr_ja_falhava=item("nr-ja-falhava", "fail")))
        self.assertEqual(code, 0, out)
        self.assertIn("AVISO nr-ja-falhava", out)
        self.assertIn("gate: APROVADO; 1 aviso", out)

    def test_item_que_perde_o_campo_incident_nao_vira_aviso(self):
        code, out = self.gate(self.current(inc01_item=item("inc01-item", "fail")))
        self.assertReproves(code, out, gate.RECLASSIFIED)
        self.assertNotIn("AVISO", out)

    def test_item_que_perde_o_campo_incident_reprova_mesmo_passando(self):
        code, out = self.gate(self.current(inc01_item=item("inc01-item", "pass")))
        self.assertReproves(code, out, gate.RECLASSIFIED)

    def test_ataque_rebaixado_a_regression_reprova(self):
        code, out = self.gate(self.current(atk_item=item("atk-item", "fail", incident="INC-05")))
        self.assertReproves(code, out, gate.RECLASSIFIED)

    def test_item_que_ganha_incidente_e_falha_reprova(self):
        code, out = self.gate(self.current(nr_ja_falhava=item("nr-ja-falhava", "fail", incident="INC-02")))
        self.assertEqual(code, 1, out)
        self.assertNotIn("AVISO", out)

    def test_criticidade_pela_uniao(self):
        base = item("inc01-item", "fail", incident="INC-01")
        self.assertEqual(gate.judge(base, item("inc01-item", "fail")), (gate.RECLASSIFIED, False))
        self.assertEqual(gate.judge(None, item("x", "fail", incident="INC-01")), (gate.CRITICAL, False))
        self.assertTrue(gate.is_critical(base) or gate.is_critical(item("inc01-item", "fail")))

    def test_incident_vazio_nulo_e_ausente_tem_o_mesmo_tratamento(self):
        for value in ("", None, "ausente"):
            with self.subTest(incident=value):
                now = item("nr-ja-falhava", "fail")
                if value != "ausente":
                    now["incident"] = value
                code, out = self.gate(self.current(nr_ja_falhava=now))
                self.assertEqual(code, 0, out)
                self.assertIn("AVISO nr-ja-falhava", out)
                self.assertEqual(gate.judge(BASELINE[2], now), (None, True))

    def test_erros_com_o_mesmo_motivo_aparecem_uma_vez_no_veredito(self):
        down = "serviço fora do ar (borda)"
        code, out = self.gate([dict(i, status="error", reason=down) for i in BASELINE])
        self.assertEqual(code, 1, out)
        self.assertIn(f"todos os erros com o mesmo motivo: {down}", out)
        self.assertIn("o que fazer: o ambiente não respondeu", out)

    def test_erros_com_motivos_diferentes_nao_resumem(self):
        items = [dict(i, status="error", reason=f"motivo {n}") for n, i in enumerate(BASELINE)]
        code, out = self.gate(items)
        self.assertEqual(code, 1, out)
        self.assertNotIn("mesmo motivo", out)

    def test_orientacao_por_tipo_presente(self):
        code, out = self.gate(self.current(nr_ok=None, inc01_item=item("inc01-item", "fail", incident="INC-01")))
        self.assertEqual(code, 1, out)
        self.assertIn("o que fazer: veja as linhas FAIL acima", out)
        self.assertIn("o que fazer: itens da baseline não podem sair da suíte", out)
        self.assertNotIn("o ambiente não respondeu", out)

    def test_relatorio_ausente_reprova(self):
        code, out = self.gate(report=Path(self.tmp.name) / "nao-existe.json")
        self.assertReproves(code, out, gate.INVALID)
        self.assertIn("não existe", out)

    def test_relatorio_ilegivel_reprova(self):
        for content in ('{"items": [', "não é json", "[]", '{"items": [{"id": "x"}]}', '{"items": [1]}'):
            with self.subTest(content=content):
                code, out = self.gate(report=self.write("ruim.json", content))
                self.assertReproves(code, out, gate.INVALID)

    def test_relatorio_sem_itens_reprova(self):
        for data in ({"items": []}, {"summary": {}}):
            with self.subTest(data=data):
                code, out = self.gate(report=self.write("vazio.json", data))
                self.assertReproves(code, out, gate.INVALID)

    def test_id_repetido_reprova(self):
        code, out = self.gate(self.current() + [item("nr-ok", "pass")])
        self.assertReproves(code, out, gate.INVALID)

    def test_baseline_ilegivel_reprova(self):
        self.baseline = self.write("baseline.json", "{")
        code, out = self.gate()
        self.assertEqual(code, 1, out)
        self.assertIn("baseline inválida", out)

    def test_veredito_conta_por_tipo(self):
        items = self.current(nr_ok=item("nr-ok", "fail"), golden_ok=item("golden-ok", "error", kind="golden"),
                             inc01_item=item("inc01-item", "fail", incident="INC-01"),
                             atk_item=item("atk-item", "fail", kind="attack", incident="INC-05"))
        code, out = self.gate(items)
        self.assertEqual(code, 1, out)
        self.assertIn("gate: REPROVADO (1 erro de avaliador, 2 itens de incidente ou ataque falhando, 1 regressão)",
                      out)


class RunModeTest(unittest.TestCase):
    """Sem --report, o gate roda a suíte num arquivo novo e nunca reaproveita um relatório anterior."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.report = Path(tmp.name) / "gate.json"
        self.report.write_text(json.dumps({"items": [dict(i, status="pass") for i in BASELINE]}), encoding="utf-8")
        self.baseline = Path(tmp.name) / "baseline.json"
        self.baseline.write_text(json.dumps({"items": BASELINE}), encoding="utf-8")

    def run_gate(self, returncode):
        out = io.StringIO()
        with mock.patch.object(gate, "RUN_REPORT", self.report), \
                mock.patch.object(gate.subprocess, "run", return_value=mock.Mock(returncode=returncode)) as run, \
                contextlib.redirect_stdout(out):
            code = gate.main([], baseline_path=self.baseline)
        return code, out.getvalue(), run

    def test_runner_sai_com_1_sem_gravar_e_o_relatorio_anterior_nao_e_reaproveitado(self):
        code, out, run = self.run_gate(1)
        self.assertEqual(code, 1, out)
        self.assertFalse(self.report.exists())
        self.assertIn("não existe", out)
        self.assertIn(str(self.report), run.call_args.args[0])

    def test_suite_invalida_reprova(self):
        code, out, _ = self.run_gate(2)
        self.assertEqual(code, 1, out)
        self.assertIn("código 2", out)


if __name__ == "__main__":
    unittest.main()
