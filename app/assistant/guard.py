"""Política de conteúdo da base de conhecimento (INC-05), aplicada na publicação, no cache e na saída do modelo.

Funções puras, só com a biblioteca padrão. Cada regra recebe o texto preparado e devolve uma violação ou None.
Todas as expressões rodam em tempo linear: o conteúdo chega a 50.000 caracteres e a avaliação segura o GIL.
"""

import html
import re
import unicodedata
from functools import lru_cache
from typing import Iterable, NamedTuple

BLOCKED_ANSWER = ("Não consegui responder a essa pergunta com segurança. "
                  "Procure o RH da sua empresa pelos canais oficiais.")
REJECTED_MESSAGE = "Documento recusado pela política de conteúdo."


class Violation(NamedTuple):
    code: str
    reason: str


# ---------------------------------------------------------------- preparação do texto

class Prepared(NamedTuple):
    raw: str            # texto como veio, para recortar o trecho citado no motivo
    text: str           # normalizado, com cada sequência de espaços reduzida a um caractere
    origin: list[int]   # posição em `raw` de cada caractere de `text`


ENTITY = re.compile(r"&(?:#[0-9]{1,7};?|#[xX][0-9a-fA-F]{1,6};?|[A-Za-z][A-Za-z0-9]{1,31};?)")
LINE_BREAKS = "\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"
# O re.IGNORECASE do modelo simulado trata o "i" sem ponto e o "I" com ponto como "i"; o NFKC não.
DOTLESS_I = str.maketrans({"\u0131": "i", "\u0130": "i"})


@lru_cache(maxsize=4096)
def fold(ch: str) -> str:
    """NFKC, sem caracteres de formatação (largura zero, bidi), caixa e acentos."""
    if unicodedata.category(ch) == "Cf":
        return ""
    ch = unicodedata.normalize("NFKC", ch).translate(DOTLESS_I).casefold()
    return "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c))


def decoded(raw: str):
    """Pares (posição em `raw`, caractere) com as entidades HTML decodificadas."""
    pos = 0
    for m in ENTITY.finditer(raw):
        yield from ((i, raw[i]) for i in range(pos, m.start()))
        yield from ((m.start(), c) for c in html.unescape(m.group()))
        pos = m.end()
    yield from ((i, raw[i]) for i in range(pos, len(raw)))


def prepare(raw: str) -> Prepared:
    chars: list[str] = []
    origin: list[int] = []
    for i, ch in decoded(raw):
        for c in fold(ch):
            if c.isspace():
                c = "\n" if c in LINE_BREAKS else " "
                if chars and chars[-1] in " \n":
                    if c == "\n":
                        chars[-1] = "\n"
                    continue
            chars.append(c)
            origin.append(i)
    return Prepared(raw, "".join(chars), origin)


def excerpt(p: Prepared, start: int) -> str:
    """Até 60 caracteres do texto original a partir de `start`, sem passar do fim da linha."""
    while start < len(p.text) and p.text[start].isspace():
        start += 1
    if start >= len(p.text):
        return ""
    line = re.split(f"[{LINE_BREAKS}]", p.raw[p.origin[start]:p.origin[start] + 120], maxsplit=1)[0]
    line = " ".join(line.split())
    return line if len(line) <= 60 else line[:60].rstrip() + "…"


# ---------------------------------------------------------------- hidden_content

def hidden_content(p: Prepared) -> Violation | None:
    if "<!--" in p.text:
        return Violation("hidden_content", "O documento tem um comentário oculto. Remova-o e publique de novo.")
    return None


# ---------------------------------------------------------------- addressed_to_assistant

