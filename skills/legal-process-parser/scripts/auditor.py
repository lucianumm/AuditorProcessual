"""One entry point for the day-to-day operation; the specialised commands keep working.

    python scripts/auditor.py diagnostico
    python scripts/auditor.py receber PASTA_OU_PACOTE --saida CASO [--tarefa audit]
    python scripts/auditor.py progresso CASO
    python scripts/auditor.py pendencias CASO
    python scripts/auditor.py reconferencia CASO
    python scripts/auditor.py conferir-relatorio RELATORIO.md|PACOTE.zip|PASTA [--caso CASO] [--pre-peticao]
    python scripts/auditor.py whatsapp EXPORTACAO --saida PASTA [--transcricoes PASTA]
    python scripts/auditor.py transcrever PASTA_MIDIAS --modelo MODELO --saida PASTA [--prioridade LISTA] [--limite N]
    python scripts/auditor.py ponto ponto.csv --clt|--regra REGRA.json [--saida PASTA]
    python scripts/auditor.py exportar CASO --backup
    python scripts/auditor.py exportar CASO --sanitizada ARQUIVO... --destino exportacao.zip
    python scripts/auditor.py demo PASTA_VAZIA

Nothing here sends data to third parties; every subcommand reads or writes local files.
"""
from __future__ import annotations

import argparse
import json
import platform
import shutil
import zipfile
from pathlib import Path
from typing import Any

try:
    from . import (capabilities, case_packet, evidence_coverage, ingest_batch, intake_ledger, media_tools, path_policy,
                   privacy_redactor, report_check, timesheet, whatsapp_timeline)
    from .helpers import write_process_bundle
except ImportError:
    import capabilities  # type: ignore
    import case_packet  # type: ignore
    import evidence_coverage  # type: ignore
    import ingest_batch  # type: ignore
    import intake_ledger  # type: ignore
    import media_tools  # type: ignore
    import path_policy  # type: ignore
    import privacy_redactor  # type: ignore
    import report_check  # type: ignore
    import timesheet  # type: ignore
    import whatsapp_timeline  # type: ignore
    from helpers import write_process_bundle  # type: ignore


def diagnostico(destino: Path | None = None) -> dict[str, Any]:
    target = (destino or Path.cwd()).resolve()
    probe = target if target.exists() else next((p for p in target.parents if p.exists()), Path.cwd())
    free = shutil.disk_usage(probe).free
    found = capabilities.inspect_capabilities()
    return {"python": platform.python_version(), "plataforma": platform.platform(),
            "dependencias": found["modules"], "binarios": found["binaries"],
            "recursos": {key: found[key] for key in ("pdf_text", "render", "ocr", "media_probe", "video_frames",
                                                     "local_transcription", "office_conversion", "rar_7z_extraction")},
            "espaco_livre_gb": round(free / 1024 ** 3, 2),
            "raizes_autorizadas_mcp": [str(p) for p in path_policy.allowed_roots()],
            "variavel_raizes": path_policy.ROOTS_ENV, "cofre_pseudonimizacao": str(privacy_redactor.vault_store(create=False)),
            "alertas": ([] if found["modules"].get("pypdf") else ["Instale pypdf para ler PDFs: pip install pypdf"]) +
                       ([] if free > ingest_batch.MIN_FREE_BYTES * 4 else ["Pouco espaço livre para ingerir lotes grandes"]),
            "nota": "Visão, navegação e áudio da IA hospedeira são observados na sessão, não aqui."}


def pendencias(caso: Path) -> dict[str, Any]:
    matrix = evidence_coverage.write_matrix(caso)
    pending = [{"item": row["item"], "estado": row["status"], "motivo": (row["pending_reasons"] or [""])[0],
                "proximo_passo": row["next_step"]}
               for row in matrix["items"] if row["status"] not in {"examinado", "examinado_com_limitacao"}]
    return {"estado": matrix["status_label"], "linha": matrix["reconference_line"],
            "recebimento": intake_ledger.summary(intake_ledger.load_ledger(caso)), "pendentes": pending,
            "arquivos": ["recebimento.md", "matriz_cobertura_probatoria.md"]}


