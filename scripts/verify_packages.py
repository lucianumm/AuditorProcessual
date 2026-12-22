"""Unpack each distribution and execute it without imports from the checkout."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile
import hashlib
from datetime import datetime, timezone


import re
import shutil

PACKAGE_DIRS = ("scripts/", "references/", "schemas/", "templates/", "routing/", "adapters/", "skills/")
ENTRY_DOC_RE = re.compile(r"^[A-Z][A-Z_]+\.md$")
PLATFORM_ENTRIES = {"GEMINI.md", "SKILL.md"}


def unresolved_references(root):
    """Paths named in the package's own entry documents that do not exist after extraction.

    A path resolves from the package root, from the referencing document, or from the core
    (docs write core paths as references/..., scripts/...). The routing table of the universal
    entry lists every platform's adapter on purpose, so those rows are not required here.
    """
    cores = [p.parent.parent for p in root.rglob("scripts/ingest_document.py")]
    missing = []
    docs = [p for p in root.iterdir() if p.is_file() and p.suffix == ".md"]
    docs += [p for p in root.rglob("adapters/*/*.md")]
    for doc in docs:
        text = doc.read_text(encoding="utf-8")
        tokens = re.findall(r"`([^`\s]+)`", text) + re.findall(r"\]\(([^)\s#]+)\)", text)
        for token in tokens:
            token = token.strip().rstrip(".,;:")
            if "://" in token or any(c in token for c in "<>*{}") or token.startswith(("-", "/")):
                continue
            if not (token.startswith(PACKAGE_DIRS) or ENTRY_DOC_RE.match(token)):
                continue
            if doc.name == "AI_ENTRYPOINT.md" and (token.startswith("adapters/") or token in PLATFORM_ENTRIES):
                continue  # routing table: one row per platform, each shipped in its own package
            candidates = [root / token, doc.parent / token, *[core / token for core in cores]]
            if not any(c.exists() for c in candidates):
                missing.append(f"{doc.relative_to(root).as_posix()}: {token}")
    return sorted(set(missing))


def run_mcp_manifest_literally(root, environment):
    """Start the server exactly as the extracted .mcp.json says and complete an initialize."""
    manifest = json.loads((root / ".mcp.json").read_text(encoding="utf-8"))
    for name, server in manifest.get("mcpServers", {}).items():
        command = shutil.which(server["command"]) or (sys.executable if server["command"] in {"python", "python3"} else None)
        assert command, ("comando do manifesto indisponível", server["command"])
        request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                              "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "verify", "version": "1"}}})
        env = dict(environment, **server.get("env", {}))
        result = subprocess.run([command, *server.get("args", [])], cwd=root, env=env, input=request + "\n",
                                capture_output=True, text=True, encoding="utf-8", timeout=120)
        assert result.returncode == 0, (name, "manifesto não executa", result.stderr[-500:])
        reply = json.loads(result.stdout.splitlines()[0])
        assert reply.get("result", {}).get("serverInfo", {}).get("name") == "auditor-processual", (name, result.stdout[:300])


def verify(directory):
    count = 0
    results = []
    for package in sorted(directory.iterdir()):
        if package.suffix not in {".zip", ".skill"}:
            continue
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with zipfile.ZipFile(package) as archive:
                names = archive.namelist()
                assert "LICENSE" in names, package.name
                assert "COMMERCIAL_LICENSE.md" in names, package.name
                assert len(set(names)) == len(names), "duplicate package entry"
                assert all(not n.startswith("/") and ".." not in Path(n).parts for n in names), "unsafe archive entry"
                assert not any(".ci-artifacts/" in n or "/outputs/" in n or n.endswith(".pyc") for n in names)
                archive.extractall(root)
            entrypoints = list(root.rglob("scripts/ingest_document.py"))
            assert len(entrypoints) == 1, (package.name, entrypoints)
            core = entrypoints[0].parent.parent
            environment = {k: v for k, v in os.environ.items() if k not in {"PYTHONPATH", "PYTHONHOME"}}
            environment["PYTHONIOENCODING"] = "utf-8"
            source = root / "fixture.txt"
            source.write_text("O pagamento foi realizado.", encoding="utf-8")
            output = root / "case"
            commands = [
                [str(entrypoints[0]), str(source), "--output", str(output), "--task", "analyze"],
                [str(core / "scripts/validate_extraction.py"), str(output)],
                [str(core / "scripts/validate_links.py"), str(output)],
                [str(core / "scripts/case_memory.py"), str(output), "--limit", "1"],
                [str(core / "scripts/case_packet.py"), str(output), "--max-chars", "1000"],
                [str(core / "scripts/review_skeleton.py"), str(output)],
                [str(core / "scripts/procedural_catalog.py"), "--domain", "trabalhista", "--phase", "sentenca"],
                [str(core / "scripts/task_context.py"), "--platform", "generic", "--task", "analyze", "--trigger", "local_contract"],
                [str(core / "scripts/task_context.py"), "--platform", "generic", "--task", "analyze", "--domain", "trabalhista", "--labor-topic", "working_time"],
                [str(core / "scripts/labor_calculations.py"), str(core / "templates/labor_calculation_example.json"), "--output", str(root / "labor_case")],
                [str(core / "scripts/client_intake.py"), str(core / "templates/client_intake_example.json"), "--output", str(root / "intake_case")],
                [str(core / "scripts/client_intake.py"), "--output", str(root / "intake_case"), "--read", "--max-chars", "73"],
                [str(core / "scripts/case_memory.py"), str(root / "intake_case"), "--accounts", "--query", "sintético"],
                [str(core / "scripts/review_skeleton.py"), str(root / "intake_case"), "--task", "petition", "--domain", "trabalhista", "--labor-workflow"],
                [str(core / "scripts/task_context.py"), "--platform", "generic", "--task", "petition", "--labor-intake", "--labor-claim", "overtime", "--labor-sector", "banking"],
                [str(core / "scripts/labor_ledger.py"), str(core / "templates/labor_ledger_example.json")],
                [str(core / "scripts/petition_workspace.py"), "--help"],
                [str(core / "scripts/response_research.py"), str(root / "intake_case"), "begin", "--id", "PACKAGE-SMOKE", "--issue", "SMOKE", "--request-reference", "synthetic package smoke, no legal consultation"],
                [str(core / "scripts/response_research.py"), "--help"],
                [str(core / "scripts/labor_parameters.py"), "--profile", "overtime"],
                [str(core / "scripts/labor_parameters.py"), "--transformation", "percent_to_factor", "--value", "50"],
                [str(core / "scripts/labor_research.py"), "--claim", "fgts", "--trt", "15"],
                [str(core / "scripts/time_bank.py"), str(core / "templates/time_bank_example.json")],
                [str(core / "scripts/labor_events.py"), str(core / "templates/labor_events_example.json"), "--output", str(root / "intake_case")],
                [str(core / "scripts/citation_check.py"), "parse", "--text", "art. 71, § 4º, da CLT e Súmula 437 do TST"],
                [str(core / "scripts/labor_catalog.py"), "--claim", "overtime", "--brief", "--polo", "reclamada"],
                [str(core / "scripts/labor_catalog.py"), "--claim", "commute_time", "--markdown"],
                [str(core / "scripts/official_indices.py"), "--list-series"],
                [str(core / "scripts/capabilities.py")],
                [str(core / "scripts/claim_search.py"), "golpe do pix"],
                [str(core / "scripts/deadline_calculator.py"), "--help"],
                [str(core / "scripts/civil_monetary_engine.py"), "--help"],
                [str(core / "scripts/social_security_calc.py"), "--help"],
                [str(core / "scripts/penal_dosimetry.py"), "--help"],
                [str(core / "scripts/limitation_checker.py"), "--help"],
                [str(core / "scripts/datajud_lookup.py"), "--help"],
                [str(core / "scripts/privacy_redactor.py"), "--help"],
                [str(core / "scripts/docx_exporter.py"), "--help"],
                [str(core / "scripts/mcp_server.py"), "--self-test"],
            ]
            for command in commands:
                result = subprocess.run([sys.executable, *command], cwd=root, env=environment, capture_output=True, text=True, encoding="utf-8")
                assert result.returncode == 0, (package.name, command, result.stderr, result.stdout)
            missing_refs = unresolved_references(root)
            assert not missing_refs, (package.name, "referências internas inexistentes", missing_refs[:20])
            if (root / ".mcp.json").is_file():
                run_mcp_manifest_literally(root, environment)
            labor_result = json.loads((root / "labor_case/calculo_trabalhista.json").read_text(encoding="utf-8"))
            assert labor_result["total"] == "140.00", (package.name,"labor arithmetic")
            account_memory = json.loads((root / "intake_case/case_memory.json").read_text(encoding="utf-8"))
            assert account_memory["documents"] == [] and len(account_memory["client_records"]) == 1
            assert (root / "intake_case/relato_cliente.md").is_file()
            research_session = json.loads((root / "intake_case/response_research/PACKAGE-SMOKE/session.json").read_text(encoding="utf-8"))
            assert research_session["status"] == "awaiting_consultation" and research_session["consultations"] == []
            for resource in ("references/local_response_workflow.md", "references/labor_parameter_profiles.json", "schemas/response_research.schema.json", "schemas/labor_parameters.schema.json",
                             "scripts/numeric_criteria.py", "scripts/labor_case_state.py", "scripts/prose_review.py", "scripts/research_locator.py",
                             "scripts/citation_check.py", "scripts/source_registry.py", "references/labor_authorities.json",
                             "references/official_source_registry.json", "references/citation_verification_rules.md", "references/labor_claims_index.md",
                             "references/domain_authorities.json", "references/domain_catalogs/penal.json", "references/domain_catalogs/penal_index.md",
                             "references/domain_guides/penal.md", "references/domain_claims_index.md", "scripts/domain_catalog.py", "scripts/legislation_lookup.py",
                             "scripts/court_systems.py", "scripts/cnj_classifier.py", "scripts/privacy_redactor.py", "scripts/docx_exporter.py", "scripts/mcp_server.py",
                             "scripts/deadline_calculator.py", "scripts/civil_monetary_engine.py", "scripts/social_security_calc.py", "scripts/penal_dosimetry.py",
                             "scripts/limitation_checker.py", "scripts/datajud_lookup.py", "references/domain_catalogs/securitario.json", "references/domain_guides/securitario.md",
                             "references/defense_contestacao_rules.md", "references/appellate_practice_rules.md", "references/judicial_decision_and_opinion_rules.md"):
                assert (core / resource).is_file(), (package.name, resource)
            review = root / "invalid.json"
            review.write_text("{}")
            result = subprocess.run([sys.executable, str(core / "scripts/legal_review.py"), str(output), "--review", str(review)], cwd=root, env=environment, capture_output=True, text=True, encoding="utf-8")
            assert result.returncode == 1 and "Traceback" not in result.stderr, (package.name, result.stderr)
            for router_path in root.rglob("routing/task-router.json"):
                router = json.loads(router_path.read_text(encoding="utf-8"))
                routing_root = router_path.parent.parent
                for task in router["tasks"].values():
                    for reference in task["references"]:
                        assert (routing_root / reference).is_file(), (package.name, reference)
                for item in router.get("conditional_references", []):
                    for reference in item["references"]:
                        assert (routing_root / reference).is_file(), (package.name, reference)
            environment["PYTHONPATH"] = str(core)
            imports = "from scripts.precision_validation import validate_precision; from scripts.document_formats import extract_office; from scripts.research_memory import research_revision; from scripts.document_relations import record_relation; from scripts.legal_index import build_legal_index; print('v4 modules import in isolation')"
            imports += "; from scripts.numeric_criteria import quantities; assert [q['unit'] for q in quantities('50 dias; cinquenta por cento')] == ['days', 'percent']; from scripts.labor_case_state import case_state; assert case_state({})['timeline'] == []"
            result = subprocess.run([sys.executable,"-c",imports],cwd=root,env=environment,capture_output=True,text=True,encoding="utf-8")
            assert result.returncode == 0, (package.name,result.stderr)
            count += 1
            results.append({"package":package.name,"sha256":hashlib.sha256(package.read_bytes()).hexdigest(),
                            "package_structure":"passed","isolated_local_execution":"passed",
                            "live_platform_upload":"not_run","real_process_expert_review":"not_run"})
            print(f"OK isolated: {package.name}")
    assert count == 9, f"Expected 9 archives, got {count}"
    report = {"schema_version":"1.0","checked_at":datetime.now(timezone.utc).isoformat(),"packages":results,
              "scope":"Local synthetic execution only; no provider calls, login, live upload or legal merit certification."}
    (directory / "platform_validation.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    verify(parser.parse_args().directory.resolve())
