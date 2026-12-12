"""Command line interface: `tcgen generate story.md --format xlsx`."""

from pathlib import Path
from typing import Annotated

import typer

from tcgen.config import Settings
from tcgen.db import SuiteRepository
from tcgen.exporters import EXPORTERS, ExportFormat, export_suite
from tcgen.service import PROVIDERS, generate_suite

app = typer.Typer(
    help="Turn user stories into structured, reviewable test cases.", no_args_is_help=True
)


@app.command()
def generate(
    story_file: Annotated[
        Path,
        typer.Argument(
            exists=True,
            dir_okay=False,
            readable=True,
            help="User story file (Markdown or plain text).",
        ),
    ],
    formats: Annotated[
        list[ExportFormat],
        typer.Option("--format", "-f", help="Output format; repeat for several (-f xlsx -f md)."),
    ] = [ExportFormat.MARKDOWN],  # noqa: B006 - Typer copies the default, it is never mutated
    output_dir: Annotated[
        Path, typer.Option("--output-dir", "-o", help="Folder for the exported files.")
    ] = Path("."),
    provider: Annotated[
        str | None,
        typer.Option(
            "--provider",
            "-p",
            help=f"One of: {', '.join(PROVIDERS)}. Default: TCGEN_PROVIDER or auto.",
        ),
    ] = None,
    save: Annotated[
        bool, typer.Option("--save", help="Also save the suite to the database.")
    ] = False,
) -> None:
    """Generate test cases from STORY_FILE and export them."""
    settings = Settings.from_env()
    if provider is not None and provider not in PROVIDERS:
        raise typer.BadParameter(f"choose one of {', '.join(PROVIDERS)}", param_hint="--provider")
    try:
        suite = generate_suite(story_file.read_text(encoding="utf-8"), provider, settings)
    except ValueError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

    output_dir.mkdir(parents=True, exist_ok=True)
    for fmt in dict.fromkeys(formats):  # keep order, drop repeats
        path = output_dir / (story_file.stem + EXPORTERS[fmt].suffix)
        path.write_bytes(export_suite(suite, fmt))
        typer.echo(f"Wrote {path}")

    typer.echo(
        f"{len(suite.cases)} test cases from {suite.provider}; "
        f"criteria coverage {suite.coverage_percent}%"
    )
    for note in suite.notes:
        typer.secho(f"Note: {note}", fg=typer.colors.YELLOW)
    if save:
        repository = SuiteRepository(settings.database_url)
        suite_id = repository.save(suite)
        repository.close()
        typer.echo(f"Saved as suite #{suite_id}")


@app.command()
def history(
    limit: Annotated[int, typer.Option(help="How many suites to list.")] = 20,
) -> None:
    """List saved suites, newest first."""
    repository = SuiteRepository(Settings.from_env().database_url)
    items = repository.history(limit=limit)
    repository.close()
    if not items:
        typer.echo("No saved suites yet.")
    for item in items:
        typer.echo(
            f"#{item.id:<4} {item.saved_at:%Y-%m-%d %H:%M}  {item.case_count:>3} cases  "
            f"{item.coverage_percent:>5}%  {item.provider:<20} {item.title}"
        )


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000, reload: bool = False) -> None:
    """Start the REST API and web UI."""
    import uvicorn

    uvicorn.run("tcgen.api:create_app", factory=True, host=host, port=port, reload=reload)


if __name__ == "__main__":  # pragma: no cover
    app()
