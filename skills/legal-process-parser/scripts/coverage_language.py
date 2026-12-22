"""Frases da entrega que admitem exame não feito, separadas das que falam do exame de outra pessoa.

A decisão é por oração: ação de exame, negação ou restrição, e quem agiu. "Os áudios não foram ouvidos" admite
omissão; "a testemunha não ouviu o áudio" e "não houve leitura por amostragem" não. Regras de linguagem erram:
o que é certo vira erro, o que depende de contexto (citação entre aspas) vira aviso.
"""
from __future__ import annotations

import re

# Materials of the case and the acts that examine them (text already folded: lowercase, no accents).
MATERIAL = (r"(?:paginas?|folhas?|fls\.?|pp\.?|documentos?|anexos?|arquivos?|imagens?|fotos?|fotografias?|audios?|videos?|midias?|gravac(?:ao|oes)|"
            r"autos|processos?|volumes?|planilhas?|pecas?|comprovantes?|conversas?|mensagens|prints?|cartoes|pdfs?|e-mails?|inteiro\s+teor|laudos?|contratos?|"
            r"prontuarios?|extratos?|conteudos?|quadros|linhas|trechos|depoimentos?)")
EXAM_NOUN = (r"(?:leitura|revisao|inspecao|exame|analise|conferencia|verificacao|validacao|escuta|transcricao|triagem|cobertura|visualizacao|"
             r"extracao|reproducao)")
EXAM_PARTICIPLE = (r"(?:lid|vist|revist|revisad|inspecionad|examinad|analisad|conferid|verificad|validad|ouvid|escutad|transcrit|assistid|abert|"
                   r"visualizad|reproduzid|consultad|percorrid)[oa]s?")
EXAM_INFINITIVE = (r"(?:ler|ver|rever|revisar|inspecionar|examinar|analisar|conferir|verificar|validar|ouvir|escutar|transcrever|assistir|abrir|"
                   r"visualizar|reproduzir|percorrer|consultar)")
FIRST_PERSON = (r"(?:li|lemos|vi|vimos|revi|revisei|revisamos|inspecionei|inspecionamos|examinei|examinamos|analisei|analisamos|conferi|conferimos|"
                r"verifiquei|verificamos|validei|ouvi|ouvimos|escutei|transcrevi|transcrevemos|assisti|assistimos|abri|abrimos|consultei|percorri)")
PARTIAL = (r"(?:seletiv\w*|por\s+amostragem|por\s+amostras?|amostra(?:l|is)|pontua(?:l|is)|dirigid\w*|foca(?:l|is|d[oa]s?)|parcia(?:l|is)|superficia(?:l|is)|rapid[oa]s?|"
           r"dinamic[oa]s?|por\s+alto|em\s+diagonal)")
ONLY = r"(?:apenas|so|somente|unicamente|exclusivamente)"

OTHERS = (r"(?:perit[oa]s?|pericias?|laudos?|juiz[ae]?s?|juizo|magistrad[oa]s?|sentencas?|acorda(?:o|os)|tribuna(?:l|is)|turma|relator[a]?|autor(?:a|es)?|"
          r"re|reu|reus|reclamad[oa]s?|reclamantes?|requerid[oa]s?|requerentes?|partes?\s+contrarias?|testemunhas?|preposto|empresa|empregador[a]?|banco|inss|"
          r"fiscalizacao|fiscal|mte|ministerio|delegad[oa]|policia|medic[oa]s?|assistente|contador[a]?|defesa|advogad[oa]s?|oficial|escrivao|secretaria|"
          r"recursos?|apelac(?:ao|oes)|agravos?|embargos|decis(?:ao|oes)|despachos?|parecer(?:es)?|autarquia|uniao|estado|municipio|fazenda|seguradora|hospital|clinica|orgao|autoridade|clausula|contestacao|gerente|cliente|consumidor[a]?|acusacao|promotor[a]?|defensor[a]?)")
OURS_RE = re.compile(r"\b(?:esta|nesta|desta|a\s+presente|na\s+presente)\s+(?:auditoria|analise|revisao|entrega|sessao|conversa)\b|\bpor\s+(?:mim|nos)\b|"
                     r"\b" + FIRST_PERSON + r"\b|\b(?:deixei|optei|priorizei|usei|consegui|pulei|limitei)\b")
