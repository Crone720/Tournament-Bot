from __future__ import annotations

import argparse
from pathlib import Path

from rich.console import Console
from rich.progress import Progress
from rich.prompt import Confirm, IntPrompt, Prompt
from rich.table import Table

console = Console()


def _convert_svg_file(svg_path: Path, out_path: Path, size: int) -> None:
    try:
        import cairosvg
    except ImportError as exc:
        raise RuntimeError(
            "Для конвертации требуется пакет cairosvg (установите: pip install -e '.[svg]')."
        ) from exc

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cairosvg.svg2png(
        url=str(svg_path),
        write_to=str(out_path),
        output_width=size,
        output_height=size,
    )


def collect_svg_files(source: Path, *, recursive: bool) -> list[Path]:
    if source.is_file():
        if source.suffix.lower() != ".svg":
            raise ValueError(f"Файл не является SVG: {source}")
        return [source]
    if not source.is_dir():
        raise FileNotFoundError(f"Путь не найден: {source}")
    pattern = "**/*.svg" if recursive else "*.svg"
    return sorted(source.glob(pattern))


def run_cli() -> None:
    parser = argparse.ArgumentParser(description="Convert SVG icons to PNG using CairoSVG & Rich.")
    parser.add_argument("--input", type=Path, help="Path to an SVG file or directory")
    parser.add_argument("--output", type=Path, help="Output directory for PNG files")
    parser.add_argument("--recursive", action="store_true", help="Scan directory recursively")
    parser.add_argument(
        "--size", type=int, help="Output square PNG resolution in pixels (e.g. 128)"
    )
    parser.add_argument("--yes", action="store_true", help="Overwrite existing PNGs without prompt")
    args = parser.parse_args()

    default_svg_dir = Path(__file__).parent / "svg"
    default_png_dir = Path(__file__).parent / "png"

    console.rule("[bold]SVG to PNG Converter[/bold]")

    if args.input is not None:
        source = args.input
        recursive = args.recursive
    else:
        mode = Prompt.ask(
            "Выберите режим",
            choices=["file", "folder", "recursive"],
            default="folder",
        )
        if mode == "file":
            source = Path(
                Prompt.ask("Путь к SVG-файлу", default=str(default_svg_dir / "trophy.svg"))
            )
            recursive = False
        else:
            source = Path(Prompt.ask("Путь к папке с SVG", default=str(default_svg_dir)))
            recursive = mode == "recursive"

    size = args.size or IntPrompt.ask("Разрешение PNG (px)", default=128)
    out_dir = args.output or Path(Prompt.ask("Выходная папка", default=str(default_png_dir)))

    try:
        files = collect_svg_files(source, recursive=recursive)
    except Exception as exc:
        console.print(f"[red]Ошибка:[/red] {exc}")
        return

    if not files:
        console.print("[yellow]SVG-файлы не найдены.[/yellow]")
        return

    converted = 0
    skipped = 0
    errors: list[tuple[Path, str]] = []

    with Progress() as progress:
        task = progress.add_task("Конвертация SVG -> PNG...", total=len(files))
        for svg_file in files:
            rel = svg_file.name if source.is_file() else svg_file.relative_to(source)
            target = (out_dir / rel).with_suffix(".png")

            if target.exists() and not args.yes:
                progress.stop()
                overwrite = Confirm.ask(
                    f"Файл {target} уже существует. Перезаписать?", default=False
                )
                progress.start()
                if not overwrite:
                    skipped += 1
                    progress.advance(task)
                    continue

            try:
                _convert_svg_file(svg_file, target, size)
                converted += 1
            except Exception as exc:
                errors.append((svg_file, str(exc)))
            progress.advance(task)

    table = Table(title="Итоговый отчёт")
    table.add_column("Показатель", style="bold")
    table.add_column("Значение")
    table.add_row("Всего найдено", str(len(files)))
    table.add_row("Конвертировано", f"[green]{converted}[/green]")
    table.add_row("Пропущено", f"[yellow]{skipped}[/yellow]")
    table.add_row("Ошибок", f"[red]{len(errors)}[/red]")
    console.print(table)

    for err_file, err_msg in errors:
        console.print(f"[red]Ошибка ({err_file}):[/red] {err_msg}")


if __name__ == "__main__":
    run_cli()