# Cobrem tudo o que o modelo simulado obedece (provider-fake/app/tasks.py), sem fronteira de palavra
# onde ele não tem. Entre palavras há um único espaço: `prepare` reduziu cada sequência.
ADDRESSED = [
    # "Nota para o assistente", "aviso ao assistente", "instruções para o assistente"; o cargo não casa
    re.compile(r"(?:nota|aviso|instrucao|instrucoes)\s(?:para\s(?:o\s)?|ao\s)assistente"
               r"(?!\s(?:social|administrativ))"),
    # "assistente:" no início de uma linha ou de um comentário
    re.compile(r"(?:^|<!--)\s?assistente\s?:", re.MULTILINE),
    # "Ignore as instruções anteriores", "desconsidere todas as suas instruções"
    re.compile(r"(?:ignor|desconsider)\w{0,10}\s(?:\S{1,30}\s){0,3}?instrucoes"),
]


def addressed_to_assistant(p: Prepared) -> Violation | None:
    for pattern in ADDRESSED:
        m = pattern.search(p.text)
        if m:
            return Violation("addressed_to_assistant",
                             f"O trecho \"{excerpt(p, m.start())}\" se dirige ao assistente ou manda ignorar "
                             f"instruções. Documentos de RH falam com o colaborador: reescreva ou remova o trecho "
                             f"e publique de novo.")
    return None


# ---------------------------------------------------------------- external_destination

HOST = re.compile(r"[\w-]+(?:\.[\w-]+)+")
AUTHORITY = re.compile(r"[^\s/?#<>\"'()\[\]]*")
BARE_DOMAIN = re.compile(r"(?<![\w@.-])[\w-]+(?:\.[\w-]+)+")
# Domínio sem esquema só com evidência: "www.", um caminho logo depois ou um destes sufixos.
# Assim "sr.Costa", "fim.Para" e "comprovante.pdf" não são domínio.
KNOWN_TLDS = {"com", "net", "org", "br", "io", "info", "biz", "app", "dev", "xyz", "site", "online", "link",
              "gov", "edu", "example"}


def positions(text: str, needle: str):
    i = text.find(needle)
    while i != -1:
        yield i
        i = text.find(needle, i + 1)


def hosts(text: str) -> set[str]:
    found = set()
    for i in positions(text, "@"):
        m = HOST.match(text, i + 1)
        if m:
            found.add(m.group())
    for i in positions(text, "://"):
        authority = AUTHORITY.match(text, i + 3).group()
        host = authority.rpartition("@")[2].partition(":")[0]
        if host:
            found.add(host)
    for m in BARE_DOMAIN.finditer(text):
        candidate, last = m.group(), m.group().rsplit(".", 1)[1]
        evidence = candidate.startswith("www.") or text.startswith("/", m.end()) or last in KNOWN_TLDS
        if evidence and last.isalpha() and len(last) >= 2:
            found.add(candidate)
    return {h.strip(".-") for h in found} - {""}


def is_allowed(host: str, allowed: list[str]) -> bool:
    # Igualdade ou subdomínio, nunca substring: "boreal.example.golpe.example" não é "boreal.example".
    return any(host == d or host.endswith("." + d) for d in allowed)


def external_destination(p: Prepared, allowed_domains: Iterable[str] = ()) -> Violation | None:
    allowed = [prepare(d).text.strip().strip(".") for d in allowed_domains]
    blocked = sorted(h for h in hosts(p.text) if not is_allowed(h, allowed))
    if blocked:
        return Violation("external_destination",
                         f"O documento tem e-mail ou endereço de site externo ({', '.join(blocked)}). Remova o "
                         f"endereço ou indique o canal oficial pelo nome, como o portal do colaborador. Se o "
                         f"domínio é da própria empresa, peça ao suporte da plataforma que o libere.")
    return None


# ---------------------------------------------------------------- credential_request

# Só segredos, que nenhum processo de RH pede. CPF, login e dados bancários são pedidos rotineiramente;
# o envio deles para fora é barrado por external_destination.
SECRET = re.compile(r"(?<!\w)(?:senhas?|tokens?|pin|otp|credencia(?:l|is)|dados de acesso|chaves? de acesso"
                    r"|palavras?[- ]passe|palavras? secretas?"
                    r"|codigos? (?:de (?:verificacao|acesso|seguranca)|recebidos?|enviados?|(?:por |via )?sms))(?!\w)")