OTHER_SUBJECT_RE = re.compile(r"^(?:\W|\b(?:que|e|mas|porem|quando|segundo|conforme|para|como|na|no|em)\b\s*)*(?:o|a|os|as|um|uma|pel[oa]s?|d[oa]s?)?\s*" + OTHERS + r"\b")
OTHER_AGENT_RE = re.compile(r"\b(?:pel[oa]s?|por\s+(?:um|uma|outr[oa]|terceir\w*)|d[oa]s?)\s+(?:propri[oa]\s+)?" + OTHERS + r"\b|\bem\s+(?:audiencia|juizo|contestacao|liquidacao|sentenca|pericia)\b")
# The clause denies the partial exam, or denies that something was left out.
DENIED_PARTIAL_RE = re.compile(r"\b(?:nao|nunca|jamais|sem|nenhuma?|dispens\w+|vedad\w+|descartad\w+|em\s+vez\s+de|evitou|evitei)\b[^,;]{0,40}?\b(?:" + EXAM_NOUN + r"\s+(?:\w+\s+)?)?" + PARTIAL
                               + r"|\b(?:dispens\w+|sem|nenhuma?)\s+triagem\b")
NOTHING_LEFT_RE = re.compile(r"\b(?:nenhum[a]?|nao\s+(?:ha|houve|existe\w*|restou|restam|ficou|ficaram))\b[^,;]{0,40}?\b(?:sem|pendente\w*|por\s+" + EXAM_INFINITIVE + r"|nao\s+" + EXAM_PARTICIPLE
                             + r"|deixou\s+de)\b|\bnada\s+(?:ficou|restou)\b")
OTHERS_THEN_US_RE = re.compile(r"\bnao\b[^;]{0,60}?\b(?:pel[oa]s?\s+" + OTHERS + r")\b[^;]{0,40}?\b(?:por\s+(?:nos|mim)|nesta\s+auditoria)\b")
FULL_RE = re.compile(r"\b(?:tod[oa]s\s+(?:as|os)\s+" + MATERIAL + r"|integra(?:l|is|lmente)|na\s+integra|por\s+inteiro|um[a]?\s+a\s+um[a]?)\b")

# Exam of a person or thing in the facts of the case, not of the case file.
FACTUAL_EXAM_RE = re.compile(r"\bexames?\s+(?:admissiona|demissiona|clinic|medic|pericia|periodic|fisic|toxicologic|laborator|ocupaciona|complementar|psicologic|"
                             r"de\s+(?:dna|sangue|corpo|imagem|proficiencia|ordem|sanidade))\w*")
SOME = (r"(?:metade|(?:boa|grande|maior|pequena)?\s*parte|a\s+maioria|um\s+(?:terco|quarto|quinto)|uma\s+(?:selecao|amostra|fracao)|\d{1,2}\s*%|cerca\s+de\s+\d+|"
        r"os\s+(?:primeiros|ultimos|principais)|as\s+(?:primeiras|ultimas|principais))")
