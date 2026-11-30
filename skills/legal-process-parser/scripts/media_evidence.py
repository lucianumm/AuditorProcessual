"""Validate and render audited audio/video transcripts bound to the media SHA-256.

A transcript sidecar is the only way to resolve AUDIO_TRANSCRIPTION_REQUIRED. It must
cover the whole duration without unexplained gaps, keep neutral speaker labels and,
for video, list the examined frames with their instants. Automatic transcription is
accepted as an examination layer but stays marked as not conferred. Nothing here
sends media to third parties or decodes audio; see media_tools.py for local tools.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

SOURCES = {"asr_local", "host_transcription", "human_transcript", "external_authorized"}
AUTOMATIC_SOURCES = {"asr_local", "host_transcription", "external_authorized"}
SEGMENT_TYPES = {"speech", "inaudible", "silence", "other_sound"}
CONFIDENCE = {"high", "medium", "low"}
IDENTITY_BASES = {"self_identified_in_recording", "informed_by_user"}
NEUTRAL_SPEAKER_RE = re.compile(r"^Falante [1-9][0-9]*$")
GAP_TOLERANCE_MS = 500
MAX_FRAME_INTERVAL_MS = 10000
AUTOMATIC_LIMITATION = "Transcrição automática — não conferida por escuta; trecho decisivo exige conferência."


def clock(ms: int) -> str:
    seconds, millis = divmod(int(ms), 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"


def _int(value: Any, field: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{field}: inteiro não negativo em milissegundos obrigatório")
    return value


def validate_media_transcript(payload: Any, source_sha256: str, kind: str) -> list[str]:
    """Return every contract error; an empty list means the transcript can resolve the media."""
    if not isinstance(payload, dict):
        return ["transcrição: objeto JSON obrigatório"]
    errors: list[str] = []
    if payload.get("source_sha256") != source_sha256:
        errors.append("source_sha256 não corresponde à mídia ingerida; refazer ou vincular à fonte correta")
    if payload.get("media_kind") != kind:
        errors.append(f"media_kind deve ser '{kind}' para este arquivo")
    duration = payload.get("duration_ms")
    if type(duration) is not int or duration <= 0:
        errors.append("duration_ms: duração positiva em milissegundos obrigatória")
        duration = 0
    source = payload.get("source")
    if source not in SOURCES:
        errors.append(f"source deve ser um de {sorted(SOURCES)}")
    if not str(payload.get("tool_reference") or "").strip():
        errors.append("tool_reference: indicar a ferramenta ou pessoa que efetivamente transcreveu")
    if source == "external_authorized" and not str(payload.get("authorization_ref") or "").strip():
        errors.append("external_authorized exige authorization_ref (autorização expressa do usuário para envio a terceiro)")
    speakers = payload.get("speakers", [])
    identities: dict[str, Any] = {}
    if not isinstance(speakers, list):
        errors.append("speakers: lista obrigatória")
        speakers = []
    for speaker in speakers:
        label = speaker.get("label") if isinstance(speaker, dict) else None
        if not isinstance(label, str) or not NEUTRAL_SPEAKER_RE.match(label):
            errors.append("speakers: rótulo neutro 'Falante N' obrigatório")
            continue
        if speaker.get("identity") and speaker.get("identity_basis") not in IDENTITY_BASES:
            errors.append(f"{label}: identidade só com identity_basis {sorted(IDENTITY_BASES)}; nunca inferida pela voz")
        identities[label] = speaker
    segments = payload.get("segments")
    if not isinstance(segments, list) or not segments:
        errors.append("segments: transcrição integral com marcação de tempo obrigatória")
        segments = []
    position = 0
    for index, segment in enumerate(segments):
        name = f"segments[{index}]"
        if not isinstance(segment, dict):
            errors.append(f"{name}: registro inválido")
            continue
        try:
            start, end = _int(segment.get("start_ms"), name + ".start_ms"), _int(segment.get("end_ms"), name + ".end_ms")
        except ValueError as error:
            errors.append(str(error))
            continue
        if end <= start:
            errors.append(f"{name}: end_ms deve ser maior que start_ms")
        if start - position > GAP_TOLERANCE_MS:
            errors.append(f"{name}: lacuna sem registro entre {clock(position)} e {clock(start)}; marcar silêncio ou inaudível")
        if start < position - GAP_TOLERANCE_MS:
            errors.append(f"{name}: segmentos fora de ordem ou sobrepostos")
        position = max(position, end)
        kind_value = segment.get("type", "speech")
        if kind_value not in SEGMENT_TYPES:
            errors.append(f"{name}: type deve ser um de {sorted(SEGMENT_TYPES)}")
        if kind_value == "speech":
            label = segment.get("speaker_label")
            if not isinstance(label, str) or not NEUTRAL_SPEAKER_RE.match(label):
                errors.append(f"{name}: speaker_label neutro 'Falante N' obrigatório; nome só em speakers com base declarada")
            if not str(segment.get("text") or "").strip():
                errors.append(f"{name}: fala sem texto; usar type inaudible quando não compreensível")
        if segment.get("confidence", "medium") not in CONFIDENCE:
            errors.append(f"{name}: confidence deve ser high, medium ou low")
    if duration and segments and duration - position > GAP_TOLERANCE_MS:
        errors.append(f"transcrição termina em {clock(position)}, antes do fim da mídia ({clock(duration)})")
    if duration and position - duration > GAP_TOLERANCE_MS:
        errors.append("segmentos ultrapassam a duração declarada da mídia")
    if kind == "video":
        errors.extend(_frame_errors(payload, duration))
    conference = payload.get("conference", {"status": "none"})
    if not isinstance(conference, dict) or conference.get("status") not in {"none", "partial", "full"}:
        errors.append("conference.status deve ser none, partial ou full")
    elif conference.get("status") != "none" and not str(conference.get("by") or "").strip():
        errors.append("conference: indicar quem conferiu por escuta (by)")
    return errors


def _frame_errors(payload: dict, duration: int) -> list[str]:
    errors: list[str] = []
    sampling = payload.get("frame_sampling")
    interval = sampling.get("interval_ms") if isinstance(sampling, dict) else None
    if type(interval) is not int or not 0 < interval <= MAX_FRAME_INTERVAL_MS:
        errors.append(f"frame_sampling.interval_ms: intervalo fixo entre 1 e {MAX_FRAME_INTERVAL_MS} ms obrigatório")
        interval = MAX_FRAME_INTERVAL_MS
    if not str((sampling or {}).get("method") or "").strip():
        errors.append("frame_sampling.method: descrever o método (ex.: mudança de cena + intervalo fixo)")
    frames = payload.get("frames")
    if not isinstance(frames, list) or not frames:
        return errors + ["frames: vídeo exige quadros examinados com instante e descrição"]
    instants = []
    for index, frame in enumerate(frames):
        if not isinstance(frame, dict) or type(frame.get("t_ms")) is not int or not 0 <= frame["t_ms"] <= max(duration, 0):
            errors.append(f"frames[{index}]: t_ms dentro da duração obrigatório")
            continue
        if not str(frame.get("description") or "").strip():
            errors.append(f"frames[{index}]: descrição do que se observa obrigatória")
        instants.append(frame["t_ms"])
    if instants != sorted(instants):
        errors.append("frames: instantes fora de ordem")
    limit = int(interval * 1.5)
    for left, right in zip([0, *sorted(instants)], [*sorted(instants), duration]):
        if right - left > limit:
            errors.append(f"frames: trecho de {clock(left)} a {clock(right)} sem quadro examinado (intervalo declarado {interval} ms)")
            break
    return errors


def render_media_layer(payload: dict) -> str:
    """Readable, deterministic layer that reading packets export and receipts hash."""
    conference = (payload.get("conference") or {}).get("status", "none")
    lines = [f"[Transcrição de {'vídeo' if payload.get('media_kind') == 'video' else 'áudio'} | fonte: {payload['source']} | "
             f"ferramenta: {payload['tool_reference']} | conferência por escuta: {conference}]"]
    for speaker in payload.get("speakers", []):
        if speaker.get("identity"):
            lines.append(f"{speaker['label']} = {speaker['identity']} (base: {speaker['identity_basis']})")
    for segment in payload["segments"]:
        span = f"[{clock(segment['start_ms'])}–{clock(segment['end_ms'])}]"
        kind = segment.get("type", "speech")
        if kind == "speech":
            low = " (baixa confiança)" if segment.get("confidence") == "low" else ""
            lines.append(f"{span} {segment['speaker_label']}: {segment['text'].strip()}{low}")
        else:
            label = {"inaudible": "inaudível", "silence": "silêncio", "other_sound": "som não verbal"}[kind]
            detail = f" — {segment['text'].strip()}" if str(segment.get("text") or "").strip() else ""
            lines.append(f"{span} [{label}]{detail}")
    if payload.get("frames"):
        lines.append("[Quadros examinados]")
        for frame in payload["frames"]:
            visible = f" | texto visível: {frame['visible_text'].strip()}" if str(frame.get("visible_text") or "").strip() else ""
            lines.append(f"[{clock(frame['t_ms'])}] {frame['description'].strip()}{visible}")
    return "\n".join(lines)


def media_state(kind: str, payload: dict | None = None, sidecar_sha256: str | None = None) -> dict[str, Any]:
    """Page-level media record; without a valid transcript the layer stays pending."""
    if payload is None:
        return {"required": True, "kind": kind, "transcript_checked": False, "frames_checked": False,
                "layer_text": "", "limitations": ["Transcrição não registrada; mídia identificada não equivale a mídia examinada."]}
    conference = (payload.get("conference") or {}).get("status", "none")
    automatic = payload["source"] in AUTOMATIC_SOURCES
    limitations = [str(item) for item in payload.get("limitations", []) if str(item).strip()]
    if automatic and conference != "full":
        limitations.insert(0, AUTOMATIC_LIMITATION)
    inaudible = sum(s["end_ms"] - s["start_ms"] for s in payload["segments"] if s.get("type") == "inaudible")
    if inaudible:
        limitations.append(f"Trechos inaudíveis somam {clock(inaudible)}.")
    return {"required": True, "kind": kind, "transcript_checked": True,
            "frames_checked": kind != "video" or bool(payload.get("frames")),
            "source": payload["source"], "tool_reference": payload["tool_reference"],
            "authorization_ref": payload.get("authorization_ref"), "duration_ms": payload["duration_ms"],
            "conference": conference, "automatic": automatic, "inaudible_ms": inaudible,
            "segments": len(payload["segments"]), "frames": len(payload.get("frames", [])),
            "sidecar_sha256": sidecar_sha256, "layer_text": render_media_layer(payload),
            "limitations": limitations}


def load_media_transcript(path: Path, source_sha256: str, kind: str) -> dict[str, Any]:
    raw = path.read_bytes()
    try:
        payload = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Transcrição de mídia inválida: {path.name} ({error})") from error
    errors = validate_media_transcript(payload, source_sha256, kind)
    try:
        import jsonschema  # noqa: F401  # optional: ingestion never depends on it
    except ImportError:
        pass
    else:
        try:
            from .contracts import validate_contract
        except ImportError:
            from contracts import validate_contract
        errors.extend(validate_contract(payload, "media_transcript.schema.json"))
    if errors:
        raise ValueError("Transcrição de mídia recusada: " + "; ".join(errors))
    return media_state(kind, payload, hashlib.sha256(raw).hexdigest())