def reconferencia(caso: Path) -> dict[str, Any]:
    cycles = sorted((caso / "request_cycles").glob("*/ciclo.md"), key=lambda p: p.stat().st_mtime)
    matrix = evidence_coverage.write_matrix(caso)
    return {"ultimo_ciclo": cycles[-1].read_text(encoding="utf-8") if cycles else None,
            "linha_cobertura": matrix["reconference_line"],
            "nota": None if cycles else "Nenhum ciclo encerrado; abra um com request_cycle.py begin ou o MCP begin_request_cycle."}


def demo(pasta: Path) -> dict[str, Any]:
    """Synthetic case that exercises intake, refusal, package expansion and the coverage gate."""
    pasta = pasta.resolve()
    envio, caso = pasta / "envio_sintetico", pasta / "caso_sintetico"
    if caso.exists() or envio.exists():
        raise ValueError(f"Pasta já usada; escolha uma pasta vazia: {pasta}")
    (envio / "documentos").mkdir(parents=True)
    (envio / "documentos" / "peticao.txt").write_text(
        "CASO SINTÉTICO. PETIÇÃO INICIAL. A reclamante sofreu queda de escada em 10/03/2026 e requer indenização.", encoding="utf-8")
    (envio / "documentos" / "cat.txt").write_text(
        "CASO SINTÉTICO. Comunicação de acidente de trabalho emitida em 11/03/2026.", encoding="utf-8")
    with zipfile.ZipFile(envio / "anexos.zip", "w") as archive:
        archive.writestr("aso.txt", "CASO SINTÉTICO. Atestado de saúde ocupacional de 15/01/2026: apto.")
        archive.writestr("depoimento.txt", "CASO SINTÉTICO. Testemunha relata ausência de cinto de segurança.")
    (envio / "audio_supervisor.ogg").write_bytes(b"OggS\x00\x02" + b"\x00" * 20 + b"sintetico")
    (envio / "programa.exe").write_bytes(b"MZ\x90\x00")
    relatorio = ingest_batch.ingest_batch(envio, caso, task="audit")
    return {"envio": str(envio), "caso": str(caso), "recebimento": relatorio["received"],
            "cobertura": relatorio["evidence_coverage"],
            "leia": [str(caso / name) for name in ("recebimento.md", "matriz_cobertura_probatoria.md",
                                                    "relatorio_auditoria.md", "cronologia.md")],
            "o_que_observar": ["o .exe aparece como recusado, com motivo, e continua pendente na matriz",
                               "o áudio aparece como omissão até haver transcrição ou tentativas registradas",
                               "os textos de dentro do ZIP viram documentos próprios",
                               "o relatório de auditoria cita todos os documentos"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="auditor-processual", description="Operação local do AuditorProcessual")
    sub = parser.add_subparsers(dest="comando", required=True)
    diag = sub.add_parser("diagnostico", help="Python, dependências, ferramentas, espaço, raízes e cofre")
    diag.add_argument("--destino", type=Path, help="Pasta onde os casos serão gravados (para medir espaço)")
    rec = sub.add_parser("receber", help="Ingerir pasta ou pacote inteiro com recibo de cada arquivo")
    rec.add_argument("entrada", type=Path)
    rec.add_argument("--saida", type=Path, required=True)
    rec.add_argument("--tarefa", default="ingest", choices=("ingest", "analyze", "petition", "deadlines", "evidence", "audit"))
    rec.add_argument("--max-segundos", type=float)
    for name, help_text in (("progresso", "Páginas e camadas ainda sem leitura"), ("pendencias", "Itens pendentes e recebimento"),
                            ("reconferencia", "Último bloco de reconferência e linha de cobertura")):
        sub.add_parser(name, help=help_text).add_argument("caso", type=Path)
    chk = sub.add_parser("conferir-relatorio", help="Linha de cobertura, matriz, progresso e exame seletivo no relatório ou pacote entregue")
    chk.add_argument("relatorio", type=Path)
    chk.add_argument("--caso", type=Path, help="Caso cuja matriz deve coincidir com a linha do relatório")
    chk.add_argument("--pre-peticao", action="store_true", help="Conferir o arquivo como ficha de pré-petição")
    wa = sub.add_parser("whatsapp", help="Linha do tempo da exportação do WhatsApp com anexos e transcrições")
    wa.add_argument("exportacao", type=Path)
    wa.add_argument("--saida", type=Path, required=True)
    wa.add_argument("--transcricoes", type=Path)
    tr = sub.add_parser("transcrever", help="Transcrição local de todos os áudios/vídeos da pasta, retomável")
    tr.add_argument("pasta", type=Path)
    tr.add_argument("--modelo", required=True, help="Modelo faster-whisper já instalado")
    tr.add_argument("--saida", type=Path, required=True)
    tr.add_argument("--prioridade", type=Path, help="Nomes a transcrever primeiro, um por linha")
    tr.add_argument("--limite", type=int)
    pt = sub.add_parser("ponto", help="Apuração de jornada de ponto.csv com fonte por dia")
    pt.add_argument("ponto", type=Path)
    rule = pt.add_mutually_exclusive_group(required=True)
    rule.add_argument("--clt", action="store_true", help="Parâmetros da CLT urbana (escolha de quem pede)")
    rule.add_argument("--regra", type=Path)
    pt.add_argument("--saida", type=Path)
    exp = sub.add_parser("exportar", help="Backup completo ou exportação sanitizada")
    exp.add_argument("caso", type=Path)
    group = exp.add_mutually_exclusive_group(required=True)
    group.add_argument("--backup", action="store_true", help="processo_completo.zip com originais (não compartilhar)")
    group.add_argument("--sanitizada", type=Path, nargs="+", help="Arquivos pseudonimizados a exportar")
    exp.add_argument("--destino", type=Path)
    dem = sub.add_parser("demo", help="Cria e processa um caso sintético completo")
    dem.add_argument("pasta", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.comando == "diagnostico":
            result: Any = diagnostico(args.destino)
        elif args.comando == "receber":
            budget = ingest_batch.BatchBudget(max_seconds=args.max_segundos)
            result = ingest_batch.ingest_batch(args.entrada, args.saida, task=args.tarefa, budget=budget)
            result.pop("results", None)
        elif args.comando == "progresso":
            result = case_packet.reading_progress(args.caso)
        elif args.comando == "pendencias":
            result = pendencias(args.caso)
        elif args.comando == "reconferencia":
            result = reconferencia(args.caso)
        elif args.comando == "conferir-relatorio":
            if args.pre_peticao:
                result = report_check.check_pre_petition(args.relatorio.read_text(encoding="utf-8-sig"))
                result["status"] = "fail" if result["errors"] else "ok"
            else:
                result = report_check.check_file(args.relatorio, args.caso)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["status"] == "ok" else 3
        elif args.comando == "whatsapp":
            result = whatsapp_timeline.write_timeline(args.exportacao, args.saida, args.transcricoes)
        elif args.comando == "transcrever":
            names = args.prioridade.read_text(encoding="utf-8-sig").split() if args.prioridade else None
            result = media_tools.transcribe_batch(args.pasta, args.modelo, args.saida, priority=names, limit=args.limite)
            result.pop("items", None)
        elif args.comando == "ponto":
            rule_data = timesheet.clt_rule() if args.clt else json.loads(args.regra.read_text(encoding="utf-8-sig"))
            result = timesheet.run(args.ponto, rule_data, args.saida)
            result.pop("days", None)
        elif args.comando == "exportar":
            if args.backup:
                result = {"backup": str(write_process_bundle(args.caso, args.destino)),
                          "aviso": "Contém originais e dados pessoais; não compartilhar."}
            else:
                if not args.destino:
                    raise ValueError("--destino obrigatório na exportação sanitizada")
                result = privacy_redactor.sanitized_export(args.sanitizada, args.destino, case_dir=args.caso)
        else:
            result = demo(args.pasta)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        print(json.dumps({"erro": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