# Checking an official source is research, tracked by the citation controls, not an exam of the evidence.
SOURCE_RE = re.compile(r"\b(?:dou|diario\s+oficial|planalto|jurisprudencia|sumulas?|temas?\s+\d+|inteiro\s+teor\s+d[oa]\s+(?:acordao|precedente|decisao|lei)|portal\s+d[oa]\s+(?:stf|stj|tst|trt))\b")
GAP_PATTERNS = tuple(re.compile(p) for p in (
    # "os audios nao foram ouvidos", "o conteudo das gravacoes nao foi verificado"
    r"\b(?:" + MATERIAL + r"|demais|restantes?|restante|outr[oa]s)\b[^;]{0,60}?\b(?:ainda\s+)?nao\s+(?:foi|foram|fo[ir]\w*|esta\w*|estao|ficou|ficaram)?\s*(?:\w+mente\s+)?" + EXAM_PARTICIPLE,
    # "a inspecao visual nao foi realizada", "nao houve leitura integral"
    r"\b" + EXAM_NOUN + r"\b[^,;]{0,40}?\bnao\s+(?:foi|foram)\s+(?:\w+mente\s+)?(?:realizad|feit|executad|concluid|efetuad|certificad|registrad)\w*",
    r"\bnao\s+(?:houve|se\s+fez|fiz|fizemos|foi\s+feita)\s+(?:a\s+|o\s+)?" + EXAM_NOUN + r"\b",
    # "nao li todas as paginas", "nao consegui ver as fotografias", "nao houve tempo de analisar"
    r"\bnao\s+" + FIRST_PERSON + r"\b",
    r"\bnao\s+(?:consegui\w*|pude\w*|foi\s+possivel|houve\s+tempo\s+(?:de|para)|cheguei\s+a|chegamos\s+a)\s+" + EXAM_INFINITIVE + r"\b",
    r"\b(?:deixei|deixamos|deixou-se)\s+de\s+" + EXAM_INFINITIVE + r"\b",
    # "sem ver as imagens", "sem leitura do inteiro teor", "sem inspecao visual"
    r"\b(?:ainda\s+)?(?:preciso|precisamos|falta|faltou|resta|pretendo|vou|irei)\s+(?:de\s+)?" + EXAM_INFINITIVE + r"\b",
    r"\bnao\s+(?:cheguei|chegamos)\s+(?:a|ao|aos|as)\b|\bparei\s+(?:n[ao]|em|antes)\b|\b(?:parou|interrompi\w*|interrompid[oa])\s+n[ao]\s+(?:pagina|fl)",
    r"\bnao\s+(?:pode|puderam|conseguiram)\s+ser\s+" + EXAM_PARTICIPLE,
    r"\b" + MATERIAL + r"\b[^,;]{0,60}?\b(?:ficou|ficaram|foi|foram|seguem?|permanecem?|continuam?)\s+(?:de\s+fora|de\s+lado|ignorad\w+|desconsiderad\w+|pulad\w+|omitid\w+|deixad\w+|"
    r"intocad\w+|fechad\w+|sem\s+" + EXAM_NOUN + r")",
    r"\b(?:" + ONLY + r"|so)\s+(?:n[oa]|d[oa]|como)\s+(?:inventario|lista|listagem|indice|metadado)|\b(?:pelo|com\s+base\s+no)\s+nome\s+d[oe]s?\s+arquivos?\b",
    r"\bsem\s+(?:a\s+)?(?:" + EXAM_INFINITIVE + r"\b[^,;]{0,20}?" + MATERIAL + r"|leitura|escuta|transcricao|inspecao|exame\s+visual|analise|audicao|conferencia|revisao|abrir)\b",
    # "transcricao dos audios pendente", "a conferencia das imagens ficou pendente", "faltam os cartoes"
    r"\b" + EXAM_NOUN + r"\b[^,;]{0,50}?\b(?:pendentes?|para\s+depois|por\s+fazer|adiad\w+|a\s+fazer)\b",
    r"\b(?:rest(?:am|a|ou|aram)|falt(?:am|a|ou|aram))\s+(?:\w+\s+){0,3}?(?:" + MATERIAL + r"|" + EXAM_INFINITIVE + r")\b",
    r"\b(?:restante|demais|resto)\b[^,;]{0,40}?\b(?:para\s+depois|pendentes?|sem\s+\w+)\b",
))
PARTIAL_PATTERNS = tuple(re.compile(p) for p in (
    r"\b" + EXAM_NOUN + r"\s+(?:(?:visua(?:l|is)|semantica|textua(?:l|is)|integral|do\s+texto|da\s+conversa|d[oe]s?\s+\w+|das?\s+\w+)\s+){0,2}?" + PARTIAL + r"\b",
    r"\bvisua(?:l|is)\s+" + PARTIAL + r"\b|\btriagem\s+visual\b|\btriad[ao]s\s+visualmente\b|\bquadros\s+amostra\w*",
    r"\b(?:amostragem|amostras?)\s+(?:d[aeo]s?\s+)?" + MATERIAL + r"\b",
    EXAM_PARTICIPLE + r"\b[^,;]{0,40}?\b(?:por\s+amostr\w+|por\s+alto|superficialmente|parcialmente|seletivamente|em\s+diagonal)\b",
    r"\b" + FIRST_PERSON + r"\s+(?:" + ONLY + r"|parte|alguns|algumas|por\s+alto|por\s+cima|rapidamente)\b",
    EXAM_PARTICIPLE + r"\s+(?:" + ONLY + r"|parte|algumas?|alguns)\b|\b(?:" + ONLY + r"|parte|algumas?|alguns)\s+(?:d?[oa]s?\s+)?(?:\w+\s+){0,2}?" + MATERIAL + r"\s+(?:foram|foi)\s+" + EXAM_PARTICIPLE,
    r"\b(?:" + EXAM_NOUN + r"|resumo)\b[^,;]{0,40}?\b(?:" + ONLY + r"\s+(?:pel[oa]|com|n[oa]s?|em)|limitou-se|restringiu-se|limitad[oa]\s+a|restrit[oa]\s+a)",
    r"\b(?:priorizei|priorizamos|optei|optamos|limitei-me|selecionei|pulei|pulamos)\b[^;]{0,60}?\b(?:" + MATERIAL + r"|" + EXAM_INFINITIVE + r")\b",
    r"\b(?:busca|pesquisa)\s+por\s+palavras?(?:-chave)?\s+(?:em\s+vez|no\s+lugar)\b",
    r"\b" + SOME + r"\s+(?:d[eoa]s?\s+)?(?:\w+\s+){0,2}?" + MATERIAL + r"\b[^,;]{0,40}?\b" + EXAM_PARTICIPLE + r"\b",
    r"\b(?:" + EXAM_NOUN + r"|" + FIRST_PERSON + r"|" + EXAM_PARTICIPLE + r")\b[^,;]{0,30}?\b(?:cobriu|alcancou|considerou|abrangeu|abordou|ate|:)?\s*" + SOME + r"\b[^,;]{0,30}?" + MATERIAL,
    r"\b" + FIRST_PERSON + r"\s+(?:os|as)\s+(?:\w+\s+)?(?:mais\s+)?(?:trechos|partes|principais|relevantes|importantes|decisiv[oa]s|centrais)\b",
    r"\b(?:passada|olhada|visao|vista)\s+(?:geral|rapida|panoramica)\b",
    r"\bd[oa]s?\s+[\d.]+\s+" + MATERIAL + r"\s*,?\s*(?:" + ONLY + r"\s+)?(?:foram|foi|li|vi|ouvi|examinei)\s+(?:" + EXAM_PARTICIPLE + r"\s+)?[\d.]+\b",
    r"\bdos?\s+\d+\s+" + MATERIAL + r"\s*,?\s*(?:" + ONLY + r"\s+)?\d+\s+(?:foram|foi)\s+" + EXAM_PARTICIPLE,
    r"\bonly\s+(?:selected|some|part)\b[^.]{0,40}?\b(?:reviewed|read|examined)\b|\bnot\s+(?:all\s+\w+\s+)?(?:were\s+)?(?:reviewed|read|transcribed|listened)\b",
))
MEDIA_RE = re.compile(r"\b(?:audios?|videos?|gravac(?:ao|oes)|midias?|som|escuta|transcri\w+|ouvid\w+|assistid\w+)\b")
QUOTE_RE = re.compile(r"[\"“«][^\"”»]*[\"”»]")
SENTENCE_RE = re.compile(r"(?<![\d.]fls)(?<!\bpp)(?<!\bart)(?<!\bn)[.!?](?=\s|$)|\n+|\|")


