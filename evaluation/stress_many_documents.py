"""Diagnóstico de envio volumoso: muitos uploads heterogêneos ingeridos um a um no mesmo caso.

    python evaluation/stress_many_documents.py PASTA_TEMPORARIA [N_TEXTOS] [--batch] [--check]

--batch usa ingest_batch.py (pasta inteira); sem ele, um run_ingest por arquivo, como um
agente faria. --check falha se algum envio não estiver no caso (aceito ou recusado com
motivo), se a leitura em lotes não cobrir todas as páginas, se o relatório de auditoria
omitir documentos ou se o disco passar de 0,25 MB por arquivo enviado (+5 MB).

Arquivos sintéticos: textos distintos, nomes repetidos em pastas diferentes, cópia
idêntica, PDF de 30 páginas, ZIP com PDFs, ZIP acima do limite, e-mail com anexo, PDF
com senha, áudio e formatos comuns ainda não aceitos. Mede o que chega à memória, à
leitura em lotes e à matriz de cobertura, além do tempo e do disco. A pasta indicada
é apagada e recriada. Ver docs/PLANO_MUITOS_DOCUMENTOS.md.
"""
import email.message, hashlib, json, shutil, sys, time, zipfile, io
from pathlib import Path
CORE = Path(__file__).resolve().parents[1] / "skills" / "legal-process-parser"
sys.path.insert(0, str(CORE))
from scripts.ingest_document import run_ingest
from scripts.case_packet import reading_packet
from scripts.evidence_coverage import write_matrix
from tests.test_pje_ingestion import text_pdf, make_valid_png

from scripts.ingest_batch import ingest_batch
from scripts.intake_ledger import load_ledger, unaccounted
from scripts.corpus_reports import report_omissions
flags = {a for a in sys.argv[1:] if a.startswith("--")}
positional = [a for a in sys.argv[1:] if not a.startswith("--")]
root = Path(positional[0]); shutil.rmtree(root, ignore_errors=True)
up = root / "uploads"; up.mkdir(parents=True); out = root / "saida"
N = int(positional[1]) if len(positional) > 1 else 40
files = []
def add(name, data):
    p = up / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data); files.append(p)
for i in range(N):
    add(f"doc_{i:03d}.txt", f"Documento sintético {i}. Fato exclusivo F{i:03d} ocorrido em {1+i%28:02d}/03/2026.".encode())
add("a/declaracao.txt", "Declaração A: testemunha viu a queda.".encode())
add("b/declaracao.txt", "Declaração B: testemunha nega a queda.".encode())
add("copia_identica_doc_000.txt", (up / "doc_000.txt").read_bytes())
add("processo.pdf", text_pdf([f"PAGINA {n} do processo sintetico com fato P{n}" for n in range(1, 31)]))
z = io.BytesIO()
with zipfile.ZipFile(z, "w") as a:
    for k in range(3):
        a.writestr(f"anexos/laudo_{k}.pdf", text_pdf([f"LAUDO {k} conclusao sintetica"]))
    a.writestr("anexos/nota.txt", "Nota sintética dentro do ZIP.")
add("anexos.zip", z.getvalue())
z = io.BytesIO()
with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as a:
    a.writestr("grande/video_cftv.bin", b"\0" * (70 * 1024 * 1024))
    a.writestr("grande/importante.txt", "Texto importante dentro de ZIP grande.")
add("pacote_grande.zip", z.getvalue())
m = email.message.EmailMessage(); m["From"]="rh@x.sintetico"; m["To"]="y@x.sintetico"; m["Subject"]="CAT"; m.set_content("Segue CAT.")
m.add_attachment(text_pdf(["CAT sintetica anexada ao e-mail"]), maintype="application", subtype="pdf", filename="cat.pdf")
add("email_cat.eml", m.as_bytes())
try:
    from pypdf import PdfWriter, PdfReader
    w = PdfWriter(); w.append(PdfReader(io.BytesIO(text_pdf(["Prontuario protegido"])))); w.encrypt("senha")
    b = io.BytesIO(); w.write(b); add("prontuario_senha.pdf", b.getvalue())
except Exception as e:
    print("encrypt fail", e)
