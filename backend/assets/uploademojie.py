from __future__ import annotations

import asyncio
import base64
import re
from pathlib import Path

import aiohttp
from PIL import Image
from rich.console import Console
from rich.progress import Progress
from rich.prompt import Prompt
from rich.table import Table

console = Console()

DISCORD_API_BASE = "https://discord.com/api/v10"
MAX_EMOJI_BYTES = 256 * 1024
EMOJI_NAME_RE = re.compile(r"^[a-zA-Z0-9_]{2,32}$")
TIER_LIMITS = {0: 50, 1: 100, 2: 150, 3: 250}


def validate_png_file(path: Path) -> tuple[bool, str]:

    if not path.is_file():
        return False, "Файл не найден"
    name = re.sub(r"[^a-zA-Z0-9_]", "_", path.stem)
    if not EMOJI_NAME_RE.match(name):
        return False, f"Недопустимое имя эмодзи: {name} (нужно 2–32 латинских символа/цифр/_)"
    size = path.stat().st_size
    if size > MAX_EMOJI_BYTES:
        return False, f"Размер файла {size // 1024} КБ превышает лимит 256 КБ"
    try:
        with Image.open(path) as img:
            img.verify()
            if img.format != "PNG":
                return False, f"Ожидается PNG, получен {img.format}"
    except Exception as exc:
        return False, f"Повреждённый PNG: {exc}"
    return True, name


def write_emojis_markdown(
    output_md: Path,
    entries: list[dict[str, str | bool]],
    png_dir: Path,
) -> None:

    lines = [
        "# Custom Discord Emojis",
        "",
        "| Preview | Name | ID | Usage |",
        "|---|---|---|---|",
    ]
    for e in entries:
        name = str(e["name"])
        eid = str(e["id"])
        animated = bool(e.get("animated", False))
        usage = f"<a:{name}:{eid}>" if animated else f"<:{name}:{eid}>"
        rel_img = f"png/{name}.png"
        preview = f"![{name}]({rel_img})" if (png_dir / f"{name}.png").exists() else name
        lines.append(f"| {preview} | {name} | `{eid}` | `{usage}` |")

    output_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


async def upload_emojis(token: str, guild_id: str, png_dir: Path, output_md: Path) -> None:
    headers = {
        "Authorization": f"Bot {token}",
        "Content-Type": "application/json",
    }

    png_files = await asyncio.to_thread(lambda: sorted(png_dir.glob("*.png")))
    if not png_files:
        console.print(f"[yellow]PNG-файлы в {png_dir} не найдены.[/yellow]")
        return

    async with aiohttp.ClientSession(headers=headers) as session:

        async with session.get(f"{DISCORD_API_BASE}/guilds/{guild_id}") as resp:
            if resp.status == 401:
                console.print("[red]Ошибка авторизации: неверный Bot Token.[/red]")
                return
            if resp.status == 403:
                console.print("[red]У бота нет прав доступа к указанному серверу.[/red]")
                return
            if resp.status != 200:
                console.print(
                    f"[red]Не удалось получить данные сервера (HTTP {resp.status}).[/red]"
                )
                return
            guild_data = await resp.json()

        tier = int(guild_data.get("premium_tier", 0))
        limit = TIER_LIMITS.get(tier, 50)
        existing_emojis = guild_data.get("emojis", [])
        static_count = sum(1 for e in existing_emojis if not e.get("animated"))
        existing_by_name = {e["name"]: e for e in existing_emojis}

        console.print(
            f"Сервер: [bold]{guild_data.get('name')}[/bold] · "
            f"Статические эмодзи: {static_count}/{limit}"
        )

        uploaded: list[dict[str, str | bool]] = []
        errors: list[tuple[str, str]] = []

        with Progress() as progress:
            task = progress.add_task("Загрузка эмодзи в Discord...", total=len(png_files))
            for png_file in png_files:
                ok, info = validate_png_file(png_file)
                if not ok:
                    errors.append((png_file.name, info))
                    progress.advance(task)
                    continue

                emoji_name = info
                if emoji_name in existing_by_name:
                    ex = existing_by_name[emoji_name]
                    uploaded.append(
                        {
                            "name": emoji_name,
                            "id": str(ex["id"]),
                            "animated": bool(ex.get("animated")),
                        }
                    )
                    progress.advance(task)
                    continue

                if static_count >= limit:
                    errors.append((png_file.name, f"Достигнут лимит эмодзи сервера ({limit})"))
                    progress.advance(task)
                    continue

                raw_bytes = png_file.read_bytes()
                b64 = base64.b64encode(raw_bytes).decode("ascii")
                payload = {"name": emoji_name, "image": f"data:image/png;base64,{b64}"}

                async with session.post(
                    f"{DISCORD_API_BASE}/guilds/{guild_id}/emojis", json=payload
                ) as up_resp:
                    if up_resp.status in (200, 201):
                        data = await up_resp.json()
                        uploaded.append(
                            {
                                "name": data["name"],
                                "id": str(data["id"]),
                                "animated": bool(data.get("animated", False)),
                            }
                        )
                        static_count += 1
                    elif up_resp.status == 403:
                        errors.append(
                            (png_file.name, "Нет права Manage Expressions / Create Expressions")
                        )
                    else:
                        body = await up_resp.text()
                        errors.append((png_file.name, f"HTTP {up_resp.status}: {body[:120]}"))
                progress.advance(task)

    if uploaded:
        write_emojis_markdown(output_md, uploaded, png_dir)
        console.print(f"[green]Файл {output_md} успешно создан ({len(uploaded)} эмодзи).[/green]")

    table = Table(title="Результат загрузки эмодзи")
    table.add_column("Загружено / найдено", style="green")
    table.add_column("Ошибок", style="red")
    table.add_row(str(len(uploaded)), str(len(errors)))
    console.print(table)
    for fname, err in errors:
        console.print(f"[red]{fname}:[/red] {err}")


def main() -> None:
    console.rule("[bold]Discord Custom Emoji Uploader[/bold]")
    token = Prompt.ask("Bot Token", password=True).strip()
    guild_id = Prompt.ask("Discord Guild ID").strip()
    default_png = Path(__file__).parent / "png"
    png_dir = Path(Prompt.ask("Путь к папке с PNG", default=str(default_png)))
    output_md = Path(__file__).parent / "emojis.md"

    asyncio.run(upload_emojis(token, guild_id, png_dir, output_md))


if __name__ == "__main__":
    main()
