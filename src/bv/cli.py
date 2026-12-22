from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import typer
import yaml
from rich.console import Console

from bv import __version__
from bv.core.models import OdooAgency, ParsedDoc
from bv.extract.agency import extract_agency, merge_agency
from bv.intake.odoo_yaml import load_odoo_yaml, create_odoo_template
from bv.parse.docling_parser import parse_file
from bv.parse.ocr import parse_image_file
from bv.verify.engine import run_verification

app = typer.Typer(help="broker-verify: document verification for broker agencies")
console = Console()


def version_callback(value: bool) -> None:
    if value:
        console.print(f"broker-verify {__version__}")
        raise typer.Exit()


@app.command()
def version() -> None:
    """Show version."""
    console.print(f"broker-verify {__version__}")


def _parse_docs(docs: list[Path]) -> list[ParsedDoc]:
    parsed_docs: list[ParsedDoc] = []
    for doc_path in docs:
        console.print(f"Parsing {doc_path}...")
        parsed = parse_file(doc_path) if doc_path.suffix.lower() == ".pdf" else parse_image_file(doc_path)
        parsed_docs.append(parsed)
    console.print(f"[green]Parsed {len(parsed_docs)} document(s)[/green]")
    return parsed_docs


@app.command()
def intake_docs(
    docs: list[Path] = typer.Option(..., "--doc", "-d", help="Supporting document paths (PDF or image)"),
    output: Path = typer.Option(..., "--output", "-o", help="Path for the extracted Odoo YAML record"),
) -> None:
    """Build an Odoo agency record from the uploaded documents (offline extraction)."""
    try:
        result = extract_agency(_parse_docs(docs))
        data = {
            key: value.strftime("%d/%m/%Y") if isinstance(value, date) else value
            for key, value in result.agency.model_dump().items()
            if value is not None
        }
        output.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        console.print(f"[green]Extracted {len(result.filled_fields)} field(s) to {output}[/green]")
        for field, evidence in result.sources.items():
            console.print(f"  {field}: {evidence.value}  ({Path(evidence.doc).name}, page {evidence.page or '?'})")
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise typer.Exit(1)


@app.command()
def verify(
    odoo_yaml: Path = typer.Option(..., "--odoo", "-o", help="Path to Odoo agency YAML file"),
    docs: list[Path] = typer.Option(..., "--doc", "-d", help="Supporting document paths (PDF or image)"),
    output: Path | None = typer.Option(None, "--output", "-O", help="Output JSON path for results"),
    auto_extract: bool = typer.Option(False, "--auto-extract", "-a", help="Fill missing record fields from the documents"),
) -> None:
    """Verify an agency case against supporting documents."""
    try:
        # Load Odoo agency
        agency = load_odoo_yaml(odoo_yaml)
        console.print(f"[green]Loaded agency: {agency.full_name or 'Unknown'}[/green]")

        parsed_docs = _parse_docs(docs)
        extraction = None
        if auto_extract:
            extraction = extract_agency(parsed_docs)
            agency = merge_agency(agency, extraction.agency)
            console.print(f"[green]Auto-filled {len(extraction.filled_fields)} field(s) from documents[/green]")

        # Run verification
        findings = run_verification(agency, parsed_docs)

        # Output results
        results = {
            "agency": agency.model_dump(),
            "findings": [f.model_dump() for f in findings],
        }
        if extraction:
            results["extraction"] = extraction.as_dict()

        if output:
            output.write_text(json.dumps(results, indent=2, default=str))
            console.print(f"[green]Results written to {output}[/green]")
        else:
            console.print_json(json.dumps(results, default=str))

        # Summary
        passed = sum(1 for f in findings if f.status == "PASS")
        failed = sum(1 for f in findings if f.status == "FAIL")
        skipped = sum(1 for f in findings if f.status == "SKIP")
        errors = sum(1 for f in findings if f.status == "ERROR")

        console.print(f"\n[bold]Summary:[/bold] ✅ {passed} passed, ❌ {failed} failed, ⏭️ {skipped} skipped, 💥 {errors} errors")

        if failed > 0:
            raise typer.Exit(1)

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise typer.Exit(1)


@app.command()
def intake_yaml(
    output: Path = typer.Option(..., "--output", "-o", help="Output YAML template path"),
) -> None:
    """Create an Odoo YAML template file."""
    create_odoo_template(output)
    console.print(f"[green]Template created at {output}[/green]")


@app.command()
def ui(
    host: str = "127.0.0.1",
    port: int = 8501,
) -> None:
    """Launch the Streamlit web UI."""
    import subprocess
    import sys

    ui_path = __file__.replace("cli.py", "ui.py")
    # Use venv's python -m streamlit to ensure correct environment
    cmd = [sys.executable, "-m", "streamlit", "run", ui_path, "--server.address", host, "--server.port", str(port)]
    console.print(f"Starting UI at http://{host}:{port}")
    try:
        subprocess.run(cmd, check=True)
    except KeyboardInterrupt:
        console.print("\nUI stopped")
    except FileNotFoundError:
        console.print("[red]Error: streamlit not found. Install with: uv pip install streamlit[/red]")
        raise typer.Exit(1)


@app.command()
def web(
    host: str = "127.0.0.1",
    port: int = 8000,
    open_browser: bool = typer.Option(True, "--open/--no-open", help="Open the browser on start"),
) -> None:
    """Launch the web UI (FastAPI)."""
    import threading
    import webbrowser

    import uvicorn

    url = f"http://{host}:{port}"
    console.print(f"Starting web UI at {url}")
    if open_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run("bv.web.server:app", host=host, port=port, log_level="info")


if __name__ == "__main__":
    if "--version" in sys.argv or "-V" in sys.argv:
        console.print(f"broker-verify {__version__}")
    else:
        app()