add("audio_whatsapp.ogg", b"OggS\x00\x02" + b"\x00"*20 + b"x")
add("foto_iphone.heic", b"\x00\x00\x00\x18ftypheic" + b"\x00"*16)
add("foto.gif", b"GIF89a" + b"\x00"*16)
add("contrato_antigo.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00"*32)
add("planilha_antiga.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x01"*32)
add("apresentacao.pptx", b"PK\x03\x04" + b"\x00"*30)
add("email_outlook.msg", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x02"*32)
add("provas.rar", b"Rar!\x1a\x07\x00" + b"\x00"*16)
add("foto_png.png", make_valid_png(8, 8))
results, times = [], []
if "--batch" in flags:
    t = time.perf_counter()
    ingest_batch(up, out, task="audit")
    times.append(round(time.perf_counter() - t, 3))
    files_to_ingest = []
else:
    files_to_ingest = files
for index, f in enumerate(files_to_ingest):
    t = time.perf_counter()
    try:
        r = run_ingest(f, out, task="audit" if index == len(files_to_ingest) - 1 else "ingest",
                       source_label=f.relative_to(up).as_posix())
        results.append((f.relative_to(up).as_posix(), r["status"], None))
    except Exception as e:
        results.append((f.relative_to(up).as_posix(), "ERRO", f"{type(e).__name__}: {str(e)[:110]}"))
    times.append(round(time.perf_counter() - t, 3))
mem = json.loads((out / "case_memory.json").read_text())
docs = {d["sha256"]: d for d in mem["documents"]}
names_in_memory = sorted(d["name"] for d in mem["documents"])
seen_pages, offset = set(), 0
while offset is not None:
    p = reading_packet(out, offset=offset, max_chars=12000)
    seen_pages.update(s["page_id"] for s in p["segments"]); offset = p["next_offset"]
total_pages = sum(len(d["pages"]) for d in mem["documents"])
matrix = write_matrix(out, mem)
def du(p): return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
uploaded = {f.relative_to(up).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
missing = unaccounted(uploaded, mem, load_ledger(out))
audit_omits = report_omissions((out / "relatorio_auditoria.md").read_text(encoding="utf-8"), mem) if (out / "relatorio_auditoria.md").exists() else ["sem relatório"]
summary = {"mode": "batch" if "--batch" in flags else "per_file",
  "uploads_unaccounted": missing, "audit_report_omissions": len(audit_omits),
  "refused_recorded": sum(e["status"] == "recusado" for e in load_ledger(out)["entries"]),
  "uploads": len(files), "errors": [r for r in results if r[1] == "ERRO"],
  "documents_in_memory": len(mem["documents"]), "unique_sha_uploaded": len({hashlib.sha256(f.read_bytes()).hexdigest() for f in files}),
  "pages_in_memory": total_pages, "pages_seen_in_reading": len(seen_pages),
  "matrix_items": len(matrix["items"]), "matrix_status": matrix["status"], "matrix_counts": matrix["counts"],
  "declaracao_entries": [n for n in names_in_memory if "declaracao" in n],
  "time_first5": times[:5], "time_last5": times[-5:], "time_total": round(sum(times), 1),
  "disk_uploads_mb": round(du(up)/1e6, 2), "disk_output_mb": round(du(out)/1e6, 2),
  "versions": len(list((out / "versions").iterdir())) if (out / "versions").exists() else 0,
}
print(json.dumps(summary, ensure_ascii=False, indent=1))
if "--check" in flags:
    problems = []
    if missing:
        problems.append(f"envios sem registro: {missing}")
    if summary["pages_seen_in_reading"] != summary["pages_in_memory"]:
        problems.append("leitura em lotes não cobriu todas as páginas")
    if audit_omits:
        problems.append(f"relatório de auditoria omite {len(audit_omits)} documentos")
    if summary["disk_output_mb"] > 0.25 * len(files) + 5:
        problems.append(f"disco {summary['disk_output_mb']} MB acima do limite linear")
    if problems:
        print("FALHA: " + " | ".join(problems))
        sys.exit(1)
    print("OK: todos os envios registrados, leitura completa, relatório do caso inteiro e disco linear")