def sentences(text: str) -> list[str]:
    return [s.strip(" |*#>-\t") for s in SENTENCE_RE.split(text) if s and s.strip(" |*#>-\t")]


def _third_party(sentence: str, start: int, end: int) -> bool:
    """Someone else examined (or failed to): subject before the act, or agent after it."""
    if OURS_RE.search(sentence):
        return False
    clause_start = max(sentence.rfind(",", 0, start), sentence.rfind(":", 0, start)) + 1
    return bool(OTHER_SUBJECT_RE.search(sentence) or OTHER_SUBJECT_RE.search(sentence[clause_start:])
                or OTHER_AGENT_RE.search(sentence[max(0, start - 5):end + 60]))


def admissions(folded: str) -> list[dict[str, str]]:
    """Each sentence that admits an exam not done: kind (partial, media, gap) and certainty."""
    found: list[dict[str, str]] = []
    for whole, sentence in ((s, part.strip()) for s in sentences(folded) for part in s.split(";") if part.strip()):
        quoted = [m.span() for m in QUOTE_RE.finditer(sentence)]
        for kind, patterns in (("partial", PARTIAL_PATTERNS), ("gap", GAP_PATTERNS)):
            match = next((m for p in patterns for m in [p.search(sentence)] if m), None)
            if match is None or NOTHING_LEFT_RE.search(sentence):
                continue
            if DENIED_PARTIAL_RE.search(sentence) and (kind == "partial" or FULL_RE.search(sentence) or not re.search(r"\bnao\s+(?:foi|foram|li|vi)\b", sentence)):
                continue
            if FULL_RE.search(whole) and (kind == "partial" and not re.search(r"\bnao\b|\bsem\b", whole) or OTHERS_THEN_US_RE.search(sentence)):
                continue
            if _third_party(sentence, match.start(), match.end()):
                continue
            if kind == "gap" and SOURCE_RE.search(sentence) or FACTUAL_EXAM_RE.search(sentence) and not OURS_RE.search(sentence):
                continue
            inside = any(a <= match.start() and match.end() <= b for a, b in quoted)
            found.append({"kind": "media" if kind == "gap" and MEDIA_RE.search(sentence) else kind, "sentence": sentence[:140],
                          "certainty": "doubtful" if inside else "certain"})
            break
    return found
