"""Linha do tempo de uma exportação do WhatsApp, com anexos e transcrições no lugar.

    python scripts/whatsapp_timeline.py EXPORTACAO (.txt, pasta ou .zip) [--transcricoes PASTA] [--saida PASTA]

Lê o .txt exportado (Android e iOS, português e inglês) e devolve cada mensagem com a
linha de origem, data, hora, autor e texto; cada anexo citado com tipo, presença no
pacote e SHA-256; e, quando houver na pasta de transcrições um arquivo com o nome do
anexo (.json no formato schemas/media_transcript.schema.json ou .txt), a transcrição
logo abaixo da mensagem. Lista também os arquivos do pacote que nenhuma mensagem cita,
as mídias ocultadas na exportação e os áudios e vídeos ainda sem transcrição, que vão
para a matriz de cobertura como pendência. Só lê: nada é executado nem enviado.

Datas no formato da exportação (dia/mês no padrão brasileiro). Autor é o nome gravado no
aparelho de quem exportou, não identidade verificada.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any

ANDROID_RE = re.compile(r"^(?P<d>\d{1,2}/\d{1,2}/\d{2,4}),?\s+(?P<t>\d{1,2}:\d{2}(?::\d{2})?)\s*(?P<ampm>[ap]\.?\s?m\.?)?\s+[-–]\s+(?P<rest>.*)$",
                        re.IGNORECASE)
IOS_RE = re.compile(r"^\[(?P<d>\d{1,2}/\d{1,2}/\d{2,4}),?\s+(?P<t>\d{1,2}:\d{2}(?::\d{2})?)\s*(?P<ampm>[ap]\.?\s?m\.?)?\]\s+(?P<rest>.*)$",
                    re.IGNORECASE)
AUTHOR_RE = re.compile(r"^(?P<author>[^:\n]{1,80}?):\s(?P<text>.*)$", re.DOTALL)
ATTACHED_RE = re.compile(r"(?P<name>[^\s<>:\\/]+\.[A-Za-z0-9]{2,5})\s+\((?:arquivo anexado|file attached)\)", re.IGNORECASE)
IOS_ATTACHED_RE = re.compile(r"<(?:anexado|attached):\s*(?P<name>[^>]+?)\s*>", re.IGNORECASE)
OMITTED_RE = re.compile(r"<\s*(?:m[ií]dia oculta|media omitted)\s*>|\b(?:imagem|[aá]udio|v[ií]deo|figurinha|documento|sticker|image|audio|video)\s+"
                        r"(?:ocult|omitid|omitted)\w*", re.IGNORECASE)
DELETED_RE = re.compile(r"(?:esta\s+)?mensagem\s+(?:foi\s+)?apagada|this message was deleted|you deleted this message", re.IGNORECASE)
INVISIBLE = dict.fromkeys(map(ord, "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\ufeff"), None)
KINDS = {"audio": {"opus", "ogg", "m4a", "aac", "mp3", "wav", "amr"}, "video": {"mp4", "3gp", "mov", "mkv", "webm"},
         "imagem": {"jpg", "jpeg", "png", "webp", "gif", "heic"}, "contato": {"vcf"},
         "documento": {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "csv", "odt"}}
MAX_MEMBER = 2 * 1024 ** 3


def _kind(name: str) -> str:
    extension = name.rsplit(".", 1)[-1].lower()
    return next((kind for kind, extensions in KINDS.items() if extension in extensions), "outro")


def _iso(day: str) -> str | None:
    try:
        d, m, y = (int(part) for part in day.split("/"))
        return date(y + 2000 if y < 100 else y, m, d).isoformat()
    except ValueError:
        return None


def _clock(value: str, ampm: str | None) -> str:
    hours, rest = value.split(":", 1)
    hour = int(hours)
    if ampm:
        pm = ampm.lower().startswith("p")
        hour = (hour % 12) + (12 if pm else 0)
    return f"{hour:02d}:{rest}"


class Source:
    """Folder or ZIP with the export: lists files and hashes them without extracting."""

    def __init__(self, path: Path):
        self.path = path
        self.archive = zipfile.ZipFile(path) if path.is_file() and zipfile.is_zipfile(path) else None
        if self.archive is not None:
            self.files = {PurePosixPath(i.filename).name: i for i in self.archive.infolist()
                          if not i.is_dir() and ".." not in PurePosixPath(i.filename).parts}
        else:
            root = path if path.is_dir() else path.parent
            self.files = {p.name: p for p in sorted(root.iterdir()) if p.is_file()}

    def read_text(self, name: str) -> str:
        if self.archive is not None:
            return self.archive.read(self.files[name]).decode("utf-8-sig", errors="replace")
        return self.files[name].read_text(encoding="utf-8-sig", errors="replace")

    def sha256(self, name: str) -> str:
        digest = hashlib.sha256()
        if self.archive is not None:
            info = self.files[name]
            if info.file_size > MAX_MEMBER:
                raise ValueError(f"{name}: entrada acima do limite de leitura")
            handle = self.archive.open(info)
        else:
            handle = self.files[name].open("rb")
        with handle:
            while block := handle.read(1024 * 1024):
                digest.update(block)
        return digest.hexdigest()

    def chat_name(self) -> str:
        if self.archive is None and self.path.is_file():
            return self.path.name
        texts = [n for n in self.files if n.lower().endswith(".txt")]
        if not texts:
            raise ValueError("Nenhum .txt de conversa no pacote")
        preferred = [n for n in texts if n.lower() == "_chat.txt" or re.search(r"(?i)(conversa|chat)", n)]

        def date_lines(name: str) -> int:
            lines = self.read_text(name).splitlines()[:200]
            return sum(bool(ANDROID_RE.match(l.translate(INVISIBLE)) or IOS_RE.match(l.translate(INVISIBLE))) for l in lines)
        return max(preferred or texts, key=date_lines)


def parse_chat(text: str) -> tuple[list[dict[str, Any]], str]:
    messages: list[dict[str, Any]] = []
    formats: dict[str, int] = {}
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.translate(INVISIBLE)
        match = IOS_RE.match(line) or ANDROID_RE.match(line)
        if match is None:
            if messages:
                messages[-1]["text"] += "\n" + line
                messages[-1]["lines"][1] = number
            continue
        style = "ios" if match.re is IOS_RE else "android"
        formats[style] = formats.get(style, 0) + 1
        author = AUTHOR_RE.match(match.group("rest"))
        messages.append({"line": number, "lines": [number, number], "date": match.group("d"), "date_iso": _iso(match.group("d")),
                         "time": _clock(match.group("t"), match.group("ampm")),
                         "author": author.group("author").strip() if author else None,
                         "text": author.group("text") if author else match.group("rest"),
                         "system": author is None})
    return messages, max(formats, key=formats.get) if formats else "desconhecido"


def _transcript(folder: Path | None, name: str, sha: str | None) -> dict[str, Any] | None:
    if folder is None:
        return None
    stem = name.rsplit(".", 1)[0]
    for candidate in (f"{name}.json", f"{stem}.json", f"{name}.txt", f"{stem}.txt"):
        path = folder / candidate
        if not path.is_file():
            continue
        if path.suffix == ".txt":
            return {"file": candidate, "text": path.read_text(encoding="utf-8-sig").strip(), "status": "texto fornecido, origem a declarar"}
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if sha and data.get("source_sha256") not in (None, sha):
            return {"file": candidate, "text": "", "status": "transcrição de outro arquivo (SHA-256 diverge): não usada"}
        parts = []
        for segment in data.get("segments", []):
            stamp = f"[{segment['start_ms'] // 60000:02d}:{segment['start_ms'] // 1000 % 60:02d}]"
            if segment.get("type") == "speech":
                parts.append(f"{stamp} {segment.get('speaker_label', 'Falante')}: {segment.get('text', '')}")
            elif segment.get("type") == "inaudible":
                parts.append(f"{stamp} [inaudível]")
        automatic = data.get("source") == "asr_local" and (data.get("conference") or {}).get("status") in (None, "none")
        return {"file": candidate, "text": "\n".join(parts),
                "status": "transcrição automática — não conferida" if automatic else "transcrição registrada"}
    return None


def build_timeline(export: Path, transcripts: Path | None = None) -> dict[str, Any]:
    source = Source(export)
    chat = source.chat_name()
    messages, style = parse_chat(source.read_text(chat))
    cited: set[str] = set()
    pending: list[dict[str, Any]] = []
    counts = {"anexos_citados": 0, "presentes": 0, "ausentes": 0, "transcritos": 0, "midia_oculta": 0, "apagadas": 0}
    for message in messages:
        message["attachments"] = []
        names = [m.group("name").strip() for regex in (ATTACHED_RE, IOS_ATTACHED_RE) for m in regex.finditer(message["text"])]
        for name in dict.fromkeys(names):
            counts["anexos_citados"] += 1
            cited.add(name)
            present = name in source.files
            sha = source.sha256(name) if present else None
            entry = {"name": name, "kind": _kind(name), "present": present, "sha256": sha}
            counts["presentes" if present else "ausentes"] += 1
            if entry["kind"] in {"audio", "video"} and present:
                entry["transcript"] = _transcript(transcripts, name, sha)
                if entry["transcript"] and entry["transcript"]["text"]:
                    counts["transcritos"] += 1
                else:
                    pending.append({"name": name, "kind": entry["kind"], "line": message["line"], "sha256": sha})
            message["attachments"].append(entry)
        if OMITTED_RE.search(message["text"]):
            message["media_omitted"] = True
            counts["midia_oculta"] += 1
        if DELETED_RE.search(message["text"]):
            message["deleted"] = True
            counts["apagadas"] += 1
    authors: dict[str, int] = {}
    for message in messages:
        if message["author"]:
            authors[message["author"]] = authors.get(message["author"], 0) + 1
    unreferenced = sorted(n for n in source.files if n not in cited and n != chat)
    dated = [m["date_iso"] for m in messages if m["date_iso"]]
    return {"schema_version": "1.0", "source": str(export), "chat_file": chat, "chat_sha256": source.sha256(chat),
            "format": style, "messages_total": len(messages), "lines_total": len(source.read_text(chat).splitlines()),
            "period": {"first": min(dated) if dated else None, "last": max(dated) if dated else None},
            "authors": authors, "counts": counts, "pending_media": pending, "unreferenced_files": unreferenced,
            "messages": messages,
            "notes": ["Autor é o nome gravado no aparelho de quem exportou, não identidade verificada.",
                      "Datas no padrão dia/mês da exportação; conferir o idioma do aparelho em caso de dúvida.",
                      "Áudio e vídeo sem transcrição seguem pendentes na matriz de cobertura (um item por arquivo)."]}


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", "<br>")


def timeline_markdown(timeline: dict[str, Any]) -> str:
    counts = timeline["counts"]
    lines = [f"# Linha do tempo — {timeline['chat_file']}", "",
             f"- Arquivo: `{timeline['chat_file']}` · SHA-256 `{timeline['chat_sha256']}` · {timeline['lines_total']} linhas · "
             f"{timeline['messages_total']} mensagens · formato {timeline['format']}",
             f"- Período: {timeline['period']['first']} a {timeline['period']['last']}",
             "- Autores (nome no aparelho): " + "; ".join(f"{a} ({n})" for a, n in sorted(timeline["authors"].items(), key=lambda kv: -kv[1])),
             f"- Anexos citados: {counts['anexos_citados']} · presentes {counts['presentes']} · ausentes {counts['ausentes']} · "
             f"áudio/vídeo transcritos {counts['transcritos']} · sem transcrição {len(timeline['pending_media'])} · "
             f"mídia ocultada na exportação {counts['midia_oculta']} · mensagens apagadas {counts['apagadas']}",
             f"- Arquivos do pacote não citados em mensagem: {len(timeline['unreferenced_files'])}"
             + (" (" + ", ".join(timeline["unreferenced_files"][:20]) + ("…" if len(timeline["unreferenced_files"]) > 20 else "") + ")"
                if timeline["unreferenced_files"] else ""), "",
             "| Linha | Data | Hora | Autor | Mensagem |", "|---|---|---|---|---|"]
    for message in timeline["messages"]:
        body = message["text"]
        for attachment in message["attachments"]:
            if not attachment["present"]:
                body += f"\n[anexo ausente do pacote: {attachment['name']} · {attachment['kind']}]"
                continue
            body += f"\n[anexo: {attachment['name']} · {attachment['kind']} · sha {attachment['sha256'][:12]}]"
            transcript = attachment.get("transcript")
            if attachment["kind"] in {"audio", "video"}:
                if transcript and transcript["text"]:
                    body += f"\n[{transcript['status']}]\n{transcript['text']}"
                else:
                    body += "\n[sem transcrição: pendente na matriz]" + (f" ({transcript['status']})" if transcript else "")
        span = message["lines"]
        where = str(span[0]) if span[0] == span[1] else f"{span[0]}–{span[1]}"
        lines.append(f"| {where} | {message['date']} | {message['time']} | {_cell(message['author'] or '(sistema)')} | {_cell(body)} |")
    lines += ["", "## Áudios e vídeos sem transcrição", ""]
    lines += [f"- {p['name']} ({p['kind']}, linha {p['line']})" for p in timeline["pending_media"]] or ["- nenhum"]
    lines += ["", *[f"> {note}" for note in timeline["notes"]], ""]
    return "\n".join(lines)


def write_timeline(export: Path, out_dir: Path, transcripts: Path | None = None) -> dict[str, Any]:
    timeline = build_timeline(export, transcripts)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "whatsapp_timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "whatsapp_timeline.md").write_text(timeline_markdown(timeline), encoding="utf-8")
    summary = {k: v for k, v in timeline.items() if k != "messages"}
    summary["written"] = [str(out_dir / "whatsapp_timeline.md"), str(out_dir / "whatsapp_timeline.json")]
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Linha do tempo de exportação do WhatsApp com anexos e transcrições")
    parser.add_argument("exportacao", type=Path, help=".txt exportado, pasta ou .zip da exportação")
    parser.add_argument("--transcricoes", type=Path, help="Pasta com <anexo>.json (media_transcript) ou <anexo>.txt")
    parser.add_argument("--saida", type=Path, help="Pasta para whatsapp_timeline.md/.json (sem ela, imprime o resumo)")
    args = parser.parse_args(argv)
    try:
        if args.saida:
            result = write_timeline(args.exportacao, args.saida, args.transcricoes)
        else:
            timeline = build_timeline(args.exportacao, args.transcricoes)
            result = {k: v for k, v in timeline.items() if k != "messages"}
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, json.JSONDecodeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
