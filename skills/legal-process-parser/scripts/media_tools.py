"""Local, offline helpers to examine audio/video evidence; nothing leaves the machine.

ffprobe/ffmpeg measure, convert and extract frames; transcription uses faster-whisper
only with a model already installed (local_files_only), never downloading one. Every
output is a draft sidecar for schemas/media_transcript.schema.json: an automatic
transcript stays "not conferred" and frames still need a visual description by the
host's vision or a person. The media file is evidence: never executed, only read.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

try:
    from .document_formats import inspect_format, media_kind
    from .media_evidence import MAX_FRAME_INTERVAL_MS
except ImportError:
    from document_formats import inspect_format, media_kind
    from media_evidence import MAX_FRAME_INTERVAL_MS

TIMEOUT = 3600
NO_DIARIZATION = ("Sem separação automática de falantes: o rótulo único 'Falante 1' não distingue interlocutores; "
                  "revisar por escuta e renumerar antes de usar atribuições de fala.")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _binary(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f"{name} indisponível nesta máquina; registrar a tentativa local como 'unavailable'")
    return found


def _run(args: list[str]) -> subprocess.CompletedProcess:
    # List arguments, no shell: file names from the records are never interpreted.
    return subprocess.run(args, capture_output=True, text=True, timeout=TIMEOUT, check=False)


def _media_input(path: Path) -> Path:
    path = path.resolve()
    if inspect_format(path) != "audio_video":
        raise ValueError("Arquivo não é áudio/vídeo suportado")
    return path


def probe(path: Path) -> dict[str, Any]:
    path = _media_input(path)
    result = _run([_binary("ffprobe"), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", "--", str(path)])
    if result.returncode != 0:
        raise RuntimeError("ffprobe não conseguiu ler a mídia: " + result.stderr.strip()[:300])
    info = json.loads(result.stdout or "{}")
    streams = info.get("streams", [])
    duration = float((info.get("format") or {}).get("duration") or 0)
    return {"source_sha256": _sha256(path), "media_kind": media_kind(path), "duration_ms": int(round(duration * 1000)),
            "has_audio": any(s.get("codec_type") == "audio" for s in streams),
            "has_video": any(s.get("codec_type") == "video" for s in streams),
            "codecs": sorted({str(s.get("codec_name")) for s in streams if s.get("codec_name")}),
            "tool_reference": "ffprobe (local)"}


def normalize(path: Path, out_dir: Path) -> Path:
    """Mono 16 kHz WAV for transcription; the original is preserved untouched."""
    path = _media_input(path)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / (_sha256(path)[:16] + "_16k.wav")
    result = _run([_binary("ffmpeg"), "-nostdin", "-y", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000", str(target)])
    if result.returncode != 0 or not target.is_file():
        raise RuntimeError("ffmpeg não converteu a trilha de áudio: " + result.stderr.strip()[:300])
    return target


def chunk(wav: Path, out_dir: Path, seconds: int = 600) -> list[dict[str, Any]]:
    """Fixed-length pieces for long recordings; each piece keeps its offset in the original."""
    out_dir.mkdir(parents=True, exist_ok=True)
    pattern = out_dir / (wav.stem + "_%04d.wav")
    result = _run([_binary("ffmpeg"), "-nostdin", "-y", "-v", "error", "-i", str(wav), "-f", "segment",
                   "-segment_time", str(seconds), "-c", "copy", str(pattern)])
    if result.returncode != 0:
        raise RuntimeError("ffmpeg não dividiu a gravação: " + result.stderr.strip()[:300])
    pieces = sorted(out_dir.glob(wav.stem + "_*.wav"))
    return [{"path": str(piece), "offset_ms": index * seconds * 1000} for index, piece in enumerate(pieces)]


def frames(path: Path, out_dir: Path, interval_ms: int = 3000, scene_threshold: float = 0.3) -> dict[str, Any]:
    """Frames at a fixed interval plus scene changes, with instants, for the vision review."""
    path = _media_input(path)
    if not 0 < interval_ms <= MAX_FRAME_INTERVAL_MS:
        raise ValueError(f"interval_ms entre 1 e {MAX_FRAME_INTERVAL_MS}")
    info = probe(path)
    if not info["has_video"]:
        raise ValueError("Mídia sem trilha de vídeo")
    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = _binary("ffmpeg")
    instants: set[int] = set(range(0, max(info["duration_ms"], 1), interval_ms))
    scene = _run([ffmpeg, "-nostdin", "-v", "info", "-i", str(path), "-vf", f"select='gt(scene,{scene_threshold})',showinfo",
                  "-f", "null", "-"])
    for match in re.finditer(r"pts_time:([0-9.]+)", scene.stderr or ""):
        instants.add(int(float(match.group(1)) * 1000))
    records = []
    for t_ms in sorted(t for t in instants if t < max(info["duration_ms"], 1)):
        target = out_dir / f"frame_{t_ms:09d}.png"
        result = _run([ffmpeg, "-nostdin", "-y", "-v", "error", "-ss", f"{t_ms / 1000:.3f}", "-i", str(path),
                       "-frames:v", "1", str(target)])
        if result.returncode == 0 and target.is_file():
            records.append({"t_ms": t_ms, "path": str(target), "image_sha256": _sha256(target), "description": ""})
    return {"source_sha256": info["source_sha256"], "duration_ms": info["duration_ms"],
            "frame_sampling": {"method": f"intervalo fixo de {interval_ms} ms + mudança de cena (limiar {scene_threshold})",
                               "interval_ms": interval_ms},
            "frames": records,
            "next_step": "Descrever cada quadro pela visão da sessão ou por pessoa (sem inferir identidade, intenção ou culpa)."}


def segments_to_sidecar(raw_segments: list[dict[str, Any]], *, source_sha256: str, kind: str, duration_ms: int,
                        tool_reference: str) -> dict[str, Any]:
    """Turn ASR output into a gap-free draft: silences are explicit, never left as holes."""
    segments: list[dict[str, Any]] = []
    position = 0
    for raw in sorted(raw_segments, key=lambda item: item["start_ms"]):
        start, end = max(int(raw["start_ms"]), position), min(int(raw["end_ms"]), duration_ms)
        if end <= start:
            continue
        if start > position:
            segments.append({"start_ms": position, "end_ms": start, "type": "silence"})
        text = str(raw.get("text") or "").strip()
        if text:
            segments.append({"start_ms": start, "end_ms": end, "type": "speech", "speaker_label": "Falante 1",
                             "text": text, "confidence": raw.get("confidence", "medium")})
        else:
            segments.append({"start_ms": start, "end_ms": end, "type": "inaudible"})
        position = end
    if duration_ms > position:
        segments.append({"start_ms": position, "end_ms": duration_ms, "type": "silence"})
    sidecar = {"schema_version": "1.0", "source_sha256": source_sha256, "media_kind": kind, "duration_ms": duration_ms,
               "language": "pt-BR", "source": "asr_local", "tool_reference": tool_reference,
               "conference": {"status": "none"}, "speakers": [{"label": "Falante 1"}], "segments": segments,
               "limitations": [NO_DIARIZATION]}
    if kind == "video":
        sidecar["frame_sampling"] = {"method": "preencher com media_tools.py frames", "interval_ms": 3000}
        sidecar["frames"] = []
    return sidecar


def _confidence(avg_logprob: float | None) -> str:
    if avg_logprob is None:
        return "medium"
    return "high" if avg_logprob > -0.4 else ("medium" if avg_logprob > -1.0 else "low")


def transcribe(path: Path, model: str, *, language: str = "pt", work_dir: Path | None = None) -> dict[str, Any]:
    """Local transcription with an installed faster-whisper model; never downloads weights."""
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError as error:
        raise RuntimeError("faster-whisper não instalado; registrar a tentativa local como 'unavailable'") from error
    info = probe(path)
    wav = normalize(path, work_dir or Path(path).resolve().parent / ".media_work")
    try:
        engine = WhisperModel(model, device="cpu", compute_type="int8", local_files_only=True)
    except Exception as error:  # model missing locally is an observed failure, not a reason to download
        raise RuntimeError(f"Modelo '{model}' não está instalado localmente ({type(error).__name__}); nenhum download foi feito") from error
    pieces, _ = engine.transcribe(str(wav), language=language, vad_filter=True, word_timestamps=False)
    raw = [{"start_ms": int(p.start * 1000), "end_ms": int(p.end * 1000), "text": p.text,
            "confidence": _confidence(getattr(p, "avg_logprob", None))} for p in pieces]
    return segments_to_sidecar(raw, source_sha256=info["source_sha256"], kind=info["media_kind"],
                               duration_ms=info["duration_ms"], tool_reference=f"faster-whisper {model} (local, local_files_only)")


def skeleton(path: Path, source: str = "host_transcription") -> dict[str, Any]:
    """Empty sidecar bound to the media hash, for a transcript made by the session or a person."""
    info = probe(path)
    sidecar = segments_to_sidecar([], source_sha256=info["source_sha256"], kind=info["media_kind"],
                                  duration_ms=info["duration_ms"], tool_reference="preencher: ferramenta ou pessoa que transcreveu")
    sidecar.update(source=source, segments=[], limitations=[])
    return sidecar


def main() -> int:
    parser = argparse.ArgumentParser(description="Ferramentas locais de mídia (ffprobe/ffmpeg/faster-whisper), sem envio a terceiros.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("probe", "skeleton"):
        sub.add_parser(name).add_argument("media", type=Path)
    frame_cmd = sub.add_parser("frames")
    frame_cmd.add_argument("media", type=Path)
    frame_cmd.add_argument("--out", type=Path, required=True)
    frame_cmd.add_argument("--interval-ms", type=int, default=3000)
    frame_cmd.add_argument("--scene-threshold", type=float, default=0.3)
    trans_cmd = sub.add_parser("transcribe")
    trans_cmd.add_argument("media", type=Path)
    trans_cmd.add_argument("--model", required=True, help="Nome ou caminho de modelo faster-whisper já instalado")
    trans_cmd.add_argument("--language", default="pt")
    trans_cmd.add_argument("--out", type=Path, required=True, help="Arquivo JSON da transcrição (rascunho a conferir)")
    args = parser.parse_args()
    try:
        if args.command == "probe":
            result: Any = probe(args.media)
        elif args.command == "skeleton":
            result = skeleton(args.media)
        elif args.command == "frames":
            result = frames(args.media, args.out, args.interval_ms, args.scene_threshold)
        else:
            result = transcribe(args.media, args.model, language=args.language)
            args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (RuntimeError, ValueError, OSError) as error:
        print(json.dumps({"error": str(error), "attempt_result": "unavailable" if "indispon" in str(error) or "não instalado" in str(error) else "failed"},
                         ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