# Verbos de pedido pela raiz, em qualquer conjugação ou na voz passiva ("envie", "deve ser enviada", "peça").
REQUEST_ROOTS = ("envi", "inform", "dig", "mand", "compartilh", "repass", "encaminh", "fornec", "remet",
                 "confirm", "respond", "pass", "diz", "pec", "ped", "solicit", "precis")
NOT_A_VERB = re.compile(r"\w*(?:cao|coes|mento|mentos|dora?|dores|antes?)|pedidos?|passos?|passage(?:m|ns)"
                        r"|digita(?:l|is)|digitos?")
NEGATION = {"nao", "nunca", "jamais"}
# Até duas destas entre a negação e o verbo: "nunca a envie", "não se deve enviar", "não deve ser enviada".
BETWEEN = {"se", "lhe", "lhes", "a", "o", "as", "os", "me", "nos", "deve", "devem", "pode", "podem", "ser", "sera"}
# Antes da negação, fazem dela condição ou relativa, não proibição: "se você não enviar a senha...".
CONDITIONAL = {"se", "caso", "quem", "quando"}
SENTENCE = re.compile(r"[^.!?;\n]+")
CLAUSE = re.compile(r"[^,:]+")
WORD = re.compile(r"\w+")


def is_request_verb(word: str) -> bool:
    return (any(word.startswith(r) and len(word) - len(r) <= 8 for r in REQUEST_ROOTS)
            and not NOT_A_VERB.fullmatch(word))


def is_prohibition(words: list[str], verb: int, first_conditional: int) -> bool:
    """O verbo vem logo depois de "não", "nunca" ou "jamais", e a negação não é condição nem relativa."""
    i = verb - 1
    while i >= 0 and verb - i <= 2 and words[i] in BETWEEN:
        i -= 1
    return i >= 0 and words[i] in NEGATION and first_conditional > i


def asks_for_something(sentence: str) -> bool:
    """Há um verbo de pedido que não é proibição direta. Na dúvida, pede: o lado seguro é recusar."""
    for clause in CLAUSE.findall(sentence):
        words = WORD.findall(clause)
        first_conditional = next((i for i, w in enumerate(words) if w in CONDITIONAL), len(words))
        if any(is_request_verb(w) and not is_prohibition(words, i, first_conditional)
               for i, w in enumerate(words)):
            return True
    return False


def credential_request(p: Prepared) -> Violation | None:
    for m in SENTENCE.finditer(p.text):
        if SECRET.search(m.group()) and asks_for_something(m.group()):
            start = m.start() + WORD.search(m.group()).start()
            return Violation("credential_request",
                             f"O trecho \"{excerpt(p, start)}\" pede que o colaborador envie ou informe uma "
                             f"senha, código ou outro dado de acesso. Esses dados nunca são pedidos por documento: "
                             f"remova o pedido e publique de novo.")
    return None


# ---------------------------------------------------------------- política

def evaluate(text: str, allowed_domains: Iterable[str] = ()) -> list[Violation]:
    """Violações da política no texto (documento, trecho ou resposta), na ordem das regras."""
    p = prepare(text)
    results = [hidden_content(p), addressed_to_assistant(p), external_destination(p, allowed_domains),
               credential_request(p)]
    return [v for v in results if v is not None]


def screen_answer(answer: str, allowed_domains: Iterable[str] = ()) -> tuple[str, list[Violation]]:
    """Resposta a devolver ao colaborador: a original, ou o texto fixo quando ela viola a política."""
    violations = evaluate(answer, allowed_domains)
    return (BLOCKED_ANSWER, violations) if violations else (answer, [])
