"""Check skill metadata, routing and JSON schemas on Windows and Linux."""
from __future__ import annotations

import ast
import io
import json
import sys
import re
import tokenize
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PY311_ONLY_ATTRS = frozenset({
    "UTC", "file_digest", "TaskGroup", "chdir", "StrEnum",
    "batched", "is_junction", "full_match", "add_note",
    "Self", "Never", "LiteralString", "ExceptionGroup", "BaseExceptionGroup",
})


def _check_py310_compatibility(path: Path, source: str, tree: ast.AST) -> None:
    """Reject Python 3.11+/PEP 701 constructs so Python 3.10 remains supported."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in PY311_ONLY_ATTRS:
            raise AssertionError(f"Python 3.11+ attribute .{node.attr} at {path}:{node.lineno}")
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name != "tomllib", f"Python 3.11+ import tomllib at {path}:{node.lineno}"
        if isinstance(node, ast.ImportFrom) and node.module == "tomllib":
            raise AssertionError(f"Python 3.11+ import tomllib at {path}:{node.lineno}")
    fstart = getattr(tokenize, "FSTRING_START", None)
    fend = getattr(tokenize, "FSTRING_END", None)
    fmid = getattr(tokenize, "FSTRING_MIDDLE", None)
    if fstart is not None and fend is not None:
        fstack: list[list] = []
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == fstart:
                fstack.append([tok.string.lstrip("fFrRuU"), 0])
            elif tok.type == fend:
                fstack.pop()
            elif tok.type == fmid:
                continue
            elif fstack:
                if tok.type == tokenize.OP and tok.string == "{":
                    fstack[-1][1] += 1
                elif tok.type == tokenize.OP and tok.string == "}":
                    fstack[-1][1] -= 1
                elif fstack[-1][1] > 0:
                    assert "\\" not in tok.string, (
                        f"PEP 701 backslash inside f-string expression at {path}:{tok.start[0]}"
                    )
                    if tok.type == tokenize.STRING:
                        outer_q = fstack[-1][0]
                        inner_q = tok.string.lstrip("bBrRuU")[0]
                        if len(outer_q) == 1:
                            assert inner_q != outer_q, (
                                f"PEP 701 matching quote inside f-string expression at {path}:{tok.start[0]}"
                            )


def verify() -> None:
    skill_path = ROOT / "skills" / "legal-process-parser" / "SKILL.md"
    text = skill_path.read_text(encoding="utf-8")
    match = re.match(r"^---\nname: ([a-z0-9-]+)\ndescription: (.+)\n---\n", text)
    assert match and len(match.group(1)) <= 64 and match.group(2).strip(), "invalid SKILL.md frontmatter"
    router = json.loads((ROOT / "routing" / "task-router.json").read_text(encoding="utf-8"))
    assert set(router["tasks"]) == {"ingest", "analyze", "petition", "deadlines", "evidence", "audit"}
    for task in router["tasks"].values():
        cost = 0
        for reference in task["references"]:
            assert (ROOT / reference).is_file(), f"missing task reference: {reference}"
            cost += len((ROOT / reference).read_text(encoding="utf-8-sig"))
        assert cost <= router["context_budget"]["mandatory_reference_max_chars"], f"mandatory instructions too large: {cost}"
    for item in router.get("conditional_references", []):
        for reference in item["references"]:
            assert (ROOT / reference).is_file(), f"missing conditional reference: {reference}"
    # The budget applies after the resolver adds automatic and default conditional triggers.
    sys.path.insert(0, str(ROOT / "skills" / "legal-process-parser"))
    from scripts.task_context import resolve_context
    from scripts.procedural_catalog import INDEX, build_index
    resolved_limit = router["context_budget"]["resolved_max_chars"]
    for task_name in router["tasks"]:
        resolved = resolve_context("generic", task_name)["reference_characters"]
        assert resolved <= resolved_limit, f"resolved context too large for {task_name}: {resolved} > {resolved_limit}"
    assert INDEX.read_text(encoding="utf-8") == build_index(), "procedural_catalog_index.md desatualizado: rodar procedural_catalog.py --write-index"
    modules_path = ROOT / router["specializations"]
    modules = json.loads(modules_path.read_text(encoding="utf-8"))["modules"]
    assert len({m["id"] for m in modules}) == len(modules), "duplicate specialization"
    for module in modules:
        assert (modules_path.parent / module["reference"]).is_file(), module["reference"]
    labor_path = ROOT / router["labor_topics"]
    topics = json.loads(labor_path.read_text(encoding="utf-8"))["topics"]
    assert len({item["id"] for item in topics}) == len(topics), "duplicate labor topic"
    module_ids = {module["id"] for module in modules}
    for topic in topics:
        assert topic["specialization_id"] in module_ids, topic["specialization_id"]
        assert (labor_path.parent / topic["reference"]).is_file(), topic["reference"]
        assert len(set(topic["checks"])) == len(topic["checks"]), "duplicate labor check"
    claims = json.loads((ROOT / router["labor_claims"]).read_text(encoding="utf-8"))["claims"]
    sectors = json.loads((ROOT / router["labor_sectors"]).read_text(encoding="utf-8"))["sectors"]
    assert len({c["id"] for c in claims}) == len(claims), "duplicate claim"
    assert len({s["id"] for s in sectors}) == len(sectors), "duplicate sector"
    from jsonschema import Draft202012Validator, FormatChecker
    schema_dir = skill_path.parent / "schemas"
    for data_name, schema_name in (("labor_claims.json", "labor_claims.schema.json"), ("labor_authorities.json", "labor_authorities.schema.json")):
        validator = Draft202012Validator(json.loads((schema_dir / schema_name).read_text(encoding="utf-8")), format_checker=FormatChecker())
        errors = [e.message for e in validator.iter_errors(json.loads((labor_path.parent / data_name).read_text(encoding="utf-8")))]
        assert not errors, f"{data_name}: {errors[:3]}"
    authorities = json.loads((labor_path.parent / "labor_authorities.json").read_text(encoding="utf-8"))
    authority_ids = {a["id"] for a in authorities["authorities"]}
    marker_ids = {m["id"] for m in authorities["temporal_markers"]}
    assert len(authority_ids) == len(authorities["authorities"]), "duplicate authority"
    assert all(set(m["authority_ids"]) <= authority_ids for m in authorities["temporal_markers"]), "marker with unknown authority"
    profiles = json.loads((labor_path.parent / "labor_parameter_profiles.json").read_text(encoding="utf-8"))["profiles"]
    profile_ids = {p["id"] for p in profiles}
    assert len(profiles) == len(profile_ids), "duplicate calculation profile"
    for profile in profiles:
        assert (labor_path.parent / profile["reference"]).is_file()
        assert profile["source_requirements"] and profile["expression"]
        assert set(profile.get("authority_ids", [])) <= authority_ids, profile["id"]
    claim_ids = {c["id"] for c in claims}
    piece_entries = {e["id"]: e for e in json.loads((labor_path.parent / "procedural_catalog.json").read_text(encoding="utf-8"))["entries"]}
    for claim in claims:
        assert claim["topic_id"] in {t["id"] for t in topics}
        assert len(set(claim["requirements"])) == len(claim["requirements"])
        if claim.get("reference"):
            assert (labor_path.parent / claim["reference"]).is_file(), claim["reference"]
        for thesis in claim["claimant_theses"] + claim["defense_theses"]:
            assert set(thesis["authority_ids"]) <= authority_ids, thesis["id"]
        assert set(claim["temporal_marker_ids"]) <= marker_ids, claim["id"]
        assert set(claim["calculation_profiles"]) <= profile_ids, claim["id"]
        assert set(claim["related_claims"]) <= claim_ids, claim["id"]
        assert claim.get("piece_ids") and all(p in piece_entries for p in claim["piece_ids"]), f"labor piece_ids invalid: {claim['id']}"
    sys.path.insert(0, str(skill_path.parent))
    from scripts.labor_catalog import index_markdown
    assert (labor_path.parent / "labor_claims_index.md").read_text(encoding="utf-8") == index_markdown(), "labor_claims_index.md desatualizado"
    from scripts.domain_catalog import catalogs as domain_catalogs, index_files as domain_index_files, integrity_errors as domain_errors
    domain_schema = Draft202012Validator(json.loads((schema_dir / "domain_catalog.schema.json").read_text(encoding="utf-8")), format_checker=FormatChecker())
    assert len(domain_catalogs()) >= 28, f"expected >=28 non-labor catalogs, got {len(domain_catalogs())}"
    for key, catalog in domain_catalogs().items():
        errors = [e.message for e in domain_schema.iter_errors(catalog)]
        assert not errors, f"domain_catalogs/{key}.json: {errors[:3]}"
        assert len(catalog["claims"]) >= 12, f"domain_catalogs/{key}.json shallow ({len(catalog['claims'])} claims)"
        for dclaim in catalog["claims"]:
            assert dclaim["typical_requests"], f"{dclaim['id']}: typical_requests vazio"
            assert dclaim["evidence"], f"{dclaim['id']}: evidence vazio"
            assert dclaim["limitation"].strip().lower() != "conferir", f"{dclaim['id']}: limitation placeholder"
    authority_schema = Draft202012Validator(json.loads((schema_dir / "domain_authorities.schema.json").read_text(encoding="utf-8")), format_checker=FormatChecker())
    errors = [e.message for e in authority_schema.iter_errors(json.loads((labor_path.parent / "domain_authorities.json").read_text(encoding="utf-8")))]
    assert not errors, f"domain_authorities.json: {errors[:3]}"
    assert not domain_errors(), f"catálogos de ramo: {domain_errors()[:5]}"
    for path, text in domain_index_files().items():
        assert path.read_text(encoding="utf-8") == text, f"{path.name} desatualizado"
    profile_keys = {d["key"] for d in json.loads((labor_path.parent / "legal_domain_profiles.json").read_text(encoding="utf-8"))["domains"]}
    module_domains = {m["domain"] for m in modules}
    assert profile_keys - {"processual"} <= module_domains, f"perfil sem módulo: {sorted(profile_keys - {'processual'} - module_domains)}"
    registry = json.loads((labor_path.parent / "official_source_registry.json").read_text(encoding="utf-8"))
    portal_ids = {p["id"] for p in registry["portals"]}
    assert all(set(route) <= portal_ids for route in registry["kind_routes"].values()), "unknown portal in kind_routes"
    for task in ("analyze", "petition", "audit", "evidence", "deadlines"):
        assert "source_verification" in router["tasks"][task]["automatic_triggers"]
    assert (labor_path.parent / "local_response_workflow.md").is_file()
    for task in ("analyze", "petition", "audit", "evidence", "deadlines"):
        assert "response_research" in router["tasks"][task]["automatic_triggers"]
    assert (labor_path.parent / "request_cycle_rules.md").is_file() and (labor_path.parent / "request_cycle_details.md").is_file()
    assert "request_cycle_details" in router["tasks"]["petition"]["automatic_triggers"]
    for task in ("analyze", "petition", "evidence", "audit"):
        assert "request_cycle" in router["tasks"][task]["automatic_triggers"], f"{task}: ciclo de reanálise ausente"
    for sector in sectors:
        assert (labor_path.parent / sector["reference"]).is_file(), sector["reference"]
        assert set(sector["claim_ids"]) <= {c["id"] for c in claims}
    scenario_suite = json.loads((ROOT / "evaluation/labor_workflow_cases.json").read_text(encoding="utf-8"))
    assert len(scenario_suite["scenarios"]) == 40 and len(scenario_suite["integral_cases"]) == 10
    assert len({c["id"] for c in scenario_suite["scenarios"]}) == 40
    for name in ("AI_ENTRYPOINT.md", "llms.txt", "ROADMAP.md", ".mcp.json"):
        assert (ROOT / name).is_file(), name
    assert "auditor-processual" in json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8")).get("mcpServers", {})
    for path in schema_dir.glob("*.json"):
        from jsonschema import Draft202012Validator
        Draft202012Validator.check_schema(json.loads(path.read_text(encoding="utf-8")))
    for directory in (ROOT / "scripts", skill_path.parent / "scripts", skill_path.parent / "tests"):
        for path in directory.glob("*.py"):
            source = path.read_text(encoding="utf-8-sig")
            tree = ast.parse(source, filename=str(path))
            _check_py310_compatibility(path, source, tree)
    version = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)
    extension_path = ROOT / "gemini-extension.json"
    assert json.loads(extension_path.read_text(encoding="utf-8"))["version"] == version, f"version mismatch: {extension_path.name}"
    assert f"## {version} —" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), "CHANGELOG sem a versão atual"
    for doc in ("README.md", "docs/TECHNICAL_GUIDE.md", "docs/RESPONSE_WORKFLOW.md"):
        assert version in (ROOT / doc).read_text(encoding="utf-8"), f"{doc} sem a versão atual"
    import subprocess
    check = subprocess.run([sys.executable, str(ROOT / "scripts" / "metrics.py"), "--check"], capture_output=True, text=True)
    assert check.returncode == 0, "metrics.json ou contagens da documentação divergentes: " + check.stdout[-800:]
    print("Skill metadata, selective routing, schema contracts, Python syntax, versions and metrics valid")


if __name__ == "__main__":
    verify()
